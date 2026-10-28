"""Adapter for HIT-EC (T471): EC numbers predicted from the sequence by the hierarchical transformer HIT-EC 2.0.0.

Shells out to ``funsuite hitec``, which runs the batch driver in the ``funsuite-hitec`` env (reached through
``FUNSUITE_HITEC_ENV``) on the checkpoint and code ``funsuite setup --tools hitec`` installed in ``third_party/hitec``
(``FUNSUITE_HITEC_DIR``). Nothing is downloaded at run time. The output directory receives ``hitec.tsv``, ``hitec.json`` and the
driver's whole answer (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/hitec.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA). The pipeline scores the same proteins
inside the ``bgc_annotate`` rule, as the ``ec_predictor_hitec`` annotator of ``funsuite bgc-annotate`` (on by default;
``bgc_annotate.hitec.enabled: false`` turns it off).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class HitecAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite hitec`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are
    scored, or a protein FASTA (``.faa``, ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is
    bounded by ``timeouts.hitec`` (``--timeout-min``) and uses the job's threads (``--cpus``). The adapter never imports
    the package: the CLI validates the input.
    """

    name: str = "hitec"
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
            cmd: list[str] = ["funsuite", "hitec", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "hitec", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "hitec.json"
