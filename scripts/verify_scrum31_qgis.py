"""Independent, read-only QGIS references for SCRUM-31 preparation.

Run with QGIS's Python after the Python readiness auditor. This compares
existing inputs, not new planning tools or approved pilot analyses.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem,
                       QgsCoordinateTransform, QgsGeometry, QgsProject, QgsVectorLayer)

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=ROOT / "docs/scrum-31/evidence/readiness.json")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/scrum-31/evidence/qgis-reference.json")
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    app = QgsApplication([], False)
    app.initQgis()
    checks, observations, inputs, providers = [], [], {}, []

    def check(name, observed, expected, tolerance=None):
        passed = observed == expected if tolerance is None else abs(observed - expected) <= tolerance
        checks.append({"name": name, "observed": observed, "expected": expected,
                       "tolerance": tolerance, "passed": bool(passed)})

    def load(relative, table=None):
        path = (ROOT / relative).resolve()
        if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
            raise ValueError("Missing or external input")
        value = QgsVectorLayer(str(path) + ("|layername=" + table if table else ""), table or path.stem, "ogr")
        if not value.isValid():
            raise ValueError("QGIS could not open " + relative)
        providers.append(value)
        inputs[relative] = digest(path)
        return value

    try:
        for item in reference["layers"]:
            if not item["source_path"].endswith(".geojson"):
                continue
            value = load(item["source_path"])
            rows = list(value.getFeatures())
            invalid = sum(not row.geometry().isGeosValid() for row in rows
                          if not row.geometry().isNull() and not row.geometry().isEmpty())
            nulls = sum(row.geometry().isNull() for row in rows)
            empties = sum(not row.geometry().isNull() and row.geometry().isEmpty() for row in rows)
            observed = {"dataset_id": item["dataset_id"], "features": len(rows),
                        "invalid_geometries": invalid, "null_geometries": nulls,
                        "empty_geometries": empties, "qgis_crs": value.crs().authid()}
            observations.append(observed)
            for field in ("features", "invalid_geometries", "null_geometries", "empty_geometries"):
                check(item["dataset_id"] + ":" + field, observed[field], item["audit"][field])
            check(item["dataset_id"] + ":qgis_crs", value.crs().authid(), item["catalogue_crs"])

        gpkg = "data/processed/population_handoff/SCRUM4_Community_Population_Handoff.gpkg"
        boundary_layer = load(gpkg, "boundary_population")
        point_layer = load(gpkg, "community_access_points")
        boundaries = {str(row["boundary_id"]): QgsGeometry(row.geometry()) for row in boundary_layer.getFeatures()}
        points = list(point_layer.getFeatures())
        check("derived_boundary_count", len(boundaries), reference["derived_handoff"]["boundary_count"])
        check("derived_point_count", len(points), reference["derived_handoff"]["point_count"])
        check("derived_boundary_crs", boundary_layer.crs().authid(), "EPSG:4326")
        check("derived_point_crs", point_layer.crs().authid(), "EPSG:4326")
        check("derived_invalid_boundaries", sorted(key for key, g in boundaries.items() if g.isEmpty() or not g.isGeosValid()), [])
        # Intersection includes boundary contact, independently checking each
        # point's recorded containment link; it does not assert official IDs.
        outside = [str(row["place_id"]) for row in points
                   if str(row["boundary_id"]) not in boundaries or
                   not boundaries[str(row["boundary_id"])].intersects(row.geometry())]
        check("points_outside_recorded_boundary", outside, [])

        project = QgsCoordinateTransform(boundary_layer.crs(), QgsCoordinateReferenceSystem("EPSG:32636"), QgsProject.instance())
        samples = []
        for expected in reference["derived_handoff"]["measurement_samples"]:
            key = expected["boundary_id"]
            geometry = QgsGeometry(boundaries[key])
            check(key + ":transform_status", int(geometry.transform(project)), 0)
            samples.append({"boundary_id": key, "area_m2": geometry.area(), "perimeter_m": geometry.length()})
            check(key + ":area_m2", geometry.area(), expected["area_m2"], .1)
            check(key + ":perimeter_m", geometry.length(), expected["perimeter_m"], .01)

        recorded = {item["path"]: item["sha256"] for item in reference["inputs"]}
        for relative, before in inputs.items():
            check(relative + ":same_as_python_input", before, recorded.get(relative))
            check(relative + ":unchanged_after_qgis", digest(ROOT / relative), before)
        report = {"schema_version": "1.0", "task": "SCRUM-31 preparation only",
                  "finished_at_utc": datetime.now(timezone.utc).isoformat(), "qgis_version": Qgis.QGIS_VERSION,
                  "reference_sha256": digest(args.reference), "audit_code_sha256": digest(Path(__file__)),
                  "method": "QGIS OGR geometry validity, recorded point/boundary intersections and planar projected geometry measurements",
                  "measurement_crs": "EPSG:32636", "observations": observations,
                  "measurement_samples": samples, "checks": checks,
                  "passed": all(item["passed"] for item in checks), "ready_for_done": False,
                  "limitations": [
                      "Matching known source defects is successful audit parity, not approval of invalid source geometries.",
                      "Tolerance 0.1 m2 / 0.01 m is software comparison tolerance, not positional accuracy or instructor acceptance.",
                      "Samples are existing derived census boundaries, not approved pilot or cadastral outputs.",
                      "Point containment does not prove official statistical identity or allocate population.",
                      "No project saved, geometry repaired, source rewritten, new tool executed or 3D height validated."]}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps({"passed": report["passed"], "checks": len(checks), "output": str(args.output)}))
        return 0 if report["passed"] else 1
    finally:
        # Let process shutdown release remaining layer references and QGIS.
        providers.clear()


if __name__ == "__main__":
    raise SystemExit(main())
