"""SCRUM-16 tools through a live MCP client, validated against the shared contracts."""
import io
import json
import logging
import unittest
from unittest import mock

from mcp import Client

from emergency_health_access.gis.access_risk import FIXTURE_EXAMPLES, FIXTURE_MODE, MODEL_ENV
from emergency_health_access.runtime.member_tools import MEMBER_TOOLS
from emergency_health_access.runtime.mcp_server import JSONFormatter, create_server
from tests.runtime.test_mcp_contracts import PROJECT_ROOT, _error_envelope, _validator
from tests.runtime.test_mcp_server import _structured_payload


class MemberToolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        patcher = mock.patch.dict("os.environ", {MODEL_ENV: FIXTURE_MODE})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = create_server(PROJECT_ROOT)
        self.log_stream = io.StringIO()
        self.handler = logging.StreamHandler(self.log_stream)
        self.handler.setFormatter(JSONFormatter())
        logging.getLogger("emergency_health_access.mcp").addHandler(self.handler)
        self.addCleanup(logging.getLogger("emergency_health_access.mcp").removeHandler, self.handler)

    async def test_member_tools_are_registered_alongside_existing_tools(self):
        async with Client(self.server) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        self.assertTrue(set(MEMBER_TOOLS) <= set(tools))
        self.assertIn("nearest_facility", tools)
        for name in MEMBER_TOOLS:
            self.assertTrue(tools[name].description)
            self.assertEqual(tools[name].input_schema["type"], "object")

    async def test_successes_match_the_success_schema_and_logs_share_trace_ids(self):
        success, log_event = _validator("mcp_success"), _validator("mcp_log_event")
        calls = [
            ("predict_health_access_risk", {"features": FIXTURE_EXAMPLES[1]}),
            ("explain_risk_prediction", {"features": FIXTURE_EXAMPLES[2]}),
            ("aggregate_health_access_risk", {"records": [
                {"community_id": "WB_PLACE_PRCS_0_0EA3380D26", "features": FIXTURE_EXAMPLES[0]}] * 3,
                "min_group_size": 3}),
            ("rank_candidate_centers", {"limit": 3}),
            ("retrieve_official_documents", {"query": "survey response rate", "limit": 2}),
        ]
        payloads = {}
        async with Client(self.server) as client:
            for tool, arguments in calls:
                with self.subTest(tool=tool):
                    result = await client.call_tool(tool, arguments)
                    self.assertFalse(result.is_error, result.content)
                    payload = _structured_payload(result)
                    success.validate(payload)
                    payloads[tool] = payload
        data_schemas = {
            "predict_health_access_risk": "access_risk_result",
            "explain_risk_prediction": "access_risk_result",
            "aggregate_health_access_risk": "access_risk_result",
            "rank_candidate_centers": "candidate_ranking_result",
            "retrieve_official_documents": "document_retrieval_result",
        }
        for tool, name in data_schemas.items():
            with self.subTest(data_schema=name, tool=tool):
                _validator(name).validate(payloads[tool]["data"])
        events = [json.loads(line) for line in self.log_stream.getvalue().splitlines()]
        for event in events:
            log_event.validate(event)
        traced = {e["trace_id"] for e in events if e["event"] == "risk_predicted"}
        self.assertIn(payloads["predict_health_access_risk"]["trace_id"], traced)
        self.assertEqual(payloads["rank_candidate_centers"]["data"]["recommendation_status"], "indicative")
        self.assertLessEqual(len(payloads["rank_candidate_centers"]["data"]["ranked"]), 3)
        self.assertEqual(payloads["retrieve_official_documents"]["data"]["status"], "supported")

    async def test_rejections_match_the_error_schema(self):
        error = _validator("mcp_error")
        bad_features = dict(FIXTURE_EXAMPLES[0], household_size=1, elderly_members=2)
        calls = [
            ("predict_health_access_risk", {"features": bad_features}, "INVALID_FEATURES"),
            ("predict_health_access_risk", {"features": FIXTURE_EXAMPLES[0], "model_id": "nope"},
             "MODEL_UNAVAILABLE"),
            ("predict_health_access_risk", {"features": FIXTURE_EXAMPLES[0], "community_id": "nowhere"},
             "COMMUNITY_NOT_FOUND"),
            ("aggregate_health_access_risk", {"records": [], "level": "community"}, "INVALID_RECORDS"),
            ("rank_candidate_centers", {"threshold_min": 45}, "INVALID_THRESHOLD"),
            ("rank_candidate_centers", {"weights": {"planning": -2}}, "INVALID_WEIGHTS"),
            ("retrieve_official_documents", {"query": " "}, "INVALID_QUERY"),
        ]
        async with Client(self.server) as client:
            for tool, arguments, code in calls:
                with self.subTest(code=code):
                    result = await client.call_tool(tool, arguments)
                    self.assertTrue(result.is_error)
                    envelope = _error_envelope(result)
                    error.validate(envelope)
                    self.assertEqual(envelope["error"]["code"], code)


if __name__ == "__main__":
    unittest.main()
