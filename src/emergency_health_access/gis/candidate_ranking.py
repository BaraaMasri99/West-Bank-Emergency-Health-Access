"""Scenario 5: indicative ranking of candidate emergency-centre zones.

Inputs:
* SCRUM-11 (Mohammad) coverage gaps: per-community estimated network time to
  the nearest provisional centre. The merged ``data/processed/scenario_3`` copy
  is preferred; until SCRUM-11 is merged a dated snapshot under
  ``data/handoffs/scrum11`` is used and reported.
* The SCRUM-4 road graph through the SCRUM-10 (Hamza) routing service. Times
  are computed from community to candidate, the same direction SCRUM-11 uses,
  so the baseline and candidate times are comparable.
* GeoMOLG planning layers for Areas A/B/C, land cover, guiding-plan boundaries,
  proposed natural-reserve amendments and proposed public facilities.
* Optional community access risk, for example from Scenario 2 aggregates.

Every result is indicative. A candidate is not a legally approved, available or
construction-ready site, and travel times are modelled estimates, not live times.
"""
from __future__ import annotations

import csv
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import networkx as nx

from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.gis.geometry import PolygonIndex, haversine_m, load_geojson, valid_wgs84
from emergency_health_access.gis.routing import routing_service

SCENARIO_ID = "candidate_centres"
CRS = "EPSG:4326"
NETWORK_CRS = "EPSG:32636"
SNAP_LIMIT_M = 500.0
SEARCH_CUTOFF_MIN = 120.0
THRESHOLDS = (10, 20, 30)
MAX_CANDIDATES = 100
PROPOSED_HEALTH_RADIUS_M = 2000.0

COVERAGE_MERGED = Path("data/processed/scenario_3")
COVERAGE_SNAPSHOT = Path("data/handoffs/scrum11")
CANDIDATE_FILE = Path("data/synthetic/Virtual_Strategic_Emergency_Center_Candidate_Zones.csv")
PLANNING_FILE = Path("data/processed/scenario_5/West_Bank_Planning_and_Site_Screening_Layers_GeoMOLG.geojson")

DEFAULT_WEIGHTS = {
    "additional_population": 0.40,
    "time_reduction": 0.25,
    "risk_benefit": 0.20,
    "planning": 0.15,
}
OSLO_SUITABLE = {"Area A", "Area B", "Area H1"}
OSLO_CAUTION = {"Area C", "Area H2"}
OSLO_EXCLUDED = {"Natural Reserves"}
LAND_COVER_EXCLUDED = {"Military Camps", "Colonies", "Water Bodies", "Sea and Ocean",
                       "Dump Site", "Salinas", "Salt Marshes"}
LAND_COVER_CAUTION = {"Forest", "Mineral Extraction Sites", "Bare Rock", "Beaches & Sand dunes",
                      "Halophytes", "Transitional Wood Land"}
PLANNING_SCORE = {"suitable": 1.0, "caution": 0.5}
HEALTH_FACILITY_TERMS = ("clinic", "health", "hospital")
EVIDENCE_IDS = ("planning_and_areas_abc", "community_population_2017",
                "road_network_osm_derived", "synthetic_candidate_zones")

WARNINGS = [
    "Indicative ranking only: candidates are not legally approved, available or construction-ready sites.",
    "Travel times are modelled estimates on the SCRUM-4 graph with assumed speeds; they are not live travel times.",
    "Population is the 2017 census value; communities without a 2017 value are counted but not added to population totals.",
    "Planning flags are a screening aid, not a legal, land-ownership or permit determination.",
]
LIMITATIONS = [
    "Each candidate is assessed alone, added to the SCRUM-11 provisional centres; candidates are not combined.",
    "Communities that SCRUM-11 could not snap to the road network are excluded and reported, not treated as covered.",
    "Road connection means a road node within the snap limit and reachable communities; it does not verify site access.",
    "Access risk enters the score only when community risk values are supplied by the caller. From Scenario 2 "
    "it is the share of supplied records predicted to have access difficulty, not a population estimate.",
    "Candidate zones come from a synthetic pre-screening file and carry its warning.",
]


# --------------------------------------------------------------------------- inputs

def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def _optional_float(value: str):
    return float(value) if value not in ("", None) else None


def _optional_int(value: str):
    return int(float(value)) if value not in ("", None) else None


@lru_cache(maxsize=4)
def load_coverage(root: str) -> dict:
    """Load SCRUM-11 community coverage, preferring the merged output over the snapshot."""
    root_path = Path(root)
    for directory, origin in ((COVERAGE_MERGED, "merged"), (COVERAGE_SNAPSHOT, "snapshot")):
        path = root_path / directory / "community_coverage.csv"
        if path.is_file():
            break
    else:
        raise ScenarioError("COVERAGE_UNAVAILABLE",
                            "SCRUM-11 community coverage output was not found.")
    communities = []
    for row in _read_csv(path):
        communities.append({
            "place_id": row["place_id"],
            "community_name": row["community_name"],
            "governorate": row["governorate"],
            "population_2017": _optional_int(row["population_2017"]),
            "longitude": float(row["longitude"]),
            "latitude": float(row["latitude"]),
            "node_id": _optional_int(row["candidate_node_id"]),
            "baseline_min": _optional_float(row["estimated_time_min"]),
            "coverage_band": row["coverage_band"],
        })
    summary_path = path.with_name("coverage_summary.json")
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    provenance_path = path.with_name("PROVENANCE.json")
    provenance = (json.loads(provenance_path.read_text(encoding="utf-8"))
                  if provenance_path.is_file() else None)
    return {
        "communities": communities,
        "source": {
            "task": "SCRUM-11",
            "origin": origin,
            "relative_path": path.relative_to(root_path).as_posix(),
            "metadata": summary.get("metadata", {}),
            "provenance": provenance,
        },
    }


def default_candidates(root: Path) -> list[dict]:
    rows = _read_csv(Path(root) / CANDIDATE_FILE)
    return [{
        "candidate_id": row["virtual_candidate_zone_id"],
        "name": row["community_name_en"],
        "governorate": row["governorate"],
        "longitude": float(row["longitude"]),
        "latitude": float(row["latitude"]),
        "source": "synthetic_candidate_zones",
        "source_warning": row["warning"],
    } for row in rows]


def _validate_candidates(candidates: Any) -> list[dict]:
    if not isinstance(candidates, list) or not candidates:
        raise ScenarioError("INVALID_CANDIDATE", "candidates must be a non-empty list.")
    if len(candidates) > MAX_CANDIDATES:
        raise ScenarioError("INVALID_CANDIDATE", f"At most {MAX_CANDIDATES} candidates are accepted.")
    seen, cleaned = set(), []
    for index, item in enumerate(candidates):
        if not isinstance(item, dict):
            raise ScenarioError("INVALID_CANDIDATE", f"candidates[{index}] must be an object.")
        candidate_id = str(item.get("candidate_id", "")).strip()
        if not candidate_id or candidate_id in seen:
            raise ScenarioError("INVALID_CANDIDATE", f"candidates[{index}] needs a unique candidate_id.")
        if item.get("crs", CRS) != CRS:
            raise ScenarioError("INVALID_COORDINATE", "Candidate coordinates must use EPSG:4326.")
        if not valid_wgs84(item.get("longitude"), item.get("latitude")):
            raise ScenarioError("INVALID_COORDINATE", f"candidates[{index}] has invalid WGS84 coordinates.")
        seen.add(candidate_id)
        cleaned.append({
            "candidate_id": candidate_id,
            "name": str(item.get("name") or candidate_id),
            "governorate": item.get("governorate"),
            "longitude": float(item["longitude"]),
            "latitude": float(item["latitude"]),
            "source": "caller_supplied",
            "source_warning": None,
        })
    return cleaned


