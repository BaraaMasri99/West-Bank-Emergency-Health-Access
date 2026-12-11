import streamlit as st
import yaml


def render(*, root, selection, **_):
    st.write("Selected dataset", selection.dataset_id or "Select a dataset in Data Explorer.")
    with (root / "config/models/svm.yaml").open(encoding="utf-8") as source:
        config = yaml.safe_load(source)
    st.subheader("SVM tuning configuration")
    st.json(config)
