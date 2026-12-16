"""End-to-end SCRUM-21 dashboard and MCP rehearsal against the packaged inputs."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mcp import Client
from streamlit.testing.v1 import AppTest

from emergency_health_access.gis.access_risk import (
    EVALUATED_MODEL, FIXTURE_EXAMPLES, FIXTURE_MODE, MODEL_ENV, REGISTRY_DIR, predict_risk,
)
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.gis.closure import load_closure, service_area_layer
from emergency_health_access.gis.routing import GISError, RoutingService
from emergency_health_access.runtime.mcp_server import create_server
from emergency_health_access.runtime.model_predictor import RegistryPredictor
from tests.gis.test_routing import contract
from tests.runtime.test_mcp_server import _structured_payload

ROOT = Path(__file__).resolve().parents[2]


class ClosureContractTests(unittest.TestCase):
    def test_reviewed_comparison_and_example_route(self):
        result = load_closure(ROOT)
        summary = result["summary"]
        self.assertEqual(summary["closure"]["virtual_closure_id"], "VCL_0018")
        self.assertEqual(summary["closure"]["scenario_status"], "hypothetical_not_observed")
        self.assertEqual(len(result["rows"]), 850)
        self.assertEqual(sum(row["affected"] for row in result["rows"]), 3)
        self.assertEqual(Counter(row["closure_band"] for row in result["rows"])["unreachable"], 46)
        self.assertEqual(Counter(row["closure_band"] for row in result["rows"])["unassessed_snap_too_far"], 161)
        for threshold, baseline, after in ((10, 455, 454), (20, 613, 613), (30, 640, 640)):
            key = f"within_{threshold}_min_communities"
            self.assertEqual((summary["baseline"][key], summary["after_closure"][key]), (baseline, after))
        urif = next(row for row in result["rows"] if row["name"] == "Urif")
        self.assertEqual((urif["baseline_minutes"], urif["closure_minutes"], urif["delta_minutes"]),
                         (9.4337, 10.1075, 0.6738))
        self.assertEqual(urif["baseline_centre_id"], urif["closure_centre_id"])
        for key, time in (("baseline_route", 9.4337), ("detour_route", 10.1075)):
            feature = result[key]["features"][0]
            self.assertEqual(feature["properties"]["place_id"], urif["place_id"])
            self.assertEqual(feature["properties"]["estimated_time_min"], time)
        self.assertNotEqual(result["baseline_route"], result["detour_route"])
        with self.assertRaises(GISError) as invalid:
            load_closure(ROOT, "VCL_9999")
        self.assertEqual(invalid.exception.code, "INVALID_CLOSURE")

    def test_all_reviewed_line_layers_preserve_threshold_and_feature_counts(self):
        for after, expected in ((False, (14550, 18495, 19152)), (True, (14547, 18494, 19151))):
            for threshold, count in zip((10, 20, 30), expected):
                with self.subTest(threshold=threshold, after=after):
                    layer = service_area_layer(ROOT, threshold, after_closure=after)
                    self.assertEqual(len(layer["features"]), count)
                    first = layer["features"][0]
                    self.assertEqual(first["properties"]["threshold_min"], threshold)
                    lon, lat = first["geometry"]["coordinates"][0]
                    self.assertTrue(34 < lon < 36 and 30 < lat < 34)

    def test_duplicate_place_requires_stable_id_and_missing_coordinates_are_rejected(self):
        service = RoutingService(ROOT)
        service.places = {
            key: {"place_id": key, "community_name_en": "Same Name", "community_name_ar": "متكرر",
                  "governorate": "District"} for key in ("PLACE_A", "PLACE_B")
        }
        with self.assertRaises(GISError) as error:
            service.resolve_place("Same Name")
        self.assertEqual(error.exception.code, "AMBIGUOUS_PLACE")
        self.assertIn("PLACE_A", str(error.exception))
        self.assertIn("PLACE_B", str(error.exception))
        self.assertEqual(service.resolve_place("PLACE_A")["place_id"], "PLACE_A")
        with self.assertRaises(GISError) as error:
            service.nearest_facility({"latitude": 32.2})
        self.assertEqual(error.exception.code, "INVALID_COORDINATE")


def registry_score(features):
    manifest = json.loads((ROOT / EVALUATED_MODEL).read_text(encoding="utf-8"))
    return RegistryPredictor(ROOT / REGISTRY_DIR).predict(
        manifest["model_id"], {"schema_version": "1.0", "features": features},
    )


class EvaluatedGISHandoffTests(unittest.TestCase):
    def test_packaged_registry_and_all_evaluation_reports_match_the_locked_run(self):
        manifest = json.loads((ROOT / EVALUATED_MODEL).read_text(encoding="utf-8"))
        base = ROOT / "artifacts/evaluation"
        comparison_path = base / "final_comparison.json"
        comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
        lock = json.loads((base / "final_test.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["status"], "completed")
        self.assertEqual(lock, comparison["locked_run"])
        self.assertEqual(comparison["selected_model"], manifest["model_family"])
        self.assertEqual(manifest["evaluation_completed_at"], lock["completed_at"])
        self.assertEqual(hashlib.sha256(comparison_path.read_bytes()).hexdigest(),
                         manifest["evaluation_comparison_sha256"])
        self.assertTrue(manifest["historical_test_already_seen"])
        digest = hashlib.sha256((ROOT / REGISTRY_DIR / manifest["model_id"] / "pipeline.joblib").read_bytes())
        self.assertEqual(digest.hexdigest(), lock["pipelines_sha256"][manifest["model_family"]])
        for name in lock["pipelines_sha256"]:
            report = json.loads((base / "final_test" / f"{name}.json").read_text(encoding="utf-8"))
            contract("model_evaluation_metadata").validate(report)
            self.assertEqual(report["model_id"], name)
        features = {**FIXTURE_EXAMPLES[0], "household_size": 9}
        expected = registry_score(features)
        with patch.dict("os.environ", {MODEL_ENV: ""}):
            risk = predict_risk(ROOT, features)
        self.assertEqual(risk["prediction"]["score"], expected["score"])
        self.assertEqual(risk["prediction"]["predicted_class"], expected["predicted_class"])

    def test_missing_evaluated_bundle_fails_without_silently_using_fixtures(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {MODEL_ENV: ""}):
            root = Path(directory)
            manifest = root / EVALUATED_MODEL
            manifest.parent.mkdir(parents=True)
            manifest.write_bytes((ROOT / EVALUATED_MODEL).read_bytes())
            with self.assertRaises(ScenarioError) as error:
                predict_risk(root, FIXTURE_EXAMPLES[0])
            self.assertEqual(error.exception.code, "MODEL_UNAVAILABLE")
        with patch.dict("os.environ", {MODEL_ENV: FIXTURE_MODE}):
            result = predict_risk(ROOT, FIXTURE_EXAMPLES[0])
        self.assertEqual(result["model"]["mode"], "fixture")


@patch.dict("os.environ", {MODEL_ENV: ""})
class ScenarioRehearsal(unittest.TestCase):
    def button(self, app, label):
        next(button for button in app.button if button.label == label).click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

    def layers(self, app):
        deck = json.loads(app.get("deck_gl_json_chart")[0].proto.json)
        return {layer["id"]: layer for layer in deck["layers"]}

    def test_five_real_scenarios_in_one_gis_session(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        app.sidebar.radio[0].set_value("GIS").run()
        app.text_input[0].set_value("Nearest hospital from Nablus")
        self.button(app, "Run GIS request")
        self.assertEqual(app.session_state.gis_result["scenario_id"], "nearest_facility")
        self.assertEqual(app.session_state.gis_result["route"]["facility"]["facility_class"], "hospital")
        self.assertIn("main", self.layers(app).keys())

        self.button(app, "Analyze access risk")
        displayed = app.session_state.gis_result["risk"]
        self.assertEqual(displayed["model"]["mode"], "registry")
        self.assertEqual(displayed["model"]["evaluation_stage"], "final_test")
        self.assertEqual(displayed["prediction"]["threshold"], 0)
        self.assertIsNone(displayed["prediction"]["probability_access_difficulty"])
        expected = registry_score(FIXTURE_EXAMPLES[0])
        self.assertEqual(displayed["model"]["model_id"], expected["model_id"])
        self.assertEqual(displayed["prediction"]["score"], expected["score"])
        self.assertEqual(displayed["prediction"]["predicted_class"], expected["predicted_class"])
        self.assertTrue(any(metric.label == "Decision score" for metric in app.metric))
        self.assertTrue(any("not independent validation" in message.value for message in app.warning))
        self.assertEqual(len(app.dataframe[0].value), 15)
        self.assertFalse(any("risk-aggregate" in key for key in self.layers(app)))
        risk_json = json.dumps([{"community_id": "WB_PLACE_PRCS_151160_654B5C20DB", "features": feature}
                               for feature in [*FIXTURE_EXAMPLES, FIXTURE_EXAMPLES[0]]])
        app.text_area[0].set_value(risk_json)
        self.button(app, "Analyze access risk")
        community_rows = app.dataframe[0].value
        self.assertEqual(community_rows["group_id"].tolist(), ["WB_PLACE_PRCS_151160_654B5C20DB"])
        risk_feature = self.layers(app)["risk-aggregate"]["data"]["features"][0]
        self.assertEqual(risk_feature["properties"]["group_id"], community_rows.iloc[0]["group_id"])
        self.assertEqual(risk_feature["geometry"]["type"], "Point")
        self.assertIsNone(risk_feature["properties"]["mean_probability_access_difficulty"])
        self.assertIsNotNone(risk_feature["properties"]["share_predicted_access_difficulty"])

        self.button(app, "Show coverage gaps")
        self.assertEqual(app.session_state.gis_result["scenario_id"], "coverage")
        self.assertEqual(int(next(item.value for item in app.metric if item.label == "Within threshold")), 455)

        self.button(app, "Compare road closure")
        self.assertEqual(app.session_state.gis_result["scenario_id"], "road_closure")
        self.assertEqual(len(app.dataframe[0].value), 3)
        for only_affected in (True, False):
            app.checkbox(key="closure_affected_only").set_value(only_affected).run()
            self.assertFalse(app.exception)
            table = app.dataframe[0].value
            layers = self.layers(app)
            points = layers["closure-communities"]["data"]["features"]
            self.assertEqual(len(points), 3 if only_affected else 850)
            self.assertEqual({row["properties"]["place_id"] for row in points}, set(table["Community ID"]))
            self.assertTrue({"closure-segment", "closure-baseline", "closure-detour"} <= layers.keys())
        self.assertTrue(any("hypothetical" in message.value for message in app.warning))
        app.checkbox(key="closure_show_service_areas").set_value(True).run()
        self.assertFalse(app.exception)
        layers = self.layers(app)
        self.assertEqual(len(layers["service-area-baseline"]["data"]["features"]), 14550)
        self.assertEqual(len(layers["service-area-after"]["data"]["features"]), 14547)

        last_risk = next(box for box in app.checkbox if box.label == "Use the last community risk aggregate for ranking")
        last_risk.set_value(True)
        next(button for button in app.button if button.label == "Rank candidate centres").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        ranking = app.session_state.gis_result["ranking"]
        self.assertEqual(ranking["communities"]["with_risk_value"], 1)
        self.assertGreater(ranking["weights"]["risk_benefit"], 0)
        last_risk = next(box for box in app.checkbox if box.label == "Use the last community risk aggregate for ranking")
        last_risk.set_value(False)
        self.button(app, "Rank candidate centres")
        self.assertEqual(app.session_state.gis_result["scenario_id"], "candidate_centres")
        ranking = app.session_state.gis_result["ranking"]
        self.assertEqual(ranking["recommendation_status"], "indicative")
        self.assertEqual(ranking["coverage_source"]["origin"], "merged")
        self.assertEqual(ranking["communities"]["unassessed"], 161)
        self.assertEqual(ranking["ranked_total"], 36)
        self.assertEqual(ranking["ranked"][0]["candidate_id"], "VCZ_015")
        markers = self.layers(app)["candidate-sites"]["data"]["features"]
        self.assertEqual(len(markers), 50)
        self.assertEqual({point["properties"]["candidate_id"] for point in markers},
                         set(app.dataframe[0].value["Candidate ID"]))
        self.assertTrue(app.session_state.gis_result["cited_documents"]["citations"])
        self.assertTrue(any(item.label == "Cited documents" for item in app.expander))


@patch.dict("os.environ", {MODEL_ENV: ""})
class ScenarioMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_scenario_tools_succeed_and_invalid_parameters_have_typed_errors(self):
        async with Client(create_server(ROOT)) as client:
            tools = await client.list_tools()
            names = [tool.name for tool in tools.tools]
            self.assertEqual(names.count("calculate_emergency_route"), 1)
            self.assertEqual(names.count("calculate_alternative_route"), 1)

            async def call(name, arguments):
                result = await client.call_tool(name, arguments)
                self.assertFalse(result.is_error, result.content)
                return _structured_payload(result)["data"]

            role = await call("resolve_place", {"query": "نابلس"})
            origin = {key: role[key] for key in ("longitude", "latitude")}
            route = await call("nearest_facility", {"origin": origin, "facility_class": "hospital"})
            contract("emergency_route").validate(route)
            risk = await call("predict_health_access_risk", {"features": FIXTURE_EXAMPLES[0]})
            contract("access_risk_result").validate(risk)
            expected = registry_score(FIXTURE_EXAMPLES[0])
            self.assertEqual(risk["model"]["model_id"], expected["model_id"])
            self.assertEqual(risk["model"]["evaluation_stage"], "final_test")
            self.assertEqual(risk["prediction"]["predicted_class"], expected["predicted_class"])
            self.assertEqual(risk["prediction"]["score"], expected["score"])
            self.assertEqual(risk["prediction"]["threshold"], 0)
            self.assertIsNone(risk["prediction"]["probability_access_difficulty"])
            coverage = await call("get_coverage_baseline", {"threshold_min": 20})
            self.assertEqual(sum(row["Coverage"] == "Within threshold" for row in coverage["rows"]), 613)
            closure = await call("get_road_closure_comparison", {"closure_id": "VCL_0018"})
            self.assertEqual(closure["summary"]["effect"]["new_unreachable_communities"], 0)
            ranking = await call("rank_candidate_centers", {"limit": 2})
            contract("candidate_ranking_result").validate(ranking)
            self.assertEqual(len(ranking["ranked"]), 2)
            documents = await call("retrieve_official_documents", {"query": "PCBS access to health services"})
            contract("document_retrieval_result").validate(documents)
            self.assertTrue(documents["citations"])
            unrelated = await call("retrieve_official_documents", {"query": "qzxv nobodyknows xyzabc"})
            self.assertEqual(unrelated["status"], "insufficient_evidence")
            for name, arguments, code in (
                ("get_coverage_baseline", {"threshold_min": 15}, "INVALID_THRESHOLD"),
                ("get_road_closure_comparison", {"closure_id": "VCL_9999"}, "INVALID_CLOSURE"),
                ("predict_health_access_risk", {"features": {}}, "INVALID_FEATURES"),
                ("nearest_facility", {"origin": {"longitude": 35.2}}, "INVALID_COORDINATE"),
            ):
                with self.subTest(tool=name):
                    failed = await client.call_tool(name, arguments)
                    self.assertTrue(failed.is_error)
                    text = failed.content[0].text
                    payload = json.loads(text[text.index("{"):])
                    contract("mcp_error").validate(payload)
                    self.assertEqual(payload["error"]["code"], code)
