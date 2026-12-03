"""BGC Mining consensus consolidation runner using StrategyFactory.

Runs the BGC Mining strategy named by ``consolidation.strategy`` in ``config/config.yaml``
(``consensus``, the only one registered) and writes the authoritative
``fungi_bgc_consolidated.json`` artifact. Supports both Snakemake rule execution and standalone
CLI invocation (``--strategy``), which go through the same ``StrategyFactory`` path, so a rule
run can be reproduced from the command line. The strategy runs ``funsuite consolidate`` (this
script never imports the package), so the rule's log and the ``timeouts.consolidation`` limit
apply to it as they do to Chemical Structure, Chemical Classification and Bioactivity & Properties.

The thresholds come from the rule's params (the `consolidation:`, `bigscape:` and
`mibig_blast:` config values) or the CLI flags. A value that is not set (``None``) is not
forwarded: ``funsuite consolidate`` then applies the default of
``funsuite_bgc_np.defaults.TOOL_DEFAULTS``, the table its own flags read (T62).

The rule's ``threads`` become the cores of the BiG-SCAPE run, the DIAMOND threads of the MIBiG
search and the thread pools of CoreFinder made inside consolidation (``funsuite consolidate
--cpus``); ``--threads`` left out is every available CPU. ``timeouts.consolidation`` bounds every external program the consolidation
runs (``funsuite consolidate --timeout-min``, T88).

The rule reads the directories it declares (``--only``, T146): ``main_snakemake`` passes the names
of its ``input:`` directories below ``results/<sample>/`` (the active mining tools plus the
annotation tools' outputs, ``get_sample_mining_dirs``) to ``funsuite consolidate --only``, so the
predictions of a tool that is no longer in ``tools.bgc_mining`` but whose directory an earlier run left
under the sample are not read as current results. The annotation tools' directories
(``corefinder/``, ``mibig_blast/``, ``bigscape/``) hold no candidate BGC and are skipped by the
command whether named or not. The standalone ``--only`` is the same option; without it every tool
directory of the sample is read, as ``funsuite consolidate <dir>`` does by hand.

The KnownClusterBlast database of that search is the rule's ``mibig_db_dir`` param
(``mibig_blast.database_dir``, ``--mibig-dir``), passed explicitly rather than only through the
``FUNSUITE_MIBIG_DIR`` the onstart block exports (T98). Consolidation writes its MIBiG summary
under ``consolidated/``; it only reads ``results/<sample>/mibig_blast/``, the ``mibig_blast``
rule's output, and reuses that summary when it records the same search. Its BiG-SCAPE run goes
to ``consolidated/bigscape/`` (staging in ``consolidated/predicted_bgcs/``), never into
``results/<sample>/bigscape/``, the ``bigscape_clustering`` rule's output (T105).
"""

import argparse
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import declared_subdirectories, rule_threads, rule_timeout_min
from factory import StrategyFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_consolidation")


def run_consolidation_job(
    sample_dir: Path,
    output_dir: Path | None = None,
    assembly: Path | None = None,
    gff: Path | None = None,
    strategy: str = "consensus",
    min_overlap_bp: int | None = None,
    min_overlap_fraction: float | None = None,
    captain_max_distance_bp: int | None = None,
    skip_bigscape: bool = False,
    skip_corefinder: bool = False,
    skip_mibig_blast: bool = False,
    every_gene: bool = False,
    sample_metadata: dict[str, str] | None = None,
    bigscape_cutoff: float | None = None,
    bigscape_classify: str | None = None,
    mibig_evalue: float | None = None,
    mibig_db_dir: Path | None = None,
    threads: int | None = None,
    timeout_min: float | None = None,
    log_file: Path | None = None,
    only: list[str] | None = None,
    from_gene_prediction: bool = False,
    sample_input: Path | None = None,
    asked_tools: list[str] | None = None,
) -> Path:
    """Run the configured BGC Mining strategy on one sample and return the output JSON path.

    ``strategy`` is the ``consolidation.strategy`` name resolved by ``StrategyFactory``; an
    unknown one raises ``ValueError`` naming the key and the valid choices. Every option left
    ``None`` is not forwarded, so ``funsuite consolidate`` applies its own default (T62).

    ``captain_max_distance_bp`` is the `consolidation.captain_max_distance_bp` config value (T192):
    the farthest a starfish candidate captain may lie from a BGC to be its nearest captain.

    ``every_gene`` is the `consolidation.every_gene` config value (``funsuite consolidate --every-gene``): the report records every gene of a genome input, so that
    BGC Annotate annotates all of them. It is forwarded only when true, so a run without it has the command line it always had.

    ``bigscape_cutoff`` / ``bigscape_classify`` set the BiG-SCAPE run and ``mibig_evalue`` /
    ``mibig_db_dir`` the MIBiG DIAMOND search made inside consolidation: the `bigscape:` and
    `mibig_blast:` config values, as for the `bigscape_clustering` and `mibig_blast` rules.
    ``mibig_db_dir`` ``None`` keeps the database lookup of ``funsuite mibig-blast``
    (``FUNSUITE_MIBIG_DIR``, else the antiSMASH databases ``funsuite setup`` downloaded).

    ``threads`` is the BiG-SCAPE cores, DIAMOND threads and CoreFinder threads (``None``: every
    available CPU); ``timeout_min`` bounds every
    external program the consolidation runs (``None``: the command's own limit).

    ``sample_metadata`` holds the sample sheet's optional ``organism`` / ``strain`` /
    ``taxonomy`` / ``tax_id`` columns (or the matching CLI flags); it overrides the GenBank
    ORGANISM/source fields in the consolidated report.

    ``only`` is the list of directory names below ``sample_dir`` to read the tool predictions
    from (``funsuite consolidate --only``, T146); ``None`` or empty reads every tool directory.

    ``from_gene_prediction`` (``gene_prediction.enabled``, T552) makes Gene Prediction's annotated GenBank the assembly
    (``funsuite consolidate --from-gene-prediction``: named, never found, and refused when it is not the file Gene Prediction
    wrote); ``sample_input`` is the sample's own input Gene Prediction read (``--sample-input``), whose sha256 must equal the one
    Gene Prediction's report recorded.

    ``asked_tools`` (T627) are the BGC Mining tools the run asked for, as tokens (``tools.bgc_mining`` of the config, starfish left out when
    Gene Prediction ran it): ``funsuite consolidate --asked-tools``, so the step status reads the same tokens as with the CLI and the
    web job. ``None`` or empty names none.
    """
    mining = StrategyFactory.get_mining_strategy(strategy)
    target_output_dir = output_dir or (sample_dir / "consolidated")
    options = {
        "min_overlap_bp": min_overlap_bp,
        "min_overlap_fraction": min_overlap_fraction,
        "captain_max_distance_bp": captain_max_distance_bp,
        "skip_bigscape": skip_bigscape,
        "skip_corefinder": skip_corefinder,
        "skip_mibig_blast": skip_mibig_blast,
        "every_gene": every_gene,
        "bigscape_cutoff": bigscape_cutoff,
        "bigscape_classify": bigscape_classify,
        "mibig_evalue": mibig_evalue,
        "mibig_db_dir": mibig_db_dir,
        "timeout_min": timeout_min,
        "only": only or None,
        "asked_tools": asked_tools or None,
        "from_gene_prediction": True if from_gene_prediction else None,
        "sample_input": str(sample_input) if sample_input is not None else None,
    }
    logger.info(f"Consolidating sample results from {sample_dir} with strategy: {mining.name}")
    output_json = mining.mine(
        sample_dir=sample_dir,
        output_dir=target_output_dir,
        assembly=assembly,
        gff=gff,
        sample_metadata=sample_metadata or None,
        config={key: value for key, value in options.items() if value is not None},
        threads=threads,
        log_file=log_file,
    )
    logger.info(f"✓ Consolidated {sample_dir.name}: {output_json}")
    return output_json


def _named_inputs(smk: object, name: str) -> list[str]:
    """The paths of the rule's named input ``name`` (a list, a single path, or nothing when the rule has none or its input function gave
    an empty list)."""
    value = getattr(getattr(smk, "input", None), name, None)
    if not value:
        return []
    return [str(item) for item in value] if isinstance(value, (list, tuple)) else [str(value)]


def main_snakemake(smk: object) -> None:
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    sample_dir = Path("results") / sample if sample else Path(smk.input[0])
    # Gene Prediction's report and the sample's own input are declared inputs only when gene_prediction.enabled is true (T552, common.smk): they
    # are not tool directories, so they are never part of `--only`, and their presence is what asks for `--from-gene-prediction`.
    step0_report = _named_inputs(smk, "gene_prediction")
    step0_inputs = _named_inputs(smk, "sample_input")
    # Only what the rule declares is read, not every directory an earlier run left under the sample
    tool_directories = [path for path in smk.input if str(path) not in {*step0_report, *step0_inputs}]
    only = declared_subdirectories(sample_dir, tool_directories) if sample else None
    output_file = Path(smk.output[0])
    output_dir = output_file.parent
    log_file = Path(smk.log[0]) if getattr(smk, "log", None) else None
    params = getattr(smk, "params", {})

    def _get_param(key: str, default: any) -> any:
        if isinstance(params, dict):
            return params.get(key, default)
        return getattr(params, key, default)

    # A threshold the config does not set arrives as None and is left out, so the
    # default of `funsuite consolidate` applies.
    thresholds = {
        name: cast(value)
        for name, cast in (
            ("min_overlap_bp", int),
            ("min_overlap_fraction", float),
            ("captain_max_distance_bp", int),
            ("bigscape_cutoff", float),
            ("bigscape_classify", str),
            ("mibig_evalue", float),
        )
        if (value := _get_param(name, None)) is not None
    }
    skip_bigscape = bool(_get_param("skip_bigscape", False))
    skip_corefinder = bool(_get_param("skip_corefinder", False))
    skip_mibig_blast = bool(_get_param("skip_mibig_blast", False))
    # an opt-in switch as common.smk reads it (`_opt_in_enabled`): true, or the string "1", "true", "yes" or "on" that `snakemake --config` may hand over
    every_gene_value = _get_param("every_gene", False)
    every_gene = every_gene_value is True or (isinstance(every_gene_value, str) and every_gene_value.strip().lower() in ("1", "true", "yes", "on"))
    sample_metadata = dict(_get_param("sample_metadata", None) or {})
    # `consolidation.strategy`; common.smk refused an unknown name when the workflow was parsed.
    strategy = _get_param("strategy", "consensus")
    # `mibig_blast.database_dir`; empty keeps the setup default, as for the mibig_blast rule (T98).
    mibig_db_dir = _get_param("mibig_db_dir", None)
    # the mining tools `tools.bgc_mining` names (common.smk `ASKED_MINING_TOOLS`), as tokens
    asked_tools = list(_get_param("asked_tools", None) or [])

    run_consolidation_job(
        sample_dir=sample_dir,
        output_dir=output_dir,
        strategy=strategy,
        skip_bigscape=skip_bigscape,
        skip_corefinder=skip_corefinder,
        skip_mibig_blast=skip_mibig_blast,
        every_gene=every_gene,
        sample_metadata=sample_metadata,
        mibig_db_dir=Path(str(mibig_db_dir)).expanduser().resolve() if mibig_db_dir else None,
        threads=rule_threads(smk),
        # `timeouts.consolidation` when the config sets it, else None (the command's own
        # default, T88); read from the config, not a param, so a new limit never reruns a
        # finished job.
        timeout_min=rule_timeout_min(smk, "consolidation"),
        log_file=log_file,
        only=only,
        asked_tools=asked_tools,
        from_gene_prediction=bool(step0_report),
        sample_input=Path(step0_inputs[0]) if step0_inputs else None,
        **thresholds,
    )


