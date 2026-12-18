"""About & methodology for the GIS assistant."""
import streamlit as st

from emergency_health_access.gis.scenario_requests import SCENARIOS
from emergency_health_access.ui import components as ui

SCENARIO_DETAILS = {
    "nearest_facility": ("Find the nearest suitable facility from a locality, coordinates or a map "
                         "point, with network distance, estimated time and an alternate route."),
    "access_risk": ("Predict household access difficulty with the evaluated ML model and "
                    "aggregate it by community or governorate."),
    "coverage": ("Classify communities as within, over or unreachable for the 10, 20 or 30-minute "
                 "estimated travel-time thresholds."),
    "road_closure": ("Compare travel times and coverage before and after a virtual road closure."),
    "candidate_centres": ("Rank candidate zones for a new emergency centre by added population "
                          "covered, time saved, constraints and access risk."),
}


def render(**_):
    ui.intro("What the GIS assistant does, how it computes results and where its limits are.")
    st.subheader("Five scenarios")
    ui.card_grid([(SCENARIOS[key], text) for key, text in SCENARIO_DETAILS.items()],
                 columns=3, numbered=True)

    st.subheader("How results are produced")
    ui.card_grid([
        ("Road network", "Routes run on the packaged road graph, projected to "
                         "EPSG:32636 (metres). Map display uses WGS84 (EPSG:4326)."),
        ("Estimated, not live", "Travel times use assumed road speeds. They do not reflect "
                                "current traffic, checkpoints or closures."),
        ("MCP tools", "Each scenario is an MCP tool with validated inputs and outputs, "
                      "structured errors and source, date, CRS and unit metadata."),
        ("Grounded evidence", "Document answers quote retrieved passages with citations and say "
                              "when the evidence is insufficient."),
        ("Ask GIS", "A language model chooses tools and phrases the answer. All numbers come "
                    "from the tools, not from the model."),
        ("Machine learning", "Access risk uses the SVM pipeline selected on the locked test set, "
                             "trained on synthetic PCBS-compatible data."),
    ], columns=3)

    st.subheader("Limitations")
    for item in (
        "Facility emergency capability and opening hours are mostly unverified.",
        "Population figures come from the 2017 census reference and may be outdated.",
        "Candidate-site rankings are indicative. They are not planning or legal approvals.",
        "Risk predictions describe associations in synthetic data, not causes.",
        "Communities beyond the road-network snap limit are reported as unassessed.",
    ):
        st.markdown(f"- {item}")
