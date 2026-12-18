"""Streamlit controls for the validated Ask GIS adapter."""
import json
import re
import subprocess
from html import escape
from urllib.parse import urlsplit

import streamlit as st

from emergency_health_access.assistant import (
    AskGIS, OpenRouterProvider, ProviderConfig, context_with_place, new_context,
)
from emergency_health_access.assistant.adapter import MAX_QUESTION
from emergency_health_access.assistant.messages import text
from emergency_health_access.assistant.provider import ProviderError
from emergency_health_access.assistant.tools import language
from emergency_health_access.gis.access_risk import FIXTURE_EXAMPLES

CONTEXT = "gis_ask_context"
TURN = "gis_ask_turn"
RESULT = "gis_result"

LABELS = {
    "modelled": "Modelled estimate", "not_live": "Historical or estimated data",
    "synthetic": "Synthetic inputs", "historical": "Historical context",
    "hypothetical": "Hypothetical scenario", "indicative": "Indicative result",
    "not_causal": "Associations only", "dated_source": "Dated sources",
}


def context():
    return st.session_state.setdefault(CONTEXT, new_context())


def clear_results():
    for key in (TURN, RESULT, "gis_community_risk", "gis_community_risk_score_method"):
        st.session_state.pop(key, None)


def set_place(place):
    """Synchronize an explicit UI selection without reapplying it on every rerun."""
    current = context()
    selected = context_with_place(new_context(), place) if place else new_context()
    if current["active_place"] != selected["active_place"]:
        clear_results()
        st.session_state[CONTEXT] = selected


def sync_control_place(place):
    selected = context_with_place(new_context(), place)["active_place"] if place else None
    previous = st.session_state.get("gis_ask_control_place")
    if selected != previous:
        # A named place picked by the model may differ from the last manual control.
        # Only the next explicit control change replaces that place.
        st.session_state["gis_ask_control_place"] = selected
        set_place(place)


def sync_map_place(place):
    stable_id = place["place_id"] if place else None
    previous = st.session_state.get("gis_ask_map_event")
    st.session_state["gis_ask_map_event"] = stable_id
    if place and stable_id != previous:
        st.session_state["gis_map_place"] = stable_id
        set_place(place)
        st.rerun()


def reset():
    clear_results()
    st.session_state[CONTEXT] = new_context()


def sync_manual_result(result, place, *, threshold=None, facility_class=None):
    updated = context_with_place(context(), place) if place else dict(context())
    updated.pop("route_tool", None)
    scenario = result["scenario_id"]
    route = result.get("route")
    if route:
        updated["route_tool"] = "nearest_facility"
    closure = result.get("closure")

    sources = result.get("evidence") or (route or {}).get("evidence", [])
    updated.update(
        scenario_id=scenario, pending=None,
        facility_id=route["facility"]["facility_id"] if route else None,
        facility_class=facility_class if route else None,
        closure_id=closure["summary"]["closure"]["virtual_closure_id"] if closure else None,
        source_ids=[source["dataset_id"] for source in sources],
        reference_period={
            "nearest_facility": None, "access_risk": "2003 survey context",
        }.get(scenario, "2017 population"),
        measurement={**updated["measurement"], "threshold_min": threshold},
    )
    st.session_state[CONTEXT] = updated


def make_assistant(root):
    return AskGIS(root, OpenRouterProvider(ProviderConfig.load(st.secrets)))


def _error(message):
    return {"status": "error", "answer": message, "labels": [], "warnings": [], "citations": []}


def _run(root, question, risk_text):
    st.session_state.pop(RESULT, None)
    try:
        risk = json.loads(risk_text) if risk_text.strip() else FIXTURE_EXAMPLES[0]
    except (ValueError, TypeError):
        st.session_state[TURN] = _error("Enter valid JSON in Risk inputs, or clear it to use the demo profile.")
        return

    try:
        with st.spinner("Running Ask GIS…"):
            response = make_assistant(root).ask(
                question, context(), risk_input=risk,
                community_risk=st.session_state.get("gis_community_risk"),
            )
    except ProviderError as exc:
        response = _error(text(exc.code, language(question)))
    except (OSError, ValueError):
        response = _error("Ask GIS could not start. The manual scenario controls are available.")

    if response["status"] == "reset":
        reset()
    elif "context" in response:
        if response["context"]["active_place"] != context()["active_place"]:
            st.session_state.pop("gis_community_risk", None)
            st.session_state.pop("gis_community_risk_score_method", None)
        st.session_state[CONTEXT] = response["context"]
    st.session_state[TURN] = response


