"""Build provisional 10/20/30-minute coverage and one synthetic closure case."""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path

from shapely.geometry import mapping

from emergency_health_access.network.scrum11_engine import (
    CLOSURE_OUTPUT,
    METADATA,
    OUTPUT,
    PROJECT_ROOT,
    THRESHOLDS,
    ScenarioEngine,
)


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"No rows to write: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_geojson(path: Path, features: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps({"type": "FeatureCollection", "features": features},
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path.write_bytes(content)
    # Main reads compressed service-area layers; keep them in sync when the
    # offline builder is explicitly run. A fixed timestamp makes gzip reproducible.
    path.with_suffix(path.suffix + ".gz").write_bytes(gzip.compress(content, mtime=0))


def point_features(rows: list[dict[str, object]], fields: tuple[str, ...]) -> list[dict[str, object]]:
    return [
        {
            "type": "Feature",
            "properties": {field: row[field] for field in fields},
            "geometry": {
                "type": "Point",
                "coordinates": [float(row["longitude"]), float(row["latitude"])],
            },
        }
        for row in rows
    ]


def example_route(
    engine: ScenarioEngine,
    closure_graph,
    comparison: list[dict[str, object]],
) -> dict[str, object] | None:
    candidates = sorted(
        (
            row for row in comparison
            if row["delta_time_min"] is not None and row["delta_time_min"] > 0.001
            and row["baseline_centre_id"] is not None
        ),
        key=lambda row: -row["delta_time_min"],
    )
    for row in candidates:
        start = int(row["candidate_node_id"])
        centre_id = str(row["baseline_centre_id"])
        end = int(engine.centres[centre_id]["candidate_node_id"])
        try:
            before = engine.route(start, end)
            after = engine.route(start, end, closure_graph)
        except ValueError:
            continue
        if after["total_time_min"] <= before["total_time_min"] + 0.001:
            continue
        for label, route in (("baseline", before), ("detour", after)):
            write_geojson(
                engine.root / CLOSURE_OUTPUT / f"{label}_example_route.geojson",
                [{
                    "type": "Feature",
                    "properties": {
                        "place_id": row["place_id"],
                        "facility_id": centre_id,
                        "route_status": label,
                        "distance_m": route["total_length_m"],
                        "estimated_time_min": route["total_time_min"],
                        "direction_assumption": "virtual_scenario",
                    },
                    "geometry": route["geometry"],
                }],
            )
        return {
            "place_id": row["place_id"],
            "community_name": row["community_name"],
            "facility_id": centre_id,
            "baseline_length_m": before["total_length_m"],
            "detour_length_m": after["total_length_m"],
            "delta_length_m": round(after["total_length_m"] - before["total_length_m"], 2),
            "baseline_time_min": before["total_time_min"],
            "detour_time_min": after["total_time_min"],
            "delta_time_min": round(after["total_time_min"] - before["total_time_min"], 4),
            "baseline_route_file": str((CLOSURE_OUTPUT / "baseline_example_route.geojson").as_posix()),
            "detour_route_file": str((CLOSURE_OUTPUT / "detour_example_route.geojson").as_posix()),
        }
    return None


