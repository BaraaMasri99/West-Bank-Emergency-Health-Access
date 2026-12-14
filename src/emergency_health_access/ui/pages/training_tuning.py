from pathlib import Path
from uuid import uuid4

import json
import pandas as pd
import streamlit as st

from ml.SCRUM15.train_models import main as train_model


MODELS = {
    "Decision Tree": "decision_tree",
    "Random Forest": "random_forest",
    "Gaussian Naive Bayes": "gaussian_nb",
    "XGBoost": "xgboost",
    "SVM": "svm"
}


def render_saved_results(root):

    results_path = (
        Path(root)
        / "ml/SCRUM15/outputs/training_comparison.json"
    )

    if not results_path.exists():
        st.warning("No saved comparison results found.")
        return

    results = json.loads(
        results_path.read_text(encoding="utf-8")
    )

    if not results:
        st.warning("No comparison results available.")
        return

    labels = {
        value: key
        for key, value in MODELS.items()
    }

    rows = []

    for result in results:

        baseline = result["baseline"]
        tuned = result["tuned"]

        rows.append({
            "Model": labels[result["model_name"]],
            "Baseline Accuracy": baseline["accuracy_mean"],
            "Baseline Accuracy Std": baseline["accuracy_std"],
            "Tuned Accuracy": tuned["accuracy_mean"],
            "Tuned Accuracy Std": tuned["accuracy_std"],
            "Baseline F1": baseline["f1_mean"],
            "Baseline F1 Std": baseline["f1_std"],
            "Tuned F1": tuned["f1_mean"],
            "Tuned F1 Std": tuned["f1_std"],
            "F1 Improvement (pp)": (
                tuned["f1_mean"] - baseline["f1_mean"]
            ) * 100
        })

    df = pd.DataFrame(rows)

    st.divider()
    st.subheader("Saved Model Performance Comparison")

    best = df.loc[df["Tuned F1"].idxmax()]

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Trained Models",
        len(df)
    )

    col2.metric(
        "Best CV Model (F1)",
        best["Model"]
    )

    col3.metric(
        "Best CV F1",
        f'{best["Tuned F1"]:.2%}'
    )

    formats = {
        column: "{:.2%}"
        for column in df.columns
        if column not in ["Model", "F1 Improvement (pp)"]
    }

    formats["F1 Improvement (pp)"] = "{:+.2f}"

    st.dataframe(
        df.style.format(formats),
        hide_index=True
    )

    st.subheader("Accuracy Comparison")

    st.bar_chart(
        df.set_index("Model")[
            ["Baseline Accuracy", "Tuned Accuracy"]
        ],
        stack=False
    )

    st.subheader("F1-Score Comparison")

    st.bar_chart(
        df.set_index("Model")[
            ["Baseline F1", "Tuned F1"]
        ],
        stack=False
    )

    st.caption(
        "These results are based on cross-validation, "
        "not final test evaluation."
    )


def render_best_parameters(root):

    path = (
        Path(root)
        / "ml/SCRUM15/outputs/training_comparison.json"
    )

    if not path.exists():
        return

    results = json.loads(
        path.read_text(encoding="utf-8")
    )

    labels = {
        value: key
        for key, value in MODELS.items()
    }

    st.divider()
    st.subheader("Best Hyperparameters")

    st.caption(
        "Selected parameters and search grids "
        "from the saved training experiments."
    )

    for result in results:

        model_name = result["model_name"]
        name = labels[model_name]

        params = result["tuned"]["best_params"]

        with st.expander(name):

            st.write("Best Parameters")

            df = pd.DataFrame([
                {
                    "Parameter": key.replace("model__", ""),
                    "Best Value": str(value)
                }
                for key, value in params.items()
            ])

            st.dataframe(df, hide_index=True)

            folder = Path(root) / "ml/SCRUM15/outputs"

            if model_name == "gaussian_nb":
                folder = folder / "gaussian_nb"

            settings_path = (
                folder / f"{model_name}_results.json"
            )

            if settings_path.exists():

                saved = json.loads(
                    settings_path.read_text(encoding="utf-8")
                )

                settings = saved["experiment_settings"]

                st.write("Hyperparameter Search Grid")
                st.json(settings["param_grid"])

                st.write("Experiment Configuration")

                st.json({
                    "CV Seed": settings["cv_seed"],
                    "CV Folds": settings["n_splits"],
                    "Shuffle": settings["shuffle"],
                    "Scoring": settings["scoring"],
                    "Refit Metric": settings["refit_metric"],
                    "Search Method": settings["search_method"]
                })

                st.write("Library Versions")

                st.json({
                    "Python": settings["python_version"],
                    "Scikit-learn": settings["sklearn_version"],
                    "NumPy": settings["numpy_version"],
                    "Pandas": settings["pandas_version"]
                })

            else:
                st.warning(
                    "Saved experiment settings not found."
                )


