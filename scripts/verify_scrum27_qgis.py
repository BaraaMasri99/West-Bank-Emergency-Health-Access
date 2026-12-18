"""Independent QGIS geometry/attribute checks of the frozen G2 reference layers.

Run with QGIS's Python, not the application's virtual environment. This does not
recompute network travel times, validate live road access or run an assistant.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem,
                       QgsCoordinateTransform, QgsGeometry, QgsProject, QgsVectorLayer)

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".scrum27-runs/qgis/reference.json")
    args = parser.parse_args()
    app = QgsApplication([], False)
    app.initQgis()
    inputs, checks = [], []
    layers = []

    def layer(relative):
        path = ROOT / relative
        value = QgsVectorLayer(str(path), path.stem, "ogr")
        if not value.isValid():
            raise ValueError(f"QGIS could not open {relative}")
        layers.append(value)
        inputs.append({"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                       "crs": value.crs().authid(), "features": value.featureCount()})
        checks.append({"name": relative + ":crs", "observed": value.crs().authid(),
                       "expected": "EPSG:4326", "passed": value.crs().authid() == "EPSG:4326"})
        return value

    def check(name, observed, expected, tolerance=None):
        passed = observed == expected if tolerance is None else abs(observed - expected) <= tolerance
        checks.append({"name": name, "observed": observed, "expected": expected,
                       "tolerance": tolerance, "passed": bool(passed)})

    def projected_geometry(value):
        geometries = []
        transform = QgsCoordinateTransform(value.crs(), QgsCoordinateReferenceSystem("EPSG:32636"), QgsProject.instance())
        for feature in value.getFeatures():
            geometry = QgsGeometry(feature.geometry())
            if geometry.isEmpty() or not geometry.isGeosValid() or geometry.transform(transform) != 0:
                raise ValueError("Invalid geometry or unsuccessful coordinate transform")
            geometries.append(geometry)
        return QgsGeometry.unaryUnion(geometries)

    try:
        coverage = layer("data/processed/scenario_3/community_coverage_points.geojson")
        rows = list(coverage.getFeatures())
        check("community_count", len(rows), 850)
        check("unique_place_ids", len({row["place_id"] for row in rows}), 850)
        check("valid_point_geometries", sum(not r.geometry().isEmpty() and r.geometry().isGeosValid() for r in rows), 850)
        bands = Counter(r["coverage_band"] for r in rows)
        check("unreachable", bands["unreachable"], 46)
        check("unassessed_snap_too_far", bands["unassessed_snap_too_far"], 161)
        for threshold, expected in ((10, 455), (20, 613), (30, 640)):
            count = sum(isinstance(r["estimated_time_min"], (int, float))
                        and r["estimated_time_min"] <= threshold for r in rows)
            check(f"within_{threshold}_minutes", count, expected)

        baseline = projected_geometry(layer("data/processed/scenario_4/baseline_example_route.geojson"))
        detour = projected_geometry(layer("data/processed/scenario_4/detour_example_route.geojson"))
        closed = projected_geometry(layer("data/processed/scenario_4/selected_closed_segment.geojson"))
        check("baseline_length_metres", baseline.length(), 5109.92, .02)
        check("detour_length_metres", detour.length(), 5309.55, .02)
        check("detour_extra_metres", detour.length() - baseline.length(), 199.63, .03)
        # A centimetre buffer absorbs coordinate serialization noise. Contact at
        # segment endpoints is allowed; following the closed line is not.
        buffer = closed.buffer(.01, 8)
        before_overlap = baseline.intersection(buffer).length()
        after_overlap = detour.intersection(buffer).length()
        check("baseline_uses_closed_segment", before_overlap > 1, True)
        check("detour_avoids_closed_segment", after_overlap < .1, True)
        report = {"schema_version": "1.0", "execution": "independent_qgis_saved_layer_checks",
                  "finished_at_utc": datetime.now(timezone.utc).isoformat(), "qgis_version": Qgis.QGIS_VERSION,
                  "measurement_crs": "EPSG:32636", "distance_unit": "metres", "inputs": inputs,
                  "checks": checks, "closed_buffer_overlap_metres": {"baseline": before_overlap, "detour": after_overlap},
                  "passed": all(c["passed"] for c in checks),
                  "limitations": ["Coverage counts audit saved estimated-time attributes; shortest paths and speeds are not independently recomputed.",
                                  "Saved synthetic closure only; not observed road access.",
                                  "No PCBS source approval, hosted assistant, map/table UI or LLM behavior is verified."]}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"passed": report["passed"], "checks": len(checks), "output": str(args.output)}, indent=2))
        return 0 if report["passed"] else 1
    finally:
        # Destroy providers while QGIS is still alive.
        layers.clear()
        # Process shutdown releases the remaining local feature/layer references.


if __name__ == "__main__":
    raise SystemExit(main())
