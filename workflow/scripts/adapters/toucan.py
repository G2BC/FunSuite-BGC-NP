"""Adapter for the FunSuite Pfam-window BGC classifier (``funsuite toucan``; heuristic ``funsuite-pfamwin``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class ToucanAdapter(ToolAdapter):
    """Shells out to ``funsuite toucan`` (legacy identifier of the Pfam-window classifier, see docs/remediation/tasks/T69)."""

    name: str = "toucan"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 4,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        classifier = cfg.get("classifier", "randomforest")
        threshold = cfg.get("threshold", 0.50)
        window_len = cfg.get("window_length", 7000)
        overlap = cfg.get("overlap", 0.50)
        successive = cfg.get("successive", 1)
        min_genes = cfg.get("min_genes", 2)

        cmd = [
            "funsuite",
            "toucan",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--classifier",
            str(classifier),
            "--threshold",
            str(threshold),
            "--window-length",
            str(window_len),
            "--overlap",
            str(overlap),
            "--successive",
            str(successive),
            "--min-genes",
            str(min_genes),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir

