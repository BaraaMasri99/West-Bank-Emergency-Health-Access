# SCRUM-19 validation and acceptance record

Reviewed 16 December 2026. Branch: `SCRUM-19-m1-validate-ml-inputs-and-finalize-the-data-and`, starting at `b438f94c22bf9aef476135dba91f49a4bc0bea08`. No applicable AGENTS.md was found in the repository or its parent chain. Existing work was preserved. No commit, push, merge, Jira update, dataset regeneration, official model retraining or official final-test rescoring was performed.

## Inspection and provenance

Remote refs were refreshed without integrating them. Git's default Windows schannel backend initially failed with `SEC_E_NO_CREDENTIALS`; a per-command OpenSSL backend fetched successfully without disabling TLS verification. Published SCRUM-17 `ae4dd3ad8d7cc9d122a9ec57c3b4331e30753f2f` contains evaluation code and an outdated pending-status handoff. SCRUM-18 `1866e15f8ec70a633b948d25a619a7f036c34bf4` contains the completed evaluation and deployment registry. Actual artifacts take precedence over that stale prose.

An isolated `git archive` of SCRUM-18 was used for runtime testing. The current project branch was not overwritten. Its shared preprocessing, manifest and handoff metadata match approved SCRUM-6 commit `5b6eafd`. The release adds CSV line-ending normalization to its checksum helper and JSON-safe experiment serialization to the engine; the dataset, ordered training records and CV fold identities still agree. These owner-maintained changes were reviewed, not copied piecemeal into M1.

The release registry's five pipeline checksums match SCRUM-15's handoff and the completed evaluation lock. The selected model is SVM. [release_evidence.json](release_evidence.json) records pinned commits, source checksums, all five result summaries, NB confusion matrix, bootstrap comparisons and artifact parity. It is a read-only evidence extract, not a replacement evaluation artifact.

The original NB (scikit-learn 1.10.0) and release NB (1.8.0 compatibility retrain in `8aef818`) have different file hashes. Comparison in their respective compatible environments on **all 2,283 training rows** found:

- Class counts and predicted classes identical.
- Maximum probability difference: **0.0**.
- Maximum class-mean and variance differences: **0.0**.
- Same CV-fold hash: `c756a7ab2ad039bb07812b26e984b737222dcc398cd9c72d66c1361e8cd95a4e`.

This supports computational equivalence on the checked training domain, not byte identity or an independent final evaluation of the original file. Final metrics remain attributed to the evaluated release artifact.

## Tests executed

Run commands from the relevant repository/snapshot root. `python` below means the compatible interpreter, not the Windows Store alias.

| Scope | Environment | Result |
|---|---|---|
| Existing M1 foundations, engine, NB/Explorer and shell | Python 3.13.5; sklearn 1.10.0; NumPy 2.4.2; pandas 3.0.1; Streamlit 1.68.0 | 27 passed |
| New SCRUM-19 contract and fitted-statistic tests | Same original environment | 5 passed |
| Final combined M1 regression run | Same original environment | 32 passed in 6.745 seconds |
| Focused deployed registry, app, results and SCRUM-6/7 | Python 3.14.3; sklearn 1.8.0; NumPy 2.5.5; pandas 3.1.2; pinned release requirements | 38 passed |
| Complete release application regression suite | Same release environment | 142 passed in 46.211 seconds |

These groups overlap; do not add them as a unique-test total. No tests were skipped in these successful runs. Test fixtures fit small temporary models where existing tests require them; no delivered model was retrained. Final-evaluation unit tests use fixture partitions and temporary locks, not the real held-out partition.

```powershell
# Original M1 branch and original artifact environment
python -m unittest -v tests.ml.test_scrum12 tests.ui.test_app_shell ml.SCRUM6.tests.test_shared_preprocessing ml.SCRUM7.tests.test_cv_engine
python -m unittest -v tests.ml.test_scrum19

# Isolated SCRUM-18 release and its pinned environment
$env:PYTHONPATH = 'src;.'
python -m unittest -v tests.test_scrum18_release tests.runtime.test_model_predictor tests.ui.test_app_shell tests.ui.test_results_page ml.SCRUM6.tests.test_shared_preprocessing ml.SCRUM7.tests.test_cv_engine
python -m unittest discover -s tests -t . -v
```

An initial broad discovery command omitted `-t .`: it reported 66 discovered tests with 16 errors because `tests/ml` shadowed the root `ml` namespace, causing `ModuleNotFoundError` and downstream UI errors. Correcting the invocation resolved all errors without changing code or weakening tests. Do not use `discover -s tests` alone in this repository. Streamlit bare-mode context/cache warnings occurred without failing tests.

## Validation coverage

