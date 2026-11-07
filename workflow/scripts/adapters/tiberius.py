"""Adapter for Tiberius (Gabriel et al. 2024, v2.0.9, model ``fungi``), Gene Prediction's second gene predictor (T550).

Shells out to ``funsuite tiberius``, which runs Tiberius as its own process in the ``funsuite-tiberius`` helper environment (``workflow/envs/tiberius.yaml``,
reached through ``FUNSUITE_TIBERIUS_ENV``) with the local weights ``funsuite setup --tools tiberius`` installs in ``third_party/tiberius``
(``FUNSUITE_TIBERIUS_DIR``), on the one sequence the Gene Prediction input guard accepts, **given gzip-compressed**: Tiberius clamps its chunk length to the longest
contig for a plain file shorter than the model's 100,080 bp (issue #115) and never for a ``.gz`` one. Nothing is downloaded at run time (the arguments are the
local-weights form, never ``--model_cfg``). The output directory receives Tiberius' own files (``raw/tiberius/``) and every transcript it proposed as a candidate
(``candidates/tiberius.tsv``, ``candidates/tiberius.gff3``, ``candidates/tiberius.run.json``; ``src/funsuite_bgc_np/gene_prediction/tiberius.py``).

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The opt-in Gene Prediction runs the same predictor through the
single-predictor strategy ``tiberius`` of ``StrategyFactory.get_gene_prediction_strategy`` (``funsuite gene-prediction --strategy tiberius``); the rule
``gene_prediction`` (T552, ``workflow/rules/gene_prediction.smk``) runs that strategy, not this standalone adapter.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class TiberiusAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite tiberius`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs. ``config`` keys:
    ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded by
    ``timeouts.tiberius`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the input guard.
    """

    name: str = "tiberius"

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
        cmd: list[str] = ["funsuite", "tiberius"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "candidates" / "tiberius.tsv"
