# M1 demonstration and professor questions

## Five-minute demonstration

Use the integrated SCRUM-18 release or its hosted app, not the older M1 branch's registry placeholder. Use synthetic fixtures only. Before presenting, check the final validation record and confirm which release is deployed. No human rehearsal is claimed here.

1. **0:00–0:45 — Provenance.** Open Data Explorer. State that 3,278 records are generated and are not PCBS microdata. Select the packaged dataset.
2. **0:45–1:30 — Quality.** Switch Raw/Cleaned; explain 16 rejected records and 3,262 retained rows. Show dictionary, missingness and target counts.
3. **1:30–2:15 — EDA.** Choose distance and locality charts. Explain group denominators, association versus causation, and synthetic-generation effects.
4. **2:15–3:00 — Upload isolation.** Upload a small synthetic CSV with the 15 raw fields and binary target. Show a malformed `wrong,columns` CSV error, then restore the valid file. Explain that uploads cannot overwrite the official split or model.
5. **3:00–4:00 — Input validation.** Navigate to Registry & Prediction. With household size 4, set elderly members to 5 and submit: expect a clear error and no stale result. Set elderly to 1, disabled to 0, and submit valid inputs. State the model identity and score method. SVM score is a margin, not a probability.
6. **4:00–5:00 — Results.** Show GaussianNB CV/test comparison and SVM selection. Explain that fixed thresholds and existing final reports were reused. Close with synthetic and prior-holdout-exposure limitations.

For a deterministic valid profile use `ml.SCRUM6.tests.test_shared_preprocessing.example()`: urban; physician clinic and pharmacy available; other facility flags 0; distance 2.5 km; private car; 10 minutes; closure 0; household 4; elderly 1; disabled 0; insured 1; middle income. Add target 0 only for an Explorer CSV, never to a prediction request. The target is a fixture label, not a measured prediction guarantee.

## Questions and concise answers

**Why is this not PCBS household data?** PCBS metadata motivated variable names and context; household values and targets were generated. There is no original survey-response file in the selected ML data.

**Why not MultinomialNB or BernoulliNB?** Our shared transformer emits signed continuous values. MultinomialNB needs nonnegative data; BernoulliNB binarizes measurements. GaussianNB is compatible, although its assumptions are approximate.

**What is naive?** Features are assumed conditionally independent given the class. Distance/time, one-hot categories and the count/flags violate that assumption to varying degrees.

**What does smoothing do?** It stabilizes variances. `1e-12` was the first among four tied candidates; it did not improve measured CV performance over the default.

**Where is leakage prevented?** Target and audit fields are excluded, IDs freeze the split, the engine checks training identity and folds, and each fold fits its own transformer. Prior exploratory holdout exposure is separately disclosed.

**Why 70/30 rather than 70/15/15?** The approved shared contract is 70/30; five-fold CV inside the 70% training portion handles tuning. The 30% is reserved for the owner's final evaluation.

**Why can test performance exceed CV?** Sampling variation and different fitted training sizes can produce this. NB differences are within one recorded CV SD; that is descriptive, not proof of generalization.

**Which file was evaluated?** The 1.8.0 SCRUM-15 compatibility retrain with digest starting `f7ebbf4f2837`; the original SCRUM-12 file starts `c6509743fe97`. We verified the release handoff/lock/registry chain, not byte identity between the two.

**Why choose SVM if the difference is small?** It ranked first under the predefined F1 rule. The bootstrap interval for its lead over NB includes zero, so we do not claim a decisive difference.

**Can the model accept missing values?** The public request requires all fields and rejects null/unknown inputs. The internal transformer still has imputation/unknown-category fallbacks; these are not permission to bypass validation.

**Should elderly plus disabled be at most household size?** No, those groups can overlap. Each count must independently be at most household size.

**Is 87% closure difficulty complementary to 42% without closure?** No. Each rate is conditional on a different group; only difficulty and no-difficulty rates within the same group complement each other.

**Can uploaded data retrain the model?** No. Explorer uploads remain previews and never replace the official training CSV, frozen manifest or artifacts.

**Can this predict real emergency access?** The current evidence does not support that claim. Real observations, current GIS context, independent evaluation and calibration would be required.

## Study order

1. SCRUM-6 dictionary, dataset decision and EDA notebook.
2. `shared_preprocessing.py`: validation, derived feature, preprocessing and frozen split.
3. SCRUM-7 `cv_engine.py`: training identity, folds and tuning.
4. SCRUM-12 `naive_bayes.py`, handoff, grid and results.
5. SCRUM-19 report sections 9–12: theory, metrics and artifact identity.
6. Explorer helper/page, focused tests and deployed `RegistryPredictor`.
7. Rehearse the demo and explain every limitation without reading the slides.
