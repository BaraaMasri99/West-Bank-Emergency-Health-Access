"""Read the reviewed SCRUM-20 Scenario 3 baseline for the GIS Assistant."""

from collections import Counter
import csv
import json
from math import isfinite
from pathlib import Path


THRESHOLDS = (10, 20, 30)
COVERED = "Within threshold"
OUTSIDE = "Over threshold"
UNREACHABLE = "Unreachable on network"
UNASSESSED = "Unassessed (snap too far)"
COVERAGE_COLORS = {
    COVERED: [0, 115, 106],
    OUTSIDE: [189, 107, 0],
    UNREACHABLE: [167, 43, 66],
    UNASSESSED: [105, 114, 132],
}
SNAP_TOO_FAR = "unassessed_snap_too_far"


def _read_community(row, snap_limit):
    place_id = row["place_id"].strip()
    name = row["community_name"].strip()
    lon, lat = float(row["longitude"]), float(row["latitude"])
    snap = float(row["snap_distance_m"])
    time = float(row["estimated_time_min"]) if row["estimated_time_min"] else None
    flags = tuple(row[f"within_{limit}_min"] for limit in THRESHOLDS)
    if any(flag not in ("True", "False") for flag in flags):
        raise ValueError(f"Invalid threshold flag for {place_id}.")
    if not place_id or not name or not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError(f"Invalid community point for {place_id}.")
    if not isfinite(snap) or snap < 0 or (time is not None and (not isfinite(time) or time < 0)):
        raise ValueError(f"Invalid travel or snap distance for {place_id}.")
    band = row["coverage_band"]
    if time is None:
        if row["nearest_centre_id"] or "True" in flags or band not in (SNAP_TOO_FAR, "unreachable"):
            raise ValueError(f"Inconsistent unserved community {place_id}.")
    else:
        expected = next((f"within_{limit}_min" for limit, flag in zip(THRESHOLDS, flags)
                         if flag == "True"), "over_30_min")
        if not row["nearest_centre_id"] or band != expected or flags != tuple(sorted(flags)):
            raise ValueError(f"Inconsistent coverage flags for {place_id}.")
    # SCRUM-20 applies the threshold to full precision. The CSV displays rounded
    # values, so a snap distance displayed as exactly the limit can have either status.
    if (band == SNAP_TOO_FAR and snap < snap_limit or band != SNAP_TOO_FAR and snap > snap_limit):
        raise ValueError(f"Inconsistent snap status for {place_id}.")
    return {
        "place_id": place_id, "community_name": name, "governorate": row["governorate"],
        "longitude": lon, "latitude": lat, "estimated_time_min": time,
        "snap_distance_m": snap, "nearest_centre_id": row["nearest_centre_id"] or None,
        "coverage_band": band, "covered": tuple(flag == "True" for flag in flags),
    }


def load_coverage(root):
    folder = Path(root) / "data/processed/scenario_3"
    with (folder / "coverage_summary.json").open(encoding="utf-8-sig") as handle:
        summary = json.load(handle)
    try:
        metadata, baseline = summary["metadata"], summary["baseline"]
        if (metadata["output_geometry_crs"], metadata["time_unit"], metadata["distance_unit"]) != (
            "EPSG:4326", "minutes", "metres",
        ):
            raise ValueError("Expected WGS84 points, minutes and metres in the coverage handoff.")
        if not metadata["review_date"] or not metadata["population_reference_year"]:
            raise ValueError("Expected the coverage review date and population reference year.")
        snap_limit = float(baseline["community_snap_threshold_m"])
        if not isfinite(snap_limit) or snap_limit <= 0:
            raise ValueError("Expected a positive road-network snap limit.")
        with (folder / "community_coverage.csv").open(encoding="utf-8-sig", newline="") as handle:
            communities = [_read_community(row, snap_limit) for row in csv.DictReader(handle)]
        ids = {row["place_id"] for row in communities}
        if not communities or len(ids) != len(communities) or len(ids) != baseline["communities_total"]:
            raise ValueError("Community IDs or row count do not match the coverage summary.")
        if Counter(row["coverage_band"] for row in communities) != baseline["coverage_bands"]:
            raise ValueError("Community coverage bands do not match the coverage summary.")
        for index, limit in enumerate(THRESHOLDS):
            if sum(row["covered"][index] for row in communities) != baseline[f"within_{limit}_min_communities"]:
                raise ValueError(f"Community counts disagree at {limit} minutes.")
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("The coverage handoff is missing required fields or values.") from exc
    return {"communities": communities, "metadata": metadata, "snap_limit": snap_limit}


def coverage_view(coverage, threshold):
    if threshold not in THRESHOLDS:
        raise ValueError("Choose a coverage threshold of 10, 20 or 30 minutes.")
    index = THRESHOLDS.index(threshold)
    rows = []
    for row in coverage["communities"]:
        if row["coverage_band"] == SNAP_TOO_FAR:
            status = UNASSESSED
        elif row["estimated_time_min"] is None:
            status = UNREACHABLE
        else:
            status = COVERED if row["covered"][index] else OUTSIDE
        rows.append({
            "Community ID": row["place_id"],
            "Community": row["community_name"],
            "Governorate": row["governorate"],
            "Coverage": status,
            "Estimated minutes": row["estimated_time_min"],
            "Network snap (m)": row["snap_distance_m"],
            "Nearest centre ID": row["nearest_centre_id"],
            "Longitude": row["longitude"],
            "Latitude": row["latitude"],
        })
    return rows
