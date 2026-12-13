import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import joblib
import numpy as np
import pandas as pd
from jsonschema.exceptions import ValidationError
from scipy.sparse import issparse
from streamlit.testing.v1 import AppTest

from ml.SCRUM6 import shared_preprocessing as shared
from ml.SCRUM12 import naive_bayes as nb
from src.emergency_health_access.ui.explorer_data import MAX_BYTES, audit, read_upload, target_counts

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "ml/SCRUM12/outputs/gaussian_nb_verified"


class ExplorerTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.read_csv(shared.resolve_data_path(), nrows=3)

    def test_upload_quality_and_target_mapping(self):
        self.frame[shared.TARGET] = [0, 1, 7]
        self.frame.loc[0, "transport_mode"] = "boat"
        self.frame.loc[1, "income_band"] = None
        before = shared.sha256(shared.resolve_data_path())
        result = read_upload(self.frame.to_csv(index=False).encode())
        self.assertEqual(target_counts(result).to_dict(), {"No difficulty": 1, "Difficulty": 1})
        issues = audit(result).tolist()
        self.assertIn("transport_mode", issues[0])
        self.assertEqual(issues[1:], ["Missing predictor", "Target must be 0 or 1"])
        self.assertEqual(shared.sha256(shared.resolve_data_path()), before)

    def test_reject_bad_csv(self):
        valid = self.frame.to_csv(index=False).encode()
        for payload in (b"", b"\xff", b"x,x\n1,2", b"unexpected\nfield",
                        valid + b'x,"unfinished', valid + b"x,y\n", b"a" * (MAX_BYTES + 1)):
            with self.subTest(prefix=payload[:8]), self.assertRaises(ValueError):
                read_upload(payload)

    def test_navigation_upload_preview(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
        app.button[0].click().run()
        selected = app.session_state.selections.dataset_id
        next(w for w in app.radio if w.label == "Explore rows").set_value("Cleaned").run()
        self.assertTrue(any("3,262" in w.value for w in app.markdown))
        next(w for w in app.radio if w.label == "Dataset source").set_value("Upload household CSV").run()
        protected = [shared.resolve_data_path(), shared.FOUNDATIONS_DIR / "outputs/split_manifest.csv",
                     OUTPUT / "gaussian_nb.joblib"]
        hashes = [shared.sha256(path) for path in protected]
        app.file_uploader[0].set_value(("broken.csv", b"x,y\n1,2", "text/csv")).run()
        self.assertIn("Missing household columns", app.error[0].value)
        payload = self.frame.to_csv(index=False).encode()
        app.file_uploader[0].set_value(("households.csv", payload, "text/csv")).run()
        self.assertFalse(app.error)
        self.assertTrue(any("Raw: 3 rows" in w.value for w in app.markdown))
        self.assertEqual(hashes, [shared.sha256(path) for path in protected])
        self.assertEqual(app.session_state.selections.dataset_id, selected)
        self.assertFalse(app.exception)


class ModelTests(unittest.TestCase):
    def test_pinned_manifest_and_training_folds(self):
        path = shared.FOUNDATIONS_DIR / "outputs/split_manifest.csv"
        self.assertEqual(shared.sha256(path), nb.SPLIT_HASH)
        manifest = pd.read_csv(path)
        self.assertTrue(manifest[shared.ID].is_unique)
        self.assertEqual(manifest["split"].value_counts().to_dict(), {"train": 2283, "test": 979})
        ids = manifest.loc[manifest["split"].eq("train"), shared.ID]
        raw = pd.read_csv(shared.resolve_data_path()).set_index(shared.ID)
        X, y = nb.engine.load_training_data()
        pd.testing.assert_frame_equal(X[shared.RAW_FEATURES], raw.loc[ids, shared.RAW_FEATURES].reset_index(drop=True))
        folds = nb.engine.make_cv_splits(X, y)
        settings = json.loads((OUTPUT / "gaussian_nb_results.json").read_text())["experiment_settings"]
        self.assertEqual(nb.engine.get_folds_hash(folds), settings["folds_hash"])

    def test_handoff_and_prediction(self):
        info = json.loads((OUTPUT / "handoff.json").read_text())
        self.assertEqual(info["manifest_sha256"], nb.SPLIT_HASH)
        path = OUTPUT / "gaussian_nb.joblib"
        self.assertEqual(shared.sha256(path), info["model_sha256"])
        model = joblib.load(path)
        sample = pd.read_csv(shared.resolve_data_path(), nrows=1)[shared.RAW_FEATURES].iloc[0].to_dict()
        X = shared.prediction_frame(sample)
        self.assertEqual(X.iloc[0]["available_facility_types"], sum(sample[c] for c in shared.FACILITY_COLUMNS))
        self.assertEqual(X.columns.tolist(), list(model.feature_names_in_))
        with self.assertRaises(ValidationError):
            shared.prediction_frame(dict(sample, locality_type="unknown"))
        transformed = model[0].transform(X)
        self.assertFalse(issparse(transformed))
        self.assertEqual(transformed.shape, (1, 23))
        with TemporaryDirectory() as temp:
            saved = Path(temp) / "pipeline.joblib"
            joblib.dump(model, saved)
            np.testing.assert_array_equal(model.predict_proba(X), joblib.load(saved).predict_proba(X))

    def test_snapshot_gate(self):
        manifest = shared.FOUNDATIONS_DIR / "outputs/split_manifest.csv"
        if shared.sha256(manifest) == nb.SPLIT_HASH:
            self.assertEqual(nb.verify_snapshot()["counts"], {"train": 2283, "test": 979})
        else:
            with self.assertRaisesRegex(ValueError, "70/30"):
                nb.verify_snapshot()
