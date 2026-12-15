# XGBoost, final evaluation and explainability

*Draft report section for package M3 (Basel). Figures come from the single final evaluation completed on 15 December 2026 (`artifacts/evaluation/final_comparison.json`).*

## 1. Task and data

The models predict whether a household reports difficulty reaching health services. Class 1 means reported access difficulty and class 0 means no reported difficulty.

The training table is synthetic and follows the structure of PCBS survey variables. It is not PCBS household microdata. After cleaning it has 3,262 records with 15 household and access fields, plus one derived field: the number of facility types available. The classes are nearly balanced: 48.8% of records report difficulty.

## 2. Evaluation protocol

All five models followed the same rules, fixed before the test:

- **Split.** One stratified 70/30 split with seed 42: 2,283 training records and 979 test records.
- **Tuning.** Grid search with five-fold stratified cross-validation on the training records only. The best settings were chosen by F1.
- **Preprocessing.** Fitted inside each fold and saved in the model pipeline, so no test information reaches the model.
- **Thresholds.** Fixed at 0.5 for models that return probabilities and 0.0 for the SVM, which returns a decision score. They were not tuned on the test set.
- **One test run.** The evaluation script checked every model file, then locked itself so the test could not be repeated.

## 3. XGBoost

The search covered 192 combinations (960 cross-validation fits). The selected settings were 300 trees, learning rate 0.05, maximum depth 2, minimum child weight 5, row sampling 0.8 and column sampling 1.0. These are among the most conservative settings in the grid, which suggests that simple trees are enough for this table.

Weighting the classes made no practical difference: the mean cross-validation F1 was 0.7731 without weights and 0.7728 with them. The unweighted model was kept.

## 4. Results

| Rank | Model | Accuracy | Precision | Recall | F1 | ROC AUC | Cross-validation F1 (mean ± SD) |
|---|---|---|---|---|---|---|---|
| 1 | SVM (selected) | 0.797 | 0.833 | 0.730 | 0.778 | 0.873 | 0.771 ± 0.027 |
| 2 | XGBoost | 0.795 | 0.838 | 0.717 | 0.773 | 0.873 | 0.773 ± 0.030 |
| 3 | Random Forest | 0.791 | 0.822 | 0.727 | 0.772 | 0.867 | 0.773 ± 0.031 |
| 4 | Gaussian Naive Bayes | 0.794 | 0.848 | 0.702 | 0.768 | 0.850 | 0.753 ± 0.021 |
| 5 | Decision Tree | 0.785 | 0.829 | 0.702 | 0.760 | 0.843 | 0.760 ± 0.020 |

**Model selection.** The SVM was selected because it had the highest test F1, the metric fixed in advance. The margin is small. We compared the models with 2,000 paired bootstrap resamples of the test records. The 95% interval for the SVM's F1 lead includes zero against XGBoost, Random Forest and Naive Bayes, so the test does not show that those models are worse. The lead is clear only against the Decision Tree (0.017, interval 0.002 to 0.035).

**Overfitting.** For every model, the gap between cross-validation F1 and test F1 is within one cross-validation standard deviation. There is no sign of overfitting.

**Errors.** Of the 477 test households with difficulty, the SVM found 348 and missed 129. Of the 502 without difficulty, it wrongly flagged 70. It therefore misses difficulty more often than it raises a false alarm, which matters if the output is used to find households that need support.

ROC curves and confusion matrices for all five models are on the app's Results & Explainability page.

## 5. Feature importance

Importance was measured by shuffling one field at a time on held-out training folds and recording how far the SVM's ROC AUC fell. The test set was not used.

| Field | Mean drop in ROC AUC | SD |
|---|---|---|
| Estimated travel time | 0.110 | 0.028 |
| Distance to closest facility | 0.061 | 0.021 |
| Closure exposure | 0.028 | 0.009 |
| Transport mode | 0.023 | 0.012 |
| Income band | 0.008 | 0.006 |

Each remaining field lowered the score by 0.004 or less.

Importance shows what the model relied on, not what causes access difficulty. Distance and travel time are correlated and can hide each other's effect. The count of available facility types overlaps with the five facility fields it is built from.

## 6. Limitations

- The data is synthetic. The results show that the method works and do not measure accuracy for real households.
- Earlier project analysis had already seen the test records, so the test is not fully independent.
- Four of the five models perform about equally well, so the choice of SVM could change with different data.
- The SVM returns a decision score, not a probability. The score should not be read as a percentage.

## 7. Use of AI tools

Claude Code (Anthropic) assisted with implementation, testing and drafting under Basel's review.
