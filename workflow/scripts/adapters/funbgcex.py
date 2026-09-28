"""Adapter for FunBGCeX fungal BGC exploration tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class FunBgcExAdapter(ToolAdapter):
    """Adapter wrapping FunBGCeX CLI invocation.

    ``threads`` is only the rule's reservation: ``funsuite funbgcex`` stages one GenBank file
    and always runs upstream with ``-w 1`` (T74), so no worker count is forwarded.
    """

    name: str = "funbgcex"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 2,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        mode = cfg.get("mode", "all")
        script_path = cfg.get("funbgcex_script", "")

        cmd = [
            "funsuite",
            "funbgcex",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "-m",
            str(mode),
        ]

        if script_path:
            cmd.extend(["--funbgcex-script", str(script_path)])

        self._execute_command(cmd, log_file=log_file)
        return output_dir

