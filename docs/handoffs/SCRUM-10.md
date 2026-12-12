# SCRUM-10 — Nearest-facility routing and shared GIS map

[SCRUM-10 on Jira](https://baraamasri99.atlassian.net/browse/SCRUM-10)

This task delivers the nearest reachable emergency-facility scenario, six read-only MCP tools and a shared Streamlit map. The map accepts result layers and tables for the four downstream GIS scenarios.

## Run and test

From the repository root:

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m streamlit run app.py
```

Open **GIS** and enter `Nearest emergency facility from Nablus` or `أقرب مستشفى من نابلس`. You can also choose a locality, enter WGS84 coordinates, or click a locality dot and choose **Map selection** as the origin. The feature accepts a stable place ID or exact Arabic or English locality name. For ambiguous names, use a place ID.

The map displays the selected facility, origin, primary route and an alternate when available. Layer checkboxes and the legend identify what is visible. The routing panel displays network distance, estimated time, facility source and verification status, and retrieved evidence. Origin and facility snap distances are included in the structured response.

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python -m emergency_health_access.runtime.mcp_server
```

Set `PYTHONPATH=src` with your shell's syntax on other platforms. The MCP server uses stdio and can also be started with the existing VS Code MCP configuration.

## Dependencies and data

| Handoff | How it is used |
|---|---|
| [SCRUM-3](https://baraamasri99.atlassian.net/browse/SCRUM-3) | Facility and locality CSVs from `901bcb0`, with stable IDs, WGS84 coordinates, dates where supplied, and source verification fields. |
| [SCRUM-4](https://baraamasri99.atlassian.net/browse/SCRUM-4) | Graph CSVs and directed network loader from `095eaa3`. The loader preserves parallel segments and prohibits traversals represented by a cost of -1. |
| [SCRUM-5](https://baraamasri99.atlassian.net/browse/SCRUM-5) | Existing MCP server, traced success/error envelopes and evidence catalogue. Retrieved evidence is limited to catalogue records eligible for RAG. |

The routing graph contains 15,685 nodes and 19,887 source segments. The compressed WGS84 geometry lookup derives from the SCRUM-4 GeoPackage `West_Bank_Roads_Virtual_Directions_SCRUM4.gpkg`. It joins on segment FID and matching road ID, orients each segment from the graph's source node to its target, validates both endpoints to within 0.1 m, and rounds WGS84 coordinates to six decimals. The generated file's SHA-256 is `1729c31f8da4f3395b0e902b8b543e5389c868a4b5766be841d9a30188e1b969`.

External coordinates are `[longitude, latitude]` in EPSG:4326. Snapping projects to EPSG:32636 and uses a 500 m candidate limit. Facility choice uses directed network travel time with stable tie-breaking. The alternate is a distinct directed path to the same destination and can use a parallel road. Route totals report metres and minutes for the graph legs. Snap distances are reported separately.

Road speeds and directions come from the academic graph assumptions, current closures are unapplied, and catalogue emergency capability is a source indication. Result warnings retain those limits and distinguish unknown source dates from dated snapshots.

## MCP contract

| Tool | Purpose |
|---|---|
| `resolve_place` | Resolve a name, ID or coordinate pair. |
| `search_facilities` | Filter by facility class, emergency indication and optional name or ID. |
| `nearest_facility` | Find the fastest reachable emergency-indicated facility using a coordinate origin and optional class filter. |
| `calculate_emergency_route` | Route to an explicit emergency-indicated facility ID. |
| `calculate_alternative_route` | Return a distinct route to the same facility when one exists. |
| `describe_spatial_layer` | Return spatial source dates, CRS, units, limitations and provenance. |

Coordinates passed to routing tools use an object with `longitude`, `latitude` and optional `crs` set to `EPSG:4326`. Use the route and catalogue schemas under `schemas/` to consume results. Successful calls return `data` and a trace ID. Reject or report errors from the MCP envelope, including invalid coordinates, an ambiguous or missing locality, a facility outside the snap limit, disconnected routes, or no alternate.

## Shared scenario interface

The bilingual request router recognizes `nearest_facility`, `access_risk`, `coverage`, `road_closure` and `candidate_centres`. In the shell, pass the downstream providers via `render(root, scenario_handlers={...})`, keyed by scenario ID. A provider receives a dictionary with `query` and the optional selected `origin`. A result can include `status`, `rows` for the results table, `layers` with a `label` and WGS84 GeoJSON `geometry`, `warnings` and catalogue `evidence`. The shell labels the requested scenario and shows its evidence when the provider is pending. The live integrations for scenarios 2–5 are part of [SCRUM-21](https://baraamasri99.atlassian.net/browse/SCRUM-21).

## Repository changes

| Path | Change |
|---|---|
| `data/catalogues/` | Import the facility and locality handoff records. |
| `data/processed/road_network/review/` | Import the directed graph tables and validated segment geometry lookup. |
| `src/emergency_health_access/network/route_demo.py` | Reuse Mohammad's network loader and shortest-route implementation. |
| `src/emergency_health_access/gis/` | Add coordinate routing, facility filtering, alternate paths and bilingual scenario dispatch. |
| `src/emergency_health_access/runtime/mcp_server.py` | Register the six read-only GIS tools. |
| `src/emergency_health_access/ui/` | Wire the shared map, source evidence, layer controls and scenario result panels. |
| `schemas/` | Define place, facility, route and GIS error contracts. |
| `tests/gis/test_routing.py` | Check graph routes, GIS error cases, MCP calls and the Streamlit flow. |

## Verification

The packaged Nablus fixture resolved to `WB_FAC_01300`, with a 0.6320-minute main route and a distinct 1.0081-minute alternate under the graph assumptions. Tests cover all six MCP tools, bilingual requests, contract validation, candidate snapping, disconnected paths, parallel roads, no-alternate handling, and the Streamlit route and scenario flow.
