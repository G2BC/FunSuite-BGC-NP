"""Step 2 Chemical Structure Prediction runner using StrategyFactory.

The rule's ``threads`` become ``funsuite chemical-structure --cpus``: the torch/BLAS pools of the BGC-MAP
driver and of the MASPR driver run with that many threads (RAIChU and the Stachelhaus-NN matcher
are single-threaded Python and take none; T100). The time limit is ``timeouts.chemical_structure`` of the
workflow config, passed as ``--timeout-min`` (T88).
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
logger = logging.getLogger("run_structure_prediction")


#: The routes table `funsuite chemical-structure` writes beside the report it is given (T235; `structure_routing.ROUTES_TSV_NAME`, which
#: the adapters do not import: a test keeps the two names equal). The rule declares it as an output.
ROUTES_TSV_NAME = "structure_routes.tsv"


def main_snakemake(smk: object) -> None:
    consolidated_json = Path(smk.input["consolidated_json"])
    output_json = Path(smk.output["predictions_json"])
    output_tsv = Path(smk.output["predictions_tsv"])
    routes_tsv = Path(smk.output["routes_tsv"])
    if routes_tsv != output_json.parent / ROUTES_TSV_NAME:
        # `funsuite chemical-structure` has no option for it: it writes the table beside the report, so a rule that declares it
        # elsewhere would end with a missing output only after the whole run.
        raise ValueError(
            f"The rule declares the routes table at {routes_tsv}, but `funsuite chemical-structure` writes {ROUTES_TSV_NAME} "
            f"beside the report ({output_json.parent / ROUTES_TSV_NAME}); declare it there."
        )
    log_file = Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None
    params = getattr(smk, "params", {})

    engine = "ensemble"
    chemical_structure_config: dict = {}
    if isinstance(params, dict):
        engine = params.get("engine", "ensemble")
        chemical_structure_config = dict(params.get("chemical_structure_config", {}) or {})
    else:
        if hasattr(params, "engine"):
            engine = params.engine
        if hasattr(params, "chemical_structure_config"):
            chemical_structure_config = dict(params.chemical_structure_config or {})

    chemical_structure_config["timeout_min"] = rule_timeout_min(smk, "chemical_structure")
    strategy = StrategyFactory.get_structure_strategy(engine)
    logger.info(f"Executing Step 2 Structure Prediction with strategy: {strategy.name}")
    strategy.predict(
        consolidated_json=consolidated_json,
        output_json=output_json,
        output_tsv=output_tsv,
        config=chemical_structure_config,
        log_file=log_file,
        threads=rule_threads(smk),
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run Step 2 Structure Prediction.")
    parser.add_argument("consolidated_json", type=Path, help="Input consolidated BGC JSON")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path")
    parser.add_argument("--output-tsv", type=Path, required=True, help="Output TSV path")
    parser.add_argument("--engine", default="ensemble", choices=["ensemble", "raichu", "maspr"], help="Synthesis engine")
    parser.add_argument("--maspr-env", default=None, help="MASPR helper env prefix or bin/ (engine maspr; default $FUNSUITE_MASPR_ENV)")
    parser.add_argument("--maspr-k", type=int, default=None, help="Ranked MASPR labels per A-domain (engine maspr; default 5)")
    parser.add_argument("--maspr-flank", type=int, default=None, help="Residues added to an antiSMASH AMP-binding feature for a MASPR window (engine maspr; default 250)")
    parser.add_argument("--maspr-startup-timeout", type=float, default=None, help=argparse.SUPPRESS)  # removed in T190: refused below
    parser.add_argument("--paras", action="store_true", help="Ask PARAS (on by default since T453; kept so an older command line works)")
    parser.add_argument("--no-paras", action="store_true", help="Do not ask PARAS (chemical_structure.paras.enabled: false)")
    parser.add_argument("--paras-model", default=None, help="PARAS model (chemical_structure.paras.model; default paras; not with --no-paras)")
    parser.add_argument("--gene-scope", choices=["core", "envelope"], default=None, help="The genes of each BGC the step reads (chemical_structure.gene_scope; default: funsuite chemical-structure's own, core)")
    parser.add_argument("--timeout-min", type=float, default=None, help="Stop Step 2 past this many minutes (timeouts.chemical_structure; default: funsuite chemical-structure's own)")
    parser.add_argument("--threads", type=int, default=None, help="CPUs (funsuite chemical-structure --cpus; default: every available CPU)")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()

    # Same keys the Snakemake mode receives from `chemical_structure:` in config/config.yaml, so a rule run
    # can be reproduced verbatim from the command line.
    chemical_structure_config = {}
    if args.maspr_env:
        chemical_structure_config["maspr_env"] = args.maspr_env
    if args.maspr_k is not None:
        chemical_structure_config["maspr_k"] = args.maspr_k
    if args.maspr_flank is not None:
        chemical_structure_config["maspr_flank"] = args.maspr_flank
    if args.gene_scope:
        chemical_structure_config["gene_scope"] = args.gene_scope
    if args.no_paras and (args.paras or args.paras_model):
        parser.error("--no-paras cannot be combined with --paras or --paras-model")
    if args.no_paras:
        chemical_structure_config["paras"] = {"enabled": False}
    elif args.paras_model:
        # The `chemical_structure.paras` section; `funsuite chemical-structure` refuses a model it does not know.
        chemical_structure_config["paras"] = {"enabled": True, "model": args.paras_model}
    if args.maspr_startup_timeout is not None:
        # Removed in T190 (MASPR runs no server): the strategy refuses the key, naming --timeout-min.
        chemical_structure_config["maspr_startup_timeout"] = args.maspr_startup_timeout
    chemical_structure_config["timeout_min"] = args.timeout_min
    strategy = StrategyFactory.get_structure_strategy(args.engine)
    strategy.predict(
        consolidated_json=args.consolidated_json,
        output_json=args.output,
        output_tsv=args.output_tsv,
        config=chemical_structure_config,
        log_file=args.log,
        threads=args.threads,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()

