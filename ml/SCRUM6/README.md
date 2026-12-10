# SCRUM-6 / M1 — Machine learning foundations
**West Bank Emergency Health Access** · Candidate deliverable for review by Ali.

This replaces the earlier combined `SCRUM6_EDA_and_Preprocessing.ipynb`. It is the formal project package, separate from the personal study notebooks. Classifier training and optimization are outside the scope of M1.

## Repository layout
```
West-Bank-Emergency-Health-Access/
├── data/synthetic/
│   └── Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv
└── ml_foundations/
    ├── 01_EDA.ipynb
    ├── 02_Data_Preprocessing.ipynb
    ├── shared_preprocessing.py
    ├── prediction_input.schema.json
    ├── data_dictionary.csv
    ├── DATASET_DECISION.md
    ├── HANDOFF_CHECKLIST.md
    ├── requirements.txt
    ├── tests/test_shared_preprocessing.py
    └── outputs/             # generated locally, not supplied
```

## Run and review
1. Keep the package's `ml_foundations` directory together in the repository. Keep the original CSV in `data/synthetic/` as above, or set `DATA_PATH` explicitly in both notebooks.
2. In the chosen Python environment, install `python -m pip install -r requirements.txt`.
3. Open `01_EDA.ipynb` and Run All. This is the notebook to present when asked about EDA: quality, distributions, plots, correlations, statistical hypotheses, outliers, generator audit and decisions. It distinguishes historical full-data EDA from training-only checks.
4. Open `02_Data_Preprocessing.ipynb` and Run All. It can run independently; it creates the shared split and transformer, validates the input interface and verifies the frozen IDs. Save the executed notebooks with their outputs for review.
5. From `ml_foundations`, run `python -m unittest discover -s tests -v`. These tests use small artificial records, not the original data.
6. Compare generated results with the historical reference tables. Confirm source SHA-256, actual row counts and manifest with the team. Complete the checklist before retiring the old notebook. Do not delete or overwrite an already approved freeze; archive it if a version change is agreed.

## Outputs
`outputs/eda/` contains charts (PNG), descriptive and inferential tables (CSV), quality JSON and excluded records. `outputs/` contains `split_manifest.csv`, `excluded_ids.csv`, `column_audit.csv`, `split_summary.csv`, `transformed_features.csv`, `shared_preprocessor.joblib`, `handoff_metadata.json`.

The original CSV was not supplied with this revision. The notebook's historical values are prior observations, not new computations. All household records and labels are synthetic; no real-world prediction claim is justified. The original full-data EDA and already-viewed test set limit claims of independence. The 70/30 stratified split is kept, with a 15/15 internal holdout subdivision and seed 42.

## Shared team usage
From `ml_foundations` (or add it to the Python module path):
```python
from shared_preprocessing import resolve_data_path, load_frozen_splits, feature_target, make_preprocessor
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score

train, validation, test = load_frozen_splits(resolve_data_path())
X_train, y_train = feature_target(train)
X_val, y_val = feature_target(validation)
# Illustrative model only; not a prescribed final classifier.
model = Pipeline([('preprocessing', make_preprocessor()),
                  ('model', LogisticRegression(max_iter=1000))])
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
scores = cross_val_score(model, X_train, y_train, cv=cv, scoring='f1')
```
Do not use a fitted exported preprocessor in CV. Keep the test portion out of tuning. All members must use the frozen manifest and the same feature definitions. `prediction_frame(record)` validates 15 raw fields and computes the derived 16th feature. Only load trusted joblib files with compatible dependency versions.

## Review boundaries
M1 completion requires actual CSV execution, verified artifact hashes, team handoff and reviewer approval. The survey comparison covers distinct studies, not multiple verified AHSS releases. No external files were uploaded to GitHub and no Jira status change is made by this package.
