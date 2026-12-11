import unittest

from emergency_health_access.ml.evaluation import (
    compare_model_evaluations,
    evaluate_binary_classifier,
    recover_feature_names,
)


class BinaryEvaluationTests(unittest.TestCase):
    def test_metrics_confusion_and_roc_match_known_fixture(self):
        result = evaluate_binary_classifier(
            [0, 0, 1, 1],
            [0.1, 0.8, 0.35, 0.9],
            threshold=0.5,
        )

        self.assertEqual(
            result["confusion_matrix"],
            {
                "labels": [0, 1],
                "true_negative": 1,
                "false_positive": 1,
                "false_negative": 1,
                "true_positive": 1,
            },
        )
        self.assertAlmostEqual(result["metrics"]["accuracy"], 0.5)
        self.assertAlmostEqual(result["metrics"]["precision"], 0.5)
        self.assertAlmostEqual(result["metrics"]["recall"], 0.5)
        self.assertAlmostEqual(result["metrics"]["specificity"], 0.5)
        self.assertAlmostEqual(result["metrics"]["f1"], 0.5)
        self.assertAlmostEqual(result["metrics"]["balanced_accuracy"], 0.5)
        self.assertAlmostEqual(result["metrics"]["roc_auc"], 0.75)
        self.assertAlmostEqual(result["metrics"]["average_precision"], 5 / 6)
        self.assertEqual(result["roc_curve"]["thresholds"][0], None)

    def test_threshold_is_inclusive_and_tied_scores_do_not_split(self):
        result = evaluate_binary_classifier(
            [0, 1, 0, 1],
            [0.5, 0.5, 0.2, 0.8],
            threshold=0.5,
        )

        self.assertEqual(result["confusion_matrix"]["true_positive"], 2)
        self.assertEqual(result["confusion_matrix"]["false_positive"], 1)
        self.assertAlmostEqual(result["metrics"]["roc_auc"], 0.875)

    def test_rejects_single_class_and_invalid_threshold(self):
        with self.assertRaisesRegex(ValueError, "both classes"):
            evaluate_binary_classifier([1, 1], [0.2, 0.8])
        with self.assertRaisesRegex(ValueError, "threshold"):
            evaluate_binary_classifier([0, 1], [0.2, 0.8], threshold=1.1)

    def test_feature_recovery_and_model_comparison_are_readable(self):
        first = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])
        second = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])

        self.assertEqual(
            recover_feature_names(
                ["categorical__income_band_middle", "numeric__household_size"],
                ["income_band", "household_size"],
            ),
            ["income_band = middle", "household_size"],
        )
        comparison = compare_model_evaluations(
            {"xgboost": first, "baseline": second}
        )
        self.assertEqual(
            [row["model_id"] for row in comparison],
            ["baseline", "xgboost"],
        )
        self.assertIn("roc_auc", comparison[0])


if __name__ == "__main__":
    unittest.main()
