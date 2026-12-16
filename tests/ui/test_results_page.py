"""Results & Explainability page: CV comparison, locked test and explainability."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

from emergency_health_access.ml.evaluation import build_evaluation_report, evaluate_binary_classifier
from emergency_health_access.ui.pages.results_explainability import (
    CAUSALITY_NOTE,
    cv_comparison_frame,
    cv_rationale,
    final_rationale,
    model_family,
)
from tests.ml.test_evaluation import SCRUM6_FEATURES, SCRUM6_TRANSFORMED
from tests.ml.test_xgboost_training import train_small


SVM_ENTRY = {
    "schema_version": "1.0", "model_id": "svm-20261212T090000Z-0a1b2c3d",
    "data_status": "synthetic",
    "class_mapping": {"0": "No reported access difficulty", "1": "Reported access difficulty"},
    "score_method": "decision_function", "threshold": 0.0,
    "metrics": {"accuracy_mean": 0.7941, "accuracy_std": 0.0219,
                "f1_mean": 0.7707, "f1_std": 0.0274},
    "feature_names": ["numerical__household_size"], "evaluation_stage": "training_cv",
}


def app_for(root):
    return AppTest.from_string(
        "from pathlib import Path\n"
        "from emergency_health_access.ui.shell import render\n"
        f"render(Path({str(root)!r}))\n",
        default_timeout=60,
    )


class ResultsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.models = cls.root / "artifacts/models"
        cls.xgb = train_small(cls.models)["entry"]
        (cls.models / "svm.json").write_text(json.dumps(SVM_ENTRY), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def open_results(self):
        app = app_for(self.root).run()
        app.sidebar.radio[1].set_value("Results & Explainability").run()
        self.assertFalse(app.exception, app.exception)
        return app

    def write_final_report(self, model_id, name):
        evaluation = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])
        report = build_evaluation_report(
            model_id=model_id, evaluation=evaluation,
            class_mapping=SVM_ENTRY["class_mapping"], input_features=SCRUM6_FEATURES,
            transformed_features=SCRUM6_TRANSFORMED, data_status="synthetic",
            manifest_sha256="b" * 64, historical_test_already_seen=True,
        )
        directory = self.root / "artifacts/evaluation/final_test"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / name
        path.write_text(json.dumps(report), encoding="utf-8")
        return path

    def test_cv_comparison_charts_and_explainability_render_with_test_locked(self):
        app = self.open_results()
        comparison = app.dataframe[0].value
        self.assertEqual(set(comparison["Model"]), {self.xgb["model_id"], SVM_ENTRY["model_id"]})
        self.assertTrue(any("locked until all five tuned models" in info.value for info in app.info))
        self.assertTrue(any("provisional" in text.value for text in app.markdown))
        self.assertTrue(any("random forest" in text.value for text in app.markdown))

        app.selectbox[0].set_value(self.xgb["model_id"]).run()
        self.assertFalse(app.exception, app.exception)
        self.assertTrue(any(CAUSALITY_NOTE == info.value for info in app.info))
        self.assertTrue(any("synthetic" in warning.value for warning in app.warning))
        # Confusion matrix, ROC, permutation and gain importance.
        self.assertEqual(len(app.get("vega_lite_chart")), 4)
        # Browsing results must not change the model the prediction page acts on.
        self.assertIsNone(app.session_state.selections.model_id)

    def test_model_without_explainability_degrades_gracefully(self):
        app = self.open_results()
        app.selectbox[0].set_value(SVM_ENTRY["model_id"]).run()
        self.assertFalse(app.exception, app.exception)
        self.assertTrue(any("no confusion matrix" in info.value for info in app.info))
        self.assertTrue(any("No feature-importance" in info.value for info in app.info))

    def test_final_test_reports_unlock_comparison_and_bad_reports_are_rejected(self):
        good = self.write_final_report(self.xgb["model_id"], "xgboost.json")
        bad = good.with_name("broken.json")
        bad.write_text(json.dumps({"model_id": "x"}), encoding="utf-8")
        try:
            app = self.open_results()
            self.assertTrue(any("Final-test report rejected: broken.json" in e.value for e in app.error))
            self.assertTrue(any("viewed during EDA" in w.value for w in app.warning))
            frames = [frame.value for frame in app.dataframe]
            self.assertTrue(any("CV − test" in frame.columns for frame in frames))
            self.assertFalse(any("locked until" in info.value for info in app.info))
        finally:
            good.unlink()
            bad.unlink()

    def test_unregistered_final_models_use_comparison_cv_and_show_selection(self):
        report = self.write_final_report("random_forest", "random_forest.json")
        comparison = self.root / "artifacts/evaluation/final_comparison.json"
        comparison.write_text(json.dumps(COMPARISON), encoding="utf-8")
        try:
            app = self.open_results()
            gaps = next(f.value for f in app.dataframe if "CV − test" in f.value.columns)
            row = gaps[gaps["Model"] == "random_forest"].iloc[0]
            self.assertAlmostEqual(row["CV F1 mean"], 0.7729)
            self.assertTrue(any("**random_forest** ranks first" in t.value for t in app.markdown))
            self.assertTrue(any("Feature importance · random_forest" in t.value
                                for t in app.markdown))
            self.assertTrue(any(CAUSALITY_NOTE in info.value for info in app.info))
        finally:
            report.unlink()
            comparison.unlink()


def comparison_row(model_id, rank, test_f1, cv_f1, cv_sd):
    return {
        "rank": rank, "model_id": model_id, "score_method": "predict_proba", "threshold": 0.5,
        "training_cv": {"f1_mean": cv_f1, "f1_std": cv_sd, "accuracy_mean": 0.79,
                        "accuracy_std": 0.02},
        "final_test": {"accuracy": 0.8, "precision": 0.82, "recall": 0.74, "specificity": 0.86,
                       "f1": test_f1, "balanced_accuracy": 0.8, "roc_auc": 0.86,
                       "average_precision": 0.88},
        "cv_minus_test_f1": cv_f1 - test_f1, "cv_minus_test_accuracy": 0.0,
        "gap_within_one_cv_sd": abs(cv_f1 - test_f1) <= cv_sd, "best_params": {},
    }


COMPARISON = {
    "schema_version": "1.0", "task": "SCRUM-17", "stage": "final_test",
    "data_status": "synthetic", "historical_test_already_seen": True,
    "selected_model": "random_forest",
    "models": [comparison_row("random_forest", 1, 0.78, 0.7729, 0.0307),
               comparison_row("svm", 2, 0.775, 0.7707, 0.0274),
               comparison_row("decision_tree", 3, 0.70, 0.7603, 0.0199)],
    "best_vs_others_paired_bootstrap": {"resamples": 2000, "seed": 42, "comparisons": {
        "svm": {"f1_difference": 0.005, "ci95_low": -0.02, "ci95_high": 0.03,
                "share_of_resamples_best_ahead": 0.64},
        "decision_tree": {"f1_difference": 0.08, "ci95_low": 0.04, "ci95_high": 0.12,
                          "share_of_resamples_best_ahead": 1.0},
    }},
    "selected_model_importance": {
        "model_id": "random_forest", "data": "training partition, five CV folds",
        "permutation_importance": {"features": [
            {"feature": "estimated_travel_time_minutes", "mean_drop": 0.25, "std_drop": 0.04},
            {"feature": "income_band", "mean_drop": 0.01, "std_drop": 0.01},
        ]},
        "limitations": ["Importance is association, not a causal effect."],
    },
}


class PageHelperTests(unittest.TestCase):
    def test_final_rationale_separates_noise_from_clear_leads(self):
        text = final_rationale(COMPARISON)
        self.assertIn("**random_forest** ranks first", text)
        self.assertIn("lead over **svm** is within sampling noise", text)
        self.assertIn("ahead of **decision_tree** beyond sampling noise", text)
        self.assertIn("no sign of overfitting", text)

    def test_final_rationale_flags_a_large_cv_test_gap(self):
        comparison = json.loads(json.dumps(COMPARISON))
        comparison["models"][0] = comparison_row("random_forest", 1, 0.70, 0.7729, 0.0307)
        self.assertIn("treat its test score with caution", final_rationale(comparison))

    def test_model_family_handles_registry_ids_and_aliases(self):
        cases = {
            "xgboost-20261212T143752Z-4fc04b9b": "xgboost",
            "random-forest-20261212T101500Z-1a2b3c4d": "random_forest",
            "naive-bayes-20261212T101500Z-1a2b3c4d": "naive_bayes",
            "rf-20261212T101500Z-1a2b3c4d": "random_forest",
            "svm-test": "svm",
            "gaussian-nb-scrum17-f7ebbf4f2837": "naive_bayes",
            "decision-tree-scrum17-502b1288e3c6": "decision_tree",
            "random-forest-scrum17-0e717d9fe6ba": "random_forest",
        }
        for model_id, family in cases.items():
            with self.subTest(model_id=model_id):
                self.assertEqual(model_family(model_id), family)

    def test_released_registry_page_is_complete_and_shows_every_final_report(self):
        root = Path(__file__).resolve().parents[2]
        index = json.loads((root / "artifacts/evaluation/runtime_registry.json").read_text(encoding="utf-8"))
        app = app_for(root).run()
        app.sidebar.radio[1].set_value("Results & Explainability").run()
        for model in index["models"]:
            with self.subTest(model=model["model_id"]):
                picker = next(box for box in app.selectbox if box.label == "Model to explain")
                picker.set_value(model["model_id"]).run()
                self.assertFalse(app.exception, app.exception)
                text = " ".join(item.value for item in [*app.markdown, *app.info])
                self.assertNotIn("comparison is incomplete", text)
                self.assertNotIn("provisional", text)
                self.assertNotIn("no confusion matrix", text)
                self.assertIn("Confusion matrix and ROC (locked final test)",
                              [item.value for item in app.subheader])
                self.assertEqual("No feature-importance analysis" not in text, model["selected"])

    def test_rationale_does_not_overclaim_a_gap_within_one_sd(self):
        frame = cv_comparison_frame({
            "xgboost-a": {"metrics": {"f1_mean": 0.775, "f1_std": 0.03}},
            "svm-b": {"metrics": {"f1_mean": 0.770, "f1_std": 0.027}},
        })
        text = cv_rationale(frame)
        self.assertIn("**xgboost-a**", text)
        self.assertIn("does not separate them", text)
        self.assertIn("naive bayes", text)
        self.assertIn("provisional", text)

    def test_models_without_f1_sort_last(self):
        frame = cv_comparison_frame({
            "a-x": {"metrics": {"average_precision": 0.6}},
            "b-y": {"metrics": {"f1_mean": 0.5, "f1_std": 0.1}},
        })
        self.assertEqual(list(frame["Model"]), ["b-y", "a-x"])
        self.assertTrue(pd.isna(frame.loc[1, "CV F1 mean"]))


if __name__ == "__main__":
    unittest.main()
