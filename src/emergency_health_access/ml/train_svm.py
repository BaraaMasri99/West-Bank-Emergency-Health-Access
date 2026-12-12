"""Train and register SVM with the approved SCRUM-7 engine."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter

import yaml
from sklearn.preprocessing import RobustScaler
from sklearn.svm import SVC

from ml.SCRUM6.shared_preprocessing import RAW_FEATURES
from ml.SCRUM7 import cv_engine
from emergency_health_access.runtime.model_predictor import save_model


ROOT = Path(__file__).resolve().parents[3]


def train(root, output):
    config = yaml.safe_load((root / "config/models/svm.yaml").read_text(encoding="utf-8"))
    split = config["split"]
    manifest = root / split["manifest"]
    manifest_hash = hashlib.sha256(manifest.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    handoff = json.loads((manifest.parent / "handoff_metadata.json").read_text(encoding="utf-8"))
    if (manifest_hash != handoff["manifest_sha256"] or split["proportions"] != [0.7, 0.3]
            or split["random_state"] != cv_engine.SEED
            or config["cross_validation"]["n_splits"] != cv_engine.N_SPLITS
            or config["selection_metric"] != "f1"):
        raise ValueError("SVM configuration does not match the approved 70/30 CV protocol.")

    X_train, y_train = cv_engine.load_training_data()
    if len(X_train) != handoff["counts"]["train"]:
        raise ValueError("The experiment engine loaded an unexpected training partition.")
    model = SVC(**config["estimator_params"])
    folds = cv_engine.make_cv_splits(X_train, y_train)
    started = perf_counter()
    search = cv_engine.tune_model(model, config["param_grid"], X_train, y_train, folds)
    elapsed = perf_counter() - started
    trained_at = datetime.now(timezone.utc).isoformat()
    pipeline = search.best_estimator_
    preprocessor = pipeline.named_steps["preprocessing"]
    if not isinstance(preprocessor.named_transformers_["numerical"].named_steps["scale"], RobustScaler):
        raise ValueError("Expected the fitted SCRUM-6 numeric RobustScaler.")

    results = cv_engine.summarize_tuning(search)
    best_params = results.pop("best_params")
    candidates = search.cv_results_
    weight_comparison = {}
    for weight in (None, "balanced"):
        indexes = [i for i, params in enumerate(candidates["params"])
                   if params["model__class_weight"] == weight]
        best = max(indexes, key=lambda i: candidates["mean_test_f1"][i])
        weight_comparison[str(weight)] = {
            "params": candidates["params"][best],
            "mean_f1": float(candidates["mean_test_f1"][best]),
            "mean_accuracy": float(candidates["mean_test_accuracy"][best]),
            "mean_fit_seconds": float(candidates["mean_fit_time"][best]),
        }
    metadata = {
        "data_status": "synthetic",
        "class_mapping": {"0": "No reported access difficulty", "1": "Reported access difficulty"},
        "score_method": config["score_method"],
        "threshold": 0.0,
        "metrics": results,
        "feature_names": preprocessor.get_feature_names_out().tolist(),
        "evaluation_stage": "training_cv",
        "training_summary": {
            "completed_at": trained_at,
            "rows": len(X_train),
            "reserved_test_rows": handoff["counts"]["test"],
            "class_counts": {str(key): int(value) for key, value in y_train.value_counts().items()},
            "historical_test_already_seen": handoff["historical_test_already_seen"],
            "source_sha256": handoff["source_sha256"],
            "split_manifest_sha256": manifest_hash,
            "best_parameters": best_params,
            "elapsed_seconds": elapsed,
            "candidate_count": len(candidates["params"]),
            "scaling": config["preprocessing"]["numeric_scaler"],
            "class_weight_comparison": weight_comparison,
            "engine": cv_engine.get_experiment_settings(search),
        },
    }
    request = {"schema_version": "1.0", "features": X_train.loc[:, RAW_FEATURES].iloc[0].to_dict()}
    return save_model(output, model_name="svm", pipeline=pipeline, metadata=metadata,
                      sample_request=request)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/models")
    args = parser.parse_args()
    entry = train(ROOT, args.output)
    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    main()
