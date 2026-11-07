"""Adapter for geneML (Vader et al. 2026, 1.3.2), Gene Prediction's first gene predictor (T549).

Shells out to ``funsuite geneml``, which runs upstream's ``geneml`` command as its own process in the ``funsuite-geneml`` helper
environment (``workflow/envs/geneml.yaml``, reached through ``FUNSUITE_GENEML_ENV``) on the one sequence the Gene Prediction input guard accepts:
geneML's score threshold depends on its input, so one sequence is one process. Nothing is downloaded at run time (the trained model is
a file of the wheel ``funsuite setup --tools geneml`` installs). The output directory receives geneML's own files (``raw/geneml/``)
and every transcript it proposed as a candidate (``candidates/geneml.tsv``, ``candidates/geneml.gff3``, ``candidates/geneml.run.json``;
``src/funsuite_bgc_np/gene_prediction/geneml.py``).

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The opt-in Gene Prediction runs the same predictor
through the single-predictor strategy ``geneml`` of ``StrategyFactory.get_gene_prediction_strategy`` (``funsuite gene-prediction
--strategy geneml``); the rule ``gene_prediction`` (T552, ``workflow/rules/gene_prediction.smk``) runs that strategy,
not this standalone adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class GenemlAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite geneml`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs. ``config``
    keys: ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded
    by ``timeouts.geneml`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the
    input guard.
    """

    name: str = "geneml"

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
        cmd: list[str] = ["funsuite", "geneml"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "candidates" / "geneml.tsv"
