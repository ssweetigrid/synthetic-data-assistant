"""
Entry point: run from repo root so imports always work.

    streamlit run app.py

Delegates to app/main.py after fixing sys.path (same as Docker PYTHONPATH=/app).
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.main import main

main()
