# SCRUM-3 team handoff

## Mohammad: frontend and application integration

Prepared files:

- `data/catalogues/facilities.csv`
- `data/catalogues/locality_centroids.csv`
- `data/catalogues/spatial_layers.csv`
- `data/catalogues/frontend_contract_examples.json`
- `schemas/facility.schema.json`
- `schemas/place.schema.json`
- `schemas/spatial_layer.schema.json`
- `docs/scrum-3/frontend_contract.md`

Mohammad should review the proposed place-ID rule, coordinate order, enum
values, verification display semantics and compatibility rule before the
contract is called agreed.

## Basel: grounded RAG evidence

Prepared files:

- `data/catalogues/rag_evidence.jsonl` (813 records: 802 facilities and 11
  spatial layers)
- `data/catalogues/handoff_manifest.json`
- the three catalogue CSV files and their schemas
- `docs/scrum-3/spatial_layer_catalogue_notes.md`

Every JSONL record has a unique `evidence_id`, human-readable grounded text, the
typed source record, and explicit limitations. Facility evidence does not claim
current emergency availability. Layer evidence distinguishes package-date
estimates from official update dates and exposes source/service limitations.

Basel should confirm the ingestion shape, required metadata and whether locality
centroids should be included as retrieval evidence.

## Shared review

Mohammad and Basel should jointly confirm IDs, WGS84 longitude/latitude order,
facility classes, date semantics and verification semantics. Review state is
currently `pending_mohammad_and_basel_review`; no approval is inferred.
