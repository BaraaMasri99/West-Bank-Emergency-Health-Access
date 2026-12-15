"""Scenario 3 source-contract and shared-map integration checks."""

from collections import Counter
import csv
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from streamlit.testing.v1 import AppTest

from emergency_health_access.gis.coverage import (
    COVERAGE_COLORS, COVERED, OUTSIDE, UNASSESSED, UNREACHABLE, coverage_view, load_coverage,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/processed/scenario_3"
COUNTS = {10: (455, 188), 20: (613, 30), 30: (640, 3)}


class CoverageDataTests(unittest.TestCase):
    def test_reviewed_baseline_counts_and_stable_community_ids(self):
        coverage = load_coverage(ROOT)
        self.assertEqual(coverage["metadata"]["output_geometry_crs"], "EPSG:4326")
        self.assertEqual(coverage["metadata"]["review_date"], "2026-12-14")
        by_limit = {}
        for limit, (covered, outside) in COUNTS.items():
            with self.subTest(limit=limit):
                rows = coverage_view(coverage, limit)
                statuses = Counter(row["Coverage"] for row in rows)
                self.assertEqual(statuses, {
                    COVERED: covered, OUTSIDE: outside, UNREACHABLE: 46, UNASSESSED: 161,
                })
                self.assertEqual(len({row["Community ID"] for row in rows}), 850)
                self.assertTrue(all(row["Estimated minutes"] is None for row in rows
                                    if row["Coverage"] in {UNASSESSED, UNREACHABLE}))
                by_limit[limit] = {row["Community ID"] for row in rows if row["Coverage"] == COVERED}
        self.assertLess(by_limit[10], by_limit[20])
        self.assertLess(by_limit[20], by_limit[30])
        with self.assertRaisesRegex(ValueError, "10, 20 or 30"):
            coverage_view(coverage, 15)

    def test_threshold_flags_win_when_display_rounding_hides_the_difference(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "data/processed/scenario_3"
            folder.mkdir(parents=True)
            summary = json.loads((SOURCE / "coverage_summary.json").read_text(encoding="utf-8"))
            with (SOURCE / "community_coverage.csv").open(encoding="utf-8-sig", newline="") as handle:
                example = next(csv.DictReader(handle))
            rows = []
            for index, limit in enumerate(COUNTS):
                for included in (True, False):
                    start = index if included else index + 1
                    flags = {f"within_{value}_min": str(i >= start) for i, value in enumerate(COUNTS)}
                    band = f"within_{tuple(COUNTS)[start]}_min" if start < len(COUNTS) else "over_30_min"
                    rows.append({
                        **example, **flags, "place_id": f"{limit}-{included}",
                        "estimated_time_min": str(limit), "coverage_band": band,
                        "snap_distance_m": "42.0", "nearest_centre_id": "centre",
                    })
            baseline = summary["baseline"]
            baseline["communities_total"] = len(rows)
            baseline["coverage_bands"] = dict(Counter(row["coverage_band"] for row in rows))
            for limit in COUNTS:
                baseline[f"within_{limit}_min_communities"] = sum(row[f"within_{limit}_min"] == "True"
                                                                 for row in rows)
            (folder / "coverage_summary.json").write_text(json.dumps(summary), encoding="utf-8")
            with (folder / "community_coverage.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            coverage = load_coverage(root)
            for limit in COUNTS:
                by_id = {row["Community ID"]: row["Coverage"] for row in coverage_view(coverage, limit)}
                self.assertEqual(by_id[f"{limit}-True"], COVERED)
                self.assertEqual(by_id[f"{limit}-False"], OUTSIDE)

    def test_missing_and_inconsistent_handoff_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "data/processed/scenario_3"
            shutil.copytree(SOURCE, folder)
            path = folder / "coverage_summary.json"
            summary = json.loads(path.read_text(encoding="utf-8"))
            summary["baseline"]["within_20_min_communities"] += 1
            path.write_text(json.dumps(summary), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "counts disagree at 20 minutes"):
                load_coverage(root)
            summary["metadata"]["output_geometry_crs"] = "EPSG:32636"
            path.write_text(json.dumps(summary), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "WGS84"):
                load_coverage(root)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                load_coverage(root)


class CoverageAppTests(unittest.TestCase):
    def test_unavailable_coverage_reports_an_error_and_keeps_the_shared_map(self):
        script = (
            "from pathlib import Path\n"
            "from unittest.mock import patch\n"
            "from emergency_health_access.ui.shell import render\n"
            "with patch('emergency_health_access.ui.pages.gis_assistant.load_coverage', "
            "side_effect=FileNotFoundError('missing snapshot')):\n"
            f"    render(Path({str(ROOT)!r}))\n"
        )
        app = AppTest.from_string(script, default_timeout=30).run()
        app.sidebar.radio[0].set_value("GIS").run()
        next(button for button in app.button if button.label == "Show coverage gaps").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Coverage data unavailable" in error.value for error in app.error))
        self.assertFalse(app.dataframe)
        self.assertTrue(app.get("deck_gl_json_chart"))

    def test_threshold_changes_update_markers_table_metrics_and_evidence(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        app.sidebar.radio[0].set_value("GIS").run()
        next(button for button in app.button if button.label == "Show coverage gaps").click().run()
        self.assertFalse(app.exception)
        for limit, (covered, outside) in COUNTS.items():
            with self.subTest(limit=limit):
                app.radio(key="gis_coverage_threshold").set_value(limit).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                self.assertEqual(app.session_state.gis_result["scenario_id"], "coverage")
                self.assertEqual({metric.label: int(metric.value) for metric in app.metric}, {
                    COVERED: covered, OUTSIDE: outside, UNREACHABLE: 46, UNASSESSED: 161,
                })
                deck = json.loads(app.get("deck_gl_json_chart")[0].proto.json)
                layer = next(layer for layer in deck["layers"] if layer["id"] == "gis-coverage-community")
                markers = {point["place_id"]: point for point in layer["data"]}
                table = app.dataframe[0].value.set_index("Community ID")
                self.assertEqual(len(markers), 850)
                self.assertEqual(set(markers), set(table.index))
                for community_id, point in markers.items():
                    row = table.loc[community_id]
                    self.assertEqual(point["status"], row["Coverage"])
                    self.assertEqual(point["color"], COVERAGE_COLORS[row["Coverage"]])
                    self.assertEqual(point["position"], [row["Longitude"], row["Latitude"]])
        self.assertTrue(any("Facility availability is unknown" in item.value for item in app.warning))
        self.assertTrue(any("2026-12-14" in item.value for item in app.caption))
        self.assertTrue(any(item.label == "Retrieved evidence" for item in app.expander))
        app.text_input[0].set_value("تغطية الطوارئ")
        next(button for button in app.button if button.label == "Run GIS request").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state.gis_result["scenario_id"], "coverage")
