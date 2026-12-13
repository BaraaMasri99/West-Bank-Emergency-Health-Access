# SCRUM-11 handoff for Basel and Hamza

Reviewed 2026-12-13 against SCRUM-4 commit 095eaa3 and the SCRUM-3 facility catalogue. Review dates do not establish source observation dates.

## Data and assumptions

- PRCS GIS facilities and OSM-derived PRCS roads have unknown observation dates. The 802-facility inventory yields 244 candidates with indicated emergency capability within 500 m. Zero have confirmed operational availability. An official source alone cannot establish this.
- Hamza should supply dated evidence for each eligible facility ID. The preparation script accepts --verified-only when the snap audit records operational_availability=operational and the inventory has emergency_capability_verification=verified, an ISO source_date and a named source_dataset. With no eligible records it stops before writing. Run the remaining build steps only on success. Restart MCP after regeneration.
- SCRUM-4 supplies 19,887 physical segments across 270 weak components. The baseline uses synthetic directions and class speeds. Negative traversal costs exclude that direction. Seconds become minutes once. Dijkstra runs on the reversed graph from centres to estimate travel **toward** centres. Partial road lines extend from reachable exits only along legal incoming arcs. The 28 excluded segments remain outside the graph.
- Community and origin snaps beyond 500 m are excluded. Snap travel is omitted. The 161 unassessed places are separate from 46 unreachable and three over 30 minutes. Unreachable places have no network-nearest centre or time. Rank by known 2017 point population descending, unknown last, then place_id.
- PCBS point values are for individual rankings. GeoMOLG 2017 boundary totals use the SCRUM-4 geographic crosswalk. Of 566 polygons, 537 have linked points and two of those lack population. Count each polygon once if any linked point qualifies. This proxy cannot establish access for every resident. Keep missing values null and preserve source ID conflicts.
- Virtual_Road_Closure_What_If_Scenarios.csv contains simulated events with no observation date. Among matched full closures with finite detours, the build prioritizes losses at 30, 20, then 10 minutes. Historical OCHA records do not establish current closures.

## MCP fixtures

Pass longitude then latitude in EPSG:4326. Network calculations use EPSG:32636, metres and minutes. Output GeoJSON uses EPSG:4326. Restart the server after changing inputs. The current closure ID comes from closure_summary.json.

| Tool | Example arguments | Expected result |
|---|---|---|
| calculate_emergency_route | longitude=35.22524267, latitude=32.15811384, facility_id=WB_FAC_00430 | 9.4337 min |
| calculate_alternative_route | same plus scenario_id=VCL_0018 | 10.1075 min without segment 7615 |
| nearest_network_distance | same coordinates, scenario_id=baseline | nearest by metres, independent of speed |
| get_service_area | threshold_min=10, scenario_id=baseline | 455 communities and relative LineString layer path |
| simulate_road_closure | scenario_id=VCL_0018 | closed segment and same-centre comparison |
| compare_coverage | scenario_id=VCL_0018 | one loss at 10 minutes |
| get_uncovered_communities | limit=5 | first five of 49 |

Use the data envelope for success and schemas/mcp_error.schema.json for errors. The service area accepts 10, 20 or 30 minutes. Treat all estimates as academic scenarios.
