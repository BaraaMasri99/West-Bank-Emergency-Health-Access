# SCRUM-30 · GIS requirements and source readiness

Audit date: 2026-12-15 (Asia/Hebron). Baseline: `1866e15`, the published SCRUM-18 branch. This is the GIS scope/source record for [SCRUM-30][30] and a handoff for [SCRUM-29][29]. It records observed coverage before instructor and reviewer decisions.

## Reference versions and decisions

- **A.** [Palestine GIS MCP RAG PCBS Project][ref-a], Git blob `4935cfa5fca4ac4ac49a87eb73edbf3c6e98d38c`. Question IDs A01–A26 follow the source numbering. A-R and A-T cover its requirements and acceptance testing. A-D covers its deliverables.
- **B.** [Integrated GIS Planning Questions][ref-b], Git blob `e74696d490360432bb39dc73f3a8752513a6dc1a`. B01–B06 follow the source numbering. B-T and B-R cover its demonstration and reporting rules.
- Both DOCX files were read at commit `6df86169636f34ff79b7689bdf45c0eca047cf99`. The Jira emergency-health baseline is [SCRUM-1][1]. These two references include municipal planning and school examples, so approval is needed on whether the five emergency-health scenarios replace those examples or are delivered alongside a municipal pilot. The instructor assignment or grading rubric remains unconfirmed.
- **Observed health baseline.** West Bank community coverage, with example routing in Nablus and reviewed hypothetical closure in Urif. The packaged boundaries are 2017 community census polygons. A municipal pilot and drawn boundary have no approval on record. Ramallah is a documented candidate. Its service query and reuse readiness are unresolved.
- Hamza prepares the scope decision and UI handoff. Mohammad reviews geometry, CRS, crosswalks and spatial references. Basel reviews statistical geography, RAG evidence and MCP contracts. The instructor confirms scope and exclusions. No confirmation from any of them is recorded by this audit.

**Status key.** **Covered** means the stated capability has implementation evidence on the audited build. **Partial** means the cited evidence covers only the indicated portion. **Conditional** means an extension needs scope approval and the listed data. **Open** means the decision or delivery evidence is pending. Use **Approved extension** or **Approved out of scope** only after recording the confirmer, date, rationale and evidence in this matrix.

## Five emergency-health scenarios on the audited baseline

| Scenario | Observed capability | Evidence and release check |
| --- | --- | --- |
| 1. Nearest appropriate facility | Filtered directed-road routing, estimates and alternate route when available. | [Routing and map handoff](SCRUM-10.md) · [Routing tests](../../tests/gis/test_routing.py). Preserve facility verification and road assumptions. |
| 2. Historical access risk | Same saved SVM as the ML registry, decision score, feature contributions, community aggregate geometry and suppression. | [GIS integration](SCRUM-21.md) · [End-to-end tests](../../tests/gis/test_five_scenario_integration.py). [SCRUM-23][23] owns hosted probability and ranking parity with a registered probability model. |
| 3. Coverage gaps | 10/20/30-minute baseline, 850 community records and matching map/table counts. | [Scenario 3 evidence](SCRUM-21-Scenario-3.md) · [Coverage tests](../../tests/gis/test_coverage.py). |
| 4. Hypothetical closure | Reviewed VCL_0018 comparison and service-area layers for 10/20/30 minutes. | [Closure implementation](../../src/emergency_health_access/gis/closure.py) · [End-to-end tests](../../tests/gis/test_five_scenario_integration.py). User-selected closure recalculation is open pending scope. |
| 5. Candidate-centre ranking | Indicative coverage/travel/planning score and exclusions. Optional community probabilities need [SCRUM-23][23] release evidence. | [Ranking handoff](SCRUM-16.md) · [Ranking tests](../../tests/gis/test_candidate_ranking.py). Planning flags are screening evidence. |

## Requirements matrix

The links in the evidence column identify implemented prerequisites or the closest contrast in behavior. A follow-up ticket identifies ownership if the requirement is accepted. QGIS and PCBS reference comparisons for added tools belong to [SCRUM-31][31], [SCRUM-32][32] and hosted acceptance [SCRUM-27][27].

### A · Questions 1–26

| ID | Required behavior or output | Status and evidence | Follow-up or prerequisite |
| --- | --- | --- | --- |
| A01 | Identify the planned designation and source at a selected point. | **Conditional.** [GIS map](../../src/emergency_health_access/ui/pages/gis_assistant.py) supports locality selection. [Planning screening](SCRUM-16.md) uses different layers. | [31] Point-in-polygon against queryable versioned master-plan land use. |
| A02 | Clip and map residential/commercial designations inside a drawn study area. | **Conditional.** [Existing map](../../src/emergency_health_access/ui/pages/gis_assistant.py) renders scenario overlays. | [28] Drawn AOI and [31] category filter/clip with confirmed plan. |
| A03 | Area and percent of the whole site by designation, including uncovered land. | **Conditional.** [Coverage baseline](SCRUM-21-Scenario-3.md) reports community access, a different denominator. | [31] Metric intersection, m² or dunams, uncovered area and whole-AOI denominator. |
| A04 | Split a site by designation and show geometry, area and share. | **Conditional.** [Candidate ranking](SCRUM-16.md) screens sites, with plan overlays unresolved. | [31] Approved master-plan polygons and AOI. |
| A05 | Top three designated green-space polygons by clipped area. | **Conditional.** [Source catalogue](../../data/catalogues/mcp_sources.json) lacks approved zoning polygons for the pilot. | [31] Verify green-space categories and rank clipped polygons. |
| A06 | Beit Iba parcel 120/block 5 designation and overlap shares. | **Conditional.** No parcel/block layer in the audited [source catalogue](../../data/catalogues/mcp_sources.json). | [31] Authorized cadastral layer, locality/block/parcel keys and plan. |
| A07 | Measure mapped overlap with a planned corridor or intersect a centreline. | **Conditional.** [Current routing graph](SCRUM-10.md) models an existing road network. | [31] Approved planned-road layer and documented output units. |
| A08 | Name/map schools within a 500 m straight-line buffer with distances. | **Conditional.** [Catalogue](../../data/catalogues/mcp_sources.json) has health facilities, no approved school extract. | [31] Dated OSM schools and deduplication. |
| A09 | Find nearest mapped clinic/hospital by straight-line distance. | **Partial.** [Routing](SCRUM-10.md) finds a reachable facility by network cost and returns location/type. | [31] Add explicit straight-line mode and clinic/hospital scope if required. |
| A10 | Count and map parks/playgrounds inside a drawn area. | **Conditional.** No parks/playgrounds extract in the [catalogue](../../data/catalogues/mcp_sources.json). | [31] Approved OSM features, AOI, count and map. |
| A11 | Road length by class inside a drawn area. | **Partial.** [OSM-derived roads](../../data/catalogues/mcp_sources.json) carry class. [Routing](SCRUM-10.md) computes route length. | [31] AOI clipping and class totals in km. |
| A12 | Building-footprint area after clipping and merging overlaps. | **Conditional.** Building footprints absent from the [catalogue](../../data/catalogues/mcp_sources.json). | [31] Dated footprints, intersection, dissolve and metric area. |
| A13 | Shortest walk to a school using walkable roads and access restrictions. | **Conditional.** [Current graph](SCRUM-10.md) estimates emergency-road routes. The brief names walking as an extension. | [31] Schools, pedestrian network and reviewed speed/access rules. |
| A14 | Map buildings within a 100 m buffer of a selected road. | **Conditional.** [Roads packaged](../../data/catalogues/mcp_sources.json). Footprints and buffer workflow absent. | [31] Provide accepted road selection, metric buffer and intersecting footprints. |
| A15 | Planned residential areas beyond 500 m from schools, including schools across AOI edge. | **Conditional.** [Health coverage](SCRUM-21-Scenario-3.md) uses road travel time to centres. | [31] School buffers, plan categories and boundary-edge fixtures. |
| A16 | Building area by planned land-use category. | **Conditional.** No required zoning and footprints pair in the [catalogue](../../data/catalogues/mcp_sources.json). | [31] Dissolve and intersect verified layers with common metric CRS. |
| A17 | Rank neighbourhoods by planned residential land outside school buffers. | **Conditional.** [Community boundaries](../../data/catalogues/mcp_sources.json) use a different geography. | [31] Verified neighbourhoods, school buffers, plan and stable join. |
| A18 | Explain Residential B using the exact mapped plan and cite the relevant passage. | **Partial.** [RAG](SCRUM-16.md) retrieves general planning evidence. Plan/municipality/version and page binding are pending. | [32] Index matching plan document with version and designation keys. |
| A19 | Cite plan rules that apply to a selected site's designation. | **Partial.** [RAG engine](../../src/emergency_health_access/rag/engine.py) retrieves cited evidence. [Catalogue](../../data/catalogues/mcp_sources.json) lacks a verified pilot plan-document join. | [31] Resolve the designation. [32] Match and cite the relevant plan passages. |
| A20 | Summarize by neighbourhood and drill down to polygons and schools. | **Partial.** [GIS results](../../src/emergency_health_access/ui/pages/gis_results.py) show community results. | [31] Verified neighbourhood analysis and [28] map selection/zoom and context. |
| A21 | Query 2026 Ramallah locality population projection. | **Conditional.** [Population layer](../../data/catalogues/mcp_sources.json) holds 2017 values. | [32] Validate the PCBS projection table and locality code. |
| A22 | Rank localities by absolute and percent projected growth, 2020–2026. | **Conditional.** [Existing 2017 geography](../../data/catalogues/mcp_sources.json) is a join candidate. | [32] Verify comparable projection series and crosswalk with [31]. |
| A23 | Share aged 5–14, by locality, with matching 2017 denominator. | **Conditional.** [Population layer](../../data/catalogues/mcp_sources.json) has totals only for this purpose. | [32] Verify age bands and matching locality totals. |
| A24 | Occupied apartments as a share of occupied housing in 2017. | **Conditional.** No housing indicator in the [MCP tools](../../src/emergency_health_access/runtime/mcp_server.py). | [32] Validate occupied numerator and denominator from census tables. |
| A25 | Distinct mapped schools per 1,000 residents by locality and source dates. | **Conditional.** [Existing population](../../data/catalogues/mcp_sources.json) could supply an approved denominator. | [31] School geometry, dedup and crosswalk. [32] Period-compatible population and rate. |
| A26 | 2024/25 governorate enrolment alongside separate mapped pilot schools. | **Conditional.** No enrolment tool or school layer in [catalogue/MCP](../../src/emergency_health_access/runtime/mcp_server.py). | [32] Preserve governorate/academic year. [31] Provide pilot school locations. |

### B · Integrated planning examples 1–6

| ID | Required combined result | Status and evidence | Follow-up or prerequisite |
| --- | --- | --- | --- |
| B01 | Residential school gaps at 500 m, projected growth and cited school siting rules. | **Conditional.** [Health coverage and evidence](SCRUM-21.md) are reusable display patterns. | A15 + A22 + approved school-siting passages [31], [32], [28]. |
| B02 | Age 5–14 share, 15-minute walking gaps and cited planned pedestrian links. | **Conditional.** [Vehicle coverage](SCRUM-21-Scenario-3.md) uses different access and speed assumptions. | A13 + A23, approved planned routes, walking catchment and passage citations [31], [32]. |
| B03 | Residential polygons beyond 1 km of clinics, locality projections and permitted-use citations. | **Partial.** [Health facilities and routing](SCRUM-10.md) provide facility points. | Straight-line clinic buffer/plan polygons, projections and matching plan excerpts [31], [32]. |
| B04 | Planned green m² per projected resident, overlaps with parks and plan definitions. | **Conditional.** [Planning screening layers](SCRUM-16.md) are available for the health baseline. | A05 + A10 + A21 generalized to localities, plus source-grounded category definitions [31], [32]. |
| B05 | Compare two localities' housing counts, designated land and mapped footprints with citations. | **Conditional.** [Existing community geography](../../data/catalogues/mcp_sources.json) may be a starting point. | A02 + A12 + A24, compatible locality keys and plan definitions for both sites [31], [32]. |
| B06 | Compare two public-facility sites by planned use, road distance, locality projections and cited site rules. | **Partial.** [Candidate ranking](SCRUM-16.md) assesses health screening, coverage and travel. | Verify actual plan use, road metric, official projection and siting criteria before comparative ranking [31], [32]. |
| B-T | Follow-up changes to 800 m, ranks growth and zooms into first locality while preserving context. | **Open.** [SCRUM-25][25] specifies the LLM integration. | [26] context and tool arguments; [28] selection/zoom; [27] hosted acceptance if planning scope is approved. |
| B-R | Published geography/date, clear site versus locality population, and missing-source explanations. | **Partial.** [RAG and GIS handoff](SCRUM-21.md) documents source dates, warnings and community aggregations. | [32] Indicator sources and compatible crosswalk. [28] renders distinction. [27] verifies limits. |

### Cross-cutting requirements, acceptance and delivery

| ID | Reference requirement | Status and evidence | Remaining check |
| --- | --- | --- | --- |
| A-R01 | Pilot locality and queryable layers, known coverage, fields, dates/versions, reuse and OSM credit. | **Partial.** [MCP catalogue](../../data/catalogues/mcp_sources.json) describes health inputs. Source audit below. | Confirm pilot AOI and approval via [30]. |
| A-R02 | Read-only structured MCP for discovery, locations, distance, intersections, area, aggregation and documents. | **Partial.** [MCP server](../../src/emergency_health_access/runtime/mcp_server.py) supports health tool contracts, discovery and retrieval. | Approved planning operations in [31]/[32]. Preserve geometry, CRS, units and sources. |
| A-R03 | Arabic natural-language chat, place/point/drawn area, short answer, map/table and focused clarification. | **Partial.** [GIS router](../../src/emergency_health_access/gis/scenario_requests.py) understands supported Arabic and English patterns. | LLM and interface [26]/[28]. Enable drawing only when pilot scope and data support it. |
| A-R04 | Pilot's initial land use, school gaps and designation explanations, with conditional cadastral/neighbourhood/walking extensions. | **Open.** Requirements individually mapped at A01–A20. [Health scenarios](SCRUM-21.md) have evidence. | Instructor determines whether the municipal pilot is in scope. Assign [31]/[32] as applicable. |
| A-R05 | Structured PCBS indicators and verified publication/geography/period, boundary match and unavailable-data behavior. | **Partial.** [MCP catalogue](../../data/catalogues/mcp_sources.json) has population/metadata. | [32] approved indicator import/tool and [31]/[32] geography crosswalk. |
| A-R06 | Plan-grounded retrieval by municipality, plan, designation and page if supplied. | **Partial.** [RAG handoff](SCRUM-16.md) records dated health/planning evidence. | [32] add pilot plan passage identifiers, versions and pages for approved plans. |
| A-R07 | Retain area, sources and measurement method in follow-up; ask if distance method is ambiguous. | **Open.** [26] and [28] define shared context. | [27] verifies change, reset, unsupported method and bilingual behavior. |
| A-T01 | 20–30 Arabic cases, QGIS comparisons and PCBS source checks; measure tool, spatial and citation accuracy and limitations. | **Open.** [Current health tests](../../tests/gis/test_five_scenario_integration.py) provide baseline fixtures and outputs. | [27] with independent [31]/[32] references, approved tolerances and actual measured results. |
| A-T02 | Outside coverage, zero matches, unavailable service and absent passages, with appropriate CRS and units. | **Partial.** [Current test suites](../../tests/gis) and [MCP contract tests](../../tests/runtime/test_mcp_contracts.py) cover health-path failures. | [27] verify these states on the hosted release and for approved new capabilities. |
| A-D01 | Submit MCP/tool code and RAG index. | **Partial.** [MCP source](../../src/emergency_health_access/runtime/mcp_server.py) and [RAG source](../../src/emergency_health_access/rag/engine.py) present. | Publish reviewed final commit and approved plan index evidence [32]/[29]. |
| A-D02 | Submit PCBS data import and geography crosswalk. | **Partial.** [Population and boundary catalogue](../../data/catalogues/mcp_sources.json) and health coverage data exist. | [32] approved indicators and crosswalk, or explicit approved exclusion. |
| A-D03 | Submit working chat/map prototype, setup guide and test set with verification. | **Partial.** [README](../../README.md), [app evidence](SCRUM-18.md) and [GIS handoff](SCRUM-21.md) present. | [25] Ask GIS, [27] verified test set, [29] release links and demo sign-off. |

