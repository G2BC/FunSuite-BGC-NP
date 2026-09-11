"""Annotation helpers for discovered BGC regions."""

from __future__ import annotations

from pathlib import Path


def annotate_bgc(
    input_dir: str | Path, output_dir: str | Path = "results/annotations"
) -> Path:
    """Create annotation outputs from antiSMASH or region-level data."""
    source_dir = Path(input_dir)
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    if source_dir.exists():
        for item in source_dir.iterdir():
            if item.is_dir():
                (target_dir / item.name).mkdir(parents=True, exist_ok=True)

    return target_dir
