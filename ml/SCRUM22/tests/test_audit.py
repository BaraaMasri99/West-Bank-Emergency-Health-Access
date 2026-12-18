import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ml.SCRUM15 import prepare_handoff, prepare_saved_results, overfitting_analysis
from ml.SCRUM22 import audit_reproducibility as audit


class AuditTests(unittest.TestCase):
    def test_expected_thresholds_by_family(self):
        models = audit.read(audit.ROOT / audit.final.HANDOFF_PATH)["models"]
        expected = {"svm": 0.0, "decision_tree": 0.5, "random_forest": 0.5,
                    "gaussian_nb": 0.5, "xgboost": 0.5}
        self.assertEqual(set(models), set(expected))
        for name, threshold in expected.items():
            with self.subTest(name=name):
                method = "decision_function" if name == "svm" else "predict_proba"
                self.assertEqual(audit.check_decision_contract(name, models[name]),
                                 (method, threshold))
                for wrong in (0.5 - threshold, False, str(threshold)):
                    with self.assertRaisesRegex(ValueError, "expected threshold"):
                        audit.check_decision_contract(name, {**models[name], "threshold": wrong})

    def test_approved_evidence_without_training(self):
        with patch.object(audit.cv.GridSearchCV, "fit", side_effect=AssertionError):
            result = audit.audit()
        self.assertEqual(result["selected"], "svm")
        self.assertEqual(sum(m["candidates"] for m in result["models"].values()), 473)
        self.assertEqual(result["validation_sizes"], [457, 457, 457, 456, 456])

    def test_protocol_drift(self):
        h = audit.read(audit.ROOT / audit.final.HANDOFF_PATH)
        entry = h["models"]["decision_tree"]
        settings = audit.read(audit.ROOT / entry["results_path"])["experiment_settings"]
        for key in ("cv_seed", "folds_hash", "training_data_hash", "scoring",
                    "refit_metric", "param_grid", "shuffle", "n_splits"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                audit.check_settings({**settings, key: None}, h, entry["param_grid"])

    def test_bad_metrics(self):
        for key in ("precision", "recall", "accuracy", "roc_auc", "f1"):
            report = audit.read(audit.EVAL / "final_test/svm.json")["evaluation"]
            report["metrics"][key] = 0
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                audit.check_metrics(report)

    def test_strict_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            for token in ("NaN", "Infinity", "-Infinity"):
                path.write_text(token)
                with self.assertRaises(ValueError):
                    audit.read(path)

    def test_protect_existing_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for module, filename in ((prepare_handoff, "model_training_handoff.json"),
                                     (prepare_saved_results, "training_comparison.json"),
                                     (overfitting_analysis, "overfitting_analysis.json")):
                path = folder / filename
                path.write_text("original")
                with patch.object(module, "OUTPUT_DIR", folder), self.assertRaises(FileExistsError):
                    module.main()
                self.assertEqual(path.read_text(), "original")
            for filename in ("tree.joblib", "forest_results.json"):
                path = folder / filename
                path.write_text("original")
                with self.assertRaises(FileExistsError):
                    audit.cv.save_tuning_result(None, filename.split(".")[0].split("_")[0], folder)
                self.assertEqual(path.read_text(), "original")

    def test_digest_failure_precedes_loading(self):
        h = audit.read(audit.ROOT / audit.final.HANDOFF_PATH)
        h["models"][audit.final.REQUIRED_MODELS[0]]["pipeline_sha256"] = "wrong"
        with patch.object(audit.final.joblib, "load") as load:
            with self.assertRaisesRegex(audit.final.FinalEvaluationError, "checksum"):
                audit.final.load_checked_pipelines(audit.ROOT, h, audit.data.FEATURES)
            load.assert_not_called()
