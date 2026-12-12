import streamlit as st


def render(*, selection, registry, **_):
    entry = registry.get(selection.model_id)
    if entry is None:
        st.info("Select a model in Registry & Prediction to view its evaluation metadata.")
        return
    st.subheader(entry["model_id"])
    st.write("Data status", entry["data_status"])
    st.write("Class labels", entry["class_mapping"])
    if entry.get("evaluation_stage") == "training_cv":
        st.caption("Metrics from training cross-validation")
    st.write("Evaluation metrics", entry["metrics"])
    st.write("Score and threshold", entry["score_method"], entry["threshold"])
    st.write("Readable feature names", entry["feature_names"])
    if selection.response is not None:
        st.subheader("Latest prediction")
        st.json(selection.response)
