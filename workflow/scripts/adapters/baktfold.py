"""Adapter for Baktfold (T287 split (a)): the structure search with ProstT5 3Di strings and Foldseek, run as its own two processes.

Shells out to ``funsuite baktfold``, which runs ``baktfold proteins-predict --cpu`` and ``baktfold proteins-compare --keep-tmp-files`` (Baktfold 0.4.0 with pholdlib and Foldseek, in the
helper environment ``funsuite-baktfold`` reached through ``FUNSUITE_BAKTFOLD_ENV``) on the database and the ProstT5 weights ``funsuite setup --tools baktfold`` installed in
``third_party/baktfold`` (``FUNSUITE_BAKTFOLD_DIR``). Nothing is downloaded at run time, and ProstT5 always runs on the CPU. The output directory receives ``baktfold.tsv``,
``baktfold_hits_<database>.tsv`` for the four databases, ``baktfold.json`` and Baktfold's own files (``raw/``) (``src/funsuite_bgc_np/baktfold.py``).

This adapter is the standalone tool (a sample's BGC proteins, or any protein FASTA): it transfers no label and sets no level. No pipeline step runs it yet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class BaktfoldAdapter(ToolAdapter):
    """Adapter wrapping the ``funsuite baktfold`` command.

    ``input_path`` is a sample results directory (or its ``fungi_bgc_consolidated.json``), whose BGC proteins are searched, or a protein FASTA (``.faa``, ``.fasta``,
    ``.fa``); ``output_dir`` receives the result files. The run is bounded by ``timeouts.baktfold`` (``--timeout-min``) and ``threads`` reaches ProstT5's torch pools and Foldseek
    (``--cpus``). The adapter never imports the package: the CLI validates the input.
    """

    name: str = "baktfold"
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
            cmd: list[str] = ["funsuite", "baktfold", "--fasta", str(input_path)]
        else:
            cmd = ["funsuite", "baktfold", str(input_path)]
        cmd += ["--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "baktfold.json"
