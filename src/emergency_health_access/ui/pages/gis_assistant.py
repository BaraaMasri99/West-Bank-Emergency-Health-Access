"""Shared local GIS map and results for the five scenario interfaces."""
from collections import Counter

import pydeck as pdk
import streamlit as st

from emergency_health_access.gis.coverage import (
    COVERAGE_COLORS, THRESHOLDS, coverage_view, load_coverage,
)
from emergency_health_access.gis.candidate_ranking import community_risk_from_aggregate
from emergency_health_access.gis.errors import ScenarioError
from emergency_health_access.gis.routing import FACILITY_CLASSES, GISError, routing_service
from emergency_health_access.gis.scenario_requests import SCENARIOS, dispatch
from emergency_health_access.registry.gis_catalog import CatalogError
from emergency_health_access.ui import components as ui
from emergency_health_access.ui.pages import ask_gis, gis_results


def show_evidence(sources):
    if not sources:
        return
    with st.expander("Retrieved evidence"):
        for source in sources:
            st.write(f"**{source['title']}** · {source['source_date'] or 'Source date unavailable'}")
            st.write(source["rag_summary"])
            st.caption(source["source_date_note"])
            for link in source["source_urls"]:
                st.link_button("Open source", link)


def route_panel(data):
    facility = data["facility"]
    st.subheader(facility["facility_name"])
    st.caption(f"{facility['facility_class'].replace('_', ' ').title()} · "
               f"Facility record verification: {facility['verification_status']}")
    distance, duration = st.columns(2)
    distance.metric("Network distance", f"{data['total_length_m'] / 1000:.2f} km")
    duration.metric("Estimated network time", f"{data['total_minutes']:.1f} min")
    st.caption(f"Route status: {data['verification_status'].replace('_', ' ')} · "
               f"Facility source: {facility['source_dataset']} ({facility['source_date']})")
    st.caption(f"Emergency capability verification: "
               f"{facility['emergency_capability_verification'].replace('_', ' ')}")
    for warning in data["warnings"]:
        st.warning(warning)


def coverage_panel(root, coverage, *, snapshot=False):
    if snapshot:
        threshold = coverage["threshold_min"]
        rows = coverage["rows"]
        snap_limit = coverage["snap_limit_m"]
        st.caption(f"Coverage threshold · {threshold} minutes")
    else:
        threshold = st.radio("Coverage threshold (minutes)", THRESHOLDS, horizontal=True,
                             key="gis_coverage_threshold")
        rows = coverage_view(coverage, threshold)
        snap_limit = coverage["snap_limit"]
        ask_gis.context()["measurement"]["threshold_min"] = threshold
    counts = Counter(row["Coverage"] for row in rows)
    for column, status in zip(st.columns(len(COVERAGE_COLORS)), COVERAGE_COLORS):
        column.metric(status, counts[status])
    metadata = coverage["metadata"]
    st.caption(f"Baseline reviewed {metadata['review_date']} · "
               f"Population reference {metadata['population_reference_year']} · "
               "WGS84 community points (EPSG:4326)")
    st.warning("Estimated origin-to-centre travel times use assumed road speeds and directions. "
               "Facility availability is unknown. "
               f"Communities beyond the {snap_limit:g} m road-network snap limit are unassessed.")
    st.dataframe(rows, hide_index=True, column_order=[
        "Community", "Governorate", "Coverage", "Estimated minutes", "Network snap (m)",
        "Community ID", "Nearest centre ID",
    ])
    overlay = None
    if st.checkbox("Show reachable road segments", key="coverage_show_service_area"):
        overlay = gis_results.service_area_overlay(root, threshold)
    return rows, overlay


def draw_map(service, primary, alternate, extra, picked, *, coverage_rows=None):
    show_places = st.checkbox("Localities", value=True, key="gis_show_places")
    show_routes = st.checkbox("Routes", value=True, key="gis_show_routes")
    show_facility = st.checkbox("Route endpoints", value=True, key="gis_show_facility")
    layers = []
    labels = []
    if show_places:
        places = [{"place_id": key, "name": f"{row['community_name_en']} · {row['governorate']}",
                   "position": [row["longitude"], row["latitude"]]}
                  for key, row in service.places.items()]
        layers.append(pdk.Layer("ScatterplotLayer", places, id="gis-localities",
                                get_position="position", get_fill_color=[99, 112, 128],
                                get_radius=95, radius_min_pixels=3, pickable=True))
        labels.append("Grey · locality")
    center = primary["origin"] if primary else (None if extra else picked)
    for route_data in (alternate, primary):
        if show_routes and route_data and route_data["geometry"] is not None:
            is_alternate = route_data["route_kind"] == "alternate"
            color = [216, 132, 32] if is_alternate else [38, 99, 188]
            label = "Orange · alternate route" if is_alternate else "Blue · main route"
            layers.append(pdk.Layer("GeoJsonLayer", {"type": "Feature", "geometry": route_data["geometry"],
                                                      "properties": {}}, id=route_data["route_kind"],
                                    get_line_color=color, line_width_min_pixels=4))
            labels.append(label)
    if show_facility and primary:
        markers = [
            {"position": [point["longitude"], point["latitude"]], "color": color}
            for point, color in ((primary["origin"], [38, 99, 188]),
                                 (primary["facility"], [170, 56, 69]))
        ]
        layers.append(pdk.Layer("ScatterplotLayer", markers, id="gis-endpoints", get_position="position",
                                get_fill_color="color", get_radius=130, radius_min_pixels=6))
        labels.append("Blue dot · origin  |  Red dot · facility")
    for i, layer in enumerate(extra):
        layer_id = layer.get("key", f"gis-overlay-{i}")
        if st.checkbox(layer["label"], value=True, key=f"gis_overlay_{layer_id}"):
            color = layer.get("color", [102, 51, 153])
            layers.append(pdk.Layer("GeoJsonLayer", layer["geometry"], id=layer_id,
                                    pickable=layer.get("interactive", True),
                                    get_line_color=color, get_fill_color=[*color, 140],
                                    line_width_min_pixels=layer.get("line_width", 3), point_radius_min_pixels=5))
            labels.append(f"{layer.get('legend', 'Purple')} · {layer['label']}")
    if coverage_rows:
        points = [{
            "place_id": row["Community ID"],
            "name": f"{row['Community']} · {row['Coverage']}",
            "status": row["Coverage"],
            "position": [row["Longitude"], row["Latitude"]],
            "color": COVERAGE_COLORS[row["Coverage"]],
        } for row in coverage_rows]
        layers.append(pdk.Layer("ScatterplotLayer", points, id="gis-coverage-community",
                                get_position="position", get_fill_color="color",
                                get_radius=140, radius_min_pixels=5, pickable=True))
        st.caption("  |  ".join(f"{color} · {status}" for color, status in
                              zip(("Teal", "Amber", "Red", "Grey"), COVERAGE_COLORS)))
        center = None

    event = st.pydeck_chart(
        pdk.Deck(layers=layers, map_style=None, initial_view_state=pdk.ViewState(
            longitude=center["longitude"] if center else 35.23,
            latitude=center["latitude"] if center else 31.95,
            zoom=11 if center else 8.25,
            min_zoom=7.75,
        ), tooltip={"text": "{name}"}),
        key="gis_map", height=660, selection_mode="single-object", on_select="rerun",
    )
    if labels:
        st.caption("  |  ".join(labels))
    selected = event["selection"]["objects"].get("gis-localities", [])
    if selected and selected[0].get("place_id") in service.places:
        ask_gis.sync_map_place(service.places[selected[0]["place_id"]])
        st.caption(f"Map selection: {selected[0]['name']}. Choose Map selection as the manual origin.")
    else:
        ask_gis.sync_map_place(None)
    st.caption("[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)")


def render(*, root, selection, scenario_handlers=None, **_):
    try:
        service = routing_service(root)

        def baseline_coverage(_request):
            try:
                return {"coverage": load_coverage(root)}
            except (OSError, ValueError) as exc:
                raise GISError("COVERAGE_DATA_UNAVAILABLE", f"Coverage data unavailable. {exc}") from exc

        handlers = {"coverage": baseline_coverage, **(scenario_handlers or {})}
        _render(service, selection, handlers)
    except (CatalogError, OSError, ValueError) as exc:
        st.error(f"GIS data unavailable. {exc}")


