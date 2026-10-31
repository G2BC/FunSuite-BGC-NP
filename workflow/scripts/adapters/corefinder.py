"""Adapter for CoreFinder fungal core gene annotation tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, sample_root_of


class CoreFinderAdapter(ToolAdapter):
    """Adapter wrapping CoreFinder CLI invocation."""

    name: str = "corefinder"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        script_path = cfg.get("corefinder_script", "")
        model_dir = cfg.get("model_dir", "")

        cmd = [
            "funsuite",
            "corefinder",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
        ]

        if script_path:
            cmd.extend(["--corefinder-script", str(script_path)])
        if model_dir:
            cmd.extend(["--model-dir", str(model_dir)])

        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir

