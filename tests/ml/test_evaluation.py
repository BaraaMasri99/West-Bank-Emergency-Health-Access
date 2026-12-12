import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from emergency_health_access.ml.evaluation import (
    build_evaluation_report,
    compare_model_evaluations,
    evaluate_binary_classifier,
    recover_feature_names,
    registry_metrics,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_SCHEMA = json.loads(
    (PROJECT_ROOT / "schemas/model_evaluation_metadata.schema.json").read_text(
        encoding="utf-8"
    )
)
# Frozen SCRUM-6 contract: ml/SCRUM6/outputs/handoff_metadata.json "features".
SCRUM6_FEATURES = [
    "locality_type",
    "physician_clinic_available",
    "health_center_available",
    "hospital_available",
    "pharmacy_available",
    "mobile_clinic_available",
    "closest_health_facility_distance_km",
    "transport_mode",
    "estimated_travel_time_minutes",
    "closure_exposure",
    "household_size",
    "elderly_members",
    "disabled_members",
    "health_insurance",
    "income_band",
    "available_facility_types",
]
# Frozen SCRUM-6 output: ml/SCRUM6/outputs/transformed_features.csv.
SCRUM6_TRANSFORMED = [
    "nominal__locality_type_camp",
    "nominal__locality_type_rural",
    "nominal__locality_type_urban",
    "nominal__transport_mode_ambulance",
    "nominal__transport_mode_other",
    "nominal__transport_mode_private_car",
    "nominal__transport_mode_public_transport",
    "nominal__transport_mode_taxi",
    "nominal__transport_mode_walking",
    "ordinal__income_band",
    "numerical__closest_health_facility_distance_km",
    "numerical__estimated_travel_time_minutes",
    "numerical__household_size",
    "numerical__elderly_members",
    "numerical__disabled_members",
    "numerical__available_facility_types",
    "binary__physician_clinic_available",
    "binary__health_center_available",
    "binary__hospital_available",
    "binary__pharmacy_available",
    "binary__mobile_clinic_available",
    "binary__closure_exposure",
    "binary__health_insurance",
]
CLASS_MAPPING = {
    "0": "No reported access difficulty",
    "1": "Reported access difficulty",
}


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


class DecisionScoreTests(unittest.TestCase):
    """SVM-style margins must be evaluable without pretending to be probabilities."""

    def test_margins_use_their_own_threshold_and_rank_like_probabilities(self):
        # Same ranking as the probability fixture above: 2.0(1) > 0.3(0) > -0.1(1) > -1.2(0).
        result = evaluate_binary_classifier(
            [0, 0, 1, 1],
            [-1.2, 0.3, -0.1, 2.0],
            threshold=0.0,
            score_method="decision_function",
        )

        self.assertEqual(result["score_method"], "decision_function")
        self.assertEqual(result["threshold"], 0.0)
        self.assertEqual(
            [
                result["confusion_matrix"][key]
                for key in ("true_negative", "false_positive", "false_negative", "true_positive")
            ],
            [1, 1, 1, 1],
        )
        self.assertAlmostEqual(result["metrics"]["roc_auc"], 0.75)
        self.assertAlmostEqual(result["metrics"]["average_precision"], 5 / 6)
        self.assertNotIn("brier_score", result["metrics"])

    def test_score_range_rules_depend_on_score_method(self):
        evaluate_binary_classifier(
            [0, 1], [-3.0, 4.5], threshold=-0.5, score_method="decision_function"
        )
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            evaluate_binary_classifier([0, 1], [-3.0, 4.5])
        with self.assertRaisesRegex(ValueError, "score_method"):
            evaluate_binary_classifier([0, 1], [0.2, 0.8], score_method="predict")
        with self.assertRaisesRegex(ValueError, "finite"):
            evaluate_binary_classifier(
                [0, 1], [float("nan"), 1.0], threshold=0.0, score_method="decision_function"
            )

    def test_brier_score_matches_hand_calculation(self):
        result = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])
        expected = (0.1**2 + 0.8**2 + 0.65**2 + 0.1**2) / 4
        self.assertAlmostEqual(result["metrics"]["brier_score"], expected)


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        # F1 = 0.8 (TP 2, FP 1, FN 0) but ROC AUC = 0.5: the 0.7 negative
        # outranks both positives.
        self.thresholded = evaluate_binary_classifier(
            [0, 0, 1, 1], [0.1, 0.7, 0.6, 0.55]
        )
        # ROC AUC = 1.0 but threshold 0.5 misses one positive: F1 = 2/3.
        self.ranker = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.2, 0.45, 0.9])

    def test_fixture_metrics_disagree_as_intended(self):
        self.assertAlmostEqual(self.thresholded["metrics"]["f1"], 0.8)
        self.assertAlmostEqual(self.thresholded["metrics"]["roc_auc"], 0.5)
        self.assertAlmostEqual(self.ranker["metrics"]["f1"], 2 / 3)
        self.assertAlmostEqual(self.ranker["metrics"]["roc_auc"], 1.0)

    def test_default_ranking_follows_the_f1_selection_metric(self):
        rows = compare_model_evaluations(
            {"ranker": self.ranker, "thresholded": self.thresholded}
        )
        self.assertEqual([row["model_id"] for row in rows], ["thresholded", "ranker"])
        self.assertEqual([row["rank"] for row in rows], [1, 2])
        self.assertEqual(rows[0]["score_method"], "predict_proba")

    def test_ranking_metric_can_be_chosen_but_must_be_shared(self):
        rows = compare_model_evaluations(
            {"ranker": self.ranker, "thresholded": self.thresholded},
            primary_metric="roc_auc",
        )
        self.assertEqual(rows[0]["model_id"], "ranker")
        with self.assertRaisesRegex(ValueError, "brier_score"):
            compare_model_evaluations(
                {"ranker": self.ranker}, primary_metric="brier_score"
            )

    def test_probability_and_margin_models_compare_on_shared_metrics(self):
        margin = evaluate_binary_classifier(
            [0, 0, 1, 1], [-2.0, -1.0, 0.5, 1.5], threshold=0.0,
            score_method="decision_function",
        )
        rows = compare_model_evaluations({"svm": margin, "xgboost": self.ranker})
        self.assertEqual(rows[0]["model_id"], "svm")
        self.assertEqual(
            {row["model_id"]: row["score_method"] for row in rows},
            {"svm": "decision_function", "xgboost": "predict_proba"},
        )