def _render(service, selection, scenario_handlers):
    ui.intro("Find the nearest facility, check coverage, compare a road closure, analyse access "
             "risk or rank candidate centres. Ask in Arabic or English, or use the manual controls.")
    st.markdown('<div class="eha-rtl eha-intro" lang="ar" dir="rtl">مساعد التخطيط للوصول الصحي الطارئ في الضفة الغربية — '
            'اسأل بالعربية أو الإنجليزية، أو استخدم أدوات التحكم اليدوية.</div>', unsafe_allow_html=True)
    ui.badges([(name, "brand") for name in SCENARIOS.values()] +
              [("Modelled travel times, not live", "warning")])
    st.caption("Historical and modelled GIS analysis. Distances and times use the supplied road graph.")
    mode = st.radio("Origin input", ["Locality", "Coordinates", "Map selection"], horizontal=True)
    place = None
    if mode == "Locality":
        place_id = st.selectbox("Locality", list(service.places), index=None, key="gis_locality",
                                format_func=lambda key: (f"{service.places[key]['community_name_en']} · "
                                                         f"{service.places[key]['governorate']} · {key}"))
        place = service.places.get(place_id)
    elif mode == "Coordinates":
        lon, lat = st.columns(2)
        place = {"longitude": lon.number_input("Longitude", -180.0, 180.0, 35.24, format="%.6f"),
                 "latitude": lat.number_input("Latitude", -90.0, 90.0, 31.93, format="%.6f")}
    else:
        place = service.places.get(st.session_state.get("gis_map_place"))
        if place:
            st.write(place["community_name_en"])
        else:
            st.info("Select a locality on the map below.")

    ask_gis.sync_control_place(place)
    with st.expander("Demo or synthetic risk inputs"):
        risk_input = st.text_area(
            "Risk inputs (JSON)", key="gis_risk_inputs",
            help="Enter synthetic features or community records. A blank input uses a packaged example.",
        )

    with st.form("gis_request"):
        query = st.text_input("GIS request", placeholder="Nearest hospital from Nablus")
        with st.expander("Risk, ranking and evidence options"):
            risk_level = st.selectbox("Risk aggregation", ["community", "governorate"])
            ranking_threshold = st.selectbox("Candidate coverage threshold (minutes)", THRESHOLDS, index=2)
            use_risk = st.checkbox("Use the last community risk aggregate for ranking")
            evidence_question = st.text_input("Evidence question",
                                              placeholder="Use the default evidence query for the selected scenario")
        facility_class = st.selectbox("Facility class", [None, *FACILITY_CLASSES],
                                      format_func=lambda value: value.replace("_", " ").title()
                                      if value else "Any emergency-indicated facility")
        find_alternate = st.checkbox("Show an alternate route if available", value=True)
        submitted = st.form_submit_button("Run GIS request")
        show_coverage = st.form_submit_button("Show coverage gaps")
        show_closure = st.form_submit_button("Compare road closure")
        show_risk = st.form_submit_button("Analyze access risk")
        show_ranking = st.form_submit_button("Rank candidate centres")
    if show_coverage:
        query = "coverage"
    if show_closure:
        query = "road closure"
    if show_risk:
        query = "access risk"
    if show_ranking:
        query = "candidate centres"

    def rank(_request):
        risk = st.session_state.get("gis_community_risk") if use_risk else None
        if use_risk and not risk:
            raise GISError("INVALID_RISK", "Run a community risk aggregation with enough records per "
                           "community first, or clear the risk option.")
        return {"ranking": gis_results.rank_sites(service.root, ranking_threshold, risk)}

    handlers = {
        "access_risk": lambda _request: {"risk": gis_results.risk_result(service.root, risk_input, risk_level)},
        "road_closure": lambda request: {"closure": gis_results.closure_result(service.root, request["query"])},
        "candidate_centres": rank,
        **scenario_handlers,
    }
    if submitted or show_coverage or show_closure or show_risk or show_ranking:
        st.session_state.pop("gis_result", None)
        st.session_state.pop(ask_gis.TURN, None)
        try:
            if query.strip():
                result = dispatch(service, query, origin=place, facility_class=facility_class,
                                  handlers=handlers)
            elif place:
                result = {"scenario_id": "nearest_facility", "status": "complete",
                          "route": service.nearest_facility(place, facility_class)}
            else:
                raise GISError("INVALID_QUERY", "Choose an origin or enter a GIS request.")
            if find_alternate and result.get("route"):
                primary = result["route"]
                try:
                    result["alternate"] = service.calculate_alternative_route(
                        primary["origin"], primary["facility"]["facility_id"]
                    )
                except GISError as exc:
                    if exc.code != "NO_ALTERNATE":
                        raise
                    result["alternate_warning"] = str(exc)
            risk = result.get("risk")
            if risk and risk.get("aggregation_level") == "community":
                st.session_state["gis_community_risk"] = community_risk_from_aggregate(risk)
            result["cited_documents"] = gis_results.scenario_evidence(
                service.root, result["scenario_id"], evidence_question,
            )
            st.session_state["gis_result"] = result
            threshold = (ranking_threshold if "ranking" in result
                         else st.session_state.get("gis_coverage_threshold") if "coverage" in result
                         else None)
            if route := result.get("route"):
                origin = route["origin"]
                matching_places = [
                    item for item in service.places.values()
                    if (item["longitude"], item["latitude"]) == (origin["longitude"], origin["latitude"])
                ]
                if len(matching_places) == 1:
                    place = matching_places[0]
                elif not place or (place["longitude"], place["latitude"]) != (origin["longitude"], origin["latitude"]):
                    place = origin
            ask_gis.sync_manual_result(result, place, threshold=threshold, facility_class=facility_class)
        except (GISError, ScenarioError) as exc:
            st.error(str(exc))
        except (OSError, ValueError, KeyError) as exc:
            st.error(f"GIS scenario could not run. {exc}")

    ask_gis.controls(service.root, risk_input)
    response = ask_gis.response_panel(service.root, risk_input)
    ask_gis.context_panel(service.sources)
    if response:
        result = ask_gis.scenario_result(response)
        risk = result.get("risk", {})
        if risk.get("aggregation_level") == "community":
            st.session_state["gis_community_risk"] = community_risk_from_aggregate(risk)
            st.session_state["gis_community_risk_score_method"] = risk["model"]["score_method"]
    else:
        result = st.session_state.get("gis_result", {})
    primary, alternate = result.get("route"), result.get("alternate")
    coverage_rows = None
    overlays = list(result.get("layers", []))
    if result:
        st.subheader(SCENARIOS[result["scenario_id"]])
        if primary:
            route_panel(primary)
            if alternate:
                st.write(f"Alternate route · {alternate['total_length_m'] / 1000:.2f} km · "
                         f"{alternate['total_minutes']:.1f} estimated min")
            if result.get("alternate_warning"):
                st.info(result["alternate_warning"])
            show_evidence(primary["evidence"])
        else:
            if result["status"] == "awaiting_backend":
                st.info("Scenario selected. Results will appear when its backend is connected.")
            for warning in result.get("warnings", []):
                st.warning(warning)
            coverage = result.get("coverage")
            snapshot = result.get("coverage_snapshot")
            if coverage is not None or snapshot is not None:
                coverage_rows, coverage_overlay = coverage_panel(
                    service.root, snapshot if snapshot is not None else coverage,
                    snapshot=snapshot is not None,
                )
                if coverage_overlay:
                    overlays.append(coverage_overlay)
            if result.get("rows"):
                st.dataframe(result["rows"])
            show_evidence(result.get("evidence", []))
            if "closure" in result:
                overlays.extend(gis_results.closure_panel(service.root, result["closure"]))
            for key, panel in (("risk", gis_results.risk_panel), ("ranking", gis_results.ranking_panel)):
                if key in result:
                    overlays.extend(panel(result[key]))
        gis_results.show_document_evidence(result.get("cited_documents"))
    draw_map(service, primary, alternate, overlays, ask_gis.context()["active_place"],
             coverage_rows=coverage_rows)

    spatial = [s for s in service.sources.values() if s.geometry_type != "none"]
    if spatial:
        ids = [s.dataset_id for s in spatial]
        current = selection.gis_source_id
        def select_source():
            ask_gis.context()["source_ids"] = [st.session_state["gis_spatial_source"]]

        layer_id = st.selectbox("Spatial source", ids, index=ids.index(current) if current in ids else 0,
                                key="gis_spatial_source", on_change=select_source,
                                format_func=lambda key: service.sources[key].title)
        selection.gis_source_id = layer_id
        record = service.describe_spatial_layer(layer_id)
        st.write(record["rag_summary"])
        source_date = record["source_date"] or "Source date unknown"
        st.caption(f"{record['source_name']} · {source_date} · {record['data_status']}")
        st.caption(record["source_date_note"])
        for index, url in enumerate(record["source_urls"], 1):
            st.link_button(f"Open spatial source {index}", url)
        for limitation in record["limitations"]:
            st.write(limitation)
        if record["warning"]:
            st.warning(record["warning"])
