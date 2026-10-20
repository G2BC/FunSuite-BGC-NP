"""Adapter for CASSIS (upstream cassis.pl); the SMIPS adapter lives in ``smips.py`` (T35)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


class CassisAdapter(ToolAdapter):
    """Shell out to ``funsuite cassis``, which runs the upstream ``cassis.pl`` per anchor.

    Config keys (``config/config.yaml`` -> ``cassis:``): ``anchors`` (list of anchor gene
    IDs), ``anchors_file`` and/or ``anchors_from_smips`` (the sample's SMIPS anchors); the
    upstream cut-offs ``gap_length`` (0-5), ``frequency``
    (integer percent, 1-99; the legacy fraction ``max_frequency`` is converted by the CLI),
    ``meme_evalue`` and ``fimo_pvalue``; ``meme_bin_dir`` when the MEME Suite lives in the
    ``funsuite-meme`` env rather than on PATH. ``threads`` becomes ``--cpus``. ``antismash_dir`` is
    not a config key: the rule script sets it from the rule's ``antismash`` input (the sample's
    antiSMASH output, declared when antiSMASH is in ``tools.bgc_mining``, T260) and it becomes
    ``--antismash-dir``. The adapter never imports the package: parameter validation happens in the CLI.
    """

    name: str = "cassis"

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
            "cassis",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            *self.cpus_options(threads),
        ]

        anchors = cfg.get("anchors") or []
        if isinstance(anchors, str):
            anchors = [a.strip() for a in anchors.split(",") if a.strip()]
        for anchor in anchors:
            cmd += ["--anchor", str(anchor)]
        if cfg.get("anchors_file"):
            cmd += ["--anchors-file", str(cfg["anchors_file"])]
        if cfg.get("anchors_from_smips"):
            # results/<sample>/smips/<sample>_smips_anchors.txt, an input of the rule
            cmd.append("--anchors-from-smips")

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
        if cfg.get("antismash_dir"):
            # The rule's `antismash` input (T260): cassis.pl skips the anchors antiSMASH's CASSIS delimited.
            cmd += ["--antismash-dir", str(cfg["antismash_dir"])]

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir

