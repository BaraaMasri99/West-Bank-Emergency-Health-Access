"""SCRUM-20 parts 4/5, coverage boundaries, population and closure consistency."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import networkx as nx
from pyproj import Transformer
from shapely import wkb
from shapely.geometry import LineString, Point, shape

from emergency_health_access.network.build_scrum11_scenarios import example_route
from emergency_health_access.network.scrum11_engine import (
    Community, ScenarioEngine, coverage_band, population_value, read_csv,
)


ROOT = Path(__file__).resolve().parents[2]


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def fixture(segments=((7, 1, 2, 1200, -1),), centres=None):
    engine = ScenarioEngine.__new__(ScenarioEngine)
    engine.nodes = {1: (0, 0), 2: (100, 0), 3: (200, 0), 4: (300, 0)}
    engine.graph = nx.MultiDiGraph()
    engine.graph.add_nodes_from(engine.nodes)
    engine.edges = {}
    engine.geometry = {}
    engine.to_wgs84 = Transformer.from_crs(32636, 4326, always_xy=True)
    for segment, start, end, forward, reverse in segments:
        line = LineString([engine.nodes[start], engine.nodes[end]])
        engine.geometry[segment] = line
        data = dict(segment_fid=segment, road_id=f"R{segment}", length_m=line.length,
                    travel_time_min=max(forward, reverse) / 60,
                    cost_sim_sec=forward, reverse_cost_sim_sec=reverse)
        engine.edges[segment] = (start, end, data)
        for a, b, seconds, direction in ((start, end, forward, "forward"),
                                         (end, start, reverse, "reverse")):
            if seconds >= 0:
                engine.graph.add_edge(a, b, key=segment, **dict(data,
                                      minutes=seconds / 60, travel_time_min=seconds / 60,
                                      traversal=direction))
    engine.centres = {key: {"candidate_node_id": node} for key, node in (centres or {"C": 2}).items()}
    engine.centres_by_node = {}
    for key, data in engine.centres.items():
        engine.centres_by_node.setdefault(data["candidate_node_id"], []).append(key)
    for ids in engine.centres_by_node.values():
        ids.sort()
    engine.communities = [Community("P", "Fixture", "Fixture", 10, 0, 0, 1, 0)]
    engine.links = {"P": {"boundary_id": "B"}}
    engine.population = {"B": 100}
    return engine


class CoverageBoundaryTests(unittest.TestCase):
    def test_exact_threshold_and_values_immediately_above_and_below(self):
        engine = fixture()
        for threshold, band, next_band in ((10, "within_10_min", "within_20_min"),
                                            (20, "within_20_min", "within_30_min"),
                                            (30, "within_30_min", "over_30_min")):
            for offset in (-1e-8, 0, 1e-10, 1e-8):
                minutes = threshold + offset
                with self.subTest(threshold=threshold, offset=offset):
                    row = engine.community_results({1: minutes}, {1: [2, 1]})[0]
                    self.assertEqual(row["coverage_band"], band if offset <= 0 else next_band)
                    for t in (10, 20, 30):
                        self.assertEqual(row[f"within_{t}_min"], minutes <= t)

    def test_snap_cutoff_includes_500_metres_and_excludes_more(self):
        engine = fixture()
        for snap, expected in ((500, "within_10_min"), (500 + 1e-8, "unassessed_snap_too_far")):
            engine.communities = [Community("P", "Fixture", "Fixture", 10, 0, 0, 1, snap)]
            row = engine.community_results({1: 5}, {1: [2, 1]})[0]
            self.assertEqual(row["coverage_band"], expected)
            self.assertEqual(row["estimated_time_min"], 5 if snap == 500 else None)

    def test_unassessed_and_unreachable_are_separate(self):
        self.assertEqual(coverage_band(None, False), "unassessed_snap_too_far")
        self.assertEqual(coverage_band(None, True), "unreachable")
        self.assertEqual(coverage_band(100, False), "unassessed_snap_too_far")

    def test_forward_partial_segment_has_only_reachable_exit_end(self):
        part, = fixture().reachable_parts(7, 10, {2: 0})
        self.assertEqual(part[1].bounds, (50, 0, 100, 0))

    def test_reverse_partial_segment_has_only_reachable_start_end(self):
        part, = fixture(((7, 1, 2, -1, 1200),)).reachable_parts(7, 10, {1: 0})
        self.assertEqual(part[1].bounds, (0, 0, 50, 0))

    def test_two_partial_ends_and_overlap_merge_correctly(self):
        engine = fixture(((7, 1, 2, 1200, 1200),))
        parts = engine.reachable_parts(7, 10, {1: 5, 2: 5})
        self.assertEqual([p[1].bounds for p in parts], [(0, 0, 25, 0), (75, 0, 100, 0)])
        full, = engine.reachable_parts(7, 20, {1: 5, 2: 5})
        self.assertEqual(full[0], "full")
        self.assertEqual(full[1].length, 100)

    def test_unsupported_exit_and_zero_remaining_time_produce_no_line(self):
        engine = fixture()
        self.assertEqual(engine.reachable_parts(7, 10, {1: 0}), [])
        self.assertEqual(engine.reachable_parts(7, 10, {2: 10}), [])
        self.assertEqual(engine.reachable_parts(7, 10, {}), [])

    def test_reversed_geometry_is_oriented_against_nodes(self):
        engine = fixture()
        engine.geometry[7] = LineString([(100, 0), (0, 0)])
        part, = engine.reachable_parts(7, 10, {2: 0})
        self.assertEqual(part[1].bounds, (50, 0, 100, 0))

    def test_one_way_ring_does_not_gain_reverse_access(self):
        for forward, reverse in ((1200, -1), (-1, 1200)):
            engine = fixture(((7, 1, 1, forward, reverse),), {"C": 1})
            engine.geometry[7] = LineString([(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)])
            parts = engine.reachable_parts(7, 10, {1: 0})
            self.assertEqual(sum(p[1].length for p in parts), 200)
            self.assertEqual(parts[0][0], "to_node" if forward > 0 else "from_node")

    def test_closed_segment_omitted_and_invalid_threshold_rejected(self):
        engine = fixture()
        self.assertEqual(engine.service_area_features(10, {2: 0}, closed_segment=7), [])
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            engine.service_area_features(15, {2: 0})


class PopulationTests(unittest.TestCase):
    def test_population_null_zero_and_invalid_source_values(self):
        for value in (None, "", "NA", "-1", "unknown"):
            self.assertIsNone(population_value(value))
        self.assertEqual(population_value("0"), 0)
        self.assertEqual(population_value("125"), 125)

    def test_boundary_population_counted_once_when_any_linked_place_is_served(self):
        engine = fixture()
        row = engine.community_results({1: 5}, {1: [2, 1]})[0]
        duplicate = dict(row, place_id="P2", population_2017=90,
                         within_10_min=False, within_20_min=False, within_30_min=False,
                         coverage_band="unreachable")
        summary = engine.summary([row, duplicate])
        self.assertEqual(summary["known_population_2017_total"], 100)
        self.assertEqual(summary["within_10_min_known_population_2017"], 100)
        self.assertEqual(summary["within_10_min_communities"], 1)

    def test_missing_boundary_population_is_counted_and_not_replaced_with_point_population(self):
        engine = fixture()
        engine.population["B"] = None
        row = engine.community_results({1: 5}, {1: [2, 1]})[0]
        summary = engine.summary([row])
        self.assertEqual(summary["known_population_2017_total"], 0)
        self.assertEqual(summary["missing_population_linked_boundaries"], 1)
        self.assertEqual(summary["within_10_min_known_population_2017"], 0)


class ClosureFixtureTests(unittest.TestCase):
    def test_closure_removes_both_arcs_preserves_parallel_segment_and_baseline(self):
        engine = fixture(((7, 1, 2, 60, 60), (8, 1, 2, 120, 120)))
        before = set(engine.graph.edges(keys=True))
        closed = engine.closed_graph(7)
        self.assertEqual(set(closed.edges(keys=True)), {(1, 2, 8), (2, 1, 8)})
        self.assertEqual(set(engine.graph.edges(keys=True)), before)
        self.assertEqual(set(closed), set(engine.graph))

    def test_reverse_only_and_loop_closure_remove_only_selected_segment(self):
        for segment in ((7, 1, 2, -1, 60), (7, 1, 1, 60, -1)):
            engine = fixture((segment,))
            self.assertEqual(engine.closed_graph(7).number_of_edges(), 0)
            self.assertEqual(engine.graph.number_of_edges(), 1)

    def test_unknown_segment_is_explicit_error(self):
        with self.assertRaisesRegex(ValueError, "Unknown segment"):
            fixture().closed_graph(999)

    def test_missing_detour_reports_unreachable_without_fabricated_time(self):
        engine = fixture(((7, 1, 2, 60, -1),))
        closed = engine.closed_graph(7)
        before = engine.community_results(*engine.nearest_times())
        after = engine.community_results(*engine.nearest_times(closed))
        rows, effect = engine.compare(before, after)
        self.assertIsNone(rows[0]["closure_time_min"])
        self.assertIsNone(rows[0]["delta_time_min"])
        self.assertTrue(rows[0]["affected"])
        self.assertEqual(effect["new_unreachable_communities"], 1)
        self.assertEqual(effect["lost_coverage_communities"], {"10": 1, "20": 1, "30": 1})
        with self.assertRaisesRegex(ValueError, "No network route"):
            engine.route(1, 2, closed)
        with tempfile.TemporaryDirectory() as directory:
            engine.root = Path(directory)
            self.assertIsNone(example_route(engine, closed, rows))
            self.assertEqual(list(engine.root.iterdir()), [])

    def test_alternate_route_preserves_destination_and_totals(self):
        engine = fixture(((7, 1, 3, 60, -1), (8, 1, 2, 60, -1), (9, 2, 3, 60, -1)), {"C": 3})
        before = engine.route(1, 3)
        after = engine.route(1, 3, engine.closed_graph(7))
        self.assertEqual(before["nodes"], [1, 3])
        self.assertEqual(after["nodes"], [1, 2, 3])
        self.assertEqual(after["total_time_min"], 2)
        self.assertEqual(after["total_length_m"], sum(leg["length_m"] for leg in after["legs"]))
        self.assertNotIn(7, [leg["segment_fid"] for leg in after["legs"]])

    def test_nearest_centre_can_change_after_closure(self):
        engine = fixture(((7, 1, 2, 60, -1), (8, 1, 3, 120, -1)), {"A": 2, "B": 3})
        before = engine.community_results(*engine.nearest_times())
        after = engine.community_results(*engine.nearest_times(engine.closed_graph(7)))
        self.assertEqual((before[0]["nearest_centre_id"], after[0]["nearest_centre_id"]), ("A", "B"))
        self.assertEqual(engine.compare(before, after)[0][0]["delta_time_min"], 1)

    def test_finite_detour_crosses_only_the_affected_threshold(self):
        engine = fixture(((7, 1, 3, 540, -1), (8, 1, 2, 300, -1), (9, 2, 3, 360, -1)), {"C": 3})
        before = engine.community_results(*engine.nearest_times())
        after = engine.community_results(*engine.nearest_times(engine.closed_graph(7)))
        comparison, effect = engine.compare(before, after)
        self.assertEqual(comparison[0]["delta_time_min"], 2)
        self.assertEqual(effect["lost_coverage_communities"], {"10": 1, "20": 0, "30": 0})
        self.assertEqual(effect["communities_with_finite_detour"], 1)
        self.assertEqual(effect["new_unreachable_communities"], 0)

    def test_unrelated_closure_does_not_change_access(self):
        engine = fixture(((7, 1, 2, 60, -1), (8, 3, 4, 60, -1)))
        before = engine.community_results(*engine.nearest_times())
        after = engine.community_results(*engine.nearest_times(engine.closed_graph(8)))
        self.assertEqual(before, after)
        self.assertEqual(engine.compare(before, after)[1]["communities_with_increased_or_lost_access"], 0)

    def test_comparison_rejects_different_ids_and_lengths(self):
        engine = fixture()
        row = engine.community_results(*engine.nearest_times())[0]
        with self.assertRaisesRegex(ValueError, "order mismatch"):
            engine.compare([row], [dict(row, place_id="Other")])
        with self.assertRaises(ValueError):
            engine.compare([row], [])


class DeliveredCoverageClosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = ScenarioEngine(ROOT)
        cls.baseline_distances, paths = cls.engine.nearest_times()
        cls.baseline = cls.engine.community_results(cls.baseline_distances, paths)
        cls.summary = read_json("data/processed/scenario_4/closure_summary.json")
        cls.closed_segment = cls.summary["closure"]["segment_fid"]
        cls.closed_graph = cls.engine.closed_graph(cls.closed_segment)
        cls.closed_distances, paths = cls.engine.nearest_times(cls.closed_graph)
        cls.after = cls.engine.community_results(cls.closed_distances, paths)
        cls.comparison, cls.effect = cls.engine.compare(cls.baseline, cls.after)

    def assert_csv_matches(self, path, expected):
        saved = read_csv(ROOT / path)
        self.assertEqual(len(saved), len(expected))
        for saved_row, actual in zip(saved, expected, strict=True):
            self.assertEqual(saved_row, {k: "" if v is None else str(v) for k, v in actual.items()})

    def test_all_850_coverage_records_reproduce(self):
        self.assertEqual(len(self.baseline), 850)
        self.assert_csv_matches("data/processed/scenario_3/community_coverage.csv", self.baseline)
        self.assertEqual(self.engine.summary(self.baseline), read_json("data/processed/scenario_3/coverage_summary.json")["baseline"])

    def test_saved_coverage_and_comparison_points_match_all_rows(self):
        for path, rows in (("data/processed/scenario_3/community_coverage_points.geojson", self.baseline),
                            ("data/processed/scenario_4/closure_community_comparison.geojson", self.comparison)):
            features = read_json(path)["features"]
            self.assertEqual(len(features), len(rows))
            for feature, row in zip(features, rows, strict=True):
                self.assertEqual(feature["geometry"]["type"], "Point")
                self.assertEqual(feature["geometry"]["coordinates"], [row["longitude"], row["latitude"]])
                self.assertEqual(feature["properties"], {k: row[k] for k in feature["properties"]})

    def test_delivered_one_way_ring_has_only_legal_partial_coverage(self):
        segment = 7702
        node, _, data = self.engine.edges[segment]
        part, = self.engine.reachable_parts(segment, 30, self.baseline_distances)
        remaining = 30 - self.baseline_distances[node]
        fraction = remaining / (data["cost_sim_sec"] / 60)
        self.assertEqual(part[0], "to_node")
        self.assertAlmostEqual(part[1].length, self.engine.geometry[segment].length * fraction, places=6)
        self.assertLess(part[1].length, self.engine.geometry[segment].length)

    def test_stable_population_links_and_source_nulls(self):
        handoff = ROOT / "data/processed/population_handoff"
        crosswalk = read_csv(handoff / "community_boundary_crosswalk.csv")
        boundaries = read_csv(handoff / "boundary_population.csv")
        places = {p.place_id for p in self.engine.communities}
        self.assertEqual(len(crosswalk), len({r["place_id"] for r in crosswalk}))
        self.assertEqual(places, {r["place_id"] for r in crosswalk})
        self.assertEqual(len(boundaries), len({r["boundary_id"] for r in boundaries}))
        self.assertEqual(len(boundaries), 566)
        self.assertEqual(sum(r["population_2017"] == "" for r in boundaries), 13)
        self.assertTrue({r["boundary_id"] for r in crosswalk} <= set(self.engine.population))
        for r in crosswalk:
            self.assertEqual(self.engine.links[r["place_id"]]["boundary_id"], r["boundary_id"])
        with sqlite3.connect((handoff / "SCRUM4_Community_Population_Handoff.gpkg").as_uri() + "?mode=ro", uri=True) as db:
            geometries = {}
            for boundary, blob, population in db.execute('SELECT boundary_id, geom, population_2017 FROM boundary_population'):
                envelope_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
                geometries[boundary] = wkb.loads(bytes(blob)[8 + envelope_bytes:])
                self.assertEqual(population, self.engine.population[boundary])
        for p in self.engine.communities:
            boundary = self.engine.links[p.place_id]["boundary_id"]
            self.assertTrue(geometries[boundary].covers(Point(p.longitude, p.latitude)), p.place_id)

    def test_saved_population_totals_are_unique_boundary_sums(self):
        for rows, saved in ((self.baseline, self.summary["baseline"]),
                            (self.after, self.summary["after_closure"])):
            for t in (10, 20, 30):
                ids = {r["boundary_id"] for r in rows if r[f"within_{t}_min"]}
                total = sum(self.engine.population[k] for k in ids if self.engine.population[k] is not None)
                self.assertEqual(total, saved[f"within_{t}_min_known_population_2017"])
                self.assertEqual(sum(r[f"within_{t}_min"] for r in rows), saved[f"within_{t}_min_communities"])

    def test_ranked_gaps_and_unassessed_records_reproduce(self):
        gaps = [r for r in self.baseline if r["coverage_band"] in {"over_30_min", "unreachable"}]
        gaps.sort(key=lambda r: (r["population_2017"] is None, -(r["population_2017"] or 0), r["place_id"]))
        self.assert_csv_matches("data/processed/scenario_3/uncovered_communities_ranked.csv",
                                [dict(priority_rank=i, **r) for i, r in enumerate(gaps, 1)])
        self.assert_csv_matches("data/processed/scenario_3/community_snap_review.csv",
                                [r for r in self.baseline if r["coverage_band"] == "unassessed_snap_too_far"])

    def test_selected_closure_matches_source_mapping_and_removes_only_its_arcs(self):
        candidate, = [r for r in self.engine.closure_candidates()
                      if r["virtual_closure_id"] == self.summary["closure"]["virtual_closure_id"]]
        self.assertEqual(candidate, self.summary["closure"])
        before = set(self.engine.graph.edges(keys=True))
        after = set(self.closed_graph.edges(keys=True))
        self.assertEqual(before - after, {arc for arc in before if arc[2] == self.closed_segment})
        self.assertEqual(after - before, set())

    def test_all_850_comparisons_and_summaries_reproduce(self):
        self.assertEqual(len(self.comparison), 850)
        self.assert_csv_matches("data/processed/scenario_4/closure_community_comparison.csv", self.comparison)
        self.assertEqual(self.effect, self.summary["effect"])
        self.assertEqual(self.engine.summary(self.after), self.summary["after_closure"])
        self.assertEqual(self.engine.summary(self.baseline), self.summary["baseline"])

    def test_closure_cannot_improve_any_network_time_or_coverage(self):
        for node, minutes in self.closed_distances.items():
            self.assertIn(node, self.baseline_distances)
            self.assertGreaterEqual(minutes + 1e-9, self.baseline_distances[node])
        for before, after in zip(self.baseline, self.after, strict=True):
            for t in (10, 20, 30):
                self.assertFalse(after[f"within_{t}_min"] and not before[f"within_{t}_min"])

    def test_same_centre_example_geometry_distance_and_time(self):
        sample = self.summary["example_route_same_facility"]
        place, = [p for p in self.engine.communities if p.place_id == sample["place_id"]]
        end = int(self.engine.centres[sample["facility_id"]]["candidate_node_id"])
        routes = []
        for label, graph in (("baseline", self.engine.graph), ("detour", self.closed_graph)):
            result = self.engine.route(place.node_id, end, graph)
            routes.append(result)
            self.assertEqual(result["total_length_m"], sample[f"{label}_length_m"])
            self.assertEqual(result["total_time_min"], sample[f"{label}_time_min"])
            self.assertEqual(result["nodes"][0], place.node_id)
            self.assertEqual(result["nodes"][-1], end)
            feature, = read_json(sample[f"{label}_route_file"])["features"]
            self.assertTrue(shape(feature["geometry"]).equals_exact(shape(result["geometry"]), 1e-10))
            self.assertEqual(feature["properties"]["distance_m"], result["total_length_m"])
            self.assertEqual(feature["properties"]["estimated_time_min"], result["total_time_min"])
        self.assertIn(self.closed_segment, [leg["segment_fid"] for leg in routes[0]["legs"]])
        self.assertNotIn(self.closed_segment, [leg["segment_fid"] for leg in routes[1]["legs"]])
        self.assertEqual(round(routes[1]["total_time_min"] - routes[0]["total_time_min"], 4), sample["delta_time_min"])
        self.assertEqual(round(routes[1]["total_length_m"] - routes[0]["total_length_m"], 2), sample["delta_length_m"])

    def test_all_six_saved_service_area_layers_reproduce(self):
        for t in (10, 20, 30):
            for scenario, folder, prefix, distances, closed in (
                ("baseline", 3, "", self.baseline_distances, None),
                ("closure", 4, "closure_", self.closed_distances, self.closed_segment),
            ):
                with self.subTest(threshold=t, scenario=scenario):
                    saved = read_json(f"data/processed/scenario_{folder}/{prefix}service_area_{t}_min.geojson")["features"]
                    actual = self.engine.service_area_features(t, distances, closed_segment=closed)
                    self.assertEqual(len(saved), self.summary["service_area_line_feature_counts"][scenario][str(t)])
                    self.assertEqual(len(saved), len(actual))
                    for old, new in zip(saved, actual, strict=True):
                        self.assertEqual(old["properties"], new["properties"])
                        self.assertTrue(shape(old["geometry"]).equals_exact(shape(new["geometry"]), 1e-10))
                        self.assertTrue(shape(old["geometry"]).is_valid)
                        if closed is not None:
                            self.assertNotEqual(old["properties"]["segment_fid"], closed)


if __name__ == "__main__":
    unittest.main()
