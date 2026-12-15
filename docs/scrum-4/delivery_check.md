# SCRUM-4 delivery check

The local technical package has been checked. Jira marks SCRUM-4 Done, but the present source files support a **provisional routing graph**, not an operationally verified emergency-access network. This distinction is necessary for any reuse of the outputs.

## Checked deliverables

| Deliverable | Evidence |
|---|---|
| Endpoint graph and travel costs | 15,685 nodes, 19,887 edges, positive length/speed, cost formula checked to 0.001 minute, valid node references. |
| Missing-speed handling | All 28 ambiguous-class segments are absent from the graph and listed in `roads_missing_speed.csv`. |
| Disconnected-road review | 406 segments in 265 smaller GRASS components; `disconnected_impact_priority.csv` gives a repeatable review order and flags four components containing one provisional facility candidate each. No connection was inferred. |
| Population join audit | 531 exact ID matches, 319 unmatched IDs, 61 differing values; these are preserved separately. |
| Dated access obstacles | 1,562 records catalogued with source, type, raw status and date; none automatically closes a graph edge. |
| Route fixture | `route_demo.py 1 2` returns segment 1, 591.27 m and 1.1825 min; a missing node is rejected. |
| QGIS review | The review `.qgz` archive is readable and contains a QGIS project. |

Run `python src/emergency_health_access/network/prioritize_disconnections.py` and `python src/emergency_health_access/network/verify_scrum4.py` from the application directory to regenerate/check the added evidence. The machine-readable result is `data/processed/road_network/review/verification_results.json`.

## Conditions for verified routing claims

The original PRCS OSM-derived road file has only class, number, name and region fields. It supplies no one-way, vehicle-access or turn-rule field. The baseline therefore keeps `both_unverified`. Do not describe its routes as legally drivable in both directions.

The 28 excluded segments need a source-supported vehicle-access classification before receiving a cost. The disconnected-component queue prioritizes investigation; it does not justify snapping roads together. The population point/boundary mismatch needs an authoritative crosswalk and aggregation rule. Historical obstacle status cannot establish a current closure without a dated confirmation and road-edge match. These conditions and their evidence requirements are detailed in `resolution_review.md`.

The routing/service-area contract in `routing_service_area_contract.md` remains a proposal until Mohammad, Hamza and Basel record agreement on IDs, coordinate order, status semantics and warnings. SCRUM-11 may consume the graph for labelled provisional scenarios; SCRUM-20 covers later end-to-end verification and presentation.
