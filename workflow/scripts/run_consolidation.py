"""Step 1 BGC Consensus Consolidation runner.

Executes the FunSuite consensus sweep and consolidation across multi-tool mining
results, generating the authoritative fungi_bgc_consolidated.json artifact.
Supports both Snakemake rule execution and standalone CLI invocation.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from funsuite_bgc_np.consolidation import consolidate_sample

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_consolidation")


def run_consolidation_job(
    sample_dir: Path,
    output_dir: Path | None = None,
    assembly: Path | None = None,
    gff: Path | None = None,
    min_overlap_bp: int = 1,
    min_overlap_fraction: float = 0.0,
    starship_cutoff: int = 50000,
    skip_bigscape: bool = False,
    skip_corefinder: bool = False,
    skip_mibig_blast: bool = False,
    sample_metadata: dict[str, str] | None = None,
) -> Path:
    """Execute the FunSuite consensus consolidation and return the output JSON path.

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
        starship_distance_cutoff=starship_cutoff,
        skip_bigscape=skip_bigscape,
        skip_corefinder=skip_corefinder,
        skip_mibig_blast=skip_mibig_blast,
        sample_metadata=sample_metadata or None,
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

    min_overlap_bp = int(_get_param("min_overlap_bp", 1))
    min_overlap_fraction = float(_get_param("min_overlap_fraction", 0.0))
    starship_cutoff = int(_get_param("starship_cutoff", 50000))
    skip_bigscape = bool(_get_param("skip_bigscape", False))
    skip_corefinder = bool(_get_param("skip_corefinder", False))
    skip_mibig_blast = bool(_get_param("skip_mibig_blast", False))
    sample_metadata = dict(_get_param("sample_metadata", None) or {})

    run_consolidation_job(
        sample_dir=sample_dir,
        output_dir=output_dir,
        min_overlap_bp=min_overlap_bp,
        min_overlap_fraction=min_overlap_fraction,
        starship_cutoff=starship_cutoff,
        skip_bigscape=skip_bigscape,
        skip_corefinder=skip_corefinder,
        skip_mibig_blast=skip_mibig_blast,
        sample_metadata=sample_metadata,
    )


def main_cli() -> int:
    parser = argparse.ArgumentParser(description="Run Step 1 BGC Consensus Consolidation ETL.")
    parser.add_argument("sample_dir", type=Path, help="Path to sample results directory")
    parser.add_argument("--output-dir", type=Path, default=None, help="Target directory")
    parser.add_argument("--assembly", type=Path, default=None, help="Genome assembly file")
    parser.add_argument("--gff", type=Path, default=None, help="GFF3 annotation file")
    parser.add_argument("--min-overlap-bp", type=int, default=1, help="Min overlap bp")
    parser.add_argument("--min-overlap-fraction", type=float, default=0.0, help="Min overlap frac")
    parser.add_argument("--starship-cutoff", type=int, default=50000, help="Starship cutoff")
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
        starship_cutoff=args.starship_cutoff,
        skip_bigscape=args.skip_bigscape,
        skip_corefinder=args.skip_corefinder,
        skip_mibig_blast=args.skip_mibig_blast,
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
