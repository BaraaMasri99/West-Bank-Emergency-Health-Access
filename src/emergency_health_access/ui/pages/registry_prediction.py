import streamlit as st
from jsonschema.exceptions import ValidationError

from emergency_health_access.contracts.model_runtime import predict, schema, validate_request


def feature_input(field, spec, previous):
    label = field.replace("_", " ").capitalize()
    if "enum" in spec:
        options = spec["enum"]
        return st.selectbox(label, options, index=options.index(previous) if previous in options else 0)
    minimum = spec["minimum"]
    value = minimum if previous is None else previous
    if spec["type"] == "number":
        return st.number_input(label, min_value=float(minimum), value=float(value))
    return st.number_input(label, min_value=minimum, value=value, step=1)


def render(*, selection, registry, predictor, **_):
    options = [None, *registry]
    current = selection.model_id if selection.model_id in registry else None
    model_id = st.selectbox("Registered model", options, index=options.index(current),
                            format_func=lambda value: value or "Select a model")
    selection.select_model(model_id)
    if not registry:
        st.info("No model artifacts are registered.")
    elif predictor is None:
        st.info("The prediction runtime is awaiting an integration adapter.")

    request_schema = schema("prediction_request")
    feature_schema = request_schema["properties"]["features"]["properties"]
    previous = (selection.request or {}).get("features", {})
    with st.form("manual_prediction"):
        st.subheader("Manual prediction inputs")
        features = {field: feature_input(field, spec, previous.get(field))
                    for field, spec in feature_schema.items()}
        submitted = st.form_submit_button("Validate inputs" if predictor is None or not model_id
                                          else "Run prediction")
    if not submitted:
        return

    selection.response = None
    request = {"schema_version": request_schema["properties"]["schema_version"]["const"],
               "features": features}
    try:
        validate_request(request)
        selection.request = request
        if predictor is not None and model_id is not None:
            selection.response = predict(predictor, registry[model_id], request)
            st.json(selection.response)
        else:
            st.success("Prediction inputs validated.")
    except ValidationError as exc:
        st.error(exc.message)
    except (ValueError, OSError) as exc:
        st.error(str(exc))
