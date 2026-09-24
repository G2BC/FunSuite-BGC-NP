"""Adapter for f-BGM deep learning fungal BGC mining tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class FbgmAdapter(ToolAdapter):
    """Adapter wrapping f-BGM CLI invocation.

    The rule's ``threads`` become ``--cpus``, which f-BGM uses for HMMER and AUGUSTUS.
    """

    name: str = "fbgm"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 4,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        top_ratio = cfg.get("pred_score_top_ratio", 0.01)
        n_submodel = cfg.get("n_submodel", 16)
        script_path = cfg.get("fbgm_script", "")

        cmd = [
            "funsuite",
            "fbgm",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--pred-score-top-ratio",
            str(top_ratio),
            "--n-submodel",
            str(n_submodel),
            "--cpus",
            str(threads),
        ]

        if script_path:
            cmd.extend(["--fbgm-script", str(script_path)])

        self._execute_command(cmd, log_file=log_file)
        return output_dir

