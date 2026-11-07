"""Adapter for Vipsania (Krieg and Stanke 2026, 1.1.0, model ``fh1kg88z`` of the clade Fungi), Gene Prediction's third gene predictor (T555).

Shells out to ``funsuite vipsania``, which runs Vipsania as its own process in the ``funsuite-vipsania`` helper environment (``workflow/envs/vipsania.yaml``, reached through
``FUNSUITE_VIPSANIA_ENV``) with the local weights ``funsuite setup --tools vipsania`` installs in ``third_party/vipsania`` (``FUNSUITE_VIPSANIA_DIR``), on the one sequence the
Gene Prediction input guard accepts. Nothing is downloaded at run time (the run names ``--model_dir``: without it Vipsania would fetch the model into ``~/.cache``). The output directory receives
Vipsania's own files (``raw/vipsania/``) and every transcript it proposed as a candidate (``candidates/vipsania.tsv``, ``candidates/vipsania.gff3``,
``candidates/vipsania.run.json``; ``src/funsuite_bgc_np/gene_prediction/vipsania.py``).

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The opt-in Gene Prediction runs the same predictor through the single-predictor strategy
``vipsania`` of ``StrategyFactory.get_gene_prediction_strategy`` (``funsuite gene-prediction --strategy vipsania``) and as a member of ``combined``; the rule `gene_prediction` (T552) runs the strategy, not this adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class VipsaniaAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite vipsania`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs. ``config`` keys:
    ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded by
    ``timeouts.vipsania`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the input guard.
    """

    name: str = "vipsania"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        output_dir.mkdir(parents=True, exist_ok=True)
        input_path = Path(input_path)
        cmd: list[str] = ["funsuite", "vipsania"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "candidates" / "vipsania.tsv"
