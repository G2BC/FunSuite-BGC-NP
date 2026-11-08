"""FunSuite-BGC-NP package."""

import os
import sys
from pathlib import Path

# Force headless non-GUI matplotlib backend (Agg) to ensure thread-safety on macOS & headless servers
os.environ["MPLBACKEND"] = "Agg"
try:
    import matplotlib
    matplotlib.use("Agg")
except ImportError:
    pass

# Ensure current Python environment's bin directory is always on PATH
_bin_dir = str(Path(sys.prefix) / "bin")
if _bin_dir not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = f"{_bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"

from .chemical_structure import (
    BaseTierATool,
    RaichuRunner,
    StachelhausNnRunner,
    ChemicalStructurePredictor,
    TractabilityGate,
)

__all__ = [
    "__version__",
    "BaseTierATool",
    "RaichuRunner",
    "StachelhausNnRunner",
    "ChemicalStructurePredictor",
    "TractabilityGate",
]
__version__ = "0.3.0.dev0"

