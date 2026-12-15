"""Scenario 5: coverage-gap inputs, network benefits, planning screens and ranking."""
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from emergency_health_access.gis import candidate_ranking as cr
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.gis.geometry import PolygonIndex, haversine_m

ROOT = Path(__file__).resolve().parents[2]


class GeometryTests(unittest.TestCase):
    def test_point_in_polygon_respects_holes_and_multipolygons(self):
        square = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
        hole = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
        index = PolygonIndex([
            {"geometry": {"type": "Polygon", "coordinates": [square, hole]}, "properties": {"id": "a"}},
            {"geometry": {"type": "MultiPolygon", "coordinates": [[[[20, 20], [21, 20], [21, 21], [20, 20]]]]},
             "properties": {"id": "b"}},
        ])
        self.assertEqual(index.containing(1, 1), [{"id": "a"}])
        self.assertEqual(index.containing(5, 5), [])
        self.assertEqual(index.containing(20.9, 20.1), [{"id": "b"}])
        self.assertEqual(index.containing(50, 50), [])

    def test_haversine_is_in_metres(self):
        self.assertAlmostEqual(haversine_m(35.0, 31.0, 35.0, 32.0), 111_195, delta=50)


class RankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = cr.rank_candidates(ROOT, limit=100)
        cls.coverage = cr.load_coverage(str(ROOT))

    def test_ranking_is_ordered_indicative_and_explained(self):
        ranked = self.result["ranked"]
        self.assertEqual(self.result["recommendation_status"], "indicative")
        self.assertEqual([c["rank"] for c in ranked], list(range(1, len(ranked) + 1)))
        self.assertEqual([c["score"] for c in ranked], sorted((c["score"] for c in ranked), reverse=True))
        for candidate in ranked:
            self.assertEqual(candidate["recommendation_status"], "indicative")
            self.assertEqual(candidate["road_connection"]["status"], "connected")
            self.assertNotEqual(candidate["planning"]["status"], "excluded")
            self.assertAlmostEqual(sum(candidate["score_components"].values()), candidate["score"], places=3)
            self.assertTrue(candidate["explanation"])
        self.assertEqual(len(ranked) + len(self.result["excluded"]), 50)
        self.assertTrue(any("not legally approved" in w for w in self.result["warnings"]))
        self.assertEqual(self.result["travel_time_type"], "estimated_modelled_not_live")

    def test_without_risk_the_risk_weight_is_zero_and_weights_are_rescaled(self):
        weights = self.result["weights"]
        self.assertEqual(weights["risk_benefit"], 0.0)
        self.assertAlmostEqual(sum(weights.values()), 1.0, places=3)
        self.assertTrue(any("risk-benefit weight was set to 0" in w for w in self.result["warnings"]))

    def test_exclusions_carry_reasons(self):
        for candidate in self.result["excluded"]:
            self.assertTrue(candidate["exclusion_reasons"])
            if candidate["road_connection"]["status"] == "not_connected":
                self.assertGreater(candidate["road_connection"]["snap_distance_m"], cr.SNAP_LIMIT_M)

    def test_coverage_source_and_unassessed_communities_are_reported(self):
        source = self.result["coverage_source"]
        self.assertEqual(source["task"], "SCRUM-11")
        self.assertIn(source["origin"], {"merged", "snapshot"})
        unassessed = sum(c["coverage_band"] == "unassessed_snap_too_far" for c in self.coverage["communities"])
        self.assertEqual(self.result["communities"]["unassessed"], unassessed)

    def test_benefits_match_an_independent_recount(self):
        top = self.result["ranked"][0]
        times = cr._times_to_node(str(ROOT), top["road_connection"]["snap_node_id"])
        newly, population = 0, 0
        for community in self.coverage["communities"]:
            if community["coverage_band"] == "unassessed_snap_too_far" or community["node_id"] is None:
                continue
            t = times.get(community["node_id"])
            base = community["baseline_min"]
            if t is not None and t <= 30 and (base is None or base > 30):
                newly += 1
                population += community["population_2017"] or 0
        self.assertEqual(top["benefits"]["newly_covered_communities"], newly)
        self.assertEqual(top["benefits"]["additional_population_covered"], population)

    def test_supplied_community_risk_enters_the_score(self):
        target = next(c for c in self.result["ranked"] if c["benefits"]["newly_covered_place_ids"])
        place_id = target["benefits"]["newly_covered_place_ids"][0]
        result = cr.rank_candidates(ROOT, limit=100, community_risk={place_id: 0.8})
        self.assertGreater(result["weights"]["risk_benefit"], 0)
        again = next(c for c in result["ranked"] if c["candidate_id"] == target["candidate_id"])
        population = next(c["population_2017"] for c in self.coverage["communities"] if c["place_id"] == place_id)
        self.assertAlmostEqual(again["benefits"]["risk_weighted_population_covered"], round(0.8 * (population or 0), 2))
        self.assertEqual(result["communities"]["with_risk_value"], 1)

    def test_layer_marks_ranked_and_excluded_candidates(self):
        statuses = {f["properties"]["status"] for f in self.result["layer"]["features"]}
        self.assertLessEqual(statuses, {"ranked_indicative", "excluded"})
        self.assertEqual(self.result["crs"], "EPSG:4326")


class PlanningAndInputTests(unittest.TestCase):
    def test_area_a_point_is_suitable_and_area_c_point_needs_caution(self):
        rows = {row["candidate_id"]: row for row in cr.default_candidates(ROOT)}
        area_a = cr.planning_check(ROOT, rows["VCZ_020"]["longitude"], rows["VCZ_020"]["latitude"])
        self.assertEqual(area_a["oslo_classification"], ["Area A"])
        self.assertEqual(area_a["status"], "suitable")
        area_c = cr.planning_check(ROOT, rows["VCZ_015"]["longitude"], rows["VCZ_015"]["latitude"])
        self.assertEqual(area_c["oslo_classification"], ["Area C"])
        self.assertEqual(area_c["status"], "caution")

    def test_point_far_from_roads_is_excluded_as_not_connected(self):
        known = {row["candidate_id"]: row for row in cr.default_candidates(ROOT)}["VCZ_020"]
        result = cr.rank_candidates(ROOT, candidates=[
            {"candidate_id": "dead-sea", "longitude": 35.50, "latitude": 31.50},
            {"candidate_id": "as-samu", "longitude": known["longitude"], "latitude": known["latitude"]},
        ])
        self.assertEqual([c["candidate_id"] for c in result["ranked"]], ["as-samu"])
        excluded = {c["candidate_id"]: c for c in result["excluded"]}
        self.assertEqual(excluded["dead-sea"]["road_connection"]["status"], "not_connected")

    def test_invalid_inputs_raise_coded_errors(self):
        cases = [
            ({"threshold_min": 25}, "INVALID_THRESHOLD"),
            ({"limit": 0}, "INVALID_LIMIT"),
            ({"weights": {"planning": -1}}, "INVALID_WEIGHTS"),
            ({"weights": {"cost": 1}}, "INVALID_WEIGHTS"),
            ({"candidates": [{"candidate_id": "x", "longitude": 200, "latitude": 31}]}, "INVALID_COORDINATE"),
            ({"candidates": [{"longitude": 35, "latitude": 31}]}, "INVALID_CANDIDATE"),
            ({"community_risk": {"WB_PLACE_PRCS_0_0EA3380D26": 1.5}}, "INVALID_RISK"),
        ]
        for kwargs, code in cases:
            with self.subTest(code=code, kwargs=kwargs):
                with self.assertRaises(ScenarioError) as caught:
                    cr.rank_candidates(ROOT, **kwargs)
                self.assertEqual(caught.exception.code, code)

    def test_merged_scrum11_output_is_preferred_over_the_snapshot(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / cr.COVERAGE_MERGED
            target.mkdir(parents=True)
            shutil.copy(ROOT / cr.COVERAGE_SNAPSHOT / "community_coverage.csv", target)
            loaded = cr.load_coverage(tmp)
        self.assertEqual(loaded["source"]["origin"], "merged")
        self.assertEqual(len(loaded["communities"]), 850)

    def test_snapshot_provenance_is_recorded(self):
        provenance = cr.load_coverage(str(ROOT))["source"]["provenance"]
        if provenance is not None:
            self.assertEqual(provenance["task"], "SCRUM-11")
            self.assertIn("community_coverage.csv", provenance["files_sha256"])

    def test_missing_coverage_is_a_coded_error(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ScenarioError) as caught:
                cr.load_coverage(tmp)
        self.assertEqual(caught.exception.code, "COVERAGE_UNAVAILABLE")

    def test_scenario2_aggregate_converts_to_community_risk(self):
        aggregate = {"aggregation_level": "community", "rows": [
            {"group_id": "A", "suppressed": False, "share_predicted_access_difficulty": 0.7,
             "mean_probability_access_difficulty": None},
            {"group_id": "B", "suppressed": True, "share_predicted_access_difficulty": None,
             "mean_probability_access_difficulty": None},
        ]}
        self.assertEqual(cr.community_risk_from_aggregate(aggregate), {"A": 0.7})


if __name__ == "__main__":
    unittest.main()
