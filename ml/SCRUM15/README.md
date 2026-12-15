# SCRUM-15 — Model Training and Hyperparameter Tuning

## Overview

This task implements a unified training and hyperparameter tuning system for five machine learning models:

- Decision Tree
- Random Forest
- Gaussian Naive Bayes
- XGBoost
- Support Vector Machine (SVM)

All models use the shared SCRUM-6 preprocessing pipeline and the SCRUM-7 cross-validation and tuning engine.

## Dataset and Experimental Protocol

- Dataset: Synthetic PCBS-compatible health access dataset.
- Total cleaned records: 3,262.
- Training records: 2,283.
- Reserved test records: 979.
- Train/test split: 70/30.
- Cross-validation: 5-Fold Stratified Cross Validation.
- Random seed: 42.
- Search method: GridSearchCV.
- Evaluation metrics: Accuracy and F1-score.
- Model selection metric: Mean F1-score.

The reserved test partition was not used for training or tuning in SCRUM-15. Historical test exposure from previous project stages is documented in the SCRUM-6 handoff metadata.

## Hyperparameter Search

| Model | Candidates |
|---|---:|
| Decision Tree | 90 |
| Random Forest | 72 |
| Gaussian Naive Bayes | 7 |
| XGBoost | 192 |
| SVM | 112 |
| Total | 473 |

The full search evaluated 2,365 cross-validation fits, excluding baseline evaluations and final refitting on the training partition.

## Cross-Validation Results

| Model | Baseline Accuracy | Tuned Accuracy | Baseline F1 | Tuned F1 |
|---|---:|---:|---:|---:|
| Decision Tree | 69.51% | 77.88% | 69.17% | 76.03% |
| Random Forest | 77.88% | 79.24% | 76.14% | 77.29% |
| Gaussian Naive Bayes | 78.05% | 78.05% | 75.26% | 75.26% |
| XGBoost | 76.30% | 79.54% | 74.91% | 77.31% |
| SVM | 78.84% | 79.41% | 76.08% | 77.07% |

XGBoost achieved the highest mean cross-validation F1-score. However, the differences between XGBoost, Random Forest, and SVM are small.

Final model evaluation is outside the scope of SCRUM-15.

## Overfitting Analysis

| Model | Baseline F1 Gap | Tuned F1 Gap |
|---|---:|---:|
| Decision Tree | 30.83 pp | 1.69 pp |
| Random Forest | 23.86 pp | 10.86 pp |

Hyperparameter tuning reduced the training-validation gap for both tree-based models while improving their validation performance.

## Project Files

- `model_configs.py`: Model configurations and parameter grids.
- `train_models.py`: Unified model training system.
- `overfitting_analysis.py`: Training-validation gap analysis.
- `prepare_saved_results.py`: Preparation of saved comparison results.
- `requirements.txt`: Recorded SCRUM-15 dependency versions.
- `tests/test_training.py`: Automated training tests.
- `outputs/`: Reference models, metrics and analysis results.
- `runs/`: Local experiment runs, excluded from Git.

## Running the Training System

Run all commands from the project root.

### Install dependencies

```bash
python -m pip install -r ml/SCRUM15/requirements.txt
```

### Train one model

```bash
python -c "from ml.SCRUM15.train_models import main; main('decision_tree')"
```

Supported model names:

- decision_tree
- random_forest
- gaussian_nb
- xgboost
- svm

### Train all models

```bash
python -c "from ml.SCRUM15.train_models import train_all_models; train_all_models()"
```

Each experiment uses a unique run directory to prevent overwriting previous experiments.

### Generate comparison results

```bash
python -m ml.SCRUM15.prepare_saved_results
```

### Run overfitting analysis

```bash
python -m ml.SCRUM15.overfitting_analysis
```

### Run automated tests

```bash
python -m unittest discover -s ml/SCRUM15/tests -v
```

## Training and Tuning Dashboard

The Streamlit page is located at:

`src/emergency_health_access/ui/pages/training_tuning.py`

The dashboard supports model selection, training progress, baseline and tuned metrics, model comparison charts, best hyperparameters, search grids, library versions and overfitting analysis.

The page was tested locally using a temporary Streamlit launcher. Full integration with the shared application shell remains subject to team integration.

## Verification Results

- Automated tests: 7/7 passed.
- Full five-model training: passed.
- Repeated experiment result comparison: 5/5 passed.
- Saved pipeline loading and prediction: 5/5 passed.
- Preliminary runtime compatibility checks: 5/5 passed.
- Identical training data and CV fold hashes: verified.

## Recorded Environment

| Dependency | Version |
|---|---|
| Python | 3.14.0 |
| Scikit-learn | 1.10.0 |
| NumPy | 2.5.5 |
| Pandas | 3.1.2 |
| SciPy | 1.18.1 |
| Joblib | 1.6.0 |
| XGBoost | 3.4.1 |
| PyYAML | 6.0.4 |
| Streamlit | 1.68.0 |
| JSONSchema | 4.26.0 |

## Integration Notes and Limitations

The models were trained using synthetic data. Cross-validation results should not be interpreted as independently validated real-world performance.

The saved models require a compatible runtime environment. The team must coordinate its final Scikit-learn version before publishing models to the shared registry.

Runtime prediction compatibility was checked on training samples, but actual registration in the shared Model Registry has not been performed.

Final test evaluation is reserved for the responsible team member.

## Author

Ali Hmoudah

SCRUM-15 — West Bank Emergency Health Access Project