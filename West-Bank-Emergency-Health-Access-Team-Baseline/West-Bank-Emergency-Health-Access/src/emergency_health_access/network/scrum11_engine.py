"""Provisional network coverage and hypothetical road-closure calculations."""

from __future__ import annotations

import csv
import json
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import networkx as nx
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely import wkb
from shapely.geometry import LineString, MultiLineString, Point, mapping
from shapely.ops import substring, transform


PROJECT_ROOT = Path(__file__).resolve().parents[3]
REVIEW = Path("data/processed/road_network/review")
OUTPUT = Path("data/processed/scenario_3")
CLOSURE_OUTPUT = Path("data/processed/scenario_4")
THRESHOLDS = (10, 20, 30)
MAX_COMMUNITY_SNAP_M = 1000.0
METADATA = {
    "analysis_status": "provisional_not_operationally_verified",
    "network_crs": "EPSG:32636",
    "output_geometry_crs": "EPSG:4326",
    "time_unit": "minutes",
    "distance_unit": "metres",
    "population_reference_year": 2017,
    "speed_source": "synthetic road-class assumptions in SCRUM-4 graph",
    "direction_assumption": "both_unverified",
    "facility_availability": "unknown",
    "obstacle_policy": "no historical obstacle automatically blocks a road",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as source:
        return list(csv.DictReader(source))


def gpkg_geometry(blob: bytes) -> LineString:
    envelope = (blob[3] >> 1) & 7
    sizes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
    geometry = wkb.loads(bytes(blob)[8 + sizes[envelope] :])
    if not isinstance(geometry, LineString) or geometry.is_empty:
        raise ValueError("Expected a non-empty single-part road LineString")
    return geometry


def population_value(value: str) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def coverage_band(minutes: float | None, snap_ok: bool) -> str:
    if not snap_ok:
        return "unassessed_snap_too_far"
    if minutes is None:
        return "unreachable"
    for threshold in THRESHOLDS:
        if minutes <= threshold + 1e-9:
            return f"within_{threshold}_min"
    return "over_30_min"


@dataclass(frozen=True)
class Community:
    place_id: str
    name: str
    governorate: str
    population_2017: int | None
    longitude: float
    latitude: float
    node_id: int
    snap_distance_m: float


class ScenarioEngine:
    def __init__(self, root: Path = PROJECT_ROOT):
        self.root = root
        self.graph = nx.MultiGraph()
        self.nodes: dict[int, tuple[float, float]] = {}
        for row in read_csv(root / REVIEW / "road_graph_nodes.csv"):
            node_id = int(row["node_id"])
            xy = float(row["easting_m"]), float(row["northing_m"])
            self.nodes[node_id] = xy
            self.graph.add_node(node_id)
        self.edges: dict[int, tuple[int, int, dict[str, object]]] = {}
        self.edges_by_road: dict[str, list[int]] = defaultdict(list)
        for row in read_csv(root / REVIEW / "road_graph_edges.csv"):
            segment_id = int(row["segment_fid"])
            start, end = int(row["from_node"]), int(row["to_node"])
            data = {
                "segment_fid": segment_id,
                "road_id": row["road_id"],
                "length_m": float(row["length_m"]),
                "travel_time_min": float(row["travel_time_min"]),
            }
            self.graph.add_edge(start, end, key=segment_id, **data)
            self.edges[segment_id] = (start, end, data)
            self.edges_by_road[row["road_id"]].append(segment_id)
        if self.graph.number_of_nodes() != len(self.nodes) or self.graph.number_of_edges() != len(self.edges):
            raise ValueError("SCRUM-11 graph input contains duplicate IDs")

        self.centres = {
            row["facility_id"]: row
            for row in read_csv(root / OUTPUT / "provisional_centres.csv")
        }
        self.centres_by_node: dict[int, list[str]] = defaultdict(list)
        for centre_id, row in self.centres.items():
            node_id = int(row["candidate_node_id"])
            if node_id not in self.graph:
                raise ValueError(f"Centre snap node is missing: {centre_id}")
            self.centres_by_node[node_id].append(centre_id)
        if not self.centres_by_node:
            raise ValueError("No provisional centre nodes")
        for ids in self.centres_by_node.values():
            ids.sort()

        self.node_ids = list(self.nodes)
        self.node_tree = cKDTree([self.nodes[node_id] for node_id in self.node_ids])
        self.to_metric = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True)
        self.to_wgs84 = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)
        self.communities = []
        for row in read_csv(root / "data/catalogues/locality_centroids.csv"):
            longitude, latitude = float(row["longitude"]), float(row["latitude"])
            x, y = self.to_metric.transform(longitude, latitude)
            distance, index = self.node_tree.query((x, y))
            self.communities.append(
                Community(
                    place_id=row["place_id"],
                    name=row["community_name_en"],
                    governorate=row["governorate"],
                    population_2017=population_value(row["population_2017"]),
                    longitude=longitude,
                    latitude=latitude,
                    node_id=self.node_ids[int(index)],
                    snap_distance_m=round(float(distance), 2),
                )
            )
        if len({place.place_id for place in self.communities}) != len(self.communities):
            raise ValueError("Duplicate proposed place ID")

        gpkg = root / "data/processed/road_network/West_Bank_Roads_Singleparts.gpkg"
        with sqlite3.connect(f"file:{gpkg.as_posix()}?mode=ro", uri=True) as connection:
            self.geometry = {
                int(segment_id): gpkg_geometry(blob)
                for segment_id, blob in connection.execute(
                    'SELECT fid, geom FROM "West_Bank_Roads_Singleparts"'
                )
                if int(segment_id) in self.edges
            }
        if self.edges.keys() != self.geometry.keys():
            raise ValueError("A routable segment is missing its original geometry")

    def snap_wgs84(self, longitude: float, latitude: float, max_snap_m: float = MAX_COMMUNITY_SNAP_M) -> tuple[int, float]:
        if not (math.isfinite(longitude) and math.isfinite(latitude) and -180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise ValueError("Invalid WGS84 longitude or latitude")
        if not math.isfinite(max_snap_m) or max_snap_m <= 0:
            raise ValueError("Invalid snap threshold")
        x, y = self.to_metric.transform(longitude, latitude)
        distance, index = self.node_tree.query((x, y))
        if distance > max_snap_m:
            raise ValueError(f"Nearest road node is {distance:.1f} m away, beyond the {max_snap_m:.1f} m threshold")
        return self.node_ids[int(index)], round(float(distance), 2)

    def closed_graph(self, segment_fid: int) -> nx.MultiGraph:
        if segment_fid not in self.edges:
            raise ValueError(f"Unknown segment_fid: {segment_fid}")
        graph = self.graph.copy()
        start, end, _ = self.edges[segment_fid]
        graph.remove_edge(start, end, key=segment_fid)
        return graph

    def nearest_times(self, graph: nx.MultiGraph | None = None) -> tuple[dict[int, float], dict[int, list[int]]]:
        graph = graph or self.graph
        return nx.multi_source_dijkstra(
            graph,
            set(self.centres_by_node),
            weight="travel_time_min",
        )

    def nearest_distances(self, graph: nx.MultiGraph | None = None) -> tuple[dict[int, float], dict[int, list[int]]]:
        graph = graph or self.graph
        return nx.multi_source_dijkstra(
            graph,
            set(self.centres_by_node),
            weight="length_m",
        )

    def community_results(
        self, distances: dict[int, float], paths: dict[int, list[int]]
    ) -> list[dict[str, object]]:
        results = []
        for place in self.communities:
            snap_ok = place.snap_distance_m <= MAX_COMMUNITY_SNAP_M
            minutes = distances.get(place.node_id) if snap_ok else None
            centre_id = self.centres_by_node[paths[place.node_id][0]][0] if minutes is not None else None
            results.append({
                "place_id": place.place_id,
                "community_name": place.name,
                "governorate": place.governorate,
                "population_2017": place.population_2017,
                "longitude": place.longitude,
                "latitude": place.latitude,
                "candidate_node_id": place.node_id,
                "snap_distance_m": place.snap_distance_m,
                "nearest_centre_id": centre_id,
                "estimated_time_min": round(minutes, 4) if minutes is not None else None,
                "coverage_band": coverage_band(minutes, snap_ok),
                "within_10_min": minutes is not None and minutes <= 10,
                "within_20_min": minutes is not None and minutes <= 20,
                "within_30_min": minutes is not None and minutes <= 30,
            })
        return results

    def summary(self, results: list[dict[str, object]]) -> dict[str, object]:
        known_population = sum(row["population_2017"] for row in results if row["population_2017"] is not None)
        summary = {
            "communities_total": len(results),
            "known_population_2017_total": known_population,
            "unknown_population_2017_communities": sum(row["population_2017"] is None for row in results),
            "community_snap_threshold_m": MAX_COMMUNITY_SNAP_M,
            "coverage_bands": dict(Counter(str(row["coverage_band"]) for row in results)),
        }
        for threshold in THRESHOLDS:
            served = [row for row in results if row[f"within_{threshold}_min"]]
            summary[f"within_{threshold}_min_communities"] = len(served)
            summary[f"within_{threshold}_min_known_population_2017"] = sum(
                row["population_2017"] for row in served if row["population_2017"] is not None
            )
        return summary

    def closure_candidates(self) -> list[dict[str, object]]:
        candidates = []
        source = self.root / "data/synthetic/Virtual_Road_Closure_What_If_Scenarios.csv"
        for row in read_csv(source):
            if row["virtual_closure_type"] != "full_closure":
                continue
            road_segments = self.edges_by_road.get(row["road_id"], [])
            if not road_segments:
                continue
            x, y = self.to_metric.transform(float(row["longitude"]), float(row["latitude"]))
            point = Point(x, y)
            selected = min(road_segments, key=lambda segment_id: self.geometry[segment_id].distance(point))
            distance = self.geometry[selected].distance(point)
            if distance > 100:
                continue
            candidates.append({
                "virtual_closure_id": row["virtual_closure_id"],
                "road_id": row["road_id"],
                "segment_fid": selected,
                "mapping_distance_m": round(distance, 2),
                "source_type": "synthetic full_closure",
                "scenario_status": "hypothetical_not_observed",
                "source_relative_path": "data/synthetic/Virtual_Road_Closure_What_If_Scenarios.csv",
            })
        return candidates

    def compare(
        self, baseline: list[dict[str, object]], closure: list[dict[str, object]]
    ) -> tuple[list[dict[str, object]], dict[str, object]]:
        results = []
        changed_times = new_unreachable = detours = 0
        lost_coverage = {threshold: 0 for threshold in THRESHOLDS}
        for before, after in zip(baseline, closure, strict=True):
            if before["place_id"] != after["place_id"]:
                raise ValueError("Community comparison order mismatch")
            old, new = before["estimated_time_min"], after["estimated_time_min"]
            delta = round(new - old, 4) if old is not None and new is not None else None
            affected = old is not None and (new is None or delta > 0.001)
            if affected:
                changed_times += 1
            if old is not None and new is None:
                new_unreachable += 1
            if delta is not None and delta > 0.001:
                detours += 1
            for threshold in THRESHOLDS:
                if before[f"within_{threshold}_min"] and not after[f"within_{threshold}_min"]:
                    lost_coverage[threshold] += 1
            results.append({
                "place_id": before["place_id"],
                "community_name": before["community_name"],
                "population_2017": before["population_2017"],
                "longitude": before["longitude"],
                "latitude": before["latitude"],
                "candidate_node_id": before["candidate_node_id"],
                "baseline_centre_id": before["nearest_centre_id"],
                "closure_centre_id": after["nearest_centre_id"],
                "baseline_time_min": old,
                "closure_time_min": new,
                "delta_time_min": delta,
                "baseline_band": before["coverage_band"],
                "closure_band": after["coverage_band"],
                "affected": affected,
            })
        return results, {
            "communities_with_increased_or_lost_access": changed_times,
            "communities_with_finite_detour": detours,
            "new_unreachable_communities": new_unreachable,
            "lost_coverage_communities": {str(k): v for k, v in lost_coverage.items()},
        }

    def route(self, start_node: int, end_node: int, graph: nx.MultiGraph | None = None) -> dict[str, object]:
        graph = graph or self.graph
        if start_node not in graph or end_node not in graph:
            raise ValueError("Unknown graph node")
        try:
            nodes = nx.shortest_path(graph, start_node, end_node, weight="travel_time_min")
        except nx.NetworkXNoPath as exc:
            raise ValueError("No network route between the nodes") from exc
        legs = []
        lines = []
        for first, second in zip(nodes, nodes[1:]):
            segment_id, data = min(
                graph[first][second].items(),
                key=lambda item: (item[1]["travel_time_min"], item[0]),
            )
            legs.append({
                "segment_fid": segment_id,
                "road_id": data["road_id"],
                "length_m": data["length_m"],
                "travel_time_min": data["travel_time_min"],
            })
            lines.append(transform(self.to_wgs84.transform, self.geometry[segment_id]))
        return {
            "start_node": start_node,
            "end_node": end_node,
            "nodes": nodes,
            "legs": legs,
            "total_length_m": round(sum(leg["length_m"] for leg in legs), 2),
            "total_time_min": round(sum(leg["travel_time_min"] for leg in legs), 4),
            "geometry": mapping(MultiLineString(lines)) if lines else None,
            "geometry_crs": "EPSG:4326",
            "direction_assumption": "both_unverified",
        }

    def reachable_parts(
        self, segment_id: int, threshold: int, distances: dict[int, float]
    ) -> list[tuple[str, LineString]]:
        first, second, data = self.edges[segment_id]
        minutes = float(data["travel_time_min"])
        start = max(0.0, min(1.0, (threshold - distances.get(first, math.inf)) / minutes))
        end = max(0.0, min(1.0, (threshold - distances.get(second, math.inf)) / minutes))
        if start <= 0 and end <= 0:
            return []
        geometry = self.geometry[segment_id]
        start_xy = Point(geometry.coords[0])
        if start_xy.distance(Point(self.nodes[first])) > start_xy.distance(Point(self.nodes[second])):
            geometry = LineString(list(geometry.coords)[::-1])
        if start + end >= 1 - 1e-10:
            return [("full", geometry)]
        parts = []
        if start > 1e-9:
            parts.append(("from_node", substring(geometry, 0, start, normalized=True)))
        if end > 1e-9:
            parts.append(("to_node", substring(geometry, 1 - end, 1, normalized=True)))
        return parts

    def service_area_features(
        self, threshold: int, distances: dict[int, float], closed_segment: int | None = None
    ) -> list[dict[str, object]]:
        if threshold not in THRESHOLDS:
            raise ValueError("Unsupported service-area threshold")
        features = []
        for segment_id in self.edges:
            if segment_id == closed_segment:
                continue
            _, _, data = self.edges[segment_id]
            for part, geometry in self.reachable_parts(segment_id, threshold, distances):
                if geometry.is_empty or geometry.geom_type != "LineString":
                    continue
                features.append({
                    "type": "Feature",
                    "properties": {
                        "segment_fid": segment_id,
                        "road_id": data["road_id"],
                        "threshold_min": threshold,
                        "reachable_part": part,
                        "scenario_status": "provisional",
                    },
                    "geometry": mapping(transform(self.to_wgs84.transform, geometry)),
                })
        return features
