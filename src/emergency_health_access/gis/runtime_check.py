"""SCRUM-23: verify that a registered model is served consistently through the GIS backend.

For one registered model this compares, on the same records:

* the Scenario 2 tool logic (``access_risk.predict_risk``, what the MCP tool returns),
* the shared runtime (``RegistryPredictor``, Hamza's SCRUM-14/18 code), and
* the saved pipeline loaded directly from its registry bundle.

It also checks the registry metadata the tools rely on (scikit-learn version,
threshold, class mapping, evaluation stage, training date) and that every
result carries its provenance, historical-context dates and warnings.

Run it after SCRUM-18 registers the evaluated SCRUM-17 model::

    python -m emergency_health_access.gis.runtime_check --model-id <registered id>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import joblib
import sklearn

from emergency_health_access.contracts.model_runtime import load_registry
from emergency_health_access.gis import access_risk
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.runtime.model_predictor import RegistryPredictor
from ml.SCRUM6.shared_preprocessing import prediction_frame

# Random Forest averages its trees across threads, so identical calls can differ
# in the last bit. This is the tolerance the SCRUM-18 registry release uses.
SCORE_TOLERANCE = 1e-12
PROTOCOL_THRESHOLDS = {"predict_proba": 0.5, "decision_function": 0.0}
SYNTHETIC_WARNING = access_risk.BASE_WARNINGS[0]


def _check(name: str, passed: bool, detail: str, *, handoff_only: bool = False) -> dict:
    return {"check": name, "passed": bool(passed), "detail": detail, "handoff_only": handoff_only}


def _pipeline_score(pipeline, entry: dict, features: dict) -> float:
    frame = prediction_frame(features)
    if entry["score_method"] == "decision_function":
        return float(pipeline.decision_function(frame)[0])
    return float(pipeline.predict_proba(frame)[0, 1])


def metadata_checks(entry: dict) -> list[dict]:
    method = entry.get("score_method")
    mapping = entry.get("class_mapping") or {}
    stage = entry.get("evaluation_stage")
    return [
        _check("sklearn_version", entry.get("sklearn_version") == sklearn.__version__,
               f"registry {entry.get('sklearn_version')}, runtime {sklearn.__version__}"),
        _check("protocol_threshold", entry.get("threshold") == PROTOCOL_THRESHOLDS.get(method),
               f"{method} with threshold {entry.get('threshold')}"),
        _check("class_mapping", set(mapping) == {"0", "1"} and all(mapping.values()),
               json.dumps(mapping)),
        _check("training_date", bool(entry.get("trained_at")), " ".join(filter(None, (
            str(entry.get("trained_at")),
            (entry.get("training_summary") or {}).get("training_time_note"))))),
        _check("load_test", entry.get("load_test_status") == "passed",
               str(entry.get("load_test_status"))),
        _check("evaluated_model", stage == "final_test",
               f"evaluation_stage is {stage!r}; the handoff needs the SCRUM-17 final-test model",
               handoff_only=True),
    ]


def parity_checks(root: Path, entry: dict, records: list[dict]) -> list[dict]:
    model_id = entry["model_id"]
    directory = root / access_risk.REGISTRY_DIR
    # Same availability checks the tools make, so a bad model is reported as a
    # coded error instead of failing inside joblib.
    access_risk.resolve_model(root, model_id)
    pipeline = joblib.load(directory / model_id / entry["artifact_file"])
    predictor = RegistryPredictor(directory)
    threshold = entry["threshold"]
    worst, class_mismatches, provenance_problems = 0.0, 0, []
    for index, features in enumerate(records):
        tool = access_risk.predict_risk(root, features, model_id=model_id)
        runtime = predictor.predict(model_id, {"schema_version": "1.0", "features": features})
        direct = _pipeline_score(pipeline, entry, features)
        scores = (tool["prediction"]["score"], runtime["score"], direct)
        worst = max(worst, max(scores) - min(scores))
        classes = {tool["prediction"]["predicted_class"], runtime["predicted_class"],
                   int(direct >= threshold)}
        class_mismatches += len(classes) > 1
        model = tool["model"]
        if (model["mode"] != "registry" or model["model_id"] != model_id
                or model["trained_at"] != entry.get("trained_at")
                or model["threshold"] != threshold):
            provenance_problems.append(f"record {index}: model block differs from the registry")
        if tool["historical_context"]["field_period"] != access_risk.HISTORICAL_CONTEXT["field_period"]:
            provenance_problems.append(f"record {index}: historical-context dates missing")
        if entry.get("data_status") in {"synthetic", "mixed"} and SYNTHETIC_WARNING not in tool["warnings"]:
            provenance_problems.append(f"record {index}: synthetic-data warning missing")

    explanation = access_risk.explain_prediction(root, records[0], model_id=model_id)
    contributions = explanation["explanation"]["contributions"]
    return [
        _check("score_parity", worst <= SCORE_TOLERANCE,
               f"{len(records)} records; largest difference between tool, runtime and pipeline {worst:.3g}"),
        _check("class_parity", class_mismatches == 0, f"{class_mismatches} class mismatch(es)"),
        _check("provenance_fields", not provenance_problems,
               "; ".join(provenance_problems) or "model, dates and warnings present on every record"),
        _check("explanation", len(contributions) == len(access_risk.RAW_FEATURES),
               f"{len(contributions)} contributions for {len(access_risk.RAW_FEATURES)} inputs"),
    ]


def verify_runtime(root: Path, model_id: str, records: list[dict] | None = None) -> dict[str, Any]:
    root = Path(root)
    records = records or access_risk.FIXTURE_EXAMPLES
    registry = load_registry(root / access_risk.REGISTRY_DIR)
    entry = registry.get(model_id)
    if entry is None or "artifact_file" not in entry:
        checks = [_check("registered", False, f"No runnable model is registered as {model_id}.")]
    else:
        checks = [_check("registered", True, f"{model_id} ({entry.get('model_version')})")]
        checks += metadata_checks(entry)
        try:
            checks += parity_checks(root, entry, records)
        except ScenarioError as exc:
            checks.append(_check("served_through_tools", False, f"{exc.code}: {exc}"))
    runtime_ok = all(c["passed"] for c in checks if not c["handoff_only"])
    return {
        "model_id": model_id,
        "records": len(records),
        "runtime_consistent": runtime_ok,
        "ready_for_handoff": runtime_ok and all(c["passed"] for c in checks),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, help="Optional JSON report path.")
    args = parser.parse_args(argv)
    report = verify_runtime(args.root, args.model_id)
    for check in report["checks"]:
        mark = "PASS" if check["passed"] else ("TODO" if check["handoff_only"] else "FAIL")
        print(f"[{mark}] {check['check']}: {check['detail']}")
    print(f"Runtime consistent: {report['runtime_consistent']}; "
          f"ready for handoff: {report['ready_for_handoff']}")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["runtime_consistent"] else 1


if __name__ == "__main__":
    sys.exit(main())