def _validate_weights(weights: Any, has_risk: bool) -> tuple[dict, list[str]]:
    notes = []
    chosen = dict(DEFAULT_WEIGHTS)
    if weights is not None:
        if not isinstance(weights, dict) or not set(weights) <= set(DEFAULT_WEIGHTS):
            raise ScenarioError("INVALID_WEIGHTS",
                                f"weights may only use: {', '.join(DEFAULT_WEIGHTS)}.")
        for key, value in weights.items():
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not math.isfinite(value) or value < 0):
                raise ScenarioError("INVALID_WEIGHTS", f"weights.{key} must be a non-negative number.")
            chosen[key] = float(value)
    if not has_risk and chosen["risk_benefit"] > 0:
        chosen["risk_benefit"] = 0.0
        notes.append("No community risk values were supplied, so the risk-benefit weight was set to 0 "
                     "and the remaining weights were rescaled.")
    total = sum(chosen.values())
    if total <= 0:
        raise ScenarioError("INVALID_WEIGHTS", "At least one weight must be positive.")
    return {key: value / total for key, value in chosen.items()}, notes


def _resolve_risk(root: Path, community_risk: Any, communities: list[dict]) -> tuple[dict, list[str]]:
    if community_risk is None:
        return {}, []
    if not isinstance(community_risk, dict):
        raise ScenarioError("INVALID_RISK", "community_risk must map community IDs to values from 0 to 1.")
    from emergency_health_access.gis.access_risk import resolve_community

    known = {c["place_id"] for c in communities}
    resolved, unknown = {}, 0
    for key, value in community_risk.items():
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value) or not 0 <= value <= 1):
            raise ScenarioError("INVALID_RISK", f"community_risk[{key}] must be a number from 0 to 1.")
        place = resolve_community(root, str(key))
        if place is None or place["place_id"] not in known:
            unknown += 1
            continue
        resolved[place["place_id"]] = float(value)
    notes = [f"{unknown} community risk value(s) did not match an assessed community."] if unknown else []
    return resolved, notes


def community_risk_from_aggregate(result: dict) -> dict:
    """Convert a Scenario 2 community aggregate into community_risk input (unsuppressed only).

    Uses the share of records predicted to have access difficulty. Every model
    provides it, including the selected SVM, which returns no probability.
    """
    return {row["group_id"]: row["share_predicted_access_difficulty"]
            for row in result.get("rows", [])
            if result.get("aggregation_level") == "community" and not row["suppressed"]
            and row["share_predicted_access_difficulty"] is not None}


# --------------------------------------------------------------------------- network

def _snap(root: Path, longitude: float, latitude: float):
    service = routing_service(Path(root))
    x, y = service.projection.transform(longitude, latitude)
    node, point = min(service.nodes.items(), key=lambda item: (math.dist((x, y), item[1]), item[0]))
    return node, math.dist((x, y), point)


@lru_cache(maxsize=512)
def _times_to_node(root: str, node: int) -> dict:
    """Modelled minutes from every graph node to ``node`` (community-to-centre direction)."""
    graph = routing_service(Path(root)).graph
    return nx.single_source_dijkstra_path_length(
        graph.reverse(copy=False), node, cutoff=SEARCH_CUTOFF_MIN, weight="minutes")


# --------------------------------------------------------------------------- planning

@lru_cache(maxsize=2)
def _planning_indexes(path: str) -> dict:
    features = load_geojson(path)["features"]

    def by_type(kind):
        return [f for f in features if f["properties"].get("constraint_type") == kind]

    return {
        "oslo": PolygonIndex(by_type("jurisdiction_area")),
        "land_cover": PolygonIndex(by_type("land_cover")),
        "plan": PolygonIndex(by_type("spatial_development_plan")),
        "reserve_amendment": PolygonIndex(by_type("proposed_natural_reserve_amendment")),
        "proposed_health": [
            f for f in by_type("proposed_public_facility")
            if f.get("geometry", {}) and f["geometry"]["type"] == "Point"
            and any(t in str(f["properties"].get("FacilityType", "")).casefold()
                    for t in HEALTH_FACILITY_TERMS)
        ],
    }


