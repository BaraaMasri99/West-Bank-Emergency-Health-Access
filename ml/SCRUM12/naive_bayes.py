"""Run Gaussian Naive Bayes with the shared SCRUM-7 experiment engine."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.naive_bayes import GaussianNB

from ml.SCRUM6 import shared_preprocessing as shared
from ml.SCRUM7 import cv_engine as engine

DATA_HASH = "9db9bb332ac78a702b86e3c389eb92d839831b2fdbddadfccadb246fdf68694e"
SPLIT_HASH = "bafb3c73f4712f78d160fa56765d36dccc301350bcf95328421fd13db057c515"
GRID = [1e-12, 1e-9, 1e-6, 1e-4, 1e-2, 1e-1, 1.0]


def verify_snapshot():
    folder = shared.FOUNDATIONS_DIR / "outputs"
    info = json.loads((folder / "handoff_metadata.json").read_text())
    if shared.sha256(shared.resolve_data_path()) != DATA_HASH or info["source_sha256"] != DATA_HASH:
        raise ValueError("Household CSV differs from the agreed SCRUM-6 snapshot.")
    if (shared.sha256(folder / "split_manifest.csv") != SPLIT_HASH
            or info["manifest_sha256"] != SPLIT_HASH
            or info["counts"] != {"train": 2283, "test": 979} or info["seed"] != 42):
        raise ValueError("Training requires the frozen SCRUM-6 70/30 manifest. See the SCRUM-12 README.")
    return info


def run(destination):
    info = verify_snapshot()
    if destination.exists():
        raise FileExistsError(f"Choose a new output directory: {destination}")
    X, y = engine.load_training_data()
    folds = engine.make_cv_splits(X, y)
    # Check the representation on training folds only. CV fits its own transformers.
    for indices, _ in folds:
        matrix = shared.make_preprocessor().fit_transform(X.iloc[indices])
        if sparse.issparse(matrix) or not np.isfinite(matrix).all():
            raise ValueError("GaussianNB requires a finite dense feature matrix.")

    model = GaussianNB(priors=None)
    baseline = engine.summarize_cv(engine.evaluate_cv(model, X, y, folds))
    search = engine.tune_model(model, {"model__var_smoothing": GRID}, X, y, folds)
    key = "model__var_smoothing"
    winner = search.best_params_[key]
    boundary = "Interior optimum; no expansion."
    if winner in (GRID[0], GRID[-1]):
        scores = search.cv_results_["mean_test_f1"]
        neighbor = 1 if winner == GRID[0] else -2
        boundary = "Boundary tied with its neighbor; keep the original grid."
        if scores[search.best_index_] > scores[neighbor] + 1e-12:
            extra = winner / 10 if winner == GRID[0] else winner * 10
            search = engine.tune_model(model, {key: sorted([*GRID, extra])}, X, y, folds)
            boundary = f"Extended once to {extra:g} after a strict boundary improvement. Final winner: {search.best_params_[key]:g}."

    destination.parent.mkdir(parents=True, exist_ok=True)
    output = destination.parent / f"{destination.name}.pending-{uuid4().hex}"
    output.mkdir()
    try:
        engine.save_tuning_result(search, "gaussian_nb", output)
        results = pd.DataFrame(search.cv_results_)
        results[["param_model__var_smoothing", "mean_test_accuracy", "std_test_accuracy",
                 "mean_test_f1", "std_test_f1", "rank_test_f1"]].to_csv(output / "grid.csv", index=False)
        saved = joblib.load(output / "gaussian_nb.joblib")
        np.testing.assert_array_equal(saved.predict(X), search.best_estimator_.predict(X))
        handoff = {k: info[k] for k in ("source_file", "source_sha256", "manifest_sha256",
                   "counts", "seed", "synthetic", "historical_test_already_seen")}
        handoff.update(baseline=baseline, boundary_review=boundary, final_test_evaluated=False,
                       features=shared.FEATURES, transformed_features=list(saved[0].get_feature_names_out()),
                       classes=saved.classes_.tolist(), model_sha256=shared.sha256(output / "gaussian_nb.joblib"))
        (output / "handoff.json").write_text(json.dumps(handoff, indent=2), encoding="utf-8")
        output.rename(destination)
    except Exception as exc:
        raise RuntimeError(f"Training output is preserved at {output}") from exc
    print(json.dumps(engine.summarize_tuning(search), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output.resolve())
