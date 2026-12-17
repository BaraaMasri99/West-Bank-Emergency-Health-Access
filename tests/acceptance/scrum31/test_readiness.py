"""Readiness checks reject misleading geometry and population joins, read-only."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from emergency_health_access.verification.scrum31 import (
    ROOT, audit, geometry_audit, identifier_audit, numeric, population_audit, safe_path,
)


def layer(geometry, key="A"):
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"id": key}, "geometry": geometry}]}


def population_fixture():
    places = [{"place_id": "P1", "population_2017": "10", "crs": "EPSG:4326"},
              {"place_id": "P2", "population_2017": "NA", "crs": "EPSG:4326"}]
    points = [{"place_id": "P1", "point_population_2017": "10", "reference_year": "2017", "crs": "EPSG:4326"},
              {"place_id": "P2", "point_population_2017": "", "reference_year": "2017", "crs": "EPSG:4326"}]
    links = [{"place_id": "P1", "boundary_id": "B1", "source_id_match_status": "exact_source_id",
              "population_comparison": "different_numeric_values", "source_place_id": "1", "source_boundary_id": "1", "exact_id_boundary_id": "B1"},
             {"place_id": "P2", "boundary_id": "B1", "source_id_match_status": "no_exact_source_id", "population_comparison": "not_same_id_comparison"}]
    boundaries = [{"boundary_id": "B1", "population_2017": "100", "linked_place_count": "2", "reference_year": "2017"},
                  {"boundary_id": "B2", "population_2017": "", "linked_place_count": "0", "reference_year": "2017"}]
    coverage = [{"place_id": r["place_id"], "boundary_id": "B1", "population_2017": r["population_2017"],
                 "within_10_min": str(i == 0), "within_20_min": "True", "within_30_min": "True"} for i, r in enumerate(places)]
    summary = {"known_population_2017_total": 100, "linked_boundaries": 1,
               **{f"within_{t}_min_communities": n for t, n in ((10, 1), (20, 2), (30, 2))},
               **{f"within_{t}_min_known_population_2017": 100 for t in (10, 20, 30)}}
    return [places, points, links, boundaries, coverage, summary]


class GeometryTests(unittest.TestCase):
    def test_self_intersection_is_reported_without_repair(self):
        document = layer({"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]})
        before = json.dumps(document, sort_keys=True)
        result = geometry_audit(document, "id")
        self.assertEqual(result["invalid_geometries"], 1)
        self.assertFalse(result["repairs_applied"])
        self.assertEqual(before, json.dumps(document, sort_keys=True))

    def test_projected_coordinates_cannot_pass_as_degrees(self):
        result = geometry_audit(layer({"type": "Point", "coordinates": [500000, 3500000]}), "id")
        self.assertEqual(result["coordinate_errors"], 1)

    def test_altitude_is_recorded_without_treating_it_as_a_metric_xy(self):
        result = geometry_audit(layer({"type": "Point", "coordinates": [35.2, 31.9, 600]}), "id")
        self.assertEqual(result["features_with_z"], 1)
        self.assertEqual(result["coordinate_errors"], 0)
        self.assertEqual(result["bounds_lonlat"], [35.2, 31.9, 35.2, 31.9])

    def test_nonfinite_and_boolean_coordinates_are_not_numeric_observations(self):
        for xy in ([float("nan"), 31], [True, 31], [35, 31, float("inf")]):
            self.assertEqual(geometry_audit(layer({"type": "Point", "coordinates": xy}), "id")["coordinate_errors"], 1)

    def test_null_empty_and_unreadable_geometry_are_visible(self):
        self.assertEqual(geometry_audit(layer(None), "id")["null_geometries"], 1)
        self.assertEqual(geometry_audit(layer({"type": "Polygon", "coordinates": []}), "id")["empty_geometries"], 1)
        self.assertEqual(geometry_audit(layer({"type": "Unknown", "coordinates": []}), "id")["invalid_geometries"], 1)

    def test_duplicate_or_missing_ids_are_not_hidden_by_dictionary_conversion(self):
        result = identifier_audit([{"id": "A"}, {"id": "A"}, {"id": None}], "id")
        self.assertEqual(result["duplicate_ids"], {"A": 2})
        self.assertEqual(result["missing_ids"], 1)

    def test_external_source_path_is_not_read(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(ValueError):
                safe_path(root, "../outside.json")


class PopulationTests(unittest.TestCase):
    def test_two_points_do_not_count_boundary_population_twice(self):
        result = population_audit(*population_fixture())
        self.assertTrue(result["invariants_passed"])
        self.assertEqual(result["known_population_distinct_linked_boundaries"], 100)
        self.assertEqual(result["coverage_reconciliation"]["20"]["known_boundary_population_2017"], 100)
        self.assertEqual(result["missing_point_populations"], 1)
        self.assertEqual(result["missing_boundary_populations"], 1)

    def test_inflated_population_summary_fails(self):
        data = population_fixture()
        data[-1]["within_20_min_known_population_2017"] = 200
        self.assertFalse(population_audit(*data)["invariants_passed"])

    def test_unknown_population_cannot_be_overwritten_with_boundary_total(self):
        data = population_fixture()
        data[1][1]["point_population_2017"] = "100"
        self.assertFalse(population_audit(*data)["invariants_passed"])
        self.assertIsNone(numeric("NA"))
        self.assertIsNone(numeric(False))
        self.assertEqual(numeric("0"), 0)

    def test_missing_crosswalk_target_fails(self):
        data = population_fixture()
        data[2][0]["boundary_id"] = "NOT_AVAILABLE"
        self.assertFalse(population_audit(*data)["invariants_passed"])

    def test_fabricated_official_equivalence_fails(self):
        data = population_fixture()
        data[2][0]["source_boundary_id"] = "OTHER"
        self.assertFalse(population_audit(*data)["invariants_passed"])

    def test_incompatible_population_year_fails(self):
        data = population_fixture()
        data[3][0]["reference_year"] = "2026"
        self.assertFalse(population_audit(*data)["invariants_passed"])

    def test_coverage_cannot_silently_change_the_crosswalk(self):
        data = population_fixture()
        data[4][1]["boundary_id"] = "B2"
        self.assertFalse(population_audit(*data)["invariants_passed"])


class PackagedReadinessTests(unittest.TestCase):
    def test_actual_inputs_are_audited_without_approving_scope(self):
        result = audit(ROOT)
        self.assertTrue(result["invariants_passed"])
        self.assertFalse(result["scope_gate"]["ready_for_done"])
        self.assertEqual(result["scope_gate"]["approved_new_requirements"], [])
        self.assertEqual(result["population"]["place_points"], 850)
        self.assertEqual(result["derived_handoff"]["boundary_count"], 566)
        self.assertEqual(result["derived_handoff"]["points_not_covered_by_linked_boundary"], [])
        self.assertEqual(len(result["layers"]), 11)
        for record in result["layers"]:
            self.assertFalse(record["scope_approved_for_new_analysis"])


if __name__ == "__main__":
    unittest.main()
