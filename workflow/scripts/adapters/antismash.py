"""Adapter for antiSMASH genome mining tool."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from .base import ToolAdapter


class AntiSmashAdapter(ToolAdapter):
    """Adapter wrapping antiSMASH CLI invocation."""

    name: str = "antismash"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 1,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        profile = cfg.get("annotation_profile", "comprehensive")
        extra_args = cfg.get("extra_args", "")

        cmd = [
            "funsuite",
            "antismash",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--cpus",
            str(threads),
            "--annotation-profile",
            str(profile),
        ]

        if extra_args:
            if isinstance(extra_args, list):
                cmd.extend(extra_args)
            else:
                cmd.extend(extra_args.strip().split())

        self._execute_command(cmd, log_file=log_file)
        return output_dir

