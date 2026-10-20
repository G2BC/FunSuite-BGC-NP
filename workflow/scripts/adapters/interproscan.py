"""Adapter for the genome-wide InterProScan 6 run of BGC Mining (T256, decision 32)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import ToolAdapter


def _is_true(value: Any) -> bool:
    """An opt-in switch: ``true`` or ``"1"``, ``"true"``, ``"yes"``, ``"on"`` (``--config`` gives strings);
    equal to ``setup_tools._setting_is_true``, which the ``onstart`` gate reads (a test keeps them equal)."""
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value is True


class InterProScanAdapter(ToolAdapter):
    """Shell out to ``funsuite interproscan``: InterProScan 6.0.3.0 once over the whole proteome.

    Config keys (``config/config.yaml`` -> ``interproscan:``): ``install_dir`` (the InterProScan 6
    install made by ``funsuite setup``, when it is neither ``FUNSUITE_INTERPROSCAN_DIR`` nor the default
    ``third_party/interproscan-6.0.3.0``), ``applications`` (list or comma-separated string of members;
    empty: every member setup installed), ``skip_deep_learning`` (``true`` leaves out DeepTMHMM2, TMbed and
    SignalP 6) and ``precalc_lookup`` (``true`` re-enables the online Matches API lookup, off by default
    so a run stays local). ``threads`` becomes ``--cpus``. The run writes
    ``results/<sample>/interproscan/``, which ``smips_mining`` reads. The adapter never imports the
    package: validation happens in the CLI.
    """

    name: str = "interproscan"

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
            "interproscan",
            str(input_path),
            "--output-dir",
            str(output_dir.parent),
            *self.cpus_options(threads),
        ]
        if cfg.get("install_dir"):
            cmd += ["--install-dir", str(cfg["install_dir"])]
        applications = cfg.get("applications")
        if isinstance(applications, (list, tuple)):
            applications = ",".join(str(a).strip() for a in applications if str(a).strip())
        if applications:
            cmd += ["--applications", str(applications)]
        if _is_true(cfg.get("skip_deep_learning")):
            cmd.append("--skip-deep-learning")
        if _is_true(cfg.get("precalc_lookup")):
            cmd.append("--precalc-lookup")

        cmd += self.timeout_options()
        cmd += self.log_dir_options(log_file)
        self._execute_command(cmd, log_file=log_file)
        return output_dir
