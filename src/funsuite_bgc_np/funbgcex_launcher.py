"""FunBGCeX Launcher Wrapper.

Guards against PyArrow / Protobuf duplicate symbol collisions on macOS Apple Silicon
and configures Pandas compatibility for FunBGCeX before invoking its CLI main().
"""

from __future__ import annotations

import sys
from pathlib import Path

# 1. Mask PyArrow to prevent Protobuf duplicate symbol SIGSEGV on macOS arm64
sys.modules["pyarrow"] = None
sys.modules["pyarrow.lib"] = None

# 2. Disable infer_string in Pandas 3.0+ to prevent StringDtype repeat_count crashes
try:
    import pandas as pd

    if hasattr(pd.options, "future") and hasattr(pd.options.future, "infer_string"):
        pd.options.future.infer_string = False
except Exception:
    pass

# 3. Patch RepeatSeqFinder if needed for string dtype safety
try:
    import funbgcex.BGfinder as bgf

    _orig_repeat = bgf.RepeatSeqFinder
    bgf.RepeatSeqFinder = lambda *a, **k: (
        lambda r: (r[0], str(r[1]) if r[1] is not None else r[1])
    )(_orig_repeat(*a, **k))
except Exception:
    pass

# 4. Import and execute FunBGCeX main
try:
    from funbgcex.main import main
except ImportError:
    source_root = Path(__file__).resolve().parents[2] / "third_party" / "funbgcex" / "source"
    if source_root.is_dir():
        sys.path.insert(0, str(source_root))
        from funbgcex.main import main
    else:
        raise


if __name__ == "__main__":
    sys.exit(main())

