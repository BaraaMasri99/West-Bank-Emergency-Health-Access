"""Feature importance for tuned pipelines, computed on training data only.

Two complementary views are produced:

* **Gain importance** (``total_gain``) from the fitted XGBoost booster, per
  transformed feature and summed per source field. It describes how the model
  used each feature when it was fitted. It is biased towards features with many
  split points and says nothing about generalisation.
* **Permutation importance** on held-out cross-validation folds of the
  training partition: the mean drop in ROC AUC when one source field is
  shuffled. It is measured on data the fold model did not see.

Neither view is causal. Importance reflects association in the synthetic
training table, and correlated or derived fields share or split importance.
The locked test partition is never used here.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance

from ml.SCRUM6.shared_preprocessing import FEATURES
from emergency_health_access.ml.evaluation import (
    evaluate_binary_classifier,
    recover_feature_names,
)


PERMUTATION_SCORING = "roc_auc"
PERMUTATION_REPEATS = 10
SEED = 42
LIMITATIONS = [
    "Importance is association in a synthetic training table, not a causal effect.",
    "Gain importance describes how the fitted model split on features; it favours "
    "features with many possible split points and does not measure generalisation.",
    "Permutation importance shuffles one source field at a time on held-out CV folds; "
    "correlated fields (for example distance and travel time) can mask each other.",
    "available_facility_types is derived from the five facility flags; permuting a flag "
    "does not update the derived count, so their importances overlap.",
]


def _source_field(readable_name: str) -> str:
    return readable_name.split(" = ", 1)[0]


def gain_importance(pipeline) -> dict[str, Any]:
    """Normalised total-gain importance per transformed feature and per source field."""
    transformed = list(pipeline.named_steps["preprocessing"].get_feature_names_out())
    readable = recover_feature_names(transformed, FEATURES)
    booster = pipeline.named_steps["model"].get_booster()
    raw = booster.get_score(importance_type="total_gain")
    values = np.array([raw.get(f"f{index}", 0.0) for index in range(len(transformed))])
    total = values.sum()
    shares = values / total if total > 0 else values

    by_source: dict[str, float] = defaultdict(float)
    for name, share in zip(readable, shares):
        by_source[_source_field(name)] += float(share)
    return {
        "method": "xgboost_total_gain_normalised",
        "transformed": [
            {"feature": name, "readable": label, "share": float(share)}
            for name, label, share in sorted(
                zip(transformed, readable, shares), key=lambda item: -item[2]
            )
        ],
        "by_source_field": [
            {"feature": field, "share": share}
            for field, share in sorted(by_source.items(), key=lambda item: -item[1])
        ],
    }


def out_of_fold_analysis(
    best_pipeline,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    folds,
    *,
    threshold: float,
    repeats: int = PERMUTATION_REPEATS,
    score_method: str = "predict_proba",
) -> dict[str, Any]:
    """Refit the selected configuration per CV fold; score and permute held-out folds.

    Returns the out-of-fold evaluation (confusion matrix and ROC from training
    CV, never the test set) and per-source-field permutation importance.
    ``score_method`` is ``predict_proba`` (class-1 probability) or
    ``decision_function`` (margin, e.g. SVM); ROC AUC accepts either.
    """
    scores = np.full(len(X_train), np.nan)
    drops: dict[str, list[float]] = {feature: [] for feature in X_train.columns}
    for fold, (train_index, validation_index) in enumerate(folds):
        model = clone(best_pipeline).fit(
            X_train.iloc[train_index], y_train.iloc[train_index]
        )
        X_validation = X_train.iloc[validation_index]
        y_validation = y_train.iloc[validation_index]
        if score_method == "predict_proba":
            scores[validation_index] = model.predict_proba(X_validation)[:, 1]
        else:
            scores[validation_index] = model.decision_function(X_validation)
        result = permutation_importance(
            model,
            X_validation,
            y_validation,
            scoring=PERMUTATION_SCORING,
            n_repeats=repeats,
            random_state=SEED + fold,
        )
        for feature, fold_drops in zip(X_train.columns, result.importances):
            drops[feature].extend(float(value) for value in fold_drops)

    if np.isnan(scores).any():
        raise ValueError("CV folds did not cover every training row exactly once.")
    evaluation = evaluate_binary_classifier(
        y_train.tolist(), scores.tolist(), threshold=threshold, score_method=score_method
    )
    permutation = sorted(
        (
            {
                "feature": feature,
                "mean_drop": float(np.mean(values)),
                "std_drop": float(np.std(values)),
                "observations": len(values),
            }
            for feature, values in drops.items()
        ),
        key=lambda item: -item["mean_drop"],
    )
    return {
        "out_of_fold_evaluation": evaluation,
        "permutation_importance": {
            "method": "permutation_on_cv_validation_folds",
            "scoring": PERMUTATION_SCORING,
            "repeats_per_fold": repeats,
            "folds": len(folds),
            "features": permutation,
        },
    }
