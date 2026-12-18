"""Verify G2 outputs through main's canonical MCP tools and saved layer reader."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import csv
import json
from pathlib import Path
import time

from mcp import Client

from emergency_health_access.gis.closure import service_area_layer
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
    origin = {"longitude": float(place["longitude"]), "latitude": float(place["latitude"])}
    transcript, layers = [], []
    async with Client(create_server(ROOT)) as client:
        async def call(name, arguments):
            result = await client.call_tool(name, arguments)
            if result.is_error:
                raise RuntimeError(f"{name} failed {result.content}")
            response = payload(result)
            assert response["trace_id"] and response["schema_version"] == "1.0"
            transcript.append(dict(tool=name, arguments=arguments, response=response))
            return response["data"]

        for threshold in (10, 20, 30):
            coverage = await call("get_coverage_baseline", {"threshold_min": threshold})
            counts = Counter(row["Coverage"] for row in coverage["rows"])
            assert counts["Within threshold"] == summary["baseline"][f"within_{threshold}_min_communities"]
            if threshold == 30:
                assert counts["Unreachable on network"] + counts["Over threshold"] == 49

        comparison = await call("get_road_closure_comparison", {"closure_id": scenario})
        assert comparison["summary"] == summary
        for after in (False, True):
            state = "closure" if after else "baseline"
            for threshold in (10, 20, 30):
                layer = service_area_layer(ROOT, threshold, after_closure=after)
                count = len(layer["features"])
                assert count == summary["service_area_line_feature_counts"][state][str(threshold)]
                layers.append({"scenario": state, "threshold_min": threshold, "line_features": count})

        arguments = {"origin": origin, "destination_facility_id": sample["facility_id"]}
        before = await call("calculate_emergency_route", arguments)
        alternate = await call("calculate_alternative_route", arguments)
        assert before["total_minutes"] == sample["baseline_time_min"]
        assert before["facility"]["facility_id"] == alternate["facility"]["facility_id"]
        assert before["legs"] != alternate["legs"]
        assert alternate["total_minutes"] >= before["total_minutes"]
        # Main's alternate route is not defined as a selected-road closure.
        # Closure-specific geometry and deltas come from the comparison tool.
        invalid = await client.call_tool("get_coverage_baseline", {"threshold_min": 15})
        assert invalid.is_error and "INVALID_THRESHOLD" in invalid.content[0].text

    result = dict(finished_at_utc=datetime.now(timezone.utc).isoformat(), status="passed",
                  execution="Current canonical MCP client/server plus main's saved service-area reader",
                  scope="Local G2 integration rehearsal, not hosted or reviewer acceptance.",
                  elapsed_seconds=round(time.perf_counter() - started, 3),
                  successful_tool_calls=len(transcript), expected_error_check="INVALID_THRESHOLD",
                  scenario_id=scenario, facility_id=sample["facility_id"],
                  service_area_checks=layers, calls=transcript)
    output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: result[key] for key in ("status", "elapsed_seconds", "successful_tool_calls", "scenario_id")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=".g2-runs/demo_rehearsal.json")
    args = parser.parse_args()
    asyncio.run(rehearse(Path(args.output)))
