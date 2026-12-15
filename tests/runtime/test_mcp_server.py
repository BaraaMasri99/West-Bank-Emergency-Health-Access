import json
import unittest
from pathlib import Path

from mcp import Client

from emergency_health_access.runtime.mcp_server import create_server


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _structured_payload(result):
    payload = result.structured_content
    if payload is None and result.content and hasattr(result.content[0], "text"):
        payload = json.loads(result.content[0].text)
    if isinstance(payload, dict) and set(payload) == {"result"}:
        return payload["result"]
    return payload


class MCPServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_lookup_returns_crs_and_units(self):
        async with Client(create_server(PROJECT_ROOT)) as client:
            result = await client.call_tool(
                "get_gis_source",
                {"source_id": "road_network_osm_derived"},
            )

        self.assertFalse(result.is_error)
        payload = _structured_payload(result)
        source = payload["data"]
        self.assertEqual(source["crs"], "EPSG:4326")
        self.assertEqual(
            source["units"]["distance"],
            "metres after projection to a suitable metric CRS",
        )
        self.assertIsNone(source["source_date"])
        self.assertTrue(source["source_date_note"])

    async def test_search_returns_pcbs_metadata_and_excludes_synthetic(self):
        async with Client(create_server(PROJECT_ROOT)) as client:
            result = await client.call_tool(
                "search_gis_sources",
                {"query": "PCBS access health", "limit": 20},
            )

        self.assertFalse(result.is_error)
        payload = _structured_payload(result)
        self.assertEqual(payload["schema_version"], "1.0")
        self.assertTrue(payload["trace_id"])
        dataset_ids = {source["dataset_id"] for source in payload["data"]}
        self.assertIn("pcbs_ahss_2003_metadata", dataset_ids)
        self.assertNotIn("synthetic_health_access_training", dataset_ids)

    async def test_unknown_source_is_an_explicit_error_with_trace_id(self):
        async with Client(create_server(PROJECT_ROOT)) as client:
            result = await client.call_tool(
                "get_gis_source",
                {"source_id": "missing_dataset"},
            )

        self.assertTrue(result.is_error)
        message = result.content[0].text
        self.assertIn("SOURCE_NOT_FOUND", message)
        error_json = message[message.index("{") :]
        error = json.loads(error_json)["error"]
        self.assertTrue(error["trace_id"])
        self.assertFalse(error["retryable"])

    async def test_search_rejects_out_of_range_limit(self):
        async with Client(create_server(PROJECT_ROOT)) as client:
            result = await client.call_tool(
                "search_gis_sources",
                {"query": "roads", "limit": 21},
            )

        self.assertTrue(result.is_error)
        message = result.content[0].text
        self.assertIn("INVALID_LIMIT", message)
        error = json.loads(message[message.index("{") :])["error"]
        self.assertTrue(error["trace_id"])


if __name__ == "__main__":
    unittest.main()
