"""Adapters for CASSIS and SMIPS secondary metabolite boundary & promoter prediction tools."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class CassisAdapter(ToolAdapter):
    """Adapter wrapping CASSIS prediction invocation."""

    name: str = "cassis"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 2,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        gap_length = cfg.get("gap_length", 2)
        max_freq = cfg.get("max_frequency", 0.01)
        evalue = cfg.get("evalue", 1e-4)

        cmd = [
            "funsuite",
            "cassis",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--gap-length",
            str(gap_length),
            "--max-frequency",
            str(max_freq),
            "--evalue",
            str(evalue),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir


class SmipsAdapter(ToolAdapter):
    """Adapter wrapping SMIPS motif prediction invocation."""

    name: str = "smips"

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
            "smips",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--evalue",
            str(evalue),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir

