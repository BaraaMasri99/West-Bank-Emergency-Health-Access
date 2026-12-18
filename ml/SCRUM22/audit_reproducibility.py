"""Check approved evidence without fitting models or scoring any test rows."""
import json
import math
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
from jsonschema import validate
from sklearn.exceptions import InconsistentVersionWarning
from sklearn.model_selection import ParameterGrid

from ml.SCRUM6 import shared_preprocessing as data
from ml.SCRUM7 import cv_engine as cv
from ml.SCRUM12 import naive_bayes as nb
from ml.SCRUM15 import model_configs as configs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from emergency_health_access.ml import final_evaluation as final

OUT = ROOT / "ml/SCRUM15/outputs"
EVAL = ROOT / final.OUTPUT_DIR
HASH = final.file_sha256


def check(condition, label):
    if not condition:
        raise ValueError(label)


def reject_constant(token):
    raise ValueError(f"Non-finite JSON number: {token}")


def read(path):
    return json.loads(path.read_bytes(), parse_constant=reject_constant)


def training_evidence(handoff):
    nb.verify_snapshot()
    _, clean, _ = data.load_clean(data.resolve_data_path())
    train, test, manifest = data.freeze_split(clean)
    recorded = pd.read_csv(data.FOUNDATIONS_DIR / "outputs/split_manifest.csv",
                           dtype={data.ID: str})
    pd.testing.assert_frame_equal(manifest, recorded)
    check(set(train[data.ID]).isdisjoint(test[data.ID]), "Train/test overlap")
    X, y = cv.load_training_data()
    expected_X, expected_y = data.feature_target(train.reset_index(drop=True))
    pd.testing.assert_frame_equal(X, expected_X, check_exact=True)
    pd.testing.assert_series_equal(y, expected_y, check_exact=True)
    check(len(X) == handoff["training_rows"] == 2283 and len(test) == 979, "Counts")
    check(cv.SEED == data.SEED == 42 and cv.N_SPLITS == 5, "CV protocol")
    folds = cv.make_cv_splits(X, y)
    held = []
    for fit, val in folds:
        check(not set(fit).intersection(val) and len(fit)+len(val) == len(X), "Overlap")
        check(abs(y.iloc[val].sum() - y.sum()/5) <= 1, "Fold class balance")
        held.extend(val)
    check(sorted(held) == list(range(len(X))), "Validation coverage")
    check(cv.training_hash(X, y) == handoff["training_data_hash"], "Training digest")
    check(cv.get_folds_hash(folds) == handoff["folds_hash"], "Fold digest")
    return X, y, [len(val) for _, val in folds]


def check_settings(settings, handoff, grid):
    expected = dict(cv_seed=42, n_splits=5, shuffle=True, scoring=["accuracy", "f1"],
                    refit_metric="f1", search_method="GridSearchCV", param_grid=grid,
                    sklearn_version="1.8.0", folds_hash=handoff["folds_hash"],
                    training_data_hash=handoff["training_data_hash"])
    for key, value in expected.items():
        check(settings[key] == value, f"Unexpected {key}")


def check_metrics(evaluation):
    """Independent arithmetic on published counts and ROC points only."""
    cm = evaluation["confusion_matrix"]
    tn, fp, fn, tp = (cm[k] for k in ("true_negative", "false_positive",
                                     "false_negative", "true_positive"))
    check(tn+fp+fn+tp == evaluation["test_size"] == 979, "Confusion total")
    check((tn+fp, fn+tp) == (502, 477), "Class totals")
    roc = evaluation["roc_curve"]
    x, y = roc["false_positive_rate"], roc["true_positive_rate"]
    check(len(x) == len(y) and x == sorted(x) and y == sorted(y)
          and x[0] == y[0] == 0 and x[-1] == y[-1] == 1, "Invalid ROC")
    expected = dict(accuracy=(tn+tp)/979, precision=tp/(tp+fp), recall=tp/(tp+fn),
                    f1=2*tp/(2*tp+fp+fn), roc_auc=float(np.trapezoid(y, x)))
    for key, value in expected.items():
        check(math.isclose(value, evaluation["metrics"][key], rel_tol=0, abs_tol=1e-12),
              f"Incorrect {key}")


