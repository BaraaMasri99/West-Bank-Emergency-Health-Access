"""Route supported English and Arabic GIS requests to scenario handlers."""
import re

from emergency_health_access.gis.routing import FACILITY_CLASSES, GISError, normalize

SCENARIOS = {
    "nearest_facility": "Nearest emergency facility",
    "access_risk": "Historical health-access risk",
    "coverage": "Emergency coverage gaps",
    "road_closure": "Road closure comparison",
    "candidate_centres": "Candidate emergency centres",
}
TERMS = {
    "road_closure": ("road closure", "road closed", "detour", "اغلاق الطريق", "طريق مغلق", "تحويلة"),
    "candidate_centres": ("candidate", "new emergency center", "new emergency centre", "مركز جديد", "موقع مقترح"),
    "access_risk": ("risk", "difficulty", "مخاطر", "صعوبة الوصول"),
    "coverage": ("coverage", "uncovered", "التغطية", "تغطية"),
}
SOURCES = {
    "road_closure": ("dated_access_obstacles", "road_network_osm_derived"),
    "candidate_centres": ("planning_and_areas_abc", "road_network_osm_derived"),
    "access_risk": ("pcbs_ahss_2003_metadata", "community_population_2017"),
    "coverage": ("community_population_2017", "community_boundaries_2017"),
}
_LOCATION = re.compile(r"(?:\b(?:from|near|in|at|to)\b|(?<!\w)(?:من|قرب|في)(?!\w))\s+(.+)",
                       flags=re.IGNORECASE)
_ROUTE_WORDS = ("nearest", "closest", "route", "اقرب", "مسار")
_FACILITY_TERMS = {
    "hospital": ("hospital", "مستشفى"),
    "clinic": ("clinic", "عيادة"),
    "ambulance_center": ("ambulance", "اسعاف"),
    "emergency_center": ("emergency center", "emergency centre", "مركز طوارئ"),
}


def contains(text, term):
    return f" {normalize(term)} " in f" {text} "


def dispatch(service, query, *, origin=None, facility_class=None, handlers=None):
    text = normalize(query)
    if not text:
        raise GISError("INVALID_QUERY", "Enter a locality or a GIS scenario request.")
    matches = [scenario for scenario, terms in TERMS.items()
               if any(contains(text, term) for term in terms)]
    if len(matches) > 1:
        raise GISError("AMBIGUOUS_SCENARIO", "Request one GIS scenario at a time.")
    if matches:
        scenario = matches[0]
        handler = (handlers or {}).get(scenario)
        if handler:
            return {"status": "complete", "evidence": service.evidence(SOURCES[scenario]),
                    **handler({"query": query, "origin": origin}), "scenario_id": scenario}
        return {
            "scenario_id": scenario, "status": "awaiting_backend",
            "evidence": service.evidence(SOURCES[scenario]), "rows": [], "layers": [],
        }

    if facility_class is None:
        facility_class = next((f for f in FACILITY_CLASSES
                               if any(contains(text, term) for term in _FACILITY_TERMS[f])), None)
    is_route = any(contains(text, term) for term in _ROUTE_WORDS)
    location = _LOCATION.search(query) if is_route else None
    if location:
        origin = service.resolve_place(location.group(1).strip(" .!?؟"))
    elif origin is None or not is_route:
        origin = service.resolve_place(query.strip(" .!?؟"))
    return {"scenario_id": "nearest_facility", "status": "complete",
            "route": service.nearest_facility(origin, facility_class)}
