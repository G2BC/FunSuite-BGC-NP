"""Adapter for antiSMASH genome mining tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, config_options, sample_root_of


class AntiSmashAdapter(ToolAdapter):
    """Adapter wrapping antiSMASH CLI invocation.

    ``annotation_profile`` is passed only when set; otherwise ``funsuite antismash`` applies
    its default (``TOOL_DEFAULTS``, T62).
    """

    name: str = "antismash"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        extra_args = cfg.get("extra_args", "")

        cmd = [
            "funsuite",
            "antismash",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
            *self.cpus_options(threads),
            *config_options(cfg, {"annotation_profile": "--annotation-profile"}),
        ]

        if extra_args:
            if isinstance(extra_args, list):
                cmd.extend(extra_args)
            else:
                cmd.extend(extra_args.strip().split())

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir

