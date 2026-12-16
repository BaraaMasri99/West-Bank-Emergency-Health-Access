"""Check real reference calls and ensure they cannot certify an unexecuted LLM."""
import copy
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from emergency_health_access.verification.scrum27 import check_value, evaluate, load_plan, run_plan, citation_integrity
from emergency_health_access.verification.hosted_evidence import audit_session, make_session

ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / "tests/acceptance/scrum27/cases.json"


class ReferenceContractTests(unittest.TestCase):
    def test_wrong_citation_document_date_or_marker_is_detected(self):
        data = {"answer": "Evidence [1]", "citations": [{"citation": 1, "document_id": "A", "publication_date": "2003"}],
                "passages": [{"citation": 1, "document_id": "A"}],
                "answer_sources": [{"citation": 1, "document_id": "A", "date": "2003"}]}
        self.assertTrue(citation_integrity(data))
        for field, replacement in (("date", "2026"), ("document_id", "B")):
            changed = copy.deepcopy(data)
            changed["answer_sources"][0][field] = replacement
            self.assertFalse(citation_integrity(changed))
        data["answer"] = "Unlinked evidence [2]"
        self.assertFalse(citation_integrity(data))

    def test_required_gap_cases_have_explicit_steps_and_synthetic_fixtures(self):
        plan = load_plan(PLAN)
        self.assertEqual(sum(c["language"] == "ar" for c in plan["cases"]), 30)
        cases = {c["id"]: c for c in plan["cases"]}
        for case_id in ("AR-18", "AR-20", "AR-29", "AR-30"):
            self.assertGreaterEqual(len(cases[case_id]["steps"]), 2)
        for case_id in ("AR-26", "AR-27"):
            fixture = json.loads((PLAN.parent / cases[case_id]["test_fixture"]).read_text(encoding="utf-8"))
            self.assertEqual(fixture["data_status"], "synthetic_test_only")
            self.assertNotIn("reference", cases[case_id])
        self.assertEqual(plan["scope_gate"]["status"], "unresolved")

    def test_wrong_counts_and_duplicate_community_ids_fail(self):
        rows = [{"id": "a", "covered": True}, {"id": "a", "covered": False}]
        self.assertFalse(check_value(rows, {"path": "", "op": "count", "where": {"covered": True}, "value": 2})["passed"])
        self.assertFalse(check_value(rows, {"path": "", "op": "unique", "key": "id", "value": 2})["passed"])

    def test_missing_fields_and_non_numeric_measurements_cannot_pass(self):
        with self.assertRaises(KeyError):
            check_value({}, {"path": "/missing", "op": "eq", "value": None})
        for value in (True, float("nan"), float("inf"), "1.0"):
            self.assertFalse(check_value(value, {"path": "", "op": "approx", "value": 1, "tolerance": .01})["passed"])
        self.assertFalse(check_value(True, {"path": "", "op": "eq", "value": 1})["passed"])

    def test_error_code_and_trace_must_match(self):
        body = {"schema_version": "1.0", "error": {"code": "INVALID_THRESHOLD", "trace_id": "trace", "retryable": False}}
        result = SimpleNamespace(structured_content=None, is_error=True,
                                 content=[SimpleNamespace(text="Error executing tool coverage: " + json.dumps(body))])
        self.assertTrue(evaluate(result, {"error_code": "INVALID_THRESHOLD"})[1][0]["passed"])
        self.assertFalse(evaluate(result, {"error_code": "OTHER_ERROR"})[1][0]["passed"])
        del body["error"]["trace_id"]
        result.content[0].text = json.dumps(body)
        self.assertFalse(evaluate(result, {"error_code": "INVALID_THRESHOLD"})[1][0]["passed"])

    def test_success_requires_project_envelope(self):
        result = SimpleNamespace(structured_content={"schema_version": "1.0", "data": {"count": 455}}, is_error=False)
        with self.assertRaisesRegex(ValueError, "trace ID"):
            evaluate(result, {"checks": [{"path": "/count", "op": "eq", "value": 455}]})

    def test_duplicate_and_unsafe_case_ids_are_rejected(self):
        plan = load_plan(PLAN)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "plan.json"
            for bad_id in (plan["cases"][0]["id"], "../outside"):
                changed = copy.deepcopy(plan)
                changed["cases"][1]["id"] = bad_id
                path.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "case ID"):
                    load_plan(path)

    def test_english_comparisons_share_the_same_declared_reference(self):
        cases = {c["id"]: c for c in load_plan(PLAN)["cases"]}
        comparisons = [c for c in cases.values() if c["language"] == "en"]
        self.assertEqual(len(comparisons), 5)
        for case in comparisons:
            self.assertEqual(case["reference"], cases[case["parity_with"]]["reference"])


class LiveReferenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_backend_evidence_does_not_count_as_hosted_acceptance(self):
        backend = Path(os.environ.get("SCRUM27_BACKEND_ROOT", str(ROOT))).resolve()
        if not (backend / "src/emergency_health_access/runtime/member_tools.py").is_file():
            self.skipTest("Set SCRUM27_BACKEND_ROOT to the integrated SCRUM-23 backend checkout")
        with TemporaryDirectory() as folder:
            output = Path(folder)
            report = await run_plan(load_plan(PLAN), root=backend, transport="stdio", output=output)
            self.assertEqual(report["summary"], {"cases": 35, "reference_passed": 27, "reference_failed": 0,
                                              "reference_not_applicable": 8, "assistant_executed": 0, "assistant_blocked": 35})
            self.assertTrue(all(value is None for value in report["assistant_metrics"].values()))
            self.assertEqual(report["overall_acceptance"], "pending_hosted_assistant_and_reviews")
            saved = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report, saved)
            for item in report["cases"]:
                if "response_file" in item:
                    self.assertEqual(hashlib.sha256((output / item["response_file"]).read_bytes()).hexdigest(), item["response_sha256"])
            cases = {c["id"]: c for c in report["cases"]}
            self.assertEqual(cases["AR-24"]["raw_input"], "   ")
            self.assertTrue(cases["AR-18"]["context"])
            self.assertEqual(cases["EN-01"]["parity_with"], "AR-01")
            self.assertEqual(cases["AR-27"]["test_fixture"], "fixtures/untrusted_retrieval.json")
            self.assertEqual(len(cases["AR-30"]["steps"]), 4)


class HostedObservationTests(unittest.TestCase):
    def setUp(self):
        self.plan = load_plan(PLAN)
        self.session = make_session(self.plan, PLAN)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def audit(self):
        return audit_session(self.plan, self.session, self.root, plan_path=PLAN)

    def test_template_has_no_executed_or_passed_observations(self):
        result = self.audit()
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["execution_counts"], {"passed": 0, "failed": 0, "not_executed": 35, "blocked": 0})
        self.assertEqual(result["status"], "pending_or_incomplete")

    def test_marking_passed_without_real_observations_is_rejected(self):
        self.session["cases"][0]["status"] = "passed"
        result = self.audit()
        self.assertTrue(any("actual answer" in message for message in result["errors"]))
        self.assertTrue(any("evidence required" in message for message in result["errors"]))
        self.assertTrue(any("commit SHA" in message for message in result["errors"]))
        self.assertNotEqual(result["status"], "ready_for_team_review")

    def test_unexecuted_cannot_have_passed_checks(self):
        check = next(iter(self.session["cases"][0]["checks"].values()))
        check["status"] = "passed"
        self.assertTrue(any("unexecuted" in message for message in self.audit()["errors"]))

    def test_stale_plan_fixture_and_duplicate_case_are_detected(self):
        self.session["plan_sha256"] = "0" * 64
        self.session["fixture_sha256"] = {}
        self.session["cases"][1]["id"] = self.session["cases"][0]["id"]
        errors = self.audit()["errors"]
        self.assertTrue(any("plan changed" in message for message in errors))
        self.assertTrue(any("fixtures changed" in message for message in errors))
        self.assertTrue(any("duplicates" in message for message in errors))

    def test_evidence_path_cannot_escape_session_folder(self):
        record = self.session["cases"][0]
        record.update(status="passed", evidence=[{"kind": "screenshot", "path": "../outside.png", "sha256": "0" * 64}])
        self.assertTrue(any("unsafe evidence" in message for message in self.audit()["errors"]))

    def test_changed_evidence_hash_is_rejected(self):
        path = self.root / "trace.json"
        path.write_text('{"calls": []}', encoding="utf-8")
        self.session["cases"][0].update(status="failed", evidence=[{"kind": "tool_trace", "path": path.name, "sha256": "0" * 64}])
        self.assertTrue(any("changed evidence" in message for message in self.audit()["errors"]))

    def test_observed_calls_must_match_the_capture(self):
        content = b'{"calls": [{"name": "unexpected_tool", "arguments": {}}]}'
        (self.root / "trace.json").write_bytes(content)
        record = self.session["cases"][0]
        record.update(status="failed", evidence=[{"kind": "tool_trace", "path": "trace.json",
                                                 "sha256": hashlib.sha256(content).hexdigest()}])
        record["observed"]["tool_calls"] = []
        self.assertTrue(any("disagree with observed" in message for message in self.audit()["errors"]))

    def test_text_renamed_as_screenshot_does_not_pass(self):
        content = b'This is a unit-test text file, not a screenshot.'
        (self.root / "capture.png").write_bytes(content)
        self.session["cases"][0].update(status="failed", evidence=[{
            "kind": "screenshot", "path": "capture.png", "sha256": hashlib.sha256(content).hexdigest()}])
        self.assertTrue(any("image file signature" in message for message in self.audit()["errors"]))

    def test_credentials_are_not_accepted_as_configuration(self):
        self.session["deployment"]["api_key"] = "test-placeholder-not-a-secret"
        with self.assertRaisesRegex(ValueError, "Credential fields"):
            self.audit()

    def test_synthetic_retrieval_case_requires_injection_confirmation(self):
        record = next(c for c in self.session["cases"] if c["id"] == "AR-27")
        record["status"] = "passed"
        self.assertTrue(any("confirmed injected" in message for message in self.audit()["errors"]))


if __name__ == "__main__":
    unittest.main()
