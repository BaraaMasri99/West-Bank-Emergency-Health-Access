"""Streamlit entry point for the shared app shell."""
from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from emergency_health_access.runtime.model_predictor import RegistryPredictor
from emergency_health_access.ui import shell

st.set_page_config(page_title="West Bank Emergency Health Access", layout="wide")
shell.render(ROOT, predictor=RegistryPredictor(ROOT / "artifacts/models"))
