"""Shared binary-classification evaluation and reporting helpers.

These helpers implement the locked final-evaluation protocol in
``docs/handoffs/M3_XGBoost_Final_Evaluation.md``. They are pure Python so the
metric calculations can be verified with hand-calculated fixtures and reused for
all five models, whether a model exposes class-1 probabilities
(``predict_proba``) or unbounded margins (``decision_function``, e.g. SVM).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


SCORE_METHODS = ("predict_proba", "decision_function")
POSITIVE_CLASS = 1
CLASS_LABELS = (0, 1)
# Metrics that are defined for every score method. Brier score is added only for
# probability outputs because it is meaningless for unbounded margins.
RANKING_METRICS = ("f1", "roc_auc", "average_precision", "accuracy")


def _validated_inputs(
    y_true: Sequence[int],
    scores: Sequence[float],
    threshold: float,
    score_method: str,
) -> tuple[list[int], list[float], float]:
    if score_method not in SCORE_METHODS:
        raise ValueError(f"score_method must be one of {SCORE_METHODS}.")
    if len(y_true) == 0:
        raise ValueError("y_true must contain at least one observation.")
    if len(y_true) != len(scores):
        raise ValueError("y_true and scores must have the same length.")
    probability_scale = score_method == "predict_proba"
    if not math.isfinite(threshold) or (
        probability_scale and not 0 <= threshold <= 1
    ):
        raise ValueError(
            "threshold must be finite, and between 0 and 1 for probabilities."
        )

    labels: list[int] = []
    values: list[float] = []
    for label in y_true:
        if label not in CLASS_LABELS:
            raise ValueError("y_true must contain only binary labels 0 and 1.")
        labels.append(int(label))
    for score in scores:
        value = float(score)
        if not math.isfinite(value):
            raise ValueError("scores must be finite.")
        if probability_scale and not 0 <= value <= 1:
            raise ValueError("probabilities must be between 0 and 1.")
        values.append(value)
    if len(set(labels)) != 2:
        raise ValueError("ROC/AUC evaluation requires both classes in y_true.")
    return labels, values, float(threshold)


def _roc_curve(
    labels: Sequence[int], scores: Sequence[float]
) -> tuple[dict[str, list[float | None]], float, float]:
    """Return ROC coordinates, trapezoidal AUC and step-wise average precision.

    Tied scores are processed as one group, so they never split across ROC
    points. The first point is ``(0, 0)`` with a ``None`` threshold standing for
    positive infinity.
    """
    positive_count = sum(labels)
    negative_count = len(labels) - positive_count
    ranked = sorted(zip(scores, labels), reverse=True)

    false_positive_rate = [0.0]
    true_positive_rate = [0.0]
    thresholds: list[float | None] = [None]
    true_positives = 0
    false_positives = 0
    average_precision = 0.0
    previous_recall = 0.0
    index = 0

    while index < len(ranked):
        score = ranked[index][0]
        group_positives = 0
        group_negatives = 0
        while index < len(ranked) and ranked[index][0] == score:
            if ranked[index][1] == 1:
                group_positives += 1
            else:
                group_negatives += 1
            index += 1

        true_positives += group_positives
        false_positives += group_negatives
        recall = true_positives / positive_count
        precision = true_positives / (true_positives + false_positives)
        average_precision += (recall - previous_recall) * precision
        previous_recall = recall

        false_positive_rate.append(false_positives / negative_count)
        true_positive_rate.append(recall)
        thresholds.append(score)

    area = sum(
        (false_positive_rate[i] - false_positive_rate[i - 1])
        * (true_positive_rate[i] + true_positive_rate[i - 1])
        / 2
        for i in range(1, len(false_positive_rate))
    )
    return (
        {
            "false_positive_rate": false_positive_rate,
            "true_positive_rate": true_positive_rate,
            "thresholds": thresholds,
        },
        area,
        average_precision,
    )


def evaluate_binary_classifier(
    y_true: Sequence[int],
    scores: Sequence[float],
    *,
    threshold: float = 0.5,
    score_method: str = "predict_proba",
) -> dict[str, Any]:
    """Return thresholded metrics, a fixed-order confusion matrix, and ROC data.

    ``scores`` are class-1 scores: probabilities for ``predict_proba`` or
    margins for ``decision_function``. A score equal to the threshold is
    predicted as class 1, matching the shared prediction runtime.
    """
    labels, values, threshold = _validated_inputs(
        y_true, scores, threshold, score_method
    )
    predictions = [int(score >= threshold) for score in values]

    true_negative = false_positive = false_negative = true_positive = 0
    for actual, predicted in zip(labels, predictions):
        if actual == 0 and predicted == 0:
            true_negative += 1
        elif actual == 0:
            false_positive += 1
        elif predicted == 0:
            false_negative += 1
        else:
            true_positive += 1

    def ratio(numerator: int | float, denominator: int | float) -> float:
        return numerator / denominator if denominator else 0.0

    precision = ratio(true_positive, true_positive + false_positive)
    recall = ratio(true_positive, true_positive + false_negative)
    specificity = ratio(true_negative, true_negative + false_positive)
    f1 = ratio(2 * precision * recall, precision + recall)
    roc, roc_auc, average_precision = _roc_curve(labels, values)

    metrics = {
        "accuracy": ratio(true_positive + true_negative, len(labels)),
        "precision": precision,
        "recall": recall,
        "specificity": specificity,
        "f1": f1,
        "balanced_accuracy": (recall + specificity) / 2,
        "roc_auc": roc_auc,
        "average_precision": average_precision,
    }
    if score_method == "predict_proba":
        metrics["brier_score"] = (
            sum((score - label) ** 2 for label, score in zip(labels, values))
            / len(labels)
        )

    return {
        "score_method": score_method,
        "threshold": threshold,
        "positive_class": POSITIVE_CLASS,
        "test_size": len(labels),
        "metrics": metrics,
        "confusion_matrix": {
            "labels": list(CLASS_LABELS),
            "true_negative": true_negative,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_positive": true_positive,
        },
        "roc_curve": {**roc, "auc": roc_auc},
    }


def compare_model_evaluations(
    evaluations: Mapping[str, Mapping[str, Any]],
    *,
    primary_metric: str = "f1",
    tie_breakers: Sequence[str] = ("roc_auc", "average_precision"),
) -> list[dict[str, Any]]:
    """Create comparable metric rows ranked by the protocol's selection metric.

    The default ranks by F1, matching the shared SCRUM-7 engine's refit metric,
    then ROC AUC and average precision, then model ID for a stable order. Each
    row keeps the model's score method and threshold so differently scaled
    scores are never compared as if they were probabilities.
    """
    for metric in (primary_metric, *tie_breakers):
        if metric not in RANKING_METRICS:
            raise ValueError(
                f"Ranking metric '{metric}' is not available for every model."
            )
    rows = [
        {
            "model_id": model_id,
            "score_method": result["score_method"],
            "threshold": result["threshold"],
            **result["metrics"],
        }
        for model_id, result in evaluations.items()
    ]
    ranked = sorted(
        rows,
        key=lambda row: (
            -row[primary_metric],
            *(-row[metric] for metric in tie_breakers),
            row["model_id"],
        ),
    )
    for rank, row in enumerate(ranked, start=1):
        row["rank"] = rank
    return ranked


def build_evaluation_report(
    *,
    model_id: str,
    evaluation: Mapping[str, Any],
    class_mapping: Mapping[str, str],
    input_features: Sequence[str],
    transformed_features: Sequence[str],
    data_status: str,
    manifest_sha256: str,
    historical_test_already_seen: bool,
) -> dict[str, Any]:
    """Assemble the locked final-test report described by
    ``schemas/model_evaluation_metadata.schema.json``.

    Readable names are recovered here so the report always carries
    index-aligned transformed and readable feature names.
    """
    readable = recover_feature_names(transformed_features, input_features)
    return {
        "schema_version": "1.0",
        "model_id": model_id,
        "target_name": "health_access_difficulty",
        "class_mapping": dict(class_mapping),
        "positive_class": POSITIVE_CLASS,
        "score_method": evaluation["score_method"],
        "threshold": evaluation["threshold"],
        "feature_names": {
            "input": list(input_features),
            "transformed": list(transformed_features),
            "readable": readable,
        },
        "data_status": data_status,
        "split": {
            "strategy": "train_test",
            "proportions": [0.7, 0.3],
            "random_state": 42,
            "stratified": True,
            "locked": True,
            "manifest_sha256": manifest_sha256,
            "historical_test_already_seen": historical_test_already_seen,
        },
        "evaluation": {
            "stage": "final_test",
            "test_size": evaluation["test_size"],
            "metrics": dict(evaluation["metrics"]),
            "confusion_matrix": dict(evaluation["confusion_matrix"]),
            "roc_curve": dict(evaluation["roc_curve"]),
        },
    }


def registry_metrics(evaluation: Mapping[str, Any]) -> dict[str, float]:
    """Flatten final-test metrics into the shared model-registry ``metrics`` map."""
    return {name: float(value) for name, value in evaluation["metrics"].items()}


def recover_feature_names(
    transformed_names: Sequence[str], input_feature_names: Sequence[str]
) -> list[str]:
    """Map transformer-prefixed and one-hot names back to readable source fields.

    ``nominal__transport_mode_private_car`` becomes
    ``transport_mode = private car`` and ``numerical__household_size`` becomes
    ``household_size``. Longer source names are matched first so a field whose
    name is a prefix of another field is never matched by mistake.
    """
    if any(not isinstance(name, str) or not name for name in input_feature_names):
        raise ValueError("input_feature_names must contain non-empty strings.")
    features = sorted(input_feature_names, key=len, reverse=True)
    readable: list[str] = []
    for transformed_name in transformed_names:
        if not isinstance(transformed_name, str) or not transformed_name:
            raise ValueError("transformed_names must contain non-empty strings.")
        name = transformed_name.split("__", 1)[-1]
        for feature in features:
            if name == feature:
                break
            if name.startswith(f"{feature}_"):
                category = name[len(feature) + 1 :].replace("_", " ")
                name = f"{feature} = {category}"
                break
            if name.startswith(f"{feature}="):
                name = f"{feature} = {name[len(feature) + 1:]}"
                break
        else:
            raise ValueError(
                f"Transformed feature '{transformed_name}' does not match any input feature."
            )
        readable.append(name)
    if len(set(readable)) != len(readable):
        raise ValueError("Recovered feature names must be unique.")
    return readable
