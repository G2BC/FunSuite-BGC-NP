"""Adapter for MEROPS (T273): peptidase families with DIAMOND against the MEROPS peptidase and inhibitor units.

Shells out to ``funsuite merops``, which runs the ``diamond`` of the ``funsuite-mibig-blast`` env (reached through
``FUNSUITE_MIBIG_BLAST_ENV``) against the MEROPS database ``funsuite setup --tools merops`` built in ``third_party/merops``
(``FUNSUITE_MEROPS_DIR``). Nothing is downloaded at run time. The output directory receives ``merops.tsv``, ``merops.json``
and DIAMOND's own table (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/merops.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the ``merops`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class MeropsAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite merops`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    searched, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is
    bounded by ``timeouts.merops`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: the CLI validates the input.
    """

    name: str = "merops"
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
            cmd: list[str] = ["funsuite", "merops", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "merops", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "merops.json"
