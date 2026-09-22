"""Step 1: Annotation & Consolidation helpers for discovered BGC regions.

Note: In FunSuite-BGC-NP, annotation is an integral part of
Step 1 - BGC Mining (Identification and Annotation) performed by the
Consolidation Engine (FunSuite consensus sweep, MIBiG homology, BiG-SCAPE GCFs,
and post-consolidation CoreFinder token classification).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .consolidation import consolidate_sample


def annotate_bgc(
    input_dir: str | Path,
    output_dir: str | Path | None = None,
    assembly_path: str | Path | None = None,
    fasta_path: str | Path | None = None,
    gff_path: str | Path | None = None,
    reporter: Any | None = None,
    log_file: Path | None = None,
) -> Path:
    """Step 1: Consolidate and annotate multi-tool BGC mining predictions."""
    source_dir = Path(input_dir).expanduser().resolve()
    target_dir = Path(output_dir).expanduser().resolve() if output_dir else source_dir / "consolidated"

    consolidate_sample(
        sample_dir=source_dir,
        output_dir=target_dir,
        assembly_path=assembly_path,
        fasta_path=fasta_path,
        gff_path=gff_path,
        reporter=reporter,
        log_file=log_file,
    )
    return target_dir
