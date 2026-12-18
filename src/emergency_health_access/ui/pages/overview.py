"""ML overview: project summary built only from saved artifacts."""
from pathlib import Path

import pandas as pd
import streamlit as st

from ml.SCRUM6 import shared_preprocessing as shared
from emergency_health_access.ui import components as ui
from emergency_health_access.ui.pages.results_explainability import load_final_comparison

FAMILY_LABELS = {
    "svm": "Support Vector Machine", "xgboost": "XGBoost", "random_forest": "Random Forest",
    "decision_tree": "Decision Tree", "gaussian_nb": "Naive Bayes", "naive_bayes": "Naive Bayes",
}


def label(family):
    return FAMILY_LABELS.get(family, family.replace("_", " ").title())


def render(*, root, registry, **_):
    ui.intro("Predicts whether a household reports health-access difficulty, using five models "
             "trained on a synthetic, PCBS-compatible household table. Every number below is read "
             "from the saved evaluation artifacts.")
    comparison, problems = load_final_comparison(Path(root))
    for problem in problems:
        st.error(f"Final comparison unavailable: {problem}")
    counts = shared.EXPECTED_COUNTS
    split = (comparison or {}).get("locked_run", {})

    ui.metrics([
        ("Target", "Access difficulty", f"Binary target `{shared.TARGET}`: 0 = no reported difficulty, "
                                        "1 = reported difficulty."),
        ("Households (clean)", f"{counts['clean']:,}", f"{counts['raw']:,} raw rows; "
                                                      f"{counts['excluded']} failed validation."),
        ("Model inputs", f"{len(shared.FEATURES)}", f"{len(shared.RAW_FEATURES)} survey fields plus one "
                                                     "derived facility count."),
        ("Registered models", f"{len(registry)}", "Pipelines in artifacts/models."),
    ])
    st.write("")

    if not comparison:
        ui.empty("Final evaluation not available yet",
                 "The locked test results appear here once the final comparison is saved.")
        return

    best = comparison["models"][0]
    test = best["final_test"]
    ui.highlight(
        "Selected model",
        f"{label(best['model_id'])} · test F1 {test['f1']:.3f}",
        f"Ranked first by F1 on the locked test set (accuracy {test['accuracy']:.3f}, "
        f"ROC AUC {test['roc_auc']:.3f}). Its CV−test F1 gap is {best['cv_minus_test_f1']:+.3f}"
        + (", within one CV standard deviation." if best["gap_within_one_cv_sd"] else "."),
    )
    ui.badges([
        ("Synthetic data", "warning"),
        ("Fixed 70/30 stratified split", "neutral"),
        (f"Random state {shared.SEED}", "neutral"),
        ("5-fold stratified CV", "neutral"),
        ("Test set evaluated once", "brand"),
    ] + ([(f"{split['test_rows']:,} test rows", "neutral")] if "test_rows" in split else []))

    st.subheader("Model comparison at a glance")
    rows = [{
        "Rank": row["rank"], "Model": label(row["model_id"]),
        "CV F1 (mean ± SD)": f"{row['training_cv']['f1_mean']:.3f} ± {row['training_cv']['f1_std']:.3f}",
        "Test accuracy": row["final_test"]["accuracy"], "Test precision": row["final_test"]["precision"],
        "Test recall": row["final_test"]["recall"], "Test F1": row["final_test"]["f1"],
        "Test ROC AUC": row["final_test"]["roc_auc"],
    } for row in comparison["models"]]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
        name: st.column_config.NumberColumn(format="%.3f")
        for name in ("Test accuracy", "Test precision", "Test recall", "Test F1", "Test ROC AUC")
    })
    st.caption("Ranking rule: " + comparison.get("ranking_rule", "F1 on the locked test set."))

    st.subheader("How the workflow fits together")
    ui.card_grid([
        ("Explore the data", "Check rows, missing values, the class balance and feature "
                             "distributions in Data Explorer."),
        ("Review preprocessing", "See how each feature type is imputed, scaled and encoded "
                                 "inside every training fold."),
        ("Train and tune", "Run the five models with the shared CV engine, or review the "
                           "approved tuning results."),
        ("Compare and evaluate", "Compare CV and locked-test metrics, confusion matrices and "
                                 "ROC curves in Results & Explainability."),
        ("Explain", "Read which inputs the selected model relies on, with the limits of "
                    "importance methods."),
        ("Predict", "Enter household values and run the registered pipeline in "
                    "Registry & Prediction."),
    ], columns=3, numbered=True)
