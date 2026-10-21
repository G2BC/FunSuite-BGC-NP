"""Adapter for run_dbcan (T272): CAZyme families and subfamilies with run_dbcan 5.2.9 and the dbCAN databases.

Shells out to ``funsuite cazy``, which runs ``run_dbcan CAZyme_annotation`` of the ``funsuite-dbcan`` env (reached through
``FUNSUITE_DBCAN_ENV``) on the dbCAN databases ``funsuite setup --tools dbcan`` installed in ``third_party/dbcan``
(``FUNSUITE_DBCAN_DIR``). Nothing is downloaded at run time. The output directory receives ``cazy.tsv``, ``cazy.json`` and
run_dbcan's own tables (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/cazy.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the ``dbcan`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class CazyAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite cazy`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    annotated, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is
    bounded by ``timeouts.cazy`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: the CLI validates the input.
    """

    name: str = "cazy"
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
            cmd: list[str] = ["funsuite", "cazy", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "cazy", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "cazy.json"
