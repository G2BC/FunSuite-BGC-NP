"""Adapter for SMIPS: the upstream ``smips.pl`` over InterProScan output (T35)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class SmipsAdapter(ToolAdapter):
    """Shell out to ``funsuite smips``, which runs InterProScan and then the upstream ``smips.pl``.

    Config keys (``config/config.yaml`` -> ``smips:``): ``interproscan`` (the InterProScan 6
    install directory made by ``funsuite setup``, when it is neither ``FUNSUITE_INTERPROSCAN_DIR``
    nor the default ``third_party/interproscan-6.0.2.2``), ``interproscan_tsv`` (an InterProScan
    TSV computed elsewhere for this genome's proteins; the InterProScan step is then skipped),
    ``applications`` (list or comma-separated string of InterProScan member databases; default:
    the set ``smips.pl`` uses) and ``precalc_lookup`` (``true`` re-enables InterProScan's online
    Matches API lookup, off by default so a run stays local). ``threads`` becomes ``--cpus``
    (InterProScan ``--max-workers``). The adapter never imports the package: validation happens
    in the CLI.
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

        if cfg.get("interproscan"):
            cmd += ["--interproscan", str(cfg["interproscan"])]
        if cfg.get("interproscan_tsv"):
            cmd += ["--interproscan-tsv", str(cfg["interproscan_tsv"])]

        applications = cfg.get("applications")
        if isinstance(applications, (list, tuple)):
            applications = ",".join(str(a).strip() for a in applications if str(a).strip())
        if applications:
            cmd += ["--applications", str(applications)]
        if cfg.get("precalc_lookup"):
            cmd.append("--precalc-lookup")

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir
