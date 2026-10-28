"""Adapter for KofamScan (T492): KEGG orthologs under KO-specific score thresholds with KofamScan 1.3.0 and the KOfam profiles.

Shells out to ``funsuite kofamscan``, which runs ``exec_annotation`` of the ``funsuite-kofamscan`` env (reached through
``FUNSUITE_KOFAMSCAN_ENV``) on the KOfam profiles ``funsuite setup --tools kofamscan`` installed in ``third_party/kofamscan``
(``FUNSUITE_KOFAMSCAN_DIR``). Nothing is downloaded at run time. The output directory receives ``kofamscan.tsv``,
``kofamscan.json`` and KofamScan's own table (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/kofamscan.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline runs the same search
inside the ``bgc_annotate`` rule, as the ``kofamscan`` annotator of ``funsuite bgc-annotate``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class KofamscanAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite kofamscan`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    annotated, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is
    bounded by ``timeouts.kofamscan`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: the CLI validates the input.
    """

    name: str = "kofamscan"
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
            cmd: list[str] = ["funsuite", "kofamscan", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "kofamscan", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "kofamscan.json"
