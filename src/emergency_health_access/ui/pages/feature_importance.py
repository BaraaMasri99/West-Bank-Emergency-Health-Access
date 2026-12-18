"""Feature importance for the model selected by the locked final test."""
from pathlib import Path

import streamlit as st

from emergency_health_access.ui import components as ui
from emergency_health_access.ui.pages.results_explainability import (
    load_final_comparison, render_selected_importance,
)


def render(*, root, **_):
    ui.intro("Which inputs the selected model relies on most. Importance describes the model's "
             "behaviour on synthetic training folds. It does not show cause and effect.")
    comparison, problems = load_final_comparison(Path(root))
    for problem in problems:
        st.error(f"Final comparison unavailable: {problem}")
    importance = (comparison or {}).get("selected_model_importance")
    if not importance:
        ui.empty("No feature importance yet",
                 "It appears here after the final comparison records importance for the "
                 "selected model.")
        return
    method = importance["permutation_importance"]
    top = sorted(method["features"], key=lambda row: row["mean_drop"], reverse=True)
    ui.metrics([
        ("Selected model", importance["model_id"].upper(), None),
        ("Method", "Permutation", f"Scoring: {method.get('scoring', 'roc_auc')}"),
        ("Most important input", top[0]["feature"].replace("_", " ") if top else "—", None),
        ("Top ROC AUC drop", ui.fmt(top[0]["mean_drop"]) if top else "—",
         "Mean drop in ROC AUC when this input is shuffled."),
    ])
    st.write("")
    render_selected_importance(importance)
    st.caption("The model detail for every registered model, including its own importance "
               "analysis, is on Results & Explainability.")
