"""Read-only MCP server for GIS source discovery and RAG evidence metadata."""

from __future__ import annotations

import json
import logging
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError

from emergency_health_access.registry.gis_catalog import (
    CatalogError,
    GISSource,
    load_catalog,
)
from emergency_health_access.runtime.scrum11_tools import register_scrum11_tools


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_VERSION = "1.0"
VALID_STATUSES = {"real", "metadata", "synthetic"}
logger = logging.getLogger("emergency_health_access.mcp")


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.getMessage()),
        }
        for field in ("trace_id", "error_code", "dataset_id", "result_count"):
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def _configure_logging() -> None:
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JSONFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _trace_id(ctx: Context) -> str:
    request_id = ctx.request_id
    return str(request_id) if request_id is not None else str(uuid.uuid4())


def _success(trace_id: str, data: Any) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "trace_id": trace_id, "data": data}


def _raise_tool_error(
    code: str, message: str, trace_id: str, *, retryable: bool = False
) -> NoReturn:
    logger.warning(
        "MCP request rejected",
        extra={"event": "mcp_tool_error", "trace_id": trace_id, "error_code": code},
    )
    error = {
        "schema_version": SCHEMA_VERSION,
        "error": {
            "code": code,
            "message": message,
            "trace_id": trace_id,
            "retryable": retryable,
        },
    }
    raise ToolError(json.dumps(error, ensure_ascii=False))


def _as_rag_document(source: GISSource) -> dict[str, Any]:
    return source.as_dict()


def create_server(project_root: Path = PROJECT_ROOT) -> MCPServer:
    _configure_logging()
    try:
        sources = load_catalog(project_root)
    except CatalogError:
        logger.exception("MCP source catalogue validation failed")
        raise

    source_by_id = {source.dataset_id: source for source in sources}
    server = MCPServer(
        "West Bank Emergency Health Access GIS",
        instructions=(
            "Read-only source discovery for the West Bank emergency-health-access "
            "prototype. Cite source dates and warnings. Synthetic datasets are never "
            "evidence and are excluded from evidence search."
        ),
    )

    @server.resource("gis://sources")
    def list_source_resource() -> str:
        """Read metadata for every registered GIS and PCBS source."""
        logger.info(
            "MCP resource read",
            extra={
                "event": "resource_read",
                "result_count": len(sources),
            },
        )
        return json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "data": [source.as_dict() for source in sources],
            },
            ensure_ascii=False,
        )

    @server.resource("gis://sources/{source_id}")
    def source_resource(source_id: str, ctx: Context) -> str:
        """Read metadata for one registered source by stable dataset ID."""
        trace_id = _trace_id(ctx)
        source = source_by_id.get(source_id)
        if source is None:
            error = {
                "schema_version": SCHEMA_VERSION,
                "error": {
                    "code": "SOURCE_NOT_FOUND",
                    "message": f"No GIS source is registered as '{source_id}'.",
                    "trace_id": trace_id,
                    "retryable": False,
                },
            }
            logger.warning(
                "MCP source resource not found",
                extra={
                    "event": "resource_not_found",
                    "trace_id": trace_id,
                    "error_code": "SOURCE_NOT_FOUND",
                    "dataset_id": source_id,
                },
            )
            raise ResourceNotFoundError(json.dumps(error, ensure_ascii=False))
        return json.dumps(_success(trace_id, source.as_dict()), ensure_ascii=False)

    @server.tool()
    def list_gis_sources(ctx: Context, status: str | None = None) -> dict[str, Any]:
        """List source metadata; optionally filter by real, metadata, or synthetic."""
        trace_id = _trace_id(ctx)
        if status is not None and status not in VALID_STATUSES:
            _raise_tool_error(
                "INVALID_STATUS",
                "status must be one of: real, metadata, synthetic.",
                trace_id,
            )
        matched = [
            source.as_dict()
            for source in sources
            if status is None or source.data_status == status
        ]
        logger.info(
            "MCP source catalogue listed",
            extra={
                "event": "source_list",
                "trace_id": trace_id,
                "result_count": len(matched),
            },
        )
        return _success(trace_id, matched)

    @server.tool()
    def get_gis_source(source_id: str, ctx: Context) -> dict[str, Any]:
        """Get provenance, units, CRS, date, limitations, and warnings for a source."""
        trace_id = _trace_id(ctx)
        source = source_by_id.get(source_id)
        if source is None:
            _raise_tool_error(
                "SOURCE_NOT_FOUND",
                f"No GIS source is registered as '{source_id}'.",
                trace_id,
            )
        logger.info(
            "MCP source metadata retrieved",
            extra={
                "event": "source_get",
                "trace_id": trace_id,
                "dataset_id": source_id,
            },
        )
        return _success(trace_id, source.as_dict())

    @server.tool()
    def search_gis_sources(
        query: str, ctx: Context, limit: int = 5
    ) -> dict[str, Any]:
        """Find RAG-eligible source metadata; synthetic data is always excluded."""
        trace_id = _trace_id(ctx)
        if not query.strip():
            _raise_tool_error("INVALID_QUERY", "query must not be empty.", trace_id)
        if not 1 <= limit <= 20:
            _raise_tool_error(
                "INVALID_LIMIT", "limit must be between 1 and 20.", trace_id
            )

        terms = {term.casefold() for term in query.split()}
        matches: list[tuple[int, GISSource]] = []
        for source in sources:
            if not source.rag_eligible:
                continue
            searchable = " ".join(
                (
                    source.dataset_id,
                    source.title,
                    source.source_name,
                    source.rag_summary,
                    " ".join(source.limitations),
                    source.warning or "",
                )
            ).casefold()
            score = sum(term in searchable for term in terms)
            if score:
                matches.append((score, source))
        matches.sort(key=lambda result: (-result[0], result[1].dataset_id))
        results = [
            _as_rag_document(source)
            for _, source in matches[:limit]
        ]
        logger.info(
            "MCP evidence sources searched",
            extra={
                "event": "source_search",
                "trace_id": trace_id,
                "result_count": len(results),
            },
        )
        return _success(trace_id, results)

    register_scrum11_tools(server, project_root, _trace_id, _success, _raise_tool_error)
    return server


mcp = create_server()


if __name__ == "__main__":
    mcp.run()
