"""Adapter for ANNEVO v2.3.2 (Zhang et al. 2026, lineage Fungi; ANNEVO Non-Commercial License v1.0), Gene Prediction's fifth gene predictor (T557).

Shells out to ``funsuite annevo``, which runs ANNEVO's ``annotation.py`` as its own process in the ``funsuite-annevo`` helper environment (``workflow/envs/annevo.yaml``, reached through
``FUNSUITE_ANNEVO_ENV``) with the local weights ``funsuite setup --tools annevo`` installs in ``third_party/annevo`` (``FUNSUITE_ANNEVO_DIR``), on the one sequence the
Gene Prediction input guard accepts. Nothing is downloaded at run time (ANNEVO fetches nothing; a user who opted out at setup, ``funsuite setup --skip annevo``, gets a failed run saying so). The output directory receives
ANNEVO's own files (``raw/annevo/``) and every transcript it proposed as a candidate (``candidates/annevo.tsv``, ``candidates/annevo.gff3``,
``candidates/annevo.run.json``; ``src/funsuite_bgc_np/gene_prediction/annevo.py``).

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The opt-in Gene Prediction runs the same predictor through the single-predictor strategy
``annevo`` of ``StrategyFactory.get_gene_prediction_strategy`` (``funsuite gene-prediction --strategy annevo``) and as a member of ``combined``; the rule `gene_prediction` (T552) runs the strategy, not this adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class AnnevoAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite annevo`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs. ``config`` keys:
    ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded by
    ``timeouts.annevo`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the input guard.
    """

    name: str = "annevo"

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
        cmd: list[str] = ["funsuite", "annevo"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "candidates" / "annevo.tsv"
