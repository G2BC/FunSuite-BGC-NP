"""Adapter for f-BGM deep learning fungal BGC mining tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, config_options, sample_root_of


class FbgmAdapter(ToolAdapter):
    """Adapter wrapping f-BGM CLI invocation.

    The rule's ``threads`` become ``--cpus``, which f-BGM uses for HMMER and AUGUSTUS.
    ``pred_score_top_ratio``, ``pred_score_threshold`` and ``n_submodel`` are passed only when
    set; otherwise ``funsuite fbgm`` applies its defaults (``TOOL_DEFAULTS``, T62).
    """

    name: str = "fbgm"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        script_path = cfg.get("fbgm_script", "")

        cmd = [
            "funsuite",
            "fbgm",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
            *config_options(
                cfg,
                {
                    "pred_score_top_ratio": "--pred-score-top-ratio",
                    "pred_score_threshold": "--pred-score-threshold",
                    "n_submodel": "--n-submodel",
                },
            ),
            *self.cpus_options(threads),
        ]

        if script_path:
            cmd.extend(["--fbgm-script", str(script_path)])

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir

