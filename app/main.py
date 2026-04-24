"""
Data Assistant — Main Streamlit App
Phases 1, 2, 3: Synthetic Data Generation + Talk to Your Data
"""

import sys
from pathlib import Path

# Streamlit sets sys.path around the script dir (`app/`); add repo root so `import app.*` works locally.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

# Load `.env` from project root (same layout as reference project + your credentials path).
try:
    from dotenv import load_dotenv

    load_dotenv(_ROOT / ".env")
except ImportError:
    pass

st.set_page_config(
    page_title="Data Assistant",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.state import init_session_state
from app.ui.theme import inject_global_theme
from app.ui.sidebar import render_sidebar
from app.ui.data_generation import render_data_generation
from app.ui.talk_to_data import render_talk_to_data

inject_global_theme()


def main():
    # Initialise every rerun (safe with `streamlit run app/main.py` when the module stays cached).
    init_session_state()
    tab = render_sidebar()

    if tab == "Data Generation":
        render_data_generation()
    elif tab == "Talk to Your Data":
        render_talk_to_data()


if __name__ == "__main__":
    main()
