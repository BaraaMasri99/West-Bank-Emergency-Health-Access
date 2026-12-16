"""Check real reference calls and ensure they cannot certify an unexecuted LLM."""
import copy
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from emergency_health_access.verification.scrum27 import check_value, evaluate, load_plan, run_plan

ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / "tests/acceptance/scrum27/cases.json"


class ReferenceContractTests(unittest.TestCase):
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
            self.assertEqual(report["summary"], {"cases": 30, "reference_passed": 25, "reference_failed": 0,
                                              "reference_not_applicable": 5, "assistant_executed": 0, "assistant_blocked": 30})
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


if __name__ == "__main__":
    unittest.main()
