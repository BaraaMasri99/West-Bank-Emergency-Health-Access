import json
import unittest
from pathlib import Path

from mcp import Client

from emergency_health_access.runtime.mcp_server import create_server


ROOT = Path(__file__).resolve().parents[2]


def payload(result):
    value = result.structured_content
    if value is None:
        value = json.loads(result.content[0].text)
    return value.get("result", value)


class ScenarioToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_coverage_and_hypothetical_closure_contract(self):
        async with Client(create_server(ROOT)) as client:
            coverage = payload(await client.call_tool("get_service_area", {"threshold_min": 20}))
            gaps = payload(await client.call_tool("get_uncovered_communities", {"limit": 5}))
            self.assertEqual(gaps["data"]["total"], 49)
            simulation = payload(await client.call_tool("simulate_road_closure", {"scenario_id": "VCL_0018"}))
            self.assertEqual(simulation["data"]["closure"]["segment_fid"], 7615)
            closure = payload(await client.call_tool("compare_coverage", {"scenario_id": "VCL_0018"}))
            invalid = await client.call_tool("get_service_area", {"threshold_min": 12})
        self.assertEqual(coverage["data"]["served_communities"], 613)
        self.assertEqual(coverage["data"]["metadata"]["analysis_status"], "provisional_not_operationally_verified")
        self.assertEqual(closure["data"]["effect"]["communities_with_finite_detour"], 3)
        self.assertEqual(closure["data"]["closure"]["scenario_status"], "hypothetical_not_observed")
        self.assertTrue(invalid.is_error)
        self.assertIn("INVALID_THRESHOLD", invalid.content[0].text)

    async def test_route_and_network_distance(self):
        summary = json.loads((ROOT / "data/processed/scenario_4/closure_summary.json").read_text(encoding="utf-8"))
        sample = summary["example_route_same_facility"]
        import csv
        with (ROOT / "data/processed/scenario_3/community_coverage.csv").open(encoding="utf-8-sig", newline="") as source:
            place = next(row for row in csv.DictReader(source) if row["place_id"] == sample["place_id"])
        args = {"longitude": float(place["longitude"]), "latitude": float(place["latitude"]), "facility_id": sample["facility_id"]}
        async with Client(create_server(ROOT)) as client:
            before = payload(await client.call_tool("calculate_emergency_route", args))
            after = payload(await client.call_tool("calculate_alternative_route", {**args, "scenario_id": "VCL_0018"}))
            nearest = payload(await client.call_tool("nearest_network_distance", {"longitude": args["longitude"], "latitude": args["latitude"]}))
        self.assertLess(before["data"]["total_time_min"], after["data"]["total_time_min"])
        self.assertIn(7615, [leg["segment_fid"] for leg in before["data"]["legs"]])
        self.assertNotIn(7615, [leg["segment_fid"] for leg in after["data"]["legs"]])
        self.assertGreaterEqual(nearest["data"]["network_distance_m"], 0)


if __name__ == "__main__":
    unittest.main()
