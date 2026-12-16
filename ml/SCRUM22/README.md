# SCRUM-22 · M2 technical handoff and reproducibility audit

Ali Hmoudah · Reviewer Basel · 15 December 2026 · SCRUM-15 → SCRUM-17

**PASS for the recorded evidence.** The [machine-readable result](outputs/reproducibility_audit.json) covers the five approved pipelines. The audit does not fit a model or score held-out households. An independent full five-model search was not repeated. The M2 university report, slides and personal rehearsal remain pending.

## Run from the repository root

Use Python 3.14 with the integrated root requirements in a dedicated environment. Never load untrusted joblib files. The project must contain the approved SCRUM-6, SCRUM-15 and integrated evaluation artifacts. Run the following in PowerShell with the intended environment active.

```powershell
python -m pip check
python -B -m ml.SCRUM22.audit_reproducibility
python -B -m unittest discover -s ml/SCRUM22/tests -p test_audit.py -v
python -B -m unittest discover -s ml/SCRUM22/tests -v
```

The audit prints strict JSON to stdout. A failed check raises an exception and returns a nonzero exit status. Preserve the checked-in snapshot. To capture another result, choose a new filename outside the reference folders. Compare parsed values because indentation and line endings may differ. Environment fields describe the machine running the audit.

The core suite includes a regression test that pins SVM to 0.0 and all four probability models to 0.5. It rejects swapped thresholds, booleans and strings.

The last command includes Streamlit AppTest and needs the GIS imports networkx 3.7 and pyproj 3.8.0. It runs a real Gaussian NB search in a temporary directory and checks its summary against the reference. Run the core-only command when those imports are unavailable. The full test suite also exercises invalid metrics, metadata drift, non-standard numeric constants, checksum rejection before loading, and exclusive file creation.

For an authorized isolated training run, use `python -m ml.SCRUM15.train_models` for Decision Tree or call `ml.SCRUM15.train_models.main(model_name)` with one of the five IDs below. Runs use new folders under `ml/SCRUM15/runs/`. Compare each `training_summary.json` and result metadata against the approved handoff. Verify training and fold digests before comparing parameters or metrics. Do not run preparation scripts against approved outputs. A complete grid repeat needs separate approval. Never rerun the locked evaluation.

## Evidence and scope

The M1 synthetic snapshot contains 3,278 rows, 16 exclusions and 3,262 retained households. The reconstructed stratified split matches the manifest in order with disjoint IDs. The engine's X and y match the 2,283 training rows exactly. The other 979 rows are excluded from fitting. Historical EDA exposed test records, so field accuracy and a completely unseen holdout cannot be claimed. Instructor acceptance of this synthetic substitute remains to be documented.

| Evidence | SHA-256 |
|---|---|
| source_sha256 | `9db9bb332ac78a702b86e3c389eb92d839831b2fdbddadfccadb246fdf68694e` |
| split_manifest_sha256 | `bafb3c73f4712f78d160fa56765d36dccc301350bcf95328421fd13db057c515` |
| training_data_hash | `3751d15b8e1b65f220929aa1a6beb7ac9b7242dda9c2319212adeb549f4610a2` |
| folds_hash | `c756a7ab2ad039bb07812b26e984b737222dcc398cd9c72d66c1361e8cd95a4e` |

Seed 42, shuffled stratified folds with validation sizes 457, 457, 457, 456, 456. Each training row occurs once in validation. SCRUM-7 fits a fresh preprocessing pipeline per fold. The same accuracy and binary class-1 F1 scorers are used throughout. GridSearchCV refits by F1 on the training partition. SD is the population SD of the five validation scores. Values below are rounded after calculating differences. All five grids match code and metadata, all winners belong to the recorded grids and match loaded parameters. The 473 candidates imply 2,365 CV fits excluding baseline and refit.

