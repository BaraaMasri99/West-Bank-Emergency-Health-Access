"""Preprocessing: the shared SCRUM-6 pipeline, described from its own definitions."""
import pandas as pd
import streamlit as st

from ml.SCRUM6 import shared_preprocessing as shared
from emergency_health_access.ui import components as ui

STEPS = {
    "Nominal": ("Most-frequent imputation", "One-hot encoding (unknown values ignored)"),
    "Ordinal": ("Most-frequent imputation", "Ordered encoding low < middle < high (unknown → −1)"),
    "Numerical": ("Median imputation", "Robust scaling (median and IQR)"),
    "Binary": ("Most-frequent imputation", "Kept as 0/1"),
}


def render(*, root, **_):
    ui.intro("How raw household records become model inputs. Every step is fitted inside each "
             "training fold, so no statistic from validation or test rows leaks into training.")
    groups = {"Nominal": shared.NOMINAL, "Ordinal": shared.ORDINAL,
              "Numerical": shared.NUMERICAL, "Binary": shared.BINARY}
    ui.metrics([(name, str(len(fields)), ", ".join(fields)) for name, fields in groups.items()])
    st.write("")

    st.subheader("Pipeline steps")
    ui.card_grid([
        ("Validate and clean", f"Rows with impossible counts are excluded "
                               f"({shared.EXPECTED_COUNTS['excluded']} of {shared.EXPECTED_COUNTS['raw']:,})."),
        ("Derive facility count", "available_facility_types sums the five facility "
                                  "availability flags."),
        ("Split once", f"Fixed 70/30 stratified split, random state {shared.SEED}. "
                       "The test part stays locked until final evaluation."),
        ("Impute and encode", "A ColumnTransformer handles each feature type separately "
                              "(see the table below)."),
        ("Fit inside folds", "The transformer is part of each model pipeline, so 5-fold CV "
                             "refits it on every training fold."),
        ("Save with the model", "The fitted transformer is stored inside every saved "
                                "pipeline, so predictions use the same steps."),
    ], columns=3, numbered=True)

    st.subheader("Feature handling")
    try:
        dictionary = pd.read_csv(root / "ml/SCRUM6/data_dictionary.csv").set_index("field")
    except (OSError, ValueError) as exc:
        dictionary = None
        st.warning(f"Data dictionary unavailable. {exc}")
    rows = []
    for group, fields in groups.items():
        impute, encode = STEPS[group]
        for field in fields:
            description = (dictionary["description"].get(field, "")
                           if dictionary is not None else "")
            if field == "available_facility_types":
                description = "derived: count of available facility types"
            rows.append({"Feature": field, "Type": group, "Imputation": impute,
                         "Encoding / scaling": encode, "Description": description})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(f"Excluded from the inputs: household ID ({shared.ID}), provenance fields and the "
               f"target ({shared.TARGET}).")
