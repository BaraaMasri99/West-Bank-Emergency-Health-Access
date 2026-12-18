"""Build SCRUM-3 frontend examples and grounded RAG handoff evidence."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


HANDOFF_DATE = "2026-12-06"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _boolean(value: str) -> bool:
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"Expected CSV boolean, received {value!r}")


def _population(value: str) -> int | float | str:
    if value in {"NA", "unknown"}:
        return value
    number = float(value)
    return int(number) if number.is_integer() else number


def facility_to_json(row: dict[str, str]) -> dict[str, Any]:
    return {
        **row,
        "longitude": float(row["longitude"]),
        "latitude": float(row["latitude"]),
        "emergency_capability_indicated": _boolean(
            row["emergency_capability_indicated"]
        ),
        "is_synthetic": _boolean(row["is_synthetic"]),
    }


def locality_to_json(row: dict[str, str]) -> dict[str, Any]:
    return {
        **row,
        "population_2017": _population(row["population_2017"]),
        "longitude": float(row["longitude"]),
        "latitude": float(row["latitude"]),
        "is_synthetic": _boolean(row["is_synthetic"]),
    }


def layer_to_json(row: dict[str, str]) -> dict[str, Any]:
    return {
        **row,
        "invalid_geometry_count": int(row["invalid_geometry_count"]),
        "feature_count": int(row["feature_count"]),
        "attribute_count": int(row["attribute_count"]),
        "is_synthetic": _boolean(row["is_synthetic"]),
    }


def _facility_evidence(row: dict[str, str]) -> dict[str, Any]:
    typed = facility_to_json(row)
    indicated = "indicated but not operationally verified" if typed[
        "emergency_capability_indicated"
    ] else "not indicated and not operationally verified"
    return {
        "evidence_id": f"facility:{typed['facility_id']}",
        "evidence_type": "facility",
        "title": typed["facility_name"],
        "text": (
            f"{typed['facility_name']} ({typed['facility_id']}) is catalogued as "
            f"{typed['facility_class']} at longitude {typed['longitude']} and latitude "
            f"{typed['latitude']} in {typed['crs']}. Emergency capability is {indicated}. "
            f"Verification status: {typed['verification_status']}. Source: "
            f"{typed['source_dataset']}. Source date: {typed['source_date']}; package "
            f"prepared {typed['package_prepared_date']}."
        ),
        "record": typed,
        "limitations": [
            "Emergency capability is not proof of current operational availability.",
            "Routing or dispatch use requires current PRCS/MoH verification.",
        ],
    }


def _layer_evidence(row: dict[str, str]) -> dict[str, Any]:
    typed = layer_to_json(row)
    return {
        "evidence_id": f"spatial_layer:{typed['layer_id']}",
        "evidence_type": "spatial_layer",
        "title": typed["layer_name"],
        "text": (
            f"{typed['layer_name']} ({typed['layer_id']}) is a {typed['source_family']} "
            f"catalogue entry with geometry {typed['geometry_type']} and "
            f"{typed['feature_count']} local records. Geometry validation found "
            f"{typed['invalid_geometry_count']} invalid geometries using "
            f"{typed['geometry_validation_method']}. It is intended for "
            f"{typed['intended_use']}. Access service: {typed['access_service_url']}. "
            f"Estimated source date: {typed['estimated_source_date']} "
            f"({typed['date_status']}). Limitation: {typed['limitations']}"
        ),
        "record": typed,
        "limitations": [typed["limitations"]],
    }


def build_handoffs(project_root: Path) -> dict[str, int]:
    catalogues = project_root / "data" / "catalogues"
    facilities = _read_csv(catalogues / "facilities.csv")
    localities = _read_csv(catalogues / "locality_centroids.csv")
    layers = _read_csv(catalogues / "spatial_layers.csv")

    evidence = [_facility_evidence(row) for row in facilities]
    evidence.extend(_layer_evidence(row) for row in layers)
    evidence_path = catalogues / "rag_evidence.jsonl"
    with evidence_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in evidence:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    examples = {
        "contract_status": "proposed_pending_mohammad_basel_review",
        "coordinate_order": ["longitude", "latitude"],
        "crs": "EPSG:4326",
        "facility_example": facility_to_json(facilities[0]),
        "place_example": locality_to_json(localities[0]),
        "spatial_layer_example": layer_to_json(layers[0]),
    }
    (catalogues / "frontend_contract_examples.json").write_text(
        json.dumps(examples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    manifest = {
        "task": "SCRUM-3",
        "prepared_date": HANDOFF_DATE,
        "review_status": "pending_mohammad_and_basel_review",
        "deliverables": [
            {
                "consumer": "Mohammad/frontend",
                "file": "data/catalogues/frontend_contract_examples.json",
                "purpose": "Typed examples for facility, place and spatial-layer records",
            },
            {
                "consumer": "Basel/RAG",
                "file": "data/catalogues/rag_evidence.jsonl",
                "purpose": "Grounded facility and spatial-layer evidence with provenance and limitations",
                "records": len(evidence),
            },
            {
                "consumer": "Mohammad and Basel/architecture",
                "file": "docs/scrum-3/architecture_coordination_proposal.md",
                "purpose": "Proposed IDs, CRS, enums, dates and verification semantics",
            },
        ],
        "record_counts": {
            "facilities": len(facilities),
            "locality_centroids": len(localities),
            "spatial_layers": len(layers),
            "rag_evidence": len(evidence),
        },
    }
    (catalogues / "handoff_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest["record_counts"]


def main() -> None:
    project_root = Path(__file__).resolve().parents[3]
    print(json.dumps(build_handoffs(project_root), sort_keys=True))


if __name__ == "__main__":
    main()
