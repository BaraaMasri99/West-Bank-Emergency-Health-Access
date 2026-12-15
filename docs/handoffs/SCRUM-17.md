# SCRUM-17 — Final evaluation of the five locked models

[SCRUM-17 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-17)

This task evaluates the five tuned pipelines from SCRUM-15 once on the locked 979-row test partition, selects the best model and hands it to Hamza (SCRUM-18). It follows the protocol in [M3_XGBoost_Final_Evaluation.md](M3_XGBoost_Final_Evaluation.md) (SCRUM-8).

All data is synthetic and PCBS-compatible. The results demonstrate the method. They are not PCBS observations or operational accuracy.

> **Status: evaluation completed once on 15 December 2026** with scikit-learn 1.8.0, using the SCRUM-15 pipelines re-saved under that version. Hamza ran it during SCRUM-21. The selected model is the SVM, registered in SCRUM-18 as `svm-scrum17-5a67d4878bf4`.

## Inputs

| Input | Source | Check before the test is read |
|---|---|---|
| Five tuned pipelines | `ml/SCRUM15/outputs/model_training_handoff.json` (Ali, SCRUM-15) | Each pipeline's SHA-256 matches the handoff; the scikit-learn version matches the installed one; inputs equal the 16 SCRUM-6 features; transformed names map to readable names |
| Dataset and split | `ml/SCRUM6/outputs/handoff_metadata.json` (Baraa, SCRUM-6) | Dataset and manifest checksums agree with SCRUM-15; 979 test rows |
| Thresholds | Protocol (SCRUM-8) | 0.5 for `predict_proba` models; 0.0 for the SVM's `decision_function` |

## Running it (once)

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m emergency_health_access.ml.final_evaluation --confirm-single-run
```

The script checks everything in the table above, then writes `artifacts/evaluation/final_test.lock.json`, and only then reads the test rows. A second run, or a run after a crash, is refused while the lock or any report exists.

## Outputs

| Path | Content |
|---|---|
| `artifacts/evaluation/final_test/<model_id>.json` | One report per model, valid against `schemas/model_evaluation_metadata.schema.json`: metrics, confusion matrix, ROC curve, class mapping, threshold, feature names and the `historical_test_already_seen` flag |
| `artifacts/evaluation/final_comparison.json` | Ranking by test F1 (then ROC AUC and average precision), CV vs test gaps, paired-bootstrap intervals for the F1 lead of the best model, and the selected model's feature importance |
| `artifacts/evaluation/final_test.lock.json` | Run record: time, package versions and pipeline checksums |

The Results & Explainability page reads these files. It shows the test ranking, the CV vs test table, overlaid ROC curves, the selection rationale and the selected model's importance charts.

## How the best model is chosen

1. Rank by test F1, the selection metric fixed before the test. Break ties with ROC AUC, then average precision.
2. For each other model, a paired bootstrap (2,000 resamples of the same test rows, seed 42) gives a 95% interval for the F1 difference. If the interval includes zero, the page says the lead is within sampling noise and does not claim the model is better.
3. Compare CV F1 with test F1. A gap within one CV standard deviation shows no sign of overfitting; a larger gap is flagged.

Thresholds are never tuned on the test set. Any change to a threshold needs a new, independent held-out evaluation.

## Feature importance

Importance for the selected model is permutation importance on the five CV folds of the training partition, plus gain importance if the model is XGBoost. The test set is not used. Importance shows association in a synthetic table, not causal effects; correlated fields (distance and travel time) and the derived `available_facility_types` share importance.

## Handoff to Hamza (SCRUM-18)

After the run, register the selected model, and the others if wanted, from the SCRUM-15 pipeline files with:

- `class_mapping`: `0` = No reported access difficulty, `1` = Reported access difficulty
- `score_method` and `threshold` from the model's report
- `metrics` from `registry_metrics(evaluation)` with `evaluation_stage` = `final_test`
- the same scikit-learn version used for the evaluation

Runtime parity to review together: probabilities or margins and labels from `RegistryPredictor` must equal the evaluated pipeline's on the same rows (`emergency_health_access.ml.parity`).

## Results

979 test rows, from `artifacts/evaluation/final_comparison.json`:

| Rank | Model | Accuracy | Precision | Recall | F1 | ROC AUC | CV F1 | SVM's F1 lead (95% interval) |
|---|---|---|---|---|---|---|---|---|
| 1 | SVM (selected) | 0.7967 | 0.8325 | 0.7296 | 0.7777 | 0.8733 | 0.7707 | — |
| 2 | XGBoost | 0.7947 | 0.8382 | 0.7170 | 0.7729 | 0.8727 | 0.7731 | 0.0048 (-0.0110 to 0.0210) |
| 3 | Random Forest | 0.7906 | 0.8223 | 0.7275 | 0.7720 | 0.8666 | 0.7729 | 0.0057 (-0.0090 to 0.0209) |
| 4 | Gaussian Naive Bayes | 0.7937 | 0.8481 | 0.7023 | 0.7683 | 0.8504 | 0.7526 | 0.0093 (-0.0047 to 0.0243) |
| 5 | Decision Tree | 0.7845 | 0.8292 | 0.7023 | 0.7605 | 0.8428 | 0.7603 | 0.0172 (0.0018 to 0.0346) |

- **Selection.** The SVM ranks first on test F1, the metric fixed before the test. Its lead is clear only over the Decision Tree. The intervals for XGBoost, Random Forest and Gaussian Naive Bayes include zero, so those leads are within sampling noise.
- **Overfitting.** Every model's CV-to-test F1 gap is within one CV standard deviation, so there is no sign of overfitting.
- **Disclosure.** Earlier project analysis had already seen this test split (`historical_test_already_seen: true`). The result is not independent validation.

## Report and slides

- Report section: [M3_xgboost_final_evaluation.md](../report/M3_xgboost_final_evaluation.md)
- Slides with speaker notes: [SCRUM-17-ML-Evaluation.pptx](SCRUM-17-ML-Evaluation.pptx)

## Files

| Path | Purpose |
|---|---|
| `src/emergency_health_access/ml/final_evaluation.py` | Pre-checks, single locked run, reports, comparison, bootstrap and selected-model importance |
| `src/emergency_health_access/ml/explainability.py` | `out_of_fold_analysis` now accepts `score_method`, so SVM margins work |
| `src/emergency_health_access/ui/pages/results_explainability.py` | Reads the comparison, shows the selection rationale, the CV vs test table for unregistered models, and the selected model's importance |
| `tests/ml/test_final_evaluation.py` | Fixture pipelines and a fixture test split: happy path, single run, checksum, version, missing model or file, threshold, split mismatch |
| `tests/ui/test_results_page.py` | Selection rationale and the page with a final comparison |
