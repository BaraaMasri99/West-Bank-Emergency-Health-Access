# SCRUM-11: provisional emergency coverage and road closure

## Reproduce locally

From this application directory, with offline dependencies installed from `requirements-gis-tools.txt`:

```powershell
$env:PYTHONPATH = 'src'
& '.\.venv\Scripts\python.exe' src/emergency_health_access/network/prepare_scrum11_inputs.py
& '.\.venv\Scripts\python.exe' src/emergency_health_access/network/build_scrum11_scenarios.py
& '.\.venv\Scripts\python.exe' src/emergency_health_access/network/render_scrum11_maps.py
& '.\.venv\Scripts\python.exe' -m unittest discover -s tests/runtime -q
```

The MCP server is `python -m emergency_health_access.runtime.mcp_server` with `PYTHONPATH=src`. Inputs and outputs are local files. The analysis requires no PostgreSQL server.

## What the current data supports

| Measure | Provisional result |
|---|---:|
| Road nodes / segments / connected components | 15,685 / 19,887 / 270 |
| Provisional centre candidates | 244 |
| Community points assessed | 689 of 850 |
| Within 10 / 20 / 30 min (cumulative) | 455 / 613 / 640 |
| Over 30 min | 3 |
| Unreachable on the graph | 46 |
| Unassessed: nearest road node >500 m | 161 |
| Community records missing 2017 population | 163 |

Coverage is based on **network travel time**, not straight-line distance. Service-area GeoJSON files contain reachable portions of road segments, with partial segments clipped at each time threshold. The counts above are community centroids snapped to nearby nodes. Snap distance is excluded from reported network travel time and network distance. The `unassessed` group is not labelled uncovered.

The priority file `data/processed/scenario_3/uncovered_communities_ranked.csv` has 49 assessed communities beyond 30 minutes or unreachable. It excludes 161 unassessed points. Known population totals omit missing values, so they are not a complete population count.

## Hypothetical closure result

The synthetic scenario VCL_0018 removes segment 7615 of WB_ROAD_007609 in both directions. Three communities have longer trips. Urif crosses the 10-minute threshold (9.4337 to 10.1075 minutes to WB_FAC_00430, 5109.92 to 5309.55 m). The cumulative counts after closure are 454, 613 and 640. No additional community becomes unreachable. The scenario is hypothetical.

## Outputs

| Directory | Main files |
|---|---|
| `data/processed/scenario_3/` | Centre selection audit, readiness JSON, community coverage CSV and GeoJSON, ranked gaps, 10/20/30 minute reachable-road GeoJSON |
| `data/processed/scenario_4/` | Closure comparison CSV and GeoJSON, selected segment, baseline and detour routes, closure reachable-road GeoJSON, summary JSON |
| `docs/scrum-11/figures/` | Three presentation-ready PNGs with caveat labels |

The deployed MCP registry is main's implementation. Routing uses
`calculate_emergency_route(origin, destination_facility_id)` and
`calculate_alternative_route(origin, destination_facility_id)`; the latter is a
distinct route, not a selected-road closure. Coverage uses
`get_coverage_baseline(threshold_min)` and the hypothetical closure uses
`get_road_closure_comparison(closure_id)`. Errors retain main's shared envelope.

The former G2-only MCP registry is retired. The network engine's Python methods
remain available to reproduce routes, nearest network distance and service areas
offline. Main's `gis.closure.service_area_layer` reads the reviewed compressed
baseline/closure road layers. See [integration mapping](../g2-integration/README.md).

## Verification required before operational use

SCRUM-20 verified these outputs on 2026-12-14. Time bands use inclusive exact limits before rounding. Partial coverage of the one-way ring on segment 7702 has been corrected in the 30-minute layers. Community totals remain unchanged. See the [verification notes](../scrum-20/README.md) for tests, changes and remaining review.

See [Basel and Hamza handoff](input_assumptions.md) for spatial contracts, source dates, verification requirements and fixtures. No candidate has documented operational availability. This academic simulation uses synthetic directions and speeds.

![Estimated coverage](figures/01_estimated_coverage.png)

![Hypothetical detour](figures/02_hypothetical_closure_detour.png)

![Before and after coverage](figures/03_coverage_before_after.png)
