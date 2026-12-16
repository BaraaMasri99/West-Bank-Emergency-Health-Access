import json
import hashlib
from pathlib import Path

from ml.SCRUM7.cv_engine import (
    load_training_data,
    make_cv_splits,
    get_folds_hash
)

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "ml/SCRUM15/outputs"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():

    path = OUTPUT_DIR / "model_training_handoff.json"
    if path.exists():
        raise FileExistsError(path)
    X, y = load_training_data()
    folds = make_cv_splits(X, y)

    folds_hash = get_folds_hash(folds)

    training_data = pd.concat([X, y], axis=1)

    training_hash = hashlib.sha256(
        training_data.to_csv(
            index=True,
            lineterminator="\n"
        ).encode("utf-8")
    ).hexdigest()

    comparison = json.loads(
        (OUTPUT_DIR / "training_comparison.json")
        .read_text(encoding="utf-8")
    )

    foundation = json.loads(
        (ROOT / "ml/SCRUM6/outputs/handoff_metadata.json")
        .read_text(encoding="utf-8")
    )

    handoff = {
        "task": "SCRUM-15",
        "data_status": "synthetic",
        "training_rows": len(X),
        "reserved_test_rows": foundation["counts"]["test"],
        "source_sha256": foundation["source_sha256"],
        "split_manifest_sha256": foundation["manifest_sha256"],
        "training_data_hash": training_hash,
        "folds_hash": folds_hash,
        "cv_folds": 5,
        "random_seed": 42,
        "selection_metric": "f1",
        "final_test_evaluated": False,
        "historical_test_already_seen": (
            foundation["historical_test_already_seen"]
        ),
        "registry_registered": False,
        "models": {}
    }

    for result in comparison:

        name = result["model_name"]

        folder = OUTPUT_DIR

        if name == "gaussian_nb":
            folder = folder / "gaussian_nb"

        model_path = folder / f"{name}.joblib"

        results_path = folder / f"{name}_results.json"

        saved = json.loads(
            results_path.read_text(encoding="utf-8")
        )

        settings = saved.pop("experiment_settings")

        if (settings["training_data_hash"] != training_hash or
                settings["folds_hash"] != folds_hash or saved != result["tuned"]):
            raise ValueError(f"{name}: inconsistent training results")

        handoff["models"][name] = {
            "pipeline_path": model_path.relative_to(ROOT).as_posix(),
            "pipeline_sha256": sha256(model_path),
            "results_path": results_path.relative_to(ROOT).as_posix(),
            "results_sha256": sha256(results_path),
            "baseline": result["baseline"],
            "tuned": result["tuned"],
            "param_grid": settings["param_grid"],
            "score_method": (
                "decision_function"
                if name == "svm"
                else "predict_proba"
            ),
            "threshold": 0.0 if name == "svm" else 0.5,
            "environment": {
                "python": settings["python_version"],
                "scikit_learn": settings["sklearn_version"],
                "numpy": settings["numpy_version"],
                "pandas": settings["pandas_version"]
            }
        }

        print(f"{name}: Handoff prepared successfully.")

    if len(handoff["models"]) != 5:
        raise ValueError("Expected five distinct models")
    with path.open("x", encoding="utf-8") as output:
        json.dump(handoff, output, indent=4, allow_nan=False)

    print("Handoff saved successfully.")
    print(path)


if __name__ == "__main__":
    main()