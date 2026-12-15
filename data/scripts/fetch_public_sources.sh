#!/usr/bin/env bash
set -euo pipefail

PACKAGE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RAW_DIR="$PACKAGE_DIR/raw"
FETCH="$PACKAGE_DIR/scripts/fetch_arcgis_geojson.py"

mkdir -p \
  "$RAW_DIR/geomolg" \
  "$RAW_DIR/ocha" \
  "$RAW_DIR/prcs" \
  "$RAW_DIR/osm" \
  "$RAW_DIR/pcbs_metadata" \
  "$RAW_DIR/moh_reference"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/Communities_06/MapServer/1" \
  "$RAW_DIR/geomolg/Palestine_Communities_and_Population_2017_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/Boundaries_03/MapServer/4" \
  "$RAW_DIR/geomolg/Palestine_Community_Census_Boundaries_2017_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/Facilities_OMS_02/MapServer/0" \
  "$RAW_DIR/geomolg/West_Bank_Health_and_Emergency_Facilities_OSM_Source_GeoMOLG.geojson" \
  --where "type IN ('hospital','clinic','doctors','pharmacy','nursing_home','emergency_access')"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/ABC_Areas_JurisdictionBorders_07/MapServer/0" \
  "$RAW_DIR/geomolg/West_Bank_Areas_A_B_C_Current_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/MiscellaneousLayers_02/MapServer/1" \
  "$RAW_DIR/geomolg/West_Bank_Land_Cover_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/NaturalReserves_Amendments/MapServer/0" \
  "$RAW_DIR/geomolg/West_Bank_Natural_Reserves_Proposed_Amendments_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/NaturalReserves_Amendments/MapServer/1" \
  "$RAW_DIR/geomolg/West_Bank_Natural_Reserves_Approved_Amendments_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/Communities_06/MapServer/3" \
  "$RAW_DIR/geomolg/GeoMOLG_Community_UMP_Attribute_Table_No_Geometry.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/SpatialDevlopmentGuidingPlans_02/MapServer/3" \
  "$RAW_DIR/geomolg/West_Bank_Spatial_Development_Guiding_Plan_Boundaries_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://orthophotos.geomolg.ps/adaptor/rest/services/SpatialDevlopmentGuidingPlans_02/MapServer/0" \
  "$RAW_DIR/geomolg/West_Bank_Proposed_Public_Facilities_GeoMOLG.geojson"

python3 "$FETCH" \
  "https://gis.unocha.org/server/rest/services/Hosted/Roads_Main/FeatureServer/0" \
  "$RAW_DIR/ocha/West_Bank_Main_Roads_OCHA.geojson"

python3 "$FETCH" \
  "https://gis.unocha.org/server/rest/services/Hosted/Closures_Nov_2025__view/FeatureServer/0" \
  "$RAW_DIR/ocha/West_Bank_Access_Closures_OCHA_Snapshot_2025.geojson"

python3 "$FETCH" \
  "https://gis.unocha.org/server/rest/services/Hosted/BarrierGates2025_view/FeatureServer/0" \
  "$RAW_DIR/ocha/West_Bank_Barrier_Gates_2025_OCHA.geojson"

python3 "$FETCH" \
  "https://gis.unocha.org/server/rest/services/Hosted/Closure_linear_2022a/FeatureServer/0" \
  "$RAW_DIR/ocha/West_Bank_Linear_Access_Closures_2022_OCHA.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=e&id=2&v=1706115199-236766" \
  -o "$RAW_DIR/prcs/Palestine_Health_Facilities_PRCS_GIS.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=e&id=3&v=1706115222-413533" \
  -o "$RAW_DIR/prcs/Palestine_Communities_and_Population_2017_PRCS_GIS.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=e&id=1&v=1794231915-8607954" \
  -o "$RAW_DIR/prcs/Palestine_Road_Network_PRCS_GIS.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=c&id=8&v=1707145667-10619" \
  -o "$RAW_DIR/prcs/West_Bank_PRCS_Emergency_Medical_Service_Centers.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=c&id=10&v=1707149332-1434" \
  -o "$RAW_DIR/prcs/West_Bank_PRCS_Hospitals.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=c&id=2&v=1707149434-4616" \
  -o "$RAW_DIR/prcs/West_Bank_PRCS_Branches.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://gis.palestinercs.org/prcs_geo.php?t=c&id=5&v=1707296931-65980" \
  -o "$RAW_DIR/prcs/West_Bank_Access_Closures_PRCS_GIS.geojson"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://catalog.ihsn.org/api/catalog/WBG_2003_AHSS_v01_M" \
  -o "$RAW_DIR/pcbs_metadata/PCBS_Access_to_Health_Services_Survey_2003_Metadata.json"

curl -L --fail --retry 3 -A "Mozilla/5.0" \
  "https://catalog.ihsn.org/api/catalog/WBG_2003_AHSS_v01_M/variables" \
  -o "$RAW_DIR/pcbs_metadata/PCBS_Access_to_Health_Services_Survey_2003_Variables.json"

echo "MoH structured download and the large Geofabrik PBF are documented as unavailable/optional; they are not required by this reproducible fetch script."

echo "Public-source fetching completed."
