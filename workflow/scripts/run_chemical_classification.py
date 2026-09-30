"""Step 3 Chemical Classification runner using StrategyFactory.

The rule's ``threads`` become ``funsuite classify --cpus``: the BGC-MAC driver's torch/BLAS pools
and CHAMOIS' ``--jobs`` (its HMMER search) run with that many threads; the NPClassifier and
ClassyFire web services use none (T100). The time limit is ``timeouts.step3`` of the workflow
config, passed as ``--timeout-min`` (T88).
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
logger = logging.getLogger("run_chemical_classification")


def _param(params: object, name: str, default: object) -> object:
    """Read a rule param from Snakemake's ``params`` (mapping or attribute access)."""
    if isinstance(params, dict):
        return params.get(name, default)
    return getattr(params, name, default)


def main_snakemake(smk: object) -> None:
    structures_json = Path(smk.input["structures"])
    output_json = Path(smk.output["classification_json"])
    output_tsv = Path(smk.output["classification_tsv"])
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    params = getattr(smk, "params", {})

    method = _param(params, "method", "bgc_mac")
    npclassifier_cfg = _param(params, "npclassifier", {}) or {}
    classyfire_cfg = _param(params, "classyfire", {}) or {}
    chamois_cfg = _param(params, "chamois", {}) or {}

    strategy = StrategyFactory.get_classification_strategy(method)
    logger.info(f"Executing Step 3 Chemical Classification with strategy: {strategy.name}")
    strategy.classify(
        structures_json=structures_json,
        output_json=output_json,
        output_tsv=output_tsv,
        config={
            "npclassifier": dict(npclassifier_cfg),
            "classyfire": dict(classyfire_cfg),
            "chamois": dict(chamois_cfg),
            "timeout_min": rule_timeout_min(smk, "step3"),
        },
        log_file=log_file,
        threads=rule_threads(smk),
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run Step 3 Chemical Classification.")
    parser.add_argument("structures_json", type=Path, help="Input Step 2 structures JSON")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path")
    parser.add_argument("--output-tsv", type=Path, required=True, help="Output TSV path")
    parser.add_argument("--method", default="bgc_mac", choices=StrategyFactory.list_classification_strategies(), help="Classification method")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    parser.add_argument("--threads", type=int, default=None, help="CPUs (funsuite classify --cpus; default: every available CPU)")
    parser.add_argument("--timeout-min", type=float, default=None, help="Stop Step 3 past this many minutes (timeouts.step3; default: funsuite classify's own)")
    parser.add_argument(
        "--skip-npclassifier",
        action="store_true",
        help="Make no NPClassifier request (npclassifier_* fields stay null).",
    )
    parser.add_argument(
        "--npclassifier-endpoint",
        default=None,
        help="NPClassifier service base URL (default: the public GNPS2 deployment).",
    )
    parser.add_argument(
        "--npclassifier-cache-dir",
        default=None,
        help="On-disk cache of NPClassifier answers (default ~/.funsuite/npclassifier/cache).",
    )
    parser.add_argument(
        "--skip-classyfire",
        action="store_true",
        help="Make no ClassyFire request (classyfire_* fields stay null).",
    )
    parser.add_argument(
        "--classyfire-endpoint",
        default=None,
        help="ClassyFire origin URL (default http://classyfire.wishartlab.com).",
    )
    parser.add_argument(
        "--classyfire-cache-dir",
        default=None,
        help="On-disk cache of ClassyFire answers (default ~/.funsuite/classyfire/cache).",
    )
    parser.add_argument(
        "--chamois",
        action="store_true",
        help="Also predict ChemOnt classes with CHAMOIS (opt-in, off by default; runs locally: "
        "funsuite classify --chamois).",
    )
    args = parser.parse_args()

    npclassifier_cfg: dict[str, object] = {"enabled": not args.skip_npclassifier}
    if args.npclassifier_endpoint:
        npclassifier_cfg["endpoint"] = args.npclassifier_endpoint
    if args.npclassifier_cache_dir:
        npclassifier_cfg["cache_dir"] = args.npclassifier_cache_dir

    classyfire_cfg: dict[str, object] = {"enabled": not args.skip_classyfire}
    if args.classyfire_endpoint:
        classyfire_cfg["endpoint"] = args.classyfire_endpoint
    if args.classyfire_cache_dir:
        classyfire_cfg["cache_dir"] = args.classyfire_cache_dir

    strategy = StrategyFactory.get_classification_strategy(args.method)
    strategy.classify(
        structures_json=args.structures_json,
        output_json=args.output,
        output_tsv=args.output_tsv,
        config={
            "npclassifier": npclassifier_cfg,
            "classyfire": classyfire_cfg,
            "chamois": {"enabled": args.chamois},
            "timeout_min": args.timeout_min,
        },
        log_file=args.log,
        threads=args.threads,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()

