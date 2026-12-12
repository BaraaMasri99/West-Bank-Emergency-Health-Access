# SCRUM-13 — XGBoost tuning and the Results & Explainability page

[SCRUM-13 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-13)

This task tunes XGBoost with the shared SCRUM-6 preprocessing and the SCRUM-7 experiment engine. It saves the tuned pipeline to the SCRUM-14 model registry with its imbalance and hyperparameter rationale, adds parity checks and feature importance, and builds the Results & Explainability page. The protocol is defined in [M3_XGBoost_Final_Evaluation.md](M3_XGBoost_Final_Evaluation.md) (SCRUM-8).

All results come from the synthetic, PCBS-compatible training table. They demonstrate the method. They are not PCBS observations or operational accuracy.

## Dependencies

This branch merges `SCRUM-14` (Hamza), which carries `SCRUM-6` (Baraa's preprocessing and frozen 70/30 split), `SCRUM-7` (Ali's engine) and `SCRUM-9` (app shell and runtime contract). **Merge SCRUM-14 into `main` before this branch.** Otherwise this pull request also brings those commits.

## Run locally

Use Python 3.14 and the team pins in `requirements.txt` (scikit-learn 1.8.0, xgboost 3.4.1). Saved pipelines only load with the same scikit-learn version.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m emergency_health_access.ml.train_xgboost
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The trainer writes a versioned bundle to `artifacts/models/xgboost-<version>/`, a git-ignored folder, and prints a summary. In the app, open **Machine Learning → Results & Explainability**.

## XGBoost run (December 12, 2026)

The search tested 192 candidates (960 CV fits plus the final refit) in 294 seconds. It used only the 2,283 training rows: 1,169 class-0 and 1,114 class-1. The 979 test rows were not loaded.

| Selected hyperparameter | Value |
|---|---|
| `n_estimators` / `learning_rate` | 300 / 0.05 |
| `max_depth` / `min_child_weight` | 2 / 5 |
| `subsample` / `colsample_bytree` | 0.8 / 1.0 |
| `scale_pos_weight` | 1.0 (unweighted) |

The selected candidate is the most regularized corner of the grid: the shallowest trees and the largest minimum leaf weight. A future search could go further in that direction. The protocol fixes the grid before tuning, so it was not widened after seeing these results.

**Imbalance.** The best unweighted candidate had a mean CV F1 of 0.7731 ± 0.0298. The best balanced candidate (`scale_pos_weight` = 1169/1114 = 1.049) had 0.7728 ± 0.0285. The 0.0003 difference is far smaller than the fold-to-fold standard deviation, so the two options are practically equivalent on this near-balanced partition. Unweighted was kept because it had the higher F1.

| Training CV (5 folds) | Mean | SD |
|---|---:|---:|
| Accuracy | 0.7954 | 0.0258 |
| F1 (selection metric) | 0.7731 | 0.0298 |

Out-of-fold scores for the selected configuration: ROC AUC 0.859, average precision 0.881, Brier score 0.147. At the fixed 0.5 threshold the out-of-fold confusion matrix is TN 1,019, FP 150, FN 317, TP 797. That is recall 0.715 and specificity 0.872, so at this threshold the model misses more difficulty cases than it falsely flags. The threshold stays fixed under the protocol.

**Comparison so far.** Hamza's SVM, retrained locally with `train_svm`, reproduces CV F1 0.7707 ± 0.0274. XGBoost leads by 0.0024, which is within one standard deviation, so CV does not separate the two models. Naive Bayes, Decision Tree and Random Forest are not registered yet. The best model is chosen after the single locked test evaluation in SCRUM-17.

## Feature importance

| Source field | Permutation: mean ROC AUC drop (SD) | Gain share |
|---|---:|---:|
| `estimated_travel_time_minutes` | 0.264 (0.040) | 0.765 |
| `closest_health_facility_distance_km` | 0.018 (0.009) | 0.101 |
| `income_band` | 0.006 (0.006) | 0.025 |
| `transport_mode` | 0.003 (0.004) | 0.027 |

Permutation importance is measured on held-out CV folds with 10 repeats per fold. Gain importance is normalized total gain from the fitted booster, summed per source field. Both methods put estimated travel time far ahead. Most other fields have permutation drops within about one standard deviation of zero. These figures describe association in the synthetic table, not causal effects. Distance and travel time are moderately correlated (Pearson r = 0.51 on the training partition) and can mask each other. `available_facility_types` is derived from the five facility flags, so their importances overlap. The page shows these limitations next to the charts.

## Parity checks

| Check | Rows | Result |
|---|---:|---|
| Probabilities and labels before and after a joblib round trip | 2,283 | max difference 0.0, 0 label mismatches |
| `RegistryPredictor` responses against the in-memory pipeline | 50 | max score difference 0.0, 0 class mismatches |
| Readable names against the fitted preprocessor and model input width | 23 | aligned |
| Estimator `predict()` (argmax) against the runtime `score ≥ 0.5` rule | 2,283 | 0 mismatches |

Training stops if any parity check fails. The results are stored in the registry entry under `training_summary.parity`.

## Results & Explainability page

- **Model comparison.** All registered models, ranked by mean CV F1, with SDs and out-of-fold ROC AUC where available. A rationale generated from the numbers explains the ranking. It does not overclaim gaps within one SD, and it lists the model families still missing.
- **Locked final test.** Until SCRUM-17 writes schema-valid reports to `artifacts/evaluation/final_test/*.json`, the page says the test set is locked and shows no test numbers. Once reports exist, it shows the ranked test comparison, a CV-vs-test overfitting table, overlaid ROC curves and the EDA-exposure warning. Invalid reports are rejected with a message.
- **Model detail.** Score method, threshold, class mapping, synthetic-data warning, confusion matrix and ROC curve. These show final-test data when available, otherwise out-of-fold CV data clearly labelled as such. Also included: permutation and gain importance with the non-causal note and limitations, the imbalance rationale and table, the selected hyperparameters, parity results, and the mapping between transformed and readable feature names.
- **Model picker.** The page's own model picker starts on the model chosen in Registry & Prediction, but it never changes that shared choice. The latest prediction appears only for the model it was made with.
- **Charts.** Every chart has a tooltip and a table view. Model colors follow a fixed order per model family, so each model keeps its color as others are added.

## Files

| Path | Purpose |
|---|---|
| `src/emergency_health_access/ml/train_xgboost.py` | Tuning, imbalance comparison, explainability, parity and registry publication |
| `src/emergency_health_access/ml/explainability.py` | Gain importance and out-of-fold permutation importance and evaluation |
| `src/emergency_health_access/ml/parity.py` | Persistence, runtime and feature-name parity checks |
| `src/emergency_health_access/ui/pages/results_explainability.py` | Results & Explainability page |
| `tests/ml/test_xgboost_training.py` | Real training run on the frozen partition with a small grid, including a guard that the test partition is never used |
| `tests/ui/test_results_page.py` | Page rendering for CV only, missing explainability, final-test unlock and rejected reports |
| `requirements.txt` | Adds `xgboost==3.4.1` |

## Verification

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

57 tests pass. The tests do not run the full 192-candidate search; they run the same code with one value per hyperparameter.

## Handoff to SCRUM-17

Load each tuned pipeline from the registry. Score the 979 locked test rows once with `evaluate_binary_classifier`, using each model's registered `score_method` and `threshold`. Write each `build_evaluation_report(...)` result to `artifacts/evaluation/final_test/<model_id>.json`. The page then shows the final comparison. Disclose `historical_test_already_seen: true` with the results.
