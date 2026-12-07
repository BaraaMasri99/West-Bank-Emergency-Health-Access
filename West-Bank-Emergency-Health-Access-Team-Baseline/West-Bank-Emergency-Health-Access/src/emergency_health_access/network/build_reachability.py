"""Provisional 10/20/30 minute graph-node reachability from candidate facilities."""
import csv
import json
from collections import Counter
from pathlib import Path

import networkx as nx

BASE = Path(__file__).resolve().parents[3] / 'data' / 'processed' / 'road_network' / 'review'
THRESHOLDS = (10, 20, 30)

with (BASE / 'facility_network_snap_audit.csv').open(encoding='utf-8-sig', newline='') as f:
    snaps = list(csv.DictReader(f))
with (BASE / 'road_graph_edges.csv').open(encoding='utf-8-sig', newline='') as f:
    edges = list(csv.DictReader(f))

graph = nx.Graph()
for edge in edges:
    u, v, cost = int(edge['from_node']), int(edge['to_node']), float(edge['travel_time_min'])
    if cost <= 0:
        continue
    if not graph.has_edge(u, v) or cost < graph[u][v]['minutes']:
        graph.add_edge(u, v, minutes=cost)

sources = {int(s['candidate_node_id']) for s in snaps if s['review_status'] == 'candidate_needs_review'}
assert sources and sources <= set(graph.nodes)
times = nx.multi_source_dijkstra_path_length(graph, sources, cutoff=max(THRESHOLDS), weight='minutes')
with (BASE / 'baseline_reachable_nodes.csv').open('w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=['node_id','nearest_candidate_facility_min','within_10_min','within_20_min','within_30_min'])
    writer.writeheader()
    for node, minutes in sorted(times.items()):
        writer.writerow({'node_id': node, 'nearest_candidate_facility_min': round(minutes, 4),
                         'within_10_min': int(minutes <= 10),
                         'within_20_min': int(minutes <= 20),
                         'within_30_min': int(minutes <= 30)})

components = list(nx.connected_components(graph))
node_component = {node: i for i, members in enumerate(components) for node in members}
source_components = {node_component[n] for n in sources}
summary = {
    'source_facility_candidates': sum(s['review_status'] == 'candidate_needs_review' for s in snaps),
    'distinct_source_nodes': len(sources),
    'source_connected_components': len(source_components),
    'all_graph_nodes': graph.number_of_nodes(),
    'reachable_node_counts': {str(t): sum(minutes <= t for minutes in times.values()) for t in THRESHOLDS},
    'nodes_unreachable_within_30_min': graph.number_of_nodes() - len(times),
    'units': {'time': 'minutes', 'length': 'metres', 'network_crs': 'EPSG:32636'},
    'method': 'multi-source shortest path over the endpoint graph; synthetic speeds; both directions assumed; no closures',
    'scope': 'graph nodes only, not polygon area or population coverage; candidate facilities are not operationally verified',
}
assert summary['reachable_node_counts']['10'] <= summary['reachable_node_counts']['20'] <= summary['reachable_node_counts']['30']
(BASE / 'baseline_reachability_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(json.dumps(summary, indent=2))
