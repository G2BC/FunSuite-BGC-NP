"""``python -m funsuite_bgc_np.build_stamp [PATH]``: print the provenance a run would record (T645); with ``PATH`` also write the build stamp there.

The stamp (``build_stamp.json``, read first by :func:`funsuite_bgc_np.provenance.current_provenance`) is for a copy of the package that is installed without its ``.git``: run
this in the checkout it was built from and write the file into the installed package directory. Never write one into a checkout, which reads git.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import provenance


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m funsuite_bgc_np.build_stamp", description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("path", nargs="?", help=f"write {provenance.BUILD_STAMP_NAME} here (the package directory of the installed copy, never a checkout)")
    args = parser.parse_args(argv)
    found = provenance.current_provenance()
    print(json.dumps(found.record(), indent=2))
    if args.path:
        try:
            print(f"Wrote {provenance.write_build_stamp(Path(args.path), found)}")
        except ValueError as exc:
            print(f"✗ {exc}")
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
