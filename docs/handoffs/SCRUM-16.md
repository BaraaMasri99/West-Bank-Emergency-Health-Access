# SCRUM-16: Health-access risk, candidate-centre ranking and document retrieval

[SCRUM-16 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-16) · Owner: Basel · Reviewers: Hamza, Mohammad

This task adds Scenario 2 (health-access risk), Scenario 5 (candidate emergency-centre ranking) and the document-retrieval (RAG) engine. All three are exposed as MCP tools on the shared server.

## Run and test

From the repository root, with the project `.venv` (Python 3.14, `requirements.txt`):

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
.\.venv\Scripts\python.exe -m emergency_health_access.runtime.mcp_server
```

## Dependencies used

| Handoff | Owner | Status on 2026-12-13 | How SCRUM-16 uses it |
|---|---|---|---|
| SCRUM-5 | Basel | Merged | MCP envelopes, error codes, JSON logs and the source catalogue. |
| SCRUM-14 | Hamza | Jira Done, not merged; included through the SCRUM-13 branch | `RegistryPredictor`, `load_registry` and the prediction request/response schemas. |
| SCRUM-13 | Basel | In Review | The tuned XGBoost model and its out-of-fold permutation importance. |
| SCRUM-10 | Hamza | Jira Done, not merged; merged into this branch | The road graph, node coordinates and WGS84 → EPSG:32636 projection. |
| SCRUM-11 | Mohammad | In Progress, not merged | Community coverage gaps, read from a recorded snapshot (see below). |
| SCRUM-17 | Basel | To Do | The evaluated model. Until then Scenario 2 serves prediction fixtures. |

**SCRUM-11 snapshot.** `data/handoffs/scrum11/` holds `community_coverage.csv`, `uncovered_communities_ranked.csv` and `coverage_summary.json`, copied from Mohammad's branch at commit `d1296f3`. `PROVENANCE.json` records the source path and SHA-256 of each file. Once SCRUM-11 is merged, the ranking reads `data/processed/scenario_3/community_coverage.csv` instead and reports `coverage_source.origin = "merged"`. The snapshot can then be deleted. SCRUM-10 and SCRUM-11 use identical graph files (`road_graph_edges.csv` and `road_graph_nodes.csv` have the same git blob) and the same `route_demo.load_graph`, so node IDs agree.

## Scenario 2: health-access risk

Module: `src/emergency_health_access/gis/access_risk.py`.

- **Validation.** Inputs are checked against `schemas/prediction_request.schema.json` and the SCRUM-6 rules (finite values; elderly and disabled members ≤ household size). The schema is not redefined here.
- **Prediction.** The tool returns the predicted class and label, the probability of `Access Difficulty`, and the threshold and model provenance. Model resolution order:
  1. an explicit `model_id`;
  2. the `EHA_RISK_MODEL_ID` environment variable;
  3. prediction fixtures.

  The first two load the model through `RegistryPredictor`.
- **Fixtures.** `data/processed/scenario_2/prediction_fixtures.json` holds scores recorded from `xgboost-20261212T144309Z-b0b72e6f` for four example households and their explanation variants (38 records). Inputs that are not in the fixtures return `MODEL_UNAVAILABLE` rather than an invented score. Rebuild the fixtures with `python -m emergency_health_access.gis.access_risk fixtures --model-id <id>`.
- **Explanation.** Each of the 15 inputs is replaced in turn by its training-split reference value, with the other inputs held fixed, and the score change is reported. Reference values are the median for numeric fields and the mode otherwise. They come from the frozen 70% training split only (`feature_reference.json`, 2,283 rows); the test split is not used. The model's stored global permutation importance is added when present. These are associations, not causes.
- **Aggregation.** Records are linked to communities through the caller's `community_id` (a catalogue `place_id` or PCBS community code). Aggregates are by community (points at the community centroid) or by governorate (a table only, because no governorate boundary layer is packaged). Groups below `min_group_size` (default 5, minimum 3) are suppressed. Records without a community are counted but never placed. **Households are never mapped.**
- **Historical context.** Every result names PCBS AHSS 2003 (field period 2003-11-15 to 2004-01-07) as historical context. It also states that the model was trained on synthetic PCBS-compatible records.

With the tuned XGBoost, a camp household with 35 minutes of estimated travel scores 0.906. Travel time contributes +0.52 of that against its 9.2-minute reference, in line with SCRUM-13's permutation ranking.

## Scenario 5: candidate-centre ranking

Module: `src/emergency_health_access/gis/candidate_ranking.py`.

| Criterion | Measure | Default weight |
|---|---|---|
| Additional population | Known 2017 residents of communities that were beyond the threshold (or unreachable) and come within it | 0.40 |
| Time reduction | Σ (baseline − candidate minutes) × 2017 population, over communities whose time improves | 0.25 |
| Risk benefit | Σ community risk × population for newly covered communities; only when `community_risk` is supplied | 0.20 |
| Planning | 1.0 if suitable, 0.5 if caution | 0.15 |

- Each criterion is divided by the best evaluated candidate's value. The score is the weighted sum. Weights can be overridden and are always rescaled to sum to 1. With no risk input, the risk weight becomes 0 and a warning says so.
- **Road connection.** A candidate needs a graph node within 500 m (the SCRUM-10 limit) and must be reachable from at least one assessed community. Times are computed from community to candidate, the same direction SCRUM-11 uses, with a 120-minute search cutoff. Times are modelled estimates, not live times.
- **Planning screen.** The candidate point is checked against the GeoMOLG layers:
  - Excluded: inside a natural reserve, or land cover is military camp, settlement ("Colonies"), water, sea, dump site, saline land or salt marsh.
  - Caution: Area C or H2, no Areas A/B/C polygon, a proposed natural-reserve amendment, or difficult land cover.
  - Informational only: inside a guiding-plan boundary, or a proposed health facility within 2 km.

  This is a screening aid, not a legal or permit determination.
- **Output.** Ranked candidates with benefits, score components and plain-language explanations, plus the excluded candidates with reasons, a WGS84 point layer and the units. Every result is marked `indicative`.
- `community_risk_from_aggregate()` turns a Scenario 2 community aggregate into `community_risk` input.

**Current result** (default synthetic zones, 30 minutes, no risk input; weights rescale to 0.50 / 0.3125 / 0 / 0.1875):

| Rank | Candidate | Score | Added population (communities) | Resident-minutes saved | Areas A/B/C / screen |
|---|---|---|---|---|---|
| 1 | VCZ_015 Umm ad Daraj (Hebron) | 0.594 | 1,464 (1) | 0 | Area C / caution |
| 2 | VCZ_020 As Samu' (Hebron) | 0.500 | 0 (0) | 338,816 | Area A / suitable |
| 3 | VCZ_006 Qaffin (Tulkarm) | 0.451 | 0 (0) | 285,768 | Area B / suitable |
| 4 | VCZ_026 Ya'bad (Jenin) | 0.447 | 0 (0) | 281,293 | Area B / suitable |
| 5 | VCZ_045 Surif (Hebron) | 0.423 | 0 (0) | 255,848 | Area B / suitable |

Of the 50 zones, 36 are ranked: 26 suitable and 10 caution. The other 14 have no road node within 500 m. Only 5 candidates bring any community within 30 minutes. Most SCRUM-11 gaps are communities that are unreachable on the graph, not communities just beyond 30 minutes. Because each criterion is scaled to the best candidate, one newly covered community of 1,464 people outranks large time savings. Reviewers should decide whether that balance is acceptable or whether the weights should change. 689 communities are assessed; 161 that SCRUM-11 could not snap are excluded and reported.

## Document retrieval (RAG)

Module: `src/emergency_health_access/rag/engine.py`.

- **Ingestion.** The index holds 11 documents (73 passages):
  - PCBS AHSS 2003 study metadata: an identification passage and 17 labelled sections.
  - The PCBS variable list: 99 variables in groups of 10.
  - Every RAG-eligible catalogue record (summary, limitations, warning) with its source date, or the stated reason the date is unknown.

  Synthetic datasets are never indexed.
- **Official documents.** `.txt` or `.md` files in `data/raw/moh_reference/` are indexed only with a `<name>.metadata.json` sidecar holding `title`, `organization`, `publication_date` and `source_url`. Incomplete files are skipped and reported. None are packaged yet: the MoH download returned HTTP 503 (see `docs/architecture/MCP_GIS_Core.md`).
- **Retrieval.** BM25 ranking over 120-word chunks with a 25-word overlap.
- **Grounding.** Answers are extractive: each sentence is copied from a passage and carries a `[n]` citation with title, organization and date. The status is `supported`, `partial` or `insufficient_evidence`. When the evidence is insufficient, the tool returns no answer. Retrieved evidence is returned apart from computed GIS or model results.

## MCP tools

Registered by `src/emergency_health_access/runtime/member_tools.py` through one call at the end of `create_server()`, alongside the SCRUM-5 and SCRUM-10 tools.

| Tool | Data schema |
|---|---|
| `predict_health_access_risk` | `schemas/access_risk_result.schema.json` |
| `explain_risk_prediction` | `schemas/access_risk_result.schema.json` |
| `aggregate_health_access_risk` | `schemas/access_risk_result.schema.json` |
| `rank_candidate_centers` | `schemas/candidate_ranking_result.schema.json` |
| `retrieve_official_documents` | `schemas/document_retrieval_result.schema.json` |

New error codes were added to `schemas/mcp_error.schema.json`: `INVALID_FEATURES`, `MODEL_UNAVAILABLE`, `PREDICTION_FAILED`, `COMMUNITY_NOT_FOUND`, `INVALID_AGGREGATION`, `INVALID_RECORDS`, `COVERAGE_UNAVAILABLE`, `INVALID_CANDIDATE`, `INVALID_THRESHOLD`, `INVALID_WEIGHTS`, `INVALID_RISK` and `SCENARIO_UNAVAILABLE`.

## Tests

| Module | Tests | Covers |
|---|---|---|
| `tests/gis/test_access_risk.py` | 14 | Validation, fixture and registry modes, explanation arithmetic, suppression, reference reproducibility |
| `tests/gis/test_candidate_ranking.py` | 16 | Geometry, ordering, an independent recount of benefits, risk input, planning screens, exclusions, input errors, merged-over-snapshot preference |
| `tests/rag/test_rag_engine.py` | 10 | Chunking, index contents, extractive citations, insufficiency, sidecar rules |
| `tests/runtime/test_member_tools.py` | 3 | Live MCP calls validated against the success, error, log and data schemas |

The full suite (107 tests) passes.

## Open items

1. **SCRUM-11 merge.** Delete `data/handoffs/scrum11/` after Mohammad merges his outputs to `data/processed/scenario_3/`.
2. **Tool name clash.** SCRUM-10 and SCRUM-11 both define `calculate_emergency_route` and `calculate_alternative_route`. Hamza and Mohammad need to agree on one implementation before SCRUM-11 merges.
3. **SCRUM-17.** After the final evaluation, set `EHA_RISK_MODEL_ID` (or pass `model_id`) to the selected model and regenerate the fixtures from it.
4. **MoH documents.** Add the documents, with sidecar metadata, when the team retrieves them manually.
