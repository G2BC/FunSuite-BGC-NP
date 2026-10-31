"""Adapter for standalone SMIPS: the upstream ``smips.pl`` over InterProScan output of a genome (T35). No rule uses it
since decision 41: SMIPS runs in BGC Annotate on the InterProScan run of the BGC proteins (T316)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, sample_root_of


class SmipsAdapter(ToolAdapter):
    """Shell out to ``funsuite smips``, which runs the upstream ``smips.pl`` on InterProScan's TSV.

    Config keys (a standalone adapter's mapping; the workflow has no ``smips:`` section since T316):
    ``interproscan_tsv`` (an InterProScan TSV computed elsewhere for this genome's proteins),
    ``applications`` (list or comma-separated string of the InterProScan members whose rows ``smips.pl``
    reads; default: the set ``smips.pl`` uses) and ``interproscan_run`` (``--interproscan-run``: read the run
    ``funsuite interproscan`` made for the genome). ``threads`` becomes ``--cpus``. The adapter never imports
    the package: validation happens in the CLI.
    """

    name: str = "smips"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}

        cmd = [
            "funsuite",
            "smips",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
            *self.cpus_options(threads),
        ]

        if cfg.get("interproscan_tsv"):
            cmd += ["--interproscan-tsv", str(cfg["interproscan_tsv"])]
        elif cfg.get("interproscan_run"):
            # <output parent>/interproscan: the run `funsuite interproscan` made for the genome (T256)
            cmd.append("--interproscan-run")

        applications = cfg.get("applications")
        if isinstance(applications, (list, tuple)):
            applications = ",".join(str(a).strip() for a in applications if str(a).strip())
        if applications:
            cmd += ["--applications", str(applications)]

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir
