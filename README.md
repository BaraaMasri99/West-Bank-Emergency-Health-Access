# West-Bank-Emergency-Health-Access
A GIS and machine learning tool for the West Bank that maps emergency facilities, estimates travel times and service coverage, simulates road closures, and predicts barriers to healthcare access.

## Shared data baseline

The supplied data package is preserved under `data/`, including its original relative paths. Read [data/README.md](data/README.md) and [data/TEAM_DATA_NOTES.md](data/TEAM_DATA_NOTES.md) before use. This is a scaffold, not a completed application.

## SCRUM-4 road network review

Open [`data/qgis/West_Bank_Emergency_Access_Network_Review.qgz`](data/qgis/West_Bank_Emergency_Access_Network_Review.qgz) in QGIS for the saved network review map. Road GeoPackages are in `data/processed/road_network/`, audit tables are in `data/processed/road_network/review/`, and the generating scripts are in `src/emergency_health_access/network/`. Read [`docs/scrum-4/README.md`](docs/scrum-4/README.md) for the results, assumptions, and remaining checks.
