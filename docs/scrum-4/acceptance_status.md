# SCRUM-4 acceptance review — 12 December 2026

**Local implementation/handoff prepared under explicit academic assumptions.** See [READY_HANDOFF.md](READY_HANDOFF.md) for current files, commands, verification and team integration. Team approval and full source verification are not inferred from this status.

| Jira criterion | Current evidence | Status |
|---|---|---|
| Routable graph, one-way restrictions, speed assumptions and costs | 19,887 edge segments / 15,685 nodes; rebuild preserves virtual direction and seconds-cost columns; directed route loader enforces allowed arcs and supports explicit baseline mode | Implemented for synthetic scenario; legal one-way/access/turn restrictions remain unverified. 28 unsupported-speed/class records remain excluded. |
| Document disconnected segments | 406 segments outside the largest GRASS component, prioritized CSV and QGIS review layers | Catalogued. No invented physical/legal connections. |
| Dated obstacles, checkpoints, gates, barriers | 1,562 records with source/date/type/status audit | Prepared as dated evidence; no claim of live closure status. |
| Population to community boundaries using stable IDs | Existing 850 place_id values retained; unique stable internal boundary IDs and a complete 850-row geographic crosswalk; 566 boundary-source population records | Implemented as a geographic handoff. Official ID equivalence remains distinct: 319 lack exact source-ID matches, 21 same-ID points have a geographic conflict. Thirteen boundary populations remain NULL. This is an explicit academic alternative, requiring team acceptance, not full official source reconciliation. |
| Routing/service-area contracts, units, CRS and fixtures to Hamza/Basel | Existing routing_service_area_contract.md plus current READY_HANDOFF.md, population_policy.md, directed route fixture and eight routing contract checks | Files ready for team review. Publishing files does not imply reviewer approval or an accepted team contract. |

## Population policy

`../../data/processed/population_handoff/` is the current usable handoff. Join by `place_id` and `boundary_id`; count a boundary's population only once and never add point populations to it. The previous exact-ID and spatial-review audit files remain unchanged source evidence. The complete containing-area relation does not relabel a hamlet as the same official locality as its enclosing boundary.

## Checks completed locally

- All 19,887 rebuilt graph rows (including added directions/costs) match the prepared graph; node IDs remain unchanged.
- Eight routing contract checks pass: allowed/prohibited direction, reverse-only road, units, parallel-road choice, explicit baseline, missing/disconnected nodes and invalid inputs.
- Every actual graph arc matches the selected direction policy; flipped source geometry swaps forward/reverse.
- Population handoff has 850 unique place links, 566 boundaries, valid derived geometries, preserved source values and NULL missing populations. Shared sources and SCRUM-3 catalogue remain unchanged.

## Scope boundary

10/20/30-minute service areas, road-closure simulation and runtime integration are SCRUM-11 work. A live emergency service, source-certified access rules and complete official population-ID reconciliation are not claimed. SCRUM-4 may be accepted as an academic handoff only if the reviewers accept its stated assumptions and residual source limitations.
