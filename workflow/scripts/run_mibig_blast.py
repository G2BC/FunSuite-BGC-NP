"""Snakemake rule script of the MIBiG DIAMOND search (``funsuite mibig-blast`` through its adapter).

The rule's params (``evalue``, ``database_dir``) reach the adapter as its config; the command
writes only the MIBiG summary into the rule's output directory (T73).

The rule searches the directories it declares (``--only``, T148): ``main_snakemake`` passes the
names of its ``input:`` directories below ``results/<sample>/`` (the active mining tools,
``get_primary_mining_dirs``) to ``funsuite mibig-blast --only``, so the predictions of a tool that
is no longer in ``tools.bgc_mining`` but whose directory an earlier run left under the sample are not
searched as current results, and the summary holds the search ``bgc_consolidation`` makes for the
same directories (which then reuses it, ``--only`` on both). The standalone ``--only`` is the same
option; without it every tool directory of the sample is read, as ``funsuite mibig-blast <dir>``
does by hand.
"""

import argparse
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import declared_subdirectories, rule_threads, rule_timeout_min
from factory import ToolAdapterFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_mibig_blast")


def main_snakemake(smk: object) -> None:
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    input_path = Path("results") / sample if sample else Path(smk.input[0])
    # Only what the rule declares is searched, not every directory an earlier run left under the sample
    only = declared_subdirectories(input_path, list(smk.input)) if sample else None
    output_dir = Path(smk.output[0])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    threads = rule_threads(smk)
    params = getattr(smk, "params", {})

    extra_config = {}
    if isinstance(params, dict):
        extra_config = params
    elif hasattr(params, "items"):  # snakemake's Params (a Namedlist)
        extra_config = dict(params.items())
    elif hasattr(params, "__dict__"):
        extra_config = params.__dict__

    adapter = ToolAdapterFactory.get_adapter("mibig_blast", timeout_min=rule_timeout_min(smk, "mibig_blast"))
    adapter.run(
        input_path=input_path,
        output_dir=output_dir,
        config={**extra_config, "only": only},
        threads=threads,
        log_file=log_file,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run the MIBiG DIAMOND search adapter.")
    parser.add_argument("input", type=Path, help="Input sample directory")
    parser.add_argument("output", type=Path, help="Output directory (receives only the summary)")
    parser.add_argument(
        "--only",
        default=None,
        help="Comma-separated directories of the sample to read the predictions from "
        "(funsuite mibig-blast --only; default: every tool directory of the sample)",
    )
    # No default here: left out, `funsuite mibig-blast` applies its own (TOOL_DEFAULTS, T62).
    parser.add_argument("--evalue", type=float, default=None, help="E-value threshold")
    parser.add_argument(
        "--mibig-dir",
        default="",
        help="KnownClusterBlast database directory (funsuite mibig-blast --mibig-dir)",
    )
    parser.add_argument(
        "--threads", type=int, default=None, help="Threads (default: every available CPU)"
    )
    parser.add_argument(
        "--timeout-min", type=float, default=None, help="Stop the run past this many minutes (timeouts.mibig_blast)"
    )
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()

    adapter = ToolAdapterFactory.get_adapter("mibig_blast", timeout_min=args.timeout_min)
    adapter.run(
        input_path=args.input,
        output_dir=args.output,
        config={
            "evalue": args.evalue,
            "database_dir": args.mibig_dir,
            "only": None if args.only is None else [name.strip() for name in args.only.split(",") if name.strip()],
        },
        threads=args.threads,
        log_file=args.log,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
