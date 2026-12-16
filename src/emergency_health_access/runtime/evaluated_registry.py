"""Publish the SCRUM-17 evaluated pipelines through the existing model registry."""
import json
import math
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from jsonschema import Draft202012Validator
from ml.SCRUM6.shared_preprocessing import FEATURES, RAW_FEATURES, prediction_frame

from emergency_health_access.contracts.model_runtime import schema
from emergency_health_access.gis.access_risk import EVALUATED_MODEL, FIXTURE_EXAMPLES, REGISTRY_DIR
from emergency_health_access.ml.final_evaluation import (
    COMPARISON_PATH, HANDOFF_PATH, LOCK_PATH, REPORT_DIR, REQUIRED_MODELS, SCRUM6_METADATA_PATH,
    check_handoff, class_one_scores, file_sha256, load_checked_pipelines,
)
from emergency_health_access.runtime.model_predictor import RegistryPredictor

REGISTRY_REPORT = Path("artifacts/evaluation/runtime_registry.json")


def _read(root, relative):
    return json.loads((root / relative).read_text(encoding="utf-8"))


def _write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def publish_evaluated_registry(root):
    """Check the locked evaluation, then register the exact fitted binaries without retraining."""
    root = Path(root)
    handoff = _read(root, HANDOFF_PATH)
    lock = _read(root, LOCK_PATH)
    comparison = _read(root, COMPARISON_PATH)
    selected = _read(root, EVALUATED_MODEL)
    comparison_sha = file_sha256(root / COMPARISON_PATH)
    if (lock["status"] != "completed" or lock != comparison["locked_run"]
        or file_sha256(root / HANDOFF_PATH) != lock["handoff_sha256"]
        or comparison_sha != selected["evaluation_comparison_sha256"]
        or comparison["selected_model"] != selected["model_family"]
        or selected["evaluation_completed_at"] != lock["completed_at"]):
        raise ValueError("The model selection, evaluation lock and training handoff do not agree.")
    check_handoff(handoff, _read(root, SCRUM6_METADATA_PATH))
    pipelines = load_checked_pipelines(root, handoff, FEATURES)
    ranking = {row["model_id"]: row for row in comparison["models"]}
    registry_dir = root / REGISTRY_DIR
    registry_dir.mkdir(parents=True, exist_ok=True)
    reports = Draft202012Validator(schema("model_evaluation_metadata"))
    entries = Draft202012Validator(schema("model_registry_entry"))
    verified = []

    with TemporaryDirectory(dir=registry_dir, prefix=".evaluated-") as work:
        work = Path(work)
        for family in REQUIRED_MODELS:
            source = handoff["models"][family]
            digest = source["pipeline_sha256"]
            report_path = REPORT_DIR / f"{family}.json"
            report = _read(root, report_path)
            reports.validate(report)
            metrics = ranking[family]
            if (digest != lock["pipelines_sha256"][family] or report["model_id"] != family
                or report["threshold"] != source["threshold"] or report["score_method"] != source["score_method"]
                or any(report["evaluation"]["metrics"][key] != value
                       for key, value in metrics["final_test"].items())):
                raise ValueError(f"{family}: report, locked pipeline and ranking do not agree.")
            version = f"scrum17-{digest[:12]}"
            model_id = f"{family.replace('_', '-')}-{version}"
            selected_model = family == selected["model_family"]
            if selected_model and (model_id != selected["model_id"] or digest != selected["artifact_sha256"]):
                raise ValueError("The evaluated winner differs from the GIS model.")
            existing = registry_dir / model_id
            bundle = work / model_id
            bundle.mkdir()
            if existing.exists():
                entry = _read(existing, "model.json")
                if (entry["model_id"] != model_id or entry["artifact_sha256"] != digest
                    or entry["evaluation_stage"] != "final_test"
                    or entry["class_mapping"] != report["class_mapping"]
                    or entry["threshold"] != report["threshold"]
                    or entry["score_method"] != report["score_method"]
                    or entry["training_summary"]["evaluation_comparison_sha256"] != comparison_sha
                    or file_sha256(existing / "pipeline.joblib") != digest):
                    raise ValueError(f"{model_id}: an existing bundle disagrees with the completed evaluation.")
                shutil.copyfile(existing / "pipeline.joblib", bundle / "pipeline.joblib")
            else:
                shutil.copyfile(root / source["pipeline_path"], bundle / "pipeline.joblib")
                entry = {
                    "schema_version": "1.0", "model_id": model_id, "model_version": version,
                    "trained_at": lock["completed_at"], "feature_schema_version": "1.0",
                    "input_features": list(RAW_FEATURES), "feature_names": report["feature_names"]["transformed"],
                    "artifact_file": "pipeline.joblib", "artifact_sha256": digest,
                    "sklearn_version": source["environment"]["scikit_learn"], "load_test_status": "passed",
                    "evaluation_stage": "final_test", "data_status": comparison["data_status"],
                    "class_mapping": report["class_mapping"], "score_method": report["score_method"],
                    "threshold": report["threshold"], "metrics": {**metrics["final_test"], **metrics["training_cv"]},
                    "training_summary": {
                        "source_model_family": family, "evaluation_comparison_sha256": comparison_sha,
                        "registered_at": lock["completed_at"],
                        "training_time_note": "SCRUM-15 did not record fitting time. This timestamp records the evaluated bundle handoff.",
                        "historical_test_already_seen": comparison["historical_test_already_seen"],
                        "best_parameters": metrics["best_params"],
                    },
                }
            entries.validate(entry)
            _write(bundle / "model.json", entry)
            predictor = RegistryPredictor(work)
            for features in FIXTURE_EXAMPLES:
                expected = class_one_scores(pipelines[family], prediction_frame(features), source["score_method"])[0]
                result = predictor.predict(model_id, {"schema_version": "1.0", "features": features})
                if (not math.isclose(result["score"], expected, rel_tol=0, abs_tol=1e-12)
                    or result["predicted_class"] != int(expected >= entry["threshold"])):
                    raise ValueError(f"{model_id}: the registered bundle changed the evaluated pipeline's output.")
            verified.append({
                "model_id": model_id, "family": family, "selected": selected_model,
                "artifact_sha256": digest, "report": report_path.as_posix(),
                "score_method": entry["score_method"], "threshold": entry["threshold"],
                "load_test_status": "passed", "parity_examples": len(FIXTURE_EXAMPLES),
                "score_absolute_tolerance": 1e-12,
            })
        for row in verified:
            destination = registry_dir / row["model_id"]
            if not destination.exists():
                (work / row["model_id"]).rename(destination)
        output = {"schema_version": "1.0", "selected_model_id": selected["model_id"],
                  "comparison_sha256": comparison_sha, "models": verified}
        # Publish the index only after every verified bundle is available.
        with TemporaryDirectory(dir=root / REGISTRY_REPORT.parent, prefix=".registry-") as staging:
            staged = Path(staging) / REGISTRY_REPORT.name
            _write(staged, output)
            staged.replace(root / REGISTRY_REPORT)
    return output


if __name__ == "__main__":
    for model in publish_evaluated_registry(Path.cwd())["models"]:
        print(model["model_id"], model["load_test_status"], "selected" if model["selected"] else "")
