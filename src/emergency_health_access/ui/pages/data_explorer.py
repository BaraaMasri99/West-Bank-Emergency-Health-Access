import csv

import streamlit as st

DATASET = "Virtual_PCBS_Compatible_Health_Access_Classification_Dataset"
FEATURES_FILE = f"data/synthetic/{DATASET}.csv"


def render(*, root, selection, **_):
    st.caption("Synthetic PCBS-compatible household data for academic analysis.")
    path = root / FEATURES_FILE
    try:
        with path.open(newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            rows = [row for _, row in zip(range(20), reader)]
    except OSError as exc:
        st.error(f"Dataset unavailable. {exc}")
        return
    st.dataframe(rows)
    if st.button("Select this dataset"):
        selection.dataset_id = DATASET
    if selection.dataset_id == DATASET:
        st.success("Dataset selected for this session.")
