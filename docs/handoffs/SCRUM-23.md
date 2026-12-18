# SCRUM-23 — Connect the evaluated runtime and verify the G3 backend

[SCRUM-23 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-23) · Owner: Basel · Reviewers: Hamza, Mohammad

The G3 backend (Scenario 2 risk, Scenario 5 ranking, MCP tools and RAG) now runs on the evaluated SCRUM-17 model, registered by Hamza in SCRUM-18. This branch is based on `SCRUM-18-deploy-integrated-ml-gis-and-verify-predictions` (`57d7cfa`). Everything uses scikit-learn 1.8.0.

## Status

| Acceptance criterion | Status |
|---|---|
| Integrate the saved-model runtime through MCP after the ML handoff; check parity, source and date fields, registration, errors and logging | **Done.** The default model is `svm-scrum17-5a67d4878bf4`. All 11 runtime checks pass, with a score difference of 0 between the tool, `RegistryPredictor` and the saved pipeline. The other four evaluated models also pass. |
| Test failure cases and check that explanations avoid unsupported live or planning claims | **Done.** 21 integration tests (below). |
| Report sections, slides, demo rehearsal | Report section: `docs/report/G3_risk_ranking_mcp_rag.md`. Slides: `SCRUM-23-Risk-Ranking-MCP-RAG.pptx`. Demo input: `SCRUM-23-demo-records.json`, paste it into **Risk inputs**. The demo steps ran without errors in the Streamlit test harness. **Open:** Basel's live rehearsal. |
| Hand off the integrated backend to Hamza by 17 Dec | **Ready** on branch `SCRUM-23-g3-connect-runtime-and-verify-gis-backend`. Needs Hamza's review. |

Repeat the runtime check from the repository root. The saved result is `artifacts/evaluation/runtime_check.json`.

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m emergency_health_access.gis.runtime_check --model-id svm-scrum17-5a67d4878bf4 --output artifacts/evaluation/runtime_check.json
```

## Access risk in the ranking

The SVM returns a decision score, not a probability, so the mean probability that ranking used before is empty. Basel decided on 15 December to use the **share of records predicted to have access difficulty** instead. It works with every model, and Scenarios 2 and 5 use the same one.

This changes what the risk criterion means, so **Hamza and Mohammad should review it**. The share describes the supplied records, not the whole community, and a small group gives a coarse value.

## Changes

- **`gis/access_risk.py`:** a missing model file, a checksum mismatch or a scikit-learn version mismatch now returns `MODEL_UNAVAILABLE`. Before, these surfaced as `PREDICTION_FAILED`. The model block now includes `trained_at`, `trained_at_note` and `sklearn_version`, added as optional fields in `schemas/access_risk_result.schema.json`. The note matters because the registry's `trained_at` for the SCRUM-17 models is the evaluation time, not the fitting time. These checks sit alongside Hamza's check that the default model matches the completed evaluation.
- **`gis/runtime_check.py`:** new. Checks parity, registry metadata, provenance fields and explanations for one registered model. Scores must agree within 1e-12, the SCRUM-18 tolerance: Random Forest averages its trees across threads, so identical calls differ by up to 2e-16.
- **`gis/candidate_ranking.py`:** community risk from Scenario 2 is now the predicted share (above).
- **`ui/pages/gis_assistant.py` and its SCRUM-21 test (Hamza's files):** the GIS page refused SVM risk for ranking. It now accepts it, and the test checks that the risk reaches the ranking.
- **`ui/pages/results_explainability.py` (Basel's SCRUM-13/17 page):** the page did not recognise the registered SCRUM-17 model IDs. It said the comparison was incomplete and provisional, and showed confusion matrices only for the SVM. It now recognises all five and shows each model's final-test report. A test covers the real registry.
- **`rag/engine.py`:** results include `answer_sources`, the distinct documents the answer quotes with their dates, added as an optional field in `schemas/document_retrieval_result.schema.json`. If the answer quotes documents with different dates, a warning says to check which is current and not to combine them. The engine does not detect contradictions in content.
- **`tests/integration/test_g3_backend.py`:** new, 21 tests:
  - candidates in a settlement land-cover area or unreachable on the road graph are excluded with reasons;
  - missing planning layer, routing failure, and missing or corrupt coverage data return structured, logged errors;
  - invalid parameters each return their error code with a distinct trace ID;
  - aggregated risk from the default SVM feeds the candidate ranking within one session, and evidence stays separate;
  - all five registered models pass the runtime check;
  - a claims scan finds no unsupported live, approval or causal wording, and the required disclaimers are present;
  - empty and differently dated RAG evidence;
  - deleted, altered and version-mismatched models;
  - the runtime check itself.

Full suite: 164 tests pass in a clean checkout. `tests/test_scrum18_release.py` fails if `artifacts/models/` also holds older local models, because it expects exactly the five evaluated ones.

## Findings for teammates

1. **Wrong argument types have no project error envelope (MCP core). Fixed on 17 December 2026.** If a caller sent `features` as a string, the MCP library rejected it before the tool ran, with no error code or trace ID. `mcp_server.create_server` now returns `INVALID_ARGUMENTS` in the standard error envelope, with a trace ID and a log line, for every registered tool. Tools themselves are unchanged. The message names the fields and reasons, not the rejected values. Test: `tests/runtime/test_mcp_contracts.py`.
2. **Model reloaded on every call (Hamza, `RegistryPredictor`).** The pipeline is read and unpickled on each prediction: about 39 ms per record with the SVM. An aggregate of the maximum 2,000 records would take well over a minute, and one explanation makes 16 predictions. Caching loaded pipelines by checksum in the runtime would fix this for every caller.
3. **Ranking weights (reviewers).** One newly covered community of 1,464 people outranks large time savings, because each criterion is scaled to the best candidate. This still needs a reviewer decision.
