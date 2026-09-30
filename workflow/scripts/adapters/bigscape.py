"""Adapter for BiG-SCAPE 2 BGC clustering tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, config_options


class BigScapeAdapter(ToolAdapter):
    """Adapter wrapping BiG-SCAPE 2 clustering invocation.

    Config keys ``cutoff`` (``--cutoff``) and ``classify`` (``--classify``) are passed only
    when set; otherwise ``funsuite bigscape`` applies its defaults (``TOOL_DEFAULTS``, T62).
    """

    name: str = "bigscape"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}

        cmd = [
            "funsuite",
            "bigscape",
            str(input_path),
            "--output-dir",
            str(output_dir),
            *self.cpus_options(threads),
            *config_options(cfg, {"cutoff": "--cutoff", "classify": "--classify"}),
        ]

        cmd += self.timeout_options()
        self._execute_command(cmd, log_file=log_file)
        return output_dir

