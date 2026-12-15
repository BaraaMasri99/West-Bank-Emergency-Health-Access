"""Validate the SCRUM-11 baseline network and select provisional centres.

This consumes the existing SCRUM-3 catalogue and SCRUM-4 snap/graph audits.
It does not infer road access, operational facility status, or population joins.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

import networkx as nx


PROJECT_ROOT = Path(__file__).resolve().parents[3]
REVIEW = PROJECT_ROOT / "data" / "processed" / "road_network" / "review"
OUTPUT = PROJECT_ROOT / "data" / "processed" / "scenario_3"
MAX_SNAP_M = 500.0


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def unique_by(rows: list[dict[str, str]], field: str) -> dict[str, dict[str, str]]:
    result = {row[field]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate {field} in input")
    return result


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"No rows to write: {path}")
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def inspect_graph() -> tuple[nx.MultiGraph, dict[str, object]]:
    node_rows = read_csv(REVIEW / "road_graph_nodes.csv")
    edge_rows = read_csv(REVIEW / "road_graph_edges.csv")
    nodes = unique_by(node_rows, "node_id")
    unique_by(edge_rows, "segment_fid")
    graph = nx.MultiGraph()
    for row in node_rows:
        node_id = int(row["node_id"])
        x, y = float(row["easting_m"]), float(row["northing_m"])
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError(f"Non-finite node coordinate: {node_id}")
        graph.add_node(node_id, easting_m=x, northing_m=y)

    cost_difference_max_min = 0.0
    inconsistent_cost_segments = 0
    directions = Counter()
    for row in edge_rows:
        segment_id = int(row["segment_fid"])
        start, end = int(row["from_node"]), int(row["to_node"])
        if str(start) not in nodes or str(end) not in nodes:
            raise ValueError(f"Missing endpoint for segment {segment_id}")
        length_m = float(row["length_m"])
        speed_kmh = float(row["assumed_speed_kmh"])
        minutes = float(row["travel_time_min"])
        if not all(math.isfinite(value) and value > 0 for value in (length_m, speed_kmh, minutes)):
            raise ValueError(f"Invalid length, speed, or cost for segment {segment_id}")
        calculated_minutes = length_m * 0.06 / speed_kmh
        difference = abs(minutes - calculated_minutes)
        cost_difference_max_min = max(cost_difference_max_min, difference)
        if difference > 0.001:
            inconsistent_cost_segments += 1
        direction = row["direction_sim"]
        directions[direction] += 1
        graph.add_edge(
            start,
            end,
            key=segment_id,
            road_id=row["road_id"],
            length_m=length_m,
            travel_time_min=minutes,
        )

    if inconsistent_cost_segments:
        raise ValueError(f"{inconsistent_cost_segments} segment travel costs disagree with length/speed")
    components = list(nx.connected_components(graph))
    largest = max(components, key=len)
    component_by_node = {
        node: index
        for index, members in enumerate(sorted(components, key=lambda members: (-len(members), min(members))), start=1)
        for node in members
    }
    summary = {
        "crs": "EPSG:32636",
        "node_count": graph.number_of_nodes(),
        "edge_segments": graph.number_of_edges(),
        "connected_components": len(components),
        "largest_component_nodes": len(largest),
        "direction_assumptions": dict(directions),
        "max_travel_cost_difference_min": round(cost_difference_max_min, 6),
        "cost_disagreements_over_0_001_min": inconsistent_cost_segments,
        "component_by_node": component_by_node,
    }
    return graph, summary


def prepare_facilities(graph: nx.MultiGraph, component_by_node: dict[int, int]) -> tuple[list[dict[str, object]], list[dict[str, object]], dict[str, object]]:
    catalogue = unique_by(read_csv(PROJECT_ROOT / "data" / "catalogues" / "facilities.csv"), "facility_id")
    snap_rows = read_csv(REVIEW / "facility_network_snap_audit.csv")
    snaps = unique_by(snap_rows, "facility_id")
    if catalogue.keys() != snaps.keys():
        raise ValueError("Facility catalogue and snap audit have different facility IDs")

    selected = []
    audit = []
    reason_counts = Counter()
    source_review_counts = Counter()
    for facility_id in sorted(catalogue):
        facility = catalogue[facility_id]
        snap = snaps[facility_id]
        if facility["facility_class"] != snap["facility_class"]:
            raise ValueError(f"Facility class changed in snap audit: {facility_id}")
        if facility["emergency_capability_indicated"] != snap["emergency_capability_indicated"]:
            raise ValueError(f"Facility capability changed in snap audit: {facility_id}")
        if facility["crs"] != "EPSG:4326" or facility["is_synthetic"].lower() != "false":
            raise ValueError(f"Unexpected facility CRS or provenance: {facility_id}")
        if any(abs(float(facility[field]) - float(snap[field])) > 1e-7 for field in ("longitude", "latitude")):
            raise ValueError(f"Facility coordinates changed in snap audit: {facility_id}")
        node_id = int(snap["candidate_node_id"])
        if node_id not in graph:
            raise ValueError(f"Snap node is not routable: {facility_id}")
        distance_m = float(snap["candidate_snap_distance_m"])
        if float(snap["max_snap_m"]) != MAX_SNAP_M:
            raise ValueError(f"Snap threshold differs from SCRUM-11 rule: {facility_id}")
        if not math.isfinite(distance_m) or distance_m < 0:
            raise ValueError(f"Invalid snap distance: {facility_id}")
        indicated = facility["emergency_capability_indicated"].lower() == "true"
        reason = (
            "capability_not_indicated" if not indicated else
            "snap_too_far" if distance_m > MAX_SNAP_M else
            "candidate_needs_review"
        )
        selected_flag = reason == "candidate_needs_review"
        if selected_flag != (snap["review_status"] == "candidate_needs_review"):
            raise ValueError(f"Candidate status disagrees with snap audit: {facility_id}")
        reason_counts[reason] += 1
        source_review_counts[snap["review_status"]] += 1
        audit_row = {
            "facility_id": facility_id,
            "facility_class": facility["facility_class"],
            "candidate_node_id": node_id,
            "snap_distance_m": distance_m,
            "selection_reason": reason,
            "source_snap_review_status": snap["review_status"],
            "selected_provisionally": selected_flag,
            "graph_component_id": component_by_node[node_id],
            "operational_availability": snap["operational_availability"],
        }
        audit.append(audit_row)
        if selected_flag:
            selected.append({
                **audit_row,
                "facility_name": facility["facility_name"],
                "longitude": facility["longitude"],
                "latitude": facility["latitude"],
                "source_dataset": facility["source_dataset"],
                "source_date": facility["source_date"],
                "verification_status": facility["verification_status"],
                "emergency_capability_verification": facility["emergency_capability_verification"],
            })

    summary = {
        "catalogue_facilities": len(catalogue),
        "selection_rule": "emergency_capability_indicated=true and audited nearest-node distance <=500 m",
        "selected_provisional_centres": len(selected),
        "selection_reasons": dict(reason_counts),
        "source_snap_review_status_counts": dict(source_review_counts),
        "selected_by_facility_class": dict(Counter(row["facility_class"] for row in selected)),
        "selected_by_graph_component": dict(Counter(str(row["graph_component_id"]) for row in selected)),
        "selected_with_unknown_operational_availability": sum(row["operational_availability"] == "unknown" for row in selected),
        "snap_warning": "A nearest graph node does not establish a legal entrance or road access.",
    }
    return selected, audit, summary


def verified_centres(rows):
    from datetime import date

    accepted = []
    for row in rows:
        if (row["operational_availability"] != "operational"
                or row["emergency_capability_verification"] != "verified"):
            continue
        date.fromisoformat(row["source_date"])
        if row["source_dataset"].strip().lower() in {"", "unknown"}:
            raise ValueError("Missing verification source")
        accepted.append(row)
    return accepted


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--verified-only", action="store_true")
    args = parser.parse_args()
    graph, network = inspect_graph()
    expected = json.loads((REVIEW / "audit_summary.json").read_text(encoding="utf-8"))["baseline_graph"]
    for field in ("node_count", "edge_segments", "connected_components"):
        if network[field] != expected[field]:
            raise ValueError(f"Graph audit mismatch for {field}: {network[field]} != {expected[field]}")
    component_by_node = network.pop("component_by_node")
    selected, audit, facilities = prepare_facilities(graph, component_by_node)
    verified = verified_centres(selected)
    facilities["verified_count"] = len(verified)
    facilities["centre_mode"] = "verified_only" if args.verified_only else "provisional"
    if args.verified_only:
        if not verified:
            raise ValueError("No dated, verified operational centres. Previous outputs unchanged.")
        selected = verified
    facilities["active_count"] = len(selected)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUTPUT / "facility_selection_audit.csv", audit)
    write_csv(OUTPUT / "provisional_centres.csv", selected)
    report = {
        "stage": "SCRUM-11 input readiness, phases A-D",
        "analysis_status": "provisional_not_operationally_verified",
        "network": network,
        "facilities": facilities,
        "population_join_status": "SCRUM-4 geographic crosswalk, official ID differences retained",
        "closure_status": "not_applied; no obstacle automatically blocks an edge",
    }
    (OUTPUT / "input_readiness.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
