"""Routing contract checks: prohibited directions, units and parallel roads."""
import csv
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / 'src/emergency_health_access/network/route_demo.py'
if not MODULE_PATH.exists():
    MODULE_PATH = Path(__file__).with_name('route_demo.py')
spec = importlib.util.spec_from_file_location('scrum4_route_demo', MODULE_PATH)
routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routing)


class RoutingContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.rows = [
            dict(segment_fid=1, road_id='R1', from_node=1, to_node=2, length_m=500,
                 travel_time_min=1, direction_sim='forward', cost_sim_sec=60, reverse_cost_sim_sec=-1),
            dict(segment_fid=2, road_id='R2', from_node=2, to_node=3, length_m=1000,
                 travel_time_min=2, direction_sim='both', cost_sim_sec=120, reverse_cost_sim_sec=120),
            dict(segment_fid=3, road_id='R3', from_node=3, to_node=4, length_m=250,
                 travel_time_min=.5, direction_sim='reverse', cost_sim_sec=-1, reverse_cost_sim_sec=30),
        ]
        with (self.base/'road_graph_nodes.csv').open('w', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['node_id', 'easting_m', 'northing_m'])
            writer.writerows([(i, i, 0) for i in range(1, 6)])
        self.save()

    def save(self):
        with (self.base/'road_graph_edges.csv').open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(self.rows[0]))
            writer.writeheader()
            writer.writerows(self.rows)

    def test_forward_and_seconds_to_minutes(self):
        result = routing.route(routing.load_graph(self.base), 1, 3)
        self.assertEqual(result['nodes'], [1, 2, 3])
        self.assertEqual(result['total_minutes'], 3)
        self.assertEqual(result['total_length_m'], 1500)
        self.assertEqual(result['direction_assumption'], 'synthetic_scenario_unverified')

    def test_prohibited_forward_reverse(self):
        with self.assertRaisesRegex(ValueError, 'no route'):
            routing.route(routing.load_graph(self.base), 2, 1)

    def test_reverse_only_road(self):
        graph = routing.load_graph(self.base)
        self.assertEqual(routing.route(graph, 4, 3)['total_minutes'], .5)
        with self.assertRaisesRegex(ValueError, 'no route'):
            routing.route(graph, 3, 4)

    def test_parallel_roads_choose_fastest(self):
        self.rows.append(dict(self.rows[1], segment_fid=4, road_id='R4', length_m=600,
                              travel_time_min=1, cost_sim_sec=60, reverse_cost_sim_sec=60))
        self.save()
        result = routing.route(routing.load_graph(self.base), 2, 3)
        self.assertEqual(result['legs'][0]['segment_fid'], 4)
        self.assertEqual(result['total_minutes'], 1)

    def test_baseline_is_explicitly_bidirectional(self):
        result = routing.route(routing.load_graph(self.base, mode='baseline'), 2, 1)
        self.assertEqual(result['total_minutes'], 1)
        self.assertEqual(result['direction_assumption'], 'both_unverified')

    def test_isolated_and_missing_nodes(self):
        graph = routing.load_graph(self.base)
        with self.assertRaisesRegex(ValueError, 'no route'):
            routing.route(graph, 1, 5)
        with self.assertRaisesRegex(ValueError, 'missing'):
            routing.route(graph, 1, 999)

    def test_inconsistent_direction_rejected(self):
        self.rows[0]['reverse_cost_sim_sec'] = 60
        self.save()
        with self.assertRaisesRegex(ValueError, 'disagree'):
            routing.load_graph(self.base)

    def test_nonfinite_cost_rejected(self):
        self.rows[0]['cost_sim_sec'] = math.inf
        self.save()
        with self.assertRaisesRegex(ValueError, 'Invalid'):
            routing.load_graph(self.base)


if __name__ == '__main__':
    unittest.main()
