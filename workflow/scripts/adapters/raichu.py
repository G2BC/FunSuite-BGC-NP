"""Adapter for RAIChU enzymatic chemical structure generation tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class RaichuAdapter(ToolAdapter):
    """Adapter wrapping RAIChU chemical structure synthesis invocation."""

    name: str = "raichu"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 1,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        output_json = output_dir if output_dir.suffix == ".json" else output_dir / "step2_predictions.json"
        output_tsv = output_json.with_name("stachelhaus_nn_predictions.tsv")
        engine = cfg.get("engine", "raichu")

        output_json.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            "funsuite",
            "structure",
            str(input_path),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            str(engine),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_json