def render_overfitting(root):

    path = (
        Path(root)
        / "ml/SCRUM15/outputs/overfitting_analysis.json"
    )

    if not path.exists():
        st.warning("No saved overfitting analysis found.")
        return

    results = json.loads(
        path.read_text(encoding="utf-8")
    )

    if not results:
        st.warning("No overfitting results available.")
        return

    labels = {
        value: key
        for key, value in MODELS.items()
    }

    st.divider()
    st.subheader("Overfitting Analysis")

    st.caption(
        "Comparison of training and validation scores "
        "before and after hyperparameter tuning."
    )

    metric = st.radio(
        "Evaluation Metric",
        ["F1", "Accuracy"],
        horizontal=True
    )

    metric_key = metric.lower()

    rows = []

    for name, result in results.items():

        for stage in ["baseline", "tuned"]:

            scores = result[stage][metric_key]

            rows.append({
                "Model": labels[name],
                "Stage": stage.capitalize(),
                "Training Score": scores["train_mean"],
                "Validation Score": scores["validation_mean"],
                "Gap (pp)": scores["gap"] * 100
            })

    df = pd.DataFrame(rows)

    st.dataframe(
        df.style.format({
            "Training Score": "{:.2%}",
            "Validation Score": "{:.2%}",
            "Gap (pp)": "{:.2f}"
        }),
        hide_index=True
    )

    st.write("Overfitting Gap Comparison")

    comparison = df.pivot(
        index="Model",
        columns="Stage",
        values="Gap (pp)"
    )

    st.bar_chart(
        comparison[["Baseline", "Tuned"]],
        stack=False
    )

    reduced = (
        comparison["Tuned"] < comparison["Baseline"]
    ).all()

    if reduced:

        st.success(
            "Hyperparameter tuning reduced the overfitting "
            "gap for both tree-based models."
        )

    else:

        st.info(
            "Review the training-validation gaps "
            "to assess the effect of hyperparameter tuning."
        )

    st.caption(
        "This analysis uses the same cross-validation folds "
        "used during tuning, not the final test partition."
    )


def render(*, root, selection, **_):

    st.subheader("Machine Learning Training")

    st.info(
        "All models use the approved frozen synthetic training dataset. "
        "The final test partition is reserved for final evaluation."
    )

    st.subheader("Experiment Settings")

    col1, col2, col3 = st.columns(3)

    col1.metric("Training Samples", "2,283")
    col2.metric("Train / Test", "70 / 30")
    col3.metric("CV Folds", "5")

    col4, col5, col6 = st.columns(3)

    col4.metric("Random Seed", "42")
    col5.metric("Selection Metric", "F1")
    col6.metric("Search Method", "Grid Search")

    st.divider()

    st.subheader("Select Models")

    selected = st.multiselect(
        "Choose models to train",
        options=list(MODELS),
        default=list(MODELS)
    )

    if "scrum15_training_results" not in st.session_state:
        st.session_state.scrum15_training_results = []

    if st.button(
        "Train Selected Models",
        disabled=not selected
    ):

        run_dir = (
            Path(root)
            / "ml/SCRUM15/runs"
            / uuid4().hex
        )

        st.session_state.scrum15_training_results = []

        progress = st.progress(0)
        status = st.empty()

        for index, label in enumerate(selected):

            status.info(f"Training {label}...")

            try:

                result = train_model(
                    MODELS[label],
                    run_dir
                )

                st.session_state.scrum15_training_results.append(
                    result
                )

                st.success(
                    f"{label}: Training completed."
                )

            except Exception as exc:

                st.error(f"{label}: {exc}")

            progress.progress(
                (index + 1) / len(selected)
            )

        status.empty()

        completed = len(
            st.session_state.scrum15_training_results
        )

        if completed == len(selected):

            st.success(
                f"Successfully trained all {completed} selected models."
            )

        else:

            st.warning(
                f"Completed {completed} of {len(selected)} models."
            )

        st.caption(f"Experiment ID: {run_dir.name}")

    results = st.session_state.scrum15_training_results

    if results:

        st.divider()
        st.subheader("Latest Training Results")

        labels = {
            value: key
            for key, value in MODELS.items()
        }

        for result in results:

            with st.expander(
                labels[result["model_name"]]
            ):

                st.write("Baseline Results")
                st.json(result["baseline"])

                st.write("Tuned Results")
                st.json(result["tuned"])

    render_saved_results(root)
    render_best_parameters(root)
    render_overfitting(root)