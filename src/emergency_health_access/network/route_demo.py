"""Node-to-node routing with explicit baseline or synthetic-direction mode."""
import argparse
import csv
import json
import math
from pathlib import Path

import networkx as nx

BASE = Path(__file__).resolve().parents[3] / 'data/processed/road_network/review'


def load_graph(base=BASE, mode='virtual_scenario'):
    if mode not in {'baseline', 'virtual_scenario'}:
        raise ValueError('Unknown direction mode')
    graph = nx.MultiDiGraph()
    graph.graph['direction_mode'] = mode
    with (base / 'road_graph_nodes.csv').open(encoding='utf-8-sig', newline='') as handle:
        for node in csv.DictReader(handle):
            graph.add_node(int(node['node_id']))
    with (base / 'road_graph_edges.csv').open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if mode == 'virtual_scenario' and not {'direction_sim', 'cost_sim_sec', 'reverse_cost_sim_sec'}.issubset(reader.fieldnames or []):
            raise ValueError('Rebuild the SCRUM-4 graph to include virtual direction fields')
        for row in reader:
            start, end = int(row['from_node']), int(row['to_node'])
            if start not in graph or end not in graph:
                raise ValueError('Edge references a missing graph node')
            key = int(row['segment_fid'])
            if mode == 'baseline':
                costs = [float(row['travel_time_min']) * 60] * 2
            else:
                direction = row['direction_sim']
                if direction not in {'both', 'forward', 'reverse', 'excluded', 'closed', 'none'}:
                    raise ValueError('Unsupported direction in graph')
                costs = [float(row['cost_sim_sec']), float(row['reverse_cost_sim_sec'])]
                allowed = [direction in {'both', 'forward'}, direction in {'both', 'reverse'}]
                if any((cost >= 0) != ok for cost, ok in zip(costs, allowed)):
                    raise ValueError('Direction and cost fields disagree')
            for a, b, seconds, traversal in [(start, end, costs[0], 'forward'), (end, start, costs[1], 'reverse')]:
                if not math.isfinite(seconds) or (seconds < 0 and seconds != -1):
                    raise ValueError('Invalid network travel cost')
                if seconds == -1:
                    continue
                graph.add_edge(a, b, key=key, minutes=seconds / 60,
                               length_m=float(row['length_m']), road_id=row['road_id'], traversal=traversal)
    return graph


def route(graph, start, end):
    if start not in graph or end not in graph:
        raise ValueError('Node ID missing from graph')
    try:
        nodes = nx.shortest_path(graph, start, end,
                                weight=lambda a, b, data: min(e['minutes'] for e in data.values()))
    except nx.NetworkXNoPath as error:
        raise ValueError('Disconnected or direction-restricted nodes; no route exists') from error
    legs = []
    for a, b in zip(nodes, nodes[1:]):
        edge_id, edge = min(graph[a][b].items(), key=lambda item: item[1]['minutes'])
        legs.append({'segment_fid': edge_id, 'road_id': edge['road_id'],
                     'minutes': edge['minutes'], 'length_m': edge['length_m'],
                     'from_node': a, 'to_node': b, 'traversal': edge['traversal']})
    mode = graph.graph.get('direction_mode', 'unknown')
    return {'start_node': start, 'end_node': end, 'nodes': nodes, 'legs': legs,
            'total_minutes': round(sum(x['minutes'] for x in legs), 4),
            'total_length_m': round(sum(x['length_m'] for x in legs), 2),
            'direction_mode': mode,
            'direction_assumption': 'synthetic_scenario_unverified' if mode == 'virtual_scenario' else 'both_unverified',
            'closure_policy': 'not_applied',
            'crs': 'EPSG:32636', 'time_unit': 'minutes', 'distance_unit': 'metres',
            'warnings': ['Travel time and directions are academic assumptions, not verified live emergency routing.']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('start_node', type=int)
    parser.add_argument('end_node', type=int)
    parser.add_argument('--mode', choices=['baseline', 'virtual_scenario'], default='virtual_scenario')
    args = parser.parse_args()
    try:
        print(json.dumps(route(load_graph(mode=args.mode), args.start_node, args.end_node), indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f'{error}\n')
