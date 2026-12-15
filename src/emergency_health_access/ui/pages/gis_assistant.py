"""Shared local GIS map and results for the five scenario interfaces."""
from collections import Counter

import pydeck as pdk
import streamlit as st

from emergency_health_access.gis.coverage import (
    COVERAGE_COLORS, THRESHOLDS, coverage_view, load_coverage,
)
from emergency_health_access.gis.routing import FACILITY_CLASSES, GISError, routing_service
from emergency_health_access.gis.scenario_requests import SCENARIOS, dispatch
from emergency_health_access.registry.gis_catalog import CatalogError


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


def coverage_panel(coverage):
    threshold = st.radio("Coverage threshold (minutes)", THRESHOLDS, horizontal=True,
                         key="gis_coverage_threshold")
    rows = coverage_view(coverage, threshold)
    counts = Counter(row["Coverage"] for row in rows)
    for column, status in zip(st.columns(len(COVERAGE_COLORS)), COVERAGE_COLORS):
        column.metric(status, counts[status])
    metadata = coverage["metadata"]
    st.caption(f"Baseline reviewed {metadata['review_date']} · "
               f"Population reference {metadata['population_reference_year']} · "
               "WGS84 community points (EPSG:4326)")
    st.warning("Estimated origin-to-centre travel times use assumed road speeds and directions. "
               "Facility availability is unknown. "
               f"Communities beyond the {coverage['snap_limit']:g} m road-network snap limit are unassessed.")
    st.dataframe(rows, hide_index=True, column_order=[
        "Community", "Governorate", "Coverage", "Estimated minutes", "Network snap (m)",
        "Community ID", "Nearest centre ID",
    ])
    return rows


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
    center = primary["origin"] if primary else picked
    for route_data, color, label in ((alternate, [216, 132, 32], "Orange · alternate route"),
                                     (primary, [38, 99, 188], "Blue · main route")):
        if show_routes and route_data and route_data["geometry"] is not None:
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
        if st.checkbox(layer["label"], value=True, key=f"gis_overlay_{i}_{layer['label']}"):
            color = [102, 51, 153]
            layers.append(pdk.Layer("GeoJsonLayer", layer["geometry"], id=f"gis-overlay-{i}",
                                    get_line_color=color, get_fill_color=[*color, 70],
                                    line_width_min_pixels=2, point_radius_min_pixels=4))
            labels.append(f"Purple · {layer['label']}")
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
            longitude=center["longitude"] if center else 35.24,
            latitude=center["latitude"] if center else 31.93, zoom=11 if center else 8,
        ), tooltip={"text": "{name}"}),
        key="gis_map", selection_mode="single-object", on_select="rerun",
    )
    if labels:
        st.caption("  |  ".join(labels))
    selected = event.selection.objects.get("gis-localities", [])
    if selected and selected[0].get("place_id") in service.places:
        st.session_state["gis_map_place"] = selected[0]["place_id"]
        st.caption(f"Map selection: {selected[0]['name']}. Choose Map selection as the origin.")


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

    with st.form("gis_request"):
        query = st.text_input("GIS request", placeholder="Nearest hospital from Nablus")
        facility_class = st.selectbox("Facility class", [None, *FACILITY_CLASSES],
                                      format_func=lambda value: value.replace("_", " ").title()
                                      if value else "Any emergency-indicated facility")
        find_alternate = st.checkbox("Show an alternate route if available", value=True)
        submitted = st.form_submit_button("Run GIS request")
        show_coverage = st.form_submit_button("Show coverage gaps")
    if show_coverage:
        query = "coverage"
    if submitted or show_coverage:
        st.session_state.pop("gis_result", None)
        try:
            if query.strip():
                result = dispatch(service, query, origin=place, facility_class=facility_class,
                                  handlers=scenario_handlers)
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
            st.session_state["gis_result"] = result
        except GISError as exc:
            st.error(str(exc))

    result = st.session_state.get("gis_result", {})
    primary, alternate = result.get("route"), result.get("alternate")
    coverage_rows = None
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
            if result.get("coverage") is not None:
                coverage_rows = coverage_panel(result["coverage"])
            if result.get("rows"):
                st.dataframe(result["rows"])
            show_evidence(result.get("evidence", []))
    draw_map(service, primary, alternate, result.get("layers", []), place, coverage_rows=coverage_rows)

    spatial = [s for s in service.sources.values() if s.geometry_type != "none"]
    if spatial:
        ids = [s.dataset_id for s in spatial]
        current = selection.gis_source_id
        layer_id = st.selectbox("Spatial source", ids, index=ids.index(current) if current in ids else 0,
                                format_func=lambda key: service.sources[key].title)
        selection.gis_source_id = layer_id
        record = service.describe_spatial_layer(layer_id)
        st.write(record["rag_summary"])
        st.caption(record["source_date_note"])
        for limitation in record["limitations"]:
            st.write(limitation)
        if record["warning"]:
            st.warning(record["warning"])
