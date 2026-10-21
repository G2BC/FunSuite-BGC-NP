"""Snakemake rule script to execute mining tool adapters via ToolAdapterFactory."""

import argparse
import logging
import sys
from pathlib import Path

# Add script directory to sys.path so relative imports work seamlessly under Snakemake script:
script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import rule_threads, rule_timeout_min
from factory import ToolAdapterFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_mining_tool")


def _named_input(smk: object, name: str) -> str | None:
    """The path of the rule's named input ``name``, or ``None`` when the rule has none or its input function gave
    an empty list."""
    value = getattr(getattr(smk, "input", None), name, None)
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    return str(value) if value else None


def main_snakemake(snakemake_obj: object) -> None:
    """Execute tool adapter using Snakemake execution context."""
    smk = snakemake_obj
    input_path = Path(smk.input[0])
    output_dir = Path(smk.output[0])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    threads = rule_threads(smk)
    params = getattr(smk, "params", {})

    tool_name = params.get("tool_name") if isinstance(params, dict) else getattr(params, "tool_name", None)
    if not tool_name:
        tool_name = output_dir.name

    if tool_name == "corefinder":
        sample = getattr(smk.wildcards, "sample", None)
        if sample:
            input_path = Path("results") / sample

    extra_config = {}
    if isinstance(params, dict) and "extra_config" in params:
        extra_config = params["extra_config"]
    elif hasattr(params, "extra_config"):
        extra_config = params.extra_config

    # icsbgc_mining / cassis_mining declare the sample's antiSMASH output as their input `antismash` when antiSMASH
    # is in tools.bgc_mining (T260, decision 35): the adapter passes it as --antismash-dir, so cassis.pl skips the
    # anchors antiSMASH's own CASSIS delimited. It is set here from the declared input, never from config.yaml.
    antismash_input = _named_input(smk, "antismash")
    if antismash_input:
        extra_config = {**dict(extra_config or {}), "antismash_dir": antismash_input}
    # icsbgc_mining declares the sample's standalone CASSIS output as its input `cassis` when cassis is in
    # tools.bgc_mining (T321, decision 42): the adapter passes it as --standalone-cassis-dir, so cassis.pl does not run
    # a second time on an anchor standalone CASSIS already delimited. Set here from the declared input only.
    cassis_input = _named_input(smk, "cassis")
    if cassis_input:
        extra_config = {**dict(extra_config or {}), "standalone_cassis_dir": cassis_input}

    logger.info(f"Initializing adapter for '{tool_name}'...")
    # threads: the rule's `threads` (Snakemake's value); the adapter passes it to the tool's
    # own CPU option. The time limit is `timeouts.<tool>` (T88).
    adapter = ToolAdapterFactory.get_adapter(tool_name, timeout_min=rule_timeout_min(smk, tool_name))
    adapter.run(
        input_path=input_path,
        output_dir=output_dir,
        config=extra_config,
        threads=threads,
        log_file=log_file,
    )
    logger.info(f"✓ Tool '{tool_name}' finished successfully.")


def main_cli() -> None:
    """Execute tool adapter from standalone CLI."""
    parser = argparse.ArgumentParser(description="Run a FunSuite tool adapter.")
    parser.add_argument("tool", help="Tool name (e.g. antismash, fbgm, funbgcex)")
    parser.add_argument("input", type=Path, help="Input genome directory or file")
    parser.add_argument("output", type=Path, help="Output directory")
    parser.add_argument(
        "--threads", type=int, default=None, help="CPU threads (default: every available CPU)"
    )
    parser.add_argument(
        "--timeout-min",
        type=float,
        default=None,
        help="Stop the tool past this many minutes (timeouts.<tool>); default: the funsuite command's own",
    )
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    parser.add_argument(
        "--antismash-dir",
        type=Path,
        default=None,
        help="icsbgc / cassis: the sample's antiSMASH output, whose CASSIS-delimited core genes cassis.pl skips (T260)",
    )
    parser.add_argument(
        "--standalone-cassis-dir",
        type=Path,
        default=None,
        help="icsbgc: the sample's standalone CASSIS output, whose cassis.pl runs icsbgc reads instead of repeating (T321)",
    )
    args = parser.parse_args()

    config = {}
    if args.antismash_dir:
        config["antismash_dir"] = str(args.antismash_dir)
    if args.standalone_cassis_dir:
        config["standalone_cassis_dir"] = str(args.standalone_cassis_dir)
    adapter = ToolAdapterFactory.get_adapter(args.tool, timeout_min=args.timeout_min)
    adapter.run(
        input_path=args.input,
        output_dir=args.output,
        config=config or None,
        threads=args.threads,
        log_file=args.log,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
