"""Small dependency-free geometry helpers for WGS84 (EPSG:4326) GeoJSON.

Point-in-polygon tests are topological, so they are valid in geographic
coordinates. Distances use the haversine formula and are returned in metres;
they are straight-line estimates, never network distances.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance in metres between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def _in_ring(x: float, y: float, ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygon(x: float, y: float, rings) -> bool:
    if not rings or not _in_ring(x, y, rings[0]):
        return False
    return not any(_in_ring(x, y, hole) for hole in rings[1:])


def _polygons(geometry):
    if geometry is None:
        return []
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return list(geometry["coordinates"])
    return []


def _bbox(polygons):
    xs = [p[0] for polygon in polygons for p in polygon[0]]
    ys = [p[1] for polygon in polygons for p in polygon[0]]
    return min(xs), min(ys), max(xs), max(ys)


class PolygonIndex:
    """Bounding-box filtered point-in-polygon lookup over GeoJSON features."""

    def __init__(self, features):
        self._items = []
        for feature in features:
            polygons = _polygons(feature.get("geometry"))
            if polygons:
                self._items.append((_bbox(polygons), polygons, feature["properties"]))

    def __len__(self):
        return len(self._items)

    def containing(self, longitude: float, latitude: float) -> list[dict]:
        matches = []
        for (minx, miny, maxx, maxy), polygons, properties in self._items:
            if not (minx <= longitude <= maxx and miny <= latitude <= maxy):
                continue
            if any(_in_polygon(longitude, latitude, polygon) for polygon in polygons):
                matches.append(properties)
        return matches


@lru_cache(maxsize=8)
def load_geojson(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def valid_wgs84(longitude, latitude) -> bool:
    return (
        isinstance(longitude, (int, float)) and not isinstance(longitude, bool)
        and isinstance(latitude, (int, float)) and not isinstance(latitude, bool)
        and math.isfinite(longitude) and math.isfinite(latitude)
        and -180 <= longitude <= 180 and -90 <= latitude <= 90
    )
