"""Scenario 2: schema validation, prediction, explanation and aggregation."""
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import pandas as pd
from sklearn.linear_model import LogisticRegression

from emergency_health_access.gis import access_risk
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.runtime.model_predictor import RegistryPredictor, save_model
from ml.SCRUM6.shared_preprocessing import RAW_FEATURES, prediction_frame
from ml.SCRUM7.cv_engine import build_pipeline

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = access_risk.FIXTURE_EXAMPLES
PLACE_ID = "WB_PLACE_PRCS_0_0EA3380D26"  # An Nabi Musa (Jericho)


def _no_env():
    return mock.patch.dict("os.environ", {access_risk.MODEL_ENV: access_risk.FIXTURE_MODE})


class ValidationTests(unittest.TestCase):
    def test_valid_example_passes(self):
        self.assertIs(access_risk.validate_features(EXAMPLES[0]), EXAMPLES[0])

    def test_missing_unknown_and_inconsistent_inputs_are_rejected(self):
        missing = {k: v for k, v in EXAMPLES[0].items() if k != "income_band"}
        extra = dict(EXAMPLES[0], gps_location="31.9,35.2")
        wrong_enum = dict(EXAMPLES[0], transport_mode="helicopter")
        inconsistent = dict(EXAMPLES[0], household_size=1, elderly_members=3)
        for features in (missing, extra, wrong_enum, inconsistent, "not an object"):
            with self.subTest(features=str(features)[:40]):
                with self.assertRaises(ScenarioError) as caught:
                    access_risk.validate_features(features)
                self.assertEqual(caught.exception.code, "INVALID_FEATURES")


class FixtureModeTests(unittest.TestCase):
    def setUp(self):
        patcher = _no_env()
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_fixture_prediction_returns_class_probability_and_warnings(self):
        result = access_risk.predict_risk(ROOT, EXAMPLES[1])
        prediction = result["prediction"]
        self.assertEqual(result["model"]["mode"], "fixture")
        self.assertEqual(prediction["predicted_class"], int(prediction["score"] >= 0.5))
        self.assertAlmostEqual(prediction["probability_access_difficulty"]
                               + prediction["probability_no_difficulty"], 1.0)
        self.assertIn(prediction["predicted_label"], result["model"]["class_mapping"].values())
        self.assertTrue(any("Fixture mode" in w for w in result["warnings"]))
        self.assertTrue(any("not a live travel time" in w for w in result["warnings"]))
        self.assertEqual(result["historical_context"]["field_period"], "2003-11-15 to 2004-01-07")

    def test_fixture_scores_match_the_stored_records(self):
        payload = json.loads((ROOT / access_risk.FIXTURE_FILE).read_text(encoding="utf-8"))
        stored = {access_risk._fixture_key(r["features"]): r["score"] for r in payload["records"]}
        for example in EXAMPLES:
            result = access_risk.predict_risk(ROOT, example)
            self.assertEqual(result["prediction"]["score"], stored[access_risk._fixture_key(example)])

    def test_unknown_input_in_fixture_mode_is_model_unavailable(self):
        with self.assertRaises(ScenarioError) as caught:
            access_risk.predict_risk(ROOT, dict(EXAMPLES[0], household_size=9))
        self.assertEqual(caught.exception.code, "MODEL_UNAVAILABLE")

    def test_community_link_resolves_place_or_source_id_and_rejects_unknown(self):
        result = access_risk.predict_risk(ROOT, EXAMPLES[0], community_id=PLACE_ID)
        self.assertEqual(result["community"]["place_id"], PLACE_ID)
        self.assertEqual(result["community"]["crs"], "EPSG:4326")
        with self.assertRaises(ScenarioError) as caught:
            access_risk.predict_risk(ROOT, EXAMPLES[0], community_id="nowhere")
        self.assertEqual(caught.exception.code, "COMMUNITY_NOT_FOUND")

    def test_explanation_covers_every_feature_and_is_consistent(self):
        result = access_risk.explain_prediction(ROOT, EXAMPLES[1])
        explanation = result["explanation"]
        contributions = {c["feature"]: c for c in explanation["contributions"]}
        self.assertEqual(set(contributions), set(RAW_FEATURES))
        reference = json.loads((ROOT / access_risk.REFERENCE_FILE).read_text())["values"]
        for field, item in contributions.items():
            if EXAMPLES[1][field] == reference[field]:
                self.assertEqual(item["status"], "at_reference")
                self.assertEqual(item["contribution"], 0.0)
        magnitudes = [abs(c["contribution"]) for c in explanation["contributions"]]
        self.assertEqual(magnitudes, sorted(magnitudes, reverse=True))
        self.assertEqual(explanation["reference"]["split"], "train")
        self.assertTrue(explanation["global_importance"]["features"])
        self.assertTrue(any("causal" in text for text in explanation["limitations"]))

    def test_community_aggregates_suppress_small_groups_and_never_map_households(self):
        other = "WB_PLACE_PRCS_0_86AE48BB8B"
        records = ([{"community_id": PLACE_ID, "features": EXAMPLES[i % 4]} for i in range(6)]
                   + [{"community_id": other, "features": EXAMPLES[0]}] * 2
                   + [{"features": EXAMPLES[1]}, {"community_id": "missing", "features": EXAMPLES[2]}])
        result = access_risk.aggregate_risk(ROOT, records, min_group_size=5)
        rows = {row["group_id"]: row for row in result["rows"]}
        self.assertEqual(rows[PLACE_ID]["records"], 6)
        self.assertFalse(rows[PLACE_ID]["suppressed"])
        self.assertIsNotNone(rows[PLACE_ID]["mean_probability_access_difficulty"])
        self.assertTrue(rows[other]["suppressed"])
        self.assertIsNone(rows[other]["share_predicted_access_difficulty"])
        summary = result["summary"]
        self.assertEqual((summary["records_scored"], summary["records_without_community"],
                          summary["records_unknown_community"], summary["groups_suppressed"]),
                         (8, 1, 1, 1))
        self.assertEqual(len(result["layer"]["features"]), 2)
        for feature in result["layer"]["features"]:
            self.assertEqual(feature["geometry"]["type"], "Point")
            self.assertIn("community centroid", feature["properties"]["geometry_role"])

    def test_governorate_level_is_a_table_and_bad_settings_are_rejected(self):
        records = [{"community_id": PLACE_ID, "features": EXAMPLES[0]}] * 3
        result = access_risk.aggregate_risk(ROOT, records, level="governorate", min_group_size=3)
        self.assertEqual(result["rows"][0]["governorate"], "Jericho")
        self.assertEqual(result["layer"]["features"], [])
        for kwargs, code in (({"level": "household"}, "INVALID_AGGREGATION"),
                             ({"min_group_size": 1}, "INVALID_AGGREGATION")):
            with self.assertRaises(ScenarioError) as caught:
                access_risk.aggregate_risk(ROOT, records, **kwargs)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(ScenarioError) as caught:
            access_risk.aggregate_risk(ROOT, [])
        self.assertEqual(caught.exception.code, "INVALID_RECORDS")


class RegistryModeTests(unittest.TestCase):
    """Use a disposable registered pipeline to exercise the real SCRUM-14 runtime path."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        for relative in (access_risk.PLACES_FILE, access_risk.REFERENCE_FILE):
            target = cls.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / relative, target)
        rows = [dict(example, estimated_travel_time_minutes=float(t))
                for example in EXAMPLES for t in (5, 15, 40, 80)]
        X = pd.concat([prediction_frame(row) for row in rows], ignore_index=True)
        y = [int(row["estimated_travel_time_minutes"] >= 30) for row in rows]
        cls.pipeline = build_pipeline(LogisticRegression(max_iter=1000)).fit(X, y)
        cls.entry = save_model(
            cls.root / access_risk.REGISTRY_DIR, model_name="logistic-fixture", pipeline=cls.pipeline,
            metadata={"data_status": "synthetic", "class_mapping": {"0": "No", "1": "Yes"},
                      "score_method": "predict_proba", "threshold": 0.5, "metrics": {"f1_mean": 1.0},
                      "feature_names": ["travel"], "evaluation_stage": "training_cv"},
            sample_request={"schema_version": "1.0", "features": EXAMPLES[0]})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_registry_prediction_matches_the_saved_pipeline(self):
        features = dict(EXAMPLES[2], estimated_travel_time_minutes=33.0)
        result = access_risk.predict_risk(self.root, features, model_id=self.entry["model_id"])
        expected = self.pipeline.predict_proba(prediction_frame(features))[0, 1]
        self.assertEqual(result["model"]["mode"], "registry")
        self.assertAlmostEqual(result["prediction"]["score"], expected)

    def test_environment_variable_selects_the_registered_model(self):
        with mock.patch.dict("os.environ", {access_risk.MODEL_ENV: self.entry["model_id"]}):
            result = access_risk.predict_risk(self.root, EXAMPLES[3])
        self.assertEqual(result["model"]["model_id"], self.entry["model_id"])

    def test_explanation_contribution_equals_single_feature_substitution(self):
        features = dict(EXAMPLES[1])
        result = access_risk.explain_prediction(self.root, features, model_id=self.entry["model_id"])
        item = next(c for c in result["explanation"]["contributions"]
                    if c["feature"] == "estimated_travel_time_minutes")
        changed = dict(features, estimated_travel_time_minutes=item["reference_value"])
        score = RegistryPredictor(self.root / access_risk.REGISTRY_DIR).predict(
            self.entry["model_id"], {"schema_version": "1.0", "features": changed})["score"]
        self.assertAlmostEqual(item["contribution"], result["prediction"]["score"] - score)
        self.assertEqual(item["direction"], "towards_access_difficulty")
        self.assertIsNone(result["explanation"]["global_importance"])

    def test_unknown_model_id_is_model_unavailable(self):
        with self.assertRaises(ScenarioError) as caught:
            access_risk.predict_risk(self.root, EXAMPLES[0], model_id="missing-model")
        self.assertEqual(caught.exception.code, "MODEL_UNAVAILABLE")


class ReferenceTests(unittest.TestCase):
    def test_stored_reference_is_reproducible_from_the_training_split(self):
        stored = json.loads((ROOT / access_risk.REFERENCE_FILE).read_text(encoding="utf-8"))
        rebuilt = access_risk.build_feature_reference(ROOT)
        self.assertEqual(stored["values"], rebuilt["values"])
        self.assertEqual(stored["rows"], 2283)
        self.assertEqual(stored["split"], "train")


if __name__ == "__main__":
    unittest.main()
