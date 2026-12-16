# SCRUM-7: Shared Cross-Validation and Tuning Engine

## 1. Overview

This module provides a shared training, cross-validation,
and hyperparameter tuning engine for the five classification
models used in the project:

- Naive Bayes
- Decision Tree
- Random Forest
- XGBoost
- Support Vector Machine (SVM)

The main goal is to ensure fair, consistent, and reproducible
model comparison using the same training data, preprocessing,
cross-validation splits, and evaluation metrics.

## 2. Shared Data and Preprocessing

The engine uses the frozen training split and shared
preprocessing pipeline provided by SCRUM-6.

Current training snapshot:
- Training records: 2283
- Features: 16
- Target: health_access_difficulty
- Class 0: 1169 records
- Class 1: 1114 records

The required final data configuration is a stratified
70/30 train-test split:

- 70% for training, cross-validation, and hyperparameter tuning.
- 30% reserved exclusively for final model evaluation.
- Random seed: 42.

The engine supports both split configurations:

- Previous configuration: 70/15/15.
- Final configuration: 70/30.

The training data loader selects the first split returned
by the SCRUM-6 loader, regardless of whether it returns
two or three splits, provided that training is returned first.

Only the frozen training split is accepted by the engine.
External validation and test data must not be used for
cross-validation or hyperparameter tuning.

The current SCRUM-6 snapshot still uses the previous
70/15/15 configuration.

Final experiments require the updated 70/30 snapshot,
dataset approval, and confirmation of test-set isolation.
Any previous exposure to holdout data must be documented.

## 3. Cross-Validation Configuration

All models must use the following configuration:

| Setting | Value |
|---|---|
| CV method | StratifiedKFold |
| Number of folds | 5 |
| Random seed | 42 |
| Shuffle | True |
| Scoring metrics | Accuracy and F1 |
| Tuning method | GridSearchCV |
| Refit metric | F1 |

The five cross-validation folds are created exclusively
from the 70% training split.

The remaining 30% must not participate in cross-validation
or hyperparameter tuning.

Preprocessing is fitted independently within each training
fold to prevent preprocessing leakage.

F1 uses class 1 as the positive class.

## 4. Main Functions

| Function | Description |
|---|---|
| load_training_data() | Loads the frozen training data |
| validate_training_data() | Rejects non-matching training data |
| make_cv_splits() | Creates five stratified CV folds |
| validate_folds() | Validates the supplied CV folds |
| build_pipeline() | Combines preprocessing and the model |
| evaluate_cv() | Performs baseline cross-validation |
| summarize_cv() | Calculates mean and standard deviation |
| tune_model() | Performs hyperparameter tuning |
| summarize_tuning() | Returns the best parameters and CV metrics |
| save_tuning_result() | Saves the best pipeline and results |
| get_experiment_settings() | Collects reproducibility information |
| get_folds_hash() | Generates a SHA-256 hash of the CV folds |

## 5. Usage Example

Run the following example from the repository root.

```python
from sklearn.tree import DecisionTreeClassifier

from ml.SCRUM7.cv_engine import (
    load_training_data,
    make_cv_splits,
    evaluate_cv,
    summarize_cv,
    tune_model,
    summarize_tuning,
    save_tuning_result
)

# Load the frozen training split
X_train, y_train = load_training_data()

# Create shared CV folds
folds = make_cv_splits(X_train, y_train)

# Define the model
model = DecisionTreeClassifier(random_state=42)

# Baseline evaluation
scores = evaluate_cv(model, X_train, y_train, folds)

print(summarize_cv(scores))

# Define hyperparameter search space
param_grid = {
    "model__max_depth": [3, 5, 10],
    "model__criterion": ["gini", "entropy"]
}

# Hyperparameter tuning
search = tune_model(
    model,
    param_grid,
    X_train,
    y_train,
    folds
)

print(summarize_tuning(search))

# Save the best model and results
save_tuning_result(
    search,
    "decision_tree",
    "ml/SCRUM7/outputs/demo"
)
```

