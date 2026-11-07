"""Adapter for the characterized-reference search (T270): DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs.

Shells out to ``funsuite refhits``, which runs ``diamond blastp`` (``funsuite-mibig-blast``, reached through
``FUNSUITE_MIBIG_BLAST_ENV``) against the four databases ``funsuite setup --tools refhits`` built in
``third_party/refhits`` (``FUNSUITE_REFHITS_DIR``). Nothing is downloaded at run time. The output directory receives
``refhits.tsv``, ``refhits.json`` and DIAMOND's own tables (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/refhits.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the ``reference_homology`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class RefHitsAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite refhits`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    searched, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files.
    ``config["benchmark"]`` true searches the benchmark databases; ``config["tax_id"]`` (a FASTA only: a sample records its own taxon) names the genome's NCBI taxid, which gives every hit the taxon
    relation of its reference to it (T535 item 5). The run is bounded by ``timeouts.refhits``
    (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI
    validates the input.
    """

    name: str = "refhits"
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
        tax_id = (config or {}).get("tax_id")
        if Path(input_path).suffix.lower() in self.FASTA_SUFFIXES:
            cmd: list[str] = ["funsuite", "refhits", "--fasta", str(input_path)]
            if tax_id not in (None, ""):
                cmd += ["--tax-id", str(tax_id)]
        else:
            cmd = ["funsuite", "refhits", str(input_path)]
        cmd += ["--output", str(output_dir)]
        if (config or {}).get("benchmark"):
            cmd.append("--benchmark")
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "refhits.json"
