import copy
import unittest

from emergency_health_access.ml.xgboost_config import (
    IMBALANCE_PARAMETER,
    balanced_scale_pos_weight,
    build_param_grid,
    candidate_count,
    load_config,
    validate_protocol,
)


# Class counts of the frozen SCRUM-6 training partition (split_summary.csv).
TRAIN_NEGATIVES = 1169
TRAIN_POSITIVES = 1114


class XGBoostConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()
        self.y_train = [0] * TRAIN_NEGATIVES + [1] * TRAIN_POSITIVES

    def test_config_matches_the_locked_70_30_engine_protocol(self):
        self.assertEqual(self.config["split"]["proportions"], [0.70, 0.30])
        self.assertEqual(self.config["selection_metric"], "f1")
        self.assertEqual(self.config["threshold"], 0.5)
        self.assertEqual(self.config["score_method"], "predict_proba")

    def test_grid_uses_engine_prefix_and_resolves_imbalance_options(self):
        grid = build_param_grid(self.config, self.y_train)

        self.assertTrue(all(key.startswith("model__") for key in grid))
        self.assertEqual(
            grid[IMBALANCE_PARAMETER],
            [1.0, TRAIN_NEGATIVES / TRAIN_POSITIVES],
        )
        self.assertEqual(candidate_count(grid), 192)

    def test_balanced_weight_uses_only_the_labels_given(self):
        self.assertAlmostEqual(balanced_scale_pos_weight([0, 0, 0, 1]), 3.0)
        with self.assertRaisesRegex(ValueError, "both classes"):
            balanced_scale_pos_weight([1, 1])
        with self.assertRaisesRegex(ValueError, "binary"):
            balanced_scale_pos_weight([0, 2])

    def test_protocol_drift_is_rejected(self):
        drifts = {
            "proportions": ("split", "proportions", [0.8, 0.2]),
            "selection": (None, "selection_metric", "roc_auc"),
            "folds": ("cross_validation", "n_splits", 10),
            "threshold": (None, "threshold", 0.4),
        }
        for name, (section, key, value) in drifts.items():
            with self.subTest(name):
                config = copy.deepcopy(self.config)
                (config[section] if section else config)[key] = value
                with self.assertRaises(ValueError):
                    validate_protocol(config)

        unprefixed = copy.deepcopy(self.config)
        unprefixed["param_grid"]["max_depth"] = unprefixed["param_grid"].pop(
            "model__max_depth"
        )
        with self.assertRaisesRegex(ValueError, "model__"):
            validate_protocol(unprefixed)


if __name__ == "__main__":
    unittest.main()
