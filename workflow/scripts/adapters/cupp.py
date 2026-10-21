"""Adapter for CUPP (T339): CUPP groups of the CAZymes with CUPP 4.0.0 and its 2023.1 library.

Shells out to ``funsuite cupp``, which runs the ``cupp`` binary of the CUPP 2023 release (Zenodo record 23248714) that
``funsuite setup --tools cupp`` installed in ``third_party/cupp`` (``FUNSUITE_CUPP_DIR``). Nothing is downloaded at run
time. The output directory receives ``cupp.tsv``, ``cupp.json`` and CUPP's own table and log (``raw/``)
(``src/funsuite_bgc_np/bgc_annotate/cupp_groups.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the opt-in ``cupp`` annotator of ``funsuite bgc-annotate``, when
``bgc_annotate.cupp.enabled`` is true.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class CuppAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite cupp`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    annotated, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is
    bounded by ``timeouts.cupp`` (``--timeout-min``) and uses the job's threads (``--cpus``, CUPP's ``--nproc``). The
    adapter never imports the package: the CLI validates the input.
    """

    name: str = "cupp"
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
            cmd: list[str] = ["funsuite", "cupp", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "cupp", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "cupp.json"
