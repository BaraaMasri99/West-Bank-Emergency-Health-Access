"""Tune XGBoost with the shared SCRUM-7 engine and publish it to the model registry.

Only the frozen 70/30 training partition is loaded. The 979 test rows stay
locked for the SCRUM-17 final evaluation of all five models.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

import sklearn
import xgboost
from xgboost import XGBClassifier

from ml.SCRUM6.shared_preprocessing import RAW_FEATURES
from ml.SCRUM7 import cv_engine
from emergency_health_access.ml.evaluation import recover_feature_names
from emergency_health_access.ml.explainability import (
    LIMITATIONS,
    gain_importance,
    out_of_fold_analysis,
)
from emergency_health_access.ml.parity import (
    feature_name_parity,
    persistence_parity,
    runtime_parity,
)
from emergency_health_access.ml.xgboost_config import (
    IMBALANCE_PARAMETER,
    build_param_grid,
    candidate_count,
    load_config,
)
from emergency_health_access.runtime.model_predictor import save_model


ROOT = Path(__file__).resolve().parents[3]
CLASS_MAPPING = {"0": "No reported access difficulty", "1": "Reported access difficulty"}
RUNTIME_PARITY_ROWS = 50


def json_safe(value: Any) -> Any:
    """Convert numpy scalars and non-finite floats so ``allow_nan=False`` JSON works."""
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if hasattr(value, "item") and callable(value.item):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return repr(value)


def verify_split(root: Path, config: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Check the config's manifest against the frozen SCRUM-6 handoff."""
    manifest = root / config["split"]["manifest"]
    manifest_hash = hashlib.sha256(
        manifest.read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    handoff = json.loads(
        (manifest.parent / "handoff_metadata.json").read_text(encoding="utf-8")
    )
    if manifest_hash != handoff["manifest_sha256"]:
        raise ValueError("Split manifest differs from the frozen SCRUM-6 handoff.")
    if config["cross_validation"]["n_splits"] != cv_engine.N_SPLITS or (
        config["split"]["random_state"] != cv_engine.SEED
    ):
        raise ValueError("XGBoost config does not match the SCRUM-7 engine settings.")
    return handoff, manifest_hash


def imbalance_comparison(search, resolved_weights: dict[str, float]) -> dict[str, Any]:
    """Best candidate per imbalance option, compared on the engine's CV metrics."""
    results = search.cv_results_
    comparison = {}
    for option, weight in resolved_weights.items():
        indexes = [
            index
            for index, params in enumerate(results["params"])
            if params[IMBALANCE_PARAMETER] == weight
        ]
        best = max(indexes, key=lambda index: results["mean_test_f1"][index])
        comparison[option] = {
            "scale_pos_weight": weight,
            "params": results["params"][best],
            "mean_f1": float(results["mean_test_f1"][best]),
            "std_f1": float(results["std_test_f1"][best]),
            "mean_accuracy": float(results["mean_test_accuracy"][best]),
            "std_accuracy": float(results["std_test_accuracy"][best]),
            "mean_fit_seconds": float(results["mean_fit_time"][best]),
        }
    return comparison


def imbalance_rationale(comparison: dict[str, Any], selected_weight: float) -> str:
    chosen = next(name for name, row in comparison.items() if row["scale_pos_weight"] == selected_weight)
    other = next(name for name in comparison if name != chosen)
    gap = comparison[chosen]["mean_f1"] - comparison[other]["mean_f1"]
    spread = max(comparison[chosen]["std_f1"], comparison[other]["std_f1"])
    strength = (
        "smaller than the fold-to-fold standard deviation, so the two options are "
        "practically equivalent on this near-balanced partition"
        if abs(gap) < spread
        else "larger than the fold-to-fold standard deviation"
    )
    return (
        f"The '{chosen}' option was selected because its best candidate had the higher "
        f"mean CV F1 ({comparison[chosen]['mean_f1']:.4f} vs {comparison[other]['mean_f1']:.4f} "
        f"for '{other}'). The difference of {gap:.4f} is {strength}."
    )


def train(root: Path, output: Path, *, config: dict[str, Any] | None = None,
          permutation_repeats: int = 10) -> dict[str, Any]:
    config = config or load_config(root / "config/models/xgboost.yaml")
    handoff, manifest_hash = verify_split(root, config)

    X_train, y_train = cv_engine.load_training_data()
    if len(X_train) != handoff["counts"]["train"]:
        raise ValueError("The experiment engine loaded an unexpected training partition.")
    grid = build_param_grid(config, y_train.tolist())
    resolved_weights = dict(
        zip(config["param_grid"][IMBALANCE_PARAMETER], grid[IMBALANCE_PARAMETER])
    )
    threshold = float(config["threshold"])

    folds = cv_engine.make_cv_splits(X_train, y_train)
    started = perf_counter()
    search = cv_engine.tune_model(
        XGBClassifier(**config["estimator_params"]), grid, X_train, y_train, folds
    )
    elapsed = perf_counter() - started
    pipeline = search.best_estimator_

    results = cv_engine.summarize_tuning(search)
    best_params = results.pop("best_params")
    comparison = imbalance_comparison(search, resolved_weights)
    transformed = list(pipeline.named_steps["preprocessing"].get_feature_names_out())
    readable = recover_feature_names(transformed, list(X_train.columns))

    analysis = out_of_fold_analysis(
        pipeline, X_train, y_train, folds, threshold=threshold, repeats=permutation_repeats
    )
    persistence = persistence_parity(pipeline, X_train, threshold)
    names = feature_name_parity(pipeline, readable)
    if not (persistence["passed"] and names["passed"]):
        raise ValueError(f"Parity check failed: {persistence} {names}")

    oof_metrics = analysis["out_of_fold_evaluation"]["metrics"]
    metadata = {
        "data_status": "synthetic",
        "class_mapping": CLASS_MAPPING,
        "score_method": config["score_method"],
        "threshold": threshold,
        "metrics": {
            **results,
            "oof_roc_auc": oof_metrics["roc_auc"],
            "oof_average_precision": oof_metrics["average_precision"],
        },
        "feature_names": transformed,
        "evaluation_stage": "training_cv",
        "training_summary": json_safe({
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "rows": len(X_train),
            "reserved_test_rows": handoff["counts"]["test"],
            "class_counts": {str(k): int(v) for k, v in y_train.value_counts().items()},
            "historical_test_already_seen": handoff["historical_test_already_seen"],
            "source_sha256": handoff["source_sha256"],
            "split_manifest_sha256": manifest_hash,
            "best_parameters": best_params,
            "selection_metric": config["selection_metric"],
            "elapsed_seconds": elapsed,
            "candidate_count": candidate_count(grid),
            "imbalance": {
                "options": comparison,
                "selected_scale_pos_weight": best_params[IMBALANCE_PARAMETER],
                "rationale": imbalance_rationale(
                    comparison, best_params[IMBALANCE_PARAMETER]
                ),
            },
            "readable_feature_names": readable,
            "explainability": {
                "gain": gain_importance(pipeline),
                "permutation": analysis["permutation_importance"],
                "limitations": LIMITATIONS,
            },
            "out_of_fold_evaluation": analysis["out_of_fold_evaluation"],
            "parity": {"persistence": persistence, "feature_names": names},
            "package_versions": {
                "xgboost": xgboost.__version__,
                "sklearn": sklearn.__version__,
            },
            "engine": cv_engine.get_experiment_settings(search),
        }),
    }
    request = {
        "schema_version": "1.0",
        "features": X_train.loc[:, RAW_FEATURES].iloc[0].to_dict(),
    }
    entry = save_model(output, model_name="xgboost", pipeline=pipeline,
                       metadata=metadata, sample_request=request)

    runtime = runtime_parity(entry, pipeline, Path(output), X_train.head(RUNTIME_PARITY_ROWS))
    if not runtime["passed"]:
        raise ValueError(f"Runtime parity failed for {entry['model_id']}: {runtime}")
    return {"entry": entry, "runtime_parity": runtime}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/models")
    args = parser.parse_args()
    result = train(ROOT, args.output)
    entry = result["entry"]
    summary = entry["training_summary"]
    print(json.dumps({
        "model_id": entry["model_id"],
        "metrics": entry["metrics"],
        "best_parameters": summary["best_parameters"],
        "imbalance": summary["imbalance"],
        "elapsed_seconds": summary["elapsed_seconds"],
        "runtime_parity": result["runtime_parity"],
    }, indent=2))


if __name__ == "__main__":
    main()
