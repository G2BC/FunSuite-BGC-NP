"""Genome mining utilities and antiSMASH orchestration."""

from __future__ import annotations

from pathlib import Path


def discover_bgcs(genomes: list[str] | list[Path], output_dir: str | Path = "results/antismash") -> list[Path]:
    """Run BGC discovery over a collection of fungal genome FASTAs.

    This is a lightweight project scaffold. The method creates output directories and
    returns the expected result paths.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    discovered: list[Path] = []
    for genome in genomes:
        genome_path = Path(genome)
        if not genome_path.exists():
            raise FileNotFoundError(f"Genome file not found: {genome_path}")
        result_dir = output_path / genome_path.stem
        result_dir.mkdir(parents=True, exist_ok=True)
        discovered.append(result_dir)

    return discovered
