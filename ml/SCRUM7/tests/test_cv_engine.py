import unittest
import json
import joblib
import pandas as pd

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedKFold

from ml.SCRUM7.cv_engine import (
    make_cv_splits,
    get_folds_hash,
    evaluate_cv,
    tune_model,
    save_tuning_result,
    load_training_data,
    validate_training_data
)

from ml.SCRUM6.shared_preprocessing import (
    resolve_data_path,
    load_frozen_splits,
    feature_target
)


class TestCVEngine(unittest.TestCase):

    def mock_training_data(self, X, y):
        self.enterContext(
            patch(
                "ml.SCRUM7.cv_engine.load_training_data",
                return_value=(X, y)
            )
        )

    def test_fold_reproducibility(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        folds1 = make_cv_splits(X, y)
        folds2 = make_cv_splits(X, y)

        self.assertEqual(
            get_folds_hash(folds1),
            get_folds_hash(folds2)
        )

    def test_no_fold_overlap(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        folds = make_cv_splits(X, y)

        for train_indices, val_indices in folds:
            overlap = set(train_indices).intersection(
                set(val_indices)
            )

            self.assertEqual(len(overlap), 0)

    def test_stratification(self):
        X = pd.DataFrame({"feature": range(50)})
        y = pd.Series([0] * 40 + [1] * 10)

        folds = make_cv_splits(X, y)

        original_ratio = y.mean()

        for train_indices, val_indices in folds:
            train_ratio = y.iloc[train_indices].mean()
            val_ratio = y.iloc[val_indices].mean()

            self.assertAlmostEqual(
                train_ratio, original_ratio, places=2
            )

            self.assertAlmostEqual(
                val_ratio, original_ratio, places=2
            )

    def test_invalid_parameter_grid(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        folds = make_cv_splits(X, y)

        model = DecisionTreeClassifier(random_state=42)

        invalid_grid = {
            "model__invalid_parameter": [1, 2]
        }

        with self.assertRaisesRegex(ValueError, "Invalid parameter"):
            tune_model(model, invalid_grid, X, y, folds)

    def test_failed_model_training(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        folds = make_cv_splits(X, y)
        model = DecisionTreeClassifier(random_state=42)

        grid = {"model__max_depth": [3]}

        with patch(
            "ml.SCRUM7.cv_engine.make_preprocessor",
            return_value="passthrough"
        ):
            with patch.object(
                DecisionTreeClassifier,
                "fit",
                side_effect=RuntimeError("Training failed")
            ):
                with self.assertRaisesRegex(
                    RuntimeError, "Training failed"
                ):
                    tune_model(model, grid, X, y, folds)

    def test_fold_parity_across_models(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        folds = make_cv_splits(X, y)

        dt = DecisionTreeClassifier(random_state=42)

        rf = RandomForestClassifier(
            n_estimators=5,
            random_state=42
        )

        grid = {"model__max_depth": [3]}

        with patch(
            "ml.SCRUM7.cv_engine.make_preprocessor",
            return_value="passthrough"
        ):
            dt_search = tune_model(dt, grid, X, y, folds)
            rf_search = tune_model(rf, grid, X, y, folds)

        self.assertEqual(
            get_folds_hash(dt_search.cv),
            get_folds_hash(rf_search.cv)
        )

        self.assertEqual(
            get_folds_hash(dt_search.cv),
            get_folds_hash(folds)
        )

    def test_no_preprocessing_leakage(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        folds = make_cv_splits(X, y)

        model = DecisionTreeClassifier(random_state=42)
        grid = {"model__max_depth": [3]}

        with patch(
            "ml.SCRUM7.cv_engine.make_preprocessor",
            return_value=StandardScaler()
        ):
            with patch.object(
                StandardScaler,
                "fit",
                autospec=True,
                side_effect=StandardScaler.fit
            ) as fit_mock:

                tune_model(model, grid, X, y, folds)

        self.assertEqual(fit_mock.call_count, 6)

        for i, (train_indices, val_indices) in enumerate(folds):
            fitted_X = fit_mock.call_args_list[i].args[1]

            self.assertEqual(
                list(fitted_X.index),
                list(train_indices)
            )

        final_X = fit_mock.call_args_list[-1].args[1]

        self.assertEqual(
            list(final_X.index),
            list(X.index)
        )

    def test_model_save_load_consistency(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        folds = make_cv_splits(X, y)

        model = DecisionTreeClassifier(random_state=42)
        grid = {"model__max_depth": [3]}

        with patch(
            "ml.SCRUM7.cv_engine.make_preprocessor",
            return_value="passthrough"
        ):
            search = tune_model(model, grid, X, y, folds)

        original_predictions = search.best_estimator_.predict(X)

        with TemporaryDirectory() as temp_dir:
            save_tuning_result(search, "decision_tree", temp_dir)

            model_path = Path(temp_dir) / "decision_tree.joblib"

            loaded_model = joblib.load(model_path)

            loaded_predictions = loaded_model.predict(X)

            self.assertEqual(
                original_predictions.tolist(),
                loaded_predictions.tolist()
            )

    def test_experiment_metadata(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        folds = make_cv_splits(X, y)

        model = DecisionTreeClassifier(random_state=42)
        grid = {"model__max_depth": [3]}

        with patch(
            "ml.SCRUM7.cv_engine.make_preprocessor",
            return_value="passthrough"
        ):
            search = tune_model(model, grid, X, y, folds)

        with TemporaryDirectory() as temp_dir:
            save_tuning_result(search, "decision_tree", temp_dir)

            results_path = Path(temp_dir) / "decision_tree_results.json"

            with open(results_path, encoding="utf-8") as file:
                results = json.load(file)

            settings = results["experiment_settings"]

            self.assertEqual(settings["cv_seed"], 42)
            self.assertEqual(settings["n_splits"], 5)
            self.assertTrue(settings["shuffle"])
            self.assertEqual(settings["refit_metric"], "f1")
            self.assertEqual(settings["search_method"], "GridSearchCV")
            self.assertEqual(settings["param_grid"], grid)

            self.assertEqual(
                settings["folds_hash"],
                get_folds_hash(folds)
            )

            self.assertEqual(
                settings["training_data_hash"],
                search.training_data_hash_
            )

            self.assertEqual(
                len(settings["training_data_hash"]), 64
            )

            self.assertEqual(
                results["best_params"],
                search.best_params_
            )

    def test_reject_invalid_folds(self):
        X = pd.DataFrame({"feature": range(20)})
        y = pd.Series([0, 1] * 10)

        self.mock_training_data(X, y)

        wrong_cv = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=50
        )

        wrong_folds = list(wrong_cv.split(X, y))

        model = DecisionTreeClassifier(random_state=42)
        grid = {"model__max_depth": [3]}

        with self.assertRaisesRegex(ValueError, "CV folds"):
            evaluate_cv(model, X, y, wrong_folds)

        with self.assertRaisesRegex(ValueError, "CV folds"):
            tune_model(model, grid, X, y, wrong_folds)

    def test_training_data_isolation(self):
        splits = load_frozen_splits(
            resolve_data_path()
        )

        train = splits[0]

        expected_X, expected_y = feature_target(train)

        X_train, y_train = load_training_data()

        pd.testing.assert_frame_equal(
            X_train, expected_X
        )

        pd.testing.assert_series_equal(
            y_train, expected_y
        )

    def test_reject_invalid_training_data(self):
        X_train, y_train = load_training_data()

        validate_training_data(X_train, y_train)

        modified_y = y_train.copy()

        modified_y.iloc[0] = 1 - modified_y.iloc[0]

        with self.assertRaisesRegex(
            ValueError, "Input data does not match"
        ):
            validate_training_data(X_train, modified_y)


if __name__ == "__main__":
    unittest.main()