def check_decision_contract(name, source):
    method = "decision_function" if name == "svm" else "predict_proba"
    threshold = final.PROTOCOL_THRESHOLDS[method]
    check(source["score_method"] == method, f"{name} expected {method}")
    value = source["threshold"]
    check(type(value) in (int, float) and value == threshold,
          f"{name} expected threshold {threshold}, got {value!r}")
    return method, threshold


def review_model(name, entry, row, pipeline, grid, sample, h, lock, registry):
    path = ROOT / entry["results_path"]
    check(HASH(path) == entry["results_sha256"], f"{name} result digest")
    result = read(path)
    settings = result.pop("experiment_settings")
    check_settings(settings, h, grid)
    check(entry["param_grid"] == grid, "Handoff grid")
    env = entry["environment"]
    check(env == dict(python=settings["python_version"], numpy=settings["numpy_version"],
                      pandas=settings["pandas_version"], scikit_learn=settings["sklearn_version"]),
          "Recorded environment")
    check(result == entry["tuned"] == dict(row["training_cv"], best_params=row["best_params"]),
          f"{name} CV summary")
    params = result["best_params"]
    check(params in ParameterGrid(grid), f"{name} winner outside grid")
    for key, value in params.items():
        check(pipeline.get_params()[key] == value, f"{name} fitted {key}")
    if name in ("decision_tree", "random_forest", "xgboost", "svm"):
        check(pipeline[-1].random_state == settings["model_params"]["random_state"] == 42,
              f"{name} estimator seed")
    check(list(pipeline.classes_) == [0, 1], f"{name} classes")
    method, threshold = check_decision_contract(name, entry)
    scores = np.array(final.class_one_scores(pipeline, sample, method))
    check(np.isfinite(scores).all(), f"{name} non-finite score")
    np.testing.assert_array_equal(pipeline.predict(sample), scores >= threshold)

    report = read(EVAL / "final_test" / f"{name}.json")
    validate(report, final.schema("model_evaluation_metadata"))
    check(report["model_id"] == name and report["positive_class"] == 1, "Report identity")
    check(report["split"]["manifest_sha256"] == h["split_manifest_sha256"]
          and report["split"]["historical_test_already_seen"] is True, "Report split")
    check_metrics(report["evaluation"])
    # SCRUM-17 omits probability-only Brier scores from the shared table.
    shared = report["evaluation"]["metrics"].copy()
    if method == "predict_proba":
        shared.pop("brier_score")
    check(row["final_test"] == shared, f"{name} final comparison")
    bundle = ROOT / "artifacts/models" / registry["model_id"]
    meta = read(bundle / "model.json")
    check(meta["training_summary"]["source_model_family"] == name
          and meta["model_id"] == registry["model_id"], "Registry identity")
    check(entry["pipeline_sha256"] == lock["pipelines_sha256"][name]
          == registry["artifact_sha256"] == meta["artifact_sha256"]
          == HASH(bundle / "pipeline.joblib"), "Pipeline provenance")
    check(meta["input_features"] == data.RAW_FEATURES and
          meta["training_summary"]["best_parameters"] == params, f"{name} runtime schema")
    check(meta["class_mapping"] == report["class_mapping"] == final.CLASS_MAPPING, "Classes")
    for source in (row, report, registry, meta):
        check_decision_contract(name, source)
    return dict(candidates=len(ParameterGrid(grid)), training_environment=env,
                pipeline=entry["pipeline_path"], sha256=entry["pipeline_sha256"],
                baseline=entry["baseline"], tuned=result, test=row["final_test"],
                rank=row["rank"], confusion=report["evaluation"]["confusion_matrix"],
                method=method, threshold=threshold, training_predictions=len(sample))


def audit():
    env = cv.environment_versions()
    check(env["scikit-learn"] == "1.8.0", "Expected scikit-learn 1.8.0")
    h = read(ROOT / final.HANDOFF_PATH)
    foundation = read(ROOT / final.SCRUM6_METADATA_PATH)
    final.check_handoff(h, foundation)
    X, y, sizes = training_evidence(h)
    grids = dict(decision_tree=configs.get_decision_tree_config()[1],
                 random_forest=configs.get_random_forest_config()[1],
                 xgboost=configs.get_xgboost_config(y)[1], svm=configs.get_svm_config()[1],
                 gaussian_nb={"model__var_smoothing": nb.GRID})
    comparison = read(ROOT / final.COMPARISON_PATH)
    lock = read(ROOT / final.LOCK_PATH)
    check(lock["status"] == "completed" and lock == comparison["locked_run"], "Lock")
    check(HASH(ROOT / final.HANDOFF_PATH) == lock["handoff_sha256"], "Locked handoff")
    for source in (foundation, h, comparison):
        check(source["historical_test_already_seen"] is True, "Historical disclosure")
    index = read(EVAL / "runtime_registry.json")
    check(index["comparison_sha256"] == HASH(ROOT / final.COMPARISON_PATH), "Comparison digest")
    rows = comparison["models"]
    ranked = sorted(rows, key=lambda r: (-r["final_test"]["f1"], -r["final_test"]["roc_auc"],
                                         -r["final_test"]["average_precision"], r["model_id"]))
    check(rows == ranked and [r["rank"] for r in rows] == [1, 2, 3, 4, 5], "Ranking")
    bundles = {r["family"]: r for r in index["models"]}
    winner = rows[0]["model_id"]
    check(winner == comparison["selected_model"] == "svm"
          and bundles[winner]["model_id"] == index["selected_model_id"], "Selected model")
    saved = read(OUT / "training_comparison.json")
    check(set(grids) == set(h["models"]) == set(bundles) == {r["model_id"] for r in rows}
          == {r["model_name"] for r in saved} and len(saved) == len(index["models"]) == 5,
          "Expected exactly five distinct families")
    for name, entry in h["models"].items():
        check(entry["pipeline_sha256"] == lock["pipelines_sha256"][name]
              == bundles[name]["artifact_sha256"], f"{name} locked digest")
    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        pipelines = final.load_checked_pipelines(ROOT, h, data.FEATURES)
    sample = X.head(10)
    for record, (_, expected) in zip(sample[data.RAW_FEATURES].to_dict("records"), sample.iterrows()):
        np.testing.assert_array_equal(data.prediction_frame(record).iloc[0], expected)
    models = {}
    for row in rows:
        name = row["model_id"]
        models[name] = review_model(name, h["models"][name], row, pipelines[name],
                                    grids[name], sample, h, lock, bundles[name])
    for item in saved:
        for stage in ("baseline", "tuned"):
            check(item[stage] == models[item["model_name"]][stage], "Training comparison")
    nb_info = read(OUT / "gaussian_nb/handoff.json")
    check(nb_info["baseline"] == models["gaussian_nb"]["baseline"]
          and nb_info["model_sha256"] == models["gaussian_nb"]["sha256"], "NB handoff")
    gaps = read(OUT / "overfitting_analysis.json")
    for name in ("decision_tree", "random_forest"):
        for stage in ("baseline", "tuned"):
            for metric in ("accuracy", "f1"):
                values = gaps[name][stage][metric]
                check(math.isclose(values["validation_mean"], models[name][stage][metric+"_mean"])
                      and math.isclose(values["train_mean"]-values["validation_mean"], values["gap"]),
                      "Overfitting summary")
    return dict(status="PASS", scope="Saved evidence and training-only predictions; no retraining",
                historical_test_already_seen=True, verification_environment=env,
                evaluation_environment=lock["environment"], selected=winner, models=models,
                gaps=gaps, validation_sizes=sizes, seed=42, scoring=["accuracy", "f1"], refit="f1",
                hashes={k: h[k] for k in ("source_sha256", "split_manifest_sha256",
                                          "training_data_hash", "folds_hash")})


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, indent=2, allow_nan=False))
