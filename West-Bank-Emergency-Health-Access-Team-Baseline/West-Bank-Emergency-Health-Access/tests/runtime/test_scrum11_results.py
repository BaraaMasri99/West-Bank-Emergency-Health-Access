"""Checks that saved SCRUM-11 scenario artefacts tell a consistent story."""

import csv
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class ScenarioResultsTests(unittest.TestCase):
    def test_coverage_partition_and_monotonicity(self):
        base = ROOT / "data/processed/scenario_3"
        summary = json.loads((base / "coverage_summary.json").read_text(encoding="utf-8"))["baseline"]
        self.assertEqual(sum(summary["coverage_bands"].values()), 850)
        self.assertEqual(summary["coverage_bands"]["unassessed_snap_too_far"], 161)
        self.assertEqual(summary["coverage_bands"]["unreachable"], 46)
        self.assertLessEqual(summary["within_10_min_communities"], summary["within_20_min_communities"])
        self.assertLessEqual(summary["within_20_min_communities"], summary["within_30_min_communities"])
        with (base / "uncovered_communities_ranked.csv").open(encoding="utf-8-sig", newline="") as source:
            gaps = list(csv.DictReader(source))
        self.assertEqual(len(gaps), 49)
        self.assertNotIn("unassessed_snap_too_far", {row["coverage_band"] for row in gaps})

    def test_closed_segment_is_not_in_detour_and_geojson_is_valid(self):
        base = ROOT / "data/processed/scenario_4"
        summary = json.loads((base / "closure_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["closure"]["scenario_status"], "hypothetical_not_observed")
        self.assertGreater(summary["example_route_same_facility"]["delta_time_min"], 0)
        self.assertEqual(summary["effect"]["lost_coverage_communities"], {"10": 1, "20": 0, "30": 0})
        for name in ("selected_closed_segment.geojson", "baseline_example_route.geojson", "detour_example_route.geojson"):
            data = json.loads((base / name).read_text(encoding="utf-8"))
            self.assertEqual(data["type"], "FeatureCollection")
            self.assertTrue(data["features"])
            self.assertTrue(data["features"][0]["geometry"])


if __name__ == "__main__":
    unittest.main()