def planning_check(root: Path, longitude: float, latitude: float) -> dict:
    """Screen a WGS84 point against GeoMOLG planning layers. Not a legal determination."""
    indexes = _planning_indexes(str(Path(root) / PLANNING_FILE))
    oslo_matches = indexes["oslo"].containing(longitude, latitude)
    oslo = [p.get("LandClassificationValue_English") for p in oslo_matches]
    oslo_ids = [p.get("planning_feature_id") for p in oslo_matches]
    cover = [p.get("LandCoverValue_English") for p in indexes["land_cover"].containing(longitude, latitude)]
    plans = [p.get("CommunityName_English") for p in indexes["plan"].containing(longitude, latitude)]
    amendments = indexes["reserve_amendment"].containing(longitude, latitude)
    nearby_health = []
    for feature in indexes["proposed_health"]:
        lon, lat = feature["geometry"]["coordinates"][:2]
        distance = haversine_m(longitude, latitude, lon, lat)
        if distance <= PROPOSED_HEALTH_RADIUS_M:
            nearby_health.append({
                "planning_feature_id": feature["properties"].get("planning_feature_id"),
                "facility_type": " ".join(str(feature["properties"].get("FacilityType", "")).split()),
                "straight_line_distance_m": round(distance, 1),
            })

    exclusions, cautions, notes = [], [], []
    if any(value in OSLO_EXCLUDED for value in oslo):
        exclusions.append("Inside a natural reserve polygon (GeoMOLG Oslo classification layer).")
    for value in cover:
        if value in LAND_COVER_EXCLUDED:
            exclusions.append(f"Land cover is '{value}'.")
        elif value in LAND_COVER_CAUTION:
            cautions.append(f"Land cover is '{value}'; site suitability needs review.")
    if not oslo:
        cautions.append("No Areas A/B/C polygon contains the point; jurisdiction is unclassified.")
    for value in oslo:
        if value in OSLO_CAUTION:
            cautions.append(f"{value}: building permits are typically constrained; verification required.")
    if amendments:
        cautions.append("Inside a proposed natural-reserve amendment polygon.")
    if plans:
        notes.append(f"Inside a spatial development guiding plan boundary ({', '.join(plans)}).")
    if nearby_health:
        notes.append(f"{len(nearby_health)} proposed public health facility point(s) within "
                     f"{PROPOSED_HEALTH_RADIUS_M:.0f} m; check for planned duplication.")
    status = "excluded" if exclusions else "caution" if cautions else "suitable"
    return {
        "status": status,
        "oslo_classification": sorted(set(oslo)) or None,
        "oslo_planning_feature_ids": oslo_ids,
        "land_cover": sorted(set(cover)) or None,
        "guiding_plans": plans,
        "proposed_health_facilities_nearby": nearby_health,
        "exclusions": exclusions,
        "cautions": cautions,
        "notes": notes,
        "source": "GeoMOLG planning and site screening layers (planning_and_areas_abc)",
    }


# --------------------------------------------------------------------------- ranking

def _benefits(communities, times, threshold, risk):
    newly_covered, improved, newly_reachable = [], [], []
    for community in communities:
        node = community["node_id"]
        candidate_time = times.get(node) if node is not None else None
        if candidate_time is None:
            continue
        baseline = community["baseline_min"]
        if (baseline is None or baseline > threshold) and candidate_time <= threshold:
            newly_covered.append(community)
        if baseline is None:
            newly_reachable.append(community)
        elif candidate_time < baseline - 1e-9:
            improved.append((community, baseline - candidate_time))
    population = sum(c["population_2017"] or 0 for c in newly_covered)
    weighted_minutes = sum(saved * c["population_2017"] for c, saved in improved
                           if c["population_2017"] is not None)
    risk_weighted = sum(risk[c["place_id"]] * c["population_2017"] for c in newly_covered
                        if c["place_id"] in risk and c["population_2017"] is not None)
    known_improved = [c["population_2017"] for c, _ in improved if c["population_2017"] is not None]
    return {
        "additional_population_covered": population,
        "newly_covered_communities": len(newly_covered),
        "newly_covered_unknown_population": sum(c["population_2017"] is None for c in newly_covered),
        "newly_covered_place_ids": [c["place_id"] for c in newly_covered],
        "communities_with_time_reduction": len(improved),
        "total_minutes_saved": round(sum(saved for _, saved in improved), 4),
        "max_minutes_saved": round(max((saved for _, saved in improved), default=0.0), 4),
        "population_weighted_minutes_saved": round(weighted_minutes, 2),
        "mean_minutes_saved_per_known_resident": (
            round(weighted_minutes / sum(known_improved), 4) if known_improved else 0.0),
        "newly_reachable_communities": len(newly_reachable),
        "risk_weighted_population_covered": round(risk_weighted, 2),
    }


