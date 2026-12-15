"""SCRUM-17 final evaluation, tested with fixture pipelines and a fixture test split.

The real locked test partition is never read here.
"""

import copy
import json
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from jsonschema import Draft202012Validator
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import GaussianNB
from sklearn.pipeline import Pipeline
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from ml.SCRUM6.shared_preprocessing import FACILITY_COLUMNS, FEATURES, make_preprocessor
from emergency_health_access.contracts.model_runtime import schema
from emergency_health_access.ml import final_evaluation as fe
from emergency_health_access.ml.explainability import out_of_fold_analysis


def fixture_frame(rows: int, seed: int) -> tuple[pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame({
        "locality_type": rng.choice(["urban", "rural", "camp"], rows),
        **{column: rng.integers(0, 2, rows) for column in FACILITY_COLUMNS},
        "closest_health_facility_distance_km": rng.uniform(0.2, 30, rows),
        "transport_mode": rng.choice(["private_car", "taxi", "walking"], rows),
        "estimated_travel_time_minutes": rng.uniform(5, 120, rows),
        "closure_exposure": rng.integers(0, 2, rows),
        "household_size": rng.integers(1, 10, rows),
        "elderly_members": rng.integers(0, 2, rows),
        "disabled_members": rng.integers(0, 2, rows),
        "health_insurance": rng.integers(0, 2, rows),
        "income_band": rng.choice(["low", "middle", "high"], rows),
    })
    frame["available_facility_types"] = frame[FACILITY_COLUMNS].sum(axis=1)
    noise = rng.normal(0, 15, rows)
    target = (frame["estimated_travel_time_minutes"] + noise > 60).astype(int)
    return frame[FEATURES], target.rename("health_access_difficulty")


MODELS = {
    "gaussian_nb": (GaussianNB(), "predict_proba", 0.5),
    "decision_tree": (DecisionTreeClassifier(max_depth=3, random_state=0), "predict_proba", 0.5),
    "random_forest": (LogisticRegression(max_iter=500), "predict_proba", 0.5),
    "xgboost": (LogisticRegression(C=0.1, max_iter=500), "predict_proba", 0.5),
    "svm": (SVC(kernel="linear"), "decision_function", 0.0),
}


class FinalEvaluationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.X_train, cls.y_train = fixture_frame(300, seed=1)
        cls.X_test, cls.y_test = fixture_frame(fe.TEST_ROWS, seed=2)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        outputs = self.root / "ml/SCRUM15/outputs"
        outputs.mkdir(parents=True)
        models = {}
        for name, (estimator, method, threshold) in MODELS.items():
            pipeline = Pipeline([("preprocessing", make_preprocessor()), ("model", estimator)])
            pipeline.fit(self.X_train, self.y_train)
            path = outputs / f"{name}.joblib"
            joblib.dump(pipeline, path)
            models[name] = {
                "pipeline_path": f"ml/SCRUM15/outputs/{name}.joblib",
                "pipeline_sha256": fe.file_sha256(path),
                "tuned": {"best_params": {}, "accuracy_mean": 0.8, "accuracy_std": 0.02,
                          "f1_mean": 0.78, "f1_std": 0.03},
                "score_method": method,
                "threshold": threshold,
                "environment": {"scikit_learn": sklearn.__version__},
            }
        self.handoff = {
            "task": "SCRUM-15", "data_status": "synthetic", "reserved_test_rows": fe.TEST_ROWS,
            "source_sha256": "a" * 64, "split_manifest_sha256": "b" * 64,
            "cv_folds": 5, "random_seed": 42, "selection_metric": "f1",
            "final_test_evaluated": False, "models": models,
        }
        self.scrum6 = {"source_sha256": "a" * 64, "manifest_sha256": "b" * 64,
                       "historical_test_already_seen": True}
        self.write_handoff()
        self.loader_calls = 0

    def tearDown(self):
        self.tmp.cleanup()

    def write_handoff(self):
        (self.root / fe.HANDOFF_PATH).write_text(json.dumps(self.handoff))
        path = self.root / fe.SCRUM6_METADATA_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.scrum6))

    def loader(self):
        self.loader_calls += 1
        return self.X_test, self.y_test

    def run_evaluation(self, **kwargs):
        return fe.run_final_evaluation(
            self.root, load_test_split=self.loader, features=FEATURES, **kwargs
        )

    def assert_refused_before_test(self, message):
        with self.assertRaisesRegex(fe.FinalEvaluationError, message):
            self.run_evaluation()
        self.assertEqual(self.loader_calls, 0)
        self.assertFalse((self.root / fe.LOCK_PATH).exists())

    # ---------------------------------------------------------------- happy path

    def test_writes_five_schema_valid_reports_and_a_ranked_comparison(self):
        comparison = self.run_evaluation()

        self.assertEqual(self.loader_calls, 1)
        validator = Draft202012Validator(schema("model_evaluation_metadata"))
        for name, (_, method, threshold) in MODELS.items():
            report = json.loads((self.root / fe.REPORT_DIR / f"{name}.json").read_text())
            validator.validate(report)
            self.assertEqual(report["score_method"], method)
            self.assertEqual(report["threshold"], threshold)
            self.assertEqual(report["evaluation"]["test_size"], fe.TEST_ROWS)
            self.assertTrue(report["split"]["historical_test_already_seen"])
        self.assertEqual(sorted(r["rank"] for r in comparison["models"]), [1, 2, 3, 4, 5])
        self.assertEqual(comparison["selected_model"], comparison["models"][0]["model_id"])
        test_f1 = [r["final_test"]["f1"] for r in comparison["models"]]
        self.assertEqual(test_f1, sorted(test_f1, reverse=True))
        first = comparison["models"][0]
        self.assertAlmostEqual(first["cv_minus_test_f1"],
                               first["training_cv"]["f1_mean"] - first["final_test"]["f1"])
        self.assertEqual(len(comparison["best_vs_others_paired_bootstrap"]["comparisons"]), 4)
        saved = json.loads((self.root / fe.COMPARISON_PATH).read_text())
        self.assertEqual(saved["selected_model"], comparison["selected_model"])
        lock = json.loads((self.root / fe.LOCK_PATH).read_text())
        self.assertEqual(lock["status"], "completed")

    def test_svm_report_uses_margins_without_brier_score(self):
        self.run_evaluation()
        report = json.loads((self.root / fe.REPORT_DIR / "svm.json").read_text())
        self.assertNotIn("brier_score", report["evaluation"]["metrics"])
        xgb = json.loads((self.root / fe.REPORT_DIR / "xgboost.json").read_text())
        self.assertIn("brier_score", xgb["evaluation"]["metrics"])

    # ------------------------------------------------------- one run only

    def test_second_run_is_refused(self):
        self.run_evaluation()
        with self.assertRaisesRegex(fe.FinalEvaluationError, "already been used"):
            self.run_evaluation()
        self.assertEqual(self.loader_calls, 1)

    def test_leftover_lock_from_a_crashed_run_is_refused(self):
        (self.root / fe.LOCK_PATH).parent.mkdir(parents=True)
        (self.root / fe.LOCK_PATH).write_text("{}")
        with self.assertRaisesRegex(fe.FinalEvaluationError, "already been used"):
            self.run_evaluation()
        self.assertEqual(self.loader_calls, 0)

    # ------------------------------------- refused before the test is read

    def test_pipeline_checksum_mismatch(self):
        self.handoff["models"]["random_forest"]["pipeline_sha256"] = "0" * 64
        self.write_handoff()
        self.assert_refused_before_test("random_forest: pipeline checksum")

    def test_scikit_learn_version_mismatch(self):
        self.handoff["models"]["decision_tree"]["environment"]["scikit_learn"] = "0.0.0"
        self.write_handoff()
        self.assert_refused_before_test("saved with scikit-learn 0.0.0")

    def test_missing_model(self):
        del self.handoff["models"]["gaussian_nb"]
        self.write_handoff()
        self.assert_refused_before_test("missing models: gaussian_nb")

    def test_missing_pipeline_file(self):
        (self.root / "ml/SCRUM15/outputs/svm.joblib").unlink()
        self.assert_refused_before_test("svm: pipeline file not found")

    def test_threshold_that_breaks_the_protocol(self):
        self.handoff["models"]["xgboost"]["threshold"] = 0.4
        self.write_handoff()
        self.assert_refused_before_test("xgboost: threshold 0.4")

    def test_handoff_disagrees_with_scrum6_split(self):
        self.scrum6["manifest_sha256"] = "c" * 64
        self.write_handoff()
        self.assert_refused_before_test("split manifest")

    def test_handoff_that_already_used_the_test_set(self):
        self.handoff["final_test_evaluated"] = True
        self.write_handoff()
        self.assert_refused_before_test("unused test set")

    def test_wrong_test_partition_size_stops_without_reports(self):
        self.X_test, self.y_test = self.X_test.iloc[:100], self.y_test.iloc[:100]
        with self.assertRaisesRegex(fe.FinalEvaluationError, "does not match the frozen split"):
            self.run_evaluation()
        self.assertFalse((self.root / fe.REPORT_DIR).exists())
        # The lock stays, so the run cannot be silently repeated.
        self.assertTrue((self.root / fe.LOCK_PATH).exists())


