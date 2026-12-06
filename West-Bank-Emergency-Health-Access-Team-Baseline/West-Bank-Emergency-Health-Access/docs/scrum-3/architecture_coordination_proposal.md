# SCRUM-3 architecture coordination proposal

## Decision status

The following decisions are prepared for Mohammad and Basel. All are pending
review; this document does not claim their approval.

| Decision | Proposed contract | Reason | Status |
|---|---|---|---|
| Facility key | `facility_id` from the supplied master | Already unique and stable in this package | Pending Mohammad and Basel |
| Shared place key | Deterministic `place_id`; preserve `source_place_id` separately | Source IDs contain duplicates | Pending Mohammad and Basel |
| Layer key | `WB_LAYER_*` opaque catalogue identifier | Decouples consumers from filenames and service layer numbers | Pending Mohammad and Basel |
| Coordinates | WGS84, longitude then latitude | Common frontend/API exchange format | Pending Mohammad and Basel |
| Facility classes | hospital, clinic, emergency_center, ambulance_center | Matches SCRUM-3 scope without inventing classes | Pending Mohammad and Basel |
| Emergency status | indicated flag plus explicit verification field | Prevents a source label from becoming a live availability claim | Pending Mohammad and Basel |
| Dates | source date, reference year and package date kept separate | Prevents estimated/package dates being presented as authoritative updates | Pending Mohammad and Basel |
| RAG evidence | One JSONL record per facility or layer | Streamable, grounded units with provenance and limitations | Pending Basel |
| Frontend shape | CSV catalogue plus typed JSON examples and JSON Schema | Supports display/import and runtime validation | Pending Mohammad |

## Proposed data flow

1. SCRUM-3 builders read the supplied processed GeoJSON and saved metadata.
2. Builders publish catalogue CSVs without modifying the source datasets.
3. Validation checks IDs, coordinates, classifications, provenance, schemas and
   all 46 supplied source checksums.
4. The frontend consumes the catalogue using the typed examples and schemas.
5. Basel's retrieval pipeline ingests `rag_evidence.jsonl` and preserves each
   record's provenance and limitations in retrieved context.

## Review questions for Mohammad

1. Can the frontend treat `facility_id`, `place_id` and `layer_id` as opaque
   stable keys?
2. Can it preserve longitude-before-latitude and reject non-WGS84 catalogue
   coordinates?
3. Will it display emergency capability as unverified unless a separate current
   operational source is added?
4. Are the schemas and typed examples sufficient for the planned frontend?

## Review questions for Basel

1. Is one JSON object per JSONL line suitable for the RAG ingestion pipeline?
2. Will retrieval preserve `evidence_id`, `record`, provenance and limitations?
3. Should locality centroids also be emitted as RAG evidence, or remain a
   frontend/spatial-analysis contract only?
4. Are additional chunk metadata fields required before ingestion?

## Change control

Reviewer feedback should be recorded in SCRUM-3. Any accepted change to IDs,
coordinate order, enums or required fields must update the CSV builder, JSON
Schema, examples, RAG evidence and tests together. Until that review exists,
the Jira task remains In Progress.
