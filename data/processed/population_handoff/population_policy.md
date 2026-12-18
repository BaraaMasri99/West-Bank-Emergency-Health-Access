# SCRUM-4 community and population handoff

## How Hamza and Basel should use these files

1. Continue using `data/catalogues/locality_centroids.csv` and its existing `place_id` values. That catalogue and its proposed contract are unchanged.
2. Join `community_boundary_crosswalk.csv` by `place_id`, then join `boundary_population.csv` by `boundary_id`. Both are left joins; `place_id` is unique in the crosswalk and `boundary_id` is unique in the boundary table.
3. The crosswalk's `boundary_id` means **the statistical polygon containing the point**. It is an operational geographic relation, not a declaration that a sublocality has the same official ID as its containing locality. Source identifiers and exact-ID evidence remain separate.
4. For place search/routing use `community_access_points`. `nearest_node_id` and `snap_distance_m` are nearest-node candidates. The 500 m limit is a screening assumption: `outside_500m_review` must not be silently accepted, and a short snap does not prove drivable access or reachability.
5. For population by boundary use the polygon's own `population_2017` field. **Count a `boundary_id` once** even when several place points refer to it. Never sum the polygon's population once per joined point, add point populations to polygon populations, or overwrite point populations with containing-boundary populations.
6. Missing populations are NULL in the GeoPackage and empty CSV cells, not zero. Thirteen boundary populations are missing. Exclude them from numeric totals and report the missing count. The numeric field is a supplied 2017 boundary-source value, not an independently reconciled current estimate.
7. Use one population basis in each result: point-source values for point-based results, or boundary-source values for boundary-based results. Do not combine the two into a total. Some point-source records explicitly say their population is included with another locality; the raw notes are preserved.
8. Point-based service coverage describes access at a representative location. It does not establish access for everyone inside the polygon. Different coverage outcomes among points in one polygon mean mixed results. Do not use polygon intersection percentages to allocate population without population-distribution evidence.

## Files

- `SCRUM4_Community_Population_Handoff.gpkg`: three EPSG:4326 layers:
  - `community_access_points`: all 850 catalogue locations with the same `place_id`, original population evidence, geographic link and candidate node snap.
  - `boundary_population`: all 566 census polygons with source population, notes and unique internal boundary key.
  - `boundary_representatives`: point-on-surface proxy for each polygon, carrying its boundary population. These are generated analysis points, not observed settlement centres.
- `community_boundary_crosswalk.csv`: one geographic relation per `place_id`, with original ID match status.
- `community_access_points.csv`: tabular equivalent of the point layer.
- `boundary_population.csv`: one source population record per boundary.
- `population_review_cases.csv`: remaining source-identity, population and snap warnings. It is a review queue, not a list of failed geographic assignments.
- `population_handoff_summary.json`: policy, counts and source checksums.

## What was resolved

All 850 place points have exactly one containing polygon after repairing two invalid polygon geometries in the **derived output only**. Every population and source identifier is preserved. The geographic relation is now deterministic, complete and usable without inventing official IDs or distributing populations among sublocalities.

## What is deliberately not claimed

- The 319 records lacking an exact source-ID match have not acquired a newly verified official ID. Five have matching normalized names and locations, which remain candidates only.
- Of the 531 exact source-ID matches, 21 points lie outside their same-ID source polygon. Both the ID evidence and containing polygon are retained; do not overwrite one with the other.
- The previous 61 population differences consist of 58 unequal numeric pairs and three missing point populations. The output selects the boundary-source value **only for boundary-based analysis**, without asserting which source is more accurate.
- No changes to shared source layers, SCRUM-3 catalogue IDs, population values, or SCRUM-11 routing logic were made. Team contract approval and external source reconciliation are not inferred.

## Rebuild

Run from the team project root, in Python with Shapely >=2 and pyproj installed:

```text
python src/emergency_health_access/network/build_population_handoff.py --output-dir data/processed/population_handoff_new
```

Use a fresh output directory; the builder refuses to overwrite an existing output GeoPackage. It does not modify its inputs. Install the isolated dependency list with `pip install -r requirements-scrum4.txt` if needed.
