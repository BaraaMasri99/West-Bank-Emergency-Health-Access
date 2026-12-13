# M3: XGBoost and the locked final evaluation protocol

[SCRUM-8 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-8)

This handoff defines the XGBoost search, the final evaluation protocol shared by all five models, and the evaluation-to-runtime metadata. Training XGBoost is SCRUM-13. Running the final test on all five models is SCRUM-17.

The only health-access training table is synthetic. The original PCBS household microdata is not available. Results on this table are demonstrations. Do not describe them as PCBS observations, operational accuracy or a clinically validated model.

## Shared protocol this follows

| Item | Value | Source |
|---|---|---|
| Target | `health_access_difficulty`. `0` means no reported access difficulty, `1` means reported access difficulty. Class `1` is the positive class. | SCRUM-6 |
| Predictors | The 15 raw fields and the derived `available_facility_types`, as frozen in `ml/SCRUM6/outputs/handoff_metadata.json` | SCRUM-6 |
| Split | One stratified **70/30** train/test split with seed 42, frozen as `ml/SCRUM6/outputs/split_manifest.csv`: 2,283 training rows and 979 test rows | SCRUM-6 |
| Tuning | Five-fold shuffled `StratifiedKFold` with seed 42 on the training partition only. `GridSearchCV` scores accuracy and F1 and **refits on F1**. | SCRUM-7 engine |
| Preprocessing | `make_preprocessor()` fitted inside each fold | SCRUM-6 |

## XGBoost search

`config/models/xgboost.yaml` is used with `src/emergency_health_access/ml/xgboost_config.py`:

- `load_config()` rejects a config that breaks the protocol: a split other than 70/30, a seed other than 42, other than five folds, a selection metric other than F1, an unfixed threshold, or grid keys without the engine's `model__` prefix.
- `build_param_grid(config, y_train)` returns the grid passed to `cv_engine.tune_model(XGBClassifier(**estimator_params), grid, X_train, y_train, folds)`.

The grid has 192 candidates, so 960 CV fits:

| Parameter | Values | Reason |
|---|---|---|
| `n_estimators` | 100, 300 | Short and longer ensembles |
| `max_depth` | 2, 3, 5 | Shallow trees suit 16 tabular predictors and about 1,800 rows per fold |
| `learning_rate` | 0.05, 0.1 | Paired with the ensemble sizes above |
| `subsample`, `colsample_bytree` | 0.8, 1.0 | Row and column sampling to limit overfitting |
| `min_child_weight` | 1, 5 | Minimum leaf weight. The larger value regularizes. |
| `scale_pos_weight` | `unweighted` = 1.0, `balanced` = negatives / positives | Imbalance options, compared head to head |

**Imbalance.** The two options are alternatives, not combined. `balanced` is computed by `balanced_scale_pos_weight` from training-partition labels only. It never sees the test set. The frozen training partition has 1,169 class-0 and 1,114 class-1 rows, so `balanced` is 1.049. Stratified folds keep each fold's ratio within rounding of this value. Because the classes are close to balanced, expect little difference between the two options. SCRUM-13 must report the best candidate for each option.

Fixed estimator settings: `objective=binary:logistic`, `eval_metric=logloss`, `tree_method=hist`, `n_jobs=1` and `random_state=42`, for reproducibility.

## Locked final evaluation (SCRUM-17)

1. Keep the 979 test rows untouched during preprocessing, tuning, model choice and threshold choice. Run the final test only after all five tuned pipelines are saved.
2. Fix each model's threshold before the test: **0.5** for `predict_proba` models such as XGBoost, and **0.0** for `decision_function` models such as SVM. A score equal to the threshold is predicted as class `1`, as in the prediction runtime. Do not tune a threshold on the test set. Any later threshold change needs a new, independent held-out evaluation.
3. Evaluate each model once with `evaluate_binary_classifier(y_test, scores, threshold=..., score_method=...)`. It reports accuracy, precision, recall, specificity, F1, balanced accuracy, ROC AUC and average precision for every model, plus the Brier score for probability models only. It also returns the confusion matrix in label order `[0, 1]` and ROC coordinates. The first ROC threshold is `null`, standing for positive infinity at the `(0, 0)` point. Tied scores never split across ROC points. If the test partition lacks either class, evaluation stops.
4. Compare models with `compare_model_evaluations`. It ranks by **F1**, the same metric used for tuning, then ROC AUC, average precision and model ID. Only metrics defined for every score method can be used for ranking, so margins are never compared as if they were probabilities. Keep each model's full evaluation, including the confusion matrix and ROC curve, next to the comparison.
5. SCRUM-6 records `historical_test_already_seen: true`, meaning the test rows were viewed during EDA. Every final report carries this flag, and it must be disclosed with the metrics.
6. Compare CV and test results for each model to identify overfitting. CV metrics are labelled `training_cv`, and test metrics are labelled `final_test`.

## Feature names

`recover_feature_names(transformed, input_features)` maps the preprocessor's output names back to source fields. For example, `nominal__transport_mode_private_car` becomes `transport_mode = private car`, and `numerical__household_size` becomes `household_size`. The output is index-aligned with the transformed names. Unknown or duplicate names raise an error instead of passing through silently. It is tested against the frozen 23 SCRUM-6 transformed names.

## Evaluation-to-runtime metadata

- **Registry entry.** The shared `model_registry_entry` contract from SCRUM-9/14 is used. `registry_metrics(evaluation)` flattens final-test metrics into its `metrics` map, and `evaluation_stage` becomes `final_test`. The class mapping, `score_method`, `threshold` and transformed `feature_names` use the registry's field names.
- **Final-test report.** `build_evaluation_report(...)` produces the per-model report in `schemas/model_evaluation_metadata.schema.json`. The report contains the model ID, target, class mapping, positive class, score method and threshold. It also contains input, transformed and readable feature names; data status; the 70/30 split with its manifest checksum and `historical_test_already_seen`; metrics; the confusion matrix; and the ROC curve. The schema rejects other split proportions, a `training_cv` stage, a missing Brier score for probabilities, and a Brier score for margins.

Runtime consumers must display the class meaning, the threshold and the synthetic-data warning with every prediction. A synthetic-data evaluation is not operational evidence.

## Files

| Path | Purpose |
|---|---|
| `config/models/xgboost.yaml` | XGBoost grid, imbalance options and locked protocol values |
| `src/emergency_health_access/ml/xgboost_config.py` | Protocol validation and engine-ready grid |
| `src/emergency_health_access/ml/evaluation.py` | Metrics, confusion matrix, ROC/AUC, comparison, feature names and report |
| `schemas/model_evaluation_metadata.schema.json` | Final-test report contract |
| `tests/ml/test_evaluation.py`, `tests/ml/test_xgboost_config.py` | Hand-calculated metric fixtures, decision scores, real SCRUM-6 names, schema and protocol-drift checks |

## Verification

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -t .
```
