# MCP and GIS source core

## Status

This is the initial implementation for Jira SCRUM-5. GIS and prediction payload contracts are proposals based on the SCRUM-3 and SCRUM-4 handoffs; Hamza and Mohammad still need to review and confirm them. No team agreement is implied by these files.

## Runtime shape

```text
VS Code / MCP host
       | stdio (JSON-RPC; stdout is protocol only)
       v
MCPServer
  - list_gis_sources
  - get_gis_source
  - search_gis_sources
  - gis://sources and gis://sources/{dataset_id}
       |
       v
data/catalogues/mcp_sources.json
       |
       +--> packaged GeoJSON and PCBS metadata (read-only references)
```

The server validates the catalogue and referenced files when it starts. It exposes metadata and RAG-ready source summaries, not the contents of large spatial files. It does not mutate data, retrieve live feeds, perform routing, or make health decisions. The default VS Code configuration uses a local stdio process; no network listener or credentials are required.

Install `requirements.txt` before starting. The workspace configuration is `.vscode/mcp.json`. To run directly from the project directory:

```powershell
$env:PYTHONPATH = ".\src"
python -m emergency_health_access.runtime.mcp_server
```

The process intentionally stays quiet on stdout because stdout carries the MCP protocol. Operational logs are JSON lines on stderr.

## Request, response, error, and trace contract

Tool arguments are validated by the MCP SDK's generated schemas and by explicit bounds checks (`limit` 1–20, supported source status, non-empty search query). Successful tool results use:

```json
{
  "schema_version": "1.0",
  "trace_id": "MCP request id",
  "data": {}
}
```

Expected tool errors are raised as MCP tool errors, never returned as success-shaped values. Their message contains the JSON envelope in `schemas/mcp_error.schema.json`: stable `code`, user-safe `message`, `trace_id`, and `retryable`. The trace ID is the MCP request ID; a UUID is used only if a host supplies no request ID. Structured stderr logs include the same trace ID and event name, plus a dataset ID or error code when relevant. MCP static resources do not receive request context in the SDK, so their read logs omit a trace ID. Unexpected exceptions are left to the SDK's error handling so stack traces remain server-side.

### Contract schemas

| Schema | Describes | Checked by |
|---|---|---|
| `schemas/mcp_success.schema.json` | Every successful tool result: `schema_version`, `trace_id`, `data` | `tests/runtime/test_mcp_contracts.py` validates real tool results |
| `schemas/mcp_error.schema.json` | Every rejected tool call: stable `code`, `message`, `trace_id`, `retryable` | Every error code the server raises is validated |
| `schemas/mcp_log_event.schema.json` | Each JSON log line on stderr: `timestamp` (UTC ISO 8601), `level`, `logger`, `event`, plus `trace_id`, `error_code`, `dataset_id`, `result_count`, `exception` when relevant | Captured log lines are validated, and their `trace_id` must equal the envelope's |
| `schemas/spatial_layer.schema.json` | Source metadata: CRS, units, source date or unknown-date note, limitations, warning, RAG eligibility | Every catalogue record is validated |

## Registering tools from other modules

Teammates' tools are registered on the same server so that they share validation, errors, logging and trace IDs:

1. Put the domain logic in its own module, for example `emergency_health_access/gis/routing.py`, and keep it free of MCP imports.
2. Register the tool inside `create_server()` with `@server.tool()`. Give the function a docstring, which becomes the tool description, and typed parameters, which the SDK turns into the input schema. Accept `ctx: Context`.
3. Get the trace ID with `_trace_id(ctx)`. Return successes with `_success(trace_id, data)`. Reject bad input or an expected domain failure with `_raise_tool_error(CODE, message, trace_id, retryable=...)`, never by returning an error-shaped success.
4. Add each new error `code` to the enum in `schemas/mcp_error.schema.json`.
5. Log with `logger.info("...", extra={"event": "snake_case_name", "trace_id": trace_id, ...})`. Use only the fields in `mcp_log_event.schema.json`, and never write to stdout.
6. Include CRS, units, source date, limitations and warnings in spatial payloads, using the field names of `spatial_layer.schema.json`. Distinguish estimated from live travel times.
7. Add the tool to a test that calls it through `mcp.Client` and validates the result against `mcp_success` or `mcp_error`.

## GIS source contract

`data/catalogues/mcp_sources.json` records stable dataset IDs, project-relative paths, data status, source names and URLs, source date or an explicit unknown-date explanation, geometry type, CRS, units, limitations, warnings, and RAG eligibility. Each listed file must exist. Synthetic sources may be listed for transparency, but startup validation prevents them from being RAG-eligible and `search_gis_sources` excludes them.

