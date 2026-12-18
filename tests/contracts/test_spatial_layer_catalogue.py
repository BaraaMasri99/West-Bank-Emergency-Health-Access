from __future__ import annotations

import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from emergency_health_access.contracts.catalogue_builder import (  # noqa: E402
    PACKAGE_PREPARED_DATE,
    build_spatial_layer_rows,
)


class SpatialLayerCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = build_spatial_layer_rows(PROJECT_ROOT)
        cls.by_id = {row["layer_id"]: row for row in cls.rows}

    def test_catalogues_all_supplied_geomolg_and_osm_derived_layers(self) -> None:
        self.assertEqual(len(self.rows), 11)
        self.assertEqual(len(self.by_id), 11)
        self.assertEqual(
            sum("GeoMOLG" in row["source_family"] for row in self.rows), 10
        )
        self.assertIn("WB_LAYER_OSM_DERIVED_ROADS_PRCS", self.by_id)

    def test_feature_counts_come_from_actual_local_files(self) -> None:
        expected = {
            "WB_LAYER_GEOMOLG_COMMUNITY_UMP": 1564,
            "WB_LAYER_GEOMOLG_COMMUNITIES_2017": 1047,
            "WB_LAYER_GEOMOLG_CENSUS_BOUNDARIES_2017": 599,
            "WB_LAYER_GEOMOLG_AREAS_ABC": 241,
            "WB_LAYER_GEOMOLG_OSM_HEALTH_FACILITIES": 1148,
            "WB_LAYER_GEOMOLG_LAND_COVER": 3395,
            "WB_LAYER_GEOMOLG_NATURAL_RESERVES_PROPOSED": 3,
            "WB_LAYER_GEOMOLG_NATURAL_RESERVES_APPROVED": 0,
            "WB_LAYER_GEOMOLG_PROPOSED_PUBLIC_FACILITIES": 111,
            "WB_LAYER_GEOMOLG_SPATIAL_DEVELOPMENT_PLANS": 10,
            "WB_LAYER_OSM_DERIVED_ROADS_PRCS": 19903,
        }
        self.assertEqual(
            {row["layer_id"]: row["feature_count"] for row in self.rows}, expected
        )

    def test_access_services_and_attributes_are_present(self) -> None:
        for row in self.rows:
            self.assertTrue(row["access_service_url"].startswith("https://"))
            self.assertGreater(row["attribute_count"], 0)
            self.assertNotEqual(row["available_attributes"], "")
            self.assertNotEqual(row["intended_use"], "")
            self.assertNotEqual(row["limitations"], "")

    def test_invalid_source_geometries_are_exposed_not_silently_repaired(self) -> None:
        invalid = {
            row["layer_id"]: row["invalid_geometry_count"]
            for row in self.rows
            if row["invalid_geometry_count"]
        }
        self.assertEqual(
            invalid,
            {
                "WB_LAYER_GEOMOLG_CENSUS_BOUNDARIES_2017": 2,
                "WB_LAYER_GEOMOLG_LAND_COVER": 5,
            },
        )
        for layer_id in invalid:
            self.assertIn("self-intersections", self.by_id[layer_id]["limitations"])
            self.assertEqual(
                self.by_id[layer_id]["geometry_validation_method"],
                "QGIS_3.44.15_OGR_ST_IsValid",
            )

    def test_estimated_date_is_transparent(self) -> None:
        for row in self.rows:
            self.assertEqual(row["estimated_source_date"], PACKAGE_PREPARED_DATE)
            self.assertEqual(
                row["date_status"],
                "estimated_from_package_prepared_date_not_source_update_date",
            )

    def test_osm_derived_roads_are_not_described_as_live(self) -> None:
        roads = self.by_id["WB_LAYER_OSM_DERIVED_ROADS_PRCS"]
        self.assertEqual(roads["geometry_type"], "MultiLineString")
        self.assertEqual(roads["local_file_crs"], "EPSG:4326")
        self.assertIn("Not live traffic", roads["limitations"])
        self.assertIn("snapshot timestamp", roads["limitations"])

    def test_empty_approved_reserve_layer_is_not_hidden(self) -> None:
        layer = self.by_id["WB_LAYER_GEOMOLG_NATURAL_RESERVES_APPROVED"]
        self.assertEqual(layer["feature_count"], 0)
        self.assertIn("0 local features", layer["geometry_type"])
        self.assertEqual(
            layer["verification_status"], "source_metadata_verified_empty_download"
        )

    def test_ump_is_a_populated_non_spatial_table(self) -> None:
        layer = self.by_id["WB_LAYER_GEOMOLG_COMMUNITY_UMP"]
        self.assertEqual(layer["feature_count"], 1564)
        self.assertEqual(layer["geometry_type"], "None (attribute table)")
        self.assertEqual(layer["source_service_crs"], "not_applicable")
        self.assertEqual(layer["local_file_crs"], "not_applicable")

    def test_reference_year_is_only_claimed_when_evidenced(self) -> None:
        self.assertEqual(
            self.by_id["WB_LAYER_GEOMOLG_COMMUNITIES_2017"]["reference_year"],
            "2017",
        )
        self.assertEqual(
            self.by_id["WB_LAYER_GEOMOLG_CENSUS_BOUNDARIES_2017"][
                "reference_year"
            ],
            "2017",
        )
        self.assertEqual(
            self.by_id["WB_LAYER_OSM_DERIVED_ROADS_PRCS"]["reference_year"],
            "unknown",
        )


if __name__ == "__main__":
    unittest.main()