def main_cli() -> int:
    parser = argparse.ArgumentParser(description="Run the BGC Mining consensus consolidation.")
    parser.add_argument("sample_dir", type=Path, help="Path to sample results directory")
    parser.add_argument("--output-dir", type=Path, default=None, help="Target directory")
    parser.add_argument("--assembly", type=Path, default=None, help="Genome assembly file")
    parser.add_argument("--gff", type=Path, default=None, help="GFF3 annotation file")
    parser.add_argument(
        "--strategy",
        default="consensus",
        choices=StrategyFactory.list_mining_strategies(),
        help="BGC Mining strategy (consolidation.strategy in config/config.yaml)",
    )
    # Every option below is passed only when given; `funsuite consolidate` supplies the default.
    parser.add_argument("--min-overlap-bp", type=int, default=None, help="Min overlap bp")
    parser.add_argument("--min-overlap-fraction", type=float, default=None, help="Min overlap frac")
    parser.add_argument(
        "--captain-max-distance-bp",
        type=int,
        default=None,
        help="Farthest a starfish candidate captain may lie from a BGC, in bp (funsuite consolidate "
        "--captain-max-distance-bp)",
    )
    parser.add_argument("--bigscape-cutoff", type=float, default=None, help="BiG-SCAPE --gcf-cutoffs")
    parser.add_argument(
        "--bigscape-classify",
        choices=["category", "class", "legacy"],
        default=None,
        help="BiG-SCAPE --classify",
    )
    parser.add_argument("--mibig-evalue", type=float, default=None, help="MIBiG DIAMOND E-value")
    parser.add_argument(
        "--mibig-dir",
        type=Path,
        default=None,
        help="KnownClusterBlast database of the MIBiG search (funsuite consolidate --mibig-dir)",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=None,
        help="BiG-SCAPE cores, DIAMOND threads and CoreFinder threads (default: every available CPU)",
    )
    parser.add_argument(
        "--timeout-min",
        type=float,
        default=None,
        help="Minutes the external programs of the consolidation may run (timeouts.consolidation; "
        "default: funsuite consolidate's own)",
    )
    parser.add_argument("--skip-bigscape", action="store_true", help="Skip BiG-SCAPE")
    parser.add_argument("--skip-corefinder", action="store_true", help="Skip CoreFinder")
    parser.add_argument("--skip-mibig-blast", action="store_true", help="Skip MIBiG BLAST")
    parser.add_argument(
        "--every-gene",
        action="store_true",
        help="Record every gene of a genome input that no BGC lists, so that BGC Annotate annotates every gene (funsuite consolidate --every-gene; consolidation.every_gene)",
    )
    parser.add_argument(
        "--only",
        default=None,
        help="Comma-separated directories of the sample to read the predictions from "
        "(funsuite consolidate --only; default: every tool directory of the sample)",
    )
    parser.add_argument("--organism", default=None, help="Scientific organism name")
    parser.add_argument("--strain", default=None, help="Strain or isolate code")
    parser.add_argument("--taxonomy", default=None, help="Semicolon-separated lineage")
    parser.add_argument("--tax-id", dest="tax_id", default=None, help="NCBI Taxonomy ID")
    parser.add_argument("--log", type=Path, default=None, help="Log file")

    args = parser.parse_args()
    if not args.sample_dir.is_dir():
        logger.error(f"Sample directory not found: {args.sample_dir}")
        return 1

    run_consolidation_job(
        sample_dir=args.sample_dir,
        output_dir=args.output_dir,
        assembly=args.assembly,
        gff=args.gff,
        strategy=args.strategy,
        min_overlap_bp=args.min_overlap_bp,
        min_overlap_fraction=args.min_overlap_fraction,
        captain_max_distance_bp=args.captain_max_distance_bp,
        skip_bigscape=args.skip_bigscape,
        skip_corefinder=args.skip_corefinder,
        skip_mibig_blast=args.skip_mibig_blast,
        every_gene=args.every_gene,
        bigscape_cutoff=args.bigscape_cutoff,
        bigscape_classify=args.bigscape_classify,
        mibig_evalue=args.mibig_evalue,
        mibig_db_dir=args.mibig_dir.expanduser().resolve() if args.mibig_dir else None,
        threads=args.threads,
        timeout_min=args.timeout_min,
        log_file=args.log,
        only=None if args.only is None else [name.strip() for name in args.only.split(",") if name.strip()],
        sample_metadata={
            key: value
            for key, value in (
                ("organism", args.organism),
                ("strain", args.strain),
                ("taxonomy", args.taxonomy),
                ("tax_id", args.tax_id),
            )
            if value
        },
    )
    return 0


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    sys.exit(main_cli())
