"""Integrated Streamlit test. Only NB is trained, in a temporary directory."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))


class TrainingPageTests(unittest.TestCase):
    def test_selected_training_in_shell(self):
        from emergency_health_access.ui.pages import training_tuning as page

        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception)
        app.sidebar.radio[1].set_value("Training & Tuning").run()
        self.assertFalse(app.exception)
        self.assertIn("uploads are preview only", app.info[0].value)
        self.assertEqual(app.multiselect[0].value, list(page.MODELS))
        results = json.loads((ROOT / "ml/SCRUM15/outputs/training_comparison.json").read_text())
        table = app.dataframe[0].value
        self.assertEqual(len(table), 5)
        for i, row in enumerate(results):
            self.assertEqual(table.iloc[i]["Tuned F1"], row["tuned"]["f1_mean"])
            expected = {k.removeprefix("model__"): str(v)
                        for k, v in row["tuned"]["best_params"].items()}
            self.assertEqual(dict(app.dataframe[i+1].value.values), expected)
            self.assertIn("GridSearchCV", str(app.json[3*i+1].value))
        app.multiselect[0].set_value([]).run()
        self.assertTrue(app.button[0].disabled)
        app.multiselect[0].set_value(["Gaussian Naive Bayes"]).run()
        self.assertFalse(app.button[0].disabled)
        train = page.train_model
        with TemporaryDirectory() as tmp:
            def isolated(name, run_dir):
                self.assertEqual(name, "gaussian_nb")
                return train(name, Path(tmp) / run_dir.name)

            with patch.object(page, "train_model", side_effect=isolated) as call:
                app.button[0].click().run()
                call.assert_called_once()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertIn("Training completed", app.success[0].value)
            self.assertTrue(any("Local experiment ID" in c.value for c in app.caption))
            local = next(Path(tmp).rglob("training_summary.json"))
            self.assertEqual(json.loads(local.read_text()), next(
                row for row in results if row["model_name"] == "gaussian_nb"))
            self.assertTrue(table.equals(app.dataframe[0].value))
