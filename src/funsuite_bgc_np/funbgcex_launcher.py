"""FunBGCeX launcher: runtime guards around the installed ``funbgcex`` CLI.

``python -m funsuite_bgc_np.funbgcex_launcher <gbk_dir> <output_dir> [options]`` runs
``funbgcex.main.main()`` of the installed package (pinned to 1.0.1 by
``workflow/envs/funbgcex.post-deploy.sh``) with its arguments unchanged. The guards below
only set state in this process: no upstream file is edited and no upstream function is
replaced.

1. PyArrow is masked. When pandas imports the pyarrow C extension it links conda-forge's
   dynamic libprotobuf; TensorFlow then initialises its own static protobuf symbols and the
   duplicate symbols crash the interpreter (SIGSEGV) on macOS arm64.
2. pandas string inference stays off. Upstream's RiPP finder creates the ``repeat_count``
   column from the string ``"none"`` and then assigns an int into it, which the pandas 3
   string dtype rejects. The env pins ``pandas<3`` (upstream's own requirement), where this
   option is already off; setting it keeps the column an object column in any case.
"""

from __future__ import annotations

import sys

# Each guard precedes the import it protects, hence the imports below the statements.
sys.modules["pyarrow"] = None
sys.modules["pyarrow.lib"] = None

import pandas as pd

pd.set_option("future.infer_string", False)

from funbgcex.main import main

if __name__ == "__main__":
    sys.exit(main())
