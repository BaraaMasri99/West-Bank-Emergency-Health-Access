#!/usr/bin/env bash
set -euo pipefail

PACKAGE_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUTPUT="$PACKAGE_ROOT/processed/West_Bank_Emergency_Access_Real_Data.gpkg"

if [[ -f "$OUTPUT" ]]; then
  rm -f "$OUTPUT"
fi

ogr2ogr -f GPKG "$OUTPUT" \
  "$PACKAGE_ROOT/processed/common/West_Bank_Community_Points_and_Population_2017.geojson" \
  -nln communities_population_2017 -nlt POINT

add_layer() {
  local source_path="$1"
  local layer_name="$2"
  local geometry_type="$3"
  ogr2ogr -f GPKG -update -append "$OUTPUT" "$source_path" \
    -nln "$layer_name" -nlt "$geometry_type" -skipfailures
}

add_layer "$PACKAGE_ROOT/processed/common/West_Bank_Community_Census_Boundaries_2017.geojson" community_boundaries_2017 PROMOTE_TO_MULTI
add_layer "$PACKAGE_ROOT/processed/common/West_Bank_Road_Network_OSM_Derived_PRCS.geojson" roads_osm_derived MULTILINESTRING
add_layer "$PACKAGE_ROOT/processed/common/West_Bank_Health_Facilities_Master.geojson" health_facilities_master POINT
add_layer "$PACKAGE_ROOT/processed/scenario_1/West_Bank_Emergency_and_Clinical_Facilities_for_Routing.geojson" emergency_clinical_facilities POINT
add_layer "$PACKAGE_ROOT/processed/common/West_Bank_Access_Obstacles_and_Closures_Dated.geojson" dated_access_obstacles GEOMETRY
add_layer "$PACKAGE_ROOT/raw/ocha/West_Bank_Main_Roads_OCHA.geojson" main_roads_ocha MULTILINESTRING
add_layer "$PACKAGE_ROOT/raw/geomolg/West_Bank_Areas_A_B_C_Current_GeoMOLG.geojson" areas_a_b_c PROMOTE_TO_MULTI
add_layer "$PACKAGE_ROOT/raw/geomolg/West_Bank_Land_Cover_GeoMOLG.geojson" land_cover PROMOTE_TO_MULTI
add_layer "$PACKAGE_ROOT/raw/geomolg/West_Bank_Spatial_Development_Guiding_Plan_Boundaries_GeoMOLG.geojson" spatial_development_plans PROMOTE_TO_MULTI
add_layer "$PACKAGE_ROOT/raw/geomolg/West_Bank_Natural_Reserves_Proposed_Amendments_GeoMOLG.geojson" proposed_natural_reserve_amendments PROMOTE_TO_MULTI
add_layer "$PACKAGE_ROOT/raw/geomolg/West_Bank_Proposed_Public_Facilities_GeoMOLG.geojson" proposed_public_facilities POINT

echo "Created $OUTPUT"
