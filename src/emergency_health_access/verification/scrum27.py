"""Run declared MCP reference checks, without pretending to execute an LLM.

Prompts specify future assistant acceptance cases. This runner calls the named
tools directly and records backend evidence. Hosted assistant, context and
provider checks remain blocked until their actual integration is delivered.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SCENARIOS = {"routing", "coverage", "closure", "risk", "ranking", "evidence", "interaction"}


def plan_digest(plan):
    return hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_plan(path: Path) -> dict:
    path = Path(path).resolve()
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan.get("schema_version") != "1.0" or plan.get("purpose") != "declared_reference_checks":
        raise ValueError("Unsupported plan or ambiguous execution purpose")
    ids = set()
    for case in plan["cases"]:
        if not re.fullmatch(r"(?:AR|EN)-\d{2}", case["id"]) or case["id"] in ids:
            raise ValueError("Unsafe or duplicate case ID")
        ids.add(case["id"])
        if case["language"] not in ("ar", "en") or case["scenario"] not in SCENARIOS:
            raise ValueError("Invalid language or scenario")
        if not case["prompt"].strip() or not case.get("assistant_expected"):
            raise ValueError("Each case needs a prompt and assistant acceptance expectation")
        ref = case.get("reference")
        if ref and (not ref.get("tool") or not isinstance(ref.get("arguments"), dict)):
            raise ValueError("Invalid declared tool reference")
        if ref and bool(ref.get("error_code")) == bool(ref.get("checks")):
            raise ValueError("Declare either an expected error or positive checks")
        if "test_fixture" in case:
            fixture = (path.parent / case["test_fixture"]).resolve()
            if not fixture.is_relative_to(path.parent) or not fixture.is_file():
                raise ValueError("Missing or unsafe test fixture")
            if json.loads(fixture.read_text(encoding="utf-8")).get("data_status") != "synthetic_test_only":
                raise ValueError("Evidence fixtures must be explicitly synthetic test data")
        checks = case.get("hosted_checks", [])
        if not checks or len(checks) != len(set(checks)):
            raise ValueError("Each case needs unique hosted acceptance checks")
    arabic = sum(c["language"] == "ar" for c in plan["cases"])
    if not 20 <= arabic <= 30:
        raise ValueError("Prepare 20-30 Arabic cases")
    for case in plan["cases"]:
        paired = case.get("parity_with")
        if paired and (paired not in ids or paired == case["id"]):
            raise ValueError("Invalid bilingual case link")
    for covered in plan.get("requirement_coverage", {}).values():
        if not covered or not set(covered) <= ids:
            raise ValueError("Requirement coverage must point to existing cases")
    return plan


def citation_integrity(data):
    """Check backend citation links and dates, not an unexecuted assistant answer."""
    citations = data.get("citations", [])
    lookup = {c["citation"]: c for c in citations}
    if not lookup or len(lookup) != len(citations):
        return False
    for passage in data.get("passages", []):
        if passage["citation"] not in lookup or lookup[passage["citation"]]["document_id"] != passage["document_id"]:
            return False
    sources = data.get("answer_sources", [])
    if not sources:
        return False
    for source in sources:
        cited = lookup.get(source["citation"], {})
        if (source["document_id"] != cited.get("document_id") or not source.get("date")
                or source["date"] != cited.get("publication_date")):
            return False
    quoted = {int(n) for n in re.findall(r"\[(\d+)\]", data.get("answer", ""))}
    return quoted == {s["citation"] for s in sources}


def pointer(value, path):
    if path == "":
        return value
    if not path.startswith("/"):
        raise ValueError("Expected a JSON pointer")
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def check_value(data, check):
    value = pointer(data, check["path"])
    op = check["op"]
    expected = check.get("value")
    if op == "eq":
        passed = value == expected and (isinstance(value, bool) == isinstance(expected, bool))
    elif op == "approx":
        passed = (isinstance(value, (int, float)) and not isinstance(value, bool)
                  and math.isfinite(value) and abs(value - expected) <= check["tolerance"])
    elif op == "len":
        value = len(value)
        passed = value == expected
    elif op == "min_len":
        value = len(value)
        passed = value >= expected
    elif op == "one_of":
        passed = value in expected
    elif op == "count":
        value = sum(all(row.get(k) == v for k, v in check["where"].items()) for row in value)
        passed = value == expected
    elif op == "unique":
        keys = [row[check["key"]] for row in value]
        value = len(set(keys))
        passed = value == len(keys) == expected
    elif op == "citation_integrity":
        value = citation_integrity(value)
        passed = value == expected
    else:
        raise ValueError(f"Unknown check operation: {op}")
    if isinstance(value, (list, dict)):
        value = {"type": type(value).__name__, "length": len(value)}
    return {"path": check["path"], "operation": op, "expected": expected,
            "observed": value, "passed": bool(passed),
            **({"tolerance": check["tolerance"]} if op == "approx" else {})}


def payload(result):
    content = result.structured_content
    if content is None:
        text = result.content[0].text
        if result.is_error:
            text = text[text.index("{"):]
        content = json.loads(text)
    return content.get("result", content)


def evaluate(result, reference):
    body = payload(result)
    if reference.get("error_code"):
        error = body.get("error", {})
        ok = bool(result.is_error and error.get("code") == reference["error_code"]
                  and error.get("trace_id") and isinstance(error.get("retryable"), bool))
        return body, [{"expected_error": reference["error_code"], "observed_error": error.get("code"), "passed": ok}]
    if result.is_error or body.get("schema_version") != "1.0" or not body.get("trace_id"):
        raise ValueError("Successful project envelope with trace ID required")
    return body, [check_value(body["data"], check) for check in reference["checks"]]


def git_text(root, *arguments):
    result = subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


async def run_plan(plan, root=ROOT, *, transport="stdio", output=None):
    from mcp import Client, StdioServerParameters

    started_at = datetime.now(timezone.utc).isoformat()
    root = Path(root).resolve()
    if transport == "stdio":
        env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(root / "src"), str(root))),
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        target = StdioServerParameters(command=sys.executable,
                                      args=["-B", "-m", "emergency_health_access.runtime.mcp_server"],
                                      cwd=root, env=env)
    elif transport == "inprocess":
        from emergency_health_access.runtime.mcp_server import create_server
        target = create_server(root)
    else:
        raise ValueError("Unsupported transport")
    results, responses = [], {}
    async with Client(target, read_timeout_seconds=45) as client:
        tools = [tool.name for tool in (await client.list_tools()).tools]
        if len(tools) != len(set(tools)):
            raise ValueError("Duplicate registered tool names")
        for case in plan["cases"]:
            item = {"id": case["id"], "language": case["language"], "scenario": case["scenario"],
                    "prompt": case["prompt"], "assistant_expected": case["assistant_expected"],
                    **{key: case[key] for key in ("context", "parity_with", "raw_input", "steps", "test_fixture", "hosted_checks") if key in case},
                    "assistant_status": "blocked_not_executed",
                    "assistant_reason": "Requires actual SCRUM-26/28 adapter, hosted UI and scope acceptance"}
            ref = case.get("reference")
            if not ref:
                item.update(reference_status="not_applicable", reason="Assistant/context/provider-only behavior")
            else:
                item.update(declared_tool=ref["tool"], declared_arguments=ref["arguments"])
                try:
                    if ref["tool"] not in tools:
                        raise ValueError("Declared tool is not registered")
                    result = await client.call_tool(ref["tool"], ref["arguments"])
                    body, checks = evaluate(result, ref)
                    responses[case["id"]] = body
                    item.update(reference_status="passed" if all(c["passed"] for c in checks) else "failed",
                                checks=checks, trace_id=body.get("trace_id") or body.get("error", {}).get("trace_id"))
                except Exception as error:
                    item.update(reference_status="failed", failure=str(error))
            results.append(item)

    inputs = []
    for relative in plan["provenance"]["input_files"]:
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Missing or unsafe reference input: {relative}")
        inputs.append({"path": relative, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    passed = sum(r["reference_status"] == "passed" for r in results)
    failed = sum(r["reference_status"] == "failed" for r in results)
    report = {
        "schema_version": "1.0", "execution": "direct_declared_mcp_tools",
        "started_at_utc": started_at, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "transport": transport,
        "branch": git_text(root, "branch", "--show-current"), "head": git_text(root, "rev-parse", "HEAD"),
        "verification_branch": git_text(ROOT, "branch", "--show-current"),
        "verification_head": git_text(ROOT, "rev-parse", "HEAD"),
        "verification_working_tree_changed": bool(git_text(ROOT, "status", "--porcelain")),
        "verification_code_sha256": {name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                                     for name in ("scrum27.py", "hosted_evidence.py")},
        "working_tree_changed": bool(git_text(root, "status", "--porcelain")),
        "source_commits": plan["provenance"]["source_commits"], "input_files": inputs,
        "plan_sha256": plan_digest(plan),
        "runtime": {"python": sys.version.split()[0], **{p: version(p) for p in ("mcp", "streamlit", "scikit-learn")}},
        "tools": tools,
        "summary": {"cases": len(results), "reference_passed": passed, "reference_failed": failed,
                    "reference_not_applicable": len(results) - passed - failed,
                    "assistant_executed": 0, "assistant_blocked": len(results)},
        "assistant_metrics": {"tool_selection_accuracy": None, "citation_accuracy": None,
                              "hosted_map_table_agreement": None, "context_retention": None},
        "overall_acceptance": "pending_hosted_assistant_and_reviews",
        "open_review_items": plan["open_review_items"], "cases": results,
    }
    if output is not None:
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        for case_id, response in responses.items():
            encoded = json.dumps(response, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
            relative = f"responses/{case_id}.json"
            path = output / relative
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(encoded)
            item = next(r for r in results if r["id"] == case_id)
            item.update(response_file=relative, response_sha256=hashlib.sha256(encoded).hexdigest())
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        lines = ["# SCRUM-27 reference run", "", "Direct MCP checks only. No prompt was submitted to an LLM or hosted UI.", "",
                 f"Reference checks: {passed} passed, {failed} failed. Hosted assistant cases executed: 0.", "",
                 "| Case | Backend reference | Hosted assistant |", "|---|---|---|"]
        lines += [f"| {r['id']} | {r['reference_status']} | {r['assistant_status']} |" for r in results]
        lines += ["", "## Open reviews", ""] + ["- " + item for item in plan["open_review_items"]]
        (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "tests/acceptance/scrum27/cases.json")
    parser.add_argument("--backend-root", type=Path,
                        default=Path(os.environ.get("SCRUM27_BACKEND_ROOT", str(ROOT))),
                        help="Checkout containing the integrated GIS/MCP backend")
    parser.add_argument("--output", type=Path, default=ROOT / ".scrum27-runs/latest")
    parser.add_argument("--transport", choices=("stdio", "inprocess"), default="stdio")
    parser.add_argument("--require-complete", action="store_true", help="Return 2 while real hosted acceptance is pending")
    args = parser.parse_args(argv)
    if args.transport == "inprocess" and args.backend_root.resolve() != ROOT:
        parser.error("Use stdio to verify a separate backend checkout")
    report = asyncio.run(run_plan(load_plan(args.plan), root=args.backend_root,
                                  transport=args.transport, output=args.output))
    print(json.dumps({"summary": report["summary"], "overall_acceptance": report["overall_acceptance"],
                      "report": str(args.output / "report.json")}, indent=2))
    return 1 if report["summary"]["reference_failed"] else (2 if args.require_complete else 0)


if __name__ == "__main__":
    raise SystemExit(main())
