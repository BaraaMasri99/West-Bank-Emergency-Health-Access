import json
from pathlib import Path

from sklearn.model_selection import cross_validate

from ml.SCRUM7.cv_engine import (
    load_training_data,
    make_cv_splits,
    build_pipeline,
    validate_training_data,
    validate_folds
)

from ml.SCRUM15.model_configs import (
    get_decision_tree_config,
    get_random_forest_config
)


OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"


def evaluate_overfitting(model, params, X, y, folds):

    pipeline = build_pipeline(model)
    pipeline.set_params(**params)

    scores = cross_validate(
        pipeline,
        X,
        y,
        cv=folds,
        scoring=["accuracy", "f1"],
        return_train_score=True,
        error_score="raise"
    )

    results = {}

    for metric in ["accuracy", "f1"]:

        train_mean = float(
            scores[f"train_{metric}"].mean()
        )

        validation_mean = float(
            scores[f"test_{metric}"].mean()
        )

        results[metric] = {
            "train_mean": train_mean,
            "validation_mean": validation_mean,
            "gap": train_mean - validation_mean
        }

    return results


def main():

    output_path = OUTPUT_DIR / "overfitting_analysis.json"
    if output_path.exists():
        raise FileExistsError(output_path)
    X, y = load_training_data()
    folds = make_cv_splits(X, y)

    validate_training_data(X, y)
    validate_folds(X, y, folds)

    configs = {
        "decision_tree": get_decision_tree_config,
        "random_forest": get_random_forest_config
    }

    all_results = {}

    for name, get_config in configs.items():

        model, _ = get_config()

        saved = json.loads(
            (OUTPUT_DIR / f"{name}_results.json")
            .read_text(encoding="utf-8")
        )

        best_params = saved["best_params"]

        all_results[name] = {
            "baseline": evaluate_overfitting(
                model, {}, X, y, folds
            ),
            "tuned": evaluate_overfitting(
                model, best_params, X, y, folds
            )
        }

    with output_path.open("x", encoding="utf-8") as output:
        json.dump(all_results, output, indent=4, allow_nan=False)

    print(json.dumps(all_results, indent=4))


if __name__ == "__main__":
    main()