"""Coordinate-to-facility routing over the SCRUM-4 directed graph."""
from __future__ import annotations

import csv
from functools import cached_property, lru_cache
import gzip
import json
import math
from pathlib import Path
import re
import unicodedata

import networkx as nx
from pyproj import Transformer

from emergency_health_access.network.route_demo import load_graph, route
from emergency_health_access.registry.gis_catalog import load_catalog

INPUT_CRS = "EPSG:4326"
GRAPH_CRS = "EPSG:32636"
SNAP_LIMIT_M = 500
ROAD_WARNING = (
    "Road speeds and directions are modelled assumptions. The graph uses no live closures. "
    "A snap does not establish accessible entry or current road conditions."
)
FACILITY_CLASSES = ("ambulance_center", "clinic", "emergency_center", "hospital")
ROUTE_SOURCES = ("road_network_osm_derived", "emergency_clinical_routing_candidates",
                 "dated_access_obstacles", "community_population_2017")
_PAIR = re.compile(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*[,،]\s*"
                   r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*")


class GISError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def normalize(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(c for c in normalized if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", stripped))


def coordinates(longitude, latitude):
    def valid(value, bound):
        return (isinstance(value, (float, int)) and not isinstance(value, bool)
                and -bound <= value <= bound)

    if not valid(longitude, 180) or not valid(latitude, 90):
        raise GISError("INVALID_COORDINATE", "Supply valid WGS84 longitude and latitude.")
    return {"longitude": longitude, "latitude": latitude, "crs": INPUT_CRS}


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def _point_records(path, id_field):
    records = {}
    for row in read_rows(path):
        if row[id_field] in records or row["crs"] != INPUT_CRS:
            raise ValueError(f"Invalid or duplicate point in {path.name}: {row[id_field]}")
        row.update(coordinates(float(row["longitude"]), float(row["latitude"])))
        for field in ("is_synthetic", "emergency_capability_indicated"):
            if field in row:
                if row[field] not in {"true", "false"}:
                    raise ValueError(f"Invalid {field} value in {path.name}.")
                row[field] = row[field] == "true"
        records[row[id_field]] = row
    return records


class RoutingService:
    def __init__(self, root):
        self.root = Path(root)
        self.base = self.root / "data/processed/road_network/review"
        self.sources = {source.dataset_id: source for source in load_catalog(self.root)}

    @cached_property
    def places(self):
        return _point_records(self.root / "data/catalogues/locality_centroids.csv", "place_id")

    @cached_property
    def facilities(self):
        return _point_records(self.root / "data/catalogues/facilities.csv", "facility_id")

    @cached_property
    def graph(self):
        return load_graph(self.base)

    @cached_property
    def nodes(self):
        return {int(node["node_id"]): (float(node["easting_m"]), float(node["northing_m"]))
                for node in read_rows(self.base / "road_graph_nodes.csv")}

    @cached_property
    def geometry(self):
        with gzip.open(self.base / "road_graph_geometry.json.gz", "rt", encoding="utf-8") as source:
            return json.load(source)

    @cached_property
    def projection(self):
        return Transformer.from_crs(INPUT_CRS, GRAPH_CRS, always_xy=True)

    def resolve_place(self, query):
        if not query.strip():
            raise GISError("INVALID_QUERY", "Enter a locality name, place ID, or longitude, latitude.")
        pair = _PAIR.fullmatch(query)
        if pair:
            return coordinates(*map(float, pair.groups()))
        place = self.places.get(query.strip().upper())
        if place is not None:
            return place
        target = normalize(query)
        matches = [p for p in self.places.values() if target and target != "unknown" and
                   any(normalize(p[key]) == target for key in ("community_name_en", "community_name_ar"))]
        if len(matches) > 1:
            choices = ", ".join(f"{p['place_id']} ({p['governorate']})" for p in matches[:8])
            raise GISError("AMBIGUOUS_PLACE", f"Use the ID for one of the matching places: {choices}.")
        if not matches:
            raise GISError("PLACE_NOT_FOUND", "No locality matched. Try a place ID or longitude, latitude.")
        return matches[0]

    def _filtered_facilities(self, facility_class, emergency_only, query=""):
        if facility_class is not None and facility_class not in FACILITY_CLASSES:
            raise GISError("INVALID_FACILITY_CLASS", "Choose a supported facility class.")
        term = normalize(query)
        return [
            facility for facility in self.facilities.values()
            if (facility_class is None or facility["facility_class"] == facility_class)
            and (not emergency_only or facility["emergency_capability_indicated"])
            and (not term or term in normalize(facility["facility_name"])
                 or normalize(facility["facility_id"]) == term)
        ]

    def search_facilities(self, query="", facility_class=None, emergency_only=True, limit=20):
        if not 1 <= limit <= 100:
            raise GISError("INVALID_LIMIT", "limit must be between 1 and 100.")
        return self._filtered_facilities(facility_class, emergency_only, query)[:limit]

    def describe_spatial_layer(self, layer_id):
        source = self.sources.get(layer_id)
        if source is None or source.geometry_type == "none":
            raise GISError("SOURCE_NOT_FOUND", "No spatial layer has that catalogue ID.")
        return source.as_dict()

    def evidence(self, source_ids):
        return [self.sources[key].as_dict() for key in source_ids if key in self.sources
                and self.sources[key].rag_eligible]

    def _snap(self, point):
        wgs84 = coordinates(point.get("longitude"), point.get("latitude"))
        if point.get("crs", INPUT_CRS) != INPUT_CRS:
            raise GISError("INVALID_COORDINATE", "External coordinates must use EPSG:4326.")
        x, y = self.projection.transform(wgs84["longitude"], wgs84["latitude"])
        if not math.isfinite(x) or not math.isfinite(y) or not self.nodes:
            raise GISError("SNAP_TOO_FAR", "The point is outside the routable network.")
        node, pair = min(self.nodes.items(), key=lambda item: (math.dist((x, y), item[1]), item[0]))
        distance = math.dist((x, y), pair)
        if distance > SNAP_LIMIT_M:
            raise GISError("SNAP_TOO_FAR", f"Closest network node is {distance:.0f} m away. "
                           f"The snap limit is {SNAP_LIMIT_M} m.")
        return {"node_id": node, "candidate_snap_distance_m": round(distance, 2),
                "max_snap_m": SNAP_LIMIT_M, "status": "candidate"}

    @cached_property
    def facility_snaps(self):
        snaps = {}
        for facility_id, facility in self.facilities.items():
            if not facility["emergency_capability_indicated"]:
                continue
            try:
                snaps[facility_id] = self._snap(facility)
            except GISError as exc:
                if exc.code != "SNAP_TOO_FAR":
                    raise
        return snaps

    def _destination(self, facility_id):
        facility = self.facilities.get(facility_id)
        if facility is None:
            raise GISError("FACILITY_NOT_FOUND", "No facility has that ID.")
        if not facility["emergency_capability_indicated"]:
            raise GISError("NO_FACILITY", "The catalogue does not indicate emergency capability for this facility.")
        snap = self.facility_snaps.get(facility_id)
        if snap is None:
            raise GISError("SNAP_TOO_FAR", "The facility is outside the candidate road snap limit.")
        return facility, snap

    def _leg_geometry(self, legs):
        lines = []
        for leg in legs:
            coords = self.geometry[str(leg["segment_fid"])]
            lines.append(coords if leg["traversal"] == "forward" else list(reversed(coords)))
        return {"type": "MultiLineString", "coordinates": lines} if lines else None

    def _result(self, origin, origin_snap, facility, facility_snap, legs, *, kind):
        return {
            "scenario_id": "nearest_facility", "route_kind": kind,
            "origin": coordinates(origin["longitude"], origin["latitude"]),
            "facility": facility, "origin_snap": origin_snap, "facility_snap": facility_snap,
            "legs": legs, "geometry": self._leg_geometry(legs), "crs": INPUT_CRS,
            "network_crs": GRAPH_CRS, "distance_unit": "metres", "time_unit": "minutes",
            "total_length_m": round(sum(leg["length_m"] for leg in legs), 2),
            "total_minutes": round(sum(leg["minutes"] for leg in legs), 4),
            "verification_status": "modelled_unverified",
            "direction_assumption": "synthetic_scenario_unverified", "closure_policy": "not_applied",
            "evidence": self.evidence(ROUTE_SOURCES),
            "warnings": [ROAD_WARNING, "Facility emergency capability is a source indication."],
        }

    def _main(self, origin, origin_snap, facility, facility_snap):
        try:
            legs = route(self.graph, origin_snap["node_id"], facility_snap["node_id"])["legs"]
        except ValueError as exc:
            raise GISError("DISCONNECTED", str(exc)) from exc
        return self._result(origin, origin_snap, facility, facility_snap, legs, kind="main")

    def nearest_facility(self, origin, facility_class=None):
        origin_snap = self._snap(origin)
        facilities = self._filtered_facilities(facility_class, True)
        if not facilities:
            raise GISError("NO_FACILITY", "No emergency-indicated facility matches the filter.")
        snapped = [f for f in facilities if f["facility_id"] in self.facility_snaps]
        if not snapped:
            raise GISError("SNAP_TOO_FAR", "No matching facility passed the candidate road snap limit.")
        costs = nx.single_source_dijkstra_path_length(self.graph, origin_snap["node_id"], weight="minutes")
        candidates = []
        for facility in snapped:
            facility_id = facility["facility_id"]
            snap = self.facility_snaps[facility_id]
            cost = costs.get(snap["node_id"])
            if cost is not None:
                candidates.append((cost, snap["candidate_snap_distance_m"], facility_id))
        if not candidates:
            raise GISError("DISCONNECTED", "No matching facility is reachable in the directed graph.")
        _, _, facility_id = min(candidates)
        return self._main(origin, origin_snap, self.facilities[facility_id], self.facility_snaps[facility_id])

    def calculate_emergency_route(self, origin, destination_facility_id):
        facility, snap = self._destination(destination_facility_id)
        return self._main(origin, self._snap(origin), facility, snap)

    @cached_property
    def alternate_graph(self):
        """Expand each directed edge to preserve parallel segments in simple-path search."""
        graph = nx.DiGraph()
        graph.add_nodes_from(self.graph.nodes)
        for a, b, key, edge in self.graph.edges(keys=True, data=True):
            token = (a, b, key)
            graph.add_edge(a, token, minutes=edge["minutes"])
            graph.add_edge(token, b, minutes=0)
        return graph

    def calculate_alternative_route(self, origin, destination_facility_id):
        facility, snap = self._destination(destination_facility_id)
        start = self._snap(origin)
        main = self._main(origin, start, facility, snap)
        main_keys = [(leg["from_node"], leg["to_node"], leg["segment_fid"]) for leg in main["legs"]]
        paths = nx.shortest_simple_paths(
            self.alternate_graph, start["node_id"], snap["node_id"], weight="minutes"
        )
        for path in paths:
            keys = path[1::2]
            if keys == main_keys:
                continue
            legs = [{"from_node": a, "to_node": b, "segment_fid": key, **self.graph[a][b][key]}
                    for a, b, key in keys]
            return self._result(origin, start, facility, snap, legs, kind="alternate")
        raise GISError("NO_ALTERNATE", "No different directed route is available for this facility.")


@lru_cache(maxsize=4)
def routing_service(root):
    return RoutingService(root)
