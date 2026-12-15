"""Scenario 2: health-access risk prediction, explanation and aggregation.

The module validates inputs against the frozen SCRUM-6 prediction schema,
scores them with the selected SCRUM-17 pipeline or an explicitly configured
registry model, explains
each prediction, and aggregates predictions to community or governorate level.

Households are never mapped. A record is placed on a map only through the
community it is linked to, and only as part of an aggregate that meets the
minimum group size.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any

import sklearn
from jsonschema.exceptions import ValidationError

from emergency_health_access.contracts.model_runtime import (
    load_registry,
    predict as contract_predict,
    validate_request,
)
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.runtime.model_predictor import RegistryPredictor
from ml.SCRUM6.shared_preprocessing import RAW_FEATURES

SCENARIO_ID = "access_risk"
CRS = "EPSG:4326"
SCHEMA_VERSION = "1.0"
REGISTRY_DIR = Path("artifacts/models")
SCENARIO_DIR = Path("data/processed/scenario_2")
FIXTURE_FILE = SCENARIO_DIR / "prediction_fixtures.json"
EVALUATED_MODEL = SCENARIO_DIR / "evaluated_model.json"
REFERENCE_FILE = SCENARIO_DIR / "feature_reference.json"
PLACES_FILE = Path("data/catalogues/locality_centroids.csv")
MODEL_ENV = "EHA_RISK_MODEL_ID"
FIXTURE_MODE = "fixture"
DEFAULT_CLASS_MAPPING = {"0": "No Difficulty", "1": "Access Difficulty"}
FLOAT_FIELDS = ("closest_health_facility_distance_km", "estimated_travel_time_minutes")
INTEGER_FIELDS = ("household_size", "elderly_members", "disabled_members")
MAX_AGGREGATE_RECORDS = 2000
MIN_GROUP_SIZE_FLOOR = 3
AGGREGATION_LEVELS = ("community", "governorate")

HISTORICAL_CONTEXT = {
    "dataset_id": "pcbs_ahss_2003_metadata",
    "title": "Access to Health Services Survey 2003",
    "organization": "Palestinian Central Bureau of Statistics",
    "field_period": "2003-11-15 to 2004-01-07",
    "role": (
        "Defines the survey scope and variable meanings that the feature schema "
        "follows. It is historical and does not describe current access."
    ),
}
BASE_WARNINGS = [
    "The model was trained on synthetic PCBS-compatible records, not on PCBS household microdata.",
    "PCBS AHSS 2003 is historical context (field period 2003-11-15 to 2004-01-07), not current conditions.",
    "estimated_travel_time_minutes is an estimate supplied by the caller, not a live travel time.",
    "A predicted class is a model estimate for decision support, not a clinical or eligibility assessment.",
]
LIMITATIONS = [
    "Predictions describe statistical association in synthetic training data; they do not establish causes of access difficulty.",
    "No PCBS household coordinates exist, so households are never mapped; maps show community-level aggregates only.",
    "Community links come from the caller's community_id. They locate an aggregate, not a household.",
    "Aggregates below the minimum group size are suppressed to avoid unstable or identifying values.",
]
EXPLANATION_LIMITATIONS = [
    "Each contribution is the score change when one feature is replaced by its training-split reference value, with the other features held fixed.",
    "Contributions do not add up to the score and ignore interactions between features.",
    "Contributions are associations learned from synthetic data, not causal effects.",
    "Reference values come from the frozen 70% training split only; the test split was not used.",
]


# --------------------------------------------------------------------------- inputs

def _canonical(features: dict) -> dict:
    out = dict(features)
    for field in FLOAT_FIELDS:
        if isinstance(out.get(field), (int, float)) and not isinstance(out.get(field), bool):
            out[field] = float(out[field])
    return out


def _fixture_key(features: dict) -> str:
    return json.dumps(_canonical(features), sort_keys=True)


def validate_features(features: Any) -> dict:
    """Validate one feature record against the shared prediction-request schema."""
    if not isinstance(features, dict):
        raise ScenarioError("INVALID_FEATURES", "features must be an object of model inputs.")
    request = {"schema_version": SCHEMA_VERSION, "features": features}
    try:
        validate_request(request)
    except ValidationError as exc:
        where = "/".join(str(part) for part in exc.absolute_path) or "features"
        raise ScenarioError("INVALID_FEATURES", f"{where}: {exc.message}") from exc
    except (TypeError, ValueError) as exc:
        raise ScenarioError("INVALID_FEATURES", str(exc)) from exc
    return features


# --------------------------------------------------------------------------- models

class FixturePredictor:
    """Serve stored predictions for known inputs until SCRUM-17 hands off a runtime."""

    def __init__(self, payload: dict):
        self.entry = payload["model"]
        self._scores = {_fixture_key(record["features"]): float(record["score"])
                        for record in payload["records"]}

    def __len__(self):
        return len(self._scores)

    def predict(self, model_id: str, request: dict) -> dict:
        validate_request(request)
        if model_id != self.entry["model_id"]:
            raise ScenarioError("MODEL_UNAVAILABLE", f"No fixture model is registered as {model_id}.")
        score = self._scores.get(_fixture_key(request["features"]))
        if score is None:
            raise ScenarioError(
                "MODEL_UNAVAILABLE",
                "These inputs are not in the prediction fixtures. Choose a registered model to score new inputs.",
            )
        return {
            "schema_version": SCHEMA_VERSION,
            "prediction_id": "fixture-" + hashlib.sha256(
                _fixture_key(request["features"]).encode("utf-8")).hexdigest()[:16],
            "model_id": self.entry["model_id"],
            "model_version": self.entry["model_version"],
            "predicted_class": int(score >= self.entry["threshold"]),
            "score": score,
            "score_method": self.entry["score_method"],
            "data_status": self.entry["data_status"],
            "warnings": ["Fixture prediction stored from a registered model; not live model output."],
        }


@lru_cache(maxsize=4)
def _fixture_payload(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@lru_cache(maxsize=16)
def _artifact_sha256(path: str, size: int, modified_ns: int) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _check_artifact(directory: Path, entry: dict) -> None:
    """Report a missing, unloadable or altered model file as MODEL_UNAVAILABLE.

    RegistryPredictor makes the same checks, but its errors are generic
    ValueErrors that would otherwise surface as PREDICTION_FAILED. A model the
    runtime cannot load is an availability problem, not a scoring failure.
    """
    model_id = entry["model_id"]
    if entry.get("sklearn_version") != sklearn.__version__:
        raise ScenarioError(
            "MODEL_UNAVAILABLE",
            f"{model_id} was saved with scikit-learn {entry.get('sklearn_version')}, "
            f"but the runtime has {sklearn.__version__}.")
    path = Path(directory) / model_id / entry["artifact_file"]
    try:
        stat = path.stat()
    except OSError as exc:
        raise ScenarioError("MODEL_UNAVAILABLE", f"The model file for {model_id} is missing.") from exc
    if _artifact_sha256(str(path), stat.st_size, stat.st_mtime_ns) != entry.get("artifact_sha256"):
        raise ScenarioError("MODEL_UNAVAILABLE",
                            f"The model file for {model_id} does not match its registry checksum.")


def resolve_model(root: Path, model_id: str | None = None):
    """Prefer an explicit override, then the packaged evaluated model, then legacy fixtures."""
    root = Path(root)
    requested = model_id or os.environ.get(MODEL_ENV)
    selection_path = root / EVALUATED_MODEL
    selection = None
    if not requested:
        try:
            selection = json.loads(selection_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            raise ScenarioError("MODEL_UNAVAILABLE", f"Could not read the evaluated GIS model: {exc}") from exc
        else:
            if (not isinstance(selection, dict) or selection.get("schema_version") != SCHEMA_VERSION
                or not isinstance(selection.get("model_id"), str) or not selection["model_id"].strip()
                or selection["model_id"] == FIXTURE_MODE):
                raise ScenarioError("MODEL_UNAVAILABLE", "The evaluated GIS model selection is invalid.")
            requested = selection["model_id"]
    if requested and requested != FIXTURE_MODE:
        directory = root / REGISTRY_DIR
        try:
            registry = load_registry(directory) if directory.is_dir() else {}
        except ValueError as exc:
            raise ScenarioError("MODEL_UNAVAILABLE", f"Model registry is invalid: {exc}") from exc
        entry = registry.get(requested)
        if entry is None or "artifact_file" not in entry:
            raise ScenarioError("MODEL_UNAVAILABLE", f"No runnable model is registered as {requested}.")
        if selection is not None and (
            entry.get("evaluation_stage") != "final_test"
            or entry["artifact_sha256"] != selection.get("artifact_sha256")
            or (entry.get("training_summary") or {}).get("evaluation_comparison_sha256")
            != selection.get("evaluation_comparison_sha256")
        ):
            raise ScenarioError("MODEL_UNAVAILABLE", "The registry entry differs from the evaluated GIS model.")
        _check_artifact(directory, entry)
        return RegistryPredictor(directory), entry, "registry"
    path = root / FIXTURE_FILE
    if not path.is_file():
        raise ScenarioError("MODEL_UNAVAILABLE", "No model_id was given and no prediction fixtures exist.")
    predictor = FixturePredictor(_fixture_payload(str(path)))
    return predictor, predictor.entry, "fixture"


def _score(predictor, entry, features, community_id=None) -> dict:
    request = {"schema_version": SCHEMA_VERSION, "features": features}
    if community_id:
        request["community_id"] = community_id
    try:
        return contract_predict(predictor, entry, request)
    except ScenarioError:
        raise
    except (ValidationError, ValueError, OSError) as exc:
        raise ScenarioError("PREDICTION_FAILED", f"The model could not score the input: {exc}") from exc


def _model_summary(entry: dict, mode: str) -> dict:
    return {
        "model_id": entry["model_id"],
        "model_version": entry.get("model_version"),
        "mode": mode,
        "source_model_id": entry.get("source_model_id", entry["model_id"]),
        "data_status": entry["data_status"],
        "evaluation_stage": entry.get("evaluation_stage"),
        "trained_at": entry.get("trained_at"),
        "trained_at_note": (entry.get("training_summary") or {}).get("training_time_note"),
        "sklearn_version": entry.get("sklearn_version"),
        "score_method": entry["score_method"],
        "threshold": entry["threshold"],
        "class_mapping": entry.get("class_mapping") or DEFAULT_CLASS_MAPPING,
    }


def _mode_warnings(entry: dict, mode: str, response: dict) -> list[str]:
    warnings = list(BASE_WARNINGS)
    if mode == "fixture":
        warnings.append(
            f"Fixture mode: scores are recorded examples from {entry.get('source_model_id')}."
        )
    if (entry.get("training_summary") or {}).get("historical_test_already_seen"):
        warnings.append("Earlier project analysis saw this synthetic test split. "
                        "The final evaluation is not independent validation.")
    if entry["score_method"] != "predict_proba":
        warnings.append("This model returns a decision score, not a probability.")
    for warning in response.get("warnings", []):
        if warning not in warnings:
            warnings.append(warning)
    return warnings


# --------------------------------------------------------------------------- places

@lru_cache(maxsize=4)
def _places(path: str):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    by_place = {row["place_id"]: row for row in rows}
    source_ids = Counter(row["source_place_id"] for row in rows)
    by_source = {row["source_place_id"]: row for row in rows
                 if row["source_place_id"] not in {"", "0"} and source_ids[row["source_place_id"]] == 1}
    return by_place, by_source


def resolve_community(root: Path, community_id: str) -> dict | None:
    by_place, by_source = _places(str(Path(root) / PLACES_FILE))
    key = str(community_id).strip()
    row = by_place.get(key.upper()) or by_source.get(key)
    if row is None:
        return None
    population = row.get("population_2017", "")
    return {
        "place_id": row["place_id"],
        "community_id": row["source_place_id"],
        "community_name_en": row["community_name_en"],
        "governorate": row["governorate"],
        "population_2017": int(population) if population.isdigit() else None,
        "longitude": float(row["longitude"]),
        "latitude": float(row["latitude"]),
        "crs": CRS,
    }


# --------------------------------------------------------------------------- scenario 2

def _prediction_block(entry: dict, response: dict) -> dict:
    mapping = entry.get("class_mapping") or DEFAULT_CLASS_MAPPING
    probability = response["score"] if entry["score_method"] == "predict_proba" else None
    return {
        "predicted_class": response["predicted_class"],
        "predicted_label": mapping.get(str(response["predicted_class"])),
        "probability_access_difficulty": probability,
        "probability_no_difficulty": None if probability is None else 1 - probability,
        "score": response["score"],
        "score_method": response["score_method"],
        "threshold": entry["threshold"],
        "prediction_id": response["prediction_id"],
    }


def predict_risk(root: Path, features: dict, *, community_id: str | None = None,
                 model_id: str | None = None) -> dict:
    """Score one record and return class, probability, provenance and limitations."""
    validate_features(features)
    community = None
    if community_id:
        community = resolve_community(root, community_id)
        if community is None:
            raise ScenarioError("COMMUNITY_NOT_FOUND", f"No catalogue community matches {community_id}.")
    predictor, entry, mode = resolve_model(root, model_id)
    response = _score(predictor, entry, features, community and community["place_id"])
    return {
        "scenario_id": SCENARIO_ID,
        "model": _model_summary(entry, mode),
        "prediction": _prediction_block(entry, response),
        "inputs": _canonical(features),
        "community": community,
        "historical_context": HISTORICAL_CONTEXT,
        "warnings": _mode_warnings(entry, mode, response),
        "limitations": LIMITATIONS,
    }


@lru_cache(maxsize=4)
def _reference(path: str) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ScenarioError("MODEL_UNAVAILABLE", "The feature reference file is missing.") from exc


def _perturbed(features: dict, field: str, reference: Any) -> dict:
    changed = dict(features)
    changed[field] = reference
    if field == "household_size":
        changed[field] = max(reference, features["elderly_members"], features["disabled_members"])
    elif field in ("elderly_members", "disabled_members"):
        changed[field] = min(reference, features["household_size"])
    return changed


def _global_importance(entry: dict) -> dict | None:
    explainability = (entry.get("training_summary") or {}).get("explainability")
    if not explainability:
        return None
    permutation = explainability.get("permutation") or {}
    return {
        "method": permutation.get("method"),
        "scoring": permutation.get("scoring"),
        "features": [
            {"feature": item["feature"], "mean_drop": item["mean_drop"], "std_drop": item.get("std_drop")}
            for item in permutation.get("features", [])
        ],
        "source": ("SCRUM-17 training-fold permutation importance"
                   if entry.get("evaluation_stage") == "final_test"
                   else "SCRUM-13 out-of-fold permutation importance stored with the model"),
    }


def explain_prediction(root: Path, features: dict, *, model_id: str | None = None) -> dict:
    """Explain one prediction by single-feature substitution with training reference values."""
    base = predict_risk(root, features, model_id=model_id)
    predictor, entry, _ = resolve_model(root, model_id)
    reference = _reference(str(Path(root) / REFERENCE_FILE))
    values = reference["values"]
    base_score = base["prediction"]["score"]
    contributions = []
    for field in RAW_FEATURES:
        changed = _perturbed(features, field, values[field])
        if _canonical(changed) == _canonical(features):
            delta, status = 0.0, "at_reference"
        else:
            delta = base_score - _score(predictor, entry, changed)["score"]
            status = "compared"
        contributions.append({
            "feature": field,
            "value": features[field],
            "reference_value": values[field],
            "contribution": delta,
            "direction": ("towards_access_difficulty" if delta > 1e-12
                          else "towards_no_difficulty" if delta < -1e-12 else "no_change"),
            "status": status,
        })
    contributions.sort(key=lambda item: (-abs(item["contribution"]), item["feature"]))
    return {
        **base,
        "explanation": {
            "method": "single_feature_reference_substitution",
            "score_unit": ("probability of class 1" if entry["score_method"] == "predict_proba"
                           else "decision score"),
            "reference": {
                "split": reference["split"],
                "rows": reference["rows"],
                "source_sha256": reference["source_sha256"],
            },
            "contributions": contributions,
            "global_importance": _global_importance(entry),
            "limitations": EXPLANATION_LIMITATIONS,
        },
    }


def aggregate_risk(root: Path, records: list, *, level: str = "community",
                   min_group_size: int = 5, model_id: str | None = None) -> dict:
    """Aggregate per-record predictions to communities or governorates; never map households."""
    if level not in AGGREGATION_LEVELS:
        raise ScenarioError("INVALID_AGGREGATION", "level must be community or governorate.")
    if not isinstance(min_group_size, int) or min_group_size < MIN_GROUP_SIZE_FLOOR:
        raise ScenarioError("INVALID_AGGREGATION",
                            f"min_group_size must be an integer of at least {MIN_GROUP_SIZE_FLOOR}.")
    if not isinstance(records, list) or not records:
        raise ScenarioError("INVALID_RECORDS", "records must be a non-empty list.")
    if len(records) > MAX_AGGREGATE_RECORDS:
        raise ScenarioError("INVALID_RECORDS", f"At most {MAX_AGGREGATE_RECORDS} records are accepted.")

    predictor, entry, mode = resolve_model(root, model_id)
    is_probability = entry["score_method"] == "predict_proba"
    groups: dict[str, list[dict]] = defaultdict(list)
    places: dict[str, dict] = {}
    unmapped = 0
    unmatched: list[str] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict) or "features" not in record:
            raise ScenarioError("INVALID_RECORDS", f"records[{index}] needs a features object.")
        try:
            validate_features(record["features"])
        except ScenarioError as exc:
            raise ScenarioError("INVALID_FEATURES", f"records[{index}]: {exc}") from exc
        community_id = record.get("community_id")
        if not community_id:
            unmapped += 1
            continue
        place = resolve_community(root, community_id)
        if place is None:
            unmatched.append(str(community_id))
            continue
        response = _score(predictor, entry, record["features"], place["place_id"])
        key = place["place_id"] if level == "community" else place["governorate"]
        places.setdefault(key, place)
        groups[key].append(response)

    rows, features = [], []
    suppressed = 0
    for key in sorted(groups):
        responses = groups[key]
        n = len(responses)
        hidden = n < min_group_size
        suppressed += hidden
        difficulty = sum(r["predicted_class"] for r in responses)
        row = {
            "group_id": key,
            "records": n,
            "suppressed": hidden,
            "predicted_access_difficulty": None if hidden else difficulty,
            "share_predicted_access_difficulty": None if hidden else difficulty / n,
            "mean_probability_access_difficulty": (
                None if hidden or not is_probability else sum(r["score"] for r in responses) / n),
        }
        place = places[key]
        if level == "community":
            row.update(community_name_en=place["community_name_en"], governorate=place["governorate"])
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [place["longitude"], place["latitude"]]},
                "properties": {**row, "geometry_role": "community centroid for an aggregate"},
            })
        else:
            row["governorate"] = key
        rows.append(row)

    warnings = _mode_warnings(entry, mode, {})
    if unmapped:
        warnings.append(f"{unmapped} record(s) had no community_id and were scored nowhere on the map.")
    if unmatched:
        warnings.append(f"{len(unmatched)} record(s) referenced unknown community IDs and were excluded.")
    if level == "governorate":
        warnings.append("No governorate boundary layer is packaged; governorate results are a table only.")
    return {
        "scenario_id": SCENARIO_ID,
        "aggregation_level": level,
        "model": _model_summary(entry, mode),
        "crs": CRS,
        "layer": {"type": "FeatureCollection", "features": features},
        "rows": rows,
        "summary": {
            "records_received": len(records),
            "records_scored": sum(len(v) for v in groups.values()),
            "records_without_community": unmapped,
            "records_unknown_community": len(unmatched),
            "unknown_community_ids": sorted(set(unmatched))[:10],
            "groups": len(rows),
            "groups_suppressed": suppressed,
            "min_group_size": min_group_size,
        },
        "historical_context": HISTORICAL_CONTEXT,
        "warnings": warnings,
        "limitations": LIMITATIONS,
    }


# --------------------------------------------------------------------------- build helpers

def _mode_value(values):
    counts = Counter(values)
    best = max(counts.values())
    return sorted((v for v, c in counts.items() if c == best), key=str)[0]


def build_feature_reference(root: Path) -> dict:
    """Compute per-feature reference values from the frozen training split only."""
    from ml.SCRUM6.shared_preprocessing import load_frozen_splits, resolve_data_path, sha256

    root = Path(root)
    data_path = resolve_data_path(root / "data/synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv")
    train, _ = load_frozen_splits(data_path, root / "ml/SCRUM6/outputs")
    values = {}
    for field in RAW_FEATURES:
        column = train[field].tolist()
        if field in FLOAT_FIELDS:
            values[field] = float(round(median(column), 4))
        elif field in INTEGER_FIELDS:
            values[field] = int(round(median(column)))
        else:
            mode = _mode_value(column)
            values[field] = int(mode) if not isinstance(mode, str) else mode
    validate_features(values)
    return {
        "schema_version": SCHEMA_VERSION,
        "split": "train",
        "rows": len(train),
        "method": "median for numeric fields, mode for categorical and binary fields",
        "source_sha256": sha256(data_path),
        "values": values,
    }


FIXTURE_EXAMPLES = [
    {"locality_type": "urban", "physician_clinic_available": 1, "health_center_available": 1,
     "hospital_available": 1, "pharmacy_available": 1, "mobile_clinic_available": 0,
     "closest_health_facility_distance_km": 1.2, "transport_mode": "private_car",
     "estimated_travel_time_minutes": 8.0, "closure_exposure": 0, "household_size": 5,
     "elderly_members": 0, "disabled_members": 0, "health_insurance": 1, "income_band": "middle"},
    {"locality_type": "rural", "physician_clinic_available": 0, "health_center_available": 1,
     "hospital_available": 0, "pharmacy_available": 1, "mobile_clinic_available": 1,
     "closest_health_facility_distance_km": 14.5, "transport_mode": "public_transport",
     "estimated_travel_time_minutes": 55.0, "closure_exposure": 1, "household_size": 7,
     "elderly_members": 2, "disabled_members": 1, "health_insurance": 0, "income_band": "low"},
    {"locality_type": "camp", "physician_clinic_available": 1, "health_center_available": 1,
     "hospital_available": 0, "pharmacy_available": 1, "mobile_clinic_available": 0,
     "closest_health_facility_distance_km": 3.0, "transport_mode": "taxi",
     "estimated_travel_time_minutes": 22.0, "closure_exposure": 1, "household_size": 6,
     "elderly_members": 1, "disabled_members": 0, "health_insurance": 1, "income_band": "low"},
    {"locality_type": "rural", "physician_clinic_available": 0, "health_center_available": 0,
     "hospital_available": 0, "pharmacy_available": 0, "mobile_clinic_available": 1,
     "closest_health_facility_distance_km": 22.0, "transport_mode": "walking",
     "estimated_travel_time_minutes": 90.0, "closure_exposure": 1, "household_size": 4,
     "elderly_members": 1, "disabled_members": 1, "health_insurance": 0, "income_band": "low"},
]


class _RecordingPredictor:
    def __init__(self, inner):
        self.inner = inner
        self.records: dict[str, dict] = {}

    def predict(self, model_id, request):
        response = self.inner.predict(model_id, request)
        self.records[_fixture_key(request["features"])] = {
            "features": _canonical(request["features"]), "score": response["score"]}
        return response


def build_fixtures(root: Path, model_id: str) -> dict:
    """Store fixture scores (examples plus their explanation variants) from a registered model."""
    root = Path(root)
    inner, entry, _ = resolve_model(root, model_id)
    recorder = _RecordingPredictor(inner)
    reference = build_feature_reference(root)["values"]
    for features in FIXTURE_EXAMPLES:
        validate_features(features)
        _score(recorder, entry, features)
        for field in RAW_FEATURES:
            changed = _perturbed(features, field, reference[field])
            if _canonical(changed) != _canonical(features):
                _score(recorder, entry, changed)
    fixture_entry = {
        "model_id": f"fixture-{entry['model_id']}",
        "model_version": entry["model_version"],
        "source_model_id": entry["model_id"],
        "data_status": entry["data_status"],
        "evaluation_stage": entry.get("evaluation_stage"),
        "score_method": entry["score_method"],
        "threshold": entry["threshold"],
        "class_mapping": entry.get("class_mapping") or DEFAULT_CLASS_MAPPING,
        "training_summary": {"explainability": entry.get("training_summary", {}).get("explainability")},
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "Prediction fixtures until the evaluated SCRUM-17 runtime is handed off.",
        "model": fixture_entry,
        "examples": FIXTURE_EXAMPLES,
        "records": sorted(recorder.records.values(), key=lambda r: json.dumps(r["features"], sort_keys=True)),
    }


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("reference", "fixtures"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--model-id")
    args = parser.parse_args(argv)
    if args.command == "reference":
        _write(args.root / REFERENCE_FILE, build_feature_reference(args.root))
    else:
        if not args.model_id:
            parser.error("--model-id is required for fixtures")
        _write(args.root / FIXTURE_FILE, build_fixtures(args.root, args.model_id))


if __name__ == "__main__":
    main()
