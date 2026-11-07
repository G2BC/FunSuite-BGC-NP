"""Adapter for miniprot (Li 2023, 0.18-r281), Gene Prediction's protein-to-genome alignment of the evidence (T558).

Shells out to ``funsuite miniprot``, which runs miniprot as its own process in the ``funsuite-miniprot`` helper environment (``workflow/envs/miniprot.yaml``, reached through
``FUNSUITE_MINIPROT_ENV``) on the one sequence the Gene Prediction input guard accepts, against the light set (``funsuite setup --tools gene_evidence``, ``FUNSUITE_GENE_EVIDENCE_DIR``) and the
OrthoDB v13.0 Pezizomycotina proteins that ``funsuite metaeuk`` selected for that sequence (``evidence/metaeuk_preselection.tsv`` in the same output directory; the proteins are
extracted from the partition of ``funsuite setup --tools orthodb_pezizomycotina``, ``FUNSUITE_ORTHODB_DIR``). Nothing is downloaded at run time. The output directory receives miniprot's own
GFF3 (``raw/miniprot/``), every alignment with its class (``evidence/miniprot_alignments.tsv``), the flagged frameshifts and in-frame stops with the lesion calls
(``evidence/miniprot_lesions.tsv``), the intact alignments as an EVidenceModeler protein-alignment track (``evidence/miniprot_protein_alignments.gff3``), the candidate models
(``candidates/miniprot.tsv``) and the run record (``evidence/miniprot.run.json``; ``src/funsuite_bgc_np/gene_prediction/miniprot.py``). miniprot's alignments are evidence, never genes.

This adapter is the standalone tool (a sample folder or one file with exactly one sequence). The step's strategy ``combined`` (T559) runs the same alignment; no rule runs either
until T552's rule includes it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class MiniprotAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite miniprot`` command.

    ``input_path`` is a sample folder holding exactly one GenBank or FASTA file, or that file; ``output_dir`` receives the outputs and must already hold the MetaEuk run for the same
    sequence. ``config`` keys: ``max_sequence_bp`` (the guard's length limit; absent: the command's default, ``TOOL_DEFAULTS["gene_prediction"]``). The run is bounded by
    ``timeouts.miniprot`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI runs the input guard.
    """

    name: str = "miniprot"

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
        cmd: list[str] = ["funsuite", "miniprot"]
        cmd += ["--assembly", str(input_path)] if input_path.is_file() else [str(input_path)]
        cmd += ["--output-dir", str(output_dir)]
        if cfg.get("max_sequence_bp") is not None:
            cmd += ["--max-sequence-bp", str(cfg["max_sequence_bp"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "evidence" / "miniprot_alignments.tsv"
