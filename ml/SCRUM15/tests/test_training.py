import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np

from sklearn.model_selection import ParameterGrid

from ml.SCRUM15 import train_models as tm

from ml.SCRUM15.model_configs import (
    get_decision_tree_config,
    get_random_forest_config,
    get_xgboost_config,
    get_svm_config
)

from ml.SCRUM7.cv_engine import (
    load_training_data,
    make_cv_splits,
    get_folds_hash,
    tune_model,
    summarize_tuning,
    save_tuning_result
)


class TestTraining(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.X, cls.y = load_training_data()
        cls.folds = make_cv_splits(cls.X, cls.y)

    def test_training_partition(self):

        self.assertEqual(len(self.X), 2283)
        self.assertEqual(len(self.y), 2283)
        self.assertEqual(len(self.folds), 5)

    def test_reproducible_folds(self):

        new_folds = make_cv_splits(self.X, self.y)

        self.assertEqual(
            get_folds_hash(self.folds),
            get_folds_hash(new_folds)
        )

    def test_parameter_grids(self):

        configs = [
            (get_decision_tree_config(), 90),
            (get_random_forest_config(), 72),
            (get_xgboost_config(self.y), 192),
            (get_svm_config(), 112)
        ]

        for (_, grid), expected in configs:

            self.assertEqual(
                len(ParameterGrid(grid)),
                expected
            )

    def test_train_all_models(self):

        expected_models = [
            "decision_tree",
            "random_forest",
            "gaussian_nb",
            "xgboost",
            "svm"
        ]

        with patch.object(tm, "main") as mock_main:

            mock_main.side_effect = (
                lambda name, run_dir: {"model_name": name}
            )

            results = tm.train_all_models()

            called_models = [
                call.args[0]
                for call in mock_main.call_args_list
            ]

            run_dirs = {
                call.args[1]
                for call in mock_main.call_args_list
            }

            self.assertEqual(mock_main.call_count, 5)
            self.assertEqual(called_models, expected_models)
            self.assertEqual(len(run_dirs), 1)
            self.assertEqual(len(results), 5)

    def test_save_training_summary(self):

        baseline = {
            "accuracy_mean": 0.70,
            "accuracy_std": 0.02,
            "f1_mean": 0.69,
            "f1_std": 0.02
        }

        tuned = {
            "accuracy_mean": 0.78,
            "accuracy_std": 0.02,
            "f1_mean": 0.76,
            "f1_std": 0.02,
            "best_params": {
                "model__max_depth": 3
            }
        }

        with tempfile.TemporaryDirectory() as directory:

            summary = tm.save_training_summary(
                "decision_tree",
                baseline,
                tuned,
                directory
            )

            path = Path(directory) / "training_summary.json"

            self.assertTrue(path.exists())

            saved = json.loads(
                path.read_text(encoding="utf-8")
            )

            self.assertEqual(saved, summary)
            self.assertEqual(saved["baseline"], baseline)
            self.assertEqual(saved["tuned"], tuned)

    def test_model_save_and_load(self):

        model, _ = get_decision_tree_config()

        small_grid = {
            "model__max_depth": [3]
        }

        search = tune_model(
            model,
            small_grid,
            self.X,
            self.y,
            self.folds
        )

        predictions_before = search.best_estimator_.predict(
            self.X.head(50)
        )

        with tempfile.TemporaryDirectory() as directory:

            save_tuning_result(
                search,
                "decision_tree",
                directory
            )

            model_path = (
                Path(directory) / "decision_tree.joblib"
            )

            results_path = (
                Path(directory) / "decision_tree_results.json"
            )

            self.assertTrue(model_path.exists())
            self.assertTrue(results_path.exists())

            loaded_model = joblib.load(model_path)

            predictions_after = loaded_model.predict(
                self.X.head(50)
            )

            np.testing.assert_array_equal(
                predictions_before,
                predictions_after
            )

            saved_results = json.loads(
                results_path.read_text(encoding="utf-8")
            )

            self.assertEqual(
                saved_results["best_params"],
                search.best_params_
            )

    def test_reproducible_training(self):

        small_grid = {
            "model__max_depth": [3, 5]
        }

        model1, _ = get_decision_tree_config()
        model2, _ = get_decision_tree_config()

        search1 = tune_model(
            model1,
            small_grid,
            self.X,
            self.y,
            self.folds
        )

        search2 = tune_model(
            model2,
            small_grid,
            self.X,
            self.y,
            self.folds
        )

        self.assertEqual(
            summarize_tuning(search1),
            summarize_tuning(search2)
        )


if __name__ == "__main__":
    unittest.main()