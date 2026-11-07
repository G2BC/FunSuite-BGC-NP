"""Bioactivity & Properties prediction runner using StrategyFactory.

The rule's ``threads`` become ``funsuite bioactivity-properties --cpus``: ADMET-AI's ``admet_predict`` runs
with its torch/OpenMP/BLAS pools at that count (the Deep-PK web service and PIKAChU use none;
T100). The time limit is ``timeouts.bioactivity_properties`` of the workflow config, passed as ``--timeout-min``
(T88).
"""

import argparse
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import rule_threads, rule_timeout_min
from factory import StrategyFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_bioactivity_prediction")


def _param(params: object, name: str, default: object) -> object:
    """Read a rule param from Snakemake's ``params`` (mapping or attribute access)."""
    if isinstance(params, dict):
        return params.get(name, default)
    return getattr(params, name, default)


def main_snakemake(smk: object) -> None:
    structures_json = Path(smk.input["structures"])
    classification_json = Path(smk.input["classification"])
    output_json = Path(smk.output["bioactivity_json"])
    output_tsv = Path(smk.output["bioactivity_tsv"])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    params = getattr(smk, "params", {})

    model = _param(params, "model", "ensemble")
    admet_ai_cfg = _param(params, "admet_ai", {}) or {}
    deeppk_cfg = _param(params, "deeppk", {}) or {}

    strategy = StrategyFactory.get_bioactivity_strategy(model)
    logger.info(f"Executing Bioactivity & Properties with strategy: {strategy.name}")
    strategy.predict_bioactivity(
        structures_json=structures_json,
        classification_json=classification_json,
        output_json=output_json,
        output_tsv=output_tsv,
        config={
            "admet_ai": dict(admet_ai_cfg),
            "deeppk": dict(deeppk_cfg),
            "timeout_min": rule_timeout_min(smk, "bioactivity_properties"),
        },
        log_file=log_file,
        threads=rule_threads(smk),
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run Bioactivity & Properties.")
    parser.add_argument("structures_json", type=Path, help="Input Chemical Structure report (structures JSON)")
    parser.add_argument("--classification", type=Path, required=True, help="Input Chemical Classification report (classification JSON)")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path")
    parser.add_argument("--output-tsv", type=Path, required=True, help="Output TSV path")
    parser.add_argument("--model", default="ensemble", choices=StrategyFactory.list_bioactivity_strategies(), help="Prediction model")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    parser.add_argument("--threads", type=int, default=None, help="CPUs (funsuite bioactivity-properties --cpus; default: every available CPU)")
    parser.add_argument("--timeout-min", type=float, default=None, help="Stop Bioactivity & Properties past this many minutes (timeouts.bioactivity_properties; default: funsuite bioactivity-properties's own)")
    parser.add_argument(
        "--skip-admet-ai",
        action="store_true",
        help="Do not run ADMET-AI (logP/TPSA/HBD/HBA/QED/Lipinski stay null; PIKAChU molecular weight only).",
    )
    parser.add_argument(
        "--deeppk",
        action="store_true",
        help="Also predict with the Deep-PK web service (opt-in, off by default): this SENDS the "
        "unique predicted SMILES to the University of Queensland server (funsuite bioactivity-properties --deeppk).",
    )
    args = parser.parse_args()

    strategy = StrategyFactory.get_bioactivity_strategy(args.model)
    strategy.predict_bioactivity(
        structures_json=args.structures_json,
        classification_json=args.classification,
        output_json=args.output,
        output_tsv=args.output_tsv,
        config={
            "admet_ai": {"enabled": not args.skip_admet_ai},
            "deeppk": {"enabled": args.deeppk},
            "timeout_min": args.timeout_min,
        },
        log_file=args.log,
        threads=args.threads,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()

