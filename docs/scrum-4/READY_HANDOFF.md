# SCRUM-4 local handoff — 12 December 2026

## Delivery status

The local academic handoff is prepared. This does not assert independent source reconciliation, approval by Hamza/Basel, verified legal road access or operational emergency readiness. Publishing this handoff does not constitute a Jira transition, a reviewer approval or verified operational readiness.

## Network

- `data/processed/road_network/review/road_graph_edges.csv`: 19,887 source segments; original endpoint IDs and baseline columns retained. `direction_sim`, `cost_sim_sec` and `reverse_cost_sim_sec` are the separately labelled virtual scenario. Counts: 19,018 both, 415 forward, 454 reverse.
- `road_graph_nodes.csv`: 15,685 nodes in EPSG:32636; coordinates and lengths are metres. Original `travel_time_min` is minutes; both new cost fields are seconds. `-1` prohibits that traversal.
- `build_audit.py` now calls `direction_rules.py` to rebuild the three virtual fields from the provided synthetic-direction table. One-way orientation is checked against original road coordinate order; flipped geometry swaps forward/reverse. Costs are recalculated per segment, never copied from a parent-road total.
- `route_demo.py` now uses a directed multigraph, preserving parallel roads and excluding prohibited traversals. The default is `virtual_scenario`; `--mode baseline` explicitly restores the both-directions-assumed comparison. Response totals remain minutes/metres. Neither mode claims live or legally verified routing. `direction_assumption=both_unverified` in the CSV still describes the original baseline, not the added scenario fields.
- `West_Bank_Roads_Virtual_Directions_SCRUM4.gpkg`, layer `roads_virtual_directions`, is the exported QGIS snapshot with all 19,915 singleparts. Twenty-eight no-speed or questionable-class segments remain excluded from the routing graph. Do not treat NULL-speed segments as newly approved roads.

## Population

Use `data/processed/population_handoff/` and read `population_policy.md` before joining population. It supplies all 850 existing `place_id` points, all 566 source boundaries, a complete unique geographic crosswalk and source-conflict flags. It does not alter Hamza's catalogue or invent official ID equivalence.

For area population join on `boundary_id`, count each boundary once, and use its own source `population_2017`. Do not add or replicate point populations. Thirteen boundary population values remain NULL. The 21 exact-ID/spatial conflicts, 58 unequal numeric source populations and three missing values remain visible. The earlier source audit files intentionally remain as historical evidence, rather than being overwritten to say that official IDs now agree.

The 689 point-to-node snaps within 500 m are candidates only; the 161 farther points require a documented access policy. Do not infer reachability or accessible entrances from nearest-node distance alone.

## Obstacles and disconnected roads

The dated obstacle provenance, 406 disconnected GRASS segments, 28 omitted road segments and audit files remain available under `review/`. No roads were connected by guesswork and no snapshot obstacle was translated automatically into a live closure.

## Run and rebuild

From the application root, install `requirements-scrum4.txt` in the chosen environment. Then:

```text
python src/emergency_health_access/network/build_audit.py
python src/emergency_health_access/network/route_demo.py 1 2
python src/emergency_health_access/network/route_demo.py 2 1 --mode baseline
python -m unittest discover -s tests/gis -p test_scrum4_routing.py
```

For a separate non-destructive regeneration directory:

```text
python src/emergency_health_access/network/build_audit.py --output-dir data/processed/road_network/rebuild_review
```

For population rebuilding use `build_population_handoff.py` with a fresh output directory, as explained in `population_policy.md`.

## Handoff to Hamza and Basel

- Consume the updated routing loader or the explicit direction/cost columns, not an undirected graph that ignores them. For a custom pgRouting adapter use seconds consistently and orient source/target with segment coordinates.
- Preserve existing `place_id` and `facility_id` contracts and explicit CRS conversion. The proposed coordinate/facility/service-area contract remains in `routing_service_area_contract.md`.
- This package offers node-to-node routing and data/contracts. Coordinate-to-facility wrappers, 10/20/30-minute service areas and closure simulations are downstream work, not claimed finished here.
- Confirm whether the academic geographic crosswalk and synthetic directions are acceptable for the team submission. Full official-ID reconciliation is not claimed.

## Verification completed

Rebuilding reproduced every original graph row/ID and all three added fields; directed routing was checked for allowed and prohibited travel, reverse-only travel, fastest parallel road, baseline mode, isolated/missing nodes and invalid costs. Population checks confirmed 850 unique place links, valid derived geometries, preserved source populations, NULL handling and SQLite integrity. Source datasets and SCRUM-3 catalogue were unchanged.