def deployed_revision(root):
    """Report the actual checkout, including on Streamlit Cloud."""
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"], cwd=root, text=True,
            stderr=subprocess.DEVNULL, timeout=2,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return commit if re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit) else None


def controls(root, risk_text):
    st.subheader("Ask GIS")
    st.caption("Ask in Arabic or English. Questions go to a language-model provider. Keep personal details out of questions and use only demo or synthetic risk records.")
    with st.form("gis_ask_form", clear_on_submit=True):
        question = st.text_input(
            "Ask GIS question", key="gis_ask_question", max_chars=MAX_QUESTION,
            placeholder="وين أقرب مستشفى من نابلس؟",
        )
        ask = st.form_submit_button("Ask GIS", type="primary")
    if st.button("New GIS chat", key="gis_ask_reset"):
        reset()
    elif ask:
        _run(root, question, risk_text)


def _source(index, citation):
    date = citation["date"] or "Source date unknown"
    st.text(f"[{index}] {citation['title']} · {citation['organization']} · {date} · {citation['data_status']}")
    if citation["date_note"]:
        st.caption(citation["date_note"])
    url = citation["url"]
    if url and urlsplit(url).scheme in {"http", "https"}:
        st.link_button(f"Open Ask GIS source {index}", url)


def response_panel(root, risk_text):
    response = st.session_state.get(TURN)
    if not response:
        return None
    options = (response.get("clarification") or {}).get("options", ())
    for option in options:
        if st.button(option["label"], key=f"gis_ask_option_{option['id']}"):
            _run(root, option["id"], risk_text)
            st.rerun()

    status = response["status"]
    if status == "error":
        st.warning(response["answer"])
        st.caption("You can still run a scenario using the manual GIS controls.")
    elif status in {"clarification", "no_result", "unsupported", "reset"}:
        st.info(response["answer"])
    elif response["language"] == "ar":
        answer = escape(response["answer"])
        st.html(f'<div lang="ar" dir="rtl" style="text-align: start; white-space: pre-wrap">{answer}</div>')
    else:
        st.text(response["answer"])
    if response["labels"]:
        st.caption(" · ".join(LABELS[label] for label in response["labels"]))
    for warning in response["warnings"]:
        st.warning(warning)
    if response["citations"]:
        with st.expander("Ask GIS sources", expanded=True):
            # Preserve adapter marker numbers: distinct passages can share a document.
            for index, citation in enumerate(response["citations"], 1):
                _source(index, citation)
    if response.get("request_id"):
        showable_arguments = {"threshold_min", "limit", "facility_class", "closure_id"}
        calls = [
            {
                **{key: call.get(key) for key in ("tool", "purpose", "status", "trace_id")},
                "arguments": {key: value for key, value in call["arguments"].items()
                              if key in showable_arguments},
            }
            for call in response["tool_calls"]
        ]
        with st.expander("Run details"):
            st.json({
                "revision": deployed_revision(root) or "Unavailable",
                "request_id": response["request_id"],
                "provider": response["provider"],
                "tools": calls,
            })
    return response if status == "answered" else None


def context_panel(sources):
    state = context()
    place = state["active_place"]
    if place:
        name = place["community_name_ar"] or place["community_name_en"]
        coords = f"{place['longitude']:.5f}, {place['latitude']:.5f}"
        place_label = f"{name} ({coords})" if name else coords
    else:
        place_label = "No active place"
    measurement = state["measurement"]
    details = ["West Bank health baseline", place_label, "Modelled road-network time"]
    if measurement["threshold_min"] is not None:
        details.append(f"{measurement['threshold_min']} minutes")
    if state["reference_period"]:
        details.append(state["reference_period"])
    if state["source_ids"]:
        details.append("Sources: " + ", ".join(
            sources[dataset_id].title if dataset_id in sources else dataset_id
            for dataset_id in state["source_ids"]
        ))
    st.caption("GIS context · " + " · ".join(details))


def scenario_result(response):
    """Use the MCP payload as returned, with the manual panels' scenario keys."""
    scenario = response["scenario_id"]
    if scenario is None:
        return {}
    key = {
        "nearest_facility": "route", "coverage": "coverage_snapshot", "access_risk": "risk",
        "road_closure": "closure", "candidate_centres": "ranking",
    }[scenario]
    return {"scenario_id": scenario, "status": "complete", key: response["result"]["data"]}
