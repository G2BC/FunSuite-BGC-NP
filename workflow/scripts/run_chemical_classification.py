"""Step 3 Chemical Classification runner using StrategyFactory."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from factory import StrategyFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_chemical_classification")


def main_snakemake(smk: object) -> None:
    structures_json = Path(smk.input["structures"])
    output_json = Path(smk.output["classification_json"])
    output_tsv = Path(smk.output["classification_tsv"])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    params = getattr(smk, "params", {})

    method = "bgc_mac"
    if isinstance(params, dict):
        method = params.get("method", "bgc_mac")
    elif hasattr(params, "method"):
        method = params.method

    strategy = StrategyFactory.get_classification_strategy(method)
    logger.info(f"Executing Step 3 Chemical Classification with strategy: {strategy.name}")
    strategy.classify(
        structures_json=structures_json,
        output_json=output_json,
        output_tsv=output_tsv,
        log_file=log_file,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run Step 3 Chemical Classification.")
    parser.add_argument("structures_json", type=Path, help="Input Step 2 structures JSON")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path")
    parser.add_argument("--output-tsv", type=Path, required=True, help="Output TSV path")
    parser.add_argument("--method", default="bgc_mac", choices=StrategyFactory.list_classification_strategies(), help="Classification method")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()

    strategy = StrategyFactory.get_classification_strategy(args.method)
    strategy.classify(
        structures_json=args.structures_json,
        output_json=args.output,
        output_tsv=args.output_tsv,
        log_file=args.log,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()

