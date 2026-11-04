"""Adapter for DeepLoc 2.1 (DTU Health Tech), from the user's own licensed copy (T293, board decision 40).

Shells out to ``funsuite deeploc2``, which runs upstream's Fast model (ESM-1b) in a local batch driver: one
process of the ``funsuite-deeploc2`` helper environment (``workflow/envs/deeploc2.yaml``, reached through
``FUNSUITE_DEEPLOC2_ENV``) puts the copy ``funsuite setup --tools deeploc2 --licensed-package deeploc2=<dir>``
installed in ``third_party/deeploc2`` (``FUNSUITE_DEEPLOC2_DIR``) on ``sys.path`` and calls upstream's own
``DeepLoc2.deeploc2.main``. Nothing is downloaded at run time. The output directory receives upstream's table
(``deeploc2_results.csv``) and ``deeploc2_predictions.json`` (``src/funsuite_bgc_np/deeploc2.py``).

DeepLoc 2.1 is licensed and the user's choice at ``funsuite setup`` (decisions 39, 77 and 78, T668): a workflow that does not ask for it never runs this adapter.
This adapter is the standalone tool (any protein FASTA); no rule runs it yet (T275 wires it into BGC Annotate).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class DeepLoc2Adapter(ToolAdapter):
    """Adapter wrapping the ``funsuite deeploc2`` command.

    ``input_path`` is a protein FASTA; ``output_dir`` receives the two result files. No ``config`` key: the Fast
    model is the only one installed. The run is bounded by ``timeouts.deeploc2`` (``--timeout-min``) and uses
    the job's threads (``--cpus``, which ``funsuite deeploc2`` also spells ``--threads``). The adapter never imports the package: the CLI validates the input.
    """

    name: str = "deeploc2"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        cmd: list[str] = ["funsuite", "deeploc2", "--fasta", str(input_path), "--output", str(output_dir)]
        cmd += self.cpus_options(threads)
        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir / "deeploc2_predictions.json"
