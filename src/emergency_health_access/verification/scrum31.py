"""Read-only SCRUM-31 preparation; does not implement or approve new GIS tools."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
from shapely import transform
from shapely.errors import ShapelyError
from shapely.geometry import shape
from shapely.validation import explain_validity
from pyproj import Transformer

from emergency_health_access.network.build_population_handoff import decode_geometry, numeric
from emergency_health_access.registry.gis_catalog import load_catalog

ROOT = Path(__file__).resolve().parents[3]
ID_FIELDS = {
    "community_population_2017": "community_id", "community_boundaries_2017": "community_boundary_id",
    "health_facilities_master": "facility_id", "emergency_clinical_routing_candidates": "facility_id",
    "road_network_osm_derived": "road_id", "dated_access_obstacles": "obstacle_id",
    "planning_and_areas_abc": "planning_feature_id", "synthetic_candidate_zones": "virtual_candidate_zone_id",
}
POP = "data/processed/population_handoff/"
SAMPLE_BOUNDARIES = ("WB_BOUNDARY_GEOMOLG_150920", "WB_BOUNDARY_GEOMOLG_301810", "WB_BOUNDARY_GEOMOLG_10175")


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def safe_path(root, relative):
    path = (root / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"Missing or unsafe source path: {relative}")
    return path


def identifier_audit(rows, key):
    values = [str(row[key]) for row in rows if row.get(key) is not None and str(row[key]).strip()]
    counts = Counter(values)
    return {"field": key, "rows": len(rows), "unique_ids": len(counts), "missing_ids": len(rows) - len(values),
            "duplicate_ids": {key: count for key, count in counts.items() if count > 1}}


def coordinates(geometry):
    if not geometry:
        return
    if geometry.get("type") == "GeometryCollection":
        for part in geometry.get("geometries", []):
            yield from coordinates(part)
        return

    def walk(value):
        if isinstance(value, (list, tuple)) and value:
            if not isinstance(value[0], (list, tuple)):
                yield value
            else:
                for part in value:
                    yield from walk(part)
    yield from walk(geometry.get("coordinates", []))


def geometry_audit(document, id_field):
    if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
        raise ValueError("Expected a GeoJSON FeatureCollection")
    features = document["features"]
    properties = [f.get("properties") or {} for f in features]
    issues, types, with_z, bounds = [], Counter(), 0, None
    null_count = empty_count = invalid_count = coordinate_errors = 0
    for index, feature in enumerate(features):
        raw = feature.get("geometry")
        key = properties[index].get(id_field)
        if raw is None:
            null_count += 1
            issues.append({"index": index, "id": key, "issue": "null_geometry"})
            continue
        bad_coordinates = False
        for position in coordinates(raw):
            valid = (len(position) >= 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                               and math.isfinite(v) for v in position)
                     and -180 <= position[0] <= 180 and -90 <= position[1] <= 90)
            if not valid:
                bad_coordinates = True
                break
        if bad_coordinates:
            coordinate_errors += 1
            issues.append({"index": index, "id": key, "issue": "nonfinite_or_outside_lonlat_range"})
        try:
            geom = shape(raw)
        except (ValueError, TypeError, KeyError, ShapelyError) as error:
            invalid_count += 1
            issues.append({"index": index, "id": key, "issue": "unreadable_geometry", "reason": type(error).__name__})
            continue
        types[geom.geom_type] += 1
        with_z += int(geom.has_z)
        empty_count += int(geom.is_empty)
        if not geom.is_valid:
            invalid_count += 1
            issues.append({"index": index, "id": key, "issue": "invalid_geometry", "reason": explain_validity(geom)})
        if not geom.is_empty and all(math.isfinite(v) for v in geom.bounds):
            b = geom.bounds
            bounds = list(b) if bounds is None else [min(bounds[0], b[0]), min(bounds[1], b[1]), max(bounds[2], b[2]), max(bounds[3], b[3])]
    return {"features": len(features), "identifiers": identifier_audit(properties, id_field), "geometry_types": dict(types),
            "null_geometries": null_count, "empty_geometries": empty_count, "invalid_geometries": invalid_count,
            "coordinate_errors": coordinate_errors, "features_with_z": with_z, "bounds_lonlat": bounds,
            "file_crs_member": document.get("crs"), "coordinate_interpretation": "GeoJSON longitude/latitude; catalogue declares EPSG:4326",
            "issues": issues, "repairs_applied": False}


def population_audit(places, points, crosswalk, boundaries, coverage, summary):
    checks = []

    def check(name, passed):
        checks.append({"check": name, "passed": bool(passed)})

    for label, rows, key in (("place_catalogue", places, "place_id"), ("access_points", points, "place_id"),
                             ("crosswalk", crosswalk, "place_id"), ("boundary_population", boundaries, "boundary_id"),
                             ("coverage", coverage, "place_id")):
        ids = identifier_audit(rows, key)
        check(label + "_keys", not ids["missing_ids"] and not ids["duplicate_ids"])
    place_map = {row["place_id"]: row for row in places}
    point_map = {row["place_id"]: row for row in points}
    links = {row["place_id"]: row for row in crosswalk}
    boundary_map = {row["boundary_id"]: row for row in boundaries}
    check("same_place_ids", set(place_map) == set(point_map) == set(links) == {r["place_id"] for r in coverage})
    check("crosswalk_targets_exist", all(r["boundary_id"] in boundary_map for r in crosswalk))
    check("coverage_links_unchanged", all(r.get("boundary_id") == links.get(r["place_id"], {}).get("boundary_id") for r in coverage))
    check("point_values_preserved", all(numeric(row.get("population_2017")) == numeric(point_map.get(key, {}).get("point_population_2017")) for key, row in place_map.items()))
    check("coverage_point_values_preserved", all(numeric(r.get("population_2017")) == numeric(place_map.get(r["place_id"], {}).get("population_2017")) for r in coverage))
    check("population_reference_year_2017", all(r.get("reference_year") == "2017" for r in points + boundaries))
    check("point_crs_4326", all(r.get("crs") == "EPSG:4326" for r in points + places))
    check("exact_identity_evidence_separate", all(
        r["source_id_match_status"] != "exact_source_id" or
        (r["source_place_id"] == r["source_boundary_id"] and r["exact_id_boundary_id"] == r["boundary_id"])
        for r in crosswalk))
    target_counts = Counter(r["boundary_id"] for r in crosswalk)
    check("linked_place_counts", all(int(r["linked_place_count"]) == target_counts[r["boundary_id"]] for r in boundaries))
    linked = set(target_counts)
    known_total = sum(numeric(boundary_map[key]["population_2017"]) or 0 for key in linked if key in boundary_map)
    check("summary_unique_boundary_population", known_total == summary["known_population_2017_total"])
    check("summary_linked_boundaries", len(linked) == summary["linked_boundaries"])
    totals = {}
    for threshold in (10, 20, 30):
        served = [r for r in coverage if r[f"within_{threshold}_min"] == "True"]
        ids = {r["boundary_id"] for r in served}
        total = sum(numeric(boundary_map[key]["population_2017"]) or 0 for key in ids if key in boundary_map)
        check(f"coverage_{threshold}_count", len(served) == summary[f"within_{threshold}_min_communities"])
        check(f"coverage_{threshold}_population_once_per_boundary", total == summary[f"within_{threshold}_min_known_population_2017"])
        totals[str(threshold)] = {"community_points": len(served), "unique_boundaries": len(ids), "known_boundary_population_2017": total}
    return {"checks": checks, "invariants_passed": all(c["passed"] for c in checks),
            "place_points": len(places), "boundaries": len(boundaries), "distinct_linked_boundaries": len(linked),
            "boundaries_with_multiple_points": sum(n > 1 for n in target_counts.values()),
            "missing_point_populations": sum(numeric(r.get("population_2017")) is None for r in places),
            "missing_boundary_populations": sum(numeric(r.get("population_2017")) is None for r in boundaries),
            "source_id_match_status": dict(Counter(r["source_id_match_status"] for r in crosswalk)),
            "population_comparison": dict(Counter(r["population_comparison"] for r in crosswalk)),
            "known_population_distinct_linked_boundaries": known_total, "coverage_reconciliation": totals,
            "identity_limitation": "Containment is a geographic relation, not an approved official-ID crosswalk or a population allocation method."}


def handoff_geometry_audit(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        metadata = [dict(r) for r in connection.execute("SELECT table_name,geometry_type_name,srs_id FROM gpkg_geometry_columns")]
        boundaries = {r["boundary_id"]: decode_geometry(r["geom"]) for r in connection.execute("SELECT boundary_id,geom FROM boundary_population")}
        points = list(connection.execute("SELECT place_id,boundary_id,geom FROM community_access_points"))
        invalid = [key for key, geometry in boundaries.items() if not geometry.is_valid or geometry.is_empty]
        outside = [r["place_id"] for r in points if r["boundary_id"] not in boundaries or not boundaries[r["boundary_id"]].covers(decode_geometry(r["geom"]))]
        project = Transformer.from_crs(4326, 32636, always_xy=True)
        samples = []
        for key in SAMPLE_BOUNDARIES:
            geom = boundaries.get(key)
            if geom is None or not geom.is_valid or geom.is_empty:
                continue
            metric = transform(geom, lambda xy: np.column_stack(project.transform(xy[:, 0], xy[:, 1])))
            samples.append({"boundary_id": key, "crs": "EPSG:32636", "area_m2": metric.area, "perimeter_m": metric.length})
    return {"metadata": metadata, "boundary_count": len(boundaries), "point_count": len(points),
            "invalid_boundary_ids": invalid, "points_not_covered_by_linked_boundary": outside,
            "measurement_samples": samples,
            "measurement_note": "Existing census polygons only. Planar UTM reference samples, not official cadastral areas or approved pilot analyses."}


def audit(root=ROOT):
    root = Path(root).resolve()
    started = datetime.now(timezone.utc).isoformat()
    inputs = {}

    def source(relative):
        path = safe_path(root, relative)
        inputs[relative] = {"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
        return path

    catalogue = load_catalog(root)
    source("data/catalogues/mcp_sources.json")
    layers = []
    for item in catalogue:
        path = source(item.relative_path)
        layer = {"dataset_id": item.dataset_id, "source_path": item.relative_path, "data_status": item.data_status,
                 "declared_geometry": item.geometry_type,
                 "catalogue_crs": item.crs, "source_date": item.source_date, "source_date_note": item.source_date_note,
                 "source_name": item.source_name, "source_urls": list(item.source_urls), "limitations": list(item.limitations),
                 "scope_approved_for_new_analysis": False}
        if path.suffix == ".geojson":
            layer["audit"] = geometry_audit(json.loads(path.read_text(encoding="utf-8")), ID_FIELDS[item.dataset_id])
            layer["identifier_role"] = ("source_native_code_not_unique_place_id" if item.dataset_id == "community_population_2017"
                                        else "layer_feature_identifier_not_a_deduplication_decision")
        elif item.geometry_type != "none":
            rows = read_csv(path)
            features = [{"type": "Feature", "properties": row, "geometry": {"type": "Point", "coordinates": [float(row["longitude"]), float(row["latitude"])]}} for row in rows]
            layer["audit"] = geometry_audit({"type": "FeatureCollection", "features": features}, ID_FIELDS[item.dataset_id])
            layer["geometry_origin"] = "CSV coordinates inspected in memory; no output layer created"
        else:
            layer["audit"] = {"status": "nonspatial_metadata_or_demo_not_indicator_validation"}
        layers.append(layer)
    places = read_csv(source("data/catalogues/locality_centroids.csv"))
    facilities = read_csv(source("data/catalogues/facilities.csv"))
    points = read_csv(source(POP + "community_access_points.csv"))
    crosswalk = read_csv(source(POP + "community_boundary_crosswalk.csv"))
    boundaries = read_csv(source(POP + "boundary_population.csv"))
    coverage = read_csv(source("data/processed/scenario_3/community_coverage.csv"))
    summary = json.loads(source("data/processed/scenario_3/coverage_summary.json").read_text(encoding="utf-8"))["baseline"]
    population = population_audit(places, points, crosswalk, boundaries, coverage, summary)
    handoff = handoff_geometry_audit(source(POP + "SCRUM4_Community_Population_Handoff.gpkg"))
    with closing(sqlite3.connect(source("data/processed/West_Bank_Emergency_Access_Real_Data.gpkg").resolve().as_uri() + "?mode=ro", uri=True)) as con:
        gpkg_crs = [dict(zip(("layer", "srs_id", "type"), row)) for row in con.execute("SELECT table_name,srs_id,geometry_type_name FROM gpkg_geometry_columns")]
    routing = json.loads(source("data/processed/scenario_1/West_Bank_Emergency_and_Clinical_Facilities_for_Routing.geojson").read_text(encoding="utf-8"))["features"]
    facility_ids = {r["facility_id"] for r in facilities}
    excluded = [{k: f["properties"].get(k) for k in ("facility_id", "facility_name", "facility_type")} for f in routing if f["properties"]["facility_id"] not in facility_ids]
    csv_metadata = source("data/catalogues/spatial_layers.csv")
    checks = population["checks"] + [
        {"check": "derived_handoff_geometry_valid", "passed": not handoff["invalid_boundary_ids"]},
        {"check": "linked_points_covered_by_derived_boundary", "passed": not handoff["points_not_covered_by_linked_boundary"]},
        {"check": "derived_handoff_crs_4326", "passed": all(r["srs_id"] == 4326 for r in handoff["metadata"])},
    ]
    unchanged = all(hashlib.sha256((root / name).read_bytes()).hexdigest() == data["sha256"] for name, data in inputs.items())
    checks.append({"check": "all_inputs_unchanged_during_audit", "passed": unchanged})
    return {"schema_version": "1.0", "task": "SCRUM-31 preparation only", "started_at_utc": started,
            "finished_at_utc": datetime.now(timezone.utc).isoformat(), "python_dependencies": {p: version(p) for p in ("shapely", "pyproj")},
            "scope_gate": {"status": "pending_recorded_scope_and_approved_sources", "approved_new_requirements": [],
                           "canonical_issue": "SCRUM-30", "ready_for_done": False,
                           "snapshot_date": "2026-12-17", "matrix_commit": "85a44ba0629911b59988475368c084e3e33563e8",
                           "matrix_path": "docs/handoffs/SCRUM-30.md",
                           "note": "Frozen preparation decision state, not a live Jira check. Recheck recorded decisions before implementation or closure."},
            "audit_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "checks": checks, "invariants_passed": all(c["passed"] for c in checks), "layers": layers,
            "population": population, "derived_handoff": handoff, "source_geopackage_crs": gpkg_crs,
            "facility_catalogue": {"rows": len(facilities), "identifiers": identifier_audit(facilities, "facility_id"),
                                   "routing_extract_rows": len(routing), "extract_not_in_catalogue": excluded,
                                   "note": "The source master, routing extract and classified catalogue are different populations; no records were added or removed."},
            "metadata_csv": {"bytes": csv_metadata.stat().st_size, "usable": csv_metadata.stat().st_size > 0,
                             "canonical_source": "data/catalogues/mcp_sources.json"},
            "inputs": list(inputs.values()), "limitations": [
                "No source geometry repaired, IDs replaced, populations imputed or catalogue rewritten.",
                "Spatial containment is not official statistical identity. Preserve NULL values and count boundary population once.",
                "EPSG:4979 source facilities contain geographic Z coordinates; this audit does not certify vertical or 3D distances.",
                "No approved pilot AOI/master plan, schools/buildings/parcel/walking source or PCBS extension is inferred from file availability.",
                "No network closure, routing speed or current facility availability is reverified here."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/scrum-31/evidence/readiness.json")
    parser.add_argument("--require-ready", action="store_true")
    args = parser.parse_args(argv)
    report = audit(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"invariants_passed": report["invariants_passed"], "scope_gate": report["scope_gate"], "output": str(args.output)}, indent=2))
    return 1 if not report["invariants_passed"] else (2 if args.require_ready else 0)


if __name__ == "__main__":
    raise SystemExit(main())
