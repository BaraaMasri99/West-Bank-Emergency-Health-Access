"""Results & Explainability: model comparison, evaluation and feature importance.

Training-CV results come from the model registry. Final-test results appear
only after SCRUM-17 writes locked final-test reports to
``artifacts/evaluation/final_test/``; until then the test set stays locked and
the page says so instead of showing test numbers.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from emergency_health_access.contracts.model_runtime import schema
from emergency_health_access.ml.evaluation import compare_model_evaluations


FINAL_TEST_DIR = Path("artifacts/evaluation/final_test")
FINAL_COMPARISON = Path("artifacts/evaluation/final_comparison.json")
REQUIRED_FAMILIES = ("naive_bayes", "decision_tree", "random_forest", "xgboost", "svm")
# Fixed categorical order from the reference palette; assigned by model family,
# never by rank, so a model keeps its colour when others are added.
FAMILY_COLORS = {
    "xgboost": "#257de0",
    "svm": "#f47230",
    "random_forest": "#00b894",
    "decision_tree": "#f2a600",
    "naive_bayes": "#ee7fac",
}
OTHER_COLOR = "#8a8a8a"
SEQUENTIAL = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
SINGLE_HUE = "#257de0"
CAUSALITY_NOTE = (
    "Importance shows which inputs the model relied on in a synthetic training table. "
    "It is not evidence that changing an input would change a household's access difficulty."
)


VERSION_SUFFIX = re.compile(r"^(?P<name>.+)-(?:\d{8}T\d{6}Z-[0-9a-f]{8}|scrum17-[0-9a-f]{12})$")
FAMILY_ALIASES = {
    "xgboost": "xgboost", "xgb": "xgboost",
    "svm": "svm", "svc": "svm",
    "randomforest": "random_forest", "rf": "random_forest",
    "decisiontree": "decision_tree", "dt": "decision_tree", "tree": "decision_tree",
    "naivebayes": "naive_bayes", "nb": "naive_bayes", "gaussiannb": "naive_bayes",
}


def model_family(model_id: str) -> str:
    """Map a registry ID to its model family.

    ``save_model`` IDs are ``<name>-<YYYYMMDDTHHMMSSZ>-<8 hex>`` and names may
    contain hyphens only, so ``random-forest-20261212T101500Z-1a2b3c4d`` maps to
    ``random_forest``. The evaluated models SCRUM-18 registers are
    ``<name>-scrum17-<12 hex>``. IDs without a version suffix use their first segment.
    """
    match = VERSION_SUFFIX.match(model_id)
    name = match.group("name") if match else model_id.split("-", 1)[0]
    key = name.lower().replace("-", "").replace("_", "")
    return FAMILY_ALIASES.get(key, name.lower().replace("-", "_"))


def _color_scale(families):
    domain = sorted(set(families), key=lambda name: (name not in FAMILY_COLORS, name))
    return alt.Scale(domain=domain, range=[FAMILY_COLORS.get(name, OTHER_COLOR) for name in domain])


def _number(value, digits=3):
    return "—" if value is None or (isinstance(value, float) and math.isnan(value)) else f"{value:.{digits}f}"


# --------------------------------------------------------------------- data


def load_final_reports(root: Path) -> tuple[dict, list[str]]:
    """Read schema-valid final-test reports; collect problems instead of crashing."""
    directory = root / FINAL_TEST_DIR
    validator = Draft202012Validator(schema("model_evaluation_metadata"))
    reports, problems = {}, []
    for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            validator.validate(report)
            reports[report["model_id"]] = report
        except (OSError, ValueError, ValidationError) as exc:
            detail = exc.message if isinstance(exc, ValidationError) else str(exc)
            problems.append(f"{path.name}: {detail}")
    return reports, problems


def load_final_comparison(root: Path) -> tuple[dict | None, list[str]]:
    """Read the SCRUM-17 comparison (CV vs test, selection, importance) if present."""
    path = root / FINAL_COMPARISON
    if not path.is_file():
        return None, []
    try:
        comparison = json.loads(path.read_text(encoding="utf-8"))
        if comparison.get("stage") != "final_test" or not comparison.get("models"):
            raise ValueError("not a final-test comparison")
        return comparison, []
    except (OSError, ValueError) as exc:
        return None, [f"{path.name}: {exc}"]


def final_rationale(comparison: dict) -> str:
    """Explain the final selection from measured numbers only."""
    rows = comparison["models"]
    best = rows[0]
    test = best["final_test"]
    notes = [
        f"**{best['model_id']}** ranks first on the locked test set with F1 {test['f1']:.4f} "
        f"(ROC AUC {test['roc_auc']:.4f}, recall {test['recall']:.4f}, precision "
        f"{test['precision']:.4f}). F1 is the protocol's selection metric, fixed before the test."
    ]
    bootstrap = comparison.get("best_vs_others_paired_bootstrap", {}).get("comparisons", {})
    tied = [name for name, row in bootstrap.items() if row["ci95_low"] <= 0 <= row["ci95_high"]]
    clear = [name for name in bootstrap if name not in tied]
    if tied:
        notes.append(
            "Its F1 lead over " + ", ".join(f"**{name}**" for name in tied) + " is within "
            "sampling noise: the 95% paired-bootstrap interval for the F1 difference includes "
            "zero, so the test set does not show these models are worse."
        )
    if clear:
        notes.append(
            "It is ahead of " + ", ".join(f"**{name}**" for name in clear) + " beyond "
            "sampling noise (the 95% interval excludes zero)."
        )
    gap = best["cv_minus_test_f1"]
    notes.append(
        f"Its CV F1 was {best['training_cv']['f1_mean']:.4f} ± {best['training_cv']['f1_std']:.4f}; "
        f"the CV − test gap of {gap:+.4f} is "
        + ("within one CV standard deviation, so there is no sign of overfitting."
           if best["gap_within_one_cv_sd"]
           else "larger than one CV standard deviation; treat its test score with caution.")
    )
    return " ".join(notes)


def cv_comparison_frame(registry: dict) -> pd.DataFrame:
    rows = []
    for model_id, entry in registry.items():
        metrics = entry.get("metrics", {})
        rows.append({
            "Model": model_id,
            "Family": model_family(model_id),
            "Score method": entry.get("score_method"),
            "Threshold": float(entry["threshold"]) if "threshold" in entry else None,
            "CV F1 mean": metrics.get("f1_mean"),
            "CV F1 SD": metrics.get("f1_std"),
            "CV accuracy mean": metrics.get("accuracy_mean"),
            "CV accuracy SD": metrics.get("accuracy_std"),
            "OOF ROC AUC": metrics.get("oof_roc_auc"),
            "Stage": entry.get("evaluation_stage", "unspecified"),
        })
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame = frame.sort_values(["CV F1 mean", "Model"], ascending=[False, True], na_position="last")
    return frame.reset_index(drop=True)


def cv_rationale(frame: pd.DataFrame, *, final_test_done: bool = False) -> str:
    """Explain the CV ranking from measured numbers only."""
    ranked = frame.dropna(subset=["CV F1 mean"])
    missing = [name for name in REQUIRED_FAMILIES if name not in set(frame.get("Family", []))]
    notes = []
    if ranked.empty:
        return "No registered model reports a mean CV F1, so no ranking is possible yet."
    top = ranked.iloc[0]
    notes.append(
        f"**{top['Model']}** has the highest mean CV F1 ({top['CV F1 mean']:.4f} ± "
        f"{_number(top['CV F1 SD'], 4)}). F1 is the selection metric shared by every model "
        "through the SCRUM-7 engine."
    )
    if len(ranked) > 1:
        second = ranked.iloc[1]
        gap = top["CV F1 mean"] - second["CV F1 mean"]
        spread = max(top["CV F1 SD"] or 0.0, second["CV F1 SD"] or 0.0)
        verdict = (
            "smaller than the fold-to-fold standard deviation, so CV alone does not separate them"
            if gap < spread
            else "larger than the fold-to-fold standard deviation"
        )
        notes.append(
            f"The runner-up, **{second['Model']}**, trails by {gap:.4f}, which is {verdict}."
        )
    if missing:
        notes.append(
            "The comparison is incomplete: no tuned model is registered yet for "
            + ", ".join(name.replace("_", " ") for name in missing)
            + "."
        )
    notes.append(
        "This is the training ranking only. The best model was selected on the locked final test, below."
        if final_test_done else
        "This ranking is provisional. The best model is selected after the single locked "
        "final-test evaluation of all five tuned models (SCRUM-17)."
    )
    return " ".join(notes)


# ------------------------------------------------------------------- charts


def roc_chart(curves: dict[str, dict]) -> alt.Chart:
    """Overlay ROC curves; ``curves`` maps model ID to a roc_curve dict."""
    rows = []
    for model_id, curve in curves.items():
        for fpr, tpr, threshold in zip(curve["false_positive_rate"], curve["true_positive_rate"],
                                       curve["thresholds"]):
            rows.append({"Model": model_id, "Family": model_family(model_id),
                         "False positive rate": fpr, "True positive rate": tpr,
                         "Threshold": "+∞" if threshold is None else f"{threshold:.4f}",
                         "AUC": round(curve["auc"], 4)})
    data = pd.DataFrame(rows)
    chance = alt.Chart(pd.DataFrame({"x": [0, 1], "y": [0, 1]})).mark_line(
        strokeDash=[4, 4], color="#9c9c9c", strokeWidth=1
    ).encode(x="x:Q", y="y:Q")
    lines = alt.Chart(data).mark_line(strokeWidth=2, interpolate="step-after").encode(
        x=alt.X("False positive rate:Q", scale=alt.Scale(domain=[0, 1])),
        y=alt.Y("True positive rate:Q", scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("Family:N", scale=_color_scale(data["Family"]), legend=alt.Legend(title="Model")),
        detail="Model:N",
        tooltip=["Model", "AUC", "Threshold", alt.Tooltip("False positive rate:Q", format=".3f"),
                 alt.Tooltip("True positive rate:Q", format=".3f")],
    )
    return (chance + lines).properties(height=320)


def confusion_chart(matrix: dict, class_mapping: dict) -> tuple[alt.Chart, pd.DataFrame]:
    label = {0: f"0 · {class_mapping['0']}", 1: f"1 · {class_mapping['1']}"}
    cells = [
        (0, 0, matrix["true_negative"], "True negative"),
        (0, 1, matrix["false_positive"], "False positive"),
        (1, 0, matrix["false_negative"], "False negative"),
        (1, 1, matrix["true_positive"], "True positive"),
    ]
    total = sum(cell[2] for cell in cells)
    data = pd.DataFrame([
        {"Actual": label[a], "Predicted": label[p], "Count": n, "Cell": name,
         "Share": n / total if total else 0.0}
        for a, p, n, name in cells
    ])
    base = alt.Chart(data).encode(
        x=alt.X("Predicted:N", sort=[label[0], label[1]], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Actual:N", sort=[label[0], label[1]]),
    )
    heat = base.mark_rect(cornerRadius=4, stroke="white", strokeWidth=2).encode(
        color=alt.Color("Count:Q", scale=alt.Scale(range=SEQUENTIAL), legend=None),
        tooltip=["Cell", "Actual", "Predicted", "Count", alt.Tooltip("Share:Q", format=".1%")],
    )
    text = base.mark_text(fontSize=16, fontWeight="bold").encode(
        text="Count:Q",
        color=alt.condition(alt.datum.Share > 0.2, alt.value("white"), alt.value("#191919")),
    )
    return (heat + text).properties(height=240), data


def importance_chart(data: pd.DataFrame, value: str, *, error: str | None = None,
                     title: str) -> alt.Chart:
    base = alt.Chart(data).encode(y=alt.Y("Feature:N", sort="-x", title=None))
    bars = base.mark_bar(color=SINGLE_HUE, cornerRadiusEnd=4, height={"band": 0.7}).encode(
        x=alt.X(f"{value}:Q", title=title),
        tooltip=["Feature", alt.Tooltip(f"{value}:Q", format=".4f"),
                 *( [alt.Tooltip(f"{error}:Q", format=".4f")] if error else [])],
    )
    layers = bars
    if error:
        data = data.assign(low=data[value] - data[error], high=data[value] + data[error])
        layers = bars + alt.Chart(data).mark_rule(color="#666666").encode(
            y=alt.Y("Feature:N", sort="-x"), x="low:Q", x2="high:Q"
        )
    return layers.properties(height=max(160, 24 * len(data)))


# ------------------------------------------------------------------ sections


def render_comparison(registry: dict, final_reports: dict,
                      final_comparison: dict | None = None) -> None:
    st.header("Model comparison")
    if registry:
        frame = cv_comparison_frame(registry)
        st.subheader("Training cross-validation")
        st.caption("Five-fold stratified CV on the 2,283-row training partition. Ranked by mean "
                   "F1, the shared selection metric. OOF ROC AUC uses out-of-fold scores where "
                   "available.")
        st.dataframe(frame, hide_index=True, width="stretch")
        st.markdown(cv_rationale(frame, final_test_done=final_comparison is not None))

    st.subheader("Locked final test")
    if not final_reports:
        st.info("The 979-row test set is locked until all five tuned models are ready. "
                "Final-test metrics, the overfitting check and the best-model selection "
                "appear here after the SCRUM-17 evaluation.")
        return
    evaluations = {
        model_id: {"score_method": report["score_method"], "threshold": report["threshold"],
                   "metrics": report["evaluation"]["metrics"]}
        for model_id, report in final_reports.items()
    }
    ranked = pd.DataFrame(compare_model_evaluations(evaluations))
    st.dataframe(ranked, hide_index=True, width="stretch")
    if any(report["split"]["historical_test_already_seen"] for report in final_reports.values()):
        st.warning("SCRUM-6 records that the test rows were viewed during EDA. "
                   "Report this exposure with any final-test result.")
    # CV numbers come from the registry entry, or else from the SCRUM-17
    # comparison, which carries the SCRUM-15 CV results for unregistered models.
    handoff_cv = {row["model_id"]: row["training_cv"]
                  for row in (final_comparison or {}).get("models", [])}
    gaps = []
    for model_id in final_reports:
        metrics = registry.get(model_id, {}).get("metrics", {})
        cv = metrics.get("f1_mean", handoff_cv.get(model_id, {}).get("f1_mean"))
        sd = metrics.get("f1_std", handoff_cv.get(model_id, {}).get("f1_std"))
        test = evaluations[model_id]["metrics"]["f1"]
        gaps.append({"Model": model_id, "CV F1 mean": cv, "CV F1 SD": sd, "Test F1": test,
                     "CV − test": None if cv is None else cv - test,
                     "Gap within 1 CV SD": None if cv is None or sd is None
                     else abs(cv - test) <= sd})
    st.markdown("**CV vs test (overfitting check)** — a large positive gap suggests the "
                "tuned model fits the training folds better than unseen data.")
    st.dataframe(pd.DataFrame(gaps), hide_index=True, width="stretch")
    st.altair_chart(roc_chart({m: r["evaluation"]["roc_curve"] for m, r in final_reports.items()}),
                    width="stretch")
    if final_comparison:
        st.subheader("Selected model")
        st.markdown(final_rationale(final_comparison))
        render_selected_importance(final_comparison.get("selected_model_importance"))


def render_selected_importance(importance: dict | None) -> None:
    if not importance:
        st.info("Feature importance for the selected model has not been computed yet.")
        return
    st.markdown(f"**Feature importance · {importance['model_id']}** — {importance['data']}.")
    st.info(CAUSALITY_NOTE)
    permutation = pd.DataFrame(importance["permutation_importance"]["features"]).rename(
        columns={"feature": "Feature", "mean_drop": "Mean ROC AUC drop", "std_drop": "SD"})
    charts = [("Permutation importance — held-out CV folds",
               importance_chart(permutation, "Mean ROC AUC drop", error="SD",
                                title="Mean drop in ROC AUC when shuffled"), permutation)]
    if "gain_importance" in importance:
        gain = pd.DataFrame(importance["gain_importance"]["by_source_field"]).rename(
            columns={"feature": "Feature", "share": "Share of total gain"})
        charts.append(("Gain importance — fitted model, per source field",
                       importance_chart(gain, "Share of total gain", title="Share of total gain"),
                       gain))
    for column, (label, chart, _) in zip(st.columns(len(charts)), charts):
        column.markdown(f"**{label}**")
        column.altair_chart(chart, width="stretch")
    with st.expander("Selected-model importance tables and limitations"):
        for _, _, table in charts:
            st.dataframe(table, hide_index=True, width="stretch")
        for limitation in importance.get("limitations", []):
            st.markdown(f"- {limitation}")


def render_model_detail(entry: dict, final_report: dict | None) -> None:
    summary = entry.get("training_summary", {})
    st.header(f"Model detail · {entry['model_id']}")
    if entry.get("data_status") in {"synthetic", "mixed"}:
        st.warning("Trained on synthetic, PCBS-compatible data. These results demonstrate the "
                   "method; they are not PCBS observations or operational accuracy.")
    cols = st.columns(4)
    cols[0].metric("Score method", entry["score_method"])
    cols[1].metric("Decision threshold", entry["threshold"])
    cols[2].metric("CV F1", _number(entry["metrics"].get("f1_mean")))
    cols[3].metric("CV accuracy", _number(entry["metrics"].get("accuracy_mean")))
    st.caption(f"Class mapping — 0: {entry['class_mapping']['0']}; 1: {entry['class_mapping']['1']}. "
               "A score equal to the threshold is predicted as class 1.")

    evaluation, source = None, None
    if final_report is not None:
        evaluation, source = final_report["evaluation"], "locked final test"
    elif "out_of_fold_evaluation" in summary:
        evaluation, source = summary["out_of_fold_evaluation"], "out-of-fold training CV"
    if evaluation is None:
        st.info("This model's registry entry has no confusion matrix or ROC data.")
    else:
        st.subheader(f"Confusion matrix and ROC ({source})")
        left, right = st.columns(2)
        chart, table = confusion_chart(evaluation["confusion_matrix"], entry["class_mapping"])
        left.altair_chart(chart, width="stretch")
        right.altair_chart(roc_chart({entry["model_id"]: evaluation["roc_curve"]}),
                           width="stretch")
        metrics = pd.DataFrame([{"Metric": k.replace("_", " "), "Value": v}
                                for k, v in evaluation["metrics"].items()])
        with st.expander("Metric and confusion-matrix tables"):
            st.dataframe(metrics, hide_index=True, width="stretch")
            st.dataframe(table, hide_index=True, width="stretch")

    render_explainability(summary)
    render_tuning(summary)

    names = summary.get("readable_feature_names")
    with st.expander("Transformed and readable feature names"):
        if names and len(names) == len(entry["feature_names"]):
            st.dataframe(pd.DataFrame({"Transformed": entry["feature_names"], "Readable": names}),
                         hide_index=True, width="stretch")
        else:
            st.write(entry["feature_names"])


def render_explainability(summary: dict) -> None:
    explainability = summary.get("explainability")
    st.subheader("Feature importance")
    if not explainability:
        st.info("No feature-importance analysis is recorded for this model.")
        return
    st.info(CAUSALITY_NOTE)
    permutation = pd.DataFrame(explainability["permutation"]["features"]).rename(
        columns={"feature": "Feature", "mean_drop": "Mean ROC AUC drop", "std_drop": "SD"})
    charts = [("Permutation importance · held-out CV folds", permutation,
               importance_chart(permutation, "Mean ROC AUC drop", error="SD",
                                title="Mean drop in ROC AUC when shuffled"))]
    if "gain" in explainability:
        gain = pd.DataFrame(explainability["gain"]["by_source_field"]).rename(
            columns={"feature": "Feature", "share": "Share of total gain"})
        charts.append(("Gain importance · fitted model, per source field", gain,
                       importance_chart(gain, "Share of total gain", title="Share of total gain")))
    for column, (label, _, chart) in zip(st.columns(len(charts)), charts):
        column.markdown(f"**{label}**")
        column.altair_chart(chart, width="stretch")
    with st.expander("Importance tables and limitations"):
        for _, table, _ in charts:
            st.dataframe(table, hide_index=True, width="stretch")
        for limitation in explainability.get("limitations", []):
            st.markdown(f"- {limitation}")


def render_tuning(summary: dict) -> None:
    imbalance = summary.get("imbalance")
    if not (imbalance or summary.get("best_parameters")):
        return
    st.subheader("Tuning and imbalance")
    if imbalance:
        st.markdown(imbalance["rationale"])
        st.dataframe(pd.DataFrame([
            {"Option": name, "scale_pos_weight": row["scale_pos_weight"],
             "Mean CV F1": row["mean_f1"], "F1 SD": row["std_f1"],
             "Mean CV accuracy": row["mean_accuracy"]}
            for name, row in imbalance["options"].items()
        ]), hide_index=True, width="stretch")
    with st.expander("Selected hyperparameters, parity checks and provenance"):
        st.json({
            "best_parameters": summary.get("best_parameters"),
            "candidates": summary.get("candidate_count"),
            "training_rows": summary.get("rows"),
            "reserved_test_rows": summary.get("reserved_test_rows"),
            "historical_test_already_seen": summary.get("historical_test_already_seen"),
            "parity": summary.get("parity"),
            "package_versions": summary.get("package_versions"),
        })


# --------------------------------------------------------------------- page


def render(*, root, selection, registry, **_):
    final_reports, problems = load_final_reports(Path(root))
    final_comparison, comparison_problems = load_final_comparison(Path(root))
    for problem in problems + comparison_problems:
        st.error(f"Final-test report rejected: {problem}")
    if not registry and not final_reports:
        st.info("No tuned models are registered yet. Train a model to populate this page.")
        return

    render_comparison(registry, final_reports, final_comparison)
    if not registry:
        st.info("Model detail appears once the evaluated pipelines are registered (SCRUM-18).")
        return

    # Default to the model chosen on Registry & Prediction, but keep this
    # picker page-local: browsing results must not change the shared selection
    # that the prediction page acts on.
    options = list(registry)
    current = selection.model_id if selection.model_id in registry else options[0]
    model_id = st.selectbox("Model to explain", options, index=options.index(current))
    entry = registry[model_id]
    report_id = model_id
    if final_comparison and entry.get("evaluation_stage") == "final_test":
        family = entry.get("training_summary", {}).get("source_model_family")
        if family in final_reports:
            report_id = family
    render_model_detail(entry, final_reports.get(report_id))

    if selection.response is not None and selection.model_id == model_id:
        st.subheader("Latest prediction")
        st.json(selection.response)
