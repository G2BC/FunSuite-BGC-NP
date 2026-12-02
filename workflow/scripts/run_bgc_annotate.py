"""BGC Annotate runner using StrategyFactory (T265).

Runs the strategy named by ``bgc_annotate.strategy`` (``ensemble``: ``funsuite bgc-annotate``) with the annotators of
``tools.bgc_annotate``, passed even when the list is empty, so the job runs exactly the configured annotators (none:
the report says no annotator ran). The rule's ``threads`` become ``--cpus`` and ``timeouts.bgc_annotate`` of the
workflow config ``--timeout-min`` (T88). The evidence tables, the tools' own files, the runner's cache and the exports
(``exports/``, T280) are written beside the report the rule declares.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import rule_threads, rule_timeout_min
from factory import StrategyFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_bgc_annotate")


def _param(params: object, name: str, default: object) -> object:
    """Read a rule param from Snakemake's ``params`` (mapping or attribute access)."""
    if isinstance(params, dict):
        return params.get(name, default)
    return getattr(params, name, default)


def run_bgc_annotate_job(
    consolidated_json: Path,
    output_json: Path,
    annotators: list[str],
    strategy: str = "ensemble",
    timeout_min: float | None = None,
    log_file: Path | None = None,
    threads: int | None = None,
    eggnog_sensitive: bool = False,
    deeptmhmm2: bool = True,
    host_context: str = "unknown",
    holdout: str = "none",
    exclude_reference_taxon: Sequence[int] = (),
    reference_search_depth: int = 25,
    structure_search_scope: str = "all",
) -> Path:
    """Run the configured BGC Annotate strategy on one sample and return the report path. ``host_context`` (T677 D2,
    ``bgc_annotate.host_context``: plant, animal, both or unknown) is the sample's host (``funsuite bgc-annotate --host-context``). ``eggnog_sensitive`` (T594,
    ``bgc_annotate.eggnog_mapper.sensitive``) asks for eggNOG-mapper's sensitive search (``funsuite bgc-annotate --eggnog-sensitive``);
    ``deeptmhmm2`` false (T655, ``bgc_annotate.deeptmhmm2.enabled: false``) leaves DeepTMHMM2 out of the InterProScan run
    (``funsuite bgc-annotate --no-deeptmhmm2``). ``holdout`` and ``exclude_reference_taxon`` (T441 part (a), ``bgc_annotate.holdout`` and
    ``bgc_annotate.exclude_reference_taxon``) hold references out of ``reference_homology`` (``funsuite bgc-annotate --holdout`` and ``--exclude-reference-taxon``);
    ``reference_search_depth`` (``bgc_annotate.reference_search_depth``: 25, production's, a larger number, or 0 for ``all``) is how many targets the search they read keeps per query and database
    (``funsuite bgc-annotate --reference-search-depth``; only with a hold-out).
    ``structure_search_scope`` (T287 split (b), ``bgc_annotate.structure_search.scope``: ``all`` or ``dark``) is the scope of the opt-in structure search
    (``funsuite bgc-annotate --structure-search-scope``); the annotator itself is in ``annotators`` when ``bgc_annotate.structure_search.enabled`` is true."""
    chosen = StrategyFactory.get_annotate_strategy(strategy)
    logger.info(
        f"Executing BGC Annotate with strategy: {chosen.name}; annotators: {', '.join(annotators) or 'none'}"
    )
    return chosen.annotate(
        consolidated_json=consolidated_json,
        output_json=output_json,
        annotators=annotators,
        config={
            "timeout_min": timeout_min,
            "eggnog_sensitive": bool(eggnog_sensitive),
            "deeptmhmm2": bool(deeptmhmm2),
            "host_context": str(host_context),
            "holdout": str(holdout),
            "exclude_reference_taxon": [int(taxid) for taxid in exclude_reference_taxon],
            "reference_search_depth": int(reference_search_depth),
            "structure_search_scope": str(structure_search_scope),
        },
        log_file=log_file,
        threads=threads,
    )


def main_snakemake(smk: object) -> None:
    params = getattr(smk, "params", {})
    run_bgc_annotate_job(
        consolidated_json=Path(smk.input["consolidated_json"]),
        output_json=Path(smk.output["report_json"]),
        annotators=[str(name) for name in (_param(params, "annotators", []) or [])],
        strategy=str(_param(params, "strategy", "ensemble")),
        timeout_min=rule_timeout_min(smk, "bgc_annotate"),
        log_file=Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None,
        threads=rule_threads(smk),
        eggnog_sensitive=bool(_param(params, "eggnog_sensitive", False)),
        deeptmhmm2=bool(_param(params, "deeptmhmm2", True)),
        host_context=str(_param(params, "host_context", "unknown")),
        holdout=str(_param(params, "holdout", "none")),
        exclude_reference_taxon=[int(taxid) for taxid in (_param(params, "exclude_reference_taxon", []) or [])],
        reference_search_depth=int(_param(params, "reference_search_depth", 25)),
        structure_search_scope=str(_param(params, "structure_search_scope", "all")),
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run BGC Annotate on one sample.")
    parser.add_argument("consolidated_json", type=Path, help="The sample's consolidated/fungi_bgc_consolidated.json")
    parser.add_argument("--output", type=Path, required=True, help="Output report path (bgc_annotate/bgc_annotate.json)")
    parser.add_argument(
        "--annotators",
        default="",
        help="Comma-separated annotators (tools.bgc_annotate; default: none, the report then says no annotator ran)",
    )
    parser.add_argument(
        "--strategy",
        default="ensemble",
        choices=StrategyFactory.list_annotate_strategies(),
        help="BGC Annotate strategy (bgc_annotate.strategy)",
    )
    parser.add_argument(
        "--eggnog-sensitive",
        action="store_true",
        help="eggNOG-mapper's opt-in sensitive search (bgc_annotate.eggnog_mapper.sensitive; funsuite bgc-annotate --eggnog-sensitive)",
    )
    parser.add_argument(
        "--no-deeptmhmm2",
        action="store_true",
        help="Leave DeepTMHMM2 out of the InterProScan run (bgc_annotate.deeptmhmm2.enabled: false; funsuite bgc-annotate --no-deeptmhmm2)",
    )
    parser.add_argument(
        "--host-context",
        default="unknown",
        choices=("unknown", "plant", "animal", "both"),
        help="The sample's host (bgc_annotate.host_context; funsuite bgc-annotate --host-context)",
    )
    parser.add_argument(
        "--holdout",
        default="none",
        choices=("none", "species", "genus"),
        help="Hold-out mode of the reference databases (bgc_annotate.holdout; funsuite bgc-annotate --holdout)",
    )
    parser.add_argument(
        "--exclude-reference-taxon",
        dest="exclude_reference_taxon",
        action="append",
        type=int,
        default=[],
        help="An NCBI taxid whose references are left out, repeatable (bgc_annotate.exclude_reference_taxon; funsuite bgc-annotate --exclude-reference-taxon)",
    )
    parser.add_argument(
        "--reference-search-depth",
        dest="reference_search_depth",
        default="25",
        metavar="N|all",
        help="Targets DIAMOND keeps per query and database for a hold-out (bgc_annotate.reference_search_depth; funsuite bgc-annotate --reference-search-depth): 25, a larger number or all",
    )
    parser.add_argument(
        "--structure-search-scope",
        default="all",
        choices=("all", "dark"),
        help="Scope of the opt-in structure search (bgc_annotate.structure_search.scope; funsuite bgc-annotate --structure-search-scope)",
    )
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    parser.add_argument("--threads", type=int, default=None, help="CPUs (funsuite bgc-annotate --cpus; default: every available CPU)")
    parser.add_argument(
        "--timeout-min",
        type=float,
        default=None,
        help="Stop BGC Annotate past this many minutes (timeouts.bgc_annotate; default: funsuite bgc-annotate's own)",
    )
    args = parser.parse_args()
    run_bgc_annotate_job(
        consolidated_json=args.consolidated_json,
        output_json=args.output,
        annotators=[name for name in args.annotators.split(",") if name.strip()],
        strategy=args.strategy,
        timeout_min=args.timeout_min,
        log_file=args.log,
        threads=args.threads,
        eggnog_sensitive=args.eggnog_sensitive,
        deeptmhmm2=not args.no_deeptmhmm2,
        host_context=args.host_context,
        holdout=args.holdout,
        exclude_reference_taxon=args.exclude_reference_taxon,
        reference_search_depth=0 if str(args.reference_search_depth).strip().lower() == "all" else int(args.reference_search_depth),
        structure_search_scope=args.structure_search_scope,
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
