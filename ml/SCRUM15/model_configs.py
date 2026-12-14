from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from pathlib import Path
import yaml
from sklearn.svm import SVC
from src.emergency_health_access.ml.xgboost_config import (
    load_config,
    build_param_grid
)
SEED = 42


def get_decision_tree_config():
    model = DecisionTreeClassifier(
        random_state=SEED
    )

    param_grid = {
        "model__criterion": ["gini", "entropy"],
        "model__max_depth": [3, 5, 10, 15, None],
        "model__min_samples_split": [2, 5, 10],
        "model__min_samples_leaf": [1, 2, 4]
    }

    return model, param_grid



def get_random_forest_config():
    model = RandomForestClassifier(
        random_state=SEED,
        n_jobs=-1
    )

    param_grid = {
        "model__n_estimators": [50, 100, 200],
        "model__max_depth": [5, 10, None],
        "model__min_samples_split": [2, 5],
        "model__min_samples_leaf": [1, 2],
        "model__max_features": ["sqrt", "log2"]
    }

    return model, param_grid


def get_xgboost_config(y_train):
    config = load_config()

    model = XGBClassifier(
        **config["estimator_params"]
    )

    param_grid = build_param_grid(
        config,
        y_train.tolist()
    )

    return model, param_grid



def get_svm_config():
    root = Path(__file__).resolve().parents[2]

    config_path = root / "config/models/svm.yaml"

    config = yaml.safe_load(
        config_path.read_text(encoding="utf-8")
    )

    model = SVC(**config["estimator_params"])

    param_grid = config["param_grid"]

    return model, param_grid