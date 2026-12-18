from __future__ import annotations

import csv
import json
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from emergency_health_access.contracts.handoff_builder import (  # noqa: E402
    build_handoffs,
)


class HandoffBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.counts = build_handoffs(PROJECT_ROOT)
        catalogue_dir = PROJECT_ROOT / "data" / "catalogues"
        with (catalogue_dir / "rag_evidence.jsonl").open(encoding="utf-8") as handle:
            cls.evidence = [json.loads(line) for line in handle if line.strip()]
        with (catalogue_dir / "frontend_contract_examples.json").open(
            encoding="utf-8"
        ) as handle:
            cls.examples = json.load(handle)
        with (catalogue_dir / "handoff_manifest.json").open(encoding="utf-8") as handle:
            cls.manifest = json.load(handle)

    def test_rag_evidence_has_all_facilities_and_layers(self) -> None:
        self.assertEqual(self.counts["rag_evidence"], 813)
        self.assertEqual(len(self.evidence), 813)
        types = [row["evidence_type"] for row in self.evidence]
        self.assertEqual(types.count("facility"), 802)
        self.assertEqual(types.count("spatial_layer"), 11)
        ids = [row["evidence_id"] for row in self.evidence]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_rag_record_has_grounding_and_limitations(self) -> None:
        for row in self.evidence:
            self.assertTrue(row["title"])
            self.assertTrue(row["text"])
            self.assertTrue(row["record"])
            self.assertTrue(row["limitations"])

    def test_frontend_examples_use_json_types(self) -> None:
        facility = self.examples["facility_example"]
        place = self.examples["place_example"]
        layer = self.examples["spatial_layer_example"]
        self.assertIsInstance(facility["longitude"], float)
        self.assertIsInstance(facility["emergency_capability_indicated"], bool)
        self.assertIsInstance(place["latitude"], float)
        self.assertIsInstance(layer["feature_count"], int)
        self.assertIsInstance(layer["invalid_geometry_count"], int)
        self.assertIsInstance(layer["is_synthetic"], bool)
        self.assertEqual(
            self.examples["contract_status"],
            "proposed_pending_mohammad_basel_review",
        )

    def test_every_locality_can_be_converted_to_the_frontend_contract(self) -> None:
        from emergency_health_access.contracts.handoff_builder import locality_to_json

        catalogue_path = PROJECT_ROOT / "data" / "catalogues" / "locality_centroids.csv"
        with catalogue_path.open(encoding="utf-8-sig", newline="") as handle:
            localities = [locality_to_json(row) for row in csv.DictReader(handle)]
        self.assertEqual(len(localities), 850)
        self.assertEqual(
            sum(row["population_2017"] == "unknown" for row in localities), 8
        )

    def test_manifest_does_not_claim_review_approval(self) -> None:
        self.assertEqual(
            self.manifest["review_status"], "pending_mohammad_and_basel_review"
        )
        consumers = {item["consumer"] for item in self.manifest["deliverables"]}
        self.assertIn("Mohammad/frontend", consumers)
        self.assertIn("Basel/RAG", consumers)


if __name__ == "__main__":
    unittest.main()
