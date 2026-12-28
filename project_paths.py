"""Shared repository paths independent of the working directory."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
WEB = ROOT / "web"

def utf8_stdout():
    """Use UTF-8 for CLI output even when redirected via Korean Windows."""
    import sys
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf8')
