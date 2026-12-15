"""Verify SCRUM-4 delivery integrity without claiming field validation."""

import csv
import json
import sqlite3
import zipfile
from collections import Counter
from pathlib import Path


APP = Path(__file__).resolve().parents[3]
REVIEW = APP / "data/processed/road_network/review"


def read_csv(name):
    with (REVIEW / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    nodes = read_csv("road_graph_nodes.csv")
    edges = read_csv("road_graph_edges.csv")
    missing_speed = read_csv("roads_missing_speed.csv")
    components = read_csv("disconnected_components.csv")
    population = read_csv("community_boundary_join_audit.csv")
    obstacles = read_csv("obstacle_provenance_audit.csv")
    impact = read_csv("disconnected_impact_priority.csv")

    node_ids = {int(row["node_id"]) for row in nodes}
    edge_ids = {int(row["segment_fid"]) for row in edges}
    require(len(node_ids) == len(nodes) == 15685, "Duplicate or missing graph nodes")
    require(len(edge_ids) == len(edges) == 19887, "Duplicate or missing graph edges")
    require(all(int(row["from_node"]) in node_ids and int(row["to_node"]) in node_ids for row in edges),
            "An edge references a missing node")
    require(all(float(row["assumed_speed_kmh"]) > 0 and float(row["length_m"]) > 0 for row in edges),
            "Nonpositive graph cost input")
    require(all(abs(float(row["travel_time_min"]) - float(row["length_m"]) / 1000 /
                    float(row["assumed_speed_kmh"]) * 60) <= 0.001 for row in edges),
            "Travel cost differs from length/speed rule")
    require({row["direction_assumption"] for row in edges} == {"both_unverified"},
            "Direction assumption changed without source review")
    excluded_ids = {int(row["segment_fid"]) for row in missing_speed}
    require(len(excluded_ids) == len(missing_speed) == 28 and not (excluded_ids & edge_ids),
            "A missing-speed segment entered the baseline graph")
    require(Counter(row["road_class"] for row in missing_speed) ==
            Counter({"Military fence?": 10, "Main Proposed ?": 16, "356": 2}),
            "Missing-speed source classes changed")
    require(len(components) == len(impact) == 265 and
            sum(int(row["segment_count"]) for row in components) == 406 and
            {row["component_id"] for row in components} == {row["component_id"] for row in impact},
            "Disconnected-component review is incomplete")

    joins = Counter(row["join_status"] for row in population)
    require(len(population) == 850 and joins == Counter({"unique_id_match": 531, "unmatched": 319}),
            "Population join audit changed")
    require(sum(row["population_conflict"] == "True" for row in population) == 61,
            "Population conflict count changed")
    require(len(obstacles) == 1562, "Obstacle provenance audit changed")

    source = APP / "data/raw/prcs/Palestine_Road_Network_PRCS_GIS.geojson"
    with source.open(encoding="utf-8") as stream:
        road_fields = set(json.load(stream)["features"][0]["properties"])
    require(not road_fields.intersection({"oneway", "access", "motor_vehicle", "turn_restriction"}),
            "New direction/access fields require explicit review")

    project = APP / "data/qgis/West_Bank_Emergency_Access_Network_Review.qgz"
    with zipfile.ZipFile(project) as archive:
        require(archive.testzip() is None and any(name.endswith(".qgs") for name in archive.namelist()),
                "QGIS review project is not a valid archive")

    result = {
        "technical_checks": "passed",
        "graph_nodes": len(nodes),
        "graph_edges": len(edges),
        "excluded_missing_speed_segments": len(missing_speed),
        "disconnected_segments_catalogued": 406,
        "disconnected_components_ranked": len(impact),
        "exact_population_id_matches": joins["unique_id_match"],
        "unmatched_population_ids": joins["unmatched"],
        "conflicting_population_values": 61,
        "dated_obstacles_catalogued": len(obstacles),
        "qgis_review_project": str(project.relative_to(APP)),
        "operational_verification": "not established by these checks",
    }
    (REVIEW / "verification_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
