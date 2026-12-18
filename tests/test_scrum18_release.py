"""SCRUM-18 release checks for the evaluated registry and user-facing flows."""
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import joblib
from streamlit.testing.v1 import AppTest

from emergency_health_access.contracts.model_runtime import load_registry
from emergency_health_access.gis.access_risk import FIXTURE_EXAMPLES, MODEL_ENV, predict_risk
from emergency_health_access.ml.final_evaluation import HANDOFF_PATH, class_one_scores
from emergency_health_access.runtime.evaluated_registry import REGISTRY_REPORT, publish_evaluated_registry
from emergency_health_access.runtime.model_predictor import RegistryPredictor
from ml.SCRUM6.shared_preprocessing import RAW_FEATURES, TARGET, prediction_frame

ROOT = Path(__file__).resolve().parents[1]


def release():
    return json.loads((ROOT / REGISTRY_REPORT).read_text(encoding="utf-8"))


def sample_upload():
    stream = StringIO()
    fields = [*RAW_FEATURES, TARGET]
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerow({**FIXTURE_EXAMPLES[0], TARGET: 0})
    writer.writerow({**FIXTURE_EXAMPLES[1], TARGET: 1})
    writer.writerow({**FIXTURE_EXAMPLES[1], "elderly_members": 99, TARGET: 1})
    return stream.getvalue().encode("utf-8")


class ReleaseRegistryTests(unittest.TestCase):
    def test_five_registered_binaries_match_the_evaluation_and_prediction_contract(self):
        handoff = json.loads((ROOT / HANDOFF_PATH).read_text(encoding="utf-8"))
        registry_dir = ROOT / "artifacts/models"
        entries = load_registry(registry_dir)
        release_index = release()
        self.assertEqual(len(release_index["models"]), 5)
        self.assertEqual(len([model for model in release_index["models"] if model["selected"]]), 1)
        self.assertEqual(set(entries), {row["model_id"] for row in release_index["models"]})
        predictor = RegistryPredictor(registry_dir)
        for row in release_index["models"]:
            with self.subTest(model=row["family"]):
                bundle = registry_dir / row["model_id"]
                artifact = bundle / "pipeline.joblib"
                digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
                source = handoff["models"][row["family"]]
                self.assertEqual(digest, source["pipeline_sha256"])
                self.assertEqual(row["artifact_sha256"], digest)
                self.assertEqual(entries[row["model_id"]]["load_test_status"], "passed")
                self.assertEqual(entries[row["model_id"]]["threshold"], row["threshold"])
                self.assertEqual(entries[row["model_id"]]["evaluation_stage"], "final_test")
                pipeline = joblib.load(ROOT / source["pipeline_path"])
                for features in FIXTURE_EXAMPLES:
                    expected = class_one_scores(pipeline, prediction_frame(features), row["score_method"])[0]
                    response = predictor.predict(row["model_id"], {"schema_version": "1.0", "features": features})
                    self.assertAlmostEqual(response["score"], expected, delta=1e-12)
                    self.assertEqual(response["predicted_class"], int(expected >= row["threshold"]))

    def test_publication_is_idempotent(self):
        self.assertEqual(publish_evaluated_registry(ROOT), release())

    def test_missing_evaluated_artifact_returns_a_clear_error(self):
        selected_id = release()["selected_model_id"]
        model_file = ROOT / "artifacts/models" / selected_id / "model.json"
        with TemporaryDirectory() as temp:
            registry = Path(temp)
            bundle = registry / selected_id
            bundle.mkdir()
            (bundle / "model.json").write_bytes(model_file.read_bytes())
            with self.assertRaisesRegex(ValueError, "Model artifact unavailable"):
                RegistryPredictor(registry).predict(selected_id, {
                    "schema_version": "1.0", "features": FIXTURE_EXAMPLES[0],
                })


class ReleaseDashboardTests(unittest.TestCase):
    def test_packaged_data_valid_upload_invalid_upload_and_recovery(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception)
        app.sidebar.radio[1].set_value("Data Explorer").run()
        self.assertIn("Select this dataset", [button.label for button in app.button])
        next(r for r in app.radio if r.label == "Dataset source").set_value("Upload household CSV").run()
        app.file_uploader[0].set_value(("synthetic-test.csv", sample_upload(), "text/csv")).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertTrue(any("1 invalid rows" in message.value for message in app.markdown))
        self.assertTrue(any("Raw: 3 rows" in message.value for message in app.markdown))
        app.file_uploader[0].set_value(("invalid.csv", b"wrong,columns\n1,2\n", "text/csv")).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Missing household columns" in error.value for error in app.error))
        app.file_uploader[0].set_value(("synthetic-test.csv", sample_upload(), "text/csv")).run()
        self.assertFalse(app.error)

    @patch.dict("os.environ", {MODEL_ENV: ""})
    def test_manual_form_uses_evaluated_winner_and_matches_gis(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        app.sidebar.radio[1].set_value("Registry & Prediction").run()
        selected = release()["selected_model_id"]
        self.assertEqual(app.selectbox[0].value, selected)
        self.assertEqual(len([choice for choice in app.selectbox[0].options if "scrum17" in choice]), 5)
        old = next(box.value for box in app.number_input if box.label == "Elderly members")
        next(box for box in app.number_input if box.label == "Elderly members").set_value(99)
        next(button for button in app.button if button.label == "Run prediction").click().run()
        self.assertIsNone(app.session_state.selections.response)
        self.assertTrue(any("exceeds household_size" in error.value for error in app.error))
        next(box for box in app.number_input if box.label == "Elderly members").set_value(old)
        next(button for button in app.button if button.label == "Run prediction").click().run()
        response = app.session_state.selections.response
        request = app.session_state.selections.request
        self.assertEqual(response["model_id"], selected)
        risk = predict_risk(ROOT, request["features"])
        self.assertEqual(risk["model"]["model_id"], response["model_id"])
        self.assertEqual(risk["prediction"]["score"], response["score"])
        self.assertEqual(risk["prediction"]["predicted_class"], response["predicted_class"])
