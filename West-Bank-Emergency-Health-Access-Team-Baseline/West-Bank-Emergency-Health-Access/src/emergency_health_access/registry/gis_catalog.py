"""Load and validate the read-only GIS and PCBS source catalogue."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse


CATALOG_PATH = Path("data/catalogues/mcp_sources.json")
VALID_STATUSES = {"real", "metadata", "synthetic"}
VALID_GEOMETRY_TYPES = {"Point", "LineString", "Polygon", "mixed", "none"}
REQUIRED_FIELDS = {
    "dataset_id",
    "title",
    "relative_path",
    "data_status",
    "source_name",
    "source_urls",
    "source_date",
    "source_date_note",
    "geometry_type",
    "crs",
    "units",
    "limitations",
    "warning",
    "rag_eligible",
    "rag_summary",
}


class CatalogError(ValueError):
    """Raised when the source registry is missing or invalid."""


@dataclass(frozen=True)
class GISSource:
    dataset_id: str
    title: str
    relative_path: str
    data_status: str
    source_name: str
    source_urls: tuple[str, ...]
    source_date: str | None
    source_date_note: str
    geometry_type: str
    crs: str | None
    units: dict[str, str]
    limitations: tuple[str, ...]
    warning: str | None
    rag_eligible: bool
    rag_summary: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "title": self.title,
            "relative_path": self.relative_path,
            "data_status": self.data_status,
            "source_name": self.source_name,
            "source_urls": list(self.source_urls),
            "source_date": self.source_date,
            "source_date_note": self.source_date_note,
            "geometry_type": self.geometry_type,
            "crs": self.crs,
            "units": self.units,
            "limitations": list(self.limitations),
            "warning": self.warning,
            "rag_eligible": self.rag_eligible,
            "rag_summary": self.rag_summary,
        }


def _required_text(record: dict[str, Any], key: str, dataset_id: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{dataset_id}: '{key}' must be a non-empty string")
    return value


def _validate_record(record: Any, project_root: Path) -> GISSource:
    if not isinstance(record, dict):
        raise CatalogError("Each dataset entry must be an object")

    missing_fields = REQUIRED_FIELDS - record.keys()
    extra_fields = record.keys() - REQUIRED_FIELDS
    if missing_fields or extra_fields:
        raise CatalogError(
            "Dataset entries must match the GIS metadata contract "
            f"(missing={sorted(missing_fields)}, extra={sorted(extra_fields)})"
        )

    dataset_id = _required_text(record, "dataset_id", "<unknown>")
    if re.fullmatch(r"[a-z][a-z0-9_]*", dataset_id) is None:
        raise CatalogError(f"{dataset_id}: invalid dataset_id format")
    text_fields = (
        "title",
        "relative_path",
        "data_status",
        "source_name",
        "source_date_note",
        "geometry_type",
        "rag_summary",
    )
    values = {key: _required_text(record, key, dataset_id) for key in text_fields}

    if values["data_status"] not in VALID_STATUSES:
        raise CatalogError(
            f"{dataset_id}: unsupported data_status '{values['data_status']}'"
        )
    if values["geometry_type"] not in VALID_GEOMETRY_TYPES:
        raise CatalogError(
            f"{dataset_id}: unsupported geometry_type '{values['geometry_type']}'"
        )

    source_date = record.get("source_date")
    if source_date is not None and (
        not isinstance(source_date, str) or not source_date.strip()
    ):
        raise CatalogError(f"{dataset_id}: 'source_date' must be a string or null")

    source_urls = record.get("source_urls")
    if not isinstance(source_urls, list) or any(
        not isinstance(url, str)
        or not url.strip()
        or urlparse(url).scheme not in {"http", "https"}
        or not urlparse(url).netloc
        for url in source_urls
    ):
        raise CatalogError(f"{dataset_id}: 'source_urls' must contain absolute HTTP(S) URLs")

    units = record.get("units")
    if not isinstance(units, dict) or not units or any(
        not isinstance(key, str)
        or not key.strip()
        or not isinstance(unit, str)
        or not unit.strip()
        for key, unit in units.items()
    ):
        raise CatalogError(f"{dataset_id}: 'units' must map field names to descriptions")

    limitations = record.get("limitations")
    if not isinstance(limitations, list) or not limitations or any(
        not isinstance(item, str) or not item.strip() for item in limitations
    ):
        raise CatalogError(f"{dataset_id}: 'limitations' must be a non-empty list")

    warning = record.get("warning")
    if warning is not None and (not isinstance(warning, str) or not warning.strip()):
        raise CatalogError(f"{dataset_id}: 'warning' must be a non-empty string or null")

    rag_eligible = record.get("rag_eligible")
    if not isinstance(rag_eligible, bool):
        raise CatalogError(f"{dataset_id}: 'rag_eligible' must be a boolean")
    if values["data_status"] == "synthetic" and rag_eligible:
        raise CatalogError(f"{dataset_id}: synthetic datasets cannot be RAG evidence")

    crs = record.get("crs")
    if crs is not None and (not isinstance(crs, str) or not crs.strip()):
        raise CatalogError(f"{dataset_id}: 'crs' must be a non-empty string or null")
    if values["geometry_type"] == "none" and crs is not None:
        raise CatalogError(f"{dataset_id}: non-spatial sources must use a null CRS")
    if values["geometry_type"] != "none" and crs is None:
        raise CatalogError(f"{dataset_id}: spatial sources must declare a CRS")

    relative_path = PurePosixPath(values["relative_path"])
    if (
        "\\" in values["relative_path"]
        or relative_path.is_absolute()
        or ".." in relative_path.parts
    ):
        raise CatalogError(f"{dataset_id}: source path must stay inside the project")
    root = project_root.resolve()
    source_path = root.joinpath(*relative_path.parts).resolve()
    try:
        source_path.relative_to(root)
    except ValueError as exc:
        raise CatalogError(f"{dataset_id}: source path escapes the project") from exc
    if not source_path.is_file():
        raise CatalogError(
            f"{dataset_id}: source file does not exist: {values['relative_path']}"
        )

    return GISSource(
        dataset_id=dataset_id,
        title=values["title"],
        relative_path=values["relative_path"],
        data_status=values["data_status"],
        source_name=values["source_name"],
        source_urls=tuple(source_urls),
        source_date=source_date,
        source_date_note=values["source_date_note"],
        geometry_type=values["geometry_type"],
        crs=crs,
        units=dict(units),
        limitations=tuple(limitations),
        warning=warning,
        rag_eligible=rag_eligible,
        rag_summary=values["rag_summary"],
    )


def load_catalog(project_root: Path) -> tuple[GISSource, ...]:
    """Load the catalogue and fail fast on invalid metadata or missing assets."""
    catalog_file = project_root / CATALOG_PATH
    try:
        catalog_data = json.loads(catalog_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Unable to read source catalogue: {catalog_file}") from exc

    if not isinstance(catalog_data, dict) or catalog_data.get("schema_version") != "1.0":
        raise CatalogError("Source catalogue must declare schema_version '1.0'")
    records = catalog_data.get("datasets")
    if not isinstance(records, list) or not records:
        raise CatalogError("Source catalogue must contain a non-empty datasets list")

    sources = tuple(_validate_record(record, project_root) for record in records)
    ids = [source.dataset_id for source in sources]
    if len(ids) != len(set(ids)):
        raise CatalogError("Source catalogue contains duplicate dataset_id values")
    return sources