| Model | Baseline accuracy ± SD (%) | Tuned accuracy ± SD (%) | Baseline F1 ± SD (%) | Tuned F1 ± SD (%) | Δ F1 (pp) |
|---|---:|---:|---:|---:|---:|
| svm | 78.84 ± 2.57 | 79.41 ± 2.19 | 76.08 ± 3.15 | 77.07 ± 2.74 | 0.99 |
| xgboost | 76.30 ± 1.87 | 79.54 ± 2.58 | 74.91 ± 1.90 | 77.31 ± 2.98 | 2.40 |
| random_forest | 77.88 ± 1.93 | 79.24 ± 2.58 | 76.14 ± 2.12 | 77.29 ± 3.07 | 1.15 |
| gaussian_nb | 78.05 ± 1.75 | 78.05 ± 1.75 | 75.26 ± 2.13 | 75.26 ± 2.13 | 0.00 |
| decision_tree | 69.51 ± 1.51 | 77.88 ± 1.79 | 69.17 ± 1.69 | 76.03 ± 1.99 | 6.87 |

| Model | Candidates | Best parameters (model__ prefix omitted) |
|---|---:|---|
| svm | 112 | `C=1`, `class_weight=balanced`, `kernel=linear` |
| xgboost | 192 | `colsample_bytree=1`, `learning_rate=0.05`, `max_depth=2`, `min_child_weight=5`, `n_estimators=300`, `scale_pos_weight=1`, `subsample=0.8` |
| random_forest | 72 | `max_depth=10`, `max_features=sqrt`, `min_samples_leaf=1`, `min_samples_split=5`, `n_estimators=50` |
| gaussian_nb | 7 | `var_smoothing=1e-12` |
| decision_tree | 90 | `criterion=entropy`, `max_depth=3`, `min_samples_leaf=1`, `min_samples_split=2` |

| Model | Selected pipeline relative to project root | SHA-256 |
|---|---|---|
| svm | `ml/SCRUM15/outputs/svm.joblib` | `5a67d4878bf40242627676a028a3c20e47963a343ed638a1e295cffba1750f48` |
| xgboost | `ml/SCRUM15/outputs/xgboost.joblib` | `ad7be88e3ce246eb2dd2c0c64da99a6df1c70e307625e6a2855157ffa076d0b2` |
| random_forest | `ml/SCRUM15/outputs/random_forest.joblib` | `0e717d9fe6ba37fd7d2cdc2443a1ff67c98914f348c8a8c1dc09caf8c2368b1f` |
| gaussian_nb | `ml/SCRUM15/outputs/gaussian_nb/gaussian_nb.joblib` | `f7ebbf4f2837e88913f5b33f16793990ef4d5733420dc390679e5e20bbf8d006` |
| decision_tree | `ml/SCRUM15/outputs/decision_tree.joblib` | `502b1288e3c6d290a9fd47946bf4e056baf8fe992375d9e89e05149489aface0` |

## Search spaces

The JSON below uses sklearn pipeline parameter names. Separate SVM dictionaries are alternatives. Only the active kernel's parameters participate.

```json
{
  "decision_tree": {"model__criterion":["gini","entropy"],"model__max_depth":[3,5,10,15,null],"model__min_samples_split":[2,5,10],"model__min_samples_leaf":[1,2,4]},
  "random_forest": {"model__n_estimators":[50,100,200],"model__max_depth":[5,10,null],"model__min_samples_split":[2,5],"model__min_samples_leaf":[1,2],"model__max_features":["sqrt","log2"]},
  "gaussian_nb": {"model__var_smoothing":[1e-12,1e-9,0.000001,0.0001,0.01,0.1,1]},
  "xgboost": {"model__n_estimators":[100,300],"model__max_depth":[2,3,5],"model__learning_rate":[0.05,0.1],"model__subsample":[0.8,1],"model__colsample_bytree":[0.8,1],"model__min_child_weight":[1,5],"model__scale_pos_weight":[1,1.049371633752244]},
  "svm": [{"model__kernel":["linear"],"model__C":[0.1,1,10,100],"model__class_weight":[null,"balanced"]},{"model__kernel":["rbf"],"model__C":[0.1,1,10,100],"model__gamma":["scale","auto",0.01,0.1],"model__class_weight":[null,"balanced"]},{"model__kernel":["poly"],"model__C":[0.1,1,10],"model__gamma":["scale",0.01,0.1],"model__degree":[2,3],"model__coef0":[0,1],"model__class_weight":[null,"balanced"]}]
}
```

