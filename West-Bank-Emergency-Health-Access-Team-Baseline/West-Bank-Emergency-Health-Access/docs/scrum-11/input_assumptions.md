# SCRUM-11 input preparation (phases A-D)

## Status and scope

This is a reproducible **provisional** input set for coverage and closure simulation.
It is not an operational emergency-access assessment. Phases A-D do not calculate
service areas, population coverage, or the effect of a road closure.

## Runtime

Use Python 3.12 from the local ignored `.venv` and install `requirements.txt`.
The root `.vscode/mcp.json` points to this interpreter when the repository root
is opened as the VS Code workspace. Basel's imported MCP server exposes source
metadata only at this preparation stage. The subsequent provisional coverage and closure implementation, results, and limitations are documented in [README.md](README.md).

To regenerate the phase C-D files from the application directory:

```powershell
& '.\.venv\Scripts\python.exe' 'src\emergency_health_access\network\prepare_scrum11_inputs.py'
```

## Identifiers, coordinates, costs

- Hamza's catalogue coordinates are EPSG:4326 in longitude, latitude order.
  The audited graph nodes use EPSG:32636 easting/northing in metres.
- Source `facility_id` is opaque. Graph `node_id`, road `road_id` and
  `segment_fid` retain their separate meanings. Do not join on row order.
- The existing SCRUM-4 snap audit transformed catalogue positions to the graph
  CRS and screened the nearest node within **500 m**. This is a proximity
  screen, not evidence of an accessible entrance.
- The graph uses source segment length in metres and synthetic road-class
  speeds in km/h; `travel_time_min = length_m / 1000 / speed_kmh * 60`.
  The input checker allows 0.001 minute of rounding difference.
- All 19,887 retained segments have `direction_assumption=both_unverified`.
  They must not be described as legally bidirectional. The 28 segments without
  supported speed estimates remain outside the graph.
- Junctions come only from matching road endpoints rounded to 0.01 m.
  Crossings without shared endpoints and nearby disconnected roads are not
  connected by assumption.

## Provisional facility rule

Select a catalogue facility only when
`emergency_capability_indicated=true` **and** its audited snap distance is at
most 500 m. The script cross-checks each catalogue ID, class, coordinates,
capability indicator, snap threshold, and routable graph node against the
SCRUM-4 audit. Each selected facility remains `candidate_needs_review`.

The current inputs yield **244** candidates from 802 catalogue facilities:
202 hospitals, 29 ambulance centres, 12 emergency centres and 1 clinic.
240 candidates are on the largest graph component; 4 are on smaller ones.
Operational availability is unknown for all 244. This selection does not
assert present emergency service capability, capacity, opening hours, legal
road access or ambulance dispatch suitability.

The selection rule excludes 551 facilities with no indicated emergency
capability and 7 indicated facilities beyond 500 m. The source snap audit
reports 537 `capability_not_indicated` and 21 `snap_too_far` because that
older audit labels all far facilities `snap_too_far`, including 14 without
indicated capability. Both views retain the same **244** candidates.

## Known boundaries for later phases

- The graph has 15,685 nodes and 270 connected components. SCRUM-4 also
  catalogued 406 road segments outside its main GRASS component; these are a
  distinct audit from the graph component count.
- The population point/boundary review has 319 points without exact boundary-ID
  matches and 61 conflicting population values among exact matches. Later
  coverage must use a documented population rule and preserve unknown values.
- Dated OCHA/PRCS obstacles are provenance, not a live closure feed. A later
  closure simulation must name the selected `segment_fid` and label the block
  hypothetical unless its current status and road-edge mapping are verified.

## Outputs

- `data/processed/scenario_3/provisional_centres.csv`: the 244 candidate
  centres with graph node, snap distance, component, source and caveats.
- `data/processed/scenario_3/facility_selection_audit.csv`: all 802 decisions
  and source snap-review statuses.
- `data/processed/scenario_3/input_readiness.json`: machine-readable graph
  and facility checks. These files are inputs for the later 10/20/30-minute
  coverage calculation, not coverage results.

Presentation screenshots are deferred until the service-area and before/after
closure maps exist and have been checked. No screenshot is needed for A-D.
