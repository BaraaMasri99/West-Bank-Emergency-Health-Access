"""Prepare and audit human-recorded hosted observations; never simulate an LLM.

Structural completeness is not semantic certification. A reviewer must compare
the actual answers, tool traces and application screenshots with the case plan.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from emergency_health_access.verification.scrum27 import ROOT, load_plan, plan_digest

SECRET_KEYS = {"api_key", "apikey", "authorization", "access_token", "password", "secret"}


def contains_secret_field(value):
    if isinstance(value, dict):
        return any(k.lower() in SECRET_KEYS or contains_secret_field(v) for k, v in value.items())
    return isinstance(value, list) and any(contains_secret_field(v) for v in value)


def make_session(plan, plan_path):
    fixtures = {}
    for case in plan["cases"]:
        if "test_fixture" in case:
            name = case["test_fixture"]
            fixtures[name] = hashlib.sha256((Path(plan_path).parent / name).read_bytes()).hexdigest()
    return {
        "schema_version": "1.0", "purpose": "hosted_assistant_observations",
        "plan_sha256": plan_digest(plan), "fixture_sha256": fixtures,
        "deployment": {"url": None, "commit": None, "provider": None, "model": None},
        "pending_gates": ["SCRUM-26/28 delivery", "SCRUM-23 risk semantics review",
                          "SCRUM-30 scope and applicable SCRUM-31/32 evidence/exclusions",
                          "Hamza UI/map review", "Basel runtime/RAG review"],
        "cases": [{"id": c["id"], "status": "not_executed", "executed_at_utc": None,
                   "request": {k: c[k] for k in ("prompt", "context", "steps", "raw_input", "test_fixture") if k in c},
                   "observed": {"answer": None, "tool_calls": None, "source_dates": None,
                                "citations": None, "displayed_values": None, "units_crs": None},
                   "checks": {key: {"status": "pending", "observation": None} for key in c["hosted_checks"]},
                   "fixture_injected": None if "test_fixture" in c else False,
                   "evidence": []} for c in plan["cases"]],
    }


def audit_session(plan, session, evidence_root, *, plan_path=None):
    """Reject stale plans, missing evidence and invented completeness claims."""
    errors, measured = [], {"passed": 0, "failed": 0, "not_executed": 0, "blocked": 0}
    if contains_secret_field(session):
        raise ValueError("Credential fields must be removed before recording evidence")
    if session.get("schema_version") != "1.0" or session.get("purpose") != "hosted_assistant_observations":
        raise ValueError("Unsupported hosted observation format")
    if session.get("plan_sha256") != plan_digest(plan):
        errors.append("Case plan changed; create a new session instead of reusing old results")
    current_fixtures = make_session(plan, plan_path or ROOT / "tests/acceptance/scrum27/cases.json")["fixture_sha256"]
    if session.get("fixture_sha256") != current_fixtures:
        errors.append("Controlled retrieval fixtures changed; create a new session")
    expected = {c["id"]: c for c in plan["cases"]}
    records = session.get("cases", [])
    ids = [r["id"] for r in records]
    if len(ids) != len(set(ids)) or set(ids) != set(expected):
        errors.append("Case IDs must match the plan exactly, without duplicates")
    root = Path(evidence_root).resolve()
    evidence_hashes = []
    for record in records:
        case_id = record["id"]
        if case_id not in expected:
            continue
        case = expected[case_id]
        status = record.get("status")
        if status not in measured:
            errors.append(f"{case_id}: invalid execution status")
            continue
        measured[status] += 1
        if status in ("not_executed", "blocked"):
            if any(c.get("status") in ("passed", "failed") for c in record.get("checks", {}).values()):
                errors.append(f"{case_id}: unexecuted case cannot have measured checks")
            continue
        checks = record.get("checks", {})
        if set(checks) != set(case["hosted_checks"]):
            errors.append(f"{case_id}: required acceptance checks are missing or changed")
        states = []
        for name, result in checks.items():
            states.append(result.get("status"))
            if result.get("status") not in ("passed", "failed") or not str(result.get("observation") or "").strip():
                errors.append(f"{case_id}/{name}: measured check needs a result and observed evidence note")
        if status == "passed" and any(s != "passed" for s in states):
            errors.append(f"{case_id}: passed status contradicts individual checks")
        if status == "failed" and "failed" not in states:
            errors.append(f"{case_id}: failure must identify a failed check")
        try:
            timestamp = datetime.fromisoformat(record["executed_at_utc"])
            if timestamp.utcoffset() is None:
                raise ValueError("Timezone missing")
        except (TypeError, ValueError, KeyError):
            errors.append(f"{case_id}: actual execution timestamp with timezone required")
        observed = record.get("observed", {})
        if not isinstance(observed.get("answer"), str) or not observed["answer"].strip():
            errors.append(f"{case_id}: actual answer or visible failure text required")
        if not isinstance(observed.get("tool_calls"), list):
            errors.append(f"{case_id}: actual tool calls required (empty list if none)")
        if any(name in checks for name in ("citation_match", "both_sources_cited", "citations_preserved")):
            if not isinstance(observed.get("citations"), list) or not isinstance(observed.get("source_dates"), dict):
                errors.append(f"{case_id}: actual citations and source-date observations required")
        if "units_crs" in checks and not isinstance(observed.get("units_crs"), dict):
            errors.append(f"{case_id}: actual units/CRS observations required")
        if "map_table_agreement" in checks and observed.get("displayed_values") is None:
            errors.append(f"{case_id}: record values actually displayed by the application")
        if "test_fixture" in case and record.get("fixture_injected") is not True:
            errors.append(f"{case_id}: controlled retrieval fixture was not confirmed injected")
        kinds = set()
        for artifact in record.get("evidence", []):
            name = artifact.get("path", "")
            path = (root / name).resolve()
            if Path(name).is_absolute() or not path.is_relative_to(root) or not path.is_file():
                errors.append(f"{case_id}: missing or unsafe evidence path")
                continue
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            if not content or artifact.get("sha256") != digest:
                errors.append(f"{case_id}: empty or changed evidence file")
                continue
            kind = artifact.get("kind")
            if kind == "screenshot" and path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                errors.append(f"{case_id}: screenshot must be an application image capture")
                continue
            if kind == "screenshot" and not (content.startswith(b"\x89PNG\r\n\x1a\n") or content.startswith(b"\xff\xd8\xff")
                    or (content.startswith(b"RIFF") and content[8:12] == b"WEBP")):
                errors.append(f"{case_id}: evidence does not have an image file signature")
                continue
            if kind == "tool_trace":
                try:
                    trace = json.loads(content)
                    if contains_secret_field(trace):
                        errors.append(f"{case_id}: remove credential fields from tool trace")
                        continue
                    if trace.get("calls") != observed.get("tool_calls"):
                        errors.append(f"{case_id}: captured calls disagree with observed calls")
                        continue
                except (ValueError, AttributeError):
                    errors.append(f"{case_id}: tool trace must be JSON with a calls list")
                    continue
            kinds.add(kind)
            evidence_hashes.append({"case_id": case_id, "kind": kind, "path": name, "sha256": digest})
        if not {"transcript", "tool_trace", "screenshot"} <= kinds:
            errors.append(f"{case_id}: actual transcript, tool trace and screenshot evidence required")
    executed = measured["passed"] + measured["failed"]
    if executed:
        deployment = session.get("deployment", {})
        url = urlparse(str(deployment.get("url") or ""))
        if url.scheme != "https" or not url.hostname or url.hostname in ("localhost", "127.0.0.1"):
            errors.append("Hosted HTTPS deployment URL required")
        if not re.fullmatch(r"[0-9a-f]{40}", str(deployment.get("commit") or "")):
            errors.append("Exact deployed commit SHA required")
        if not all(str(deployment.get(k) or "").strip() for k in ("provider", "model")):
            errors.append("Actual provider and model configuration required, without credentials")
    ready = not errors and not measured["failed"] and executed == len(expected)
    return {"execution_counts": measured, "errors": errors, "evidence_hashes": evidence_hashes,
            "status": "ready_for_team_review" if ready else "pending_or_incomplete",
            "pending_gates": session.get("pending_gates", []),
            "note": "Structural audit only. Human review and dependency gates are required before Jira sign-off."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "audit"))
    parser.add_argument("--plan", type=Path, default=ROOT / "tests/acceptance/scrum27/cases.json")
    parser.add_argument("--session", type=Path, default=ROOT / ".scrum27-runs/hosted/session.json")
    args = parser.parse_args(argv)
    plan = load_plan(args.plan)
    if args.action == "init":
        args.session.parent.mkdir(parents=True, exist_ok=True)
        with args.session.open("x", encoding="utf-8") as output:
            json.dump(make_session(plan, args.plan), output, ensure_ascii=False, indent=2)
            output.write("\n")
        print(f"Created unexecuted observation template: {args.session}")
        return 0
    session = json.loads(args.session.read_text(encoding="utf-8"))
    result = audit_session(plan, session, args.session.parent, plan_path=args.plan)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] or result["execution_counts"]["failed"] else (0 if result["status"] == "ready_for_team_review" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
