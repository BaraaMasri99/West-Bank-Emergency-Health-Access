"""SCRUM-23: failure cases, multi-tool requests and claim checks for the G3 backend.

These complement the SCRUM-16 unit tests. MCP calls go through a live in-process
client so envelopes, error codes, trace IDs and logs are checked end to end.
"""
import io
import json
import logging
import re
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import pandas as pd
from mcp import Client
from sklearn.linear_model import LogisticRegression

from emergency_health_access.gis import access_risk, candidate_ranking, runtime_check
from emergency_health_access.gis.access_risk import FIXTURE_EXAMPLES, MODEL_ENV
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.rag import engine
from emergency_health_access.runtime.mcp_server import JSONFormatter, create_server
from emergency_health_access.runtime.model_predictor import save_model
from ml.SCRUM6.shared_preprocessing import prediction_frame
from ml.SCRUM7.cv_engine import build_pipeline
from tests.runtime.test_mcp_contracts import PROJECT_ROOT, _error_envelope, _validator
from tests.runtime.test_mcp_server import _structured_payload

# Real locations found on the packaged layers (WGS84).
SETTLEMENT_POINT = {"candidate_id": "TEST_SETTLEMENT", "longitude": 35.16064, "latitude": 32.48219}
ISOLATED_POINT = {"candidate_id": "TEST_ISOLATED", "longitude": 35.1655, "latitude": 32.10978}

NEGATION = re.compile(r"\b(not|no|never|cannot|without)\b|n't", re.IGNORECASE)
UNSUPPORTED_CLAIMS = [
    re.compile(pattern, re.IGNORECASE) for pattern in (
        r"\breal[- ]time\b",
        r"\blive (traffic|travel|road|conditions?|data|status)\b",
        r"\bcurrent(ly)? (road|traffic) conditions?\b",
        r"\b(sites?|candidates?|locations?|zones?) (is|are) (legally )?approved\b",
        r"\bapproved (sites?|locations?|candidates?)\b",
        r"\bpermits? (is|are|was|were|has been|have been) (granted|issued|approved)\b",
        r"\bguarantee",
        r"\b(causes?|caused by)\b",
    )
]


