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

The training-validation gaps were calculated using the same cross-validation folds used during model tuning.

## Project Files

- `model_configs.py`: Model configurations and parameter grids.
- `train_models.py`: Unified model training system.
- `overfitting_analysis.py`: Training-validation gap analysis.
- `prepare_saved_results.py`: Preparation of saved comparison results.
- `prepare_handoff.py`: Generation of the model training handoff.
- `requirements.txt`: Recorded SCRUM-15 dependency versions.
- `tests/test_training.py`: Automated training tests.
- `outputs/`: Reference models, metrics and analysis results.
- `runs/`: Local experiment runs, excluded from Git.

## Running the Training System

Run all commands from the project root.

### Install dependencies

Use the following pins for a separate training environment. Use root `requirements.txt` for the integrated application, including GIS. The two profiles pin different PyYAML releases (6.0.4 for local M2 verification and 6.0.5 for deployment).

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

### Verify reference results

Run `python -m ml.SCRUM22.audit_reproducibility` from the repository root. The original preparation scripts now refuse to replace existing files. See the [M2 handoff](../SCRUM22/README.md) for the locked evaluation review and integrated UI tests.

The comparison, overfitting analysis, and handoff scripts use the reference artifacts in the `outputs/` directory. Newly trained pipelines are saved separately in unique run directories.

### Run automated tests

```bash
python -m unittest discover -s ml/SCRUM6/tests -v
python -m unittest discover -s ml/SCRUM7/tests -v
python -m unittest discover -s ml/SCRUM15/tests -v
```

## Training and Tuning Dashboard

The Streamlit page is located at:

`src/emergency_health_access/ui/pages/training_tuning.py`

The dashboard supports model selection, training progress, baseline and tuned metrics, model comparison charts, best hyperparameters, search grids, library versions and overfitting analysis.

SCRUM-22 verified this page inside the integrated Streamlit shell using AppTest and an isolated Gaussian NB run.

## Model Training Handoff

The unified model training handoff is available at:

`ml/SCRUM15/outputs/model_training_handoff.json`

The handoff contains:

- Paths to all five trained pipelines.
- Pipeline SHA-256 checksums.
- Model results and their SHA-256 checksums.
- Baseline and tuned cross-validation metrics.
- Best hyperparameters and search grids.
- Training data and CV fold hashes.
- Dataset and split provenance.
- Random seed and model selection metric.
- Prediction score methods and decision thresholds.
- Recorded model training environment versions.

The handoff supports final evaluation, experiment reproducibility auditing, and model registry integration.

## Verification Results

| Verification | Result |
|---|---:|
| SCRUM-6 automated tests | 4/4 passed |
| SCRUM-7 automated tests | 12/12 passed |
| SCRUM-15 automated tests | 7/7 passed |
| Total automated tests | 23/23 passed |
| Full five-model training | 5/5 passed |
| Repeated experiment result comparison | 5/5 passed |
| Saved pipeline loading and prediction | 5/5 passed |
| Scikit-learn 1.8.0 compatibility | 5/5 passed |
| Preliminary runtime compatibility checks | 5/5 passed |
| Dependency consistency check | Passed |
| Training data and CV fold hashes | Verified |

All 23 automated tests were successfully executed after switching the local environment to scikit-learn 1.8.0.

All five updated pipelines were loaded successfully without scikit-learn version mismatch warnings.

Prediction compatibility was verified using training samples without accessing the reserved test partition.

## Dependency Version Alignment

The original SCRUM-15 implementation trained and saved all five models using scikit-learn 1.10.0.

To align with the team's evaluation and deployment environment, all five models were subsequently retrained and saved using scikit-learn 1.8.0.

The compatibility update was provided by Basel in commit:

`8aef8183b84d0aed786efd2e00833cb2318f209d`

The update preserved:

- Original training code.
- Frozen training partition.
- Cross-validation folds.
- Random seed.
- Hyperparameter search grids.
- Best hyperparameters.
- Mean cross-validation accuracy.
- Mean cross-validation F1-score.
- Training comparison results.
- Overfitting analysis results.

The pipeline artifacts, recorded environment metadata, and corresponding SHA-256 checksums were updated.

According to the compatibility update, the cross-validation comparison and overfitting analysis files remained byte-identical to the original results.

The updated pipelines were incorporated into the SCRUM-15 branch through a fast-forward merge.

## Recorded Environment

The following versions describe the local verification environment and SCRUM-15 dependency configuration.

| Dependency | Version |
|---|---|
| Python (Model Retraining) | 3.14.10 |
| Python (Local Verification) | 3.14.0 |
| Scikit-learn | 1.8.0 |
| NumPy | 2.5.5 |
| Pandas | 3.1.2 |
| SciPy | 1.18.1 |
| Joblib | 1.6.0 |
| XGBoost | 3.4.1 |
| PyYAML | 6.0.4 |
| Streamlit | 1.68.0 |
| JSONSchema | 4.26.0 |

The team's agreed scikit-learn version is pinned in `requirements.txt`.

The installed local dependencies were checked using:

```bash
python -m pip check
```

Result:

```text
No broken requirements found.
```

Historical pipeline metadata records Python, scikit-learn, NumPy and pandas. Other versions in this table describe local verification only.

Complete dependency version parity across all team environments remains subject to verification.

## Integration Notes and Limitations

The models were trained using synthetic data. Cross-validation results should not be interpreted as independently validated real-world performance.

Cross-validation metrics were used for model tuning and selection and do not replace final held-out test evaluation.

The saved reference pipelines use scikit-learn 1.8.0, aligned with the team's evaluation and deployment requirements.

All five updated pipelines were successfully loaded and tested locally under scikit-learn 1.8.0.

Runtime prediction compatibility was checked on training samples. Actual registration in the shared Model Registry was not performed as part of this SCRUM-15 verification.

For the integrated Training and Tuning page verification, see SCRUM-22.

Final test evaluation is outside the scope of SCRUM-15 and is handled separately by the responsible team member.

## Author

Ali Hmoudah

SCRUM-15 — West Bank Emergency Health Access Project