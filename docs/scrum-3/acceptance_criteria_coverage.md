# SCRUM-3 acceptance-criteria coverage

| Jira requirement | Evidence | Status |
|---|---|---|
| Hospitals, clinics, emergency and ambulance centres | `facilities.csv` contains all four required classes | Complete |
| Locality centroids | `locality_centroids.csv` contains 850 WGS84 points | Complete |
| Stable IDs and valid coordinates | Builders, schemas, validation report and tests | Complete; place-ID agreement pending review |
| Facility class and emergency capability | Explicit class enum and indicated/verification fields | Complete with operational limitation stated |
| Verification, provenance and dates | Separate verification, source, source-date and package-date fields | Complete; unavailable dates remain unknown |
| GeoMOLG and OSM catalogue | `spatial_layers.csv` contains 11 documented entries | Complete for supplied package |
| Geometry, attributes and access services | Per-layer fields, OGR validity evidence and saved metadata/service URLs | Complete; seven invalid source polygons explicitly flagged for repair |
| Layer use and limitations | Per-layer intended use and limitation | Complete |
| Shared place IDs | Deterministic disambiguated proposal and schema | Prepared; Mohammad/Basel approval pending |
| Frontend contract | Schema, typed examples and contract documentation | Prepared; Mohammad review pending |
| Architecture coordination | Decision proposal and reviewer questions | Prepared; Mohammad/Basel response pending |
| Facility/layer evidence for Basel RAG | 813-record grounded JSONL and manifest | Prepared; delivery/review pending final Git/Jira approval |

## Completion boundary

The independent SCRUM-3 implementation and validation are complete for the
supplied data package. The task must remain In Progress because the Jira
acceptance criteria require architecture agreement and reviewer handoff, for
which no approval evidence currently exists. No Jira status or reviewer approval
should be fabricated.
