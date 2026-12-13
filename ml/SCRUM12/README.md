# SCRUM-12 — Gaussian Naive Bayes and Data Explorer

## Run from the repository root

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
python -m ml.SCRUM12.naive_bayes --output ml/SCRUM12/outputs/new_run
python -m unittest -v tests.ml.test_scrum12 tests.ui.test_app_shell ml.SCRUM6.tests.test_shared_preprocessing ml.SCRUM7.tests.test_cv_engine
```

Use a new output directory for each run. For exact reproduction and joblib loading, use Python 3.13.5, scikit-learn 1.10.0, NumPy 2.4.2, pandas 3.0.1, SciPy 1.18.1 and joblib 1.6.0. The app integration tests used Streamlit 1.68.0 with its file uploader testing API.

## Frozen input and code revisions

The SCRUM-12 working tree includes the approved two-way SCRUM-6 handoff from `5b6eafdc5470d20b708ddd2b4aee084efbe3af9b`. The normal training entry point reads the local approved manifest directly. The optional `run_frozen.py` utility reconstructs that pinned SCRUM-6 revision from local Git objects for historical reproduction after future contract changes. It requires the Git object to be available in the clone. The verified direct run is under `outputs/gaussian_nb_verified/`. An earlier output folder has a Windows access-control problem and remains untouched pending recovery.

The experiment checks the source and split SHA-256 digests before fitting. SCRUM-6 checks ID coverage, counts, feature names, seed and ordering. The 3,278 synthetic records yield 3,262 eligible households, with 2,283 for training and 979 for final testing. SCRUM-7 supplies five shuffled stratified training folds, seed 42, and rejects any caller-supplied training partition or folds that differ. The shared loader reads the snapshot, but SCRUM-12 scores only training folds. Prior study work included full-data EDA and holdout exposure. These results describe a synthetic classification task inspired by PCBS survey metadata. Original PCBS household microdata is unavailable.

The file-specific `.gitattributes` rule keeps the manifest's LF line endings on Windows so its approved checksum remains stable after checkout.

## Model and results

The model uses GaussianNB with empirical class priors (`priors=None`). GaussianNB accepts the continuous, signed values produced by robust scaling. MultinomialNB requires nonnegative input and BernoulliNB binarizes measurements. A fresh SCRUM-6 transformer fits within each CV fold. A training-only check verifies that each fold produces finite dense inputs. The final pipeline accepts the 16 named model inputs and transforms them into 23 columns. For a raw prediction record, call SCRUM-6's `prediction_frame(record)` with the 15 required fields before calling the pipeline. Class 1 means access difficulty.

GaussianNB approximates each feature with a class-specific Gaussian distribution. Binary and one-hot columns depart from this assumption. Travel time and distance are related, one-hot categories are mutually exclusive, and the facility count is the sum of five included flags. These dependencies can overweight evidence and distort probability estimates. Robust scaling preserves these dependencies. The exported model uses the team's full feature contract.

The grid varies the additive variance smoothing over seven orders-of-magnitude settings from 1e-12 through 1.0, including the default 1e-9. Selection uses mean class-1 F1. At 1e-12, 1e-9, 1e-6 and 1e-4, mean F1 tied at 0.752576. GridSearchCV selected the first candidate, 1e-12. No lower expansion was warranted because its adjacent score was identical. Stronger smoothing at 0.01, 0.1 and 1.0 returned mean F1 of 0.751063, 0.673095 and 0.477432 respectively.

| Training-fold metric | Default baseline | Selected pipeline |
|---|---:|---:|
| Accuracy, mean ± SD | 0.78054 ± 0.01749 | 0.78054 ± 0.01749 |
| Class-1 F1, mean ± SD | 0.75258 ± 0.02132 | 0.75258 ± 0.02132 |

## Explorer and handoff

Open **Machine Learning → Data Explorer**. Select the packaged CSV for the shared session, or preview an uploaded UTF-8 CSV with the required predictors and target (2 MiB, 10,000 rows, 64 columns maximum). Raw and cleaned views show dimensions, sample rows, field definitions, missing and duplicate counts, target balance, numerical histograms, and categorical frequencies. Packaged cleaning uses SCRUM-6. Upload cleaning presents rows passing the model input and target checks, with the first error per excluded row and missing/repeated IDs flagged when supplied. Upload provenance is unverified. An upload stays in the preview and cannot select an experiment dataset or write artifacts.

| Acceptance item | Evidence |
|---|---|
| Reproducible split, folds and CV fitting | Pinned SCRUM-6 snapshot, shared SCRUM-7 engine, SCRUM-6/7 test suites |
| Fitted full pipeline, model compatibility and score parity on reload | `outputs/gaussian_nb_verified/gaussian_nb.joblib`, training-run parity check and SCRUM-12 reload test |
| Search and baseline results, versions and hashes | `gaussian_nb_results.json`, `grid.csv` and `handoff.json` next to the model |
| Explorer, validation, target mapping and isolated uploads | `src/emergency_health_access/ui/explorer_data.py`, `ui/pages/data_explorer.py`, SCRUM-12 tests and shell navigation tests |
| Package delivery | Files are ready for team review. Runtime registration and final evaluation belong to their respective owners. |

For study, follow the code in this order: SCRUM-6 `shared_preprocessing.py`, SCRUM-7 `cv_engine.py`, SCRUM-12 `naive_bayes.py` and `run_frozen.py`, then `explorer_data.py`, the Streamlit page and `tests/ml/test_scrum12.py`.
