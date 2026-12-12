"""Serve registered pipelines from the trusted local artifact directory."""
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
from pickle import UnpicklingError
from tempfile import TemporaryDirectory
from uuid import uuid4

import joblib
import sklearn
from jsonschema import Draft202012Validator

from ml.SCRUM6.shared_preprocessing import RAW_FEATURES, prediction_frame
from emergency_health_access.contracts.model_runtime import load_registry, schema, validate_request


def _score(pipeline, entry, request):
    frame = prediction_frame(request["features"])
    if list(pipeline.classes_) != [0, 1]:
        raise ValueError("Expected model classes [0, 1].")
    if list(pipeline.feature_names_in_) != list(frame.columns):
        raise ValueError("Pipeline and SCRUM-6 feature schemas differ.")
    if entry["score_method"] == "decision_function":
        value = float(pipeline.decision_function(frame)[0])
    else:
        value = float(pipeline.predict_proba(frame)[0, 1])
    if not math.isfinite(value) or (entry["score_method"] == "predict_proba" and not 0 <= value <= 1):
        raise ValueError("The model returned an invalid score.")
    return value


def _load_pipeline(path, entry):
    if entry["sklearn_version"] != sklearn.__version__:
        raise ValueError(f"Model requires scikit-learn {entry['sklearn_version']}.")
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Model artifact unavailable: {entry['model_id']}.") from exc
    if hashlib.sha256(payload).hexdigest() != entry["artifact_sha256"]:
        raise ValueError(f"Model artifact checksum mismatch: {entry['model_id']}.")
    # The directory is operator-managed. Joblib may execute code during deserialization.
    try:
        return joblib.load(BytesIO(payload))
    except (EOFError, ImportError, UnpicklingError, ValueError) as exc:
        raise ValueError(f"Model artifact could not be loaded: {entry['model_id']}.") from exc


def save_model(directory, *, model_name, pipeline, metadata, sample_request):
    """Publish a complete, immutable version after a successful save/load check."""
    if not model_name or not model_name.isascii() or not model_name.replace("-", "").isalnum():
        raise ValueError("Model names may contain letters, numbers and hyphens.")
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    version = f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    model_id = f"{model_name}-{version}"
    artifact_file = "pipeline.joblib"
    validate_request(sample_request)

    with TemporaryDirectory(dir=directory, prefix=".staging-") as staging:
        bundle = Path(staging) / "bundle"
        bundle.mkdir()
        path = bundle / artifact_file
        joblib.dump(pipeline, path, compress=3)
        entry = {
            **metadata,
            "schema_version": "1.0",
            "model_id": model_id,
            "model_version": version,
            "trained_at": now.isoformat(),
            "feature_schema_version": schema("prediction_request")["properties"]["schema_version"]["const"],
            "input_features": list(RAW_FEATURES),
            "artifact_file": artifact_file,
            "artifact_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "sklearn_version": sklearn.__version__,
            "load_test_status": "passed",
        }
        Draft202012Validator(schema("model_registry_entry")).validate(entry)
        loaded = _load_pipeline(path, entry)
        if _score(pipeline, entry, sample_request) != _score(loaded, entry, sample_request):
            raise ValueError("Prediction score changed after save/load.")
        (bundle / "model.json").write_text(
            json.dumps(entry, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        bundle.rename(directory / model_id)
    return entry


class RegistryPredictor:
    def __init__(self, directory):
        self.directory = Path(directory)

    def predict(self, model_id, request):
        validate_request(request)
        entry = load_registry(self.directory).get(model_id)
        if entry is None or "artifact_file" not in entry:
            raise ValueError(f"No runnable model registered for {model_id}.")
        if request["schema_version"] != entry["feature_schema_version"]:
            raise ValueError("Prediction request schema does not match the model.")
        if entry["input_features"] != list(RAW_FEATURES):
            raise ValueError("Registered input features do not match SCRUM-6.")
        bundle = self.directory.resolve() / model_id
        path = (bundle / entry["artifact_file"]).resolve()
        if path.parent != bundle or not path.is_relative_to(self.directory.resolve()):
            raise ValueError("Model artifact is outside its registry bundle.")
        pipeline = _load_pipeline(path, entry)
        score = _score(pipeline, entry, request)
        warnings = []
        if entry["data_status"] in {"synthetic", "mixed"}:
            warnings.append("Training provenance includes synthetic data.")
        if entry.get("evaluation_stage") == "training_cv":
            warnings.append("Model metrics are from training cross-validation.")
        response = {
            "schema_version": "1.0",
            "prediction_id": uuid4().hex,
            "model_id": model_id,
            "model_version": entry["model_version"],
            "predicted_class": int(score >= entry["threshold"]),
            "score": score,
            "score_method": entry["score_method"],
            "data_status": entry["data_status"],
            "warnings": warnings,
        }
        Draft202012Validator(schema("prediction_response")).validate(response)
        return response
