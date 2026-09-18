"""Adapter for Starfish fungal mobilome & mobile genetic element tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class StarfishAdapter(ToolAdapter):
    """Adapter wrapping Starfish mobile element prediction invocation."""

    name: str = "starfish"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 4,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        evalue = cfg.get("evalue", 1e-4)
        window_size = cfg.get("window_size", 100000)
        min_dr = cfg.get("min_dr", 4)
        max_dr = cfg.get("max_dr", 40)

        cmd = [
            "funsuite",
            "starfish",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--evalue",
            str(evalue),
            "--window-size",
            str(window_size),
            "--min-dr",
            str(min_dr),
            "--max-dr",
            str(max_dr),
            "--cpus",
            str(threads),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir

