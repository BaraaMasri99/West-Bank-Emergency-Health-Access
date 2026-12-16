"""Run the real XGBoost trainer on the frozen training partition with a tiny grid."""

import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from jsonschema import Draft202012Validator

from ml.SCRUM7 import cv_engine
from emergency_health_access.contracts.model_runtime import load_registry, schema
from emergency_health_access.ml import train_xgboost
from emergency_health_access.ml.xgboost_config import load_config


def small_config():
    """The locked config with one value per hyperparameter, both imbalance options."""
    config = load_config()
    config["param_grid"] = {key: values[:1] for key, values in config["param_grid"].items()}
    config["param_grid"]["model__scale_pos_weight"] = ["unweighted", "balanced"]
    return config


def train_small(output):
    original = cv_engine.load_frozen_splits

    def training_only(*args, **kwargs):
        train, _test = original(*args, **kwargs)
        # Any use of the locked test partition would fail on None.
        return train, None

    with mock.patch.object(cv_engine, "load_frozen_splits", side_effect=training_only):
        return train_xgboost.train(train_xgboost.ROOT, Path(output),
                                   config=small_config(), permutation_repeats=1)


class XGBoostTrainingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.output = Path(cls.tmp.name)
        cls.result = train_small(cls.output)
        cls.entry = cls.result["entry"]
        cls.summary = cls.entry["training_summary"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_trains_on_the_training_partition_only(self):
        self.assertEqual(self.summary["rows"], 2283)
        self.assertEqual(self.summary["reserved_test_rows"], 979)
        self.assertEqual(self.summary["class_counts"], {"0": 1169, "1": 1114})
        self.assertTrue(self.summary["historical_test_already_seen"])
        self.assertEqual(self.summary["out_of_fold_evaluation"]["test_size"], 2283)

    def test_registry_entry_is_valid_and_loadable(self):
        Draft202012Validator(schema("model_registry_entry")).validate(self.entry)
        registered = load_registry(self.output)[self.entry["model_id"]]
        self.assertEqual(registered["score_method"], "predict_proba")
        self.assertEqual(registered["threshold"], 0.5)
        self.assertEqual(registered["evaluation_stage"], "training_cv")
        self.assertTrue(self.entry["model_id"].startswith("xgboost-"))
        self.assertTrue(all(math.isfinite(v) for v in registered["metrics"].values()))

    def test_both_imbalance_options_are_compared_with_a_rationale(self):
        imbalance = self.summary["imbalance"]
        self.assertEqual(set(imbalance["options"]), {"unweighted", "balanced"})
        self.assertAlmostEqual(imbalance["options"]["balanced"]["scale_pos_weight"], 1169 / 1114)
        self.assertIn(imbalance["selected_scale_pos_weight"],
                      [row["scale_pos_weight"] for row in imbalance["options"].values()])
        self.assertIn("mean CV F1", imbalance["rationale"])

    def test_parity_of_probabilities_labels_and_feature_names(self):
        parity = self.summary["parity"]
        self.assertTrue(parity["persistence"]["passed"])
        self.assertEqual(parity["persistence"]["max_abs_probability_difference"], 0.0)
        self.assertEqual(parity["persistence"]["label_mismatches"], 0)
        self.assertTrue(parity["feature_names"]["passed"])
        self.assertTrue(self.result["runtime_parity"]["passed"])
        self.assertEqual(self.result["runtime_parity"]["class_mismatches"], 0)
        self.assertEqual(len(self.summary["readable_feature_names"]),
                         len(self.entry["feature_names"]))

    def test_explainability_covers_every_source_field_and_states_limits(self):
        explainability = self.summary["explainability"]
        permutation = {row["feature"] for row in explainability["permutation"]["features"]}
        gain = explainability["gain"]["by_source_field"]
        self.assertEqual(len(permutation), 16)
        self.assertAlmostEqual(sum(row["share"] for row in gain), 1.0, places=6)
        self.assertTrue(any("causal" in text for text in explainability["limitations"]))


class HelperTests(unittest.TestCase):
    def test_json_safe_handles_numpy_and_non_finite_values(self):
        import numpy as np

        self.assertEqual(
            train_xgboost.json_safe({"a": np.float32(0.5), "b": float("nan"), "c": (np.int64(2),)}),
            {"a": 0.5, "b": "nan", "c": [2]},
        )

    def test_imbalance_rationale_reports_practical_equivalence(self):
        comparison = {
            "unweighted": {"scale_pos_weight": 1.0, "mean_f1": 0.770, "std_f1": 0.02},
            "balanced": {"scale_pos_weight": 1.05, "mean_f1": 0.775, "std_f1": 0.03},
        }
        text = train_xgboost.imbalance_rationale(comparison, 1.05)
        self.assertIn("'balanced' option was selected", text)
        self.assertIn("practically equivalent", text)


if __name__ == "__main__":
    unittest.main()
