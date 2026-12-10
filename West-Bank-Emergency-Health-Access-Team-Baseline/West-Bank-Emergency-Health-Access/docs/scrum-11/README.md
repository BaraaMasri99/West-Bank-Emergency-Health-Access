# SCRUM-11: provisional emergency coverage and road closure

## Reproduce locally

From this application directory, with Python dependencies installed from `requirements.txt`:

```powershell
$env:PYTHONPATH = 'src'
& '.\.venv\Scripts\python.exe' src/emergency_health_access/network/prepare_scrum11_inputs.py
& '.\.venv\Scripts\python.exe' src/emergency_health_access/network/build_scrum11_scenarios.py
& '.\.venv\Scripts\python.exe' src/emergency_health_access/network/render_scrum11_maps.py
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests/runtime -q
```

The MCP server is `python -m emergency_health_access.runtime.mcp_server` with `PYTHONPATH=src`; `.vscode/mcp.json` contains the local Python command. Inputs and outputs are local files. The analysis requires no PostgreSQL server.

## What the current data supports

| Measure | Provisional result |
|---|---:|
| Road nodes / segments / connected components | 15,685 / 19,887 / 270 |
| Provisional centre candidates | 244 |
| Community points assessed | 794 of 850 |
| Within 10 / 20 / 30 min (cumulative) | 505 / 706 / 745 |
| Over 30 min | 4 |
| Unreachable on the graph | 45 |
| Unassessed: nearest road node >1 km | 56 |
| Community records missing 2017 population | 163 |

Coverage is based on **network travel time**, not straight-line distance. Service-area GeoJSON files contain reachable portions of road segments, with partial segments clipped at each time threshold. The counts above are community centroids snapped to nearby nodes. Snap distance is excluded from reported network travel time and network distance. The `unassessed` group is not labelled uncovered.

The priority file `data/processed/scenario_3/uncovered_communities_ranked.csv` has 49 assessed communities beyond 30 minutes or unreachable. It excludes 56 unassessed points. Known population totals omit missing values, so they are not a complete population count.

## Hypothetical closure result

The selected synthetic full-closure scenario is `VCL_0072`, road `WB_ROAD_009671`, graph segment `9677`. The synthetic point matches the road geometry at 0 m. After removing only that graph segment, three community centroids have longer finite access times. No community becomes newly unreachable or crosses a 10, 20, or 30 minute band. In the same-centre Fasayil example, estimated route length changes from 21,779.24 m to 21,890.76 m (+111.52 m), and time from 22.3337 to 22.5567 min (+0.223 min). This scenario is **hypothetical**; it does not represent a currently observed closure.

## Outputs

| Directory | Main files |
|---|---|
| `data/processed/scenario_3/` | Centre selection audit, readiness JSON, community coverage CSV and GeoJSON, ranked gaps, 10/20/30 minute reachable-road GeoJSON |
| `data/processed/scenario_4/` | Closure comparison CSV and GeoJSON, selected segment, baseline and detour routes, closure reachable-road GeoJSON, summary JSON |
| `docs/scrum-11/figures/` | Three presentation-ready PNGs with caveat labels |

The seven read-only MCP tools are `calculate_emergency_route`, `calculate_alternative_route`, `nearest_network_distance`, `get_service_area`, `simulate_road_closure`, `compare_coverage`, and `get_uncovered_communities`. Origins are longitude/latitude in EPSG:4326; maximum origin-to-road snap is 1 km. Route and distance results have metres/minutes and provenance metadata. Service-area tools return a local layer path, not a huge GeoJSON body. Errors use `schemas/mcp_error.schema.json` with a trace ID.

## Verification required before operational use

- The 244 centres are **provisional candidates**. Operating status and emergency capability are not verified; Hamza's source inventory is present, but it is not a live facility availability feed.
- SCRUM-4 road speeds are road-class assumptions, not observed traffic speeds. Direction is `both_unverified`; one-way restrictions are unavailable. The 28 segments with missing speed remain outside the graph.
- The 2017 population point-to-boundary identifier join remains unresolved: 319 unmatched IDs and 61 conflicting population values in the input audit. We therefore use centroid records directly and do not claim validated community-boundary population coverage.
- Historical obstacle, checkpoint, gate, and barrier records are not silently applied as current closures. A dated, confirmed status and an explicit road-segment match are required before a real closure scenario can be run.
- The 56 distant community snaps and 45 unreachable graph points require separate review. This analysis cannot infer that every disconnected segment is a bad road; some may be genuinely isolated or affected by missing network links.

These limitations prevent claiming that all SCRUM-11 acceptance criteria have been operationally verified. The saved results are a reproducible prototype for review and presentation.

## Figures

![Estimated coverage](figures/01_estimated_coverage.png)

![Hypothetical detour](figures/02_hypothetical_closure_detour.png)

![Before and after coverage](figures/03_coverage_before_after.png)