class BootstrapAndImportanceTest(unittest.TestCase):
    def test_identical_predictions_have_zero_difference(self):
        y = [0, 1, 1, 0, 1, 0, 1, 1]
        predictions = {"a": [0, 1, 0, 0, 1, 1, 1, 1], "b": [0, 1, 0, 0, 1, 1, 1, 1]}
        result = fe.paired_bootstrap_f1(y, predictions, "a", resamples=200)
        self.assertEqual(result["b"]["f1_difference"], 0.0)
        self.assertEqual((result["b"]["ci95_low"], result["b"]["ci95_high"]), (0.0, 0.0))

    def test_better_model_is_ahead_in_most_resamples(self):
        rng = np.random.default_rng(0)
        y = rng.integers(0, 2, 400).tolist()
        perfect = list(y)
        noisy = [label if rng.random() > 0.4 else 1 - label for label in y]
        result = fe.paired_bootstrap_f1(y, {"best": perfect, "other": noisy}, "best",
                                        resamples=300)
        self.assertGreater(result["other"]["ci95_low"], 0)
        self.assertEqual(result["other"]["share_of_resamples_best_ahead"], 1.0)

    def test_out_of_fold_importance_accepts_svm_margins(self):
        X, y = fixture_frame(200, seed=3)
        pipeline = Pipeline([("preprocessing", make_preprocessor()),
                             ("model", SVC(kernel="linear"))])
        folds = list(StratifiedKFold(5, shuffle=True, random_state=42).split(X, y))
        result = out_of_fold_analysis(pipeline, X, y, folds, threshold=0.0, repeats=2,
                                      score_method="decision_function")
        self.assertEqual(result["out_of_fold_evaluation"]["score_method"], "decision_function")
        top = result["permutation_importance"]["features"][0]["feature"]
        self.assertEqual(top, "estimated_travel_time_minutes")


if __name__ == "__main__":
    unittest.main()
