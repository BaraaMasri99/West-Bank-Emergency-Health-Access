"""Final M1 contract checks. No training or final-test scoring."""
import copy
import json
from pathlib import Path
import unittest

import joblib
import numpy as np
import pandas as pd
from jsonschema.exceptions import ValidationError

from ml.SCRUM6 import shared_preprocessing as shared
from ml.SCRUM6.tests.test_shared_preprocessing import example
from ml.SCRUM7 import cv_engine
from src.emergency_health_access.contracts.model_runtime import validate_request
from src.emergency_health_access.ui.explorer_data import audit, read_upload

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "ml/SCRUM12/outputs/gaussian_nb_verified"


class FinalM1Tests(unittest.TestCase):
    def test_all_required_fields_rejected_when_missing_or_null(self):
        for field in shared.RAW_FEATURES:
            for missing in (True, False):
                record = example()
                if missing:
                    del record[field]
                else:
                    record[field] = None
                for validator in (shared.validate_input,
                                  lambda r: validate_request({"schema_version": "1.0", "features": r})):
                    with self.subTest(field=field, missing=missing, validator=validator):
                        with self.assertRaises((ValueError, ValidationError)):
                            validator(record)

    def test_runtime_and_shared_contract_agree_on_invalid_values(self):
        changes = [{field: 2} for field in shared.BINARY]
        changes += [{field: -1} for field in (
            "closest_health_facility_distance_km", "estimated_travel_time_minutes",
            "elderly_members", "disabled_members")]
        changes += [dict(household_size=0), dict(household_size=1.5),
                    dict(elderly_members=5), dict(disabled_members=5),
                    dict(income_band="unknown"), dict(locality_type="unknown"),
                    dict(transport_mode="unknown"), dict(health_insurance=True),
                    dict(estimated_travel_time_minutes=float("nan")),
                    dict(closest_health_facility_distance_km=float("inf")),
                    dict(health_access_difficulty=1)]
        for change in changes:
            record = dict(example(), **change)
            with self.subTest(change=change):
                with self.assertRaises((ValueError, ValidationError)):
                    shared.validate_input(record)
                with self.assertRaises((ValueError, ValidationError)):
                    validate_request({"schema_version": "1.0", "features": record})
        # Vulnerability groups may overlap: their sum need not fit household size.
        record = dict(example(), elderly_members=4, disabled_members=4)
        shared.validate_input(record)
        validate_request({"schema_version": "1.0", "features": record})

    def test_saved_fit_statistics_match_training_only(self):
        model = joblib.load(OUTPUT / "gaussian_nb.joblib")
        X, y = cv_engine.load_training_data()
        transformer, classifier = model.steps[0][1], model.steps[1][1]
        transformed = transformer.transform(X)
        np.testing.assert_array_equal(classifier.class_count_, [(y == c).sum() for c in (0, 1)])
        for c in (0, 1):
            values = transformed[y.to_numpy() == c]
            np.testing.assert_allclose(classifier.theta_[c], values.mean(axis=0), rtol=1e-12, atol=1e-12)
            np.testing.assert_allclose(classifier.var_[c], values.var(axis=0) + classifier.epsilon_, rtol=1e-12, atol=1e-12)
        scale = transformer.named_transformers_["numerical"].named_steps["scale"]
        np.testing.assert_allclose(scale.center_, X[shared.NUMERICAL].median().to_numpy())
        self.assertEqual(list(model.feature_names_in_), shared.FEATURES)

    def test_recorded_cv_and_handoff_agree(self):
        result = json.loads((OUTPUT / "gaussian_nb_results.json").read_text())
        handoff = json.loads((OUTPUT / "handoff.json").read_text())
        for metric in ("accuracy_mean", "accuracy_std", "f1_mean", "f1_std"):
            self.assertEqual(result[metric], handoff["baseline"][metric])
        self.assertEqual(result["best_params"], {"model__var_smoothing": 1e-12})
        self.assertTrue(handoff["synthetic"])
        self.assertTrue(handoff["historical_test_already_seen"])
        self.assertFalse(handoff["final_test_evaluated"])

    def test_upload_duplicate_ids_missing_and_invalid_target(self):
        rows = [dict(example(), synthetic_household_id=f"demo-{i}", health_access_difficulty=i % 2)
                for i in range(5)]
        rows[1][shared.ID] = rows[0][shared.ID]
        rows[2]["income_band"] = None
        rows[3][shared.TARGET] = 2
        frame = read_upload(pd.DataFrame(rows).to_csv(index=False).encode())
        original = copy.deepcopy(frame)
        reasons = audit(frame)
        self.assertEqual(reasons.tolist(), ["Missing or repeated household ID"] * 2 +
                         ["Missing predictor", "Target must be 0 or 1", ""])
        pd.testing.assert_frame_equal(frame, original)


if __name__ == "__main__":
    unittest.main()
