import json
from pathlib import Path

from ml.SCRUM7.cv_engine import (
    load_training_data,
    make_cv_splits,
    evaluate_cv,
    summarize_cv,
    get_folds_hash
)

from ml.SCRUM15.model_configs import (
    get_decision_tree_config,
    get_random_forest_config,
    get_xgboost_config,
    get_svm_config
)


OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"


def main():

    output_path = OUTPUT_DIR / "training_comparison.json"
    if output_path.exists():
        raise FileExistsError(output_path)
    X, y = load_training_data()
    folds = make_cv_splits(X, y)

    configs = {
        "decision_tree": get_decision_tree_config,
        "random_forest": get_random_forest_config,
        "gaussian_nb": None,
        "xgboost": lambda: get_xgboost_config(y),
        "svm": get_svm_config
    }

    all_results = []

    for name, get_config in configs.items():

        print(f"Preparing {name}...")

        folder = OUTPUT_DIR

        if name == "gaussian_nb":
            folder = OUTPUT_DIR / "gaussian_nb"

        saved = json.loads(
            (folder / f"{name}_results.json")
            .read_text(encoding="utf-8")
        )

        settings = saved.pop("experiment_settings")

        if settings["folds_hash"] != get_folds_hash(folds):
            raise ValueError(f"{name}: unexpected CV folds")

        if name == "gaussian_nb":

            handoff = json.loads(
                (folder / "handoff.json")
                .read_text(encoding="utf-8")
            )

            baseline = handoff["baseline"]

        else:

            model, _ = get_config()

            baseline = summarize_cv(
                evaluate_cv(model, X, y, folds)
            )

        all_results.append({
            "model_name": name,
            "baseline": baseline,
            "tuned": saved
        })

    with output_path.open("x", encoding="utf-8") as output:
        json.dump(all_results, output, indent=4, allow_nan=False)

    print("Training comparison saved successfully.")


if __name__ == "__main__":
    main()