| Requirement | Evidence and outcome |
|---|---|
| All 15 required fields, types and domains | New tests check each omitted/null field through both public validators; invalid binaries, categories, negatives, fractions, infinity, NaN and extra target rejected |
| Cross-field constraints | Elderly/disability counts above household size rejected; overlapping valid groups accepted |
| Target mapping | 0/1 mapping and invalid-label upload checks; registry class mapping reviewed |
| Split and leakage | Frozen counts/IDs/order and fold hashes checked; training-only scaler center and NB class means/variances verified without fitting |
| Transformation and input compatibility | Shared derived feature, 16 ordered inputs, 23 dense outputs; existing unknown-category/transformer tests pass |
| Serialization and runtime parity | Original reload test; release tests check 4 synthetic profiles for each of 5 models, score tolerance 1e-12, exact classes |
| Manual form | Actual Streamlit AppTest rendering; impossible counts rejected and stale result cleared; corrected input predicts through evaluated runtime |
| Explorer | Packaged selection, raw/clean dimensions, dictionary and missingness, target, chart controls and preprocessing section inspected; upload/error/recovery/navigation tests pass |
| Upload isolation | Original dataset/manifest/model hashes and selected dataset preserved during upload tests; duplicate IDs, missing predictors and invalid targets audited without mutation |
| Registry architecture | Versioned bundles, sklearn/checksum guards and shared `prediction_frame` confirmed in release; no new adapter or registry created |
| Final evaluation | Existing completed reports read and checksummed; no real holdout scoring during SCRUM-19 |
| Hosted UI | **Pending fresh verification:** browser access host unavailable; native fallback failed with an expired computer-use continuation. Prior SCRUM-18 screenshots/claims are owner-recorded evidence only |

## Deliverable audit

| Deliverable | Existing source / new handoff |
|---|---|
| Dictionary and schema | `ml/SCRUM6/data_dictionary.csv`, `prediction_input.schema.json` |
| Provenance and leakage | `ml/SCRUM6/DATASET_DECISION.md`; report sections 2, 3 and 6 |
| EDA and preparation | `ml/SCRUM6/01_EDA.ipynb`, `02_Data_Preprocessing.ipynb`, `outputs/eda/` |
| Frozen contract | `ml/SCRUM6/shared_preprocessing.py`, `outputs/split_manifest.csv`, `handoff_metadata.json` |
| Training engine | `ml/SCRUM7/cv_engine.py` and tests |
| Original NB | `ml/SCRUM12/naive_bayes.py`, `outputs/gaussian_nb_verified/` (pipeline, results, grid, handoff) |
| Official evaluation / runtime | Pinned SCRUM-18 branch; evidence extract with original paths and hashes |
| Explorer | `src/emergency_health_access/ui/explorer_data.py`, `ui/pages/data_explorer.py` |
| English report | [M1_REPORT.md](M1_REPORT.md), all 17 requested sections |
| Presentation-ready content | [PRESENTATION.md](PRESENTATION.md), nine slides with existing charts and measured tables |
| Demo and Q&A | [DEMO_AND_QA.md](DEMO_AND_QA.md), timed script and study order |
| Added regression tests | `tests/ml/test_scrum19.py`, five focused tests |

## Remaining actions and readiness

1. **Hosted rehearsal:** Baraa/Hamza should repeat valid and malformed CSV upload/recovery, impossible-count rejection, corrected prediction and page navigation on the currently deployed release. Record observed model ID and score. No completed human rehearsal is claimed.
2. **Team integration:** SCRUM-19 remains based on the original M1 branch, whereas the deployed release includes later registry/app changes. Review integration into the team's chosen target branch; use the appropriate artifact environment. This task did not merge or replace other members' implementations.
3. **Documentation consistency:** Basel/Hamza should update the stale pending-status text in the SCRUM-17 handoff to reference the completed release evaluation. The local SCRUM-6 `candidate_pending_review` metadata is historical; it was not changed because it belongs to the approved snapshot.
4. **Artifact identity:** Keep original and release hashes distinct in submission. Computational parity is confirmed, but do not claim the original binary itself was evaluated. No additional evaluation is needed for this report.

M1's local implementation, report and presentation materials are ready for review. All executed valid test runs pass. SCRUM-19 is **conditionally ready**, with fresh hosted verification and team integration review outstanding; it should not be represented as fully verified in production yet. Basel's final metrics and Hamza's local integrated application are available, not missing dependencies.

Stage only `ml/SCRUM19/` and `tests/ml/test_scrum19.py` after reviewing them. Do not stage the old `ml/SCRUM12/outputs/gaussian_nb/` directory, isolated snapshots, virtual environments, caches or test scratch files. No existing production files needed changes. Suggested eventual commit: `SCRUM-19 validate M1 contracts and document final data and GaussianNB handoff`.
