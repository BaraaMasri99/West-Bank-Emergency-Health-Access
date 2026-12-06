"""Validate SCRUM-3 catalogues and write an auditable validation report."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from emergency_health_access.contracts.catalogue_builder import (
    FACILITY_FIELDS,
    LOCALITY_FIELDS,
    PACKAGE_PREPARED_DATE,
    SPATIAL_LAYER_FIELDS,
)


VALIDATION_DATE = "2026-12-06"


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def _add_check(
    checks: list[dict[str, Any]], name: str, passed: bool, details: str
) -> None:
    checks.append(
        {"check": name, "status": "PASS" if passed else "FAIL", "details": details}
    )


def _unique(values: list[str]) -> bool:
    return len(values) == len(set(values))


def _coordinates_valid(rows: list[dict[str, str]]) -> bool:
    try:
        return all(
            -180 <= float(row["longitude"]) <= 180
            and -90 <= float(row["latitude"]) <= 90
            for row in rows
        )
    except (KeyError, TypeError, ValueError):
        return False


def _validate_schema_contract(
    project_root: Path,
    schema_name: str,
    expected_fields: tuple[str, ...],
    checks: list[dict[str, Any]],
) -> None:
    path = project_root / "schemas" / schema_name
    try:
        with path.open(encoding="utf-8") as handle:
            schema = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        _add_check(checks, f"Schema parse: {schema_name}", False, str(error))
        return

    required = schema.get("required") or []
    properties = schema.get("properties") or {}
    valid = (
        schema.get("$schema") == "https://json-schema.org/draft/2020-12/schema"
        and schema.get("type") == "object"
        and schema.get("additionalProperties") is False
        and set(required) == set(expected_fields)
        and set(properties) == set(expected_fields)
    )
    _add_check(
        checks,
        f"Schema contract: {schema_name}",
        valid,
        f"{len(properties)} properties; pending Mohammad and Basel review",
    )


def _validate_source_integrity(
    project_root: Path, checks: list[dict[str, Any]]
) -> dict[str, Any]:
    inventory_path = (
        project_root / "data" / "metadata" / "Complete_File_Inventory_and_Checksums.csv"
    )
    with inventory_path.open(encoding="utf-8-sig", newline="") as handle:
        inventory = list(csv.DictReader(handle))

    checked = 0
    missing: list[str] = []
    mismatches: list[str] = []
    for row in inventory:
        relative = row["relative_path"].replace("\\", "/")
        if not (relative.startswith("raw/") or relative.startswith("processed/")):
            continue
        path = project_root / "data" / Path(relative)
        if not path.exists():
            missing.append(relative)
            continue
        checked += 1
        actual = hashlib.sha256(path.read_bytes()).hexdigest().lower()
        if actual != row["sha256"].lower():
            mismatches.append(relative)

    passed = not missing and not mismatches
    _add_check(
        checks,
        "Original raw/processed source integrity",
        passed,
        f"{checked} checksums verified; {len(missing)} missing; {len(mismatches)} mismatched",
    )
    return {"checked": checked, "missing": missing, "mismatches": mismatches}


def validate_catalogues(project_root: Path) -> dict[str, Any]:
    catalogues = project_root / "data" / "catalogues"
    facility_header, facilities = _read_csv(catalogues / "facilities.csv")
    locality_header, localities = _read_csv(catalogues / "locality_centroids.csv")
    layer_header, layers = _read_csv(catalogues / "spatial_layers.csv")
    checks: list[dict[str, Any]] = []

    _add_check(
        checks,
        "Facility CSV schema",
        facility_header == list(FACILITY_FIELDS),
        f"{len(facility_header)} columns",
    )
    _add_check(
        checks,
        "Locality CSV schema",
        locality_header == list(LOCALITY_FIELDS),
        f"{len(locality_header)} columns",
    )
    _add_check(
        checks,
        "Spatial-layer CSV schema",
        layer_header == list(SPATIAL_LAYER_FIELDS),
        f"{len(layer_header)} columns",
    )

    facility_ids = [row["facility_id"] for row in facilities]
    _add_check(checks, "Facility count", len(facilities) == 802, f"{len(facilities)} rows")
    _add_check(
        checks,
        "Facility stable IDs",
        _unique(facility_ids)
        and all(re.fullmatch(r"WB_FAC_[0-9]{5}", value) for value in facility_ids),
        f"{len(set(facility_ids))} unique IDs",
    )
    _add_check(
        checks,
        "Facility coordinates",
        _coordinates_valid(facilities) and all(row["crs"] == "EPSG:4326" for row in facilities),
        "Longitude/latitude bounds and CRS checked",
    )
    facility_classes = Counter(row["facility_class"] for row in facilities)
    expected_classes = {
        "clinic": 552,
        "hospital": 207,
        "ambulance_center": 31,
        "emergency_center": 12,
    }
    _add_check(
        checks,
        "Facility classifications",
        dict(facility_classes) == expected_classes,
        json.dumps(dict(facility_classes), sort_keys=True),
    )
    _add_check(
        checks,
        "Facility provenance and dates",
        all(
            row["source_dataset"]
            and row["source_date"] == "unknown"
            and row["package_prepared_date"] == PACKAGE_PREPARED_DATE
            for row in facilities
        ),
        "Unknown source dates remain explicit; package date stored separately",
    )

    place_ids = [row["place_id"] for row in localities]
    source_place_counts = Counter(row["source_place_id"] for row in localities)
    _add_check(checks, "Locality count", len(localities) == 850, f"{len(localities)} rows")
    _add_check(
        checks,
        "Proposed stable place IDs",
        _unique(place_ids)
        and all(
            re.fullmatch(r"WB_PLACE_PRCS_[A-Za-z0-9_]+_[A-F0-9]{10}", value)
            for value in place_ids
        ),
        f"{len(set(place_ids))} unique proposed IDs; architecture review pending",
    )
    _add_check(
        checks,
        "Duplicate source place IDs preserved",
        source_place_counts["502778"] == 2 and source_place_counts["0"] == 2,
        "Source IDs 502778 and 0 each occur twice and are disambiguated by place_id",
    )
    _add_check(
        checks,
        "Locality coordinates",
        _coordinates_valid(localities) and all(row["crs"] == "EPSG:4326" for row in localities),
        "Longitude/latitude bounds and CRS checked",
    )
    population_values_valid = True
    for row in localities:
        value = row["population_2017"]
        if value in {"NA", "unknown"}:
            continue
        try:
            population_values_valid = float(value) >= 0
        except ValueError:
            population_values_valid = False
        if not population_values_valid:
            break
    descriptive_population_rows = [
        row
        for row in localities
        if row["population_2017"] == "unknown"
        and row["population_2017_source_value"] not in {"NA", "unknown"}
    ]
    _add_check(
        checks,
        "Locality population semantics",
        population_values_valid
        and len(descriptive_population_rows) == 8
        and all(row["population_source"] for row in localities),
        (
            "Numeric/NA values remain typed; 8 nonnumeric source notes are "
            "preserved separately and published as unknown"
        ),
    )

    layer_ids = [row["layer_id"] for row in layers]
    _add_check(checks, "Spatial-layer count", len(layers) == 11, f"{len(layers)} rows")
    _add_check(
        checks,
        "Spatial-layer stable IDs",
        _unique(layer_ids)
        and all(re.fullmatch(r"WB_LAYER_[A-Z0-9_]+", value) for value in layer_ids),
        f"{len(set(layer_ids))} unique IDs",
    )
    _add_check(
        checks,
        "Layer services, geometry and attributes",
        all(
            row["access_service_url"].startswith("https://")
            and row["geometry_type"]
            and row["available_attributes"]
            and int(row["attribute_count"]) > 0
            and int(row["feature_count"]) >= 0
            for row in layers
        ),
        "HTTPS services, geometry declarations, attributes and counts checked",
    )
    invalid_by_layer = {
        row["layer_id"]: int(row["invalid_geometry_count"])
        for row in layers
        if int(row["invalid_geometry_count"]) > 0
    }
    _add_check(
        checks,
        "Layer geometry validity evidence",
        invalid_by_layer
        == {
            "WB_LAYER_GEOMOLG_CENSUS_BOUNDARIES_2017": 2,
            "WB_LAYER_GEOMOLG_LAND_COVER": 5,
        }
        and all(row["geometry_validation_method"] for row in layers),
        (
            "OGR ST_IsValid results recorded; 7 source polygons with "
            "self-intersections remain explicit and require topology repair"
        ),
    )
    _add_check(
        checks,
        "Estimated layer dates",
        all(
            row["estimated_source_date"] == PACKAGE_PREPARED_DATE
            and row["date_status"]
            == "estimated_from_package_prepared_date_not_source_update_date"
            for row in layers
        ),
        "All estimates explicitly distinguished from official source-update dates",
    )

    _validate_schema_contract(
        project_root, "facility.schema.json", FACILITY_FIELDS, checks
    )
    _validate_schema_contract(project_root, "place.schema.json", LOCALITY_FIELDS, checks)
    _validate_schema_contract(
        project_root, "spatial_layer.schema.json", SPATIAL_LAYER_FIELDS, checks
    )
    integrity = _validate_source_integrity(project_root, checks)

    failed = [check for check in checks if check["status"] == "FAIL"]
    return {
        "task": "SCRUM-3",
        "validation_date": VALIDATION_DATE,
        "status": "PASS" if not failed else "FAIL",
        "catalogue_counts": {
            "facilities": len(facilities),
            "locality_centroids": len(localities),
            "spatial_layers": len(layers),
        },
        "checks": checks,
        "failed_check_count": len(failed),
        "source_integrity": integrity,
        "warnings": [
            "Place IDs and shared schemas are proposed and require Mohammad and Basel review.",
            "Facility emergency capability is indicated, not operationally verified.",
            "Layer date 2026-11-27 is an estimate based on package preparation, not an official update date.",
            "The OSM-derived road snapshot timestamp is unavailable and the data are not live traffic.",
            "313 locality records have locality_type=unknown because the supplied value is missing.",
            "The approved natural-reserve layer service returned zero local features.",
            "OGR found 2 invalid census-boundary polygons and 5 invalid land-cover polygons; source files were preserved unchanged.",
        ],
    }


def write_validation_report(project_root: Path) -> dict[str, Any]:
    report = validate_catalogues(project_root)
    path = project_root / "data" / "catalogues" / "validation_report.json"
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    project_root = Path(__file__).resolve().parents[3]
    report = write_validation_report(project_root)
    print(
        json.dumps(
            {
                "status": report["status"],
                "checks": len(report["checks"]),
                "failed": report["failed_check_count"],
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
