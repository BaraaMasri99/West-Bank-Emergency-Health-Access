# M1 presentation-ready content

Use these nine slides within Hamza's integrated team presentation. Suggested speaking time: 7–9 minutes, followed by the separate demo. All images link to existing measured outputs; final metrics come from the pinned release evidence. This is editable slide content, not a rendered PowerPoint or a claim of rehearsal.

## Slide 1 — What M1 delivers

- Shared data contract and preprocessing.
- Reproducible train/test split and GaussianNB baseline.
- Data Explorer and final input-validation evidence.
- Synthetic academic demonstration, not an operational healthcare prediction service.

**Speaker note:** Explain the connection between the household ML task and the broader GIS application without claiming GIS layers are real household survey responses.

## Slide 2 — Where the data comes from

- 3,278 generated households; 20 original columns; seed 42.
- PCBS AHSS metadata inspired the fields; original household microdata is unavailable.
- Labels are sampled from assumed risk relationships.

**Visual:** [Class balance chart](../SCRUM6/outputs/eda/class_balance.png).

**Speaker note:** A virtual response is a generated value, not a response collected from a person. Accuracy measures agreement with simulated patterns.

## Slide 3 — What EDA found

| Group | Simulated difficulty |
|---|---:|
| Urban | 37.52% |
| Rural | 72.09% |
| Camp | 53.66% |
| No closure exposure | 42.56% |
| Closure exposure | 87.22% |

**Visual:** [Locality chart](../SCRUM6/outputs/eda/rate_locality_type.png) and [distance by target](../SCRUM6/outputs/eda/by_target_closest_health_facility_distance_km.png).

**Speaker note:** Each percentage has its own group denominator. These full-data exploratory summaries were historically exposed and are not causal or population estimates.

## Slide 4 — Cleaning and leakage controls

- Remove 14 elderly-count and 2 disability-count violations: 3,262 eligible records.
- No missing cells or duplicate IDs in the recorded source audit.
- Retain plausible distribution tails; outlier does not mean error.
- Exclude ID, target and provenance from predictors.
- Keep upload previews isolated from official data and artifacts.

**Speaker note:** Elderly and disabled groups can overlap; only each subgroup count is bounded by household size.

## Slide 5 — One shared modelling contract

`15 raw inputs → derived facility count → 16 inputs → shared transformer → 23 columns → model`

- Numeric: median imputation and robust scaling.
- Nominal: most-frequent imputation and one-hot encoding.
- Income: ordered encoding; binary flags: most-frequent imputation.
- 2,283 training / 979 test, stratified seed 42.
- Five training-only CV folds; transformer fitted separately in each fold.

**Speaker note:** All models use the same split and folds. The saved model does not require a separately applied scaler.

## Slide 6 — Why GaussianNB?

- Bayesian class scoring with class-specific means and variances.
- Supports signed continuous transformed values.
- Fast, interpretable baseline; empirical priors.
- Assumptions are approximate: binary/one-hot features are non-Gaussian and features are correlated.
- Seven smoothing candidates; `1e-12` ties the default. No measured tuning gain.

**Visual:** Use the CV table on the next slide rather than an invented improvement chart.

## Slide 7 — Measured results and identity

| Measure | GaussianNB CV | Official release test |
|---|---:|---:|
| Accuracy | 0.78054 ± 0.01749 | 0.79367 |
| F1 | 0.75258 ± 0.02132 | 0.76835 |
| Precision | — | 0.84810 |
| Recall | — | 0.70231 |
| ROC-AUC | — | 0.85036 |

Confusion matrix: TN 442, FP 60, FN 142, TP 335.

**Speaker note:** Official test results belong to the team's 1.8.0 compatibility retrain, not the original 1.10.0 file. Its split, folds, parameters and CV scores agree; registry and evaluation hashes match. We did not repeat final evaluation.

## Slide 8 — Five-model comparison

| Rank | Model | Test F1 |
|---|---|---:|
| 1 | SVM | 0.77765 |
| 2 | XGBoost | 0.77288 |
| 3 | Random Forest | 0.77197 |
| 4 | GaussianNB | 0.76835 |
| 5 | Decision Tree | 0.76050 |

**Speaker note:** SVM wins the predefined F1 ranking. Its NB advantage is only 0.00931, with bootstrap interval [-0.00472, 0.02434]; do not claim definitive superiority. Prior holdout exposure and synthetic generation constrain all results.

## Slide 9 — Demonstration, validation and limits

- Show packaged raw/clean data, feature details and charts.
- Upload valid synthetic CSV, reject malformed input and recover.
- Show invalid household counts rejected, then valid prediction.
- Runtime uses shared preprocessing and checks version/hash/feature order.
- Review the exact test results in [VALIDATION.md](VALIDATION.md).
- Real data, independent evaluation and calibration remain future work.

**Close:** We delivered a reproducible university workflow, with documented limitations. Use [DEMO_AND_QA.md](DEMO_AND_QA.md) to rehearse; hosted verification must be completed when browser access is available.
