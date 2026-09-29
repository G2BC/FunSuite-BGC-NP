"""Snakemake rule script of the MIBiG DIAMOND search (``funsuite mibig-blast`` through its adapter).

The rule's params (``evalue``, ``database_dir``) reach the adapter as its config; the command
writes only the MIBiG summary into the rule's output directory (T73).
"""

import argparse
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import rule_threads, rule_timeout_min
from factory import ToolAdapterFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_mibig_blast")


def main_snakemake(smk: object) -> None:
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    input_path = Path("results") / sample if sample else Path(smk.input[0])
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
        config=extra_config,
        threads=threads,
        log_file=log_file,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run the MIBiG DIAMOND search adapter.")
    parser.add_argument("input", type=Path, help="Input sample directory")
    parser.add_argument("output", type=Path, help="Output directory (receives only the summary)")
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
        config={"evalue": args.evalue, "database_dir": args.mibig_dir},
        threads=args.threads,
        log_file=args.log,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
