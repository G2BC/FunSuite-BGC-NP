"""Adapter for FunVFPred (T683): the animal / human-track virulence classifier, run as its own driver process.

Shells out to ``funsuite funvfpred``, which runs the batch driver ``funvfpred_driver.py`` with the interpreter of ``funsuite-funvfpred`` (reached through
``FUNSUITE_FUNVFPRED_ENV``): upstream's own feature functions (amino-acid composition, dipeptide deviation, TAPE's UniRep embedding) and its released random forest,
installed by ``funsuite setup --tools funvfpred`` in ``third_party/funvfpred`` (``FUNSUITE_FUNVFPRED_DIR``). Nothing is downloaded at run time. The output directory
receives ``funvfpred.tsv``, ``funvfpred.json`` and the driver's whole answer (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/funvfpred.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA), which applies no host gate. The pipeline runs the same program inside the
``bgc_annotate`` rule, as the ``funvfpred`` annotator of ``funsuite bgc-annotate`` (default, host-gated: ``bgc_annotate.host_context`` animal or both).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class FunvfpredAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite funvfpred`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are run, or a protein FASTA (``.faa``, ``.fasta``,
    ``.fa``); ``output_dir`` receives the result files. The run is bounded by ``timeouts.funvfpred`` (``--timeout-min``) and ``threads`` reaches the driver's torch
    pools (``--cpus``). The adapter never imports the package: the CLI validates the input.
    """

    name: str = "funvfpred"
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
            cmd: list[str] = ["funsuite", "funvfpred", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "funvfpred", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "funvfpred.json"
