from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from emergency_health_access.contracts.catalogue_validation import (  # noqa: E402
    validate_catalogues,
)


class CatalogueValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = validate_catalogues(PROJECT_ROOT)

    def test_complete_validation_passes(self) -> None:
        self.assertEqual(self.report["status"], "PASS")
        self.assertEqual(self.report["failed_check_count"], 0)
        self.assertGreaterEqual(len(self.report["checks"]), 18)

    def test_all_record_counts_are_reported(self) -> None:
        self.assertEqual(
            self.report["catalogue_counts"],
            {"facilities": 802, "locality_centroids": 850, "spatial_layers": 11},
        )

    def test_original_source_checksums_pass(self) -> None:
        integrity = self.report["source_integrity"]
        self.assertEqual(integrity["checked"], 46)
        self.assertEqual(integrity["missing"], [])
        self.assertEqual(integrity["mismatches"], [])

    def test_shared_schemas_are_valid_json_contracts(self) -> None:
        for filename in (
            "facility.schema.json",
            "place.schema.json",
            "spatial_layer.schema.json",
        ):
            with (PROJECT_ROOT / "schemas" / filename).open(encoding="utf-8") as handle:
                schema = json.load(handle)
            self.assertEqual(schema["type"], "object")
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(set(schema["required"]), set(schema["properties"]))
            self.assertIn("pending Mohammad and Basel review", schema["description"])

    def test_known_limitations_remain_visible(self) -> None:
        warnings = " ".join(self.report["warnings"])
        self.assertIn("proposed", warnings)
        self.assertIn("not operationally verified", warnings)
        self.assertIn("not an official update date", warnings)
        self.assertIn("not live traffic", warnings)


if __name__ == "__main__":
    unittest.main()
