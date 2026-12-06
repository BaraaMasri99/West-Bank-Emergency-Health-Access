# SCRUM-3 spatial-layer catalogue notes

## Scope

This catalogue documents the ten supplied GeoMOLG layers/tables and the
project-ready PRCS GIS road layer derived from OpenStreetMap. It is based on
the local source package, its saved ArcGIS metadata and the provenance
catalogue. It does not claim that any service is live or operationally current.

## Date rule

The user requested an estimated date when the authoritative source-update date
is unavailable. The catalogue therefore records:

- `estimated_source_date=2026-11-27`
- `date_status=estimated_from_package_prepared_date_not_source_update_date`

This is the package preparation date and is only a transparent estimate. It is
not an OSM snapshot timestamp or an official GeoMOLG last-update date. Where a
layer explicitly represents 2017 data, `reference_year=2017` is stored
separately.

## Layer evidence captured

Each catalogue row records a stable layer ID, provider, source family,
coverage, actual local feature count, geometry type, available attributes,
source-service CRS, local-file CRS, ArcGIS/PRCS access service, query formats,
capabilities, local evidence files, intended use, limitations and verification
status.

Geometry was audited locally with QGIS 3.44.15 OGR `ST_IsValid`. The source
facility points, locality points, roads and the other spatial layers passed.
Two census-boundary polygons (OBJECTID 457 and 467) have self-intersections;
five land-cover polygons (OBJECTID 1706, 1992, 2521, 3058 and 3296) have ring
self-intersections. These source limitations are published in the catalogue.
The original geometries were not repaired or overwritten; consumers must run
an explicit, reviewed topology-repair step before polygon analysis.

## Important distinctions

- The GeoMOLG service metadata usually declares Palestine 1923 / Palestine
  Grid (`EPSG:28191`) as the source-service CRS. The downloaded GeoJSON
  coordinates are longitude/latitude and the package's project-ready outputs
  are documented as WGS84 (`EPSG:4326`). These are stored in separate fields.
- The GeoMOLG health-facility layer is labelled as OpenStreetMap-sourced. It is
  catalogued as `GeoMOLG/OSM-derived`, not as a direct current OSM extract.
- The PRCS GIS road layer is OSM-derived but has no exposed direct OSM snapshot
  timestamp. It must not be represented as live traffic or current OSM data.
- The approved natural-reserve amendment service is retained in the catalogue
  even though the supplied download returned zero features.
- The community UMP dataset is an attribute table without geometry and is not
  suitable for spatial operations.

## Downstream use

Mohammad can use the stable layer IDs and field descriptions to build frontend
selectors without depending on file names. Basel can use the layer purpose,
provenance, access URL and limitation fields as grounded RAG evidence. Those
handoffs are prepared later and do not imply that either reviewer has approved
the contract yet.
