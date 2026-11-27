"""Adapter for LOCALIZER 1.0.5 (T831): where a protein would go inside a PLANT cell, run as its own process.

Shells out to ``funsuite localizer``, which runs ``python Scripts/LOCALIZER.py`` (LOCALIZER 1.0.5 and WEKA 3.6.12, installed by ``funsuite setup
--tools localizer`` in ``third_party/localizer``, ``FUNSUITE_LOCALIZER_DIR``) with the interpreter, the OpenJDK, the perl and the EMBOSS ``pepstats`` of
``funsuite-localizer`` (reached through ``FUNSUITE_LOCALIZER_ENV``). Nothing is downloaded at run time. The output directory receives
``localizer.tsv``, ``localizer.json`` and LOCALIZER's own files (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/host_localization.py``).

LOCALIZER's classes (a chloroplast transit peptide, a mitochondrial transit peptide, a nuclear localization signal) are about the inside of a plant cell,
never the fungal cell's localization (that is the ``localization`` annotator's). This adapter is the standalone tool (a sample's BGC proteins, or any
protein FASTA), which applies no host gate and cuts no signal peptide: the sequences are taken as given and passed to LOCALIZER as mature. The pipeline
runs the same program inside the ``bgc_annotate`` rule, as the ``host_localization`` annotator of ``funsuite bgc-annotate`` (default, host-gated:
``bgc_annotate.host_context`` plant or both), on the proteins ``localization`` found a signal peptide for, cut at the cleavage site it recorded.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class LocalizerAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite localizer`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are run, or a protein FASTA (``.faa``,
    ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is bounded by ``timeouts.localizer`` (``--timeout-min``). LOCALIZER is
    serial (one protein after the other, several programs for each), so the command takes no CPU count. The adapter never imports the package: the CLI
    validates the input.
    """

    name: str = "localizer"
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
            cmd: list[str] = ["funsuite", "localizer", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "localizer", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "localizer.json"
