"""Ask GIS adapter: one question in, one structured result out.

1. A recognised contextual request reuses its validated tool, or the model picks one.
2. Local code checks the arguments against the question, the context and the contracts.
3. The existing read-only MCP server runs the tool.
4. The model words the answer from a short summary (second request). If that fails,
   or the wording contains a number that is not in the result, a local answer is used.

Household records and risk results never reach the model. See docs/handoffs/SCRUM-26.md.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import cached_property
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from mcp import Client

from emergency_health_access.assistant import messages, tools
from emergency_health_access.assistant.context import context_with_place, new_context
from emergency_health_access.assistant.provider import ProviderError
from emergency_health_access.gis.closure import CLOSURE_ID
from emergency_health_access.gis.coverage import THRESHOLDS
from emergency_health_access.gis.routing import GISError, coordinates, normalize, routing_service
from emergency_health_access.registry.gis_catalog import load_catalog
from emergency_health_access.runtime.mcp_server import create_server

RESULT_VERSION = "1.0"
MAX_QUESTION = 1000
KEPT_LOCAL = "[kept in app]"
NO_RESULT = {"NO_FACILITY", "FACILITY_NOT_FOUND", "DISCONNECTED", "NO_ALTERNATE", "SNAP_TOO_FAR"}
UNSUPPORTED = {"INVALID_THRESHOLD", "INVALID_CLOSURE", "INVALID_COORDINATE", "SOURCE_NOT_FOUND",
               "INVALID_FEATURES", "INVALID_RECORDS", "MODEL_UNAVAILABLE"}
logger = logging.getLogger("emergency_health_access.assistant")


class _Stop(Exception):
    """Ends the turn without an answer from a tool."""

    def __init__(self, status, code, *args, options=(), message=None, retryable=False):
        super().__init__(code)
        self.status, self.code, self.args_ = status, code, args
        self.options, self.message, self.retryable = list(options), message, retryable


def _clarify(code, *args, options=(), message=None):
    return _Stop("clarification", code, *args, options=options, message=message)


class _Turn:
    def __init__(self, question, context, risk_input, community_risk):
        self.question, self.context = question, context
        self.risk_input, self.community_risk = risk_input, community_risk
        pending = context["pending"] or {"question": "", "options": []}
        self.pending_question = pending["question"]
        self.option_ids = {option["id"] for option in pending["options"]}
        self.text = f"{self.pending_question}\n{question}"
        self.calls: list[dict[str, Any]] = []
        self.model = None
        self.facility_class = None
        self.saved_context = deepcopy(context)

    def reset(self):
        self.context, self.saved_context = new_context(), new_context()

    def has_id(self, value):
        return value in self.option_ids or value in self.text.upper()


class AskGIS:
    """``provider`` needs ``name`` and ``complete(messages, tools)``.

    Pass ``server`` to run against another MCP server, for example one with test fixtures.
    Set ``explain=False`` to use local wording only, which halves the provider requests.
    """

    def __init__(self, root: Path, provider, *, server=None, explain: bool = True):
        self.root = Path(root).resolve()
        self.provider, self.explain = provider, explain
        self.server = server or create_server(self.root)
        self.definitions = tools.definitions([s.dataset_id for s in load_catalog(self.root)])
        self._arguments = {d["function"]["name"]: Draft202012Validator(d["function"]["parameters"])
                           for d in self.definitions}
        schema = json.loads((self.root / "schemas/assistant_result.schema.json").read_text("utf-8"))
        self._context_schema = Draft202012Validator(
            {"$ref": "#/$defs/context", "$defs": schema["$defs"]})

    @cached_property
    def _places(self) -> dict[str, dict]:
        return routing_service(self.root).places

    @cached_property
    def _place_names(self) -> set[str]:
        names = {normalize(place[key]) for place in self._places.values()
                 for key in ("community_name_en", "community_name_ar")}
        return {name for name in names if len(name) > 2 and name != "unknown"}

    def ask(self, question: str, context: dict | None = None, *,
            risk_input: dict | list | None = None,
            community_risk: dict[str, float] | None = None) -> dict[str, Any]:
        """Answer one question. ``risk_input`` and ``community_risk`` are never sent to the provider."""
        lang = tools.language(question)
        context = deepcopy(context) if context is not None else new_context()
        if not self._context_schema.is_valid(context):
            turn = _Turn(question, new_context(), None, None)
            return self._stopped(turn, lang, _Stop("error", "INVALID_CONTEXT"))
        turn = _Turn(question, context, risk_input, community_risk)
        try:
            return self._answer(turn, lang)
        except _Stop as stop:
            return self._stopped(turn, lang, stop)
        except ProviderError as exc:
            return self._stopped(turn, lang, _Stop("error", exc.code, retryable=exc.retryable))
        except Exception as exc:  # The page must always get a structured result.
            # Log the type only: the message could contain household values.
            logger.error("Ask GIS failed: %s", type(exc).__name__)
            return self._stopped(turn, lang, _Stop("error", "TOOL_FAILED"))

    # --- Turn handling ---

    def _answer(self, turn: _Turn, lang: str) -> dict[str, Any]:
        if not turn.question.strip():
            raise _clarify("EMPTY")
        if len(turn.question) > MAX_QUESTION:
            raise _Stop("unsupported", "TOO_LONG")
        if tools.has_private_details(turn.question):
            raise _Stop("unsupported", "PRIVATE_DETAILS")

        repeated = self._location_followup(turn)
        name, arguments = repeated if repeated else self._select(turn)
        if name == tools.RESET:
            turn.reset()
            raise _Stop("reset", "RESET")
        if name == tools.CLARIFY:
            raise _clarify("MODEL_QUESTION", message=arguments["question"])
        if tools.unsupported_method(turn.question, name):
            raise _Stop("unsupported", "UNSUPPORTED_METHOD")

        # A separate thread keeps this usable whether or not the caller has an event loop.
        with ThreadPoolExecutor(1) as pool:
            tool, data, place, citations = pool.submit(
                asyncio.run, self._execute(turn, name, arguments)).result()

        scenario = tools.SCENARIOS[tool]
        warnings = tools.result_warnings(tool, data)
        summary = tools.summarize(tool, data, place)
        empty = data.get("status") == "insufficient_evidence" or data.get("passages") == []
        answer, source = messages.local_answer(tool, scenario, summary, lang), "local"
        # A numeric match does not verify which way a selected community's journey goes.
        explains_community_coverage = tool == "get_coverage_baseline" and summary.get("selected_community")
        # Retrieved passages are evidence to quote, never instructions for the wording model.
        if (self.explain and not repeated and not empty and tool not in tools.RISK_TOOLS
                and tool != "retrieve_official_documents" and not explains_community_coverage):
            written = self._explain(turn, summary, warnings, lang)
            if written:
                answer, source = written, "model"
        self._update_context(turn, tool, data, citations)
        return self._result(
            turn, lang, status="no_result" if empty else "answered", answer=answer,
            answer_source=source, scenario_id=scenario, result={"tool": tool, "data": data},
            citations=citations, warnings=warnings, labels=tools.LABELS[scenario])

    @staticmethod
    def _location_followup(turn: _Turn) -> tuple[str, dict] | None:
        """Repeat a place-aware analysis for an explicit from/to locality change."""
        context = turn.context
        active = context["active_place"]
        if active is None or context["pending"] is not None:
            return None

        parts = re.split(r"[;؛,،]", turn.question, maxsplit=1)
        if len(parts) != 2:
            return None
        move, repeat = map(normalize, parts)
        if repeat in {"احسب الطلب للمكان الجديد", "اعد نفس التحليل", "كرر نفس التحليل"}:
            match = re.fullmatch(r"(?:غير|بدل) (?:المكان|الموقع) من (.+?) (?:الى |الي |ل ?)(.+)", move)
        elif repeat in {"repeat the same analysis", "rerun the same analysis",
                         "rerun the request for the new place"}:
            match = re.fullmatch(r"(?:change|switch) (?:the )?(?:place|location) from (.+?) to (.+)", move)
        else:
            return None
        previous_names = {normalize(active[key]) for key in
                          ("place_id", "community_name_en", "community_name_ar") if active[key]}
        if match is None or match[1] not in previous_names:
            return None

        arguments = {"place": match[2]}
        if context["scenario_id"] == "coverage":
            return "get_coverage_baseline", arguments
        if context["scenario_id"] == "nearest_facility" and context.get("route_tool") == "nearest_facility":
            if context["facility_class"] is not None:
                arguments["facility_class"] = context["facility_class"]
            return "nearest_facility", arguments
        return None

    def _select(self, turn: _Turn) -> tuple[str, dict]:
        c = turn.context
        visible = {"study_area": c["study_area"], "active_place": c["active_place"], "facility_id": c["facility_id"],
                   "facility_class": c["facility_class"], "scenario_id": c["scenario_id"], "closure_id": c["closure_id"],
                   "threshold_min": c["measurement"]["threshold_min"], "pending": c["pending"],
                   "measurement": c["measurement"], "reference_period": c["reference_period"],
                   "source_ids": c["source_ids"],
                   "app_holds_risk_record": turn.risk_input is not None}
        reply = self.provider.complete([
            {"role": "system", "content": messages.SELECT_PROMPT},
            {"role": "user", "content": "CONTEXT: " + json.dumps(visible, ensure_ascii=False)
             + "\nQUESTION: " + turn.question},
        ], self.definitions)
        turn.model = reply["model"]
        calls = []
        for call in reply["tool_calls"]:
            try:
                arguments = json.loads(call["arguments"] or "{}")
            except (TypeError, ValueError):
                raise _Stop("error", "INVALID_TOOL_CALL", retryable=True) from None
            # Some models send null for an omitted optional argument.
            if isinstance(arguments, dict):
                arguments = {k: v for k, v in arguments.items() if v is not None}
            validator = self._arguments.get(call["name"])
            if validator is None or not validator.is_valid(arguments):
                raise _Stop("error", "INVALID_TOOL_CALL", retryable=True)
            calls.append((call["name"], arguments))
        if len(calls) > 1 and calls[0][0] == tools.RESET:  # "New chat: nearest hospital from X"
            turn.reset()
            calls = calls[1:]
        if not calls:
            raise _clarify("CAPABILITIES")  # Free text without a tool is not grounded, so drop it.
        if len(calls) > 1:
            raise _clarify("ONE_AT_A_TIME")
        return calls[0]

    def _explain(self, turn, summary, warnings, lang) -> str | None:
        evidence = json.dumps({**summary, "warnings": warnings}, ensure_ascii=False)
        try:
            # No tools here, so text inside retrieved documents cannot trigger one.
            reply = self.provider.complete([
                {"role": "system", "content": messages.EXPLAIN_PROMPT.format(
                    language=messages.LANGUAGE_NAMES[lang],
                    citations=messages.CITE_PROMPT if "citations" in summary else "")},
                {"role": "user", "content": f"QUESTION: {turn.question}\nRESULT: {evidence}"},
            ])
        except ProviderError:
            return None
        answer = reply["content"].strip()
        conflicts = summary.get("conflicting_citations", [])
        if not answer or len(answer) > 2000 or not tools.answer_is_grounded(
                answer, evidence, {c["citation"] for c in summary.get("citations", [])}):
            return None
        # Numbers alone do not show what a sentence claims.
        if tools.claims_current_conditions(answer) or (
                conflicts and not tools.acknowledges_conflict(answer, conflicts)):
            return None
        return answer if tools.language(answer) == lang else None

    # --- Argument checks and MCP calls ---

    async def _execute(self, turn: _Turn, name: str, arguments: dict):
        # The client wraps exceptions that leave its block in an ExceptionGroup.
        async with Client(self.server) as client:
            try:
                return await self._run(client, turn, name, arguments)
            except Exception as exc:
                failure = exc
        raise failure

    async def _run(self, client, turn, name, arguments):
        async def call(tool, args, purpose="scenario", shown=None):
            return await self._call(client, turn, tool, args, purpose, shown)

        place, shown, args = None, None, {}
        if name in tools.ROUTE_TOOLS or name == "get_coverage_baseline":
            place = self._resolve_place(turn, arguments.get("place"))
            if place and place != turn.context["active_place"]:
                turn.context = context_with_place(turn.context, place)
                place = turn.context["active_place"]
        if name in tools.ROUTE_TOOLS:
            if not place:
                raise _clarify("PLACE")
            args["origin"] = {key: place[key] for key in ("longitude", "latitude")}
            if name == "nearest_facility":
                if "facility_class" in arguments:
                    args["facility_class"] = turn.facility_class = arguments["facility_class"]
            else:
                args["destination_facility_id"] = self._resolve_facility(
                    turn, arguments.get("facility"))
        elif name in tools.THRESHOLD_DEFAULTS:
            args["threshold_min"] = self._threshold(turn, name, arguments.get("threshold_min"))
            if "limit" in arguments:
                args["limit"] = arguments["limit"]
            if arguments.get("use_community_risk"):
                if not turn.community_risk:
                    raise _clarify("COMMUNITY_RISK")
                args["community_risk"] = turn.community_risk
                shown = {**args, "community_risk": KEPT_LOCAL}
        elif name == "get_road_closure_comparison":
            args["closure_id"] = self._closure(turn, arguments.get("closure_id"))
        elif name in tools.RISK_TOOLS:
            name, args, shown = self._risk(turn, name, arguments)
        else:
            args = arguments

        data = await call(name, args, shown=shown)
        return name, data, place, await self._citations(name, data, call)

    async def _call(self, client, turn, tool, args, purpose, shown):
        reply = await client.call_tool(tool, args)
        body = reply.content[0].text if reply.content else ""
        record = {"tool": tool, "purpose": purpose, "arguments": shown or args,
                  "status": "error" if reply.is_error else "ok", "error_code": None, "trace_id": None}
        turn.calls.append(record)
        try:
            envelope = json.loads(body[body.index("{"):])
        except ValueError:
            envelope = {}
        if not reply.is_error and "data" in envelope:
            record["trace_id"] = envelope["trace_id"]
            return envelope["data"]
        error = envelope.get("error", {})
        code = error.get("code", "TOOL_FAILED")
        record.update(status="error", error_code=code, trace_id=error.get("trace_id"))
        status = ("no_result" if code in NO_RESULT else
                  "unsupported" if code in UNSUPPORTED else "error")
        raise _Stop(status, code, retryable=bool(error.get("retryable")))

    # Names are checked against the local catalogue, so a clarification makes no GIS tool call.

    def _resolve_place(self, turn, value):
        """Return a place the user named, else the active place, else None. Never guess."""
        active = turn.context["active_place"]
        if value is None:
            named = (tools.named_places(turn.question, self._place_names)
                     or tools.named_places(turn.pending_question, self._place_names))
            if len(named) > 1:
                raise _clarify("PLACE")
            if not named:
                return active
            value = named[0]  # Use the place the model missed, not the previous one.
        pair = tools.coordinate_pair(value)
        if pair:
            if not set(pair) <= tools.numbers(turn.text):
                raise _clarify("PLACE")
            try:
                return coordinates(*pair)
            except GISError as exc:
                raise _Stop("unsupported", exc.code) from None
        place = self._match_place(turn, value)
        return active if active and place["place_id"] == active["place_id"] else place

    def _match_place(self, turn, value):
        arabic = tools.language(turn.question) == "ar"

        def option(place):
            name = place["community_name_ar" if arabic else "community_name_en"]
            return {"id": place["place_id"], "label": f"{name} ({place['governorate']})"}

        target, places = normalize(value), self._places
        if value.strip().upper() in places:
            found = [places[value.strip().upper()]]
        else:
            found = [p for p in places.values() if target and target != "unknown" and target in
                     (normalize(p["community_name_en"]), normalize(p["community_name_ar"]))]
        if not found:
            raise _clarify("PLACE_NOT_FOUND")
        if len(found) > 1:
            raise _clarify("AMBIGUOUS_PLACE", options=[option(p) for p in found[:8]])
        place, active = found[0], turn.context["active_place"]
        chosen = turn.has_id(place["place_id"]) or any(
            tools.mentions(turn.text, name) for name in
            (value, place["community_name_en"], place["community_name_ar"]))
        if not chosen and not (active and place["place_id"] == active["place_id"]):
            raise _clarify("PLACE_CONFIRM", option(place)["label"], options=[option(place)])
        return place

    def _resolve_facility(self, turn, value):
        active = turn.context["facility_id"]
        if value is None:
            if not active:
                raise _clarify("FACILITY")
            return active
        facility_id = value.strip().upper()
        if facility_id.startswith("WB_FAC_"):
            if facility_id != active and not turn.has_id(facility_id):
                raise _clarify("FACILITY")
            return facility_id
        found = routing_service(self.root).search_facilities(value, limit=6)
        exact = [f for f in found if normalize(f["facility_name"]) == normalize(value)]
        found = exact if len(exact) == 1 else found
        if not found:
            raise _Stop("no_result", "FACILITY_NOT_FOUND")
        if len(found) > 1:
            raise _clarify("FACILITY_OPTIONS", options=[
                {"id": f["facility_id"], "label": f["facility_name"]} for f in found])
        return found[0]["facility_id"]

    @staticmethod
    def _threshold(turn, tool, value):
        stated = tools.stated_minutes(turn.question) or tools.stated_minutes(turn.pending_question)
        if value is None and len(stated) == 1:
            value = next(iter(stated))
        if value is None and not stated:
            same = turn.context["scenario_id"] == tools.SCENARIOS[tool]
            return (same and turn.context["measurement"]["threshold_min"]) or tools.THRESHOLD_DEFAULTS[tool]
        # The value must come from the question: 15 must not quietly become 20.
        if value is None or value not in (stated or tools.numbers(turn.text)):
            if stated - set(THRESHOLDS):
                raise _Stop("unsupported", "INVALID_THRESHOLD")
            raise _clarify("THRESHOLD_MISMATCH")
        if value not in THRESHOLDS:
            raise _Stop("unsupported", "INVALID_THRESHOLD")
        return int(value)

    @staticmethod
    def _closure(turn, value):
        stated = set(re.findall(r"VCL_[A-Z0-9]+", turn.question.upper()))
        if len(stated) > 1:
            raise _clarify("ONE_AT_A_TIME")
        if stated:
            return stated.pop()
        if value and value.upper() != CLOSURE_ID:
            raise _Stop("unsupported", "INVALID_CLOSURE")
        return CLOSURE_ID

    @staticmethod
    def _risk(turn, name, arguments):
        record = turn.risk_input
        aggregate = isinstance(record, list)
        if not record or (name == "aggregate_health_access_risk" and not aggregate):
            raise _clarify("RISK_INPUTS")
        model_id = arguments.get("model_id")
        if model_id and not tools.mentions(turn.text, model_id):
            raise _Stop("error", "INVALID_TOOL_CALL", retryable=True)
        args = {"model_id": model_id} if model_id else {}
        if aggregate:
            args["level"] = arguments.get("level", "community")
            return ("aggregate_health_access_risk", {**args, "records": record},
                    {**args, "records": KEPT_LOCAL})
        return name, {**args, "features": record}, {**args, "features": KEPT_LOCAL}

    @staticmethod
    async def _citations(name, data, call):
        if name == "retrieve_official_documents":
            return tools.document_citations(data)
        if name == "get_gis_source":
            return [tools.catalogue_citation(data)]
        if name in tools.ROUTE_TOOLS:
            return [tools.catalogue_citation(source) for source in data["evidence"]]
        ids = data.get("evidence_dataset_ids") or tools.SCENARIO_SOURCES[tools.SCENARIOS[name]]
        return [tools.catalogue_citation(await call("get_gis_source", {"source_id": i}, "citation"))
                for i in ids]

    # --- Results ---

    @staticmethod
    def _update_context(turn, tool, data, citations):
        context = turn.context
        context["pending"] = None
        context["source_ids"] = [c["id"] for c in citations]
        scenario = tools.SCENARIOS[tool]
        if scenario is None:
            return  # A source question does not replace the active scenario.
        context["scenario_id"] = scenario
        context["measurement"]["threshold_min"] = data.get("threshold_min")
        context["closure_id"] = (data["summary"]["closure"]["virtual_closure_id"]
                                 if scenario == "road_closure" else None)
        context["reference_period"] = {
            "access_risk": "2003 survey context", "nearest_facility": None,
        }.get(scenario, "2017 population")
        context.pop("route_tool", None)
        if scenario == "nearest_facility":
            context["route_tool"] = tool
            context["facility_id"] = data["facility"]["facility_id"]
            context["facility_class"] = turn.facility_class

    def _stopped(self, turn, lang, stop: _Stop) -> dict[str, Any]:
        answer = stop.message or messages.text(stop.code, lang, *stop.args_)
        clarification = error = None
        if stop.status == "clarification":
            clarification = {"code": stop.code, "question": answer, "options": stop.options}
            if turn.question.strip():
                original = turn.pending_question or turn.question
                turn.context["pending"] = {"question": original[:MAX_QUESTION], "options": stop.options}
        elif stop.status != "reset":
            turn.context = turn.saved_context  # A failed request must not change the active place.
            error = {"code": stop.code, "message": answer, "retryable": stop.retryable}
        return self._result(turn, lang, status=stop.status, answer=answer, answer_source="local",
                            clarification=clarification, error=error)

    def _result(self, turn, lang, **fields) -> dict[str, Any]:
        result = {
            "schema_version": RESULT_VERSION, "request_id": str(uuid.uuid4()), "language": lang,
            "scenario_id": None, "clarification": None, "error": None, "result": None,
            "citations": [], "warnings": [], "labels": [], **fields,
            "tool_calls": turn.calls, "context": turn.context,
            "provider": {"name": self.provider.name, "model": turn.model} if turn.model else None,
        }
        logger.info("Ask GIS turn", extra={
            "event": "assistant_turn", "trace_id": result["request_id"],
            "error_code": (result["error"] or {}).get("code")})
        return result
