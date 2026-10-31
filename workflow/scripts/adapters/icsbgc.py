"""Adapter for icsbgc (PF05141 anchor scan + upstream cassis.pl borders, Fungal_ICSBGCs)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter, config_options, sample_root_of


class IcsBgcAdapter(ToolAdapter):
    """Shell out to ``funsuite icsbgc``.

    Config keys (``config/config.yaml`` -> ``icsbgc:``): ``evalue`` (PF05141 pyhmmer
    threshold, passed only when set: ``funsuite icsbgc`` otherwise applies ``TOOL_DEFAULTS``,
    T62); ``skip_cassis`` (true emits anchor-only loci with
    ``boundary_method = not_computed`` instead of running the upstream ``cassis.pl`` per
    anchor); ``meme_bin_dir`` when the MEME Suite lives in the ``funsuite-meme`` env rather
    than on PATH. ``threads`` becomes ``--cpus`` (``cassis.pl --num-cpus``). The cassis.pl
    cut-offs are upstream's and not configurable. ``antismash_dir`` is not a config key: the rule
    script sets it from the rule's ``antismash`` input (the sample's antiSMASH output, declared when
    antiSMASH is in ``tools.bgc_mining``, T260) and it becomes ``--antismash-dir``. Nor is
    ``standalone_cassis_dir``: the rule script sets it from the rule's ``cassis`` input (the sample's
    standalone CASSIS output, declared when ``cassis`` is in ``tools.bgc_mining``, T321) and it becomes
    ``--standalone-cassis-dir``. The adapter never imports the package.
    """

    name: str = "icsbgc"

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
            "icsbgc",
            str(input_path),
            "--output-dir",
            str(sample_root_of(output_dir)),
            *config_options(cfg, {"evalue": "--evalue"}),
            *self.cpus_options(threads),
        ]
        if cfg.get("skip_cassis"):
            cmd.append("--skip-cassis")
        if cfg.get("meme_bin_dir"):
            cmd += ["--meme-bin-dir", str(cfg["meme_bin_dir"])]
        if cfg.get("antismash_dir"):
            # The rule's `antismash` input (T260): cassis.pl skips the anchors antiSMASH's CASSIS delimited.
            cmd += ["--antismash-dir", str(cfg["antismash_dir"])]
        if cfg.get("standalone_cassis_dir"):
            # The rule's `cassis` input (T321): cassis.pl is not run again on an anchor standalone CASSIS delimited.
            cmd += ["--standalone-cassis-dir", str(cfg["standalone_cassis_dir"])]

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir
