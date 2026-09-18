"""Adapter for ICSBGC isocyanide synthase BGC mining tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class IcsBgcAdapter(ToolAdapter):
    """Adapter wrapping ICSBGC CLI invocation."""

    name: str = "icsbgc"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 2,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        evalue = cfg.get("evalue", 1e-4)

        cmd = [
            "funsuite",
            "icsbgc",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--evalue",
            str(evalue),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir

