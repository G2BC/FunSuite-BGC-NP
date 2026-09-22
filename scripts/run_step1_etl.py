#!/usr/bin/env python3
"""Standalone reproducible ETL script for Step 1 BGC Consensus Consolidation.

Executes the FunSuite sweeping-window consensus merger across multi-tool outputs
(antiSMASH, f-BGM, Starfish, CoreFinder, funsuite-pfamwin, FunBGCeX, CASSIS, SMIPS, ICSBGC)
and generates standardized JSON, GenBank, TSV, and GFF3 outputs for FungiBGC-View.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from funsuite_bgc_np.consolidation import consolidate_sample


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Step 1 BGC Consensus Consolidation ETL."
    )
    parser.add_argument(
        "sample_dir",
        type=Path,
        help="Path to sample results directory containing tool subdirectories",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Target directory for consolidated outputs (default: <sample_dir>/consolidated)",
    )
    parser.add_argument(
        "--assembly",
        type=Path,
        default=None,
        help="Path to reference genome assembly (FASTA or GenBank)",
    )
    parser.add_argument(
        "--gff",
        type=Path,
        default=None,
        help="Optional GFF3 annotation file for gene coordinate resolution",
    )
    parser.add_argument(
        "--min-overlap-bp",
        type=int,
        default=1,
        help="Minimum base-pair overlap for consensus interval window merging (default: 1)",
    )
    parser.add_argument(
        "--starship-cutoff",
        type=int,
        default=50000,
        help="Maximum distance (bp) to link flanking Starship mobile elements (default: 50000)",
    )
    parser.add_argument(
        "--skip-bigscape",
        action="store_true",
        help="Skip post-consolidation BiG-SCAPE 2 GCF clustering",
    )
    parser.add_argument(
        "--skip-corefinder",
        action="store_true",
        help="Skip post-consolidation CoreFinder gene role re-annotation",
    )
    parser.add_argument(
        "--skip-mibig-blast",
        action="store_true",
        help="Skip local MIBiG BLAST+ homology search",
    )

    args = parser.parse_args()

    if not args.sample_dir.is_dir():
        print(f"Error: Sample directory not found: {args.sample_dir}", file=sys.stderr)
        return 1

    print(f"Starting BGC Consensus Consolidation for: {args.sample_dir}")
    report = consolidate_sample(
        sample_dir=args.sample_dir,
        output_dir=args.output_dir,
        assembly_path=args.assembly,
        gff_path=args.gff,
        min_overlap_bp=args.min_overlap_bp,
        starship_distance_cutoff=args.starship_cutoff,
        skip_bigscape=args.skip_bigscape,
        skip_corefinder=args.skip_corefinder,
        skip_mibig_blast=args.skip_mibig_blast,
    )

    print(f"✓ Successfully consolidated {report.total_consolidated_bgcs} BGCs.")
    print(f"  Tiers: {dict(report.tier_summary)}")
    print(f"  Classes: {dict(report.class_summary)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

