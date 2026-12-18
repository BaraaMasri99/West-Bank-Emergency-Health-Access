"""GIS data catalogue: the packaged spatial layers, facilities and evidence sources."""
import json

import pandas as pd
import streamlit as st

from emergency_health_access.ui import components as ui

CATALOGUES = "data/catalogues"


def _csv(root, name):
    return pd.read_csv(root / CATALOGUES / name, encoding="utf-8-sig")


def render(*, root, **_):
    ui.intro("The datasets behind the five GIS scenarios, with their source, date, coordinate "
             "reference system and known limitations. Dates are source or package dates, "
             "not live conditions.")
    try:
        layers = _csv(root, "spatial_layers.csv")
        facilities = _csv(root, "facilities.csv")
        localities = _csv(root, "locality_centroids.csv")
        sources = json.loads((root / CATALOGUES / "mcp_sources.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        ui.empty("Catalogue unavailable", f"The packaged GIS catalogues could not be read. {exc}")
        return

    datasets = sources.get("datasets", [])
    ui.metrics([
        ("Spatial layers", str(len(layers)), None),
        ("Health facilities", f"{len(facilities):,}", "Records in facilities.csv."),
        ("Localities", f"{len(localities):,}", "Community centroids used as route origins."),
        ("Evidence sources", str(len(datasets)), "Datasets the MCP tools can cite."),
    ])
    st.write("")

    st.subheader("Spatial layers")
    columns = [c for c in ("layer_id", "layer_name", "provider", "geometry_type", "feature_count",
                           "source_service_crs", "local_file_crs", "estimated_source_date",
                           "reference_year", "data_status", "verification_status")
               if c in layers]
    st.dataframe(layers[columns], hide_index=True, width="stretch")
    layer_id = st.selectbox("Layer details", list(layers["layer_id"]), key="gis_catalogue_layer")
    row = layers.set_index("layer_id").loc[layer_id]
    ui.badges([(row.get("provider", "—"), "brand"), (row.get("data_status", "—"), "neutral"),
               (f"CRS {row.get('local_file_crs', '—')}", "info")])
    st.markdown(f"**Intended use.** {row.get('intended_use', '—')}")
    st.markdown(f"**Limitations.** {row.get('limitations', '—')}")
    if isinstance(row.get("access_service_url"), str):
        st.caption(f"Source service: {row['access_service_url']}")

    st.subheader("Health facilities")
    facility_columns = [c for c in ("facility_id", "facility_name", "facility_class", "governorate",
                                    "verification_status", "source_dataset", "source_date")
                        if c in facilities]
    if "facility_class" in facilities:
        st.bar_chart(facilities["facility_class"].value_counts().rename("Facilities"),
                     horizontal=True, color="#0E7C86")
    with st.expander("Facility records"):
        st.dataframe(facilities[facility_columns or list(facilities.columns)[:8]],
                     hide_index=True, width="stretch")

    if datasets:
        st.subheader("Evidence sources")
        frame = pd.DataFrame(datasets)
        keep = [c for c in ("dataset_id", "title", "organization", "source_date", "data_status")
                if c in frame]
        st.dataframe(frame[keep or list(frame.columns)[:6]], hide_index=True, width="stretch")
