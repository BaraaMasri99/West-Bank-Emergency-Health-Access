"""End-to-end Streamlit tests for the Ask GIS controls and shared scenario map."""
import json
import unittest
from html import escape
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from emergency_health_access.assistant import AskGIS, context_with_place, new_context
from emergency_health_access.assistant.provider import ProviderError
from emergency_health_access.gis.routing import routing_service
from emergency_health_access.ui.pages import ask_gis
from tests.assistant.test_adapter import FakeProvider, call

ROOT = Path(__file__).resolve().parents[2]


class AskGISPageTests(unittest.TestCase):
    def setUp(self):
        self.provider = FakeProvider()
        self.assistant = AskGIS(ROOT, self.provider, explain=False)
        self.factory = patch.object(ask_gis, "make_assistant", return_value=self.assistant)
        self.make_assistant = self.factory.start()
        self.addCleanup(self.factory.stop)
        self.app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=45).run()
        self.app.sidebar.radio[0].set_value("GIS").run()
        self.assertFalse(self.app.exception)

    def button(self, label):
        next(item for item in self.app.button if item.label == label).click().run()
        self.assertFalse(self.app.exception)

    def ask(self, question, reply):
        self.provider.script = [reply]
        self.app.text_input(key="gis_ask_question").set_value(question)
        self.button("Ask GIS")
        return self.app.session_state[ask_gis.TURN]

    def layers(self):
        spec = json.loads(self.app.get("deck_gl_json_chart")[0].proto.json)
        return {item["id"]: item for item in spec["layers"]}

    def metric(self, label):
        return next(item.value for item in self.app.metric if item.label == label)

    def select_locality(self, name):
        places = routing_service(ROOT).places
        place = next(p for p in places.values() if p["community_name_en"] == name)
        self.app.selectbox(key="gis_locality").set_value(place["place_id"]).run()
        self.assertFalse(self.app.exception)
        return place

    def test_english_route_to_arabic_coverage_follow_up_and_reset(self):
        route = self.ask("Nearest hospital from Nablus",
                         call("nearest_facility", place="Nablus", facility_class="hospital"))
        self.assertEqual(route["language"], "en")
        self.assertIn("0.38", self.metric("Network distance"))
        self.assertIn("main", self.layers())
        self.assertTrue(any(route["answer"] == item.value for item in self.app.text))

        covered = self.ask("اعرض التغطية خلال ٢٠ دقيقة", call("get_coverage_baseline", threshold_min=20))
        self.assertEqual(covered["language"], "ar")
        self.assertEqual(covered["context"]["active_place"], route["context"]["active_place"])
        self.assertEqual(int(self.metric("Within threshold")), 613)
        self.assertEqual(len(self.app.dataframe[0].value), 850)
        self.assertNotIn("main", self.layers())
        self.assertIn("gis-coverage-community", self.layers())
        rendered = self.app.get("html")[0].proto.body
        self.assertIn('dir="rtl"', rendered)
        self.assertIn(escape(covered["answer"]), rendered)

        changed = self.ask("غير الحد إلى ٣٠ دقيقة", call("get_coverage_baseline", threshold_min=30))
        self.assertEqual(changed["context"]["active_place"], route["context"]["active_place"])
        self.assertEqual(int(self.metric("Within threshold")), 640)
        self.assertTrue(any(warning.value in changed["warnings"] for warning in self.app.warning))
        self.assertTrue(any("West Bank community points" in item.value for item in self.app.text))

        jericho = self.select_locality("Jericho")
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT]["active_place"]["place_id"],
                         jericho["place_id"])
        self.assertNotIn("gis-coverage-community", self.layers())
        self.button("New GIS chat")
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT], new_context())
        self.assertNotIn(ask_gis.TURN, self.app.session_state)

    def test_answers_use_mcp_panels_for_risk_closure_and_ranking(self):
        risk = self.ask("Predict access difficulty for this profile", call("predict_health_access_risk"))
        self.assertEqual(risk["status"], "answered")
        self.assertEqual(self.metric("Decision score"), "-1.6923")
        self.assertIn("synthetic", risk["labels"])
        self.assertFalse(self.app.dataframe)
        self.ask("Explain access difficulty for this profile", call("explain_risk_prediction"))
        self.assertEqual(len(self.app.dataframe[0].value), 15)

        closure = self.ask("Compare closure VCL_0018", call("get_road_closure_comparison", closure_id="VCL_0018"))
        self.assertIn("hypothetical", closure["labels"])
        self.assertIn("closure-detour", self.layers())
        self.assertEqual(len(self.app.dataframe[0].value), 3)

        ranking = self.ask("Rank candidate centres at 30 minutes", call("rank_candidate_centers", threshold_min=30))
        self.assertEqual(ranking["status"], "answered")
        self.assertIn("candidate-sites", self.layers())
        self.assertNotIn("closure-detour", self.layers())
        self.assertEqual(self.app.dataframe[0].value.iloc[0]["Candidate ID"], "VCZ_015")

    def test_all_passages_are_numbered_even_when_they_share_a_document(self):
        result = self.ask("Evidence about PCBS access health services survey",
                          call("retrieve_official_documents", query="PCBS access health services survey"))
        self.assertEqual(result["status"], "answered")
        citations = result["citations"]
        self.assertEqual(len(citations), 5)
        self.assertLess(len({(citation["id"], citation["url"]) for citation in citations}), 5)
        for index, citation in enumerate(citations, 1):
            self.assertIn(f"[{index}]", result["answer"])
            self.assertTrue(any(item.value.startswith(f"[{index}] {citation['title']}") for item in self.app.text))

    def test_location_followup_replaces_previous_route_on_the_map(self):
        first = self.ask("Nearest hospital from Nablus",
                         call("nearest_facility", place="Nablus", facility_class="hospital"))
        result = self.ask("غيّر المكان من نابلس لرام الله؛ احسب الطلب للمكان الجديد.",
                          ProviderError("PROVIDER_LIMIT_REACHED"))
        self.assertEqual(result["status"], "answered")
        self.assertNotEqual(first["result"]["data"]["facility"]["facility_id"],
                            result["result"]["data"]["facility"]["facility_id"])
        self.assertEqual(result["context"]["active_place"]["community_name_en"], "Ramallah")
        self.assertIn("main", self.layers())

    def test_location_followup_can_repeat_the_manual_hospital_analysis(self):
        self.select_locality("Nablus")
        next(field for field in self.app.selectbox if field.label == "Facility class").set_value("hospital")
        self.button("Run GIS request")
        result = self.ask("غيّر المكان من نابلس لرام الله؛ احسب الطلب للمكان الجديد.",
                          ProviderError("PROVIDER_LIMIT_REACHED"))
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["context"]["active_place"]["community_name_en"], "Ramallah")
        self.assertEqual(result["context"]["facility_class"], "hospital")
        self.assertEqual(self.provider.requests, [])
        self.assertIn("main", self.layers())

    def test_run_details_identify_revision_and_tool_without_exposing_question(self):
        result = self.ask("Evidence about the health survey",
                          call("retrieve_official_documents", query="PCBS access health services survey"))
        details = json.loads(self.app.get("json")[0].proto.body)
        self.assertRegex(details["revision"], r"^[0-9a-f]{40}$|^Unavailable$")
        self.assertEqual(details["request_id"], result["request_id"])
        self.assertEqual(details["provider"], result["provider"])
        self.assertEqual(details["tools"][0]["tool"], "retrieve_official_documents")
        self.assertTrue(details["tools"][0]["trace_id"])
        self.assertNotIn("query", details["tools"][0]["arguments"])
        self.assertNotIn("Evidence about the health survey", json.dumps(details))

    def test_clarification_no_result_and_outage_leave_manual_controls_usable(self):
        clarification = self.ask("أقرب مستشفى", call("nearest_facility", facility_class="hospital"))
        self.assertEqual(clarification["status"], "clarification")
        self.assertEqual(clarification["tool_calls"], [])
        self.assertTrue(any(clarification["answer"] == item.value for item in self.app.info))

        no_result = self.ask("Find evidence on pineapple farming",
                             call("retrieve_official_documents", query="pineapple farming"))
        self.assertEqual(no_result["status"], "no_result")
        self.assertTrue(any(no_result["answer"] == item.value for item in self.app.info))

        failed = self.ask("Coverage at 20 minutes", ProviderError("PROVIDER_TIMEOUT", retryable=True))
        self.assertEqual(failed["error"]["code"], "PROVIDER_TIMEOUT")
        self.assertTrue(any(failed["answer"] == item.value for item in self.app.warning))
        self.button("Show coverage gaps")
        self.assertEqual(int(self.metric("Within threshold")), 455)
        self.assertNotIn(ask_gis.TURN, self.app.session_state)
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT]["scenario_id"], "coverage")
        self.app.radio(key="gis_coverage_threshold").set_value(20).run()
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT]["measurement"]["threshold_min"], 20)

        self.make_assistant.side_effect = ProviderError("PROVIDER_NOT_CONFIGURED")
        unavailable = self.ask("Coverage at 20 minutes", call("get_coverage_baseline", threshold_min=20))
        self.assertEqual(unavailable["status"], "error")
        self.assertNotIn("gis-coverage-community", self.layers())
        self.button("Compare road closure")
        self.assertIn("closure-detour", self.layers())

    def test_explicit_map_pick_and_source_change_enter_the_shared_context(self):
        nablus = self.select_locality("Nablus")
        expected = context_with_place(new_context(), nablus)["active_place"]
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT]["active_place"], expected)
        self.app.selectbox(key="gis_spatial_source").set_value("road_network_osm_derived").run()
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT]["source_ids"], ["road_network_osm_derived"])
        self.ask("Describe the selected source", call("get_gis_source", source_id="road_network_osm_derived"))
        prompt = self.provider.requests[-1]["messages"][-1]["content"]
        provider_context = json.loads(prompt.removeprefix("CONTEXT: ").split("\nQUESTION:", 1)[0])
        self.assertEqual(provider_context["source_ids"], ["road_network_osm_derived"])
        self.assertEqual(provider_context["measurement"]["method"], "modelled_road_network_time")

        jericho = next(p for p in routing_service(ROOT).places.values() if p["community_name_en"] == "Jericho")
        self.app.session_state["gis_map"] = {
            "selection": {"objects": {"gis-localities": [{"place_id": jericho["place_id"],
                                                           "name": "Jericho"}]}}
        }
        self.app.run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.session_state[ask_gis.CONTEXT]["active_place"]["place_id"], jericho["place_id"])