class FeatureNameTests(unittest.TestCase):
    def test_frozen_scrum6_names_recover_to_readable_index_aligned_names(self):
        readable = recover_feature_names(SCRUM6_TRANSFORMED, SCRUM6_FEATURES)

        self.assertEqual(len(readable), len(SCRUM6_TRANSFORMED))
        self.assertEqual(
            readable[:10],
            [
                "locality_type = camp",
                "locality_type = rural",
                "locality_type = urban",
                "transport_mode = ambulance",
                "transport_mode = other",
                "transport_mode = private car",
                "transport_mode = public transport",
                "transport_mode = taxi",
                "transport_mode = walking",
                "income_band",
            ],
        )
        self.assertEqual(
            readable[10:],
            [name.split("__", 1)[1] for name in SCRUM6_TRANSFORMED[10:]],
        )

    def test_unknown_transformed_name_is_rejected_not_passed_through(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            recover_feature_names(["numerical__unexpected_field"], SCRUM6_FEATURES)


class EvaluationReportTests(unittest.TestCase):
    def _report(self, evaluation, **overrides):
        arguments = {
            "model_id": "xgboost-fixture",
            "evaluation": evaluation,
            "class_mapping": CLASS_MAPPING,
            "input_features": SCRUM6_FEATURES,
            "transformed_features": SCRUM6_TRANSFORMED,
            "data_status": "synthetic",
            "manifest_sha256": "b" * 64,
            "historical_test_already_seen": True,
        }
        arguments.update(overrides)
        return build_evaluation_report(**arguments)

    def test_probability_and_margin_reports_match_the_schema(self):
        validator = Draft202012Validator(REPORT_SCHEMA)
        probability = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])
        margin = evaluate_binary_classifier(
            [0, 0, 1, 1], [-1.2, 0.3, -0.1, 2.0], threshold=0.0,
            score_method="decision_function",
        )

        for evaluation in (probability, margin):
            report = self._report(evaluation)
            validator.validate(report)
            self.assertEqual(report["split"]["proportions"], [0.7, 0.3])
            self.assertTrue(report["split"]["historical_test_already_seen"])
            self.assertEqual(
                len(report["feature_names"]["readable"]),
                len(report["feature_names"]["transformed"]),
            )

    def test_schema_rejects_protocol_drift(self):
        validator = Draft202012Validator(REPORT_SCHEMA)
        report = self._report(
            evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])
        )

        eighty_twenty = copy.deepcopy(report)
        eighty_twenty["split"]["proportions"] = [0.8, 0.2]
        missing_brier = copy.deepcopy(report)
        del missing_brier["evaluation"]["metrics"]["brier_score"]
        cv_stage = copy.deepcopy(report)
        cv_stage["evaluation"]["stage"] = "training_cv"

        for invalid in (eighty_twenty, missing_brier, cv_stage):
            self.assertFalse(validator.is_valid(invalid))

    def test_registry_metrics_are_flat_numbers(self):
        evaluation = evaluate_binary_classifier([0, 0, 1, 1], [0.1, 0.8, 0.35, 0.9])
        metrics = registry_metrics(evaluation)

        self.assertEqual(set(metrics), set(evaluation["metrics"]))
        self.assertTrue(all(isinstance(value, float) for value in metrics.values()))


if __name__ == "__main__":
    unittest.main()
