"""SCRUM-20 part 3, directed routing, assumed speeds and centre selection."""
import csv
import math
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import networkx as nx
from pyproj import Transformer

from emergency_health_access.network import prepare_scrum11_inputs as preparation
from emergency_health_access.network.direction_rules import VirtualDirectionRules
from emergency_health_access.network.route_demo import load_graph, route
from emergency_health_access.network.scrum11_engine import Community, ScenarioEngine, read_csv


ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / "data/processed/road_network/review"


def engine_fixture(arcs, centres, nodes=range(1, 7)):
    engine = ScenarioEngine.__new__(ScenarioEngine)
    engine.graph = nx.MultiDiGraph()
    engine.graph.add_nodes_from(nodes)
    for key, (start, end, minutes, metres) in enumerate(arcs, 1):
        engine.graph.add_edge(start, end, key=key, segment_fid=key,
                              road_id=f"R{key}", travel_time_min=minutes,
                              minutes=minutes, length_m=metres)
    engine.centres_by_node = centres
    return engine


class MultipleCentreTests(unittest.TestCase):
    def test_fastest_centre_differs_from_shortest_distance(self):
        engine = engine_fixture([(1, 2, 10, 100), (1, 3, 2, 500)],
                                {2: ["near"], 3: ["fast"]})
        times, paths = engine.nearest_times()
        lengths, short_paths = engine.nearest_distances()
        self.assertEqual((times[1], paths[1][0]), (2, 3))
        self.assertEqual((lengths[1], short_paths[1][0]), (100, 2))

    def test_centre_with_outbound_only_access_is_not_selected(self):
        engine = engine_fixture([(2, 1, .1, 10), (1, 3, 8, 800)],
                                {2: ["wrong_direction"], 3: ["reachable"]})
        self.assertEqual(engine.nearest_times()[1][1][0], 3)
        self.assertEqual(engine.nearest_distances()[1][1][0], 3)

    def test_equal_cost_centres_have_repeatable_selection(self):
        arcs = [(1, 3, 2, 100), (1, 2, 2, 100)]
        for centres in ({3: ["B"], 2: ["A"]}, {2: ["A"], 3: ["B"]}):
            engine = engine_fixture(arcs, centres)
            self.assertEqual(engine.nearest_times()[1][1][0], 2)
            self.assertEqual(engine.nearest_distances()[1][1][0], 2)

    def test_isolated_origin_and_component_without_centre(self):
        engine = engine_fixture([(1, 2, 1, 100), (4, 5, 1, 100)], {2: ["A"]})
        for distances, _ in (engine.nearest_times(), engine.nearest_distances()):
            self.assertTrue({1, 2}.issubset(distances))
            self.assertTrue({4, 5, 6}.isdisjoint(distances))
        for target in (4, 6):
            with self.assertRaisesRegex(ValueError, "No network route"):
                engine.route(1, target)

    def test_community_selection_and_unreachable_values(self):
        engine = engine_fixture([(1, 2, 2, 100)], {2: ["A", "B"]})
        engine.communities = [Community("P1", "Test", "Test", 10, 0, 0, 1, 0),
                              Community("P2", "Isolated", "Test", 10, 0, 0, 6, 0)]
        engine.links = {p.place_id: {"boundary_id": "boundary"} for p in engine.communities}
        rows = engine.community_results(*engine.nearest_times())
        self.assertEqual(rows[0]["nearest_centre_id"], "A")
        self.assertEqual(rows[0]["estimated_time_min"], 2)
        self.assertIsNone(rows[1]["nearest_centre_id"])
        self.assertIsNone(rows[1]["estimated_time_min"])
        self.assertEqual(rows[1]["coverage_band"], "unreachable")

    def test_centres_have_zero_cost_to_themselves(self):
        engine = engine_fixture([], {2: ["A"], 3: ["B"]})
        for distances, paths in (engine.nearest_times(), engine.nearest_distances()):
            for centre in (2, 3):
                self.assertEqual(distances[centre], 0)
                self.assertEqual(paths[centre], [centre])


class SpeedValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.row = dict(segment_fid=1, road_id="R1", from_node=1, to_node=2,
                        length_m=1000, assumed_speed_kmh=30, travel_time_min=2,
                        direction_sim="forward", cost_sim_sec=120, reverse_cost_sim_sec=-1)
        self.write("road_graph_nodes.csv", [dict(node_id=i, easting_m=i, northing_m=0)
                                           for i in (1, 2)])

    def write(self, name, rows):
        with (self.base / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    def inspect(self):
        self.write("road_graph_edges.csv", [self.row])
        with patch.object(preparation, "REVIEW", self.base):
            return preparation.inspect_graph()

    def test_doubling_speed_halves_route_time(self):
        totals = []
        for speed, minutes in ((30, 2), (60, 1)):
            self.row.update(assumed_speed_kmh=speed, travel_time_min=minutes,
                            cost_sim_sec=minutes * 60)
            self.inspect()
            totals.append(route(load_graph(self.base), 1, 2)["total_minutes"])
        self.assertEqual(totals, [2, 1])

    def test_one_way_self_loop_keeps_only_allowed_traversal(self):
        self.row.update(to_node=1)
        self.write("road_graph_edges.csv", [self.row])
        graph = load_graph(self.base)
        self.assertEqual(graph.number_of_edges(), 1)
        self.assertEqual(graph[1][1][1]["traversal"], "forward")
        # A positive-cost loop cannot improve the zero-length route to itself.
        self.assertEqual(route(graph, 1, 1)["total_minutes"], 0)

    def test_missing_nonfinite_and_nonpositive_speeds_rejected(self):
        for speed in ("", 0, -20, "nan", "inf"):
            with self.subTest(speed=speed):
                self.row["assumed_speed_kmh"] = speed
                with self.assertRaises(ValueError):
                    self.inspect()

    def test_travel_time_disagreeing_with_speed_rejected(self):
        self.row["travel_time_min"] = 20
        with self.assertRaisesRegex(ValueError, "disagree"):
            self.inspect()

    def test_invalid_length_or_time_rejected(self):
        for field in ("length_m", "travel_time_min"):
            for value in (0, -1, "nan", "inf"):
                with self.subTest(field=field, value=value):
                    original = self.row[field]
                    self.row[field] = value
                    with self.assertRaises(ValueError):
                        self.inspect()
                    self.row[field] = original


class DirectionOrientationTests(unittest.TestCase):
    def setUp(self):
        self.rules = VirtualDirectionRules.__new__(VirtualDirectionRules)
        self.rules.rules = {"R": {"scenario_direction": "forward"}}
        self.rules.geometry = {"R": {"type": "LineString",
                                      "coordinates": [(35, 32), (35.001, 32)]}}
        self.rules.transform = Transformer.from_crs(4326, 32636, always_xy=True)
        self.start = self.rules.transform.transform(35, 32)
        self.end = self.rules.transform.transform(35.001, 32)

    def test_flipped_geometry_swaps_forward_to_reverse(self):
        normal = self.rules.fields("R", self.start, self.end, 2)
        flipped = self.rules.fields("R", self.end, self.start, 2)
        self.assertEqual((normal["cost_sim_sec"], normal["reverse_cost_sim_sec"]), ("120", "-1"))
        self.assertEqual((flipped["cost_sim_sec"], flipped["reverse_cost_sim_sec"]), ("-1", "120"))

    def test_unknown_segment_orientation_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unverified segment orientation"):
            self.rules.fields("R", (0, 0), self.end, 2)

    def test_multipart_one_way_requires_explicit_orientation(self):
        self.rules.geometry["R"] = {"type": "MultiLineString",
                                     "coordinates": [[(35, 32), (35.001, 32)],
                                                     [(35.001, 32), (35.002, 32)]]}
        with self.assertRaisesRegex(ValueError, "explicit orientation"):
            self.rules.fields("R", self.start, self.end, 2)


class DeliveredNetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = ScenarioEngine(ROOT)
        cls.rows = read_csv(REVIEW / "road_graph_edges.csv")
        cls.rules = VirtualDirectionRules(ROOT)

    def test_every_segment_preserves_source_orientation_and_arc_costs(self):
        engine = self.engine
        expected = set()
        for row in self.rows:
            segment = int(row["segment_fid"])
            start, end = int(row["from_node"]), int(row["to_node"])
            geometry = engine.geometry[segment]
            rebuilt = self.rules.fields(row["road_id"], geometry.coords[0],
                                        geometry.coords[-1], float(row["travel_time_min"]))
            self.assertLess(math.dist(geometry.coords[0][:2], engine.nodes[start]), .01)
            self.assertLess(math.dist(geometry.coords[-1][:2], engine.nodes[end]), .01)
            self.assertEqual(row["direction_sim"], rebuilt["direction_sim"], segment)
            for a, b, field in ((start, end, "cost_sim_sec"),
                                (end, start, "reverse_cost_sim_sec")):
                seconds = float(row[field])
                self.assertAlmostEqual(seconds, float(rebuilt[field]), places=6)
                if seconds == -1:
                    if start == end:
                        # A loop has identical endpoint IDs in both directions.
                        forbidden = "forward" if field == "cost_sim_sec" else "reverse"
                        self.assertNotEqual(engine.graph[a][b][segment]["traversal"], forbidden)
                    else:
                        self.assertFalse(engine.graph.has_edge(a, b, segment))
                else:
                    expected.add((a, b, segment))
                    self.assertAlmostEqual(engine.graph[a][b][segment]["travel_time_min"],
                                           seconds / 60, places=9)
        self.assertEqual(set(engine.graph.edges(keys=True)), expected)

    def test_speeds_match_class_assumptions_and_cost_formula(self):
        assumptions = {r["road_class"]: float(r["virtual_assumed_speed_kmh"])
                       for r in read_csv(ROOT / "data/synthetic/Virtual_Road_Class_Speed_Assumptions.csv")}
        with sqlite3.connect((ROOT / "data/processed/road_network/West_Bank_Roads_Singleparts.gpkg").as_uri() + "?mode=ro", uri=True) as db:
            classes = dict(db.execute('SELECT fid, road_class FROM "West_Bank_Roads_Singleparts"'))
        for row in self.rows:
            segment = int(row["segment_fid"])
            speed = float(row["assumed_speed_kmh"])
            self.assertEqual(speed, assumptions[classes[segment]], segment)
            expected = float(row["length_m"]) * .06 / speed
            self.assertLessEqual(abs(float(row["travel_time_min"]) - expected), .001)
        _, summary = preparation.inspect_graph()
        self.assertEqual(summary["cost_disagreements_over_0_001_min"], 0)

    def test_all_missing_speed_segments_stay_excluded(self):
        excluded = read_csv(REVIEW / "roads_missing_speed.csv")
        excluded_ids = {int(r["segment_fid"]) for r in excluded}
        self.assertEqual(len(excluded_ids), 28)
        self.assertTrue(excluded_ids.isdisjoint(self.engine.edges))
        self.assertTrue(all(key not in excluded_ids for _, _, key in self.engine.graph.edges(keys=True)))
        self.assertTrue(all(not row["speed_kmh"] and not row["travel_time_min"] for row in excluded))

    def test_delivered_components_and_direction_counts(self):
        from collections import Counter
        graph = self.engine.graph
        self.assertEqual(graph.number_of_nodes(), 15685)
        self.assertEqual(len(self.engine.edges), 19887)
        self.assertEqual(graph.number_of_edges(), 38860)
        self.assertEqual(nx.number_weakly_connected_components(graph), 270)
        self.assertEqual(Counter(r["direction_sim"] for r in self.rows),
                         {"both": 19018, "forward": 415, "reverse": 454})

    def test_real_multi_centre_results_match_forward_search(self):
        engine = self.engine
        centres = set(engine.centres_by_node)
        # Sample every centre-bearing component and 16 distributed assessed origins.
        origins = {min(c) for c in nx.weakly_connected_components(engine.graph) if c & centres}
        assessed = sorted({p.node_id for p in engine.communities if p.snap_distance_m <= 500})
        origins.update(assessed[::max(1, len(assessed) // 16)])
        for weight, (distances, paths) in (
            ("travel_time_min", engine.nearest_times()),
            ("length_m", engine.nearest_distances()),
        ):
            for origin in sorted(origins):
                with self.subTest(origin=origin, weight=weight):
                    forward = nx.single_source_dijkstra_path_length(engine.graph, origin, weight=weight)
                    reachable = {node: forward[node] for node in centres if node in forward}
                    if not reachable:
                        self.assertNotIn(origin, distances)
                        continue
                    self.assertAlmostEqual(distances[origin], min(reachable.values()), places=8)
                    self.assertAlmostEqual(reachable[paths[origin][0]], min(reachable.values()), places=8)
                    physical_path = list(reversed(paths[origin]))
                    self.assertEqual(physical_path[0], origin)
                    self.assertTrue(all(engine.graph.has_edge(a, b)
                                        for a, b in zip(physical_path, physical_path[1:])))


if __name__ == "__main__":
    unittest.main()
