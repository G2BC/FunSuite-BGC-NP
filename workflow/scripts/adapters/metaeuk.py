"""Adapter for MetaEuk (Levy Karin et al. 2020, 7.bba0d80), Gene Prediction's protein search over the evidence database (T563).

Shells out to ``funsuite metaeuk``, which runs MetaEuk as its own process in the ``funsuite-metaeuk`` helper environment (``workflow/envs/metaeuk.yaml``, reached through
``FUNSUITE_METAEUK_ENV``) on the one sequence the Gene Prediction input guard accepts, against the MetaEuk database that ``funsuite setup --tools gene_evidence`` built from the light set
and the OrthoDB v13.0 Pezizomycotina partition (``FUNSUITE_GENE_EVIDENCE_DIR``), at MetaEuk's own default settings (``--min-intron 1`` is impossible). Nothing is downloaded at run
time. The output directory receives MetaEuk's own files (``raw/metaeuk/``), the OrthoDB proteins miniprot aligns (``evidence/metaeuk_preselection.tsv``), every hit
(``evidence/metaeuk_hits.tsv``), MetaEuk's predictions as an EVidenceModeler protein-alignment track (``evidence/metaeuk_protein_alignments.gff3``) and the run record
(``evidence/metaeuk.run.json``; ``src/funsuite_bgc_np/gene_prediction/metaeuk.py``). MetaEuk's models are evidence, never genes.

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The step's strategy ``combined`` (T559) runs the same search; no rule runs
either until T552.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class MetaeukAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite metaeuk`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs. ``config`` keys:
    ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded by
    ``timeouts.metaeuk`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the input guard.
    """

    name: str = "metaeuk"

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
        cmd: list[str] = ["funsuite", "metaeuk"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "evidence" / "metaeuk_preselection.tsv"