## Source readiness and reuse

Public endpoint checks are read-only and dated 2026-12-15. HTTP response does not certify the table's semantics, operating status or reuse rights. Baseline package date is 2026-11-27. Record collection date, edition and permission separately from the package and access dates. Local ready means sufficient for the documented research baseline, subject to the release attribution/reuse review.

| Source and stable ID | Coverage, geometry and key fields | Date and access observed | Readiness, reuse and credits |
| --- | --- | --- | --- |
| PRCS/PCBS `community_population_2017` | West Bank points, WGS84, `community_id` and `population_2017`. UI catalogue has 850 localities; preserve null population. | 2017 census reference. [PRCS GIS](https://gis.palestinercs.org/) returned HTTP 200 landing page. Packaged query path supplied by MCP. | Baseline-ready. Credit PRCS GIS/PCBS and census year. Redistribution terms for the supplied extract pending. |
| GeoMOLG `community_boundaries_2017` | Processed West Bank census polygons, WGS84, `community_boundary_id`. Source geometry attributes use source-native units. | 2017 reference. [Count query](https://orthophotos.geomolg.ps/adaptor/rest/services/Boundaries_03/MapServer/4/query?where=1%3D1&returnCountOnly=true&f=json) returned ArcGIS 499 Token Required. Packaged copy available. | Baseline-ready using snapshot. Credit GeoMOLG, verify licence and compatible boundary edition before any wider pilot use. |
| PRCS/GeoMOLG/OSM `health_facilities_master`, `emergency_clinical_routing_candidates` | West Bank facility points, WGS84, 802 catalogue IDs; names, class, emergency indication and verification fields. | Per-record snapshot dates incomplete. [GeoMOLG count query](https://orthophotos.geomolg.ps/adaptor/rest/services/Facilities_OMS_02/MapServer/0/query?where=1%3D1&returnCountOnly=true&f=json) returned ArcGIS 499. Local routing uses verified schema and packaged points. | Research routing only. Credit PRCS GIS/GeoMOLG and OSM as applicable. Operating status/capacity unknown; confirm redistribution terms for merged data. |
| PRCS/OSM `road_network_osm_derived` | West Bank line network, source `road_id`, class/name/number. Routing graph calculations use EPSG:32636 metres and estimated minutes. | Source snapshot date unknown. PRCS landing page reachable. Local route and alternate exercised by tests. | Research estimate. Credit PRCS GIS and OpenStreetMap. No verified live speeds or traffic. Check terms for the derivative extract. |
| OCHA/PRCS `dated_access_obstacles` | West Bank dated closure/gate points and line obstacles. Current coverage comparison uses reviewed synthetic VCL_0018, separately labelled. | Snapshot years 2022–2025. [OCHA Nov 2025 count query](https://gis.unocha.org/server/rest/services/Hosted/Closures_Nov_2025__view/FeatureServer/0/query?where=1%3D1&returnCountOnly=true&f=json) returned 1,047 records. | Attribute OCHA/PRCS and dates. Count is remote service access evidence. Packaged figures and reuse conditions are separate checks. |
| GeoMOLG `planning_and_areas_abc` | Areas A/B/C, land cover, reserves and guiding-plan boundaries. Inspect designation, version, code, geometry and units before fine-scale use. | Mixed dates and versions; local catalogue and raw [guiding-plan metadata](../../data/raw/geomolg/West_Bank_Spatial_Development_Guiding_Plan_Boundaries_GeoMOLG.metadata.json) available. | Baseline screening only. Attribute GeoMOLG. Pilot master-plan designation and document linkage pending. |
| Ramallah GeoMOLG [land-use service](https://service.ramallah-gis.ps/arcgis/rest/services/GEOMOLG/LANDUSE/FeatureServer) | Candidate municipal master-plan polygons. Confirm jurisdiction, geometry, designation fields, source date/version and query access for the actual layer. | Public metadata and layer query did not yield verified metadata or features from the audit environment. Direct client received HTTP 403. | Conditional. Credit publisher only after proper provenance is confirmed. No approved plan service, reuse decision or selected AOI. |
| [Geofabrik regional OSM extract](https://download.geofabrik.de/asia/israel-and-palestine.html) | Candidate source for mapped roads, schools, clinics, parks, buildings and pedestrian links. Confirm tags and coverage in and around proposed AOI. | Public download index returned HTTP 200; full extract was not retained in team baseline. Local school/building/park coverage has not been audited. | Conditional. Record extract timestamp, extent, feature tags and ODbL attribution. See [OSM licence](https://www.openstreetmap.org/copyright). |
| PCBS [projections](https://microdata.pcbs.gov.ps/statisticsIndicatorsTables.aspx?lang=en&table_id=701), [2017 census](https://www.pcbs.gov.ps/Downloads/book2415.pdf), [enrolment](https://www.pcbs.gov.ps/Portals/_Rainbow/Documents/Basic_Students_en.html) | Ramallah/Al-Bireh locality projections and census; enrolment at published governorate and school year. Verify IDs, denominators and the publication's reporting geography. | Projection and enrolment pages and census PDF returned HTTP 200. Indicator rows were not imported or checked against a crosswalk. | Conditional [32]. Credit PCBS, table/publication and period. Confirm reuse before packaging tables. Display no smaller-area estimate from these figures alone. |
| IHSN/PCBS `pcbs_ahss_2003_metadata`, `pcbs_ahss_2003_variables` | Historical survey documentation and variables. Catalogue entries give dated context for risk. | 2003-11-15 to 2004-01-07 fieldwork, 2021 metadata version. [IHSN catalogue](https://catalog.ihsn.org/api/catalog/WBG_2003_AHSS_v01_M) reachable. Original household microdata unavailable to this project. | Cite PCBS/IHSN for metadata only. Access to raw records remains unresolved separately. |
| Pilot planning documents and optional layers | Municipality/plan/version/page or designation passages, parcel/block, neighbourhood and planned/walking layers. | No approved pilot document set or verified layer inventory. Closure and candidate ranking use the packaged health baseline. | Conditional. [31]/[32] need publisher/date, supported joins and permission. Report unavailable or ambiguous sources explicitly. |
| `synthetic_health_access_training` and `synthetic_candidate_zones` | Demo household records and candidate points. Separate stable IDs and synthetic status. | Packaged; provenance in [MCP catalogue](../../data/catalogues/mcp_sources.json). | Demo-only. RAG excludes both as observational evidence. |
| MoH/live feeds | Facility operational status, live traffic/closures or ambulance operations. | [Package limitations](../../data/metadata/Unavailable_or_Restricted_Data_and_Fallbacks.csv) record unavailable or restricted inputs. No verified live feed in scope. | Unsupported with current data. Display status as unknown and cite the dates of any historical snapshots. |

The canonical runtime catalogue is [mcp_sources.json](../../data/catalogues/mcp_sources.json). The zero-byte [spatial_layers.csv](../../data/catalogues/spatial_layers.csv) is not evidence of separate metadata completeness. The package [data notes](../../data/TEAM_DATA_NOTES.md) explicitly require redistribution review. Maintain per-source terms and evidence rather than inferring a licence from a download response.

### Map and data handoff

- UI credit for OSM-derived map data is [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), visibly near the map, with [OSMF attribution guidance](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) and any basemap provider credit preserved. Keep PRCS GIS/GeoMOLG/OCHA/PCBS credits with the relevant source, publication and date. Map tile attribution alone does not establish reuse permission for other supplied layers.
- Return stable `dataset_id`, feature `facility_id` or `place_id`, upstream ID and namespace when available, source/URL, date or unknown-date note, coverage/geography, geometry/CRS, units, availability state, limitation and attribution. For indicators add published geography/code, period, unit and data type. For passages add document identity/version, municipality, designation and page when available.
- For a facility represented as a point inside grounds, count once only with a common authoritative identifier or an unambiguous same facility after comparing class, name/operator and provenance. Retain both source IDs and the matching evidence, use the verified point for display, and retain grounds for area analysis. Containment alone can match distinct facilities on one campus. Flag ambiguous pairs for review. The existing master catalogue is a baseline, not evidence this rule works for pilot schools or buildings.
- Validate empty or invalid geometries, CRS and usable coverage before intersecting or buffering. Preserve explicit states for no result, outside coverage, missing source, unknown date/status, and conflicting evidence. Use WGS84 for display and a verified projected method for metric distance/area. Keep health-road travel time distinct from walking time and straight-line distance.
- Hand fixture/result shape to [SCRUM-26][26] and [SCRUM-28][28]. Provide [SCRUM-27][27] with independent references from [SCRUM-31][31]/[SCRUM-32][32] for approved extensions and with [SCRUM-23][23] runtime verification.

## Verification on the audited baseline

- Checked exact matrix coverage for 26 questions from A and 6 from B, plus 12 implementation, testing and delivery entries from A. Resolved every relative evidence path.
- Checked all 11 registered catalogue paths and their stable dataset IDs. The facility and locality catalogues have 802 and 850 unique IDs respectively and valid longitude/latitude ranges.
- The catalogue, MCP contracts and integrated GIS test suites passed 19 tests. The external access results above are separate from these local regression checks.

```powershell
$env:PYTHONPATH = 'src;.'
python -m unittest tests.registry.test_gis_catalog tests.runtime.test_mcp_contracts tests.gis.test_five_scenario_integration
```

## Decision log for release review

| Decision | Evidence today | Who confirms and what to record |
| --- | --- | --- |
| D01. Health baseline versus wider municipal examples and choice of pilot | Five health scenarios covered as above. Municipal use cases mapped individually. Ramallah only a candidate. | Instructor confirms approved use cases and pilot. Hamza records decision, date, retained rows and exclusions. |
| D02. Fixed versus selectable road closure | VCL_0018 baseline implemented. | Instructor confirms expected interaction; Mohammad reviews any approved recalculation support. |
| D03. Route-derived distance/time as prediction inputs | Risk uses caller inputs or synthetic examples; shared SVM bridge present. | Instructor confirms requirement; Mohammad and Basel verify comparable distance/time and units before Hamza integrates. |
| D04. Current facility/traffic data | No verified live data supplied. | Instructor confirms historical/estimated presentation scope and approved limitations. |
| D05. Source reuse, pilot layer readiness and crosswalk | Access results and missing terms above. New planning and statistics remain conditional. | Mohammad reviews geometry/CRS and identifiers. Basel verifies plan/indicator source matches. Hamza records source permissions and evidence before release. |

Release acceptance [SCRUM-29][29] consumes this matrix and its named decisions. Implement approved spatial and statistical/RAG work through [SCRUM-31][31] and [SCRUM-32][32]. If an extension is deferred, record the confirmer and accepted evidence before marking the requirement complete.

[ref-a]: https://github.com/ML-Health-Access/West-Bank-Emergency-Health-Access/blob/6df86169636f34ff79b7689bdf45c0eca047cf99/docs/references/Palestine_GIS_MCP_RAG_PCBS_Project_EN.docx
[ref-b]: https://github.com/ML-Health-Access/West-Bank-Emergency-Health-Access/blob/6df86169636f34ff79b7689bdf45c0eca047cf99/docs/references/Integrated_GIS_Planning_Questions_EN.docx
[1]: https://baraamasri99.atlassian.net/browse/SCRUM-1
[23]: https://baraamasri99.atlassian.net/browse/SCRUM-23
[25]: https://baraamasri99.atlassian.net/browse/SCRUM-25
[26]: https://baraamasri99.atlassian.net/browse/SCRUM-26
[27]: https://baraamasri99.atlassian.net/browse/SCRUM-27
[28]: https://baraamasri99.atlassian.net/browse/SCRUM-28
[29]: https://baraamasri99.atlassian.net/browse/SCRUM-29
[30]: https://baraamasri99.atlassian.net/browse/SCRUM-30
[31]: https://baraamasri99.atlassian.net/browse/SCRUM-31
[32]: https://baraamasri99.atlassian.net/browse/SCRUM-32