def main() -> None:
    engine = ScenarioEngine()
    baseline_distances, baseline_paths = engine.nearest_times()
    baseline = engine.community_results(baseline_distances, baseline_paths)
    baseline_summary = engine.summary(baseline)
    if baseline_summary["communities_total"] != 850:
        raise ValueError("Expected 850 SCRUM-3 locality centroids")

    candidates = engine.closure_candidates()
    if not candidates:
        raise ValueError("No synthetic full closure maps within 100 m of a routable road segment")
    evaluated = []
    for candidate in candidates:
        graph = engine.closed_graph(int(candidate["segment_fid"]))
        distances, paths = engine.nearest_times(graph)
        results = engine.community_results(distances, paths)
        comparison, effect = engine.compare(baseline, results)
        evaluated.append((candidate, graph, distances, results, comparison, effect))
    with_detour = [item for item in evaluated if item[5]["communities_with_finite_detour"] > 0]
    pool = with_detour or evaluated
    selected = max(
        pool,
        key=lambda item: (
            item[5]["lost_coverage_communities"]["30"],
            item[5]["lost_coverage_communities"]["20"],
            item[5]["lost_coverage_communities"]["10"],
            item[5]["communities_with_increased_or_lost_access"],
            item[5]["communities_with_finite_detour"],
        ),
    )
    closure, closure_graph, closure_distances, closure_results, comparison, effect = selected
    closure_summary = engine.summary(closure_results)

    write_csv(engine.root / OUTPUT / "community_coverage.csv", baseline)
    uncovered = [
        row for row in baseline
        if row["coverage_band"] in {"over_30_min", "unreachable"}
    ]
    uncovered.sort(
        key=lambda row: (
            row["population_2017"] is None,
            -(row["population_2017"] or 0),
            row["place_id"],
        )
    )
    write_csv(
        engine.root / OUTPUT / "uncovered_communities_ranked.csv",
        [{"priority_rank": index, **row} for index, row in enumerate(uncovered, start=1)],
    )
    write_csv(
        engine.root / OUTPUT / "community_snap_review.csv",
        [row for row in baseline if row["coverage_band"] == "unassessed_snap_too_far"],
    )
    write_geojson(
        engine.root / OUTPUT / "community_coverage_points.geojson",
        point_features(
            baseline,
            ("place_id", "community_name", "governorate", "population_2017", "nearest_centre_id",
             "estimated_time_min", "coverage_band", "snap_distance_m"),
        ),
    )
    write_geojson(
        engine.root / OUTPUT / "provisional_centres.geojson",
        point_features(
            list(engine.centres.values()),
            ("facility_id", "facility_name", "facility_class", "candidate_node_id",
             "snap_distance_m", "operational_availability"),
        ),
    )
    write_json(engine.root / OUTPUT / "coverage_summary.json", {"metadata": METADATA, "baseline": baseline_summary})

    write_csv(engine.root / CLOSURE_OUTPUT / "closure_community_comparison.csv", comparison)
    write_geojson(
        engine.root / CLOSURE_OUTPUT / "closure_community_comparison.geojson",
        point_features(
            comparison,
            ("place_id", "community_name", "population_2017", "baseline_time_min",
             "closure_time_min", "delta_time_min", "baseline_band", "closure_band", "affected"),
        ),
    )
    segment_id = int(closure["segment_fid"])
    closure_geometry = engine.geometry[segment_id]
    from shapely.ops import transform
    write_geojson(
        engine.root / CLOSURE_OUTPUT / "selected_closed_segment.geojson",
        [{
            "type": "Feature",
            "properties": closure,
            "geometry": mapping(transform(engine.to_wgs84.transform, closure_geometry)),
        }],
    )
    route_example = example_route(engine, closure_graph, comparison)

    area_counts = {"baseline": {}, "closure": {}}
    for threshold in THRESHOLDS:
        baseline_features = engine.service_area_features(threshold, baseline_distances)
        closure_features = engine.service_area_features(threshold, closure_distances, closed_segment=segment_id)
        write_geojson(engine.root / OUTPUT / f"service_area_{threshold}_min.geojson", baseline_features)
        write_geojson(engine.root / CLOSURE_OUTPUT / f"closure_service_area_{threshold}_min.geojson", closure_features)
        area_counts["baseline"][str(threshold)] = len(baseline_features)
        area_counts["closure"][str(threshold)] = len(closure_features)

    write_json(
        engine.root / CLOSURE_OUTPUT / "closure_summary.json",
        {
            "metadata": METADATA,
            "closure": closure,
            "baseline": baseline_summary,
            "after_closure": closure_summary,
            "effect": effect,
            "example_route_same_facility": route_example,
            "service_area_line_feature_counts": area_counts,
            "candidate_full_closures_evaluated": len(evaluated),
            "selection_policy": "Among synthetic full closures with a finite detour, prioritize loss of 30/20/10-minute coverage and affected communities.",
        },
    )
    print(json.dumps({
        "baseline": baseline_summary,
        "selected_closure": closure,
        "effect": effect,
        "example_route": route_example,
        "line_feature_counts": area_counts,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
