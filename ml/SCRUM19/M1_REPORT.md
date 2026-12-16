# M1 final report: data foundations and Gaussian Naive Bayes

**Project:** West-Bank Emergency Health Access · **Owner:** Baraa (M1) · **Review:** 16 December 2026

## 1. Project context and responsibilities

The project combines household access-difficulty classification with GIS exploration. M1 supplies the household data contract, EDA, preprocessing, frozen partitions, GaussianNB experiment and Data Explorer. SCRUM-19 validates these deliverables against the integrated application. GIS routing, deployment, registry ownership and final evaluation remain their respective owners' responsibilities.

This report reviews local commit `b438f94` and the published SCRUM-18 release `1866e15f8ec70a633b948d25a619a7f036c34bf4`. No models were retrained and no official test-set evaluation was repeated during this review. No course report template was found in the inspected repository; this report follows the requested M1 sections and existing Markdown handoff style.

## 2. Dataset selection and PCBS limitations

The selected CSV is `data/synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv`. It contains 3,278 generated household records and 20 original columns. It is **not original PCBS household microdata**. PCBS Access to Health Services Survey 2003 metadata and variable labels motivated the fields; they do not establish observed household responses or empirical population coverage.

The existing [dataset decision](../SCRUM6/DATASET_DECISION.md) compares AHSS 2003, EHS 2004 and HPBS 2005 as distinct surveys, with catalog references. Its historical pending-review wording is retained as source history; the approved computational contract is the frozen 70/30 split. Model accuracy here cannot establish real-world emergency-access performance.

## 3. Synthetic generation and provenance

The source uses generation seed 42. The documented generator applies assumed weighted contributions from distance, time, closures, transport, vulnerability, insurance, income and facilities, converts a score through a sigmoid, and samples a Bernoulli label. Coefficients are simulation assumptions rather than PCBS estimates. Locality also influences generation. The team release includes `data/scripts/build_scenario_ready_data.py`, `data/metadata/Virtual_Generated_Data_Register.csv` and the unavailable-data register; these are not all present on this M1 branch. Do not regenerate the approved CSV from these scripts during validation.

Provenance columns are preserved for auditing but excluded from modelling. The source SHA-256 is recorded in [release evidence](release_evidence.json) through the handoff and in the [SCRUM-12 handoff](../SCRUM12/outputs/gaussian_nb_verified/handoff.json).

## 4. Exploratory data analysis

The existing [EDA notebook](../SCRUM6/01_EDA.ipynb) and [outputs](../SCRUM6/outputs/eda/) provide distributions, missingness, class balance, association tables and outlier review. Full-clean-data summaries below are descriptive, historically exposed analyses, not independent evaluation evidence.

| Group | Households | Simulated difficulty rate |
|---|---:|---:|
| Urban | 2,047 | 37.52% |
| Rural | 928 | 72.09% |
| Camp | 287 | 53.66% |
| No closure exposure | 2,808 | 42.56% |
| Closure exposure | 454 | 87.22% |

Closure rates have different denominators and therefore do not sum to 100%. Recorded target correlations are 0.42488 for travel time and 0.39250 for distance. These reflect synthetic associations, not causal effects or estimates about Palestinian households.

![Locality and simulated difficulty](../SCRUM6/outputs/eda/rate_locality_type.png)

![Distance distributions by simulated target](../SCRUM6/outputs/eda/by_target_closest_health_facility_distance_km.png)

## 5. Quality and cleaning

The quality audit reports no missing cells, duplicate raw rows, duplicate IDs or duplicate predictor rows. Fourteen records have elderly counts above household size and two have disability counts above household size; removing their 16 distinct rows leaves 3,262 records. Counts should not be silently clipped because that invents values. Elderly and disability groups can overlap, so their sum is not constrained to household size.

Right-tail distances and times are retained when valid. An IQR outlier flag is not proof of erroneous data. The existing outlier and hypothesis outputs remain historical exploratory evidence. Their statistical significance does not validate a real population relationship in generated data.

## 6. Features and leakage prevention

There are 15 required raw predictors, documented in the [dictionary](../SCRUM6/data_dictionary.csv) and [input schema](../SCRUM6/prediction_input.schema.json). `prediction_frame` derives `available_facility_types` as the sum of five facility flags, giving 16 model inputs. Exclude `synthetic_household_id`, `is_synthetic`, `source_basis`, `generation_seed` and the target from predictors. IDs are used only for split integrity.

The target is `health_access_difficulty`: 0 means no difficulty and 1 means difficulty. Input availability before prediction is an assumption. Distance and time must refer to the same scenario; the software does not verify operational freshness. The label's simulation formula uses predictors: the experiment learns that formula's noisy pattern, not independent real outcomes.

## 7. Shared preprocessing

[SCRUM-6 shared preprocessing](../SCRUM6/shared_preprocessing.py) is reused by the shared CV engine and the deployed `RegistryPredictor`. Nominal locality and transport use most-frequent imputation and one-hot encoding with unknown-category handling. Income is ordinal (low, middle, high), with most-frequent imputation. Numerical features use median imputation and RobustScaler. Binary flags use most-frequent imputation. On this training snapshot, the fitted transformer produces 23 finite, dense columns.

The public input boundary rejects missing or unknown required values. Transformer fallback support remains useful for compatibility and unit tests; it does not make incomplete application requests valid. Every CV fold fits its own transformer. The saved model's numerical centers and Gaussian class statistics were checked against training records without fitting a new model.

## 8. Frozen split and CV

The approved stratified seed-42 split contains 2,283 training records (1,169 class 0; 1,114 class 1) and 979 test records (502 class 0; 477 class 1). The local manifest and preprocessing match approved SCRUM-6 commit `5b6eafd`. The shared SCRUM-7 engine uses five shuffled stratified training folds, seed 42, and validates training data and fold identity.

| Identity | SHA-256 |
|---|---|
| Dataset | `9db9bb332ac78a702b86e3c389eb92d839831b2fdbddadfccadb246fdf68694e` |
| Manifest | `bafb3c73f4712f78d160fa56765d36dccc301350bcf95328421fd13db057c515` |
| Ordered training data | `3751d15b8e1b65f220929aa1a6beb7ac9b7242dda9c2319212adeb549f4610a2` |
| CV folds | `c756a7ab2ad039bb07812b26e984b737222dcc398cd9c72d66c1361e8cd95a4e` |

Earlier project analysis exposed the holdout and included full-data EDA. The metadata correctly preserves `historical_test_already_seen=true`. The final test is therefore not a pristine independent assessment. Neither test results nor uploads are used for SCRUM-19 model selection or tuning.

## 9. Gaussian Naive Bayes rationale

Bayes' rule gives `P(y | x) proportional to P(y) × product_j P(x_j | y)`. GaussianNB models each feature's class-conditional likelihood using a Gaussian mean and variance. Priors are estimated from training class frequencies. Prediction compares posterior class scores; the release uses class-1 probability with a fixed 0.5 threshold.

GaussianNB accepts signed continuous values from robust scaling. MultinomialNB requires nonnegative inputs; BernoulliNB would discard measurement detail through binarization. GaussianNB is a simple baseline compatible with the shared transformer, but binary and one-hot features are not Gaussian. Distance and time are correlated, category indicators are mutually exclusive, and facility count duplicates its flags. Conditional independence is therefore approximate, and probability calibration is not established. Scaling does not remove these dependencies.

## 10. Hyperparameter tuning

The shared `GridSearchCV` evaluates `var_smoothing` in `[1e-12, 1e-9, 1e-6, 1e-4, 1e-2, 1e-1, 1.0]`, scores accuracy and positive-class F1, and refits on mean F1. Smoothing adds a small stabilizing quantity to feature variances. The first four candidates tie on F1; the first candidate, `1e-12`, is selected. The boundary ties its neighbour, so there was no justification for expanding the grid. No measured improvement over default `1e-9` occurred.

## 11. Original experiment results

| Training-fold measure | Default | Selected |
|---|---:|---:|
| Accuracy mean | 0.78054 | 0.78054 |
| Accuracy SD | 0.01749 | 0.01749 |
| F1 mean | 0.75258 | 0.75258 |
| F1 SD | 0.02132 | 0.02132 |

These values were checked against [results](../SCRUM12/outputs/gaussian_nb_verified/gaussian_nb_results.json), [grid](../SCRUM12/outputs/gaussian_nb_verified/grid.csv) and handoff. The accessible original model is [gaussian_nb.joblib](../SCRUM12/outputs/gaussian_nb_verified/gaussian_nb.joblib), SHA-256 `c6509743fe97e6f253c478ae224450d59aa98c1472c7fe383b33810f7ff8cae7`, saved under scikit-learn 1.10.0. The older inaccessible `gaussian_nb/` directory is not a dependency and remains untouched.

## 12. Official final evaluation and artifact identity

Completed results exist in the SCRUM-18 release even though the SCRUM-17 branch handoff still says pending. The completed lock records evaluation on 15 December 2026. This report reads those files; it does not run final evaluation again.

| Model | Test accuracy | Test precision | Test recall | Test F1 | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| SVM | 0.79673 | 0.83254 | 0.72956 | 0.77765 | 0.87335 |
| XGBoost | 0.79469 | 0.83824 | 0.71698 | 0.77288 | 0.87271 |
| Random Forest | 0.79060 | 0.82227 | 0.72746 | 0.77197 | 0.86661 |
| GaussianNB | 0.79367 | 0.84810 | 0.70231 | 0.76835 | 0.85036 |
| Decision Tree | 0.78447 | 0.82921 | 0.70231 | 0.76050 | 0.84283 |

