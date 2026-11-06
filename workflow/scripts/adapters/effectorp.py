"""Adapter for EffectorP 3.0 (T682): the effector classifier, run as its own process.

Shells out to ``funsuite effectorp``, which runs ``python EffectorP.py`` (EffectorP 3.0 and WEKA 3.8.4, installed by ``funsuite setup --tools
effectorp`` in ``third_party/effectorp``, ``FUNSUITE_EFFECTORP_DIR``) with the interpreter and the OpenJDK of ``funsuite-effectorp`` (reached
through ``FUNSUITE_EFFECTORP_ENV``). Nothing is downloaded at run time. The output directory receives ``effectorp.tsv``, ``effectorp.json`` and
EffectorP's own files (``raw/``) (``src/funsuite_bgc_np/bgc_annotate/effector_predict.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA), which applies no host gate. The pipeline runs the same program
inside the ``bgc_annotate`` rule, as the ``effector_predict`` annotator of ``funsuite bgc-annotate`` (default, host-gated: ``bgc_annotate.host_context``
plant or both).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class EffectorpAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite effectorp`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are run, or a protein FASTA (``.faa``,
    ``.fasta``, ``.fa``); ``output_dir`` receives the result files. The run is bounded by ``timeouts.effectorp`` (``--timeout-min``). EffectorP is
    single-threaded, so the command takes no CPU count. The adapter never imports the package: the CLI validates the input.
    """

    name: str = "effectorp"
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
            cmd: list[str] = ["funsuite", "effectorp", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "effectorp", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "effectorp.json"
