# SCRUM-18 · Integrated application release and verification

[SCRUM-18 acceptance criteria](https://baraamasri99.atlassian.net/browse/SCRUM-18) · [SCRUM-21 GIS integration](SCRUM-21.md)

**Release status.** Deployed and verified on 15 December 2026. [Open the Streamlit Community Cloud app](https://west-bank-emergency-health-access.streamlit.app/).

## Registry handoff for Basel

The [release registry index](../../artifacts/evaluation/runtime_registry.json) records the five final-test bundles, their checksums, methods, thresholds, and successful load checks. The source is the [completed evaluation](../../artifacts/evaluation/final_comparison.json) and the pinned SCRUM-15 pipelines under `ml/SCRUM15/outputs`. The release reused the fitted pipeline bytes and the existing final evaluation. The test partition was not rescored for this release.

| Family | Registry model ID | Score method | Cutoff |
| --- | --- | --- | ---: |
| Gaussian Naive Bayes | `gaussian-nb-scrum17-f7ebbf4f2837` | Probability of class 1 | 0.5 |
| Decision Tree | `decision-tree-scrum17-502b1288e3c6` | Probability of class 1 | 0.5 |
| Random Forest | `random-forest-scrum17-0e717d9fe6ba` | Probability of class 1 | 0.5 |
| XGBoost | `xgboost-scrum17-ad7be88e3ce2` | Probability of class 1 | 0.5 |
| **SVM, selected** | `svm-scrum17-5a67d4878bf4` | Decision margin | 0.0 |

Initialize `RegistryPredictor(Path("artifacts/models"))` and call `predictor.predict(model_id, request)`. The [request schema](../../schemas/prediction_request.schema.json) specifies the 15 validated inputs. The runtime derives the sixteenth model feature, `available_facility_types`. The [response schema](../../schemas/prediction_response.schema.json) specifies the model identity, class, score and score method. Treat the selected SVM's margin as a decision score. The GIS risk tool omits a probability for this model.

Recreate the registry if needed from the same committed artifacts without training or rescoring the evaluation partition.

```powershell
$env:PYTHONPATH = 'src;.'
python -m emergency_health_access.runtime.evaluated_registry
```

## Verification and screenshots

| Acceptance area | Recorded result |
| --- | --- |
| Navigation | The full suite exercised Data Explorer, Training & Tuning, Results & Explainability, Registry & Prediction, and GIS mode. |
| Upload | Valid synthetic CSV previewed with the derived feature. Malformed CSV was rejected and a valid replacement succeeded. Both paths were exercised through the local web UI. |
| Invalid inputs | The manual prediction form rejected impossible household counts and cleared the previous result. Valid input then produced a result. |
| Missing model files | The isolated runtime test reported the missing fitted file through the prediction contract and avoided a stale result. |
| Cross-platform prediction parity | **20** per-model predictions, covering four synthetic profiles for each of five models, matched across the saved pipelines, the Windows app environment and Linux rehearsal within **1e-12**. Classes matched exactly. |
| Dashboard and GIS parity | Both views used the selected SVM and returned class **0** for the shared browser demo input. The dashboard margin was **−1.8317234168899217**. The GIS display rounded it to **−1.8317**. Automated tests compared the full value. |
| Automated checks | **142 app tests** and **23 dependency tests** passed. The Debian Linux container installed the pinned requirements and returned `ok` at `/_stcore/health`. |
| Hosted verification | All four ML pages and GIS opened. A one-row synthetic CSV produced a 17-column clean preview with zero invalid rows. A malformed CSV reported missing columns and removing it restored the 3,278-row sample. An impossible household count was rejected and corrected input returned a prediction. GIS returned results for routing, coverage, a simulated closure, candidate-centre ranking, and household access risk. |

![Local valid upload](scrum-18-evidence/local-upload.jpg)

![Local dashboard prediction](scrum-18-evidence/local-prediction.jpg)

![Local GIS parity](scrum-18-evidence/local-gis.jpg)

[Rejected CSV screenshot](scrum-18-evidence/local-rejected-upload.jpg) · [Release demo slides](SCRUM-18-Demo.pptx)

## Cloud verification and team rehearsal

The organization owner approved the Streamlit integration. Streamlit built the named release branch from the organization repository and installed the deployment dependencies on Python 3.14.11.

Streamlit serves `app.py` from `ML-Health-Access/West-Bank-Emergency-Health-Access`, branch `SCRUM-18-deploy-integrated-ml-gis-and-verify-predictions`. The full hosted dashboard scores for one synthetic profile matched the local runtime within `1e-12`. All five classes and score methods matched.

| Hosted model | Class | Score |
| --- | ---: | ---: |
| Gaussian Naive Bayes | 0 | 0.00002618701097978515 |
| Decision Tree | 0 | 0.1388888888888889 |
| Random Forest | 0 | 0.31873748321735557 |
| XGBoost | 0 | 0.28117698431015015 |
| SVM | 0 | −1.8317234168899217 |

[Hosted dashboard prediction screenshot](scrum-18-evidence/cloud-prediction.jpg)

### Team rehearsal checklist

Use the hosted app and synthetic inputs for the five-person rehearsal.

| Person | Rehearsal check |
| --- | --- |
| Hamza | Start at Data Explorer, visit each ML page and GIS mode, run the shared predictor and capture results. |
| Barra | Check the packaged data, valid and invalid CSV uploads, and manual-input validation. |
| Ali | Verify the five training configurations and the training-fold and tuning displays. |
| Basel | Compare the selected registry bundle, dashboard output, GIS output and MCP response on the same input. |
| Mohammad | Compare coverage points and the hypothetical closure baseline/detour on the shared map. |

The synthetic demonstration uses historical context. The final-test partition had been seen during earlier project analysis, so the reported metrics do not establish independent field accuracy.

## Files added or changed

- `src/emergency_health_access/runtime/evaluated_registry.py`, `artifacts/evaluation/runtime_registry.json`, and `artifacts/models/<model_id>/` publish the verified registry.
- `src/emergency_health_access/ui/explorer_data.py` and `ui/pages/data_explorer.py` supply the validated CSV preview and EDA controls.
- `src/emergency_health_access/ui/shell.py` and `ui/pages/registry_prediction.py` expose the same selected runtime in the dashboard.
- `requirements.txt`, `packages.txt`, and `README.md` specify the launch environment.
- `tests/test_scrum18_release.py` covers five-bundle provenance, idempotence, missing files, upload recovery and dashboard/GIS parity.
- This handoff, the companion PowerPoint, and the screenshot directory record the demo and release checks.
