"""FunSuite-BGC-NP package."""

import os
import sys
from pathlib import Path

# Ensure current Python environment's bin directory is always on PATH
_bin_dir = str(Path(sys.prefix) / "bin")
if _bin_dir not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = f"{_bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"

__all__ = ["__version__"]
__version__ = "0.1.0"

