"""SCRUM-17: the single locked final-test evaluation of all five tuned models.

This runs the protocol in ``docs/handoffs/M3_XGBoost_Final_Evaluation.md``
(SCRUM-8) on the five pipelines Ali handed off in SCRUM-15
(``ml/SCRUM15/outputs/model_training_handoff.json``).

Order of operations, so a mistake is caught before the test rows are read:

1. Refuse to run if an earlier run left a lock file or any report.
2. Check the handoff: all five models, the protocol thresholds, the dataset and
   split-manifest checksums against SCRUM-6, and each pipeline's checksum.
3. Refuse to load a pipeline saved with a different scikit-learn version than
   the one installed. Unpickling across versions is unreliable, and the test
   set cannot be re-used once read.
4. Load all five pipelines and check their input and transformed feature names.
5. Only then write the lock file and load the 979 test rows.
6. Score each model once with its fixed threshold, evaluate, and write one
   schema-valid report per model plus a comparison file.

Feature importance for the selected model is computed on CV folds of the
training partition only (``selected_model_importance``); it never reads the
test set.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from jsonschema import Draft202012Validator

from emergency_health_access.contracts.model_runtime import schema
from emergency_health_access.ml.evaluation import (
    build_evaluation_report,
    compare_model_evaluations,
    evaluate_binary_classifier,
    recover_feature_names,
)


HANDOFF_PATH = Path("ml/SCRUM15/outputs/model_training_handoff.json")
SCRUM6_METADATA_PATH = Path("ml/SCRUM6/outputs/handoff_metadata.json")
OUTPUT_DIR = Path("artifacts/evaluation")
REPORT_DIR = OUTPUT_DIR / "final_test"
COMPARISON_PATH = OUTPUT_DIR / "final_comparison.json"
LOCK_PATH = OUTPUT_DIR / "final_test.lock.json"

REQUIRED_MODELS = ("gaussian_nb", "decision_tree", "random_forest", "xgboost", "svm")
# Thresholds fixed by the protocol before the test; never tuned on it.
PROTOCOL_THRESHOLDS = {"predict_proba": 0.5, "decision_function": 0.0}
CLASS_MAPPING = {
    "0": "No reported access difficulty",
    "1": "Reported access difficulty",
}
TEST_ROWS = 979
BOOTSTRAP_RESAMPLES = 2000
SEED = 42


class FinalEvaluationError(RuntimeError):
    """A pre-condition failed; the test set has not been read."""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ checks


def check_not_already_run(root: Path) -> None:
    lock = root / LOCK_PATH
    reports = sorted((root / REPORT_DIR).glob("*.json")) if (root / REPORT_DIR).is_dir() else []
    if lock.exists() or reports:
        raise FinalEvaluationError(
            "The locked test set has already been used "
            f"({lock if lock.exists() else reports[0]} exists). The protocol allows one "
            "final evaluation; a new one needs a new, independent held-out set."
        )


def check_handoff(handoff: Mapping[str, Any], scrum6: Mapping[str, Any]) -> None:
    models = handoff.get("models", {})
    missing = [name for name in REQUIRED_MODELS if name not in models]
    if missing:
        raise FinalEvaluationError(f"SCRUM-15 handoff is missing models: {', '.join(missing)}.")
    if handoff.get("final_test_evaluated") is not False:
        raise FinalEvaluationError("SCRUM-15 handoff does not record an unused test set.")
    if handoff.get("random_seed") != SEED or handoff.get("cv_folds") != 5:
        raise FinalEvaluationError("SCRUM-15 handoff does not use seed 42 and five folds.")
    if handoff.get("selection_metric") != "f1":
        raise FinalEvaluationError("SCRUM-15 handoff does not select on F1.")
    if handoff.get("source_sha256") != scrum6.get("source_sha256"):
        raise FinalEvaluationError("SCRUM-15 and SCRUM-6 disagree on the dataset checksum.")
    if handoff.get("split_manifest_sha256") != scrum6.get("manifest_sha256"):
        raise FinalEvaluationError("SCRUM-15 and SCRUM-6 disagree on the split manifest.")
    if handoff.get("reserved_test_rows") != TEST_ROWS:
        raise FinalEvaluationError(f"Expected {TEST_ROWS} reserved test rows.")
    for name in REQUIRED_MODELS:
        entry = models[name]
        method = entry.get("score_method")
        if method not in PROTOCOL_THRESHOLDS:
            raise FinalEvaluationError(f"{name}: unknown score method {method!r}.")
        if entry.get("threshold") != PROTOCOL_THRESHOLDS[method]:
            raise FinalEvaluationError(
                f"{name}: threshold {entry.get('threshold')} differs from the protocol's "
                f"{PROTOCOL_THRESHOLDS[method]} for {method}."
            )


def load_checked_pipelines(
    root: Path,
    handoff: Mapping[str, Any],
    features: list[str],
    *,
    installed_sklearn: str = sklearn.__version__,
) -> dict[str, Any]:
    """Verify checksums and versions, then load every pipeline. Nothing is scored."""
    pipelines = {}
    for name in REQUIRED_MODELS:
        entry = handoff["models"][name]
        path = root / entry["pipeline_path"]
        if not path.is_file():
            raise FinalEvaluationError(f"{name}: pipeline file not found at {path}.")
        if file_sha256(path) != entry["pipeline_sha256"]:
            raise FinalEvaluationError(f"{name}: pipeline checksum differs from the handoff.")
        saved_with = entry.get("environment", {}).get("scikit_learn")
        if saved_with != installed_sklearn:
            raise FinalEvaluationError(
                f"{name} was saved with scikit-learn {saved_with}, but {installed_sklearn} "
                "is installed. Evaluate in an environment that matches the saved pipelines "
                "and the deployed runtime."
            )
        pipeline = joblib.load(path)
        if list(getattr(pipeline, "feature_names_in_", [])) != list(features):
            raise FinalEvaluationError(f"{name}: pipeline inputs differ from the SCRUM-6 features.")
        transformed = list(pipeline.named_steps["preprocessing"].get_feature_names_out())
        recover_feature_names(transformed, features)  # raises on unmapped names
        if not hasattr(pipeline, entry["score_method"]):
            raise FinalEvaluationError(f"{name}: pipeline has no {entry['score_method']}().")
        pipelines[name] = pipeline
    return pipelines


# ----------------------------------------------------------------- scoring


def class_one_scores(pipeline, X: pd.DataFrame, score_method: str) -> list[float]:
    if score_method == "predict_proba":
        probabilities = pipeline.predict_proba(X)
        classes = list(pipeline.classes_)
        return probabilities[:, classes.index(1)].astype(float).tolist()
    return np.asarray(pipeline.decision_function(X), dtype=float).tolist()


def _f1(y: np.ndarray, predicted: np.ndarray) -> float:
    tp = int(np.sum((predicted == 1) & (y == 1)))
    fp = int(np.sum((predicted == 1) & (y == 0)))
    fn = int(np.sum((predicted == 0) & (y == 1)))
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def paired_bootstrap_f1(
    y_true: list[int],
    predictions: Mapping[str, list[int]],
    best: str,
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = SEED,
) -> dict[str, dict[str, float]]:
    """95% interval for F1(best) - F1(other), resampling the same test rows for both.

    This measures how much of a test-set gap could be sampling noise. It does
    not change the ranking or any threshold.
    """
    y = np.asarray(y_true)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(y), size=(resamples, len(y)))
    best_predictions = np.asarray(predictions[best])
    result = {}
    for name, values in predictions.items():
        if name == best:
            continue
        other = np.asarray(values)
        differences = np.array([
            _f1(y[row], best_predictions[row]) - _f1(y[row], other[row]) for row in indices
        ])
        low, high = np.percentile(differences, [2.5, 97.5])
        result[name] = {
            "f1_difference": _f1(y, best_predictions) - _f1(y, other),
            "ci95_low": float(low),
            "ci95_high": float(high),
            "share_of_resamples_best_ahead": float(np.mean(differences > 0)),
        }
    return result


def build_comparison(
    handoff: Mapping[str, Any],
    evaluations: Mapping[str, Mapping[str, Any]],
    bootstrap: Mapping[str, Mapping[str, float]],
    *,
    historical_test_already_seen: bool,
) -> dict[str, Any]:
    ranked = compare_model_evaluations(evaluations)
    rows = []
    for row in ranked:
        tuned = handoff["models"][row["model_id"]]["tuned"]
        rows.append({
            "rank": row["rank"],
            "model_id": row["model_id"],
            "score_method": row["score_method"],
            "threshold": row["threshold"],
            "training_cv": {
                "f1_mean": tuned["f1_mean"],
                "f1_std": tuned["f1_std"],
                "accuracy_mean": tuned["accuracy_mean"],
                "accuracy_std": tuned["accuracy_std"],
            },
            "final_test": {
                key: row[key]
                for key in ("accuracy", "precision", "recall", "specificity", "f1",
                            "balanced_accuracy", "roc_auc", "average_precision")
            },
            "cv_minus_test_f1": tuned["f1_mean"] - row["f1"],
            "cv_minus_test_accuracy": tuned["accuracy_mean"] - row["accuracy"],
            "gap_within_one_cv_sd": abs(tuned["f1_mean"] - row["f1"]) <= tuned["f1_std"],
            "best_params": tuned["best_params"],
        })
    best = rows[0]["model_id"]
    return {
        "schema_version": "1.0",
        "task": "SCRUM-17",
        "stage": "final_test",
        "data_status": handoff["data_status"],
        "historical_test_already_seen": historical_test_already_seen,
        "ranking_rule": "test F1, then ROC AUC, then average precision, then model ID",
        "selected_model": best,
        "models": rows,
        "best_vs_others_paired_bootstrap": {
            "resamples": BOOTSTRAP_RESAMPLES,
            "seed": SEED,
            "comparisons": dict(bootstrap),
        },
    }


# --------------------------------------------------------------------- run


def run_final_evaluation(
    root: Path,
    *,
    load_test_split: Callable[[], tuple[pd.DataFrame, pd.Series]],
    features: list[str],
    handoff_path: Path = HANDOFF_PATH,
    scrum6_metadata_path: Path = SCRUM6_METADATA_PATH,
    installed_sklearn: str = sklearn.__version__,
) -> dict[str, Any]:
    root = Path(root)
    check_not_already_run(root)
    handoff = _read_json(root / handoff_path)
    scrum6 = _read_json(root / scrum6_metadata_path)
    check_handoff(handoff, scrum6)
    pipelines = load_checked_pipelines(
        root, handoff, features, installed_sklearn=installed_sklearn
    )

    # Every check passed. From here on the test set counts as used.
    lock = {
        "task": "SCRUM-17",
        "status": "started",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "handoff_sha256": file_sha256(root / handoff_path),
        "pipelines_sha256": {n: handoff["models"][n]["pipeline_sha256"] for n in REQUIRED_MODELS},
        "environment": {
            "python": platform.python_version(),
            "scikit_learn": installed_sklearn,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
    }
    _write_json(root / LOCK_PATH, lock)

    X_test, y_test = load_test_split()
    if len(X_test) != TEST_ROWS or list(X_test.columns) != list(features):
        raise FinalEvaluationError("The loaded test partition does not match the frozen split.")
    labels = [int(value) for value in y_test]

    validator = Draft202012Validator(schema("model_evaluation_metadata"))
    evaluations, predictions = {}, {}
    for name in REQUIRED_MODELS:
        entry = handoff["models"][name]
        pipeline = pipelines[name]
        scores = class_one_scores(pipeline, X_test, entry["score_method"])
        evaluation = evaluate_binary_classifier(
            labels, scores, threshold=entry["threshold"], score_method=entry["score_method"]
        )
        report = build_evaluation_report(
            model_id=name,
            evaluation=evaluation,
            class_mapping=CLASS_MAPPING,
            input_features=features,
            transformed_features=list(
                pipeline.named_steps["preprocessing"].get_feature_names_out()
            ),
            data_status=handoff["data_status"],
            manifest_sha256=handoff["split_manifest_sha256"],
            historical_test_already_seen=bool(scrum6["historical_test_already_seen"]),
        )
        validator.validate(report)
        _write_json(root / REPORT_DIR / f"{name}.json", report)
        evaluations[name] = evaluation
        predictions[name] = [int(score >= entry["threshold"]) for score in scores]

    best = compare_model_evaluations(evaluations)[0]["model_id"]
    comparison = build_comparison(
        handoff,
        evaluations,
        paired_bootstrap_f1(labels, predictions, best),
        historical_test_already_seen=bool(scrum6["historical_test_already_seen"]),
    )
    comparison["locked_run"] = {**lock, "status": "completed",
                                "completed_at": datetime.now(timezone.utc).isoformat()}
    _write_json(root / COMPARISON_PATH, comparison)
    _write_json(root / LOCK_PATH, comparison["locked_run"])
    return comparison


# ----------------------------------------------- selected-model importance


def selected_model_importance(
    root: Path,
    model_id: str,
    *,
    handoff_path: Path = HANDOFF_PATH,
) -> dict[str, Any]:
    """Permutation importance (and gain for XGBoost) on training CV folds only."""
    from ml.SCRUM6.shared_preprocessing import FEATURES
    from ml.SCRUM7.cv_engine import load_training_data, make_cv_splits
    from emergency_health_access.ml.explainability import (
        LIMITATIONS,
        gain_importance,
        out_of_fold_analysis,
    )

    handoff = _read_json(Path(root) / handoff_path)
    entry = handoff["models"][model_id]
    pipeline = load_checked_pipelines(Path(root), handoff, FEATURES)[model_id]
    X_train, y_train = load_training_data()
    folds = make_cv_splits(X_train, y_train)
    analysis = out_of_fold_analysis(
        pipeline, X_train, y_train, folds,
        threshold=entry["threshold"], score_method=entry["score_method"],
    )
    result = {
        "model_id": model_id,
        "data": "training partition, five CV folds (the test set is not used)",
        "permutation_importance": analysis["permutation_importance"],
        "limitations": LIMITATIONS,
    }
    if model_id == "xgboost":
        result["gain_importance"] = gain_importance(pipeline)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--confirm-single-run",
        action="store_true",
        help="Required. Reads the locked test set; this can only be done once.",
    )
    args = parser.parse_args(argv)
    if not args.confirm_single_run:
        parser.error("pass --confirm-single-run to use the locked test set")

    from ml.SCRUM6.shared_preprocessing import (
        FEATURES,
        feature_target,
        load_frozen_splits,
        resolve_data_path,
    )

    def load_test_split():
        _, test = load_frozen_splits(resolve_data_path())[:2]
        return feature_target(test)

    root = Path.cwd()
    comparison = run_final_evaluation(root, load_test_split=load_test_split, features=FEATURES)
    importance = selected_model_importance(root, comparison["selected_model"])
    comparison["selected_model_importance"] = importance
    _write_json(root / COMPARISON_PATH, comparison)
    for row in comparison["models"]:
        print(f"{row['rank']}. {row['model_id']:<14} test F1 {row['final_test']['f1']:.4f}  "
              f"AUC {row['final_test']['roc_auc']:.4f}  CV F1 {row['training_cv']['f1_mean']:.4f}")
    print(f"Selected: {comparison['selected_model']}")


if __name__ == "__main__":
    main()
