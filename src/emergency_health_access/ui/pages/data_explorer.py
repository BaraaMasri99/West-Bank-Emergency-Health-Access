"""Household dataset exploration in the SCRUM-9 application shell."""
import pandas as pd
import streamlit as st

from ml.SCRUM6 import shared_preprocessing as shared
from emergency_health_access.ui.explorer_data import MAX_BYTES, audit, read_upload, target_counts

DATASET = shared.CSV_NAME.removesuffix(".csv")


@st.cache_data(show_spinner=False)
def packaged(path, modified):
    raw, clean, excluded = shared.load_clean(path)
    return raw, clean, shared.quality_report(raw, clean, excluded)


def render(*, root, selection, **_):
    source = st.radio("Dataset source", ["Packaged household dataset", "Upload household CSV"])
    try:
        if source == "Packaged household dataset":
            path = root / "data" / "synthetic" / shared.CSV_NAME
            raw, clean, quality = packaged(path, path.stat().st_mtime_ns)
            st.caption("Synthetic households and labels inspired by PCBS survey metadata. "
                       "Original PCBS household responses are unavailable in this package.")
            st.write(f"Excluded {quality['rejected_rows']} households. Elderly count exceeded household "
                     f"size in {quality['invalid_elderly']} rows and disability count in {quality['invalid_disabled']}.")
            if st.button("Select this dataset"):
                selection.dataset_id = DATASET
            if selection.dataset_id == DATASET:
                st.success("Dataset selected for this session.")
        else:
            st.caption("Upload a synthetic household CSV with 15 predictors and the binary target. "
                       "The upload is used only to preview this dataset in the current session.")
            upload = st.file_uploader("Household CSV (up to 2 MiB)", type=["csv"])
            if upload is None:
                return
            if upload.size > MAX_BYTES:
                raise ValueError("Choose a file up to 2 MiB.")
            raw = read_upload(upload.getvalue())
            reasons = audit(raw)
            clean = raw.loc[reasons.eq("")].copy()
            clean["available_facility_types"] = clean[shared.FACILITY_COLUMNS].sum(axis=1)
            st.write(f"{len(raw) - len(clean)} invalid rows (first issue per household).")
            if reasons.ne("").any():
                st.dataframe(reasons[reasons.ne("")].value_counts().rename("Rows"))
        dictionary = pd.read_csv(root / "ml/SCRUM6/data_dictionary.csv").set_index("field")
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Dataset unavailable. {exc}")
        return

    st.write(f"Raw: {len(raw):,} rows × {len(raw.columns)} columns. "
             f"Cleaned: {len(clean):,} rows × {len(clean.columns)} columns.")
    view = st.radio("Explore rows", ["Raw", "Cleaned"], horizontal=True)
    frame = raw if view == "Raw" else clean
    st.dataframe(frame.head(20))
    st.write(f"Exact duplicate rows: {frame.duplicated().sum()}. "
             f"Missing cells: {frame.isna().sum().sum()}.")
    details = pd.DataFrame({"type_in_file": frame.dtypes.astype(str), "missing": frame.isna().sum(),
                            "distinct": frame.nunique()}).join(dictionary)
    st.subheader("Feature details and missing values")
    st.dataframe(details)
    if frame.empty:
        st.info("No rows in this view.")
        return
    st.subheader("Target distribution")
    counts = target_counts(frame)
    st.bar_chart(counts)
    st.caption(f"Valid binary labels: {counts.sum():,}. Missing or invalid: {len(frame) - counts.sum():,}.")
    st.subheader("Feature distributions")
    field = st.selectbox("Numerical feature", [c for c in shared.NUMERICAL if c in frame])
    numbers = pd.to_numeric(frame[field], errors="coerce").replace([float("inf"), -float("inf")], float("nan")).dropna()
    if not numbers.empty:
        histogram = pd.cut(numbers, bins=12, duplicates="drop").value_counts(sort=False)
        histogram.index = histogram.index.astype(str)
        st.bar_chart(histogram.rename("Households"))
    field = st.selectbox("Categorical feature", shared.NOMINAL + shared.ORDINAL + shared.BINARY)
    st.bar_chart(frame[field].value_counts(dropna=False).head(20).rename("Households"))
    st.subheader("Preprocessing summary")
    st.write("The model derives a facility count from five availability flags. It uses 16 model inputs, "
             "excluding household ID, provenance fields and target. Within each training fold, numerical "
             "features use median imputation and robust scaling. Categorical and binary features use "
             "most-frequent imputation. Nominal values use one-hot encoding and income uses ordered encoding.")
