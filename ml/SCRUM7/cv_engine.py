import hashlib
import platform
from importlib.metadata import version, PackageNotFoundError
import sklearn
import pandas as pd
import json
import joblib
from pathlib import Path
import numpy as np
from sklearn.model_selection import StratifiedKFold, cross_validate, GridSearchCV
from sklearn.pipeline import Pipeline
from ml.SCRUM6.shared_preprocessing import (
    make_preprocessor,
    resolve_data_path,
    load_frozen_splits,
    feature_target
)

SEED = 42
N_SPLITS = 5

def load_training_data():
    data_path = resolve_data_path()

    splits = load_frozen_splits(data_path)
    train = splits[0]

    X_train, y_train = feature_target(train)

    return X_train, y_train


def validate_training_data(X_train, y_train):
    expected_X, expected_y = load_training_data()

    try:
        pd.testing.assert_frame_equal(
            X_train, expected_X, check_exact=True
        )

        pd.testing.assert_series_equal(
            y_train, expected_y, check_exact=True
        )

    except AssertionError as error:
        raise ValueError(
            "Input data does not match the frozen training split."
        ) from error





def make_cv_splits(X_train, y_train):
    cv = StratifiedKFold(
        n_splits=N_SPLITS,
        shuffle=True,
        random_state=SEED
    )

    return list(cv.split(X_train, y_train))


def validate_folds(X_train, y_train, folds):
    expected_folds = make_cv_splits(X_train, y_train)

    if get_folds_hash(folds) != get_folds_hash(expected_folds):
        raise ValueError(
            "CV folds do not match the approved stratified splits."
        )

def build_pipeline(model):
    return Pipeline([
        ("preprocessing", make_preprocessor()),
        ("model", model)
    ])

def evaluate_cv(model, X_train, y_train, folds):
    validate_training_data(X_train, y_train)
    validate_folds(X_train, y_train, folds)

    pipeline = build_pipeline(model)

    scores = cross_validate(
        pipeline,
        X_train,
        y_train,
        cv=folds,
        scoring=["accuracy", "f1"],
        error_score="raise"
    )

    return scores

def summarize_cv(scores):
    return {
        "accuracy_mean": float(np.mean(scores["test_accuracy"])),
        "accuracy_std": float(np.std(scores["test_accuracy"])),
        "f1_mean": float(np.mean(scores["test_f1"])),
        "f1_std": float(np.std(scores["test_f1"]))
    }
def tune_model(model, param_grid, X_train, y_train, folds):
    validate_training_data(X_train, y_train)
    validate_folds(X_train, y_train, folds)

    pipeline = build_pipeline(model)

    search = GridSearchCV(
        estimator=pipeline,
        param_grid=param_grid,
        cv=folds,
        scoring=["accuracy", "f1"],
        refit="f1",
        error_score="raise"
    )

    search.fit(X_train, y_train)

    search.training_data_hash_ = training_hash(X_train, y_train)
    return search


def training_hash(X_train, y_train):
    training_data = pd.concat([X_train, y_train], axis=1)
    content = training_data.to_csv(index=True, lineterminator="\n")

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def summarize_tuning(search):
    index = search.best_index_
    results = search.cv_results_

    return {
        "best_params": search.best_params_,
        "accuracy_mean": float(results["mean_test_accuracy"][index]),
        "accuracy_std": float(results["std_test_accuracy"][index]),
        "f1_mean": float(results["mean_test_f1"][index]),
        "f1_std": float(results["std_test_f1"][index])
    }

def save_tuning_result(search, model_name, output_dir):

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    model_path = output_dir / f"{model_name}.joblib"
    results_path = output_dir / f"{model_name}_results.json"

    if model_path.exists() or results_path.exists():
        raise FileExistsError(f"Choose a new directory for {model_name}")

    results = summarize_tuning(search)

    settings = get_experiment_settings(search)

    model_params = settings["model_params"]

    missing = model_params.get("missing")

    if isinstance(missing, (float, np.floating)):
        if np.isnan(missing):
            model_params["missing"] = "nan"

    results["experiment_settings"] = settings

    content = json.dumps(
        results,
        indent=4,
        allow_nan=False
    )

    with model_path.open("xb") as binary:
        joblib.dump(search.best_estimator_, binary)
    with results_path.open("x", encoding="utf-8") as output:
        output.write(content)


def environment_versions():
    versions = {"python": platform.python_version()}
    for package in ("scikit-learn", "numpy", "pandas", "scipy", "joblib",
                    "xgboost", "PyYAML", "jsonschema", "streamlit"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def get_experiment_settings(search):
    return {
        "cv_seed": SEED,
        "folds_hash": get_folds_hash(search.cv),
        "training_data_hash": search.training_data_hash_,
        "n_splits": search.n_splits_,
        "shuffle": True,
        "scoring": search.scoring,
        "refit_metric": search.refit,
        "search_method": "GridSearchCV",
        "param_grid": search.param_grid,
        "model_params": search.estimator.named_steps["model"].get_params(),
        "environment": environment_versions(),
        "python_version": platform.python_version(),
        "sklearn_version": sklearn.__version__,
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__
    }
def get_folds_hash(folds):
    fold_indices = [
        {
            "train": train_indices.tolist(),
            "validation": val_indices.tolist()
        }
        for train_indices, val_indices in folds
    ]

    content = json.dumps(fold_indices, sort_keys=True)

    return hashlib.sha256(content.encode("utf-8")).hexdigest()