# SCRUM-3 frontend catalogue contract

## Status

This is a proposed contract prepared by SCRUM-3. It is not an approved team
agreement until Mohammad and Basel review it. Machine-readable examples are in
`data/catalogues/frontend_contract_examples.json`; JSON Schemas are in
`schemas/facility.schema.json`, `schemas/place.schema.json` and
`schemas/spatial_layer.schema.json`.

## Common rules

- Catalogue coordinates are WGS84 (`EPSG:4326`).
- Coordinate order is longitude, then latitude.
- IDs are opaque strings. Consumers must not parse business meaning from them.
- Missing authoritative dates use the string `unknown`; the package preparation
  date must not be shown as an official source-update date.
- `is_synthetic=false` distinguishes all published SCRUM-3 records from
  synthetic/test data.
- A verification status describes the evidence available in the supplied data;
  it is not a live operational guarantee.

## Facility record

The frontend may filter on `facility_class`, display `facility_name`, and place
the record using `longitude` and `latitude`. Supported classes are
`hospital`, `clinic`, `emergency_center` and `ambulance_center`.

`emergency_capability_indicated=true` only means the supplied classification or
name indicates emergency capability. The frontend must also display or preserve
`emergency_capability_verification`; it must not label the facility as currently
available without a current operational source.

The stable key is `facility_id`. Current values are inherited from the supplied
facility master and are unique within the catalogue.

## Place record

The stable proposed key is `place_id`. `source_place_id` is preserved separately
because the supplied value is duplicated for two records with value `502778`
and two records with value `0`. The frontend must join catalogue records on
`place_id`, not `source_place_id`.

`place_id_status=proposed_pending_mohammad_basel_review` remains visible until
the reviewers accept or revise the rule. Missing locality classifications are
published as `unknown`; they are not inferred.

`population_2017` is numeric, `NA`, or `unknown`. For eight supplied records
where the source contains a relationship note instead of a number, the exact
note is preserved in `population_2017_source_value` and `population_source`;
consumers must not parse that note as a population.

## Spatial-layer record

The stable key is `layer_id`. Layer menus can use `layer_name`, `source_family`,
`geometry_type` and `intended_use`. Consumers must preserve `limitations`,
`date_status`, `source_service_crs` and `local_file_crs` so that a service CRS is
not confused with the WGS84 project-ready copy.

The URL is evidence of the documented access service, not a guarantee of live
availability. `feature_count=0` is a valid published state for the supplied
approved natural-reserve amendment layer. The UMP catalogue entry is a
non-spatial attribute table and must not be added to a map as geometry.
Consumers must inspect `invalid_geometry_count` and `limitations`; a positive
count requires topology repair before spatial predicates or measurements.

## Compatibility rule

Within the initial contract, new optional fields and new enum values are
backward-compatible; renaming/removing a field, changing coordinate order or
changing an ID requires an explicit reviewed contract version. Downstream code
should reject records that fail the JSON Schema rather than silently guessing.
