"""Shared navigation and per-browser-session selections."""
from dataclasses import dataclass
import json
from pathlib import Path

import streamlit as st

from emergency_health_access.contracts.model_runtime import Predictor, load_registry
from emergency_health_access.gis.access_risk import EVALUATED_MODEL
from emergency_health_access.ui.pages import (
    data_explorer, gis_assistant, registry_prediction, results_explainability, training_tuning,
)


@dataclass
class Selections:
    ml_page: str = "Data Explorer"
    dataset_id: str | None = None
    model_id: str | None = None
    gis_source_id: str | None = None
    request: dict | None = None
    response: dict | None = None

    def select_model(self, model_id):
        if self.model_id != model_id:
            self.response = None
        self.model_id = model_id


PAGES = {
    "Data Explorer": data_explorer,
    "Training & Tuning": training_tuning,
    "Results & Explainability": results_explainability,
    "Registry & Prediction": registry_prediction,
    "GIS Assistant": gis_assistant,
}


def render(root: Path, predictor: Predictor | None = None, *, scenario_handlers=None):
    if "selections" not in st.session_state:
        st.session_state.selections = Selections()
    selection = st.session_state.selections
    try:
        registry = load_registry(root / "artifacts" / "models")
    except (OSError, ValueError) as exc:
        registry = {}
        st.error(f"Model registry unavailable. {exc}")

    if selection.model_id not in registry:
        selection.select_model(None)

    st.sidebar.title("Emergency Health Access")
    mode = st.sidebar.radio("Mode", ["Machine Learning", "GIS"], key="app_mode")
    page = "GIS Assistant"
    if mode == "Machine Learning":
        ml_pages = list(PAGES)[:-1]
        page = st.sidebar.radio("ML page", ml_pages, index=ml_pages.index(selection.ml_page),
                                key="ml_page_widget")
        selection.ml_page = page
    st.title(page)
    if mode == "GIS":
        gis_assistant.render(root=root, selection=selection, scenario_handlers=scenario_handlers)
    else:
        preferred_model_id = None
        if page == "Registry & Prediction" and (root / EVALUATED_MODEL).is_file():
            try:
                preferred_model_id = json.loads((root / EVALUATED_MODEL).read_text(encoding="utf-8"))["model_id"]
            except (OSError, ValueError, KeyError, TypeError) as exc:
                st.error(f"Selected model metadata unavailable. {exc}")
        PAGES[page].render(root=root, selection=selection, registry=registry, predictor=predictor,
                           preferred_model_id=preferred_model_id)
