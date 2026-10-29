"""Adapter for ConTP (T540): the nearest TC prototype and the substrates of a protein, by ConTP 1.0.0 (a non-commercial licence).

Shells out to ``funsuite contp``, which runs the batch driver in the ``funsuite-contp`` env (reached through ``FUNSUITE_CONTP_ENV``) on the
files ``funsuite setup --tools contp`` installed in ``third_party/contp`` (``FUNSUITE_CONTP_DIR``) and ESM-2 650M in torch's hub cache.
Nothing is downloaded at run time. The output directory receives ``contp.tsv``, ``contp.json`` and the driver's whole answer (``raw/``)
(``src/funsuite_bgc_np/bgc_annotate/contp.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline scores the same proteins inside the
``bgc_annotate`` rule, as the ``contp`` annotator of ``funsuite bgc-annotate`` (on by default; ``bgc_annotate.contp.enabled: false``
turns it off).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class ContpAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite contp`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are scored, or a protein
    FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is bounded by ``timeouts.contp``
    (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports the package: the CLI validates the input.
    """

    name: str = "contp"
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
            cmd: list[str] = ["funsuite", "contp", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "contp", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "contp.json"
