# SCRUM-3 validation report

Validation date: 2026-12-06  
Result: PASS (22 checks, 0 failed)  
Automated tests: PASS (29 tests)

## Validated catalogue results

| Output | Records | Key result |
|---|---:|---|
| Facilities | 802 | 802 unique IDs and valid WGS84 coordinates |
| Locality centroids | 850 | 850 unique proposed place IDs and valid coordinates |
| Spatial layers | 11 | Unique IDs, geometry/table declarations, attributes and service metadata |
| RAG evidence | 813 | 802 facility plus 11 layer evidence records with limitations |

Facility classes are 552 clinics, 207 hospitals, 31 ambulance centres and 12
emergency centres. All 46 checksummed raw/processed source files were present
and unchanged. No synthetic records were added.

## Known, non-failing limitations

- Place IDs and shared schemas are proposed pending Mohammad and Basel review.
- Emergency capability is indicated from supplied classification/name data, not
  operationally verified.
- Facility source dates are unavailable and remain `unknown`.
- Spatial-layer date 2026-11-27 is an explicit package-date estimate, not an
  authoritative source-update date.
- The OSM-derived road snapshot timestamp is unknown and the data are not live
  traffic.
- 313 locality records have `locality_type=unknown` because the source value is
  missing.
- Eight locality records supply a relationship note rather than a numeric
  population; the typed value is `unknown` and the exact source note is
  preserved separately.
- The supplied approved natural-reserve amendment layer contains zero features.
- The UMP dataset contains 1,564 attribute records but no geometry.
- OGR found self-intersections in two census-boundary polygons and five
  land-cover polygons. Counts, source object IDs and repair requirements are
  exposed; original geometries remain unchanged.

The machine-readable result is `data/catalogues/validation_report.json`.
