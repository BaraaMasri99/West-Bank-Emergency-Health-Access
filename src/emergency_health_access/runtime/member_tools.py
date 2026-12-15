"""SCRUM-16 MCP tools: Scenario 2 risk, Scenario 5 ranking and document retrieval.

The domain logic lives in ``gis.access_risk``, ``gis.candidate_ranking`` and
``rag.engine``; this module only adapts it to the shared MCP conventions
(trace IDs, success envelope, structured errors and JSON logs) that
``mcp_server.create_server`` passes in.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from mcp.server.mcpserver import Context

from emergency_health_access.gis import access_risk, candidate_ranking
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.rag import engine

MEMBER_TOOLS = (
    "predict_health_access_risk",
    "explain_risk_prediction",
    "aggregate_health_access_risk",
    "rank_candidate_centers",
    "retrieve_official_documents",
)


def register_member_tools(server, project_root: Path, *, trace_id: Callable, success: Callable,
                          raise_error: Callable, logger) -> None:
    root = Path(project_root)

    def run(ctx: Context, event: str, operation: Callable[[], dict], count: Callable[[dict], int]):
        trace = trace_id(ctx)
        try:
            data = operation()
        except ScenarioError as exc:
            raise_error(exc.code, str(exc), trace, retryable=exc.retryable)
        except (OSError, ValueError, KeyError):
            logger.exception("Scenario data could not be processed",
                             extra={"event": f"{event}_failed", "trace_id": trace})
            raise_error("SCENARIO_UNAVAILABLE", "Scenario data or model files are unavailable.", trace)
        logger.info("MCP scenario tool completed",
                    extra={"event": event, "trace_id": trace, "result_count": count(data)})
        return success(trace, data)

    @server.tool()
    def predict_health_access_risk(features: dict[str, Any], ctx: Context,
                                   community_id: str | None = None,
                                   model_id: str | None = None) -> dict[str, Any]:
        """Predict health-access difficulty (class and probability) for one record.

        Features must match schemas/prediction_request.schema.json. The default is the
        evaluated GIS registry model. A decision score can be returned without a probability.
        """
        return run(ctx, "risk_predicted",
                   lambda: access_risk.predict_risk(root, features, community_id=community_id,
                                                    model_id=model_id),
                   lambda data: 1)

    @server.tool()
    def explain_risk_prediction(features: dict[str, Any], ctx: Context,
                                model_id: str | None = None) -> dict[str, Any]:
        """Explain one prediction with per-feature contributions and global importance (not causal)."""
        return run(ctx, "risk_explained",
                   lambda: access_risk.explain_prediction(root, features, model_id=model_id),
                   lambda data: len(data["explanation"]["contributions"]))

    @server.tool()
    def aggregate_health_access_risk(records: list[dict[str, Any]], ctx: Context,
                                     level: str = "community", min_group_size: int = 5,
                                     model_id: str | None = None) -> dict[str, Any]:
        """Aggregate predicted risk by community or governorate; households are never mapped.

        Each record is {"community_id": optional, "features": {...}}. Groups smaller than
        min_group_size are suppressed.
        """
        return run(ctx, "risk_aggregated",
                   lambda: access_risk.aggregate_risk(root, records, level=level,
                                                      min_group_size=min_group_size,
                                                      model_id=model_id),
                   lambda data: len(data["rows"]))

    @server.tool()
    def rank_candidate_centers(ctx: Context, threshold_min: int = 30, limit: int = 10,
                               candidates: list[dict[str, Any]] | None = None,
                               community_risk: dict[str, float] | None = None,
                               weights: dict[str, float] | None = None) -> dict[str, Any]:
        """Rank candidate emergency-centre zones. Results are indicative, not approved sites.

        Uses SCRUM-11 coverage gaps, modelled network travel time, GeoMOLG planning screens
        and optional community_risk values (0 to 1) keyed by community or place ID.
        """
        return run(ctx, "candidates_ranked",
                   lambda: candidate_ranking.rank_candidates(
                       root, threshold_min=threshold_min, limit=limit, candidates=candidates,
                       community_risk=community_risk, weights=weights),
                   lambda data: len(data["ranked"]))

    @server.tool()
    def retrieve_official_documents(query: str, ctx: Context, limit: int = 5) -> dict[str, Any]:
        """Retrieve cited passages from dated official and catalogue sources.

        Returns status supported, partial or insufficient_evidence, and an extractive answer.
        """
        return run(ctx, "documents_retrieved",
                   lambda: engine.retrieve(root, query, limit=limit),
                   lambda data: len(data["passages"]))
