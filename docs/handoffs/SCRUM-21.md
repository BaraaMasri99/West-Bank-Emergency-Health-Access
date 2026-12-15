# SCRUM-21 · GIS Assistant integration and verification

[SCRUM-21 acceptance criteria](https://baraamasri99.atlassian.net/browse/SCRUM-21)

The shared GIS Assistant runs all five scenarios locally. The automated browserless Streamlit rehearsal exercised the five workflows in one session, and a live in-process MCP client exercised their data contracts. Scenario 2 uses the SVM selected by the completed SCRUM-17 evaluation. The GIS screen and MCP wrappers use the same packaged registry bundle.

## Scenario 1 and interface architecture

The GIS Assistant keeps the existing GIS and Machine Learning navigation. In GIS mode, one request form accepts a locality, coordinates, a point picked from the map, or a scenario request in English or Arabic. It also exposes direct controls for coverage, closure, risk and ranking. The result panel shares a PyDeck map with layer toggles, a legend, source metadata and a dated evidence panel.

The nearest-facility flow resolves the origin by stable `place_id`, unambiguous Arabic or English locality name, or EPSG:4326 coordinates. It selects a reachable emergency-indicated facility using the directed network, honoring the facility filter. The route panel shows the map line, kilometres, estimated minutes, facility verification and model assumptions. A distinct alternate to the same facility appears when available. Duplicate names require a stable ID, invalid coordinates are rejected, and an unavailable alternate leaves the main route visible.

Both the dashboard and the MCP wrappers call the domain modules in-process. Route tool names and explicit-destination signatures follow SCRUM-10. Snapshot coverage and hypothetical closure comparisons use separate tool names, `get_coverage_baseline` and `get_road_closure_comparison`. SCRUM-16 supplies risk, ranking and document-retrieval tools through the shared server and error envelope. Catalogue IDs and `place_id` values connect structured results, rows and geometry. Outputs use WGS84 longitude/latitude, and the routing network uses EPSG:32636 metres with estimated travel times in minutes.

## Integrated scenario checks

| Scenario | Interface and evidence | Verified behavior |
| --- | --- | --- |
| 1. Nearest facility | Route and alternate overlays, endpoints, facility class, evidence and dated provenance | Nablus hospital filtering, distinct alternate, invalid or duplicate places, missing coordinates, directed disconnection and no alternative. |
| 2. Historical access risk | Prediction and training-reference contributions, community or governorate aggregation and historical PCBS citations | All 15 contributions render. GIS, MCP, and the fitted SVM agree on model ID, class, decision score and threshold. Class shares are available for community aggregates. Small groups suppress their risk values and household locations are never mapped. |
| 3. Coverage gaps | 10/20/30-minute toggles, community statuses and optional reachable-road overlays | 455/613/640 communities within thresholds. All 850 table and map IDs agree. The loader respects exact upstream flags at rounded boundaries. The map distinguishes unreachable and unassessed communities. |
| 4. Road-closure comparison | Hypothetical closed segment, Urif baseline and detour, affected community table and optional before/after service areas | Three communities had longer modelled trips. The 10-minute count fell from 455 to 454. Urif went from 9.4337 to 10.1075 minutes with the same facility. Affected-only and all-community map/table IDs agree. |
| 5. Candidate ranking | Indicative ranks, excluded candidates with reasons, planning and road-network evidence | At the default 30-minute cutoff, the reviewed baseline yields 36 ranked and 14 excluded points. The leading zone is VCZ_015. All 50 map IDs match table rows. The existing backend tests cover alternate cutoffs, unsupported criteria, exclusions and supplied community risk. |

Road-closure line layers at 10/20/30 minutes contain 14,547/18,494/19,151 features after the closure. Their baseline layers contain 14,550/18,495/19,152. The packaged gzip files decompress to the exact SCRUM-20 GeoJSON blobs. The closure adapter checks rows against the same reviewed baseline used by Scenario 3. Candidate ranking reads that baseline from `data/processed/scenario_3`.

Evidence retrieval runs independently of the model result. The evidence panel shows the extracted answer, source title, organization, date or date note, and links. Evidence insufficiency produces its own status, and synthetic source layers stay outside the evidence index. Travel times and closures are modelled, and candidate rankings are indicative.

## Demo rehearsal

Run from the repository root.

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = 'src;.'
$env:PYTHONUTF8 = '1'
python -m streamlit run app.py
```

1. Open **GIS**. Submit `Nearest hospital from Nablus`, check route geometry and facility type, and toggle route layers.
2. Select **Analyze access risk** with blank risk inputs to score the packaged synthetic example using the evaluated SVM. Check the decision score, contributions and historical evidence. For community aggregation, enter a JSON array of objects with `community_id` and `features`. Use the fifteen raw fields from the [prediction schema](../../schemas/prediction_request.schema.json). The default community suppression threshold is five records.
3. Select **Show coverage gaps**, switch all three thresholds, and reveal **Show reachable road segments**.
4. Select **Compare road closure** and switch between affected-only and all communities. Display both service areas at ten minutes and compare Urif's baseline and detour. The published simulation is VCL_0018.
5. Select **Rank candidate centres**. Compare the table to the map and inspect an excluded candidate. Enable **Use the last community risk aggregate for ranking** after a community aggregation to add access risk to the ranking (SCRUM-23: it uses the share of records predicted to have difficulty, so the default SVM works). With the option off, ranking uses coverage, travel time and planning.
6. Review **Cited documents** and try an unrelated evidence query to see the insufficiency response.

The following command rehearses all five scenarios through the Streamlit test harness and checks the MCP calls and the pinned closure inputs.

```powershell
python -B -m unittest tests.gis.test_five_scenario_integration -v
python -B -m unittest discover -s tests -t . -v
```

The application regression suite passed **137 tests**, and the SCRUM-6/7/15 dependency suites passed **23 tests** on Python 3.14.3, Streamlit 1.68.0 and scikit-learn 1.8.0. The Streamlit rehearsal verified the generated map data, controls and results. The in-process MCP rehearsal independently matched the evaluated model and verified all five tools and typed errors. The app also fails visibly when the configured evaluated bundle is missing.

## Changed files

| File or directory | Change |
| --- | --- |
| `src/emergency_health_access/ui/pages/gis_assistant.py` | Wired the five scenario flows to the shared map, option controls, result panels, and evidence panel. |
| `src/emergency_health_access/ui/pages/gis_results.py` | Added risk, closure and ranking renderers, upstream adapters and cited documents. |
| `src/emergency_health_access/gis/access_risk.py` | Selected the evaluated GIS registry bundle by default and checked registry provenance. |
| `src/emergency_health_access/runtime/member_tools.py` | Documented the evaluated default and decision-score response in the risk MCP tool. |
| `src/emergency_health_access/ui/pages/results_explainability.py` | Rendered the selected SVM report and its permutation importance without assuming tree gain importance. |
| `data/processed/scenario_2/evaluated_model.json` and `artifacts/models/svm-scrum17-5a67d4878bf4/` | Selected GIS model, final-evaluation provenance, registry metadata and exact fitted pipeline bytes. |
| `artifacts/evaluation/` and `.gitattributes` | Five aggregate evaluation reports, comparison, single-run lock and consistent line endings for verified hashes. |
| `tests/gis/test_access_risk.py` and `tests/runtime/test_member_tools.py` | Kept explicit fixture coverage while the full integration tests exercise the evaluated default. |
| [GIS demo slides](SCRUM-21-GIS-Demo.pptx) | Updated routing, coverage, detour, ranking and evaluated risk demo slides. |
| `src/emergency_health_access/gis/closure.py` | Added the pinned baseline/closure consistency checks and service-area reader. |
| `src/emergency_health_access/runtime/mcp_server.py` | Added coverage and closure snapshot MCP tools and kept the SCRUM-10 route signatures. |
| `schemas/mcp_error.schema.json` | Added the typed error for unsupported closure IDs. |
| `data/processed/scenario_3/service_area_{10,20,30}_min.geojson.gz` | Exact reviewed baseline network layers compressed for the repo. |
| `data/processed/scenario_4/closure_summary.json` and `closure_community_comparison.csv` | Reviewed closure statistics and the matching community comparisons. |
| `data/processed/scenario_4/selected_closed_segment.geojson`, `baseline_example_route.geojson` and `detour_example_route.geojson` | Reviewed map geometry for the simulated segment and Urif example. |
| `data/processed/scenario_4/closure_service_area_{10,20,30}_min.geojson.gz` | Exact reviewed after-closure network layers compressed for the repo. |
| `tests/gis/test_five_scenario_integration.py` | Added the five-scenario dashboard and MCP rehearsal, precise closure counts, invalid input cases and service area checks. |
| `docs/handoffs/SCRUM-21.md` | Records the architecture, results, rehearsal, affected files and final validation dependency. |

Scenario 3's earlier changes are documented in [SCRUM-21-Scenario-3.md](SCRUM-21-Scenario-3.md). Scenario 1 uses [SCRUM-10](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/accdf51012177b821beb34ed40ba84d466e3dfb8). Coverage and closure inputs come from [SCRUM-20](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/6df86169636f34ff79b7689bdf45c0eca047cf99). This branch integrates [SCRUM-16](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/79daec4145eb983c5eed2d45bd0804b0fcbb4fb3) with its recorded ranking, risk, catalogue, RAG and model registry prerequisites. Its commit lists the upstream files separately from this handoff's integration changes.

## Evaluated model handoff

Integrated the [SCRUM-17 evaluation code](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/ae4dd3ad8d7cc9d122a9ec57c3b4331e30753f2f) and the [SCRUM-15 scikit-learn 1.8.0 exports](https://github.com/BaraaMasri99/West-Bank-Emergency-Health-Access/commit/8aef8183b84d0aed786efd2e00833cb2318f209d). The preflight checked the dataset and split hashes, every pipeline hash, feature ordering and fixed thresholds before the single protocol run on 979 rows. The completed lock and five schema-validated reports accompany the [comparison](../../artifacts/evaluation/final_comparison.json).

The SVM ranked first under the prescribed rule with **F1 0.7777**, **ROC AUC 0.8733** and a **0.0 decision threshold**. Its F1 lead over XGBoost was 0.0048 and the paired bootstrap interval included zero. The data are synthetic and earlier project analysis had already seen the split, so this result does not establish independent or field accuracy. The source-verified SVM is the default for GIS, and `EHA_RISK_MODEL_ID` can explicitly select another compatible registry model. `EHA_RISK_MODEL_ID=fixture` is available for historical demo or test use.

Scope covers the completed GIS verification and local rehearsal for SCRUM-21. Application deployment, registry publication for the other four models, and their Jira workflows remain on their own tickets.
