"""Adapter for FunBGCeX fungal BGC exploration tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, config_options, sample_root_of


class FunBgcExAdapter(ToolAdapter):
    """Adapter wrapping FunBGCeX CLI invocation.

    ``threads`` is only the rule's reservation: ``funsuite funbgcex`` stages one GenBank file
    and always runs upstream with ``-w 1`` (T74), so no worker count is forwarded.
    ``mode`` and the numeric thresholds (``gap``, ``bgc_gap``, ``min_length``, ``num_checked``,
    ``min_identity``, ``additional_genes``) are passed only when set; otherwise
    ``funsuite funbgcex`` applies its defaults (``TOOL_DEFAULTS``, upstream's own; T62).
    """

    name: str = "funbgcex"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        script_path = cfg.get("funbgcex_script", "")

        cmd = [
            "funsuite",
            "funbgcex",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
            *config_options(
                cfg,
                {
                    "mode": "--mode",
                    "gap": "--gap",
                    "bgc_gap": "--bgc-gap",
                    "min_length": "--min-length",
                    "num_checked": "--num-checked",
                    "min_identity": "--min-identity",
                    "additional_genes": "--additional-genes",
                },
            ),
        ]

        if script_path:
            cmd.extend(["--funbgcex-script", str(script_path)])

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir

