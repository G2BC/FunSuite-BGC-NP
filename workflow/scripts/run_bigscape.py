"""Snakemake rule script to execute BiG-SCAPE clustering adapter."""

import argparse
import logging
import os
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import rule_threads, rule_timeout_min
from factory import ToolAdapterFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_bigscape")


def declared_subdirectories(sample_dir: Path, declared: list[str]) -> list[str]:
    """The rule's declared input directories as names relative to ``sample_dir`` (``--only``).

    ``bigscape_clustering`` declares the active mining tools' output directories
    (``get_primary_mining_dirs``); BiG-SCAPE reads those and nothing else under the sample.
    """
    names = [os.path.relpath(path, sample_dir) for path in declared]
    outside = [str(path) for path, name in zip(declared, names, strict=True) if name.split(os.sep)[0] == os.pardir]
    if outside:
        raise ValueError(f"Declared BiG-SCAPE input(s) outside {sample_dir}: {', '.join(outside)}")
    return names


def main_snakemake(smk: object) -> None:
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    input_path = Path("results") / sample if sample else Path(smk.input[0])
    # Only what the rule declares is read, not every directory an earlier run left under the sample
    only = declared_subdirectories(input_path, list(smk.input)) if sample else None
    output_dir = Path(smk.output[0])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    threads = rule_threads(smk)
    params = getattr(smk, "params", {})

    extra_config = {}
    if isinstance(params, dict):
        extra_config = params
    elif hasattr(params, "_asdict"):
        extra_config = params._asdict()
    elif hasattr(params, "__dict__"):
        extra_config = params.__dict__

    adapter = ToolAdapterFactory.get_adapter("bigscape", timeout_min=rule_timeout_min(smk, "bigscape"))
    adapter.run(
        input_path=input_path,
        output_dir=output_dir,
        config={**extra_config, "only": only},
        threads=threads,
        log_file=log_file,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run BiG-SCAPE adapter.")
    parser.add_argument("input", type=Path, help="Input sample directory")
    parser.add_argument("output", type=Path, help="Output directory")
    parser.add_argument(
        "--only",
        default=None,
        help="Comma-separated directories of the sample to read (default: every directory of the sample)",
    )
    # No defaults here: an option left out is not passed, and `funsuite bigscape` applies
    # its own (funsuite_bgc_np.defaults.TOOL_DEFAULTS, T62).
    parser.add_argument("--cutoff", type=float, default=None, help="Distance cutoff")
    parser.add_argument(
        "--classify", choices=["category", "class", "legacy"], default=None, help="BiG-SCAPE --classify mode"
    )
    parser.add_argument(
        "--threads", type=int, default=None, help="Threads (default: every available CPU)"
    )
    parser.add_argument(
        "--timeout-min", type=float, default=None, help="Stop the run past this many minutes (timeouts.bigscape)"
    )
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()

    adapter = ToolAdapterFactory.get_adapter("bigscape", timeout_min=args.timeout_min)
    adapter.run(
        input_path=args.input,
        output_dir=args.output,
        config={
            "cutoff": args.cutoff,
            "classify": args.classify,
            "only": None if args.only is None else [name for name in args.only.split(",") if name.strip()],
        },
        threads=args.threads,
        log_file=args.log,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
