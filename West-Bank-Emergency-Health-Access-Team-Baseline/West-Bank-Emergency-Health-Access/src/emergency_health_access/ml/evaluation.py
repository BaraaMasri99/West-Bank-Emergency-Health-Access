"""Shared binary-classification evaluation and reporting helpers."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def _validated_inputs(
    y_true: Sequence[int],
    probabilities: Sequence[float],
    threshold: float,
) -> tuple[list[int], list[float], float]:
    if len(y_true) == 0:
        raise ValueError("y_true must contain at least one observation.")
    if len(y_true) != len(probabilities):
        raise ValueError("y_true and probabilities must have the same length.")
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be a finite value between 0 and 1.")

    labels: list[int] = []
    scores: list[float] = []
    for label in y_true:
        if label not in (0, 1):
            raise ValueError("y_true must contain only binary labels 0 and 1.")
        labels.append(int(label))
    for probability in probabilities:
        score = float(probability)
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("probabilities must be finite values between 0 and 1.")
        scores.append(score)
    if len(set(labels)) != 2:
        raise ValueError("ROC/AUC evaluation requires both classes in y_true.")
    return labels, scores, float(threshold)


def _roc_curve(
    labels: Sequence[int], scores: Sequence[float]
) -> tuple[dict[str, list[float | None]], float, float]:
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
    probabilities: Sequence[float],
    *,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Return thresholded metrics, a fixed-order confusion matrix, and ROC data."""
    labels, scores, threshold = _validated_inputs(y_true, probabilities, threshold)
    predictions = [int(score >= threshold) for score in scores]

    true_negative = sum(
        actual == 0 and predicted == 0
        for actual, predicted in zip(labels, predictions)
    )
    false_positive = sum(
        actual == 0 and predicted == 1
        for actual, predicted in zip(labels, predictions)
    )
    false_negative = sum(
        actual == 1 and predicted == 0
        for actual, predicted in zip(labels, predictions)
    )
    true_positive = sum(
        actual == 1 and predicted == 1
        for actual, predicted in zip(labels, predictions)
    )

    def ratio(numerator: int | float, denominator: int | float) -> float:
        return numerator / denominator if denominator else 0.0

    precision = ratio(true_positive, true_positive + false_positive)
    recall = ratio(true_positive, true_positive + false_negative)
    specificity = ratio(true_negative, true_negative + false_positive)
    f1 = ratio(2 * precision * recall, precision + recall)
    roc, roc_auc, average_precision = _roc_curve(labels, scores)
    brier_score = (
        sum((score - label) ** 2 for label, score in zip(labels, scores))
        / len(labels)
    )

    return {
        "threshold": threshold,
        "metrics": {
            "accuracy": ratio(true_positive + true_negative, len(labels)),
            "precision": precision,
            "recall": recall,
            "specificity": specificity,
            "f1": f1,
            "balanced_accuracy": (recall + specificity) / 2,
            "roc_auc": roc_auc,
            "average_precision": average_precision,
            "brier_score": brier_score,
        },
        "confusion_matrix": {
            "labels": [0, 1],
            "true_negative": true_negative,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_positive": true_positive,
        },
        "roc_curve": {**roc, "auc": roc_auc},
    }


def compare_model_evaluations(
    evaluations: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Create comparable metric rows, ranked by ROC AUC then average precision."""
    rows = [
        {
            "model_id": model_id,
            "threshold": result["threshold"],
            **result["metrics"],
        }
        for model_id, result in evaluations.items()
    ]
    return sorted(
        rows,
        key=lambda row: (
            -row["roc_auc"],
            -row["average_precision"],
            row["model_id"],
        ),
    )


def recover_feature_names(
    transformed_names: Sequence[str], input_feature_names: Sequence[str]
) -> list[str]:
    """Map transformer-prefixed and one-hot names back to readable source fields."""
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
                name = feature
                break
            if name.startswith(f"{feature}_"):
                category = name[len(feature) + 1 :].replace("_", " ")
                name = f"{feature} = {category}"
                break
            if name.startswith(f"{feature}="):
                name = f"{feature} = {name[len(feature) + 1:]}"
                break
        readable.append(name)
    return readable
