"""Parity checks between evaluation, persistence and the deployed runtime.

These checks support the SCRUM-13 handoff: the probabilities and labels a
pipeline produces in memory must be identical after a joblib round trip and
when served through the shared ``RegistryPredictor``, and the readable feature
names reported on the results page must be index-aligned with the fitted
preprocessor's output. All checks use training-partition rows only.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.SCRUM6.shared_preprocessing import FEATURES, RAW_FEATURES, prediction_frame
from emergency_health_access.ml.evaluation import recover_feature_names


def _labels(probabilities: np.ndarray, threshold: float) -> np.ndarray:
    # Same rule as the runtime and the evaluation: a score equal to the
    # threshold is class 1.
    return (probabilities >= threshold).astype(int)


def persistence_parity(pipeline, X: pd.DataFrame, threshold: float) -> dict[str, Any]:
    """Compare class-1 probabilities and labels before and after a joblib round trip."""
    buffer = BytesIO()
    joblib.dump(pipeline, buffer)
    buffer.seek(0)
    reloaded = joblib.load(buffer)

    before = pipeline.predict_proba(X)[:, 1]
    after = reloaded.predict_proba(X)[:, 1]
    report = {
        "rows": int(len(X)),
        "max_abs_probability_difference": float(np.max(np.abs(before - after))),
        "label_mismatches": int(np.sum(_labels(before, threshold) != _labels(after, threshold))),
        # Informational: the estimator's own predict() uses argmax, which sends an
        # exact 0.5 tie to class 0. The runtime threshold rule is authoritative.
        "predict_vs_threshold_rule_mismatches": int(
            np.sum(pipeline.predict(X) != _labels(before, threshold))
        ),
    }
    report["passed"] = (
        report["max_abs_probability_difference"] == 0.0 and report["label_mismatches"] == 0
    )
    return report


def feature_name_parity(pipeline, readable_names: list[str]) -> dict[str, Any]:
    """Check that readable names match the fitted preprocessor's output order."""
    transformed = list(pipeline.named_steps["preprocessing"].get_feature_names_out())
    expected = recover_feature_names(transformed, FEATURES)
    model_inputs = int(pipeline.named_steps["model"].n_features_in_)
    report = {
        "transformed_count": len(transformed),
        "model_input_count": model_inputs,
        "readable_count": len(readable_names),
        "pipeline_input_features": list(pipeline.feature_names_in_),
    }
    report["passed"] = (
        list(readable_names) == expected
        and len(transformed) == model_inputs
        and list(pipeline.feature_names_in_) == FEATURES
    )
    return report


def runtime_parity(
    entry: dict[str, Any], pipeline, registry_dir: Path, X: pd.DataFrame
) -> dict[str, Any]:
    """Serve each row through the shared runtime and compare with the in-memory pipeline."""
    # Imported here so the evaluation helpers do not require the app runtime.
    from emergency_health_access.runtime.model_predictor import RegistryPredictor

    predictor = RegistryPredictor(registry_dir)
    threshold = entry["threshold"]
    score_differences = []
    class_mismatches = 0
    for features in X.loc[:, RAW_FEATURES].to_dict("records"):
        request = {"schema_version": entry["feature_schema_version"], "features": features}
        response = predictor.predict(entry["model_id"], request)
        expected = float(pipeline.predict_proba(prediction_frame(features))[0, 1])
        score_differences.append(abs(response["score"] - expected))
        class_mismatches += response["predicted_class"] != int(expected >= threshold)
    report = {
        "rows": int(len(X)),
        "max_abs_score_difference": float(max(score_differences)),
        "class_mismatches": int(class_mismatches),
    }
    report["passed"] = report["max_abs_score_difference"] == 0.0 and class_mismatches == 0
    return report