def _explain(candidate, benefits, planning, components, threshold):
    lines = [
        f"Adds {benefits['additional_population_covered']:,} known 2017 residents in "
        f"{benefits['newly_covered_communities']} community(ies) within {threshold} min "
        f"({benefits['newly_covered_unknown_population']} with unknown population).",
        f"Reduces estimated time for {benefits['communities_with_time_reduction']} community(ies); "
        f"{benefits['population_weighted_minutes_saved']:,.0f} resident-minutes saved "
        f"(largest single reduction {benefits['max_minutes_saved']:.1f} min).",
    ]
    if benefits["newly_reachable_communities"]:
        lines.append(f"Makes {benefits['newly_reachable_communities']} community(ies) reachable that "
                     "SCRUM-11 found unreachable on the graph.")
    if benefits["risk_weighted_population_covered"]:
        lines.append(f"Risk-weighted residents newly covered: {benefits['risk_weighted_population_covered']:,.0f}.")
    lines.extend(planning["cautions"])
    lines.extend(planning["notes"])
    lines.append("Score parts: " + ", ".join(f"{k} {v:.3f}" for k, v in components.items()) + ".")
    return lines


def rank_candidates(root: Path, *, threshold_min: int = 30, limit: int = 10,
                    candidates: list | None = None, community_risk: dict | None = None,
                    weights: dict | None = None) -> dict:
    """Rank candidate zones by coverage gain, time reduction, access risk and planning screen."""
    root = Path(root)
    if threshold_min not in THRESHOLDS:
        raise ScenarioError("INVALID_THRESHOLD", "threshold_min must be 10, 20 or 30.")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_CANDIDATES:
        raise ScenarioError("INVALID_LIMIT", f"limit must be between 1 and {MAX_CANDIDATES}.")
    coverage = load_coverage(str(root))
    candidate_list = default_candidates(root) if candidates is None else _validate_candidates(candidates)
    assessed = [c for c in coverage["communities"]
                if c["coverage_band"] != "unassessed_snap_too_far" and c["node_id"] is not None]
    unassessed = len(coverage["communities"]) - len(assessed)
    risk, risk_notes = _resolve_risk(root, community_risk, assessed)
    normalized_weights, weight_notes = _validate_weights(weights, bool(risk))

    evaluated, excluded = [], []
    for candidate in candidate_list:
        node, snap_m = _snap(root, candidate["longitude"], candidate["latitude"])
        planning = planning_check(root, candidate["longitude"], candidate["latitude"])
        road = {"snap_node_id": node, "snap_distance_m": round(snap_m, 2), "snap_limit_m": SNAP_LIMIT_M}
        record = {**candidate, "road_connection": road, "planning": planning}
        if snap_m > SNAP_LIMIT_M:
            road["status"] = "not_connected"
            excluded.append({**record, "exclusion_reasons": [
                f"Nearest road node is {snap_m:.0f} m away (limit {SNAP_LIMIT_M:.0f} m)."]})
            continue
        times = _times_to_node(str(root), node)
        reachable = sum(1 for c in assessed if c["node_id"] in times)
        road.update(status="connected" if reachable else "isolated",
                    assessed_communities_reachable=reachable)
        if not reachable:
            excluded.append({**record, "exclusion_reasons": [
                "No assessed community can reach this road node within the search cutoff."]})
            continue
        if planning["status"] == "excluded":
            excluded.append({**record, "exclusion_reasons": planning["exclusions"]})
            continue
        evaluated.append({**record, "benefits": _benefits(assessed, times, threshold_min, risk)})

    maxima = {
        "additional_population": max((c["benefits"]["additional_population_covered"] for c in evaluated), default=0),
        "time_reduction": max((c["benefits"]["population_weighted_minutes_saved"] for c in evaluated), default=0),
        "risk_benefit": max((c["benefits"]["risk_weighted_population_covered"] for c in evaluated), default=0),
    }
    for candidate in evaluated:
        b = candidate["benefits"]
        raw = {
            "additional_population": b["additional_population_covered"],
            "time_reduction": b["population_weighted_minutes_saved"],
            "risk_benefit": b["risk_weighted_population_covered"],
        }
        normalized = {k: (raw[k] / maxima[k] if maxima[k] else 0.0) for k in raw}
        normalized["planning"] = PLANNING_SCORE[candidate["planning"]["status"]]
        components = {k: round(normalized_weights[k] * normalized[k], 4) for k in normalized_weights}
        candidate["score_components"] = components
        candidate["normalized_criteria"] = {k: round(v, 4) for k, v in normalized.items()}
        candidate["score"] = round(sum(components.values()), 4)
        candidate["explanation"] = _explain(candidate, b, candidate["planning"], components, threshold_min)
        candidate["recommendation_status"] = "indicative"

    evaluated.sort(key=lambda c: (-c["score"], -c["benefits"]["additional_population_covered"],
                                  c["candidate_id"]))
    for rank, candidate in enumerate(evaluated, start=1):
        candidate["rank"] = rank

    layer = {"type": "FeatureCollection", "features": [
        {"type": "Feature",
         "geometry": {"type": "Point", "coordinates": [c["longitude"], c["latitude"]]},
         "properties": {"candidate_id": c["candidate_id"], "name": c["name"],
                        "rank": c.get("rank"), "score": c.get("score"),
                        "status": "ranked_indicative" if "rank" in c else "excluded"}}
        for c in [*evaluated, *excluded]]}

    warnings = list(WARNINGS)
    if coverage["source"]["origin"] == "snapshot":
        warnings.append("SCRUM-11 is not merged yet; coverage gaps come from a recorded snapshot "
                        "(see coverage_source.provenance).")
    if unassessed:
        warnings.append(f"{unassessed} community point(s) were unassessed by SCRUM-11 "
                        "(no road node within its snap limit) and are excluded.")
    if candidates is None:
        warnings.append("Default candidates are synthetic pre-screening zones placed at community points.")
    warnings.extend(weight_notes + risk_notes)
    return {
        "scenario_id": SCENARIO_ID,
        "recommendation_status": "indicative",
        "threshold_min": threshold_min,
        "weights": {k: round(v, 4) for k, v in normalized_weights.items()},
        "weighting_method": ("Weighted sum of criteria scaled to 0-1 by the best evaluated candidate; "
                             "planning scores 1.0 (suitable) or 0.5 (caution); excluded candidates are not scored."),
        "ranked": evaluated[:limit],
        "ranked_total": len(evaluated),
        "excluded": excluded,
        "layer": layer,
        "crs": CRS,
        "network_crs": NETWORK_CRS,
        "units": {"time": "minutes", "distance": "metres", "population": "persons (2017)"},
        "travel_time_type": "estimated_modelled_not_live",
        "access_direction": "community_to_candidate",
        "coverage_source": coverage["source"],
        "communities": {"assessed": len(assessed), "unassessed": unassessed,
                        "with_risk_value": len(risk)},
        "evidence_dataset_ids": list(EVIDENCE_IDS),
        "warnings": warnings,
        "limitations": LIMITATIONS,
    }
