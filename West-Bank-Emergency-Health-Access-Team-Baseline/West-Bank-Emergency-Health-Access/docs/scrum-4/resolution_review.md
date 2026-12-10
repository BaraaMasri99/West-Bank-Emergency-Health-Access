# SCRUM-4 resolution review

This note separates what the supplied data proves from what still requires an external source or team decision. It does not certify an emergency route.

## Decisions supported by the present files

1. The PRCS OSM-derived road GeoJSON contains `Class`, `Road_Numbe`, `Name`, and `Region`, with no direction, vehicle-access, or turn-restriction attribute. The packaged road table likewise has no such field. The graph must retain `both_unverified`; applying legal one-way rules to it would invent data.
2. The 28 no-speed segments are not ordinary road-class omissions: ten have source class `Military fence?`, sixteen `Main Proposed ?`, and two `356`. All remain excluded from the drivable baseline. Assigning a speed to these without confirming vehicle access would be unsafe.
3. The 406 GRASS disconnected segments are documented, not automatically broken. `data/processed/road_network/review/disconnected_impact_priority.csv` ranks all 265 smaller components. It matches GRASS `cat` to the validated source segment `fid`, then counts provisionally selected centres on the corresponding endpoint-graph components. Four smaller components contain one provisional centre each. No assessed community point is assigned to those smaller components at the current 1 km node-snap cutoff. The queue is for review only: it neither joins segments nor proves road access.
4. The 319 unmatched community-point IDs each lie within one boundary, but 70 of those boundaries contain multiple points. Containment is not a stable-ID crosswalk. The 61 population-value differences on exact ID matches remain unresolved. Point population may be reported with its own 2017 source and missing-value count; it must not be represented as validated boundary population coverage.
5. The 1,562 obstacle records have dates and raw status fields, but their snapshots do not establish present operating state or a unique road-edge block. Keep them as historical context. The SCRUM-11 example closure is explicitly hypothetical.

## Evidence required for a verified release

| Criterion | Minimum decision and evidence |
|---|---|
| One-way and access | A road dataset with stable geometry/ID matching and documented direction, motor-vehicle access, and relevant turn rules; record unmatched roads and data date. |
| No-speed classes | Confirm whether each of the 28 segments is traversable. Only a confirmed drivable class receives a documented cost rule; otherwise retain exclusion. |
| Disconnections | Review the ranked components against geometry and vehicle-access evidence. Record a source and decision for each changed connection; leave other components separate. |
| Obstacles | Confirm observation date, operating status and road-edge correspondence for each applied restriction. Historical/unknown records remain informational. |
| Population geography | Obtain an authoritative locality-to-boundary crosswalk and aggregation definition, resolve the 61 conflicting values, and publish unmatched records separately. |
| Team contract | Have Mohammad, Hamza and Basel review identifiers, CRS, units, warning semantics and fixtures before calling the handoff agreed. |

Recreate the priority queue with `python src/emergency_health_access/network/prioritize_disconnections.py` from the application directory. No PostgreSQL service is required.