## 6. Model Configuration Contract

Each team member must provide:

- A scikit-learn compatible classifier.
- A valid hyperparameter grid.
- A random seed of 42 when supported by the model.
- Hyperparameter names prefixed with model__.

Example:

```python
param_grid = {
    "model__max_depth": [3, 5, 10]
}
```

Model parameters and search grids should contain
JSON-serializable values for result saving.

All models must use the shared engine instead of
implementing separate cross-validation or tuning logic.

All models must use the same frozen training split,
preprocessing pipeline, CV folds, and scoring metrics.

## 7. Saved Outputs

The engine saves two files for each tuned model:

- model_name.joblib
- model_name_results.json

The JSON results include:

- Best hyperparameters
- Mean accuracy
- Accuracy standard deviation
- Mean F1-score
- F1-score standard deviation
- Cross-validation seed
- Number of folds
- Scoring and refit settings
- Hyperparameter grid
- Model parameters
- Training data SHA-256 hash
- CV folds SHA-256 hash
- Python and library versions

The saved Joblib file contains the complete fitted
pipeline, including preprocessing and the classifier.

After hyperparameter selection, the best pipeline
is refitted using the complete training split.

## 8. Input Validation and Data Leakage Prevention

The engine validates training data and CV folds
before starting evaluation or tuning.

It rejects:

- Data that does not match the frozen training split.
- Modified or incorrectly ordered training data.
- CV folds that differ from the shared configuration.
- Invalid model hyperparameters.

Training errors are propagated instead of being hidden.

The final 30% test set must remain excluded from:

- Preprocessing fitting.
- Model training.
- Cross-validation.
- Hyperparameter tuning.
- Model selection during tuning.

## 9. Automated Testing

Run all tests from the repository root:

```bash
python -m unittest discover -s ml/SCRUM7/tests -v
```

The test suite contains 12 tests:

1. Fold reproducibility
2. No fold overlap
3. Stratification
4. Invalid parameter grid
5. Failed model training
6. Fold parity across models
7. Preprocessing leakage prevention
8. Model save/load consistency
9. Experiment metadata
10. Invalid fold rejection
11. Training data isolation
12. Invalid training data rejection

Previous verified test status: 12/12 passed.

The tests must be rerun after the split compatibility
update and again after the updated SCRUM-6 70/30
snapshot becomes available.

## 10. Preliminary Integration Results

Decision Tree was used to verify the complete engine
with the actual shared preprocessing pipeline.

| Metric | Baseline | Tuned |
|---|---:|---:|
| Accuracy Mean | 0.6951 | 0.7788 |
| Accuracy Std | 0.0151 | 0.0179 |
| F1 Mean | 0.6917 | 0.7603 |
| F1 Std | 0.0169 | 0.0199 |

Best parameters in this preliminary experiment:

- criterion: entropy
- max_depth: 3

These are cross-validation results, not final test results.

These results were obtained using the training split
from the previous SCRUM-6 snapshot.

If the training records, their order, or preprocessing
configuration change, the experiments must be rerun.

The complete five-model tuning experiments are handled
in SCRUM-15.

## 11. Responsibilities and Scope

SCRUM-7 is responsible for the shared cross-validation
and hyperparameter tuning infrastructure.

SCRUM-6 is responsible for creating and validating
the frozen 70/30 data split.

Final model evaluation, comparison, and deployment
are handled in subsequent project tasks.

The final 30% test set must remain excluded from model
training and hyperparameter tuning.

## 12. Split Compatibility Update

The engine has been updated to support the transition
from the previous 70/15/15 split to the required
70/30 train-test split.

Updated components:

- Training data loader.
- Training data isolation test.
- Documentation.

The core cross-validation and tuning implementation
remains unchanged.

No changes have been made to SCRUM-6 files.

Final integration with the updated 70/30 dataset
is pending the SCRUM-6 handoff.