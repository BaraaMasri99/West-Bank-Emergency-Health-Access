"""Saved models: the registry as stored, with load-test and integrity details."""
import json

import pandas as pd
import streamlit as st

from emergency_health_access.ui import components as ui

RUNTIME_REGISTRY = "artifacts/evaluation/runtime_registry.json"


def render(*, root, registry, **_):
    ui.intro("Model pipelines saved in artifacts/models. Each one bundles its preprocessing, "
             "so a prediction uses the same steps that were evaluated.")
    if not registry:
        ui.empty("No saved models", "Train and register a model to list it here.")
        return
    runtime = {}
    try:
        index = json.loads((root / RUNTIME_REGISTRY).read_text(encoding="utf-8"))
        runtime = {row["model_id"]: row for row in index.get("models", [])}
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError) as exc:
        st.warning(f"Runtime registry unavailable. {exc}")

    passed = sum(entry.get("load_test_status") == "passed" for entry in registry.values())
    selected = next((model_id for model_id, row in runtime.items() if row.get("selected")), None)
    ui.metrics([
        ("Saved pipelines", str(len(registry)), None),
        ("Load test passed", f"{passed} / {len(registry)}", "Reloaded and compared with the "
                                                           "scores recorded at save time."),
        ("Selected for prediction", selected or "—", "Chosen by the locked final test."),
    ])
    st.write("")

    rows = []
    for model_id, entry in registry.items():
        metrics = entry.get("metrics", {})
        rows.append({
            "Model": model_id,
            "Selected": model_id == selected,
            "Stage": entry.get("evaluation_stage", "—"),
            "Score method": entry.get("score_method"),
            "Threshold": entry.get("threshold"),
            "CV F1": metrics.get("f1_mean"),
            "Test F1": metrics.get("f1"),
            "Load test": entry.get("load_test_status", "—"),
            "Trained": str(entry.get("trained_at", "—"))[:19].replace("T", " "),
            "scikit-learn": entry.get("sklearn_version", "—"),
            "Data": entry.get("data_status", "—"),
        })
    frame = pd.DataFrame(rows).sort_values(["Selected", "Test F1"], ascending=[False, False])
    st.dataframe(frame, hide_index=True, width="stretch", column_config={
        "Selected": st.column_config.CheckboxColumn(),
        "CV F1": st.column_config.NumberColumn(format="%.3f"),
        "Test F1": st.column_config.NumberColumn(format="%.3f"),
    })
    st.caption("SVM scores use decision_function with threshold 0.0. The other models use "
               "predict_proba with threshold 0.5. A score equal to the threshold is class 1.")

    model_id = st.selectbox("Saved model details", list(registry), key="saved_model_detail")
    entry = registry[model_id]
    left, right = st.columns(2)
    with left:
        st.markdown("**Class mapping**")
        st.dataframe(pd.DataFrame([{"Class": k, "Meaning": v}
                                   for k, v in entry.get("class_mapping", {}).items()]),
                     hide_index=True, width="stretch")
        st.markdown("**Input features**")
        st.write(", ".join(entry.get("input_features", [])) or "—")
    with right:
        st.markdown("**Integrity**")
        st.json({key: entry.get(key) for key in (
            "model_version", "artifact_file", "artifact_sha256", "feature_schema_version",
            "load_test_status")}, expanded=False)
        if model_id in runtime:
            st.markdown("**Runtime check**")
            st.json(runtime[model_id], expanded=False)
