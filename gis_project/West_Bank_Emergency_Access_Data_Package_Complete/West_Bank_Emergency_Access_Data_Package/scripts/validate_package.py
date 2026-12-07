#!/usr/bin/env python3
"""Validate package structure, spatial bounds, synthetic labels, and checksums."""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METADATA = ROOT / "metadata"
REPORT = METADATA / "Data_Quality_Validation_Report.csv"
INVENTORY = METADATA / "Complete_File_Inventory_and_Checksums.csv"
results: list[dict] = []


def record(check: str, status: str, details: str) -> None:
    results.append({"check": check, "status": status, "details": details})


def pairs(value):
    if (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    ):
        yield float(value[0]), float(value[1])
    elif isinstance(value, list):
        for child in value:
            yield from pairs(child)


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def validate_geojson() -> None:
    for path in sorted(ROOT.rglob("*.geojson")):
        relative = path.relative_to(ROOT).as_posix()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            features = data.get("features", [])
            record(f"GeoJSON parse: {relative}", "PASS", f"{len(features)} features")
        except Exception as exc:
            record(f"GeoJSON parse: {relative}", "FAIL", str(exc))


def validate_processed_bounds() -> None:
    files = list((ROOT / "processed/common").glob("*.geojson"))
    files += list((ROOT / "processed/scenario_1").glob("*.geojson"))
    files += list((ROOT / "processed/scenario_5").glob("*.geojson"))
    for path in sorted(files):
        data = json.loads(path.read_text(encoding="utf-8"))
        coordinates = []
        for feature in data.get("features", []):
            coordinates.extend(pairs((feature.get("geometry") or {}).get("coordinates")))
        invalid = [(lon, lat) for lon, lat in coordinates if not (34.7 <= lon <= 35.8 and 31.1 <= lat <= 32.8)]
        relative = path.relative_to(ROOT).as_posix()
        if invalid:
            record(f"West Bank bounds: {relative}", "FAIL", f"{len(invalid)} coordinate pairs outside expected bounds")
        else:
            record(f"West Bank bounds: {relative}", "PASS", f"{len(coordinates)} coordinate pairs checked")


def validate_synthetic() -> None:
    for path in sorted((ROOT / "synthetic").glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        bad = [row for row in rows if str(row.get("is_synthetic", "")).lower() not in {"true", "1"}]
        relative = path.relative_to(ROOT).as_posix()
        status = "PASS" if not bad else "FAIL"
        record(f"Synthetic labels: {relative}", status, f"{len(rows)} rows; {len(bad)} missing/false labels")


def validate_scenario_references() -> None:
    for path in sorted((ROOT / "scenario_inputs").glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        missing = [row["relative_path"] for row in rows if not (ROOT / row["relative_path"]).exists()]
        status = "PASS" if not missing else "FAIL"
        record(f"Scenario references: {path.name}", status, "All referenced files exist" if not missing else "; ".join(missing))


def validate_geopackage() -> None:
    path = ROOT / "processed/West_Bank_Emergency_Access_Real_Data.gpkg"
    result = subprocess.run(
        ["ogrinfo", "-ro", "-so", "-al", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    layer_count = result.stdout.count("Layer name:")
    status = "PASS" if result.returncode == 0 and layer_count == 12 else "FAIL"
    record("GeoPackage opens and exposes expected layers", status, f"{layer_count} layers; ogrinfo exit {result.returncode}")


def rebuild_inventory() -> None:
    catalog = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path == INVENTORY or path.suffix == ".zip" or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative.startswith("synthetic/"):
            status = "Synthetic"
        elif relative.startswith("raw/"):
            status = "Real source or official metadata"
        elif relative.startswith("processed/"):
            status = "Processed/derived from real sources"
        else:
            status = "Documentation/configuration"
        catalog.append(
            {
                "relative_path": relative,
                "data_status": status,
                "size_bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    write_csv(INVENTORY, catalog, ["relative_path", "data_status", "size_bytes", "sha256"])


def main() -> None:
    validate_geojson()
    validate_processed_bounds()
    validate_synthetic()
    validate_scenario_references()
    validate_geopackage()
    failures = [row for row in results if row["status"] == "FAIL"]
    record("Overall package validation", "PASS" if not failures else "FAIL", f"{len(failures)} failed checks")
    write_csv(REPORT, results, ["check", "status", "details"])
    rebuild_inventory()
    print(f"Validation checks: {len(results)}; failures: {len(failures)}")
    if failures:
        for row in failures:
            print(f"FAIL: {row['check']} — {row['details']}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
