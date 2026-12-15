"""Rank SCRUM-4 disconnected components by nearby graph demand.

This is a review queue, never a rule for adding a road connection.
"""

import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx


APP = Path(__file__).resolve().parents[3]
REVIEW = APP / "data/processed/road_network/review"
SCENARIO = APP / "data/processed/scenario_3"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    edges = rows(REVIEW / "road_graph_edges.csv")
    graph = nx.Graph()
    segment_nodes = {}
    for edge in edges:
        a, b = int(edge["from_node"]), int(edge["to_node"])
        graph.add_edge(a, b)
        segment_nodes[int(edge["segment_fid"])] = (a, b)

    component_gpkg = APP / "data/processed/road_network/West_Bank_Road_Components_Lines.gpkg"
    with sqlite3.connect(f"file:{component_gpkg}?mode=ro", uri=True) as db:
        table = db.execute("SELECT table_name FROM gpkg_contents WHERE data_type='features'").fetchone()[0]
        segment_fids_by_component = defaultdict(set)
        for component_id, segment_fid in db.execute(f'SELECT comp, cat FROM "{table}"'):
            segment_fids_by_component[int(component_id)].add(int(segment_fid))

    components = sorted(nx.connected_components(graph), key=lambda members: (-len(members), min(members)))
    component_by_node = {node: i for i, members in enumerate(components, 1) for node in members}
    communities = defaultdict(list)
    for place in rows(SCENARIO / "community_snap_review.csv"):
        if float(place["snap_distance_m"]) <= 1000:
            communities[component_by_node[int(place["candidate_node_id"])]].append(place)
    facilities = Counter(
        component_by_node[int(facility["candidate_node_id"])]
        for facility in rows(SCENARIO / "provisional_centres.csv")
    )

    ranked = []
    for component in rows(REVIEW / "disconnected_components.csv"):
        segment_fids = segment_fids_by_component[int(component["component_id"])]
        if len(segment_fids) != int(component["segment_count"]):
            raise ValueError(f"Segment count changed for component {component['component_id']}")
        all_graph_ids = sorted({
            component_by_node[node]
            for segment_fid in segment_fids
            for node in segment_nodes.get(segment_fid, ())
        })
        # A GRASS component can intersect the largest endpoint-graph component.
        # Its shared graph ID does not mean that every main-graph facility or
        # community is associated with this one disconnected GRASS component.
        graph_ids = [graph_id for graph_id in all_graph_ids if graph_id != 1]
        nearby = [place for graph_id in graph_ids for place in communities[graph_id]]
        known_population = sum(int(place["population_2017"]) for place in nearby if place["population_2017"])
        ranked.append({
            "component_id": component["component_id"],
            "road_ids": component["road_ids"],
            "segment_count": component["segment_count"],
            "nearest_endpoint_gap_m": component["nearest_endpoint_gap_m"],
            "graph_component_ids": "|".join(map(str, graph_ids)),
            "shares_largest_graph_component": 1 in all_graph_ids,
            "assessed_community_count": len(nearby),
            "known_population_2017": known_population,
            "unknown_population_count": sum(not place["population_2017"] for place in nearby),
            "provisional_centre_count": sum(facilities[graph_id] for graph_id in graph_ids),
            "review_priority": "demand_or_centre" if nearby or any(facilities[g] for g in graph_ids) else component["review_priority"],
            "decision": "verify_geometry_and_vehicle_access_before_connecting",
        })

    ranked.sort(key=lambda row: (
        row["review_priority"] != "demand_or_centre",
        -row["assessed_community_count"],
        -row["provisional_centre_count"],
        -row["known_population_2017"],
        float(row["nearest_endpoint_gap_m"]),
    ))
    output = REVIEW / "disconnected_impact_priority.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(ranked[0]))
        writer.writeheader()
        writer.writerows(ranked)
    summary = {
        "reviewed_components": len(ranked),
        "components_with_assessed_communities": sum(row["assessed_community_count"] > 0 for row in ranked),
        "components_with_provisional_centres": sum(row["provisional_centre_count"] > 0 for row in ranked),
        "components_without_graph_edges": sum(not row["graph_component_ids"] and not row["shares_largest_graph_component"] for row in ranked),
        "components_sharing_largest_graph_component": sum(row["shares_largest_graph_component"] for row in ranked),
        "method": "GRASS cat is matched to source segment fid as validated by audit_summary.json; community and centre nodes are assigned to the existing endpoint graph; no spatial connection is inferred.",
        "caveat": "Counts are review priorities, not unique population totals across rows or verified road access.",
    }
    (REVIEW / "disconnected_impact_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
