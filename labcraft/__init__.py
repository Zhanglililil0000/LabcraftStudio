"""Labcraft Studio desktop application."""
import sys
from pathlib import Path

# Optional offline dependencies for the original Windows workstation.
_vendor = Path(__file__).resolve().parents[1] / ".local" / "vendor"
if _vendor.is_dir():
    sys.path.append(str(_vendor))
