"""Adapter for the MIBiG DIAMOND search (antiSMASH KnownClusterBlast scoring)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, config_options, only_options


class MibigBlastAdapter(ToolAdapter):
    """Shell out to ``funsuite mibig-blast``, which writes only its summary into ``output_dir``.

    Config keys: ``evalue`` (``--evalue``; passed only when set, ``funsuite mibig-blast``
    otherwise applies ``TOOL_DEFAULTS``, T62) and ``database_dir`` (``--mibig-dir``, the
    ``mibig_blast.database_dir`` workflow key; empty keeps the antiSMASH database root that
    ``funsuite setup`` filled) and ``only`` (a list of directory names below ``input_path``,
    ``--only``: the directories the rule declares, T148; without it the command searches the
    predictions of every tool directory of the sample). The command writes
    ``<sample>_mibig_blast.tsv`` / ``.json`` into ``output_dir`` and nothing else: no
    ``consolidated/`` set (T73).
    """

    name: str = "mibig_blast"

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
            "mibig-blast",
            str(input_path),
            "--output-dir",
            str(output_dir),
            *self.cpus_options(threads),
            *config_options(cfg, {"evalue": "--evalue"}),
            *only_options(cfg),
        ]
        if cfg.get("database_dir"):
            cmd += ["--mibig-dir", str(cfg["database_dir"])]

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir
