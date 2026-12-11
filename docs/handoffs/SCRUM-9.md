# SCRUM-9 integration handoff

Run the app with `python -m streamlit run app.py` from the repository root after installing `requirements.txt`. The existing repository and SCRUM-9 integration branch provide the baseline.

## Ali — SVM tuning

Use `config/models/svm.yaml` as the SVC input to the experiment engine. Build a pipeline with the SCRUM-6 shared preprocessor followed by the estimator step named `svc`. Fit the entire pipeline inside each stratified training fold. Read the frozen split manifest and keep the test split locked. Use the validation split for threshold selection and record the manifest checksum, resolved parameters, seed and library versions with the experiment. The SVM score is the decision margin for target class 1 and the default boundary is zero. Keep probability disabled unless a calibrated score contract is agreed separately.

## Barra — manual input

The `features` object mirrors the 15 raw SCRUM-6 input fields. The runtime validates finite distances and trip duration and checks each household subgroup count against household size. The inference adapter uses the shared `prediction_frame` to construct features, including the derived `available_facility_types`. An optional `community_id` is request metadata.

## Basel — registry and runtime

Place one metadata JSON file per registered model under `artifacts/models/`. The model ID is the unique lookup key. Metadata specifies provenance, class labels, score method, threshold, evaluation metrics and readable feature names. Use the prediction request and response JSON schemas and `Predictor` protocol in `contracts/model_runtime.py`. Pass the adapter to `ui.shell.render` from the entry point once the trained model runtime is available. The adapter resolves the model ID from the trusted registry and applies the recorded threshold to the class-1 score. Use class 1 for scores greater than or equal to the threshold. Response provenance comes from the registry entry.

The session tracks dataset, model and GIS source IDs independently. Manual inputs persist after validation. Changing models or submitting new inputs clears the previous result. GIS source selection uses the existing validated catalogue.

## Review

Ali to receive the SVM configuration. Barra to confirm manual inputs. Basel to confirm registry and prediction contracts.
