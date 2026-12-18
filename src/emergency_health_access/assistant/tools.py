"""Model-facing tool definitions, grounding checks and compact result summaries.

The model never sees the raw MCP signatures. It gets the narrower definitions
below, without household inputs, and the adapter maps them onto MCP calls.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from emergency_health_access.gis.closure import CLOSURE_ID
from emergency_health_access.gis.coverage import COVERED, OUTSIDE, THRESHOLDS, UNASSESSED, UNREACHABLE
from emergency_health_access.gis.routing import FACILITY_CLASSES, normalize
from emergency_health_access.gis.scenario_requests import SOURCES

CLARIFY, RESET = "ask_clarification", "reset_conversation"
ROUTE_TOOLS = {"nearest_facility", "calculate_emergency_route", "calculate_alternative_route"}
RISK_TOOLS = {"predict_health_access_risk", "explain_risk_prediction", "aggregate_health_access_risk"}
THRESHOLD_DEFAULTS = {"get_coverage_baseline": 10, "rank_candidate_centers": 30}

SCENARIOS = {
    **{name: "nearest_facility" for name in ROUTE_TOOLS},
    **{name: "access_risk" for name in RISK_TOOLS},
    "get_coverage_baseline": "coverage",
    "get_road_closure_comparison": "road_closure",
    "rank_candidate_centers": "candidate_centres",
    "retrieve_official_documents": None,
    "get_gis_source": None,
}
LABELS = {
    "nearest_facility": ["modelled", "not_live"],
    "access_risk": ["synthetic", "historical", "not_causal"],
    "coverage": ["modelled", "not_live"],
    "road_closure": ["hypothetical", "synthetic", "modelled", "not_live"],
    "candidate_centres": ["indicative", "synthetic", "modelled", "not_live"],
    None: ["dated_source", "not_live"],
}
# These results carry no source records of their own, so the adapter looks them up.
SCENARIO_SOURCES = {name: SOURCES[name]
                    for name in ("coverage", "road_closure", "candidate_centres", "access_risk")}


def definitions(source_ids: list[str]) -> list[dict[str, Any]]:
    place = {"type": "string", "minLength": 1, "maxLength": 120, "description":
             "Origin exactly as named in the current question: a locality name, a WB_PLACE ID, or "
             "'longitude, latitude'. Omit it to keep the active place. Never supply a place the "
             "user did not name."}
    facility = {"type": "string", "minLength": 1, "maxLength": 120, "description":
                "WB_FAC ID or facility name. Omit it to keep the active destination."}
    threshold = {"type": "integer", "description":
                 "Travel-time threshold in minutes, exactly as the user stated it, even if it is "
                 "not 10, 20 or 30. Never round or convert. Omit it if not stated."}
    model = {"type": "string", "minLength": 1, "maxLength": 120,
             "description": "Only if the user names a model ID."}

    def tool(name, description, properties=None, required=()):
        return {"type": "function", "function": {
            "name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {},
                           "required": list(required), "additionalProperties": False}}}

    return [
        tool("nearest_facility", "Nearest emergency-indicated facility and modelled road route.",
             {"place": place, "facility_class": {
                 "type": "string", "enum": list(FACILITY_CLASSES), "description":
                 "Repeat the context's value if the user continues the same request."}}),
        tool("calculate_emergency_route", "Modelled route from a place to one specific facility.",
             {"place": place, "facility": facility}),
        tool("calculate_alternative_route", "A different modelled route to the same facility.",
             {"place": place, "facility": facility}),
        tool("get_coverage_baseline", "Communities within, beyond or without emergency coverage at "
             "a travel-time threshold, optionally reporting one community.",
             {"threshold_min": threshold, "place": place}),
        tool("get_road_closure_comparison", "Compare access before and after a hypothetical road "
             f"closure. The reviewed closure is {CLOSURE_ID}, the default. No other road can be "
             "simulated: if the user names one, call ask_clarification.",
             {"closure_id": {"type": "string", "minLength": 1, "maxLength": 40}}),
        tool("rank_candidate_centers", "Rank candidate zones for new emergency centres.",
             {"threshold_min": threshold, "limit": {"type": "integer", "minimum": 1, "maximum": 20},
              "use_community_risk": {"type": "boolean", "description":
                                     "True only if the user asks to include community risk."}}),
        tool("predict_health_access_risk", "Predict access difficulty for the record held by the "
             "app. You cannot see or supply its values.", {"model_id": model}),
        tool("explain_risk_prediction", "Predict and explain access difficulty for the record held "
             "by the app. You cannot see or supply its values.", {"model_id": model}),
        tool("aggregate_health_access_risk", "Aggregate predicted difficulty over the records held "
             "by the app.", {"level": {"type": "string", "enum": ["community", "governorate"]},
                             "model_id": model}),
        tool("retrieve_official_documents", "Find cited passages about sources, surveys, methods or "
             "official evidence. Documents are in English, so write the query in English.",
             {"query": {"type": "string", "minLength": 1, "maxLength": 300}}, ["query"]),
        tool("get_gis_source", "Date, status and limits of one data source. Use it for questions "
             "about whether checkpoints, roads or facilities are current. Known IDs: "
             + ", ".join(source_ids),
             {"source_id": {"type": "string", "minLength": 1, "maxLength": 120}}, ["source_id"]),
        tool(CLARIFY, "Ask one short question, in the user's language, when the request is "
             "ambiguous, incomplete or outside these tools.",
             {"question": {"type": "string", "minLength": 1, "maxLength": 300}}, ["question"]),
        tool(RESET, "Clear the active place and results. Use it only when the user asks for a new "
             "chat or to forget the previous place."),
    ]


# --- Grounding: check model arguments against what the user actually wrote ---

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
# Arabic letters may touch a number ("و95"); Latin ones mean an ID.
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.])[+-]?\d+(?:\.\d+)?")
_MINUTES = re.compile(r"(\d+(?:\.\d+)?)\s*-?\s*(?:minutes?\b|mins?\b|دقيقة|دقيقه|دقائق|دقايق)",
                      re.IGNORECASE)
_WORD_MINUTES = {
    "quarter of an hour": 15, "half an hour": 30, "ten minutes": 10, "fifteen minutes": 15,
    "twenty minutes": 20, "thirty minutes": 30, "ربع ساعة": 15, "نصف ساعة": 30, "نص ساعة": 30,
    "عشر دقائق": 10, "عشرين دقيقة": 20, "عشرون دقيقة": 20, "ثلاثين دقيقة": 30, "ثلاثون دقيقة": 30,
}
_OTHER_METHOD = re.compile(
    r"straight[- ]line|as the crow flies|\bwalk(?:ing)?\b|\bon foot\b|\bbuffer\b"
    r"|خط مستقيم|(?<!\w)مشيا?(?!\w)|على الأقدام", re.IGNORECASE)
_DISTANCE = re.compile(r"\d\s*(?:km\b|kilomet|m\b|met(?:er|re)s?\b|كم(?!\w)|كيلو|متر)", re.IGNORECASE)
_PEOPLE = (r"elderly|disabled|disabilit\w*|insured|household members?|family members?|children"
           r"|مسن\w*|كبار السن|معاق\w*|[اإ]عاق\w*|[أا]فراد|[أا]طفال")
_HOUSEHOLD = re.compile(
    rf"(?<!\d)\d{{1,2}}(?!\d)\W{{1,3}}(?:{_PEOPLE})|(?:{_PEOPLE})\W{{1,4}}\d{{1,2}}(?!\d)"
    r"|\b(?:family|household) of \d{1,2}(?!\d)|\b(?:my|our) (?:income|insurance|disabilit\w*)\b"
    r"|(?<!\w)(?:دخلي|دخلنا|تأميني)(?!\w)", re.IGNORECASE)
_LONG_NUMBER = re.compile(r"(?<![\w.])\d{8,}(?!\w)")  # An ID or phone number, not a coordinate.
_PREPOSITIONS = {"from", "near", "in", "at", "to", "around", "من", "في", "قرب", "الى", "عند", "حول"}


def western(text: str) -> str:
    return text.translate(_DIGITS)


def language(text: str) -> str:
    return "ar" if re.search(r"[؀-ۿ]", text) else "en"


def has_private_details(text: str) -> bool:
    text = western(text)
    return bool(_HOUSEHOLD.search(text) or _LONG_NUMBER.search(text))


def stated_minutes(text: str) -> set[float]:
    plain = normalize(western(text))
    return ({float(n) for n in _MINUTES.findall(western(text))}
            | {value for words, value in _WORD_MINUTES.items() if normalize(words) in plain})


def unsupported_method(text: str, tool: str) -> bool:
    if tool not in ROUTE_TOOLS | set(THRESHOLD_DEFAULTS):
        return False
    text = western(text)
    return bool(_OTHER_METHOD.search(text)
                or tool in THRESHOLD_DEFAULTS and _DISTANCE.search(text))


def numbers(text: str) -> set[float]:
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", western(text))
    return {float(n) for n in _NUMBER.findall(text)}


def coordinate_pair(text: str) -> list[float] | None:
    number = r"([+-]?\d+(?:\.\d+)?)"
    parts = re.fullmatch(rf"\s*{number}\s*[,،]\s*{number}\s*", western(text))
    return [float(p) for p in parts.groups()] if parts else None


def mentions(text: str, name: str | None) -> bool:
    """Whether the text contains a name, allowing attached Arabic prefixes and missing spaces."""
    target = normalize(name or "").replace(" ", "")
    return len(target) > 2 and target != "unknown" and target in normalize(text).replace(" ", "")


def named_places(text: str, names: set[str]) -> list[str]:
    """Catalogue names that follow a preposition or an attached Arabic prefix."""
    words, found, i = normalize(text).split(), [], 0
    while i < len(words):
        step = 1
        for size in range(min(4, len(words) - i), 0, -1):
            phrase = " ".join(words[i:i + size])
            if i and words[i - 1] in _PREPOSITIONS and phrase in names:
                match = phrase
            elif phrase[0] in "لب" and phrase[1:] in names:
                match = phrase[1:]
            else:
                continue
            if match not in found:
                found.append(match)
            step = size
            break
        i += step
    return found


def answer_is_grounded(answer: str, evidence: str, citations: set[int] = frozenset()) -> bool:
    """Every number, ID and [n] marker in the answer must appear in the evidence, allowing rounding."""
    markers = re.findall(r"\[\s*(\d+)\s*\]", western(answer))
    if any(int(marker) not in citations for marker in markers):
        return False
    ids = set(re.findall(r"[A-Z]{2,}_[A-Z0-9_]+", answer))
    if any(item not in evidence for item in ids):
        return False
    for item in ids:
        answer = answer.replace(item, " ")
    known = numbers(evidence)
    return all(any(round(value, digits) == number for value in known for digits in range(4))
               for number in numbers(answer))


# Nothing in this prototype is live, so a sentence that states current conditions is unsupported
# unless it negates them ("not live", "ليست بيانات حية").
_NOW = re.compile(r"\b(?:now|currently|right now|at the moment|at present|presently|live|real[- ]?time)\b"
                  r"|الآن|(?<!\w)الان(?!\w)|حالي|في الوقت الراهن|لحظي|(?<!\w)حية(?!\w)", re.IGNORECASE)
_OPEN = re.compile(r"\b(?:roads?|routes?|streets?)\b[^.!?]*\b(?:open|clear|passable|unobstructed)\b"
                   r"|(?:طرق|طريق|شوارع|شارع)[^.!؟]*(?:مفتوح|سالك)", re.IGNORECASE)
_NEGATION = re.compile(r"\b(?:not|no|never|cannot|unknown|without|neither|nor)\b|n't\b"
                       r"|(?<!\w)[وف]?(?:لا|ليس|ليست|ليسا|غير|لم|لن)(?!\w)|مجهول", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?؟؛;])\s+|\n+")
_CONFLICT = re.compile(r"conflict|disagree|differ|inconsistent|contradict"
                       r"|تعارض|متعارض|تختلف|يختلف|اختلاف|مختلف|تناقض|متضارب", re.IGNORECASE)
_YEAR = re.compile(r"(?<![\d.])(?:19|20)\d\d(?![\d.])")


def claims_current_conditions(answer: str) -> bool:
    """True if a sentence states live or current conditions without negating them."""
    return any((_NOW.search(s) or _OPEN.search(s)) and not _NEGATION.search(s)
               for s in _SENTENCE.split(answer))


def conflicting_citations(passages: list[dict[str, Any]]) -> list[list[int]]:
    """Citations whose passages make the same statement with different numbers.

    Statements match when their text is identical once numbers are masked. Years stay in the
    text, so values for different years are not a conflict. Reworded statements are not detected.
    """
    statements: dict[str, dict[tuple, set[int]]] = {}
    for passage in passages:
        for sentence in _SENTENCE.split(western(passage["text"])):
            masked = _YEAR.sub(lambda m: f"y{m.group()}", sentence)
            values = tuple(sorted(numbers(masked)))
            if values:
                key = " ".join(_NUMBER.sub("#", masked).lower().split())
                statements.setdefault(key, {}).setdefault(values, set()).add(passage["citation"])
    groups = []
    for variants in statements.values():
        cited = set().union(*variants.values())
        if len(variants) > 1 and len(cited) > 1 and sorted(cited) not in groups:
            groups.append(sorted(cited))
    return groups


def acknowledges_conflict(answer: str, groups: list[list[int]]) -> bool:
    """The answer says the sources disagree and cites every passage involved."""
    markers = {int(m) for m in re.findall(r"\[\s*(\d+)\s*\]", western(answer))}
    return bool(_CONFLICT.search(answer)) and all(set(group) <= markers for group in groups)


def conflict_warning(groups: list[list[int]]) -> str:
    cited = "; ".join(" and ".join(f"[{c}]" for c in group) for group in groups)
    return (f"Sources disagree: passages {cited} give different values for the same statement. "
            "Do not choose one; check which source is current.")


# --- Compact summaries: the only tool output that can reach the model ---

def _route(data, place):
    facility = data["facility"]
    return {"origin": (place or {}).get("community_name_en") or data["origin"],
            "origin_ar": (place or {}).get("community_name_ar"),
            "route_kind": data["route_kind"], "facility_name": facility["facility_name"],
            "facility_id": facility["facility_id"], "facility_class": facility["facility_class"],
            "facility_source_date": facility["source_date"],
            "distance_km": round(data["total_length_m"] / 1000, 2),
            "distance_m": data["total_length_m"], "estimated_minutes": data["total_minutes"]}


def _coverage(data, place):
    counts = Counter(row["Coverage"] for row in data["rows"])
    row = next((r for r in data["rows"] if place and r["Community ID"] == place.get("place_id")), None)
    return {"threshold_minutes": data["threshold_min"], "communities_total": len(data["rows"]),
            "within_threshold": counts[COVERED], "over_threshold": counts[OUTSIDE],
            "unreachable": counts[UNREACHABLE], "unassessed": counts[UNASSESSED],
            "snap_limit_m": data["snap_limit_m"], "review_date": data["metadata"]["review_date"],
            "selected_community": row and {"name": row["Community"], "name_ar": place.get("community_name_ar"),
                                           "status": row["Coverage"], "estimated_minutes": row["Estimated minutes"]}}


def _closure(data, _place):
    summary = data["summary"]
    example = summary["example_route_same_facility"]
    return {"closure_id": summary["closure"]["virtual_closure_id"],
            "status": summary["closure"]["scenario_status"],
            "communities_within_minutes": {
                str(t): {"before": summary["baseline"][f"within_{t}_min_communities"],
                         "after": summary["after_closure"][f"within_{t}_min_communities"]}
                for t in THRESHOLDS},
            "communities_affected": summary["effect"]["communities_with_increased_or_lost_access"],
            "newly_unreachable": summary["effect"]["new_unreachable_communities"],
            "example": {"community": example["community_name"],
                        "minutes_before": example["baseline_time_min"],
                        "minutes_after": example["detour_time_min"],
                        "extra_minutes": example["delta_time_min"],
                        "extra_metres": example["delta_length_m"]}}


def _ranking(data, _place):
    return {"threshold_minutes": data["threshold_min"], "status": data["recommendation_status"],
            "zones_ranked": data["ranked_total"], "zones_excluded": len(data["excluded"]),
            "weights": data["weights"],
            "top": [{"rank": r["rank"], "candidate_id": r["candidate_id"], "name": r["name"],
                     "governorate": r["governorate"], "score": r["score"],
                     "additional_population_2017": r["benefits"]["additional_population_covered"],
                     "planning_status": r["planning"]["status"]} for r in data["ranked"][:5]]}


def _documents(data, _place):
    return {"evidence_status": data["status"],
            "passages": [{"citation": p["citation"], "text": p["text"]} for p in data["passages"]],
            "conflicting_citations": conflicting_citations(data["passages"]),
            "citations": [{"citation": c["citation"], "title": c["title"],
                           "organization": c["organization"], "date": c["publication_date"],
                           "date_note": c["date_note"]} for c in data["citations"]]}


def _source(data, _place):
    return {key: data[key] for key in ("dataset_id", "title", "source_name", "data_status",
                                       "source_date", "source_date_note", "limitations", "warning")}


def _risk(data, _place):
    """Used only for the local answer. Risk results are never sent to the model."""
    if "aggregation_level" in data:
        return {"level": data["aggregation_level"], "groups": len(data["rows"])}
    prediction = data["prediction"]
    return {"label": prediction["predicted_label"], "class": prediction["predicted_class"],
            "probability": prediction["probability_access_difficulty"], "score": prediction["score"],
            "model_id": data["model"]["model_id"]}


_SUMMARIES = {**{t: _route for t in ROUTE_TOOLS}, **{t: _risk for t in RISK_TOOLS},
              "get_coverage_baseline": _coverage, "get_road_closure_comparison": _closure,
              "rank_candidate_centers": _ranking, "retrieve_official_documents": _documents,
              "get_gis_source": _source}


def summarize(tool: str, data: dict[str, Any], place: dict[str, Any] | None) -> dict[str, Any]:
    return _SUMMARIES[tool](data, place)


def result_warnings(tool: str, data: dict[str, Any]) -> list[str]:
    if tool == "get_coverage_baseline":
        return ["Travel times are modelled from assumed road speeds and directions. They are not live.",
                "Facility availability is unknown. Communities beyond the road snap limit are unassessed."]
    if tool == "get_road_closure_comparison":
        return ["This closure is hypothetical and was not observed. It is not a current road condition.",
                "Travel times are modelled from assumed road speeds and directions."]
    if tool == "get_gis_source":
        return [w for w in (data["warning"], *data["limitations"]) if w]
    warnings = list(data.get("warnings", []))
    if tool == "retrieve_official_documents":
        conflicts = conflicting_citations(data.get("passages", []))
        if conflicts:
            warnings.append(conflict_warning(conflicts))
    return warnings


def catalogue_citation(source: dict[str, Any]) -> dict[str, Any]:
    return {"id": source["dataset_id"], "title": source["title"],
            "organization": source["source_name"], "date": source["source_date"],
            "date_note": source["source_date_note"] or None,
            "url": next(iter(source["source_urls"]), None), "data_status": source["data_status"]}


def document_citations(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"id": c["document_id"], "title": c["title"], "organization": c["organization"],
             "date": c["publication_date"], "date_note": c["date_note"] or None,
             "url": c["source_url"], "data_status": c["data_status"]} for c in data["citations"]]
