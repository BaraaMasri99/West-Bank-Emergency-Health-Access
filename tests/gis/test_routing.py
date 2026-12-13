"""Routing, scenario, MCP and Streamlit checks for SCRUM-10."""
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator
from mcp import Client
import networkx as nx
from streamlit.testing.v1 import AppTest

from emergency_health_access.gis.routing import GISError, RoutingService, routing_service
from emergency_health_access.gis.scenario_requests import SCENARIOS, dispatch
from emergency_health_access.runtime.mcp_server import create_server
from tests.runtime.test_mcp_server import _structured_payload

ROOT = Path(__file__).resolve().parents[2]


def contract(name):
    result = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text())
    Draft202012Validator.check_schema(result)
    return Draft202012Validator(result)


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.service = routing_service(ROOT)

    def test_real_network_route_and_distinct_alternate(self):
        service = self.service
        origin = service.resolve_place("Nablus")
        self.assertEqual(origin["place_id"], service.resolve_place("نابلس")["place_id"])
        contract("place").validate(origin)
        result = service.nearest_facility(origin)
        alternate = service.calculate_alternative_route(origin, result["facility"]["facility_id"])
        for data in (result, alternate):
            contract("emergency_route").validate(data)
            contract("facility").validate(data["facility"])
            self.assertTrue(data["facility"]["emergency_capability_indicated"])
            self.assertEqual(len(data["geometry"]["coordinates"]), len(data["legs"]))
            self.assertAlmostEqual(data["total_minutes"], sum(leg["minutes"] for leg in data["legs"]),
                                   delta=0.0001)
            self.assertTrue(any(source["source_date"] for source in data["evidence"]))
        self.assertEqual(result["facility"]["facility_id"], "WB_FAC_01300")
        self.assertNotEqual(result["legs"], alternate["legs"])
        self.assertGreaterEqual(alternate["total_minutes"], result["total_minutes"])

    def test_input_errors_and_facility_filters(self):
        service = self.service
        for code, action in (
            ("INVALID_COORDINATE", lambda: service.resolve_place("181, 90")),
            ("PLACE_NOT_FOUND", lambda: service.resolve_place("missing locality")),
            ("SNAP_TOO_FAR", lambda: service.nearest_facility({"longitude": 0, "latitude": 0})),
            ("FACILITY_NOT_FOUND", lambda: service.calculate_emergency_route({}, "missing")),
            ("SOURCE_NOT_FOUND", lambda: service.describe_spatial_layer("missing")),
            ("INVALID_FACILITY_CLASS", lambda: service.search_facilities(facility_class="other")),
        ):
            with self.subTest(code=code), self.assertRaises(GISError) as error:
                action()
            self.assertEqual(error.exception.code, code)
        hospitals = service.search_facilities(facility_class="hospital", limit=5)
        self.assertTrue(hospitals)
        self.assertTrue(all(f["facility_class"] == "hospital"
                            and f["emergency_capability_indicated"] for f in hospitals))

    def test_directed_disconnection_and_parallel_alternate(self):
        service = RoutingService(ROOT)
        origin = {"longitude": 35.2, "latitude": 31.9}
        destination = {"longitude": 35.201, "latitude": 31.9}
        near = {"longitude": 35.2001, "latitude": 31.9}
        service.nodes = {key: service.projection.transform(point["longitude"], point["latitude"])
                         for key, point in enumerate([origin, destination, near], start=1)}
        service.facilities = {
            "reachable": {"facility_id": "reachable", "facility_class": "hospital",
                          "emergency_capability_indicated": True, **destination},
            "near": {"facility_id": "near", "facility_class": "hospital",
                     "emergency_capability_indicated": True, **near},
        }
        graph = nx.MultiDiGraph()
        graph.add_nodes_from([1, 2, 3])
        graph.add_edge(3, 1, key=7, minutes=1, length_m=30, road_id="reverse", traversal="reverse")
        graph.add_edge(1, 2, key=8, minutes=2, length_m=100, road_id="first", traversal="forward")
        service.graph = graph
        service.geometry = {str(k): [[35.2, 31.9], [35.201, 31.9]] for k in (7, 8, 9)}
        self.assertEqual(service.nearest_facility(origin)["facility"]["facility_id"], "reachable")
        with self.assertRaises(GISError) as error:
            service.calculate_emergency_route(origin, "near")
        self.assertEqual(error.exception.code, "DISCONNECTED")
        with self.assertRaises(GISError) as error:
            service.calculate_alternative_route(origin, "reachable")
        self.assertEqual(error.exception.code, "NO_ALTERNATE")

        graph.add_edge(1, 2, key=9, minutes=3, length_m=115, road_id="parallel", traversal="forward")
        del service.__dict__["alternate_graph"]
        alt = service.calculate_alternative_route(origin, "reachable")
        self.assertEqual(alt["legs"][0]["segment_fid"], 9)

    def test_bilingual_dispatch_and_all_panel_contracts(self):
        queries = {"nearest_facility": "أقرب مستشفى من نابلس", "access_risk": "historical access risk",
                   "coverage": "show coverage gaps", "road_closure": "show road closure detour",
                   "candidate_centres": "find candidate centres"}
        self.assertEqual(set(queries), set(SCENARIOS))
        for scenario, query in queries.items():
            with self.subTest(scenario=scenario):
                result = dispatch(self.service, query)
                self.assertEqual(result["scenario_id"], scenario)
                if scenario == "nearest_facility":
                    self.assertEqual(result["route"]["facility"]["facility_class"], "hospital")
                else:
                    self.assertEqual(result["status"], "awaiting_backend")
                    self.assertTrue(result["evidence"])
                    fixture = {"status": "complete", "rows": [{"feature_id": "fixture"}], "layers": []}
                    actual = dispatch(self.service, query, handlers={scenario: lambda request: fixture})
                    self.assertEqual(actual["rows"], fixture["rows"])


class GISInterfaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_six_tools_and_typed_error(self):
        origin = {"longitude": 35.263, "latitude": 32.221}
        server = create_server(ROOT)
        async with Client(server) as client:
            async def invoke(name, args):
                result = await client.call_tool(name, args)
                self.assertFalse(result.is_error, result.content)
                return _structured_payload(result)["data"]

            point = await invoke("resolve_place", {"query": "Nablus"})
            origin.update(longitude=point["longitude"], latitude=point["latitude"])
            self.assertTrue(await invoke("search_facilities", {"facility_class": "hospital"}))
            route = await invoke("nearest_facility", {"origin": origin})
            args = {"origin": origin, "destination_facility_id": route["facility"]["facility_id"]}
            contract("emergency_route").validate(await invoke("calculate_emergency_route", args))
            self.assertEqual((await invoke("calculate_alternative_route", args))["route_kind"], "alternate")
            self.assertEqual((await invoke("describe_spatial_layer",
                                          {"layer_id": "road_network_osm_derived"}))["crs"], "EPSG:4326")
            error = await client.call_tool("nearest_facility", {"origin": {"longitude": 999, "latitude": 0}})
            self.assertTrue(error.is_error)
            message = error.content[0].text
            payload = json.loads(message[message.index("{"):])
            contract("mcp_error").validate(payload)
            self.assertEqual(payload["error"]["code"], "INVALID_COORDINATE")


class GISAppTests(unittest.TestCase):
    def test_gis_page_runs_route_and_switches_panels(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        app.sidebar.radio[0].set_value("GIS").run()
        app.text_input[0].set_value("Nearest emergency facility from Nablus")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state.gis_result["route"]["facility"]["facility_id"], "WB_FAC_01300")
        self.assertTrue(app.session_state.gis_result["alternate"])
        self.assertTrue(app.get("deck_gl_json_chart"))
        app.text_input[0].set_value("Find coverage gaps")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state.gis_result["scenario_id"], "coverage")
        self.assertEqual(app.session_state.gis_result["status"], "awaiting_backend")


    def test_shared_map_renders_the_four_downstream_provider_outputs(self):
        script = (
            "from pathlib import Path\n"
            "from emergency_health_access.ui.shell import render\n"
            f"root = Path({str(ROOT)!r})\n"
            "def fixture(request):\n"
            "    return {'status': 'complete', 'rows': [{'site': 'Fixture', 'value': 1}], "
            "'layers': [{'label': 'Fixture layer', 'geometry': {'type': 'FeatureCollection', "
            "'features': [{'type': 'Feature', 'properties': {}, 'geometry': "
            "{'type': 'Point', 'coordinates': [35.2, 32.2]}}]}}]}\n"
            "render(root, scenario_handlers=dict.fromkeys("
            "['access_risk', 'coverage', 'road_closure', 'candidate_centres'], fixture))\n"
        )
        app = AppTest.from_string(script, default_timeout=30).run()
        app.sidebar.radio[0].set_value("GIS").run()
        for text, key in (("Health access risk", "access_risk"), ("Coverage gaps", "coverage"),
                          ("Road closure", "road_closure"), ("Candidate centres", "candidate_centres")):
            with self.subTest(scenario=key):
                app.text_input[0].set_value(text)
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state.gis_result["scenario_id"], key)
                self.assertEqual(app.dataframe[0].value.iloc[0]["site"], "Fixture")
                self.assertIn("Fixture layer", [box.label for box in app.checkbox])
