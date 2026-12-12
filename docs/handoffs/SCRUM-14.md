# SCRUM-14 — SVM training, model registry and prediction

[SCRUM-14 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-14)

This task tunes SVM with the shared experiment engine, saves the fitted preprocessing and estimator as one versioned pipeline, and runs manual predictions through the same runtime that MCP can call.

## Run locally

Use Python 3.11 or later and run these commands from the repository root. This run used Python 3.14.3 and scikit-learn 1.8.0.

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m emergency_health_access.ml.train_svm
python -m streamlit run app.py
```

On macOS or Linux, set the module path with `export PYTHONPATH=src`. In Streamlit, open **Machine Learning → Registry & Prediction**, select the generated SVM version, enter the household and access features, then select **Run prediction**. **Results & Explainability** displays the model's provenance, CV metrics, decision threshold, transformed features and latest prediction.

The training command prints the new entry and writes a versioned directory under `artifacts/models/`. Generated bundles are local and reproducible. Use `--output PATH` to write a bundle to a separate location. The dashboard reads the repository's default artifact directory.

## Dependencies and split

| Dependency | Integration |
|---|---|
| [SCRUM-6](https://baraamasri99.atlassian.net/browse/SCRUM-6) | Imported the preprocessor, input schema, manifest and metadata from `023aeb3`. The loader verifies the dataset and manifest checksums using LF-normalized CSV bytes so the verified snapshot works with Windows Git checkouts. |
| [SCRUM-7](https://baraamasri99.atlassian.net/browse/SCRUM-7) | Imported the experiment engine from `1296685`. It runs shuffled, stratified five-fold CV with seed 42. SVM configuration uses the engine's `model__` parameter keys and selects by mean F1. |
| [SCRUM-9](https://baraamasri99.atlassian.net/browse/SCRUM-9) | Built on `e6f51e8`, including its Streamlit shell and v1 prediction contracts. The canonical SCRUM-6 split has the same checksum as the earlier SCRUM-9 split. |

The canonical split contains **2,283 training households** and **979 reserved final-test households**. All tuning and refitting used the training partition. The SCRUM-6 numeric branch fits median imputation and `RobustScaler` within each CV fold. The shared preprocessor also handles categorical and binary features. The 30% holdout remains reserved for the final evaluation in SCRUM-17. SCRUM-6 records prior exposure to those holdout data, which should accompany any final metrics.

## SVM run

The December 12, 2026 run tested 112 configurations across linear, RBF and polynomial kernels. It made 560 CV fits plus the final refit and took about 85 seconds in the test environment. The best candidate was **linear, C=1, balanced class weights**. The training partition contains 1,169 class-0 and 1,114 class-1 records.

| Best candidate per weighting option | Mean CV accuracy | Mean CV F1 | Mean fit per fold |
|---|---:|---:|---:|
| Balanced, linear C=1 | 79.41% | 77.07% | 0.087 s |
| Unweighted, linear C=10 | 79.33% | 76.84% | 0.235 s |

For the selected model, accuracy standard deviation was 2.19 percentage points and F1 standard deviation was 2.74 percentage points. The balanced candidate had a small F1 advantage. Fit times compare these two configurations, which also differ in C. The saved model uses the SVC decision margin with a fixed threshold of zero. These are training-CV results on synthetic data.

## Repository structure

| Path | Purpose |
|---|---|
| `config/models/svm.yaml` | Kernel-specific grids, scaling reference and approved CV settings |
| `ml/SCRUM6/` | Shared preprocessing, manual input schema and frozen 70/30 manifest |
| `ml/SCRUM7/cv_engine.py` | Shared experiment engine and experiment metadata |
| `src/emergency_health_access/ml/train_svm.py` | SVM training entry point, grid results and registry publication |
| `src/emergency_health_access/runtime/model_predictor.py` | Pipeline publication, checksum verification, reload and prediction |
| `src/emergency_health_access/contracts/model_runtime.py` | Registry lookup and request/response validation |
| `schemas/model_registry_entry.schema.json` | Versioned model metadata contract |
| `schemas/prediction_request.schema.json` and `schemas/prediction_response.schema.json` | Dashboard and MCP prediction contract |
| `src/emergency_health_access/ui/pages/` | Registry, manual prediction and model results |
| `tests/runtime/test_model_predictor.py` | Persistence, missing/corrupt artifact handling and UI/runtime parity |
| `artifacts/models/<model_id>/` | Generated `model.json` and `pipeline.joblib` |

Publication stages the two files together and exposes the version only after validating metadata and confirming prediction-score parity across save/load. Each new version has a unique ID. The metadata records the training timestamp, input schema and ordered feature names, class map, decision threshold, CV metrics, artifact file and SHA-256, scikit-learn version, and load-test status.

## MCP handoff for Basel

Import `RegistryPredictor` from `emergency_health_access.runtime.model_predictor` and initialize it with the trusted directory holding the delivered model bundles. Call `predictor.predict(model_id, request)`. Pass the raw features specified by the request schema. The predictor calls SCRUM-6's `prediction_frame` to validate and derive `available_facility_types`.

The v1 response includes the model ID and model version, binary class, class-1 score and score method, provenance and warnings. For this SVM the method is `decision_function` and a score at or above zero maps to class 1. The prediction ID is new for each request. Translate schema validation failures and runtime `ValueError` exceptions into the MCP error contract. Keep the full version directory together and load joblib artifacts only from the team's trusted registry. Use the recorded package versions when sharing a fitted artifact between environments.

## Verification

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

The tests cover the approved partition sizes and uniqueness, kernel-specific grid parameters, prediction input validation, versioned save/load, missing and corrupt artifacts, and the Streamlit prediction form. The full SVM experiment used the updated SCRUM-6 and SCRUM-7 dependencies.