Important references prepared for RAG:

| Dataset ID | Evidence use | Important qualification |
|---|---|---|
| `pcbs_ahss_2003_metadata`, `pcbs_ahss_2003_variables` | Survey scope, method, and variable definitions | Metadata only; original household microdata is absent and the survey is historical. |
| `community_population_2017`, `community_boundaries_2017` | Place/population context and spatial joins | Population and boundaries are 2017 vintage; use `community_id` / `community_boundary_id`. |
| `health_facilities_master`, `emergency_clinical_routing_candidates` | Facility type, source, and verification metadata | Capability, operations, and capacity are not live verified; use `facility_id`. |
| `road_network_osm_derived` | Road feature context | Snapshot date and live speeds are absent; use `road_id`. Metric distance requires a suitable projected CRS. |
| `dated_access_obstacles` | Dated closures and obstacle context | Mixed 2022–2025 snapshots, not a live feed; inspect each feature's source and date fields. |
| `planning_and_areas_abc` | Areas A/B/C, plans, land cover, and site screening | Layer vintages and attribute units vary; not a legal or construction approval. |

### Source readiness for Scenarios 2 and 5 and the RAG engine

| Need | Dataset IDs | Notes |
|---|---|---|
| PCBS risk inputs (Scenario 2) | `pcbs_ahss_2003_metadata`, `pcbs_ahss_2003_variables`, `synthetic_health_access_training` | The feature names and units in `schemas/prediction_request.schema.json` match the frozen SCRUM-6 input schema. The training table is synthetic. |
| Candidate zones (Scenario 5) | `synthetic_candidate_zones` | Synthetic starting zones. They are not proposed or approved sites. |
| Planning layers and Areas A/B/C (Scenario 5) | `planning_and_areas_abc` | Includes 241 Oslo land-classification features, plus land cover, guiding-plan boundaries and proposed public facilities. Keyed by `planning_feature_id` and `constraint_type`. |
| Demand and connectivity (Scenario 5) | `community_population_2017`, `community_boundaries_2017`, `road_network_osm_derived` | 2017 population. Road snapshot without live speeds. |
| Dated official health-access evidence (RAG) | `pcbs_ahss_2003_metadata`, `pcbs_ahss_2003_variables` | PCBS, survey field period 2003-11-15 to 2004-01-07, metadata version 2021. Historical: describes study scope and methods, not current access. |

No Ministry of Health documents are packaged yet. The MoH facility download returned HTTP 503 to automated retrieval, as recorded in `data/metadata/Unavailable_or_Restricted_Data_and_Fallbacks.csv`. `data/raw/moh_reference/` is reserved for official documents that the team retrieves manually. Each one must be catalogued with its title, organization, publication date and source URL before the RAG engine may cite it.

Synthetic risk-training and candidate-zone files remain available by dataset ID but are marked `synthetic`, carry explicit warnings, and are excluded from evidence search. They must not be cited as PCBS observations or current operational facts.

Before publishing or redistributing source files, follow the attribution and permission checks in `data/TEAM_DATA_NOTES.md`.

## Proposed prediction contract

`schemas/prediction_request.schema.json` mirrors the supplied virtual training table's feature names and units. Binary input fields remain `0`/`1` to match that table; distance is kilometres and estimated travel time is minutes. `schemas/prediction_response.schema.json` intentionally contains a class only: calibrated probabilities and operational confidence are not available in the current scaffold. The meaning of the target class must be verified against the eventual model.

The prediction schemas are interfaces only; this task does not train or serve a model. Before integration, reviewers should confirm the feature set, stable place-ID policy, source-year propagation, and whether model outputs must carry synthetic-data provenance.

## Validation and handoff

The catalogue loader rejects duplicate IDs, missing files, paths escaping the project, missing dates/units/CRS metadata, invalid status values, and synthetic sources marked as RAG evidence. The MCP tests exercise the in-memory server, source search exclusion, metadata lookup, and error envelope. `tests/runtime/test_mcp_contracts.py` validates the live success envelopes, error envelopes, log lines, tool registrations and catalogue records against their schemas. It also checks that the Scenario 2 and 5 inputs, the Areas A/B/C features and the dated PCBS evidence are present.

```powershell
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -t .
```

Review against Jira handoffs:

- SCRUM-3: facility IDs, facility-source limitations, and spatial-layer metadata.
- SCRUM-4: road/population references, CRS and distance units, and dated obstacle caveats.

Reviewers: Hamza and Mohammad. Confirm the draft contracts with them before connecting the prediction runtime or downstream GIS consumers.
