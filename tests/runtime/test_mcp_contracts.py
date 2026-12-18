"""Check live MCP server output against the published SCRUM-5 contracts.

These tests exercise the real server in memory and validate what it actually
emits (success envelopes, error envelopes, log lines, tool registrations and
catalogue records) against the JSON schemas other modules are told to rely on.
"""

import io
import json
import logging
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from mcp import Client

from emergency_health_access.registry.gis_catalog import load_catalog
from emergency_health_access.runtime.mcp_server import JSONFormatter, create_server
from tests.runtime.test_mcp_server import _structured_payload


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CORE_TOOLS = {"list_gis_sources", "get_gis_source", "search_gis_sources"}


def _validator(name):
    schema = json.loads(
        (PROJECT_ROOT / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _error_envelope(result):
    message = result.content[0].text
    return json.loads(message[message.index("{") :])


class EnvelopeAndLogContractTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = create_server(PROJECT_ROOT)
        self.log_stream = io.StringIO()
        self.log_handler = logging.StreamHandler(self.log_stream)
        self.log_handler.setFormatter(JSONFormatter())
        logging.getLogger("emergency_health_access.mcp").addHandler(self.log_handler)

    async def asyncTearDown(self):
        logging.getLogger("emergency_health_access.mcp").removeHandler(self.log_handler)

    def _log_events(self):
        return [json.loads(line) for line in self.log_stream.getvalue().splitlines()]

    async def test_successful_tool_results_match_the_success_schema(self):
        success = _validator("mcp_success")
        calls = [
            ("list_gis_sources", {}),
            ("list_gis_sources", {"status": "metadata"}),
            ("get_gis_source", {"source_id": "planning_and_areas_abc"}),
            ("search_gis_sources", {"query": "health facility", "limit": 3}),
        ]
        async with Client(self.server) as client:
            for tool, arguments in calls:
                with self.subTest(tool=tool, arguments=arguments):
                    result = await client.call_tool(tool, arguments)
                    self.assertFalse(result.is_error)
                    success.validate(_structured_payload(result))

    async def test_every_rejection_matches_the_error_schema(self):
        error = _validator("mcp_error")
        calls = [
            ("list_gis_sources", {"status": "live"}, "INVALID_STATUS"),
            ("get_gis_source", {"source_id": "missing_dataset"}, "SOURCE_NOT_FOUND"),
            ("search_gis_sources", {"query": "   "}, "INVALID_QUERY"),
            ("search_gis_sources", {"query": "roads", "limit": 0}, "INVALID_LIMIT"),
        ]
        async with Client(self.server) as client:
            for tool, arguments, code in calls:
                with self.subTest(code=code):
                    result = await client.call_tool(tool, arguments)
                    self.assertTrue(result.is_error)
                    envelope = _error_envelope(result)
                    error.validate(envelope)
                    self.assertEqual(envelope["error"]["code"], code)

    async def test_wrong_argument_types_get_the_project_error_envelope(self):
        # The MCP library rejects these before the tool runs, for core and teammates' tools alike.
        error = _validator("mcp_error")
        calls = [
            ("search_gis_sources", {"query": "roads", "limit": "five"}, "limit"),
            ("predict_health_access_risk", {"features": "not a record"}, "features"),
            ("get_coverage_baseline", {"threshold_min": "ten"}, "threshold_min"),
            ("nearest_facility", {}, "origin"),
        ]
        trace_ids = set()
        async with Client(self.server) as client:
            for tool, arguments, field in calls:
                with self.subTest(tool=tool):
                    result = await client.call_tool(tool, arguments)
                    self.assertTrue(result.is_error)
                    envelope = _error_envelope(result)
                    error.validate(envelope)
                    self.assertEqual(envelope["error"]["code"], "INVALID_ARGUMENTS")
                    self.assertIn(field, envelope["error"]["message"])
                    self.assertNotIn("not a record", envelope["error"]["message"])
                    trace_ids.add(envelope["error"]["trace_id"])
            valid = await client.call_tool("get_coverage_baseline", {"threshold_min": 10})
            self.assertFalse(valid.is_error)

        self.assertEqual(len(trace_ids), len(calls))
        logged = {e["trace_id"] for e in self._log_events() if e.get("error_code") == "INVALID_ARGUMENTS"}
        self.assertEqual(logged, trace_ids)

    async def test_log_lines_match_the_log_schema_and_share_the_trace_id(self):
        log_event = _validator("mcp_log_event")
        async with Client(self.server) as client:
            ok = _structured_payload(
                await client.call_tool("get_gis_source", {"source_id": "road_network_osm_derived"})
            )
            failed = _error_envelope(
                await client.call_tool("get_gis_source", {"source_id": "missing_dataset"})
            )

        events = self._log_events()
        self.assertTrue(events)
        for event in events:
            log_event.validate(event)
        by_name = {event["event"]: event for event in events}
        self.assertEqual(by_name["source_get"]["trace_id"], ok["trace_id"])
        self.assertEqual(by_name["mcp_tool_error"]["trace_id"], failed["error"]["trace_id"])
        self.assertEqual(by_name["mcp_tool_error"]["error_code"], "SOURCE_NOT_FOUND")

    async def test_core_tools_are_registered_with_descriptions_and_input_schemas(self):
        async with Client(self.server) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}

        self.assertTrue(CORE_TOOLS <= set(tools))
        for name, tool in tools.items():
            with self.subTest(tool=name):
                self.assertTrue(tool.description)
                self.assertEqual(tool.input_schema.get("type"), "object")


class SourceCatalogueContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {source.dataset_id: source for source in load_catalog(PROJECT_ROOT)}

    def test_every_catalogue_record_matches_the_spatial_layer_schema(self):
        validator = _validator("spatial_layer")
        for dataset_id, source in self.sources.items():
            with self.subTest(dataset_id=dataset_id):
                validator.validate(source.as_dict())

    def test_risk_candidate_and_planning_inputs_are_registered(self):
        required = {
            # Scenario 2: PCBS risk inputs.
            "pcbs_ahss_2003_metadata",
            "pcbs_ahss_2003_variables",
            "synthetic_health_access_training",
            # Scenario 5: candidates, planning layers, demand and roads.
            "synthetic_candidate_zones",
            "planning_and_areas_abc",
            "community_population_2017",
            "road_network_osm_derived",
        }
        self.assertTrue(required <= set(self.sources), required - set(self.sources))

    def test_planning_layer_contains_areas_a_b_c(self):
        source = self.sources["planning_and_areas_abc"]
        layer = json.loads((PROJECT_ROOT / source.relative_path).read_text(encoding="utf-8"))
        oslo = [
            feature
            for feature in layer["features"]
            if (feature["properties"] or {}).get("LayerName_English")
            == "Land Classification according Oslo Agreement"
        ]
        self.assertTrue(oslo)

    def test_official_health_access_evidence_is_dated_and_rag_ready(self):
        official = [
            source
            for source in self.sources.values()
            if source.rag_eligible and "PCBS" in source.source_name
        ]
        self.assertTrue(official)
        for source in official:
            with self.subTest(dataset_id=source.dataset_id):
                self.assertNotEqual(source.data_status, "synthetic")
                self.assertTrue(source.source_date)
                self.assertTrue(source.source_date_note)
                self.assertTrue(source.limitations)

    def test_synthetic_sources_carry_warnings(self):
        for source in self.sources.values():
            if source.data_status == "synthetic":
                with self.subTest(dataset_id=source.dataset_id):
                    self.assertFalse(source.rag_eligible)
                    self.assertTrue(source.warning)


if __name__ == "__main__":
    unittest.main()
