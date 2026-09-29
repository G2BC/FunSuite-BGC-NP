"""Step 1 BGC Consensus Consolidation runner.

Executes the FunSuite consensus sweep and consolidation across multi-tool mining
results, generating the authoritative fungi_bgc_consolidated.json artifact.
Supports both Snakemake rule execution and standalone CLI invocation.

The thresholds come from the rule's params (the `consolidation:`, `bigscape:` and
`mibig_blast:` config values) or the CLI flags; a value that is not set (``None``) takes the
default of ``funsuite_bgc_np.defaults.TOOL_DEFAULTS``, the table `funsuite consolidate` reads
too (T62).

The rule's ``threads`` become the cores of the BiG-SCAPE run and the DIAMOND threads of the
MIBiG search made inside consolidation (``funsuite consolidate --cpus``); CoreFinder has no
CPU-count option. ``timeouts.consolidation`` bounds every external program the consolidation
runs (``funsuite consolidate --timeout-min``, T88).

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

from funsuite_bgc_np.consolidation import consolidate_sample
from funsuite_bgc_np.defaults import TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_consolidation")


def run_consolidation_job(
    sample_dir: Path,
    output_dir: Path | None = None,
    assembly: Path | None = None,
    gff: Path | None = None,
    min_overlap_bp: int = TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
    min_overlap_fraction: float = TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
    skip_bigscape: bool = False,
    skip_corefinder: bool = False,
    skip_mibig_blast: bool = False,
    sample_metadata: dict[str, str] | None = None,
    bigscape_cutoff: float = TOOL_DEFAULTS["bigscape"]["cutoff"],
    bigscape_classify: str = TOOL_DEFAULTS["bigscape"]["classify"],
    mibig_evalue: float = TOOL_DEFAULTS["mibig_blast"]["evalue"],
    mibig_db_dir: Path | None = None,
    threads: int = 4,
    timeout_min: float = TOOL_TIMEOUTS_MIN["consolidation"],
) -> Path:
    """Execute the FunSuite consensus consolidation and return the output JSON path.

    ``bigscape_cutoff`` / ``bigscape_classify`` set the BiG-SCAPE run and ``mibig_evalue`` /
    ``mibig_db_dir`` the MIBiG DIAMOND search made inside consolidation: the `bigscape:` and
    `mibig_blast:` config values, as for the `bigscape_clustering` and `mibig_blast` rules.
    ``mibig_db_dir`` ``None`` keeps the database lookup of ``funsuite mibig-blast``
    (``FUNSUITE_MIBIG_DIR``, else the antiSMASH databases ``funsuite setup`` downloaded).

    ``threads`` is the BiG-SCAPE cores and DIAMOND threads; ``timeout_min`` bounds every
    external program the consolidation runs.

    ``sample_metadata`` holds the sample sheet's optional ``organism`` / ``strain`` /
    ``taxonomy`` / ``tax_id`` columns (or the matching CLI flags); it overrides the GenBank
    ORGANISM/source fields in the consolidated report.
    """
    target_output_dir = output_dir or (sample_dir / "consolidated")
    logger.info(f"Consolidating sample results from: {sample_dir}")
    report = consolidate_sample(
        sample_dir=sample_dir,
        output_dir=target_output_dir,
        assembly_path=assembly,
        gff_path=gff,
        min_overlap_bp=min_overlap_bp,
        min_overlap_fraction=min_overlap_fraction,
        skip_bigscape=skip_bigscape,
        skip_corefinder=skip_corefinder,
        skip_mibig_blast=skip_mibig_blast,
        sample_metadata=sample_metadata or None,
        bigscape_cutoff=bigscape_cutoff,
        bigscape_classify=bigscape_classify,
        mibig_evalue=mibig_evalue,
        mibig_db_dir=mibig_db_dir,
        mibig_threads=threads,
        bigscape_cores=threads,
        timeout_min=timeout_min,
    )
    logger.info(
        f"✓ Successfully consolidated {report.total_consolidated_bgcs} BGCs for {sample_dir.name}."
    )
    return target_output_dir / "fungi_bgc_consolidated.json"


def main_snakemake(smk: object) -> None:
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    sample_dir = Path("results") / sample if sample else Path(smk.input[0])
    output_file = Path(smk.output[0])
    output_dir = output_file.parent
    params = getattr(smk, "params", {})

    def _get_param(key: str, default: any) -> any:
        if isinstance(params, dict):
            return params.get(key, default)
        return getattr(params, key, default)

    # A threshold the config does not set arrives as None and is left out, so the
    # job's TOOL_DEFAULTS default applies.
    thresholds = {
        name: cast(value)
        for name, cast in (
            ("min_overlap_bp", int),
            ("min_overlap_fraction", float),
            ("bigscape_cutoff", float),
            ("bigscape_classify", str),
            ("mibig_evalue", float),
        )
        if (value := _get_param(name, None)) is not None
    }
    skip_bigscape = bool(_get_param("skip_bigscape", False))
    skip_corefinder = bool(_get_param("skip_corefinder", False))
    skip_mibig_blast = bool(_get_param("skip_mibig_blast", False))
    sample_metadata = dict(_get_param("sample_metadata", None) or {})
    # `mibig_blast.database_dir`; empty keeps the setup default, as for the mibig_blast rule (T98).
    mibig_db_dir = _get_param("mibig_db_dir", None)
    # `timeouts.consolidation` when the config sets it, else the table default (T88); read from
    # the config, not a param, so a new limit never reruns a finished job.
    configured = ((getattr(smk, "config", None) or {}).get("timeouts") or {}).get("consolidation")
    limit = {} if configured is None else {"timeout_min": float(configured)}

    run_consolidation_job(
        sample_dir=sample_dir,
        output_dir=output_dir,
        skip_bigscape=skip_bigscape,
        skip_corefinder=skip_corefinder,
        skip_mibig_blast=skip_mibig_blast,
        sample_metadata=sample_metadata,
        mibig_db_dir=Path(str(mibig_db_dir)).expanduser().resolve() if mibig_db_dir else None,
        threads=int(getattr(smk, "threads", 1) or 1),
        **limit,
        **thresholds,
    )


def main_cli() -> int:
    parser = argparse.ArgumentParser(description="Run Step 1 BGC Consensus Consolidation ETL.")
    parser.add_argument("sample_dir", type=Path, help="Path to sample results directory")
    parser.add_argument("--output-dir", type=Path, default=None, help="Target directory")
    parser.add_argument("--assembly", type=Path, default=None, help="Genome assembly file")
    parser.add_argument("--gff", type=Path, default=None, help="GFF3 annotation file")
    consolidation, bigscape, mibig = (
        TOOL_DEFAULTS["consolidation"],
        TOOL_DEFAULTS["bigscape"],
        TOOL_DEFAULTS["mibig_blast"],
    )
    parser.add_argument(
        "--min-overlap-bp", type=int, default=consolidation["min_overlap_bp"], help="Min overlap bp"
    )
    parser.add_argument(
        "--min-overlap-fraction",
        type=float,
        default=consolidation["min_overlap_fraction"],
        help="Min overlap frac",
    )
    parser.add_argument(
        "--bigscape-cutoff", type=float, default=bigscape["cutoff"], help="BiG-SCAPE --gcf-cutoffs"
    )
    parser.add_argument(
        "--bigscape-classify",
        choices=["category", "class", "legacy"],
        default=bigscape["classify"],
        help="BiG-SCAPE --classify",
    )
    parser.add_argument(
        "--mibig-evalue", type=float, default=mibig["evalue"], help="MIBiG DIAMOND E-value"
    )
    parser.add_argument(
        "--mibig-dir",
        type=Path,
        default=None,
        help="KnownClusterBlast database of the MIBiG search (funsuite consolidate --mibig-dir)",
    )
    parser.add_argument(
        "--threads", type=int, default=4, help="BiG-SCAPE cores and DIAMOND threads (default: 4)"
    )
    parser.add_argument(
        "--timeout-min",
        type=float,
        default=TOOL_TIMEOUTS_MIN["consolidation"],
        help="Minutes the external programs of the consolidation may run (default: %(default)s)",
    )
    parser.add_argument("--skip-bigscape", action="store_true", help="Skip BiG-SCAPE")
    parser.add_argument("--skip-corefinder", action="store_true", help="Skip CoreFinder")
    parser.add_argument("--skip-mibig-blast", action="store_true", help="Skip MIBiG BLAST")
    parser.add_argument("--organism", default=None, help="Scientific organism name")
    parser.add_argument("--strain", default=None, help="Strain or isolate code")
    parser.add_argument("--taxonomy", default=None, help="Semicolon-separated lineage")
    parser.add_argument("--tax-id", dest="tax_id", default=None, help="NCBI Taxonomy ID")

    args = parser.parse_args()
    if not args.sample_dir.is_dir():
        logger.error(f"Sample directory not found: {args.sample_dir}")
        return 1

    run_consolidation_job(
        sample_dir=args.sample_dir,
        output_dir=args.output_dir,
        assembly=args.assembly,
        gff=args.gff,
        min_overlap_bp=args.min_overlap_bp,
        min_overlap_fraction=args.min_overlap_fraction,
        skip_bigscape=args.skip_bigscape,
        skip_corefinder=args.skip_corefinder,
        skip_mibig_blast=args.skip_mibig_blast,
        bigscape_cutoff=args.bigscape_cutoff,
        bigscape_classify=args.bigscape_classify,
        mibig_evalue=args.mibig_evalue,
        mibig_db_dir=args.mibig_dir.expanduser().resolve() if args.mibig_dir else None,
        threads=args.threads,
        timeout_min=args.timeout_min,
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
