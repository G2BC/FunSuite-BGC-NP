"""Adapter for MIBiG BLAST+ homology search tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class MibigBlastAdapter(ToolAdapter):
    """Adapter wrapping MIBiG BLAST+ CLI invocation."""

    name: str = "mibig_blast"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 4,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        evalue = cfg.get("evalue", 1e-5)

        cmd = [
            "funsuite",
            "mibig-blast",
            str(input_path),
            "--output-dir",
            str(output_dir),
            "--cpus",
            str(threads),
            "--evalue",
            str(evalue),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir

