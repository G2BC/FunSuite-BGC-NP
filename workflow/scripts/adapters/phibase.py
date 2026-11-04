"""Adapter for the PHI-base search (T679): virulence-phenotype homology transfer with DIAMOND against the host-track partitions of PHI-base 4.19.

Shells out to ``funsuite phibase``, which runs ``diamond blastp`` (``funsuite-mibig-blast``, reached through
``FUNSUITE_MIBIG_BLAST_ENV``) against the plant-host and animal-host partitions ``funsuite setup --tools phibase`` built in
``third_party/phibase`` (``FUNSUITE_PHIBASE_DIR``). Nothing is downloaded at run time. The output directory receives ``phibase.tsv``,
``phibase.json`` and DIAMOND's own tables (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/phibase.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search inside the
``bgc_annotate`` rule, as the ``phibase`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class PhibaseAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite phibase`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are searched, or a protein
    FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. ``config["host_context"]`` (``plant``, ``animal``,
    ``both`` or ``unknown``) chooses the partition; ``config["organism"]`` / ``config["tax_id"]`` name the genome of a FASTA search. The run
    is bounded by ``timeouts.phibase`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package:
    the CLI validates the input.
    """

    name: str = "phibase"
    FASTA_SUFFIXES = (".faa", ".fasta", ".fa")

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        config = config or {}
        is_fasta = Path(input_path).suffix.lower() in self.FASTA_SUFFIXES
        if is_fasta:
            cmd: list[str] = ["funsuite", "phibase", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "phibase", str(input_path)]
        cmd += ["--output", str(output_dir)]
        if config.get("host_context"):
            cmd += ["--host-context", str(config["host_context"])]
        if is_fasta and config.get("tax_id"):
            cmd += ["--tax-id", str(config["tax_id"])]
        elif is_fasta and config.get("organism"):
            cmd += ["--organism", str(config["organism"])]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "phibase.json"
