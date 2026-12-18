import json
import unittest
from pathlib import Path

from mcp import Client

from emergency_health_access.runtime.mcp_server import create_server
from emergency_health_access.gis.closure import service_area_layer


ROOT = Path(__file__).resolve().parents[2]


def payload(result):
    value = result.structured_content
    if value is None:
        value = json.loads(result.content[0].text)
    return value.get("result", value)


class ScenarioToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_coverage_and_hypothetical_closure_contract(self):
        async with Client(create_server(ROOT)) as client:
            coverage = payload(await client.call_tool("get_coverage_baseline", {"threshold_min": 20}))
            closure = payload(await client.call_tool("get_road_closure_comparison", {"closure_id": "VCL_0018"}))
            invalid = await client.call_tool("get_coverage_baseline", {"threshold_min": 12})
        self.assertEqual(sum(row["Coverage"] == "Within threshold" for row in coverage["data"]["rows"]), 613)
        self.assertEqual(coverage["data"]["metadata"]["analysis_status"], "provisional_not_operationally_verified")
        summary = closure["data"]["summary"]
        self.assertEqual(summary["effect"]["communities_with_finite_detour"], 3)
        self.assertEqual(summary["closure"]["segment_fid"], 7615)
        self.assertEqual(summary["closure"]["scenario_status"], "hypothetical_not_observed")
        self.assertEqual(summary["baseline"]["coverage_bands"]["unreachable"] + summary["baseline"]["coverage_bands"]["over_30_min"], 49)
        self.assertTrue(service_area_layer(ROOT, 20)["features"])
        self.assertTrue(service_area_layer(ROOT, 20, after_closure=True)["features"])
        self.assertTrue(invalid.is_error)
        self.assertIn("INVALID_THRESHOLD", invalid.content[0].text)

    async def test_route_and_network_distance(self):
        summary = json.loads((ROOT / "data/processed/scenario_4/closure_summary.json").read_text(encoding="utf-8"))
        sample = summary["example_route_same_facility"]
        import csv
        with (ROOT / "data/processed/scenario_3/community_coverage.csv").open(encoding="utf-8-sig", newline="") as source:
            place = next(row for row in csv.DictReader(source) if row["place_id"] == sample["place_id"])
        origin = {"longitude": float(place["longitude"]), "latitude": float(place["latitude"])}
        args = {"origin": origin, "destination_facility_id": sample["facility_id"]}
        async with Client(create_server(ROOT)) as client:
            before = payload(await client.call_tool("calculate_emergency_route", args))
            after = payload(await client.call_tool("calculate_alternative_route", args))
        self.assertEqual(before["data"]["total_minutes"], sample["baseline_time_min"])
        self.assertGreaterEqual(after["data"]["total_minutes"], before["data"]["total_minutes"])
        self.assertEqual(before["data"]["facility"]["facility_id"], after["data"]["facility"]["facility_id"])
        self.assertNotEqual(before["data"]["legs"], after["data"]["legs"])
        self.assertIn(7615, [leg["segment_fid"] for leg in before["data"]["legs"]])

    async def test_route_registration_preserves_main_contract(self):
        async with Client(create_server(ROOT)) as client:
            registered = (await client.list_tools()).tools
            names = [tool.name for tool in registered]
            self.assertEqual(len(names), len(set(names)))
            for name in ("calculate_emergency_route", "calculate_alternative_route"):
                tool, = [tool for tool in registered if tool.name == name]
                self.assertEqual(set(tool.input_schema["required"]), {"origin", "destination_facility_id"})
                self.assertNotIn("scenario_id", tool.input_schema["properties"])
            invalid = await client.call_tool("calculate_emergency_route", {
                "longitude": 35.2, "latitude": 32.1, "facility_id": "WB_FAC_00430"})
        self.assertTrue(invalid.is_error)
        self.assertIn("INVALID_ARGUMENTS", invalid.content[0].text)


if __name__ == "__main__":
    unittest.main()
