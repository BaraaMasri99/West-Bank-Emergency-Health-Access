# SCRUM-4 acceptance status, 7 December 2026

**Decision: working handoff prepared; not ready to mark complete.** The supplied road and obstacle data do not establish legal direction/access or current closure status. The following evidence makes the remaining work concrete for a reviewer.

| Jira criterion | Current evidence | Status |
|---|---|---|
| Routable graph with costs | 19,887 edge segments, 15,685 nodes, synthetic speed costs, demo shortest path and disconnected-node error | Provisional. Direction is `both_unverified`; 28 no-speed segments excluded. |
| Disconnected segments | 406 segments in 265 smaller GRASS components, prioritized CSV, review QGIS layer | Catalogued; physical/legal connections need source verification. |
| Dated obstacles, checkpoints, gates, barriers | 1,562 raw records, source/date/type/status audit | Prepared as dated evidence; no road edge is blocked automatically. |
| Population to community boundaries by stable IDs | 531 exact point/boundary matches, 319 unmatched IDs with spatial containment candidates, 61 differing values | Unresolved; many-to-one spatial containment prevents an assumed ID crosswalk. |
| Routing/service-area contract, CRS, units, fixtures | `routing_service_area_contract.md`, node-level 10/20/30 minute diagnostic, separate QGIS review project | Draft for Hamza/Basel review; no validated population coverage or live emergency route. |

Hamza's 802 facility records have been imported on Mohammad's branch and their IDs matched to the existing master. Of 251 records with emergency capability indicated, 244 are within the 500 m screening distance of a graph node. Operational availability and entrance access are unknown. The reviewed QGIS project is `../../data/qgis/West_Bank_Emergency_Access_Network_Review.qgz`; the original project remains available in the same QGIS directory.

Required external decisions/data: road one-way/access/turn rules; confirmation of proposed/fence/unknown road classes; current obstacle status and a road-edge mapping rule; verified population geography/aggregation; reviewed facility/ID/status contract. These are data and team decisions, so the working artifacts do not claim to satisfy them by assumption.
