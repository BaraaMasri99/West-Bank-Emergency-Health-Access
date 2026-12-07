"""Baseline route on the audited endpoint graph (both directions assumed)."""
import argparse
import csv
import json
from pathlib import Path
import networkx as nx

BASE = Path(__file__).resolve().parents[3] / 'data' / 'processed' / 'road_network' / 'review'


def load_graph():
    graph = nx.MultiGraph()
    with (BASE / 'road_graph_edges.csv').open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            graph.add_edge(int(row['from_node']), int(row['to_node']),
                           key=int(row['segment_fid']),
                           minutes=float(row['travel_time_min']),
                           length_m=float(row['length_m']), road_id=row['road_id'])
    return graph


def route(graph, start, end):
    if start not in graph or end not in graph:
        raise ValueError('Node ID missing from graph')
    if not nx.has_path(graph, start, end):
        raise ValueError('Disconnected nodes; no route exists in baseline graph')
    # For parallel edges, cost is the quickest available segment.
    nodes = nx.shortest_path(graph, start, end,
                             weight=lambda a, b, data: min(e['minutes'] for e in data.values()))
    legs = []
    for a, b in zip(nodes, nodes[1:]):
        edge_id, edge = min(graph[a][b].items(), key=lambda item: item[1]['minutes'])
        legs.append({'segment_fid': edge_id, 'road_id': edge['road_id'],
                     'minutes': edge['minutes'], 'length_m': edge['length_m']})
    return {'start_node': start, 'end_node': end, 'nodes': nodes, 'legs': legs,
            'total_minutes': round(sum(x['minutes'] for x in legs), 4),
            'total_length_m': round(sum(x['length_m'] for x in legs), 2),
            'direction_assumption': 'both_unverified', 'closure_policy': 'not_applied'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('start_node', type=int)
    parser.add_argument('end_node', type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(route(load_graph(), args.start_node, args.end_node), indent=2))
    except ValueError as error:
        parser.exit(2, f'{error}\n')
