"""Adapter for TCDB (T274): transporter classes with DIAMOND against the TCDB proteins.

Shells out to ``funsuite tcdb``, which runs the ``diamond`` of the ``funsuite-mibig-blast`` env (reached through
``FUNSUITE_MIBIG_BLAST_ENV``) against the TCDB database ``funsuite setup --tools tcdb`` built in ``third_party/tcdb``
(``FUNSUITE_TCDB_DIR``). Nothing is downloaded at run time. The output directory receives ``tcdb.tsv``, ``tcdb.json`` and
DIAMOND's own table (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/tcdb.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the ``tcdb`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class TcdbAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite tcdb`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    searched, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files.
    ``config["benchmark"]`` true searches the benchmark copy (without the gold set's leakage proteins). The run is
    bounded by ``timeouts.tcdb`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: the CLI validates the input.
    """

    name: str = "tcdb"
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
        if Path(input_path).suffix.lower() in self.FASTA_SUFFIXES:
            cmd: list[str] = ["funsuite", "tcdb", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "tcdb", str(input_path)]
        cmd += ["--output", str(output_dir)]
        if (config or {}).get("benchmark"):
            cmd.append("--benchmark")
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "tcdb.json"