GaussianNB confusion matrix (rows actual; columns predicted):

| | Predicted 0 | Predicted 1 |
|---|---:|---:|
| Actual 0 | TN 442 | FP 60 |
| Actual 1 | FN 142 | TP 335 |

GaussianNB test F1 exceeds its CV mean by 0.01577; test accuracy exceeds CV by 0.01312. Both differences are within the corresponding CV standard deviations, a descriptive comparison rather than proof against overfitting. SVM ranks first by the predefined test-F1 rule, with ROC-AUC and average precision as tie-breakers. Its F1 lead over NB is 0.00931; the paired-bootstrap 95% interval is [-0.00472, 0.02434], including zero. Do not claim decisive superiority over NB, XGBoost or Random Forest. Choosing a winner using this test also limits interpretation of its winning score.

**Identity qualification:** the evaluated NB is not byte-identical to the original SCRUM-12 model. Commit `8aef818` records retraining unchanged SCRUM-15 code under team-pinned scikit-learn 1.8.0, with identical split, folds, grid, best parameters and CV results. The evaluated artifact SHA-256 is `f7ebbf4f2837e88913f5b33f16793990ef4d5733420dc390679e5e20bbf8d006`. The evaluation lock, SCRUM-15 handoff and deployed registry bundle agree on that digest. Attribute final metrics to this release artifact, not to an independent evaluation of the original 1.10.0 file. A separate comparison in compatible environments found identical class counts, Gaussian means/variances and probabilities/classes on all 2,283 approved training records (maximum probability difference 0.0). This supports computational parity on the checked training domain. Do not substitute the original binary into the 1.8.0 registry.

## 13. Data Explorer

The page provides packaged dataset selection, CSV preview, raw/clean dimensions, feature descriptions, missing and duplicate summaries, class distribution, numerical histograms, categorical frequencies and preprocessing explanation. Invalid uploaded rows are excluded from the cleaned preview with the first reason per row. Malformed CSVs fail visibly. Uploads are exploratory and do not replace the official dataset, manifest, selected training dataset or fitted artifacts.

Limits are 2 MiB, 10,000 records and 64 columns; 15 raw predictors and the target are required. IDs are optional for upload, but missing/repeated IDs are flagged if that column is supplied. Uploaded provenance is unverified. The page uses shared validation rather than an independent preprocessing implementation.

## 14. Application integration and validation

Manual input and SCRUM-6 validation agree on required fields, binary values, categories, numerical types, nonnegative distance/time, household size at least one, finite values and subgroup counts. No upper distance/time bounds are defined by the approved contract; adding speculative limits would change it. The deployed runtime imports `prediction_frame`, checks ordered features/classes, verifies model checksums and sklearn version, and computes the derived feature internally.

The integrated registry contains five versioned directory bundles (`model.json` plus `pipeline.joblib`), unlike this older branch's shell-only registry convention. The release source and bundles were inspected in an isolated snapshot; no merge or registry publication was performed in the project. The hosted address is documented by Hamza, but fresh hosted UI verification in this review was blocked by the browser host and native computer-use connection failing. Earlier hosted evidence in SCRUM-18 is owner-recorded evidence, not a newly observed rehearsal. See [validation record](VALIDATION.md) for current local integration results and remaining actions.

## 15. Testing and reproducibility

See [validation record](VALIDATION.md) for exact commands, environments, results and boundaries. The local suite verifies missing/null fields, categories, ranges, nonfinite values, cross-field constraints, targets, training-only fitted statistics, split/fold consistency, save/load parity, navigation and upload isolation. Release tests separately exercise the actual registered pipelines and app.

Keep the original SCRUM-12 environment for its artifact; use the release's pinned requirements for deployment validation. `python -m ml.SCRUM12.naive_bayes --output <new-directory>` remains the documented training command when training is actually required. `run_frozen.py` is optional historical reproduction. Neither command is necessary for this final review. Dataset, manifest and model hashes must remain unchanged.

## 16. Limitations and future work

Synthetic labels, assumed generator weights, historical context, prior holdout exposure, correlated features, approximate Gaussian likelihoods and unverified calibration constrain conclusions. Obtain authorized real observations and define a fresh independent evaluation before operational claims. Future experiments may compare feature subsets or calibration using training-only validation and a new evaluation protocol. Do not retune against the already inspected final test. Complete hosted rehearsal and team integration review before submission.

## 17. Conclusion

M1 supplies a reproducible synthetic-data classification workflow, compatible GaussianNB baseline and isolated Data Explorer. Original CV performance is verified, official final results are available, and release artifact lineage is explicit. The remaining submission checks are listed in the validation record. These deliverables demonstrate engineering and ML methodology, not operational healthcare-access accuracy.
