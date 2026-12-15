"""Read-only, provisional SCRUM-11 network analysis MCP tools."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from mcp.server import MCPServer
from mcp.server.mcpserver import Context

from emergency_health_access.network.scrum11_engine import METADATA, ScenarioEngine



def register_scrum11_tools(
    server: MCPServer,
    project_root: Path,
    trace_id: Callable[[Context], str],
    success: Callable[[str, Any], dict[str, Any]],
    fail: Callable[..., Any],
) -> None:
    """Register queries without loading the GIS graph until one is called."""

    @lru_cache(maxsize=1)
    def engine() -> ScenarioEngine:
        return ScenarioEngine(project_root)

    @lru_cache(maxsize=1)
    def closure_summary() -> dict[str, Any]:
        return json.loads((project_root / "data/processed/scenario_4/closure_summary.json").read_text(encoding="utf-8"))

    def selected_id():
        return closure_summary()["closure"]["virtual_closure_id"]

    def scenario_graph(scenario_id: str, request_id: str):
        gis = engine()
        if scenario_id == "baseline":
            return gis.graph
        if scenario_id == selected_id():
            return gis.closed_graph(int(closure_summary()["closure"]["segment_fid"]))
        fail("INVALID_SCENARIO", f"Use baseline or {selected_id()}.", request_id)

    def snap(longitude: float, latitude: float, request_id: str):
        try:
            return engine().snap_wgs84(longitude, latitude)
        except ValueError as exc:
            code = "SNAP_TOO_FAR" if "beyond" in str(exc) else "INVALID_COORDINATE"
            fail(code, str(exc), request_id)

    def route(longitude: float, latitude: float, facility_id: str, scenario_id: str, request_id: str):
        gis = engine()
        if facility_id not in gis.centres:
            fail("FACILITY_NOT_FOUND", "Facility is not in the provisional centre set.", request_id)
        graph = scenario_graph(scenario_id, request_id)
        start_node, snap_m = snap(longitude, latitude, request_id)
        end_node = int(gis.centres[facility_id]["candidate_node_id"])
        try:
            result = gis.route(start_node, end_node, graph)
        except ValueError as exc:
            fail("NO_ROUTE", str(exc), request_id)
        result["facility_id"] = facility_id
        result["origin_snap_m"] = snap_m
        result["scenario_id"] = scenario_id
        result["metadata"] = METADATA
        return result

    @server.tool()
    def calculate_emergency_route(longitude: float, latitude: float, facility_id: str, ctx: Context) -> dict[str, Any]:
        """Route WGS84 origin to provisional facility on baseline graph; minutes and metres."""
        rid = trace_id(ctx)
        return success(rid, route(longitude, latitude, facility_id, "baseline", rid))

    @server.tool()
    def calculate_alternative_route(longitude: float, latitude: float, facility_id: str, scenario_id: str, ctx: Context) -> dict[str, Any]:
        """Route with one hypothetical synthetic road segment removed."""
        rid = trace_id(ctx)
        if scenario_id != selected_id():
            fail("INVALID_SCENARIO", f"Only {selected_id()} is available.", rid)
        return success(rid, route(longitude, latitude, facility_id, scenario_id, rid))

    @server.tool()
    def nearest_network_distance(longitude: float, latitude: float, ctx: Context, scenario_id: str = "baseline") -> dict[str, Any]:
        """Shortest road distance from a WGS84 origin to a provisional centre."""
        rid = trace_id(ctx)
        gis = engine()
        graph = scenario_graph(scenario_id, rid)
        node_id, snap_m = snap(longitude, latitude, rid)
        distances, paths = gis.nearest_distances(graph)
        if node_id not in distances:
            fail("NO_ROUTE", "No centre is reachable from the snapped road node.", rid)
        centre_id = gis.centres_by_node[paths[node_id][0]][0]
        return success(rid, {"scenario_id": scenario_id, "facility_id": centre_id, "network_distance_m": round(distances[node_id], 2), "origin_snap_m": snap_m, "distance_excludes_snap_m": True, "metadata": METADATA})

    @server.tool()
    def get_service_area(threshold_min: int, ctx: Context, scenario_id: str = "baseline") -> dict[str, Any]:
        """Locate a 10, 20, or 30 minute provisional reachable-road GeoJSON layer."""
        rid = trace_id(ctx)
        if threshold_min not in (10, 20, 30):
            fail("INVALID_THRESHOLD", "threshold_min must be 10, 20, or 30.", rid)
        scenario_graph(scenario_id, rid)
        rel = (f"data/processed/scenario_3/service_area_{threshold_min}_min.geojson" if scenario_id == "baseline" else f"data/processed/scenario_4/closure_service_area_{threshold_min}_min.geojson")
        summary = closure_summary()["baseline" if scenario_id == "baseline" else "after_closure"]
        return success(rid, {"scenario_id": scenario_id, "threshold_min": threshold_min, "layer_relative_path": rel, "geometry_type": "LineString (reachable road portions)", "served_communities": summary[f"within_{threshold_min}_min_communities"], "served_known_population_2017": summary[f"within_{threshold_min}_min_known_population_2017"], "metadata": METADATA})

    @server.tool()
    def simulate_road_closure(scenario_id: str, ctx: Context) -> dict[str, Any]:
        """Describe a precomputed hypothetical full closure, never a live obstacle."""
        rid = trace_id(ctx)
        scenario_graph(scenario_id, rid)
        if scenario_id == "baseline":
            fail("INVALID_SCENARIO", "Select the hypothetical closure scenario.", rid)
        summary = closure_summary()
        return success(rid, {"closure": summary["closure"], "example_route_same_facility": summary["example_route_same_facility"], "selected_segment_layer": "data/processed/scenario_4/selected_closed_segment.geojson", "metadata": METADATA})

    @server.tool()
    def compare_coverage(scenario_id: str, ctx: Context) -> dict[str, Any]:
        """Compare baseline and hypothetical 10/20/30 minute community coverage."""
        rid = trace_id(ctx)
        scenario_graph(scenario_id, rid)
        if scenario_id == "baseline":
            fail("INVALID_SCENARIO", "Select the hypothetical closure scenario.", rid)
        summary = closure_summary()
        return success(rid, {"scenario_id": scenario_id, "closure": summary["closure"], "baseline": summary["baseline"], "after_closure": summary["after_closure"], "effect": summary["effect"], "comparison_relative_path": "data/processed/scenario_4/closure_community_comparison.csv", "metadata": METADATA})

    @server.tool()
    def get_uncovered_communities(ctx: Context, limit: int = 20) -> dict[str, Any]:
        """Return ranked communities outside 30 minutes or unreachable; exclude unassessed snaps."""
        rid = trace_id(ctx)
        if not 1 <= limit <= 100:
            fail("INVALID_LIMIT", "limit must be 1 to 100.", rid)
        import csv
        with (project_root / "data/processed/scenario_3/uncovered_communities_ranked.csv").open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source))
        return success(rid, {"total": len(rows), "items": rows[:limit], "metadata": METADATA})