DT benefited most from limiting depth to three. RF retained a larger training gap. Gaussian NB did not improve on baseline, and the recorded search kept seven smoothing choices. XGBoost's weight grid uses training labels only. Its CV F1 lead over RF is about 0.016 percentage points, smaller than fold variation. SVM selected a balanced linear kernel. All models use the shared transformations including numeric scaling.

| Model | Stage | Training F1 % | Validation F1 % | F1 gap pp | Accuracy gap pp |
|---|---|---:|---:|---:|---:|
| decision_tree | baseline | 100.00 | 69.17 | 30.83 | 30.49 |
| decision_tree | tuned | 77.72 | 76.03 | 1.69 | 1.53 |
| random_forest | baseline | 100.00 | 76.14 | 23.86 | 22.12 |
| random_forest | tuned | 88.15 | 77.29 | 10.86 | 9.91 |

Gaps are training minus validation on tuning folds. They describe overfitting within CV. The summaries and gap arithmetic were checked against saved evidence. Per-candidate fold scores are not available for independent reconstruction of every search.

## Basel's locked evaluation review

| Model | Rank | TN / FP / FN / TP | Accuracy % | Precision % | Recall % | F1 % | AUC |
|---|---:|---|---:|---:|---:|---:|---:|
| svm | 1 | 432 / 70 / 129 / 348 | 79.67 | 83.25 | 72.96 | 77.77 | 0.873345 |
| xgboost | 2 | 436 / 66 / 135 / 342 | 79.47 | 83.82 | 71.70 | 77.29 | 0.872706 |
| random_forest | 3 | 427 / 75 / 130 / 347 | 79.06 | 82.23 | 72.75 | 77.20 | 0.866613 |
| gaussian_nb | 4 | 442 / 60 / 142 / 335 | 79.37 | 84.81 | 70.23 | 76.83 | 0.850355 |
| decision_tree | 5 | 433 / 69 / 142 / 335 | 78.45 | 82.92 | 70.23 | 76.05 | 0.842826 |

Each confusion matrix totals 979 with 502 negatives and 477 positives. Recomputed accuracy, precision, recall, F1 and trapezoidal ROC AUC agree within absolute 1e-12 for floating-point rounding. SCRUM-17 compares the shared metrics and excludes probability-only Brier scores. Ranking by descending F1, ROC AUC, average precision and then ascending model ID matches the published order. SVM remains the recorded selection. No retuning used these metrics.

`artifacts/evaluation/final_test.lock.json` binds the training handoff and pipelines. `runtime_registry.json` in the same folder binds the comparison and versioned bundles. The registered binaries match the five reference digests. The input contract uses 15 raw fields and derives available_facility_types before passing 16 features to preprocessing. Class 1 denotes difficulty. Ten training examples per pipeline passed class, schema and score checks. SVM uses a margin at 0.0 and the others class-1 probability at 0.5. These examples do not exhaust threshold ties.

## Environments

- Recorded training metadata for all five models — `{"python":"3.14.10","scikit_learn":"1.8.0","numpy":"2.5.5","pandas":"3.1.2"}`.
- Recorded evaluation — `{"python":"3.14.3","scikit_learn":"1.8.0","numpy":"2.5.5","pandas":"3.1.2"}`.
- Audit environment — `{"python":"3.14.0","scikit-learn":"1.8.0","numpy":"2.5.5","pandas":"3.1.2","scipy":"1.18.1","joblib":"1.6.0","xgboost":"3.4.1","PyYAML":"6.0.4","jsonschema":"4.26.0","streamlit":"1.68.0"}`.
- UI verification additionally used temporary NetworkX 3.7 and PyProj 3.8.0. Local PyYAML 6.0.4 differs from the deployment pin 6.0.5. Missing historical versions remain unknown. New SCRUM-7 runs record additional installed versions.

The integrated training page passed selection, saved tables, grid method, empty selection, real NB completion, run identity and reference isolation checks. The Results page separately failed to show locked detail for the four non-winning bundles. M3 and M4 should review the family lookup in results_explainability.py. Only SVM resolved to its locked report during AppTest.
