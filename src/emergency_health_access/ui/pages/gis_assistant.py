import streamlit as st

from emergency_health_access.registry.gis_catalog import CatalogError, load_catalog


def render(*, root, selection, **_):
    try:
        sources = {source.dataset_id: source for source in load_catalog(root)
                   if source.geometry_type != "none"}
    except CatalogError as exc:
        st.error(f"GIS catalogue unavailable. {exc}")
        return
    if not sources:
        st.info("No spatial sources are available.")
        return
    options = list(sources)
    current = selection.gis_source_id
    source_id = st.selectbox("Spatial source", options,
                             index=options.index(current) if current in options else 0,
                             format_func=lambda key: sources[key].title)
    selection.gis_source_id = source_id
    source = sources[source_id]
    st.write(source.rag_summary)
    st.write(source.source_date_note)
    if source.warning:
        st.warning(source.warning)
    for limitation in source.limitations:
        st.write(limitation)
