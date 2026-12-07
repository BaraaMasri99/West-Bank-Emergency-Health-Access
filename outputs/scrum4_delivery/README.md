# West Bank road network — SCRUM-4 working delivery

Generated from the existing QGIS project data on 5 December 2026. Run `build_audit.py` with the installed QGIS Python to regenerate the CSV and JSON files. All source GeoPackages and QGIS projects are read only. This delivery records unresolved data issues and makes no geometry changes.

## What is ready

- `road_graph_nodes.csv` and `road_graph_edges.csv`: preliminary road endpoint graph in **EPSG:32636**. Easting, northing and lengths are metres; `travel_time_min` is minutes. Segment `fid` and `road_id` preserve source references. The time cost comes from the existing synthetic class speed assumptions. Every edge is tagged `both_unverified` because the road source has no one-way, access or turn restriction field. Crossings are not connected unless the source segments share endpoints at centimetre precision. The graph contains 15,685 nodes and 19,887 line segments. Its 270 graph components are a different test from the earlier 266 GRASS components because 28 no-speed segments were excluded and junction handling differs.
- `route_demo.py START_NODE END_NODE`: returns a shortest-time baseline route, its segment list, length and travel time as JSON. It rejects missing or disconnected nodes. This is a technical demonstration, **not an emergency routing result**. Closure restrictions are not applied.
- `disconnected_components.csv`: all 265 components outside the largest GRASS component, comprising 406 segments, with road IDs, classes, nearest endpoint gap and review priority. 120 components have a gap at or below 100 m and no identified unsuitable class. A small gap is a review lead, not evidence of a drivable connection. For the previously inspected component 2, this metric is 192.99 m to a main-component endpoint; the earlier approximately 96.9 m on-screen measure was to a different nearby road location. Neither measurement justifies joining roads.
- `roads_missing_speed.csv`: 28 segments. Ten are labelled `Military fence?`, 16 `Main Proposed ?`, and two `356`. All 28 are omitted from the baseline graph pending class/access verification. The question marks are present in the source labels; they are not resolved classifications.
- `community_boundary_join_audit.csv`: exact, stable `community_id` to `community_boundary_id` comparison. Of 850 population points and 566 boundaries, 531 point IDs match exactly one boundary, 319 have no exact boundary match, and 61 of the unique matches have differing population values between sources. Keep point and boundary population fields separate until their definitions and coverage are checked. Do not sum unmatched population into boundary coverage by name similarity.
- `obstacle_provenance_audit.csv`: 1,562 records with raw type/status/date values and source labels: OCHA closures 2025 (1,047), barrier gates 2025 (74), linear closures 2022 (126), and PRCS GIS closure layer (315). These are dated snapshots, not live closure states. Some records are marked dismantled. No obstacle is automatically assigned an edge block.
- `audit_summary.json`: machine-readable counts and assumptions.
- `facility_network_snap_audit.csv` and `facility_network_snap_summary.json`: nearest-node audit for Hamza's 802 catalogue facilities. A 500 m screening threshold yields 244 emergency-indicated candidate snaps; seven emergency-indicated facilities are farther than 500 m. This tests coordinate transformation and spatial proximity only. `build_facility_handoff.py` regenerates it.
- `routing_service_area_contract.md`: proposed input/output contract, units, CRS, errors and fixtures for Hamza/Basel review.

## Handoff contract

For a caller such as Basel's API, a baseline route input is `{start_node: integer, end_node: integer}`. A valid result supplies ordered `nodes`, `legs` (`segment_fid`, `road_id`, `minutes`, `length_m`), `total_minutes`, `total_length_m`, `direction_assumption`, and `closure_policy`. Missing or disconnected nodes return an error. The coordinates in `road_graph_nodes.csv` are metres in EPSG:32636; frontends using latitude/longitude must transform explicitly. Facility and community snapping, maximum search distance, threshold coverage, and dated obstacle scenarios remain outside this baseline result.

## Remaining acceptance work

1. Obtain a road source with licensed direction, access and turn restrictions, or verify these on the relevant roads. The current source schema has class/name/number but no one-way or access field. This is an independent data dependency, not supplied by Hamza's facility work.
2. Review prioritized disconnected components and the 28 no-speed segments against authoritative road/access evidence. Record each decision; do not join 406 segments automatically.
3. Verify obstacle code meanings, observation dates and operational status before translating any obstacle into a blocked road edge.
4. Resolve population point/boundary coverage and the 61 population differences before reporting population served by area.
5. Hamza's SCRUM-3 catalogue is now imported on Mohammad's local branch. Its 802 facility IDs match the existing facility master, and coordinates/classes are available. Review the proposed place-ID and frontend contract with Hamza/Basel, then attach suitable facilities to the reviewed network and validate route/service-area examples. The catalogue does not establish live operational availability; no facility coverage conclusion is made here.

PostgreSQL/PostGIS is optional for the current local analysis. The existing GeoPackages and CSVs are sufficient to produce and inspect these working outputs; a shared database can be introduced when the team agrees on a service storage contract.
