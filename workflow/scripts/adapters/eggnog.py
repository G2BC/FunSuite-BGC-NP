"""Adapter for eggNOG-mapper (T271, decision 33): orthology, KEGG, COG, GO and EC with eggNOG-mapper v3 and eggNOG 7.

Shells out to ``funsuite eggnog``, which runs ``emapper.py`` of the ``funsuite-eggnog`` env (reached through
``FUNSUITE_EGGNOG_ENV``) on the eggNOG 7 data ``funsuite setup --tools eggnog`` installed in ``third_party/eggnog``
(``FUNSUITE_EGGNOG_DIR``). Nothing is downloaded at run time. The output directory receives ``eggnog.tsv``,
``eggnog.json`` and eggNOG-mapper's own files (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/eggnog.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the ``eggnog_mapper`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class EggnogAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite eggnog`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    annotated, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is
    bounded by ``timeouts.eggnog`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: the CLI validates the input.
    """

    name: str = "eggnog"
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
            cmd: list[str] = ["funsuite", "eggnog", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "eggnog", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "eggnog.json"
