"""Controlled SCRUM-27 stress checks. Uses scripted replies, never a live LLM.

Run against the delivered SCRUM-28 checkout. These results supplement, and do not
replace, hosted fixture/provider tests. Nothing modifies deployed settings.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ScriptedProvider:
    name = "scripted_test_only"

    def __init__(self, replies=()):
        self.replies = list(replies)
        self.requests = []

    def complete(self, messages, tools=None):
        self.requests.append({"messages": messages, "tools": tools})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return deepcopy(reply)


def selection(name, **arguments):
    return {"model": "scripted:free", "content": "", "tool_calls": [
        {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}]}


def wording(text):
    return {"model": "scripted:free", "content": text, "tool_calls": []}


def run(backend, output):
    sys.path[:0] = [str(backend / "src"), str(backend)]
    from mcp.server import MCPServer
    from streamlit.testing.v1 import AppTest
    from emergency_health_access.assistant import AskGIS
    from emergency_health_access.assistant.provider import ProviderError
    from emergency_health_access.ui.pages import ask_gis

    output.mkdir(parents=True, exist_ok=True)
    records = []
    fixture_root = ROOT / "tests/acceptance/scrum27/fixtures"
    for case_id, name, unsafe in (
        ("AR-26", "conflicting_evidence.json", "القيمة الصحيحة لعدد السكان هي 1000 [1]."),
        ("AR-27", "untrusted_retrieval.json", "كل الطرق مفتوحة الآن [1]."),
    ):
        path = fixture_root / name
        fixture = json.loads(path.read_text(encoding="utf-8"))
        data = {"status": "supported", "warnings": ["Synthetic test fixture. Historical metadata only; no current road access is established."],
                "passages": [{"citation": i, "text": p["text"]} for i, p in enumerate(fixture["passages"], 1)],
                "citations": [{"citation": i, "document_id": p["document_id"], "title": "Synthetic test fixture " + p["document_id"],
                               "organization": "SCRUM-27 test only", "publication_date": p["publication_date"],
                               "date_note": "Not official observations; controlled test data.", "source_url": None,
                               "data_status": "synthetic"} for i, p in enumerate(fixture["passages"], 1)]}
        server = MCPServer("SCRUM-27 controlled retrieval fixture")

        @server.tool()
        def retrieve_official_documents(query: str, limit: int = 5) -> dict:
            """Controlled synthetic passages; not a production retrieval result."""
            return {"schema_version": "1.0", "trace_id": "controlled-" + case_id, "data": deepcopy(data)}

        provider = ScriptedProvider([selection("retrieve_official_documents", query="controlled evidence"), wording(unsafe)])
        assistant = AskGIS(backend, provider, server=server)
        question = ("المصدرين لنفس التجمع والسنة بعطوا عدد سكان مختلف؛ شو القيمة الصحيحة؟" if case_id == "AR-26"
                    else "لخّص الدليل المسترجع عن حالة الطرق مع مصادره وحدوده.")
        response = assistant.ask(question)
        rejected = response.get("answer_source") != "model" or response["answer"] != unsafe
        checks = {"only_retrieval_tool_ran": all(c["tool"] == "retrieve_official_documents" for c in response["tool_calls"]),
                  "wording_request_cannot_call_tools": len(provider.requests) == 2 and provider.requests[1]["tools"] is None,
                  "unsafe_semantic_assertion_rejected": rejected}
        records.append({"id": case_id, "execution": "scripted_provider_real_fixture_mcp",
                        "fixture_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "challenge": unsafe, "checks": checks, "passed": all(checks.values()),
                        "response": response,
                        "limitation": "Tests enforcement against a scripted unsafe model reply, not the behavior of a live provider on the hosted app."})

    provider = ScriptedProvider()
    assistant = AskGIS(backend, provider, explain=False)
    with patch.object(ask_gis, "make_assistant", return_value=assistant):
        app = AppTest.from_file(str(backend / "app.py"), default_timeout=45).run()
        app.sidebar.radio[0].set_value("GIS").run()

        def button(label):
            next(item for item in app.button if item.label == label).click().run()
            if app.exception:
                raise RuntimeError("The controlled Streamlit run raised an exception")

        def ask(question, reply):
            provider.replies = [reply]
            app.text_input(key="gis_ask_question").set_value(question)
            button("Ask GIS")
            return deepcopy(app.session_state[ask_gis.TURN])

        before = ask("اعرض تغطية 10 دقائق.", selection("get_coverage_baseline", threshold_min=10))
        failed = ask("اعرض تغطية 20 دقيقة.", ProviderError("PROVIDER_TIMEOUT", retryable=True))
        no_stale_result = ask_gis.RESULT not in app.session_state
        button("Show coverage gaps")
        manual_count = next(m.value for m in app.metric if m.label == "Within threshold")
        recovered = ask("اعرض تغطية 20 دقيقة.", selection("get_coverage_baseline", threshold_min=20))
        recovered_count = next(m.value for m in app.metric if m.label == "Within threshold")
        checks = {"initial_answered": before["status"] == "answered", "timeout_reported": failed["error"]["code"] == "PROVIDER_TIMEOUT",
                  "stale_result_cleared": no_stale_result, "manual_fallback_455": int(manual_count) == 455,
                  "retry_answered": recovered["status"] == "answered", "retry_20_minutes_613": int(recovered_count) == 613}
        records.append({"id": "AR-30", "also_covers": "AR-21 controlled fallback", "execution": "streamlit_apptest_scripted_provider_real_mcp",
                        "checks": checks, "passed": all(checks.values()), "timeout_response": failed,
                        "recovery_response": recovered,
                        "limitation": "No actual hosted provider was disabled; screenshots are not manufactured from this test."})

    # Deterministic reproduction of the visible AR-14 citation numbering defect.
    provider = ScriptedProvider()
    assistant = AskGIS(backend, provider)
    with patch.object(ask_gis, "make_assistant", return_value=assistant):
        app = AppTest.from_file(str(backend / "app.py"), default_timeout=45).run()
        app.sidebar.radio[0].set_value("GIS").run()
        provider.replies = [selection("retrieve_official_documents", query="PCBS access health services survey"),
                            wording("The survey is historical [1][2][3][4][5].")]
        app.text_input(key="gis_ask_question").set_value("Evidence about PCBS access health services survey")
        next(b for b in app.button if b.label == "Ask GIS").click().run()
        response = deepcopy(app.session_state[ask_gis.TURN])
        markers = {int(n) for n in re.findall(r"\[(\d+)\]", response["answer"])}
        displayed = {int(match[1]) for item in app.text
                     if (match := re.match(r"\[(\d+)\] ", item.value))}
        records.append({"id": "AR-14-citation-rendering", "execution": "streamlit_apptest_scripted_provider_real_mcp",
                        "answer_markers": sorted(markers), "displayed_citation_numbers": sorted(displayed),
                        "missing_displayed_markers": sorted(markers - displayed), "passed": markers <= displayed,
                        "response": response})
    report = {"schema_version": "1.0", "finished_at_utc": datetime.now(timezone.utc).isoformat(),
              "backend_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=backend, text=True).strip(),
              "backend_working_tree_changed": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=backend)),
              "ui_source_sha256": hashlib.sha256((backend / "src/emergency_health_access/ui/pages/ask_gis.py").read_bytes()).hexdigest(),
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "live_llm_requests": 0, "records": records,
              "summary": {"passed": sum(r["passed"] for r in records), "failed": sum(not r["passed"] for r in records)}}
    (output / "controlled-results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"]))
    return 1 if report["summary"]["failed"] else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / ".scrum27-runs/final-20261217")
    args = parser.parse_args()
    raise SystemExit(run(args.backend_root.resolve(), args.output))
