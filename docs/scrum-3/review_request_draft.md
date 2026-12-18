# SCRUM-3 review request draft

This is a draft for Jira after Hamza approves commit, push and PR creation. It
has not been posted.

## Proposed Jira comment

SCRUM-3 implementation is ready for architecture review. The branch publishes
802 facilities, 850 locality centroids, 11 spatial-layer entries and 813
grounded RAG evidence records. Validation reports 22/22 checks passed, all 46
source checksums unchanged, and 29 automated tests passed.

Mohammad: please review the frontend schemas/examples, proposed opaque IDs,
WGS84 longitude/latitude order, enums and verification display semantics.

Basel: please review the JSONL RAG evidence format, provenance/limitations and
whether locality centroids should also be emitted for retrieval.

Shared decision requested: approve or revise the proposed `place_id` rule and
the date/emergency-verification semantics documented in
`docs/scrum-3/architecture_coordination_proposal.md`.

Known limitations are explicit: operational emergency capability is not live
verified; source dates missing from the package remain unknown; 2026-11-27 is
only an estimated package date for layer entries; the OSM-derived roads are not
live; 313 locality types are unknown; one supplied reserve layer is empty; UMP
is a non-spatial attribute table; eight population values are relationship
notes preserved separately; and seven supplied polygons have documented
self-intersections requiring topology repair.
