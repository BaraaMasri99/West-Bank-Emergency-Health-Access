"""Validation and adapter interface shared by model producers and the app."""
import json
import math
from pathlib import Path
from typing import Protocol

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

SCHEMA_ROOT = Path(__file__).resolve().parents[3] / "schemas"


def schema(name):
    return json.loads((SCHEMA_ROOT / f"{name}.schema.json").read_text(encoding="utf-8"))


class Predictor(Protocol):
    def predict(self, model_id: str, request: dict) -> dict:
        """Return a prediction response for a validated request."""


def validate_request(request):
    Draft202012Validator(schema("prediction_request")).validate(request)
    features = request["features"]
    for field in ("closest_health_facility_distance_km", "estimated_travel_time_minutes"):
        if not math.isfinite(features[field]):
            raise ValueError(f"{field} must be finite.")
    for field in ("elderly_members", "disabled_members"):
        if features[field] > features["household_size"]:
            raise ValueError(f"{field} exceeds household_size.")


def load_registry(directory):
    """Load versioned model metadata from a trusted local registry."""
    validator = Draft202012Validator(schema("model_registry_entry"), format_checker=FormatChecker())
    entries = {}
    paths = [*directory.glob("*.json"), *directory.glob("*/model.json")]
    for path in sorted(paths):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            validator.validate(entry)
            if path.parent != directory and path.parent.name != entry["model_id"]:
                raise ValueError("Bundle directory must match the model ID.")
            if entry["model_id"] in entries:
                raise ValueError(f"Duplicate model ID: {entry['model_id']}")
            if not all(math.isfinite(value) for value in
                       (entry["threshold"], *entry["metrics"].values())):
                raise ValueError("Threshold and metrics must be finite.")
        except (OSError, ValueError, ValidationError) as exc:
            detail = exc.message if isinstance(exc, ValidationError) else str(exc)
            raise ValueError(f"{path.name}: {detail}") from exc
        entries[entry["model_id"]] = entry
    return entries


def predict(predictor: Predictor, entry: dict, request: dict) -> dict:
    validate_request(request)
    response = predictor.predict(entry["model_id"], request)
    Draft202012Validator(schema("prediction_response")).validate(response)
    if response["model_id"] != entry["model_id"]:
        raise ValueError("Prediction response has the wrong model ID.")
    if response["data_status"] != entry["data_status"]:
        raise ValueError("Prediction response has the wrong model data status.")
    return response
