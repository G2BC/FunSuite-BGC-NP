"""Adapter for Helixer v0.3.7 with HelixerPost v0.3.0 (Holst et al. 2025, model ``fungi_v0.3_a_0100``), Gene Prediction's fourth gene predictor (T556).

Shells out to ``funsuite helixer``, which runs Vipsania (and HelixerPost) as their own processes in the ``funsuite-helixer`` helper environment (``workflow/envs/helixer.yaml``, reached through
``FUNSUITE_HELIXER_ENV``) with the local weights ``funsuite setup --tools helixer`` installs in ``third_party/helixer`` (``FUNSUITE_HELIXER_DIR``), on the one sequence the
Gene Prediction input guard accepts. Nothing is downloaded at run time (the run names ``--model-filepath``: with ``--lineage`` Helixer would fetch a model list and models). The output directory receives
Vipsania's own files (``raw/helixer/``) and every transcript it proposed as a candidate (``candidates/helixer.tsv``, ``candidates/helixer.gff3``,
``candidates/helixer.run.json``; ``src/funsuite_bgc_np/gene_prediction/helixer.py``).

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The opt-in Gene Prediction runs the same predictor through the single-predictor strategy
``helixer`` of ``StrategyFactory.get_gene_prediction_strategy`` (``funsuite gene-prediction --strategy helixer``) and as a member of ``combined``; the rule `gene_prediction` (T552) runs the strategy, not this adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class HelixerAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite helixer`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs. ``config`` keys:
    ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded by
    ``timeouts.helixer`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the input guard.
    """

    name: str = "helixer"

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
        cmd: list[str] = ["funsuite", "helixer"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "candidates" / "helixer.tsv"
