"""Adapters for CASSIS (upstream cassis.pl) and SMIPS (disabled until T35)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class CassisAdapter(ToolAdapter):
    """Shell out to ``funsuite cassis``, which runs the upstream ``cassis.pl`` per anchor.

    Config keys (``config/config.yaml`` -> ``cassis:``): ``anchors`` (list of anchor gene
    IDs) and/or ``anchors_file``; the upstream cut-offs ``gap_length`` (0-5), ``frequency``
    (integer percent, 1-99; the legacy fraction ``max_frequency`` is converted by the CLI),
    ``meme_evalue`` and ``fimo_pvalue``; ``meme_bin_dir`` when the MEME Suite lives in the
    ``funsuite-meme`` env rather than on PATH. ``threads`` becomes ``--cpus``. The adapter
    never imports the package: parameter validation happens in the CLI.
    """

    name: str = "cassis"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 2,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}

        cmd = [
            "funsuite",
            "cassis",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--cpus",
            str(threads),
        ]

        anchors = cfg.get("anchors") or []
        if isinstance(anchors, str):
            anchors = [a.strip() for a in anchors.split(",") if a.strip()]
        for anchor in anchors:
            cmd += ["--anchor", str(anchor)]
        if cfg.get("anchors_file"):
            cmd += ["--anchors-file", str(cfg["anchors_file"])]

        if cfg.get("gap_length") is not None:
            cmd += ["--gap-length", str(cfg["gap_length"])]
        if cfg.get("frequency") is not None:
            cmd += ["--frequency", str(cfg["frequency"])]
        elif cfg.get("max_frequency") is not None:
            cmd += ["--max-frequency", str(cfg["max_frequency"])]
        if cfg.get("meme_evalue") is not None:
            cmd += ["--meme-evalue", str(cfg["meme_evalue"])]
        if cfg.get("fimo_pvalue") is not None:
            cmd += ["--fimo-pvalue", str(cfg["fimo_pvalue"])]
        if cfg.get("meme_bin_dir"):
            cmd += ["--meme-bin-dir", str(cfg["meme_bin_dir"])]

        self._execute_command(cmd, log_file=log_file)
        return output_dir


class SmipsAdapter(ToolAdapter):
    """Adapter wrapping SMIPS motif prediction invocation (disabled until T35)."""

    name: str = "smips"

    def run(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 2,
        log_file: Path | None = None,
    ) -> Path:
        cfg = config or {}
        evalue = cfg.get("evalue", 1e-4)

        cmd = [
            "funsuite",
            "smips",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            "--evalue",
            str(evalue),
        ]

        self._execute_command(cmd, log_file=log_file)
        return output_dir
