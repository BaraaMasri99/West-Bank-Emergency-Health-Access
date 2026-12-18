from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from emergency_health_access.contracts.catalogue_builder import (  # noqa: E402
    CRS,
    FACILITY_CLASS_BY_SOURCE_TYPE,
    PACKAGE_PREPARED_DATE,
    build_catalogues,
    build_facility_rows,
    build_locality_rows,
)


COMMON = PROJECT_ROOT / "data" / "processed" / "common"
FACILITY_SOURCE = COMMON / "West_Bank_Health_Facilities_Master.geojson"
LOCALITY_SOURCE = COMMON / "West_Bank_Community_Points_and_Population_2017.geojson"


class FacilityCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = build_facility_rows(FACILITY_SOURCE)

    def test_only_required_facility_classes_are_published(self) -> None:
        counts = Counter(row["facility_class"] for row in self.rows)
        self.assertEqual(
            counts,
            {
                "clinic": 552,
                "hospital": 207,
                "ambulance_center": 31,
                "emergency_center": 12,
            },
        )
        self.assertEqual(len(self.rows), 802)

    def test_facility_ids_and_coordinates_are_valid(self) -> None:
        ids = [row["facility_id"] for row in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        for row in self.rows:
            self.assertTrue(-180 <= float(row["longitude"]) <= 180)
            self.assertTrue(-90 <= float(row["latitude"]) <= 90)
            self.assertEqual(row["crs"], CRS)
            self.assertEqual(row["is_synthetic"], "false")

    def test_unknown_source_date_is_not_fabricated(self) -> None:
        for row in self.rows:
            self.assertEqual(row["source_date"], "unknown")
            self.assertEqual(row["package_prepared_date"], PACKAGE_PREPARED_DATE)

    def test_mapping_covers_only_explicit_supported_source_types(self) -> None:
        published_source_types = {row["source_facility_type"] for row in self.rows}
        self.assertEqual(published_source_types, set(FACILITY_CLASS_BY_SOURCE_TYPE))


class LocalityCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = build_locality_rows(LOCALITY_SOURCE)

    def test_all_localities_receive_unique_proposed_place_ids(self) -> None:
        self.assertEqual(len(self.rows), 850)
        place_ids = [row["place_id"] for row in self.rows]
        self.assertEqual(len(place_ids), len(set(place_ids)))
        self.assertTrue(all(value.startswith("WB_PLACE_PRCS_") for value in place_ids))

    def test_duplicate_source_ids_are_preserved_but_disambiguated(self) -> None:
        source_counts = Counter(row["source_place_id"] for row in self.rows)
        self.assertEqual(source_counts["502778"], 2)
        self.assertEqual(source_counts["0"], 2)
        for source_id in ("502778", "0"):
            place_ids = {
                row["place_id"]
                for row in self.rows
                if row["source_place_id"] == source_id
            }
            self.assertEqual(len(place_ids), 2)

    def test_place_ids_are_deterministic(self) -> None:
        second_build = build_locality_rows(LOCALITY_SOURCE)
        self.assertEqual(
            [row["place_id"] for row in self.rows],
            [row["place_id"] for row in second_build],
        )

    def test_missing_locality_type_is_explicit(self) -> None:
        self.assertEqual(
            sum(row["locality_type"] == "unknown" for row in self.rows), 313
        )

    def test_nonnumeric_population_notes_are_preserved_without_becoming_numbers(self) -> None:
        descriptive = [
            row
            for row in self.rows
            if row["population_2017"] == "unknown"
            and row["population_2017_source_value"] not in {"NA", "unknown"}
        ]
        self.assertEqual(len(descriptive), 8)
        self.assertTrue(all(row["population_source"] for row in self.rows))
        self.assertIn(
            "with Sheikh Jarrah",
            {row["population_2017_source_value"] for row in descriptive},
        )


class CatalogueOutputTests(unittest.TestCase):
    def test_csv_outputs_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)
            counts = build_catalogues(PROJECT_ROOT, output_dir)
            self.assertEqual(
                counts,
                {"facilities": 802, "locality_centroids": 850, "spatial_layers": 11},
            )
            for filename, expected_count in (
                ("facilities.csv", 802),
                ("locality_centroids.csv", 850),
                ("spatial_layers.csv", 11),
            ):
                with (output_dir / filename).open(encoding="utf-8-sig", newline="") as handle:
                    rows = list(csv.DictReader(handle))
                self.assertEqual(len(rows), expected_count)


if __name__ == "__main__":
    unittest.main()
