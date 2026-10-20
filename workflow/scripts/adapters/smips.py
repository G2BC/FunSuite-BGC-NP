"""Adapter for SMIPS: the upstream ``smips.pl`` over InterProScan output (T35)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class SmipsAdapter(ToolAdapter):
    """Shell out to ``funsuite smips``, which runs the upstream ``smips.pl`` on InterProScan's TSV.

    Config keys (``config/config.yaml`` -> ``smips:``): ``interproscan_tsv`` (an InterProScan TSV
    computed elsewhere for this genome's proteins) and ``applications`` (list or comma-separated
    string of the InterProScan members whose rows ``smips.pl`` reads; default: the set ``smips.pl``
    uses). ``interproscan_run`` is not a config key: the ``smips_mining`` rule sets it when
    ``interproscan`` is a BGC Mining tool and no TSV is supplied, and the adapter then passes
    ``--interproscan-run``, so SMIPS reads the genome-wide run of the ``interproscan`` rule (an input
    of the rule) and never starts InterProScan itself (decision 35, T256). ``threads`` becomes
    ``--cpus``. The adapter never imports the package: validation happens in the CLI.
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
            str(output_dir.parent),
            *self.cpus_options(threads),
        ]

        if cfg.get("interproscan_tsv"):
            cmd += ["--interproscan-tsv", str(cfg["interproscan_tsv"])]
        elif cfg.get("interproscan_run"):
            # results/<sample>/interproscan: the genome-wide run, an input of the rule (T256)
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
