"""Rehearse scenarios 3/4 through the local MCP client and save verified outputs."""
import argparse
import asyncio
import csv
import json
from pathlib import Path
import time

from mcp import Client

from emergency_health_access.runtime.mcp_server import create_server

ROOT = Path(__file__).resolve().parents[1]


def payload(result):
    data = result.structured_content
    if data is None:
        data = json.loads(result.content[0].text)
    return data.get("result", data)


async def rehearse(output):
    started = time.perf_counter()
    summary = json.loads((ROOT / "data/processed/scenario_4/closure_summary.json").read_text(encoding="utf-8"))
    scenario = summary["closure"]["virtual_closure_id"]
    sample = summary["example_route_same_facility"]
    with (ROOT / "data/processed/scenario_3/community_coverage.csv").open(encoding="utf-8-sig", newline="") as stream:
        place = next(row for row in csv.DictReader(stream) if row["place_id"] == sample["place_id"])
    origin = dict(longitude=float(place["longitude"]), latitude=float(place["latitude"]),
                  facility_id=sample["facility_id"])
    transcript = []
    async with Client(create_server(ROOT)) as client:
        async def call(name, arguments):
            result = await client.call_tool(name, arguments)
            if result.is_error:
                raise RuntimeError(f"{name} failed {result.content}")
            response = payload(result)
            assert response["trace_id"] and response["schema_version"] == "1.0"
            transcript.append(dict(tool=name, arguments=arguments, response=response))
            return response["data"]

        for state, expected in (("baseline", summary["baseline"]), (scenario, summary["after_closure"])):
            for threshold in (10, 20, 30):
                result = await call("get_service_area", dict(threshold_min=threshold, scenario_id=state))
                assert result["served_communities"] == expected[f"within_{threshold}_min_communities"]
                layer = ROOT / result["layer_relative_path"]
                features = json.loads(layer.read_text(encoding="utf-8"))["features"]
                assert features and all(row["geometry"]["type"] == "LineString" for row in features)

        gaps = await call("get_uncovered_communities", dict(limit=5))
        assert gaps["total"] == 49 and len(gaps["items"]) == 5
        assert all(row["coverage_band"] != "unassessed_snap_too_far" for row in gaps["items"])
        closure = await call("simulate_road_closure", dict(scenario_id=scenario))
        assert closure["closure"] == summary["closure"]
        comparison = await call("compare_coverage", dict(scenario_id=scenario))
        assert comparison["effect"] == summary["effect"]
        before = await call("calculate_emergency_route", origin)
        after = await call("calculate_alternative_route", dict(origin, scenario_id=scenario))
        assert before["total_time_min"] == sample["baseline_time_min"]
        assert after["total_time_min"] == sample["detour_time_min"]
        assert before["end_node"] == after["end_node"]
        assert summary["closure"]["segment_fid"] not in [leg["segment_fid"] for leg in after["legs"]]
        nearest = await call("nearest_network_distance", {k: v for k, v in origin.items() if k != "facility_id"})
        assert nearest["network_distance_m"] >= 0
        invalid = await client.call_tool("get_service_area", dict(threshold_min=15))
        assert invalid.is_error and "INVALID_THRESHOLD" in invalid.content[0].text

    result = dict(review_date="2026-12-14", status="passed", execution="Local MCP client and server in process",
                  scope="Backend rehearsal for scenarios 3/4. Team attendance and UI acceptance are pending.",
                  elapsed_seconds=round(time.perf_counter() - started, 3), successful_tool_calls=len(transcript),
                  expected_error_check="INVALID_THRESHOLD", scenario_id=scenario,
                  facility_id=sample["facility_id"], calls=transcript)
    output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("status", "elapsed_seconds", "successful_tool_calls", "scenario_id")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs/scrum-20/demo_rehearsal.json")
    args = parser.parse_args()
    asyncio.run(rehearse(Path(args.output)))
