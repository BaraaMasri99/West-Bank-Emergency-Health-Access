"""Exercise the versioned registry with fitted, disposable pipelines."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd
from sklearn.svm import SVC
from streamlit.testing.v1 import AppTest

from ml.SCRUM6.shared_preprocessing import prediction_frame
from ml.SCRUM7.cv_engine import build_pipeline
from emergency_health_access.contracts.model_runtime import load_registry, schema
from emergency_health_access.runtime.model_predictor import RegistryPredictor, save_model
from tests.ui.test_app_shell import sample_request


class ModelPredictorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = sample_request()
        features = cls.request["features"]
        rows = [dict(features, estimated_travel_time_minutes=i * 10) for i in range(4)]
        X = pd.concat([prediction_frame(row) for row in rows], ignore_index=True)
        cls.pipeline = build_pipeline(SVC(kernel="linear")).fit(X, [0, 0, 1, 1])
        cls.metadata = {
            "data_status": "synthetic",
            "class_mapping": {"0": "No difficulty", "1": "Difficulty"},
            "score_method": "decision_function",
            "threshold": 0.0,
            "metrics": {"f1_mean": 0.8},
            "feature_names": ["Travel time"],
            "evaluation_stage": "training_cv",
        }

    def publish(self, directory):
        return save_model(directory, model_name="svm", pipeline=self.pipeline,
                          metadata=self.metadata, sample_request=self.request)

    def test_versioned_artifacts_round_trip_and_return_the_decision_margin(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            first = self.publish(directory)
            second = self.publish(directory)
            self.assertNotEqual(first["model_version"], second["model_version"])
            self.assertEqual(set(load_registry(directory)), {first["model_id"], second["model_id"]})
            self.assertEqual(first["load_test_status"], "passed")
            response = RegistryPredictor(directory).predict(first["model_id"], self.request)
            expected = self.pipeline.decision_function(prediction_frame(self.request["features"]))[0]
            self.assertAlmostEqual(response["score"], expected)
            self.assertEqual(response["predicted_class"], int(expected >= 0))
            self.assertEqual(response["model_version"], first["model_version"])
            self.assertTrue(response["warnings"])

    def test_missing_model_missing_file_and_corrupt_artifact(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            predictor = RegistryPredictor(directory)
            with self.assertRaisesRegex(ValueError, "No runnable model"):
                predictor.predict("unknown", self.request)
            entry = self.publish(directory)
            artifact = directory / entry["model_id"] / entry["artifact_file"]
            artifact.unlink()
            with self.assertRaisesRegex(ValueError, "artifact unavailable"):
                predictor.predict(entry["model_id"], self.request)
            artifact.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                predictor.predict(entry["model_id"], self.request)

    def test_manual_form_uses_registry_and_shared_runtime(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "artifacts/models"
            entry = self.publish(directory)
            app = AppTest.from_string(
                "from pathlib import Path\n"
                "from emergency_health_access.runtime.model_predictor import RegistryPredictor\n"
                "from emergency_health_access.ui.shell import render\n"
                f"root = Path({str(root)!r})\n"
                "render(root, predictor=RegistryPredictor(root / 'artifacts/models'))\n",
                default_timeout=30,
            ).run()
            app.sidebar.radio[1].set_value("Registry & Prediction").run()
            app.selectbox[0].set_value(entry["model_id"]).run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            response = app.session_state.selections.response
            self.assertEqual(response["model_id"], entry["model_id"])
            self.assertEqual(response["schema_version"],
                             schema("prediction_response")["properties"]["schema_version"]["const"])
            expected = RegistryPredictor(directory).predict(entry["model_id"], self.request)
            self.assertEqual(response["predicted_class"], expected["predicted_class"])
            self.assertEqual(response["score"], expected["score"])
