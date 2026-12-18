"""Verify main's production GIS consumers against the retained G2 network engine.

Pinned upstream files remain historical fixture evidence; imports use src only.
"""
import hashlib
import json
from pathlib import Path
import unittest

import networkx as nx

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = Path(__file__).with_name("upstream")

from emergency_health_access.gis import candidate_ranking, routing, scenario_requests
from emergency_health_access.network import route_demo
from emergency_health_access.network.scrum11_engine import ScenarioEngine, read_csv


class ConsumerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = ScenarioEngine(ROOT)
        cls.service = routing.RoutingService(ROOT)
        cls.times, cls.paths = cls.engine.nearest_times()
        cls.origin = cls.service.resolve_place("Nablus")
        cls.nearest = cls.service.nearest_facility(cls.origin)
        cls.ranked = candidate_ranking.rank_candidates(ROOT, limit=100)

    def test_pinned_upstream_source_bytes_are_authentic(self):
        provenance = json.loads((UPSTREAM / "PROVENANCE.json").read_text(encoding="utf-8"))
        for row in provenance["files"]:
            content = (ROOT / row["path"]).read_text(encoding="utf-8").encode("utf-8")
            blob = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
            self.assertEqual(blob, row["git_blob"], row["path"])
        geometry = (UPSTREAM / "road_graph_geometry.json.gz").read_bytes()
        self.assertEqual(hashlib.sha256(geometry).hexdigest(), provenance["geometry"]["sha256"])

    def test_upstream_and_local_graph_blobs_match(self):
        provenance = json.loads((UPSTREAM / "PROVENANCE.json").read_text(encoding="utf-8"))
        for kind in ("edges", "nodes"):
            path = f"data/processed/road_network/review/road_graph_{kind}.csv"
            # Git's text normalization, without depending on the test runner's
            # inherited GIT_CONFIG_* environment or an installed Git binary.
            content = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
            blob = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
            self.assertEqual(blob, provenance["graph_blobs"][kind])

    def test_scenario1_uses_the_shared_directed_loader(self):
        for module in (routing, candidate_ranking, scenario_requests):
            self.assertEqual(Path(module.__file__).resolve().parent, ROOT / "src/emergency_health_access/gis")
        self.assertIs(routing.load_graph, route_demo.load_graph)
        self.assertIs(routing.route, route_demo.route)
        self.assertTrue(self.service.graph.is_directed())
        self.assertEqual(set(self.service.graph.edges(keys=True)), set(self.engine.graph.edges(keys=True)))
        for a, b, key, edge in self.service.graph.edges(keys=True, data=True):
            self.assertEqual(edge["minutes"], self.engine.graph[a][b][key]["travel_time_min"])

    def test_scenario1_facility_snaps_agree_with_coverage_centres(self):
        self.assertEqual(set(self.service.facility_snaps), set(self.engine.centres))
        for key, row in self.engine.centres.items():
            self.assertEqual(self.service.facility_snaps[key]["node_id"], int(row["candidate_node_id"]))

    def test_scenario1_nearest_route_matches_coverage_time(self):
        node, _ = self.engine.snap_wgs84(self.origin["longitude"], self.origin["latitude"])
        self.assertAlmostEqual(self.nearest["total_minutes"], self.times[node], places=4)
        destination = self.nearest["facility"]["facility_id"]
        end = int(self.engine.centres[destination]["candidate_node_id"])
        result = self.engine.route(node, end)
        self.assertEqual(self.nearest["total_minutes"], result["total_time_min"])
        self.assertEqual(self.nearest["total_length_m"], result["total_length_m"])

    def test_scenario1_geometry_preserves_legal_arc_order(self):
        result = self.nearest
        self.assertEqual(len(result["legs"]), len(result["geometry"]["coordinates"]))
        for leg, line in zip(result["legs"], result["geometry"]["coordinates"], strict=True):
            self.assertTrue(self.engine.graph.has_edge(leg["from_node"], leg["to_node"], leg["segment_fid"]))
            expected = self.engine.to_wgs84.transform(*self.engine.nodes[leg["from_node"]])
            self.assertAlmostEqual(line[0][0], expected[0], places=5)
            self.assertAlmostEqual(line[0][1], expected[1], places=5)

    def test_scenario1_alternate_is_distinct_to_same_facility(self):
        alternate = self.service.calculate_alternative_route(self.origin, self.nearest["facility"]["facility_id"])
        self.assertEqual(alternate["facility"]["facility_id"], self.nearest["facility"]["facility_id"])
        self.assertNotEqual(alternate["legs"], self.nearest["legs"])
        self.assertGreaterEqual(alternate["total_minutes"], self.nearest["total_minutes"])
        self.assertEqual(alternate["time_unit"], "minutes")

    def test_scenario1_bilingual_dispatch_calls_real_backend(self):
        for query in ("Nearest emergency facility from Nablus", "أقرب مستشفى من نابلس"):
            result = scenario_requests.dispatch(self.service, query)
            self.assertEqual(result["scenario_id"], "nearest_facility")
            self.assertEqual(result["status"], "complete")
            self.assertEqual(result["route"]["network_crs"], "EPSG:32636")

    def test_scenario5_reads_current_coverage_and_excludes_unassessed(self):
        coverage = candidate_ranking.load_coverage(str(ROOT))
        self.assertEqual(coverage["source"]["origin"], "merged")
        self.assertEqual(coverage["source"]["metadata"]["review_date"], "2026-12-14")
        expected = read_csv(ROOT / "data/processed/scenario_3/community_coverage.csv")
        self.assertEqual({r["place_id"] for r in coverage["communities"]}, {r["place_id"] for r in expected})
        self.assertEqual(self.ranked["communities"]["assessed"], 689)
        self.assertEqual(self.ranked["communities"]["unassessed"], 161)

    def test_scenario5_candidate_times_match_local_engine_direction(self):
        for candidate in self.ranked["ranked"][:5]:
            node = candidate["road_connection"]["snap_node_id"]
            expected = nx.single_source_dijkstra_path_length(self.engine.graph.reverse(copy=False), node,
                        cutoff=candidate_ranking.SEARCH_CUTOFF_MIN, weight="travel_time_min")
            self.assertEqual(candidate_ranking._times_to_node(str(ROOT), node), expected)

    def test_scenario5_benefits_use_current_point_values_without_unassessed_places(self):
        coverage = candidate_ranking.load_coverage(str(ROOT))["communities"]
        assessed = [r for r in coverage if r["coverage_band"] != "unassessed_snap_too_far"]
        for candidate in self.ranked["ranked"]:
            times = candidate_ranking._times_to_node(str(ROOT), candidate["road_connection"]["snap_node_id"])
            added = [r for r in assessed if r["node_id"] in times and times[r["node_id"]] <= 30
                     and (r["baseline_min"] is None or r["baseline_min"] > 30)]
            self.assertEqual(candidate["benefits"]["newly_covered_place_ids"], [r["place_id"] for r in added])
            self.assertEqual(candidate["benefits"]["additional_population_covered"],
                             sum(r["population_2017"] or 0 for r in added))

    def test_scenario5_keeps_indicative_labels_and_units(self):
        result = self.ranked
        self.assertEqual(result["recommendation_status"], "indicative")
        self.assertEqual(result["access_direction"], "community_to_candidate")
        self.assertEqual(result["units"]["time"], "minutes")
        self.assertEqual(result["network_crs"], "EPSG:32636")
        self.assertEqual(result["weights"]["risk_benefit"], 0)
        self.assertAlmostEqual(sum(result["weights"].values()), 1)
        self.assertTrue(result["warnings"])
        self.assertEqual(len(result["layer"]["features"]), result["ranked_total"] + len(result["excluded"]))


if __name__ == "__main__":
    unittest.main()
