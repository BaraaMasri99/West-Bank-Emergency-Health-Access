# West Bank Emergency Health Accessibility and Ambulance Routing Data Package

Prepared on 2026-11-27 for the combined GIS + ML project.

## Start here

- Open `processed/West_Bank_Emergency_Access_Real_Data.gpkg` in QGIS for the consolidated real spatial layers.
- Use the five CSV files in `scenario_inputs/` to see the exact inputs for each project scenario.
- Treat every file inside `synthetic/` as virtual academic data, never as an official observation.
- Read `metadata/Virtual_Generated_Data_Register.csv` before training a model or presenting results.

## Package coverage

| Component | Status | Main contents |
|---|---|---|
| Communities and population | Real | 850 West Bank community points; 566 West Bank 2017 census-boundary polygons |
| Road network | Real, OSM-derived through PRCS GIS | 19,903 West Bank road features with road class/name/number where available |
| Health and emergency facilities | Real source records | 1,629 merged PRCS GIS and GeoMOLG/OSM records; 804 clinical/emergency routing candidates |
| Access obstacles | Real dated snapshots | 1,562 OCHA and PRCS GIS closure, gate and linear-obstacle features |
| Planning and site-screening layers | Real | Areas A/B/C, land cover, spatial-development plans, proposed reserve amendments and proposed public facilities |
| PCBS survey definition | Real metadata only | Access to Health Services Survey 2003 catalog record and variable definitions |
| ML training records | Virtual | 3,278 PCBS-compatible synthetic household records |
| Operational ambulance data | Virtual | Facility availability/capacity and 2,500 response-log records |
| Routing time inputs | Virtual assumptions | Road-class speeds and 120 what-if closure records |
| Candidate zones | Virtual analytical output | 50 preliminary community-based candidate zones |

## Directory structure

- `raw/`: untouched public-source downloads and source metadata.
- `processed/`: cleaned West Bank datasets plus a consolidated GeoPackage.
- `synthetic/`: explicitly generated virtual data, isolated from real data.
- `scenario_inputs/`: per-scenario file references and data status.
- `metadata/`: provenance, limitations, validation results, checksums and field guide.
- `scripts/`: reproducible source-fetching, processing, GeoPackage and validation scripts.

## Scenario coverage

### Scenario 1 — nearest emergency facility and route

Real inputs: emergency/clinical facilities, roads, communities and dated obstacles. Virtual inputs: road speeds and operational availability. The route and distance can be calculated from real geometry; travel time remains an estimate unless a live traffic feed is later connected.

### Scenario 2 — health-access risk prediction

Real inputs: PCBS/IHSN survey metadata and variable descriptions. Training records are virtual because the original household microdata file was not obtainable through the public endpoint. The provided ML table supports SVM/XGBoost demonstrations but cannot be presented as PCBS observations or used to claim operational accuracy.

### Scenario 3 — communities outside emergency coverage

Real inputs: community population, boundaries, facilities and roads. Virtual road speeds provide network-time weights. Population-based prioritization is supported; exact live service availability is not.

### Scenario 4 — road-closure what-if analysis

Real inputs: road graph and dated OCHA/PRCS access-obstacle snapshots. Virtual closures and response logs support controlled simulations. Virtual closures must not be described as currently active.

### Scenario 5 — candidate emergency-center zones

Real inputs: population, roads, Areas A/B/C, land cover, spatial-development plans, proposed reserve amendments and proposed public facilities. The 50 candidate zones are preliminary virtual analytical outputs, not approved construction sites.

## Exactly which files are virtual

1. `synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv`
2. `synthetic/Virtual_Facility_Operational_Capacity_and_Availability.csv`
3. `synthetic/Virtual_Road_Class_Speed_Assumptions.csv`
4. `synthetic/Virtual_Road_Closure_What_If_Scenarios.csv`
5. `synthetic/Virtual_Ambulance_Response_Logs.csv`
6. `synthetic/Virtual_Strategic_Emergency_Center_Candidate_Zones.csv`

Every virtual row contains `is_synthetic=true` and generation/provenance fields. Synthetic generation uses seed 42 where randomness is involved.

## Source-quality corrections

- The raw PRCS health-facility GeoJSON contains UTM Zone 36N coordinates while declaring CRS84. The processed copy is explicitly transformed from EPSG:32636 to EPSG:4326 before merging.
- Many geometries in the raw OCHA 2025 closure snapshot are malformed, while the same records contain valid official `x` and `y` attributes. The processed obstacle layer reconstructs those point geometries from `x/y` and preserves source attributes.
- The raw GeoMOLG 2017 census-boundary layer covers both the West Bank and Gaza. The processed West Bank layer applies an explicit geographic filter and contains 566 polygons.
- The GeoMOLG community UMP dataset available in this package is an attribute table without geometry. It is retained as raw reference data and excluded from spatial site screening.

## Important limitations

- No verified live traffic, live road-closure, live ambulance-location or live facility-capacity feed is included.
- MoH structured facility data and verified ambulance response logs were not publicly retrievable.
- The full Geofabrik OSM PBF is not included; routing uses the PRCS GIS OSM-derived road layer, with OCHA main roads as a secondary reference.
- Facility emergency capability is inferred only where the source name/type/service indicates it. Verify individual facility capability with PRCS/MoH before any real-world use.
- This package is suitable for an academic prototype and demonstration, not operational emergency dispatch.

## Reproduction order

1. Run `scripts/fetch_public_sources.sh` when all public endpoints are reachable.
2. Run `python3 scripts/build_scenario_ready_data.py`.
3. Run `scripts/build_geopackage.sh`.
4. Run `python3 scripts/validate_package.py`.

All spatial processed outputs use WGS84 (`EPSG:4326`).