def generated_text(payload, *, skip=("passages", "text", "answer", "query", "inputs")):
    """Collect strings the backend wrote itself; quoted evidence is skipped."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key not in skip:
                yield from generated_text(value, skip=skip)
    elif isinstance(payload, list):
        for value in payload:
            yield from generated_text(value, skip=skip)
    elif isinstance(payload, str):
        yield payload


def unsupported_claims(payload) -> list[str]:
    found = []
    for text in generated_text(payload):
        for sentence in re.split(r"(?<=[.;:])\s+", text):
            if NEGATION.search(sentence):
                continue
            found += [sentence for pattern in UNSUPPORTED_CLAIMS if pattern.search(sentence)]
    return found


class MCPBackendTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        patcher = mock.patch.dict("os.environ", {MODEL_ENV: ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = create_server(PROJECT_ROOT)
        self.log_stream = io.StringIO()
        handler = logging.StreamHandler(self.log_stream)
        handler.setFormatter(JSONFormatter())
        logger = logging.getLogger("emergency_health_access.mcp")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)

    async def call(self, client, tool, arguments):
        result = await client.call_tool(tool, arguments)
        if result.is_error:
            envelope = _error_envelope(result)
            _validator("mcp_error").validate(envelope)
            return envelope
        payload = _structured_payload(result)
        _validator("mcp_success").validate(payload)
        return payload

    def events(self):
        return [json.loads(line) for line in self.log_stream.getvalue().splitlines()]

    # ------------------------------------------------ restricted / unreachable candidates

    async def test_restricted_and_unreachable_candidates_are_excluded_with_reasons(self):
        valid = next(c for c in candidate_ranking.default_candidates(PROJECT_ROOT)
                     if c["candidate_id"] == "VCZ_020")
        candidates = [SETTLEMENT_POINT, ISOLATED_POINT,
                      {k: valid[k] for k in ("candidate_id", "longitude", "latitude")}]
        async with Client(self.server) as client:
            payload = await self.call(client, "rank_candidate_centers", {"candidates": candidates})
        data = payload["data"]
        _validator("candidate_ranking_result").validate(data)
        self.assertEqual([c["candidate_id"] for c in data["ranked"]], ["VCZ_020"])
        reasons = {c["candidate_id"]: " ".join(c["exclusion_reasons"]) for c in data["excluded"]}
        self.assertIn("Colonies", reasons["TEST_SETTLEMENT"])
        self.assertIn("No assessed community can reach", reasons["TEST_ISOLATED"])
        isolated = next(c for c in data["excluded"] if c["candidate_id"] == "TEST_ISOLATED")
        self.assertEqual(isolated["road_connection"]["status"], "isolated")
        statuses = {f["properties"]["candidate_id"]: f["properties"]["status"]
                    for f in data["layer"]["features"]}
        self.assertEqual(statuses["TEST_SETTLEMENT"], "excluded")

    # ------------------------------------------------------------- GIS failures

    async def test_missing_planning_layer_is_a_structured_logged_error(self):
        with mock.patch.object(candidate_ranking, "PLANNING_FILE", Path("data/missing_layer.geojson")):
            async with Client(self.server) as client:
                envelope = await self.call(client, "rank_candidate_centers", {"limit": 2})
        self.assertEqual(envelope["error"]["code"], "SCENARIO_UNAVAILABLE")
        self.assertFalse(envelope["error"]["retryable"])
        failed = [e for e in self.events() if e["event"] == "candidates_ranked_failed"]
        self.assertEqual([e["trace_id"] for e in failed], [envelope["error"]["trace_id"]])

    async def test_routing_failure_is_a_structured_error(self):
        broken = mock.Mock(side_effect=OSError("road graph unreadable"))
        with mock.patch.object(candidate_ranking, "routing_service", broken):
            async with Client(self.server) as client:
                envelope = await self.call(client, "rank_candidate_centers",
                                           {"candidates": [SETTLEMENT_POINT]})
        self.assertEqual(envelope["error"]["code"], "SCENARIO_UNAVAILABLE")
        self.assertNotIn("road graph unreadable", envelope["error"]["message"])

    async def rank_with_coverage_dirs(self, merged: Path, snapshot: Path):
        candidate_ranking.load_coverage.cache_clear()
        self.addCleanup(candidate_ranking.load_coverage.cache_clear)
        with mock.patch.object(candidate_ranking, "COVERAGE_MERGED", merged), \
                mock.patch.object(candidate_ranking, "COVERAGE_SNAPSHOT", snapshot):
            async with Client(self.server) as client:
                return await self.call(client, "rank_candidate_centers", {"limit": 2})

    async def test_missing_coverage_handoff_is_coverage_unavailable(self):
        with TemporaryDirectory() as tmp:
            envelope = await self.rank_with_coverage_dirs(Path(tmp) / "a", Path(tmp) / "b")
        self.assertEqual(envelope["error"]["code"], "COVERAGE_UNAVAILABLE")

    async def test_corrupt_coverage_handoff_is_a_structured_error(self):
        with TemporaryDirectory() as tmp:
            merged = Path(tmp)
            (merged / "community_coverage.csv").write_text("place_id,unexpected\nX,1\n",
                                                           encoding="utf-8")
            envelope = await self.rank_with_coverage_dirs(merged, merged / "none")
        self.assertEqual(envelope["error"]["code"], "SCENARIO_UNAVAILABLE")
        self.assertTrue(any(e["event"] == "candidates_ranked_failed" for e in self.events()))

    # -------------------------------------------------------------- invalid params

    async def test_invalid_parameters_return_coded_errors(self):
        calls = [
            ("retrieve_official_documents", {"query": "hospital", "limit": 0}, "INVALID_LIMIT"),
            ("rank_candidate_centers", {"limit": 0}, "INVALID_LIMIT"),
            ("rank_candidate_centers", {"candidates": [dict(SETTLEMENT_POINT, crs="EPSG:32636")]},
             "INVALID_COORDINATE"),
            ("rank_candidate_centers", {"community_risk": {"X": 2.0}}, "INVALID_RISK"),
            ("aggregate_health_access_risk",
             {"records": [{"features": FIXTURE_EXAMPLES[0]}], "level": "district"},
             "INVALID_AGGREGATION"),
            ("aggregate_health_access_risk",
             {"records": [{"features": FIXTURE_EXAMPLES[0]}], "min_group_size": 1},
             "INVALID_AGGREGATION"),
            ("explain_risk_prediction",
             {"features": dict(FIXTURE_EXAMPLES[0], transport_mode="rocket")}, "INVALID_FEATURES"),
        ]
        traces = set()
        async with Client(self.server) as client:
            for tool, arguments, code in calls:
                with self.subTest(tool=tool, code=code):
                    envelope = await self.call(client, tool, arguments)
                    self.assertEqual(envelope["error"]["code"], code)
                    traces.add(envelope["error"]["trace_id"])
        self.assertEqual(len(traces), len(calls))

    async def test_wrong_argument_types_are_rejected_before_the_tool_runs(self):
        # The MCP library validates argument types first; such errors carry no
        # project error code or trace ID (reported in docs/handoffs/SCRUM-23.md).
        async with Client(self.server) as client:
            result = await client.call_tool("predict_health_access_risk", {"features": "oops"})
        self.assertTrue(result.is_error)

    # -------------------------------------------------------------- multi-tool

    @staticmethod
    def assessed_community():
        coverage = candidate_ranking.load_coverage(str(PROJECT_ROOT))
        return next(c for c in coverage["communities"]
                    if c["node_id"] is not None
                    and c["coverage_band"] != "unassessed_snap_too_far")

    async def test_aggregate_risk_feeds_candidate_ranking_in_one_session(self):
        # The default SVM returns no probability; ranking uses the predicted share.
        community = self.assessed_community()
        records = [{"community_id": community["place_id"], "features": FIXTURE_EXAMPLES[3]}] * 3
        async with Client(self.server) as client:
            aggregate = await self.call(client, "aggregate_health_access_risk",
                                        {"records": records, "min_group_size": 3})
            risk = candidate_ranking.community_risk_from_aggregate(aggregate["data"])
            ranking = await self.call(client, "rank_candidate_centers",
                                      {"limit": 3, "community_risk": risk})
            evidence = await self.call(client, "retrieve_official_documents",
                                       {"query": "survey response rate", "limit": 2})
        selection = json.loads((PROJECT_ROOT / access_risk.EVALUATED_MODEL).read_text(encoding="utf-8"))
        self.assertEqual(aggregate["data"]["model"]["model_id"], selection["model_id"])
        self.assertIsNone(aggregate["data"]["rows"][0]["mean_probability_access_difficulty"])
        self.assertEqual(risk, {community["place_id"]: 1.0})
        self.assertGreater(ranking["data"]["weights"]["risk_benefit"], 0)
        self.assertEqual(ranking["data"]["communities"]["with_risk_value"], 1)
        # Computed results and retrieved evidence stay apart.
        self.assertEqual(evidence["data"]["evidence_type"], "retrieved_documents")
        self.assertNotIn("passages", ranking["data"])
        traces = [aggregate["trace_id"], ranking["trace_id"], evidence["trace_id"]]
        self.assertEqual(len(set(traces)), 3)
        logged = {e["event"]: e["trace_id"] for e in self.events()}
        self.assertEqual(logged["risk_aggregated"], aggregate["trace_id"])
        self.assertEqual(logged["candidates_ranked"], ranking["trace_id"])
        self.assertEqual(logged["documents_retrieved"], evidence["trace_id"])

    # -------------------------------------------------------------- claims

    async def test_outputs_make_no_unsupported_live_planning_or_causal_claims(self):
        calls = [
            ("predict_health_access_risk", {"features": FIXTURE_EXAMPLES[1]}),
            ("explain_risk_prediction", {"features": FIXTURE_EXAMPLES[2]}),
            ("rank_candidate_centers", {"limit": 5}),
            ("retrieve_official_documents", {"query": "survey response rate"}),
        ]
        async with Client(self.server) as client:
            payloads = {tool: (await self.call(client, tool, arguments))["data"]
                        for tool, arguments in calls}
        for tool, data in payloads.items():
            with self.subTest(tool=tool):
                self.assertEqual(unsupported_claims(data), [])
        risk_warnings = " ".join(payloads["predict_health_access_risk"]["warnings"])
        self.assertIn("not a live travel time", risk_warnings)
        self.assertIn("not current conditions", risk_warnings)
        explanation = payloads["explain_risk_prediction"]["explanation"]
        self.assertTrue(any("not causal" in item for item in explanation["limitations"]))
        ranking = payloads["rank_candidate_centers"]
        self.assertEqual(ranking["travel_time_type"], "estimated_modelled_not_live")
        self.assertTrue(all(c["recommendation_status"] == "indicative" for c in ranking["ranked"]))
        ranking_warnings = " ".join(ranking["warnings"])
        self.assertIn("not legally approved", ranking_warnings)
        self.assertIn("not a legal, land-ownership or permit determination", ranking_warnings)
        self.assertIn("separate", payloads["retrieve_official_documents"]["grounding_note"])

    def test_claim_checker_catches_unsupported_wording(self):
        self.assertTrue(unsupported_claims({"warnings": ["Route reflects real-time traffic."]}))
        self.assertTrue(unsupported_claims({"notes": ["This site is approved."]}))
        self.assertTrue(unsupported_claims({"explanation": ["Low income causes difficulty."]}))
        self.assertEqual(unsupported_claims({"warnings": ["These are not live travel times."]}), [])


class EvaluatedRuntimeTests(unittest.TestCase):
    """The registered SCRUM-17 models, as handed off by SCRUM-18."""

    def test_every_evaluated_model_is_consistent_and_ready(self):
        index = json.loads((PROJECT_ROOT / "artifacts/evaluation/runtime_registry.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(len(index["models"]), 5)
        for model in index["models"]:
            with self.subTest(model=model["model_id"]):
                report = runtime_check.verify_runtime(PROJECT_ROOT, model["model_id"])
                self.assertEqual([c for c in report["checks"] if not c["passed"]], [])
                self.assertTrue(report["ready_for_handoff"])

    def test_default_model_reports_what_its_date_means(self):
        with mock.patch.dict("os.environ", {MODEL_ENV: ""}):
            result = access_risk.predict_risk(PROJECT_ROOT, FIXTURE_EXAMPLES[0])
        _validator("access_risk_result").validate(result)
        self.assertEqual(result["model"]["evaluation_stage"], "final_test")
        # The registry date is the evaluation time, so the result must say so.
        self.assertIn("fitting time is not recorded", result["model"]["trained_at_note"])


class RetrievalEvidenceTests(unittest.TestCase):
    def doc(self, document_id, title, date):
        return engine.Document(
            document_id=document_id, title=title, organization="Test Ministry",
            publication_date=date, date_note=None, source_url="https://example.org",
            dataset_id=None, document_type="official_document", data_status="real")

    def retrieve_with(self, documents, passages, query):
        index = engine.EvidenceIndex(documents, passages, {
            "documents": len(documents), "passages": len(passages), "by_type": {},
            "official_documents_skipped": [], "official_documents_available": bool(documents)})
        with mock.patch.object(engine, "_cached_index", return_value=index):
            result = engine.retrieve(PROJECT_ROOT, query)
        _validator("document_retrieval_result").validate(result)
        return result

    def test_empty_index_is_insufficient_evidence_without_an_answer(self):
        result = self.retrieve_with([], [], "ambulance response time standard")
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["answer"], engine.INSUFFICIENT_MESSAGE)
        self.assertEqual((result["passages"], result["answer_sources"]), ([], []))

    def test_sources_from_different_dates_are_cited_separately_and_flagged(self):
        documents = [self.doc("official:old", "Ambulance standard 2015", "2015-03-01"),
                     self.doc("official:new", "Ambulance standard 2022", "2022-06-01")]
        passages = [
            engine.Passage("official:old:0", "official:old", "Text",
                           "The ambulance response time target is 20 minutes in rural areas."),
            engine.Passage("official:new:0", "official:new", "Text",
                           "The ambulance response time target is 15 minutes in rural areas."),
        ]
        result = self.retrieve_with(documents, passages, "ambulance response time target rural")
        self.assertEqual(result["status"], "supported")
        self.assertIn("[1]", result["answer"])
        self.assertIn("[2]", result["answer"])
        self.assertEqual({s["date"] for s in result["answer_sources"]}, {"2015-03-01", "2022-06-01"})
        conflict = [w for w in result["warnings"] if "different dates" in w]
        self.assertEqual(len(conflict), 1)
        self.assertIn("do not combine them", conflict[0])

    def test_one_dated_source_has_no_date_warning(self):
        documents = [self.doc("official:one", "Ambulance standard 2022", "2022-06-01")]
        passages = [engine.Passage("official:one:0", "official:one", "Text",
                                   "The ambulance response time target is 15 minutes in rural areas.")]
        result = self.retrieve_with(documents, passages, "ambulance response time target")
        self.assertEqual(len(result["answer_sources"]), 1)
        self.assertFalse(any("different dates" in w for w in result["warnings"]))


class RegistryModelFailureTests(unittest.TestCase):
    """Missing, altered or version-mismatched models are MODEL_UNAVAILABLE, not PREDICTION_FAILED."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for relative in (access_risk.PLACES_FILE, access_risk.REFERENCE_FILE):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(PROJECT_ROOT / relative, target)
        rows = [dict(example, estimated_travel_time_minutes=float(t))
                for example in FIXTURE_EXAMPLES for t in (5, 15, 40, 80)]
        X = pd.concat([prediction_frame(row) for row in rows], ignore_index=True)
        y = [int(row["estimated_travel_time_minutes"] >= 30) for row in rows]
        pipeline = build_pipeline(LogisticRegression(max_iter=1000)).fit(X, y)
        self.entry = save_model(
            self.root / access_risk.REGISTRY_DIR, model_name="final-fixture", pipeline=pipeline,
            metadata={"data_status": "synthetic",
                      "class_mapping": {"0": "No reported access difficulty",
                                        "1": "Reported access difficulty"},
                      "score_method": "predict_proba", "threshold": 0.5,
                      "metrics": {"f1": 0.8}, "feature_names": ["travel"],
                      "evaluation_stage": "final_test"},
            sample_request={"schema_version": "1.0", "features": FIXTURE_EXAMPLES[0]})
        self.bundle = self.root / access_risk.REGISTRY_DIR / self.entry["model_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def assert_unavailable(self, message):
        with self.assertRaises(ScenarioError) as caught:
            access_risk.predict_risk(self.root, FIXTURE_EXAMPLES[0], model_id=self.entry["model_id"])
        self.assertEqual(caught.exception.code, "MODEL_UNAVAILABLE")
        self.assertIn(message, str(caught.exception))

    def test_deleted_model_file(self):
        (self.bundle / "pipeline.joblib").unlink()
        self.assert_unavailable("is missing")

    def test_altered_model_file(self):
        with (self.bundle / "pipeline.joblib").open("ab") as handle:
            handle.write(b"tampered")
        self.assert_unavailable("does not match its registry checksum")

    def test_model_saved_with_another_scikit_learn_version(self):
        path = self.bundle / "model.json"
        entry = json.loads(path.read_text(encoding="utf-8"))
        entry["sklearn_version"] = "1.10.0"
        path.write_text(json.dumps(entry), encoding="utf-8")
        self.assert_unavailable("saved with scikit-learn 1.10.0")

    def test_runtime_check_passes_for_a_consistent_final_test_model(self):
        report = runtime_check.verify_runtime(self.root, self.entry["model_id"])
        failed = [c for c in report["checks"] if not c["passed"]]
        self.assertEqual(failed, [])
        self.assertTrue(report["ready_for_handoff"])

    def test_runtime_check_reports_a_training_cv_model_as_not_ready(self):
        path = self.bundle / "model.json"
        entry = json.loads(path.read_text(encoding="utf-8"))
        entry["evaluation_stage"] = "training_cv"
        path.write_text(json.dumps(entry), encoding="utf-8")
        report = runtime_check.verify_runtime(self.root, self.entry["model_id"])
        self.assertTrue(report["runtime_consistent"])
        self.assertFalse(report["ready_for_handoff"])

    def test_runtime_check_reports_an_unavailable_model(self):
        (self.bundle / "pipeline.joblib").unlink()
        report = runtime_check.verify_runtime(self.root, self.entry["model_id"])
        self.assertFalse(report["runtime_consistent"])
        self.assertIn("MODEL_UNAVAILABLE", report["checks"][-1]["detail"])


if __name__ == "__main__":
    unittest.main()
