"""Load the reviewed hypothetical road-closure comparison."""
import csv
import gzip
import json
from collections import Counter
from math import isclose, isfinite
from pathlib import Path

from emergency_health_access.gis.coverage import THRESHOLDS, load_coverage
from emergency_health_access.gis.routing import GISError

CLOSURE_ID = "VCL_0018"
BANDS = ("within_10_min", "within_20_min", "within_30_min", "over_30_min",
         "unreachable", "unassessed_snap_too_far")
LABELS = dict(zip(BANDS, ("Within 10 min", "Within 20 min", "Within 30 min", "Over 30 min",
                          "Unreachable on network", "Unassessed (snap too far)")))


def _minutes(value):
    if value == "":
        return None
    minutes = float(value)
    if not isfinite(minutes):
        raise ValueError("Non-finite time in closure comparison.")
    return minutes


def _load_line(folder, file_name, expected):
    layer = json.loads((folder / file_name).read_text(encoding="utf-8"))
    features = layer["features"]
    if layer["type"] != "FeatureCollection" or len(features) != 1:
        raise ValueError(f"Invalid closure layer {file_name}.")
    feature = features[0]
    properties = feature["properties"]
    if any(properties[key] != value for key, value in expected.items()):
        raise ValueError(f"Closure layer and summary disagree for {file_name}.")
    geometry = feature["geometry"]
    if geometry["type"] not in ("LineString", "MultiLineString"):
        raise ValueError(f"Expected line geometry in {file_name}.")
    lines = [geometry["coordinates"]] if geometry["type"] == "LineString" else geometry["coordinates"]
    if not lines or any(len(line) < 2 or any(
        len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90) for point in line
    ) for line in lines):
        raise ValueError(f"Invalid WGS84 geometry in {file_name}.")
    properties["name"] = properties.get("route_status", CLOSURE_ID)
    return layer


def load_closure(root, closure_id=CLOSURE_ID):
    if closure_id != CLOSURE_ID:
        raise GISError("INVALID_CLOSURE", f"Only the reviewed hypothetical closure {CLOSURE_ID} is available.")
    try:
        return _load_closure(Path(root))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise GISError("GIS_UNAVAILABLE", f"Road closure data unavailable. {exc}") from exc


def _load_closure(root):
    folder = root / "data/processed/scenario_4"
    summary = json.loads((folder / "closure_summary.json").read_text(encoding="utf-8"))
    metadata, closure = summary["metadata"], summary["closure"]
    if (metadata["output_geometry_crs"], metadata["time_unit"], closure["scenario_status"],
        closure["virtual_closure_id"]) != ("EPSG:4326", "minutes", "hypothetical_not_observed", CLOSURE_ID):
        raise ValueError("Unexpected closure status, ID, CRS or units.")
    baseline = {row["place_id"]: row for row in load_coverage(root)["communities"]}
    rows = {}
    with (folder / "closure_community_comparison.csv").open(encoding="utf-8-sig", newline="") as handle:
        for item in csv.DictReader(handle):
            place_id = item["place_id"]
            original = baseline[place_id]
            point = [float(item["longitude"]), float(item["latitude"])]
            before, after, delta = map(_minutes, (item["baseline_time_min"], item["closure_time_min"],
                                                 item["delta_time_min"]))
            before_band, after_band = item["baseline_band"], item["closure_band"]
            before_centre, after_centre = item["baseline_centre_id"], item["closure_centre_id"]
            affected = (before is not None and (after is None or after > before))
            if (place_id in rows or item["community_name"] != original["community_name"] or
                point != [original["longitude"], original["latitude"]] or
                (before, before_band, before_centre or None) !=
                (original["estimated_time_min"], original["coverage_band"], original["nearest_centre_id"]) or
                after_band not in BANDS or bool(after_centre) != (after is not None) or
                (after is None) != (after_band in BANDS[-2:]) or
                (before is None and after is not None) or
                (after is not None and (after < before or delta is None or
                                        not isclose(after - before, delta, abs_tol=0.0002))) or
                (after is None and delta is not None) or
                item["affected"] != str(affected)):
                raise ValueError(f"Closure row disagrees with the reviewed baseline for {place_id}.")
            rows[place_id] = {
                "place_id": place_id, "name": item["community_name"], "position": point,
                "baseline_centre_id": before_centre or None, "closure_centre_id": after_centre or None,
                "baseline_minutes": before, "closure_minutes": after, "delta_minutes": delta,
                "baseline_band": before_band, "closure_band": after_band, "affected": affected,
            }
    if rows.keys() != baseline.keys():
        raise ValueError("Baseline and closure community IDs differ.")
    for key, band in (("baseline", "baseline_band"), ("after_closure", "closure_band")):
        counts = Counter(row[band] for row in rows.values())
        reported = summary[key]
        if counts != reported["coverage_bands"] or reported["communities_total"] != len(rows) or any(
            sum(counts[x] for x in BANDS[:index + 1]) != reported[f"within_{limit}_min_communities"]
            for index, limit in enumerate(THRESHOLDS)
        ):
            raise ValueError("Closure coverage totals disagree with the community comparison.")
    if sum(row["affected"] for row in rows.values()) != summary["effect"]["communities_with_increased_or_lost_access"]:
        raise ValueError("Affected community count does not match the closure summary.")
    example = summary["example_route_same_facility"]
    example_row = rows[example["place_id"]]
    if (example["community_name"], example["baseline_time_min"], example["detour_time_min"],
        example["facility_id"], example["facility_id"]) != (
        example_row["name"], example_row["baseline_minutes"], example_row["closure_minutes"],
        example_row["baseline_centre_id"], example_row["closure_centre_id"],
    ):
        raise ValueError("Example detour does not match the affected community.")
    route = {"place_id": example["place_id"], "facility_id": example["facility_id"]}
    return {
        "summary": summary, "rows": list(rows.values()),
        "closed_segment": _load_line(folder, "selected_closed_segment.geojson",
                                     {key: closure[key] for key in ("virtual_closure_id", "road_id", "segment_fid")}),
        "baseline_route": _load_line(folder, "baseline_example_route.geojson",
                                     {**route, "estimated_time_min": example["baseline_time_min"]}),
        "detour_route": _load_line(folder, "detour_example_route.geojson",
                                   {**route, "estimated_time_min": example["detour_time_min"]}),
    }


def service_area_layer(root, threshold, *, after_closure=False):
    """Read a precomputed network service area for the chosen cutoff."""
    if threshold not in THRESHOLDS:
        raise GISError("INVALID_THRESHOLD", "Choose 10, 20 or 30 minutes.")
    directory, prefix = (("scenario_4", "closure_service_area") if after_closure
                         else ("scenario_3", "service_area"))
    base = Path(root) / "data/processed"
    with gzip.open(base / directory / f"{prefix}_{threshold}_min.geojson.gz", "rt",
                   encoding="utf-8") as source:
        layer = json.load(source)
    summary = json.loads((base / "scenario_4/closure_summary.json").read_text(encoding="utf-8"))
    counts = summary["service_area_line_feature_counts"]["closure" if after_closure else "baseline"]
    if (layer["type"] != "FeatureCollection" or len(layer["features"]) != counts[str(threshold)] or
        any(feature["properties"]["threshold_min"] != threshold or
            feature["geometry"]["type"] != "LineString" for feature in layer["features"])):
        raise ValueError("Service area does not match its reviewed scenario summary.")
    return layer
