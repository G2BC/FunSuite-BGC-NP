"""Adapter for BiG-SCAPE 2 BGC clustering tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class BigScapeAdapter(ToolAdapter):
    """Adapter wrapping BiG-SCAPE 2 clustering invocation."""

    name: str = "bigscape"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 4,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        cutoff = cfg.get("cutoff", 0.30)
        classify = cfg.get("classify", "category")

        cmd = [
            "funsuite",
            "bigscape",
            str(input_path),
            "--output-dir",
            str(output_dir),
            "--cpus",
            str(threads),
            "--cutoff",
            str(cutoff),
            "--classify",
            str(classify),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir

