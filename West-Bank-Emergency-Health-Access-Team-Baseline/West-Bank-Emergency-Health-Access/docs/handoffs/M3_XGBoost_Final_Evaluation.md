# M3: XGBoost and locked final evaluation

## Status and reviewer handoff

This is the M3 proposal for review by Ali (engine) and Hamza (runtime contract). It is not evidence that either reviewer has approved the protocol. Confirm the label interpretation, feature allowlist, and metadata contract with them before integrating a trained model.

The only available health-access training table is synthetic. The original PCBS household microdata is absent. Results on this table are demonstrations only and must not be described as PCBS observations, operational accuracy, or a clinically validated model.

## XGBoost search

`config/models/xgboost.yaml` specifies a binary `XGBClassifier`, randomized search over a bounded parameter distribution, and five-fold stratified CV. ROC AUC is the search objective; average precision is reported to make minority-class retrieval visible. The `unweighted` and `balanced` choices are alternatives, not additive. For `balanced`, compute `negative_count / positive_count` from the training partition of each fit only. Never calculate it from the locked test set.

Exclude identifiers and provenance columns from predictors: `synthetic_household_id`, `is_synthetic`, `source_basis`, and `generation_seed`. Use the 15 health-access predictors listed in `data/metadata/Dataset_Field_Guide.md`; fit encoders and preprocessing inside the CV pipeline so each fold learns them from its training fold only. Refit the selected pipeline on the full training partition.

## Locked final evaluation

1. Use `health_access_difficulty` as the binary target. Proposed mapping: `0` = no recorded access difficulty; `1` = recorded access difficulty. Treat class `1` as positive. Hamza and Ali must confirm this interpretation against the approved SCRUM-6 training dataset before runtime integration.
2. Make one stratified 80/20 train/test split with random state 42. Keep the test rows untouched during preprocessing, search, model choice, and threshold selection.
3. Tune only within the training partition using five-fold shuffled `StratifiedKFold` (random state 42). Select by mean CV ROC AUC; use average precision as a reported secondary measure, not as a post-hoc reason to alter the test result.
4. Lock the classification threshold at 0.5 before final evaluation. Do not tune it on the test set. Any later threshold change requires a new, independently held-out evaluation.
5. Evaluate the selected model on the locked test set once. Report accuracy, precision, recall/sensitivity, specificity, F1, balanced accuracy, ROC AUC, average precision, Brier score, the confusion matrix in label order `[0, 1]`, and ROC coordinates. Report the positive class and threshold with the metrics. A probability equal to the threshold is predicted as class `1`; the first ROC threshold is `null` to represent positive infinity and the initial `(0, 0)` point. If the test partition lacks either class, stop; any revised split protocol must be approved and locked before evaluation.
6. Compare model rows by ROC AUC descending, then average precision descending, then model ID ascending. Retain each model's full evaluation (including its confusion matrix and ROC curve) alongside this compact comparison.

Metric calculations and readable feature-name recovery live in `src/emergency_health_access/ml/evaluation.py`. `tests/ml/test_evaluation.py` uses hand-calculated fixtures, not fitted model claims.

## Evaluation-to-runtime metadata

`schemas/model_evaluation_metadata.schema.json` is the proposed versioned handoff shape. The artifact records:

- model ID and target;
- explicit string-keyed class mapping, positive class, and frozen probability threshold;
- original input names, transformed model names, and index-aligned readable names for those transformed features;
- the synthetic/real data status and locked split protocol;
- test metrics, fixed-order confusion counts, and ROC coordinates/AUC.

Runtime consumers should display the class meaning, threshold, and synthetic-data warning with predictions; they must not treat a synthetic-data evaluation as operational evidence. Confirm compatibility with Hamza before changing the prediction response contract.
