import unittest

import networkx as nx
from shapely.geometry import LineString

from emergency_health_access.network.scrum11_engine import ScenarioEngine
from emergency_health_access.network.prepare_scrum11_inputs import verified_centres


class DirectedCoverageTests(unittest.TestCase):
    def setUp(self):
        engine = self.engine = ScenarioEngine.__new__(ScenarioEngine)
        engine.graph = nx.MultiDiGraph()
        engine.nodes = {1: (0, 0), 2: (100, 0)}
        engine.geometry = {7: LineString([(0, 0), (100, 0)])}
        engine.edges = {7: (1, 2, {})}
        engine.graph.add_edge(1, 2, key=7, minutes=20, travel_time_min=20, length_m=100)
        engine.centres_by_node = {2: ["B"]}

    def test_origin_to_centre(self):
        e = self.engine
        times, _ = e.nearest_times()
        self.assertEqual(times[1], 20)
        self.assertEqual(e.nearest_distances()[0][1], 100)
        part, = e.reachable_parts(7, 10, times)
        self.assertEqual(part[1].bounds, (50, 0, 100, 0))
        e.centres_by_node = {1: ["A"]}
        self.assertNotIn(2, e.nearest_times()[0])
        self.assertEqual(e.reachable_parts(7, 10, {1: 0}), [])

    def test_block_only_selected_segment(self):
        e = self.engine
        e.graph.add_edge(2, 1, key=7)
        e.graph.add_edge(1, 2, key=8)
        self.assertEqual(list(e.closed_graph(7).edges(keys=True)), [(1, 2, 8)])
        self.assertEqual(e.graph.number_of_edges(), 3)

    def test_boundary_population_counted_once(self):
        e = self.engine
        e.population = {"A": 400}
        row = dict(boundary_id="A", population_2017=None, coverage_band="within_10_min",
                   within_10_min=True, within_20_min=True, within_30_min=True)
        self.assertEqual(e.summary([row, row])["within_10_min_known_population_2017"], 400)

    def test_verified_filter(self):
        row = dict(operational_availability="operational", emergency_capability_verification="verified",
                   source_date="2026-12-10", source_dataset="fixture")
        self.assertEqual(verified_centres([row, dict(row, operational_availability="unknown")]), [row])
