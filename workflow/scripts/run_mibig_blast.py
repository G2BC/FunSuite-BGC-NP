"""Snakemake rule script to execute MIBiG BLAST+ adapter."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from factory import ToolAdapterFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_mibig_blast")


def main_snakemake(smk: object) -> None:
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    input_path = Path("results") / sample if sample else Path(smk.input[0])
    output_dir = Path(smk.output[0])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    threads = getattr(smk, "threads", 4)
    params = getattr(smk, "params", {})

    extra_config = {}
    if isinstance(params, dict):
        extra_config = params
    elif hasattr(params, "_asdict"):
        extra_config = params._asdict()
    elif hasattr(params, "__dict__"):
        extra_config = params.__dict__

    adapter = ToolAdapterFactory.get_adapter("mibig_blast")
    adapter.run(
        input_path=input_path,
        output_dir=output_dir,
        config=extra_config,
        threads=threads,
        log_file=log_file,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run MIBiG BLAST+ adapter.")
    parser.add_argument("input", type=Path, help="Input sample directory")
    parser.add_argument("output", type=Path, help="Output directory")
    parser.add_argument("--evalue", type=float, default=1e-5, help="E-value threshold")
    parser.add_argument("--threads", type=int, default=4, help="Threads")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()

    adapter = ToolAdapterFactory.get_adapter("mibig_blast")
    adapter.run(
        input_path=args.input,
        output_dir=args.output,
        config={"evalue": args.evalue},
        threads=args.threads,
        log_file=args.log,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
