"""Shared repository paths independent of the working directory."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
WEB = ROOT / "web"
