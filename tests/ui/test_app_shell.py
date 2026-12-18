"""Regression coverage for the shared app shell and runtime handoff."""
import copy
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from jsonschema.exceptions import ValidationError
from streamlit.testing.v1 import AppTest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from emergency_health_access.contracts.model_runtime import (
    load_registry, predict, schema, validate_request,
)
from emergency_health_access.ui.shell import Selections


def sample_request():
    specs = schema("prediction_request")["properties"]["features"]["properties"]
    return {"schema_version": "1.0", "features": {
        name: spec["enum"][0] if "enum" in spec else spec["minimum"]
        for name, spec in specs.items()
    }}


ENTRY = {
    "schema_version": "1.0", "model_id": "svm-test", "data_status": "synthetic",
    "class_mapping": {"0": "no difficulty", "1": "difficulty"},
    "score_method": "decision_function", "threshold": 0,
    "metrics": {"average_precision": 0.6}, "feature_names": ["Household size"],
}


class AppShellTest(unittest.TestCase):
    def test_page_navigation_and_session_selections(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Overview")
        app.sidebar.radio[1].set_value("Data Explorer").run()
        app.button[0].click().run()
        self.assertTrue(app.session_state.selections.dataset_id)
        for page in ("Training & Tuning", "Results & Explainability", "Registry & Prediction"):
            app.sidebar.radio[1].set_value(page).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, page)
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        app.sidebar.radio[0].set_value("GIS").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "GIS Assistant")
        self.assertTrue(app.session_state.selections.gis_source_id)
        app.sidebar.radio[0].set_value("Machine Learning").run()
        self.assertEqual(app.title[0].value, "Registry & Prediction")
        self.assertEqual(app.session_state.selections.request, sample_request())

    def test_request_validation(self):
        sample = sample_request()
        validate_request(sample)
        bad_count = copy.deepcopy(sample)
        bad_count["features"]["elderly_members"] = 2
        with self.assertRaisesRegex(ValueError, "household_size"):
            validate_request(bad_count)
        nonfinite = copy.deepcopy(sample)
        nonfinite["features"]["estimated_travel_time_minutes"] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite"):
            validate_request(nonfinite)
        del sample["features"]["income_band"]
        with self.assertRaises(ValidationError):
            validate_request(sample)

    def test_registry_and_adapter_round_trip(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "svm.json").write_text(json.dumps(ENTRY), encoding="utf-8")
            entry = load_registry(path)[ENTRY["model_id"]]
            (path / "duplicate.json").write_text(json.dumps(ENTRY), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate model ID"):
                load_registry(path)

        class TestPredictor:
            def predict(self, model_id, request):
                return {"schema_version": "1.0", "prediction_id": "fixture-1",
                        "model_id": model_id, "predicted_class": 1,
                        "data_status": "synthetic", "warnings": ["Synthetic data"]}

        response = predict(TestPredictor(), entry, sample_request())
        self.assertEqual(response["predicted_class"], 1)
        selection = Selections(model_id=entry["model_id"], response=response)
        selection.select_model("another-model")
        self.assertIsNone(selection.response)
        with self.assertRaisesRegex(ValueError, "data status"):
            predict(TestPredictor(), dict(entry, data_status="real"), sample_request())

    def test_svm_grid_keeps_kernel_parameters_and_split_separate(self):
        config = yaml.safe_load((ROOT / "config/models/svm.yaml").read_text())
        self.assertEqual(config["split"]["proportions"], [0.7, 0.3])
        self.assertEqual(config["cross_validation"]["random_state"], 42)
        linear, rbf, poly = config["param_grid"]
        self.assertEqual([grid["model__kernel"][0] for grid in (linear, rbf, poly)],
                         ["linear", "rbf", "poly"])
        self.assertNotIn("model__gamma", linear)
        self.assertNotIn("model__degree", rbf)
        self.assertIn("model__degree", poly)


    def test_frozen_svm_manifest_preserves_disjoint_stratified_partitions(self):
        config = yaml.safe_load((ROOT / "config/models/svm.yaml").read_text())
        manifest = ROOT / config["split"]["manifest"]
        with manifest.open(newline="", encoding="utf-8") as source:
            rows = list(csv.DictReader(source))
        ids = {row["synthetic_household_id"] for row in rows}
        self.assertEqual(len(rows), len(ids))
        self.assertEqual({row["split"] for row in rows}, {"train", "test"})

        dataset = ROOT / "data/synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv"
        with dataset.open(newline="", encoding="utf-8") as source:
            targets = {row["synthetic_household_id"]: row["health_access_difficulty"]
                       for row in csv.DictReader(source)}
        train = [targets[row["synthetic_household_id"]] for row in rows if row["split"] == "train"]
        test = [targets[row["synthetic_household_id"]] for row in rows if row["split"] == "test"]
        self.assertEqual((len(train), len(test)), (2283, 979))
        self.assertEqual((train.count("1"), test.count("1")), (1114, 477))
