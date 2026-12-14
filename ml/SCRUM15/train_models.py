import json
from pathlib import Path
from uuid import uuid4

from ml.SCRUM12.naive_bayes import run as run_naive_bayes
from ml.SCRUM7.cv_engine import (
    load_training_data,
    make_cv_splits,
    evaluate_cv,
    summarize_cv,
    tune_model,
    summarize_tuning,
    save_tuning_result
)

from ml.SCRUM15.model_configs import (
    get_decision_tree_config,
    get_random_forest_config,
    get_xgboost_config,
    get_svm_config
)

OUTPUT_DIR = "ml/SCRUM15/outputs"


def save_training_summary(
    model_name, baseline_results,
    tuned_results, output_dir
):
    summary = {
        "model_name": model_name,
        "baseline": baseline_results,
        "tuned": tuned_results
    }

    summary_path = Path(output_dir) / "training_summary.json"

    summary_path.write_text(
        json.dumps(summary, indent=4, allow_nan=False),
        encoding="utf-8"
    )

    return summary




def train_single_model(
    model_name, model, param_grid,
    X_train, y_train, folds, output_dir
):

    print(f"Training {model_name}...")

    baseline_scores = evaluate_cv(
        model, X_train, y_train, folds
    )

    baseline_results = summarize_cv(baseline_scores)

    print("Baseline results:", baseline_results)

    search = tune_model(
        model, param_grid, X_train, y_train, folds
    )

    tuned_results = summarize_tuning(search)

    print("Tuned results:", tuned_results)

    save_tuning_result(search, model_name, output_dir)



    return save_training_summary(
        model_name,
        baseline_results,
        tuned_results,
        output_dir
    )

def train_gaussian_nb(output_dir):
    output_dir = Path(output_dir)

    run_naive_bayes(output_dir)

    results = json.loads(
        (output_dir / "gaussian_nb_results.json")
        .read_text(encoding="utf-8")
    )

    handoff = json.loads(
        (output_dir / "handoff.json")
        .read_text(encoding="utf-8")
    )

    results.pop("experiment_settings")

    return save_training_summary(
        "gaussian_nb",
        handoff["baseline"],
        results,
        output_dir
    )



def main(model_name="decision_tree", run_dir=None):

    if run_dir is None:
        run_dir = Path("ml/SCRUM15/runs") / uuid4().hex

    output_dir = Path(run_dir) / model_name

    if model_name == "gaussian_nb":
        return train_gaussian_nb(output_dir)

    X_train, y_train = load_training_data()
    folds = make_cv_splits(X_train, y_train)

    configs = {
        "decision_tree": get_decision_tree_config,
        "random_forest": get_random_forest_config,
        "xgboost": lambda: get_xgboost_config(y_train),
        "svm": get_svm_config
    }

    if model_name not in configs:
        raise ValueError(f"Unknown model: {model_name}")

    output_dir.mkdir(parents=True, exist_ok=False)

    model, param_grid = configs[model_name]()

    results = train_single_model(
        model_name,
        model,
        param_grid,
        X_train,
        y_train,
        folds,
        output_dir
    )

    print("Training completed successfully.")
    return results

def train_all_models():

    models = [
        "decision_tree",
        "random_forest",
        "gaussian_nb",
        "xgboost",
        "svm"
    ]

    run_dir = Path("ml/SCRUM15/runs") / uuid4().hex

    all_results = []

    for model_name in models:
        results = main(model_name, run_dir)
        all_results.append(results)

    return all_results




if __name__ == "__main__":
    main()