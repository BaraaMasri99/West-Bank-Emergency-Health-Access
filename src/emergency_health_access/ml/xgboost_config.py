"""Load the XGBoost search configuration for the shared SCRUM-7 engine.

The configuration is checked against the locked protocol (70/30 stratified
split, seed 42, five shuffled stratified folds, F1 selection, fixed 0.5
probability threshold) before any grid is produced, so a drifting config fails
loudly instead of silently tuning under a different protocol.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = PROJECT_ROOT / "config/models/xgboost.yaml"
SEED = 42
N_SPLITS = 5
SPLIT_PROPORTIONS = [0.70, 0.30]
IMBALANCE_PARAMETER = "model__scale_pos_weight"


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    validate_protocol(config)
    return config


def validate_protocol(config: dict[str, Any]) -> None:
    """Raise ``ValueError`` if the config departs from the locked protocol."""
    split = config.get("split", {})
    cv = config.get("cross_validation", {})
    checks = {
        "split proportions must be 70/30": split.get("proportions") == SPLIT_PROPORTIONS,
        "split must be stratified": split.get("stratified") is True,
        "split random_state must be 42": split.get("random_state") == SEED,
        "CV must be StratifiedKFold": cv.get("splitter") == "StratifiedKFold",
        "CV must use five folds": cv.get("n_splits") == N_SPLITS,
        "CV must shuffle with seed 42": cv.get("shuffle") is True
        and cv.get("random_state") == SEED,
        "selection metric must be f1 (SCRUM-7 refit metric)": config.get(
            "selection_metric"
        )
        == "f1",
        "score method must be predict_proba": config.get("score_method")
        == "predict_proba",
        "threshold must be fixed at 0.5 before the final test": config.get("threshold")
        == 0.5
        and config.get("threshold_policy") == "fixed_before_final_test",
        "estimator random_state must be 42": config.get("estimator_params", {}).get(
            "random_state"
        )
        == SEED,
    }
    failures = [message for message, passed in checks.items() if not passed]
    grid = config.get("param_grid")
    if not isinstance(grid, dict) or not grid:
        failures.append("param_grid must be a non-empty mapping")
    elif any(not key.startswith("model__") for key in grid):
        failures.append("param_grid keys must use the engine's 'model__' prefix")
    elif set(grid.get(IMBALANCE_PARAMETER, [])) != set(
        config.get("imbalance", {}).get("options", {})
    ):
        failures.append("scale_pos_weight grid must list the declared imbalance options")
    if failures:
        raise ValueError("XGBoost config breaks the locked protocol: " + "; ".join(failures))


def balanced_scale_pos_weight(y_train: Sequence[int]) -> float:
    """Return ``negative_count / positive_count`` from training labels only."""
    labels = list(y_train)
    if any(label not in (0, 1) for label in labels):
        raise ValueError("Training labels must be binary 0/1.")
    positives = sum(labels)
    negatives = len(labels) - positives
    if positives == 0 or negatives == 0:
        raise ValueError("Training labels must contain both classes.")
    return negatives / positives


def build_param_grid(config: dict[str, Any], y_train: Sequence[int]) -> dict[str, list]:
    """Return a GridSearchCV grid with named imbalance options resolved.

    ``y_train`` must be the training partition. The test partition is never an
    input, so the class ratio cannot leak from the locked test set. Stratified
    folds keep each fold's ratio within rounding of the partition ratio.
    """
    validate_protocol(config)
    resolved = {
        "unweighted": 1.0,
        "balanced": balanced_scale_pos_weight(y_train),
    }
    grid = {key: list(values) for key, values in config["param_grid"].items()}
    grid[IMBALANCE_PARAMETER] = [resolved[name] for name in grid[IMBALANCE_PARAMETER]]
    return grid


def candidate_count(grid: dict[str, list]) -> int:
    count = 1
    for values in grid.values():
        count *= len(values)
    return count
