"""Step 3 Chemical Classification strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import ChemicalClassificationStrategy

try:
    from ..adapters.npclassifier import npclassifier_cli_options
except (ImportError, ValueError):
    from adapters.npclassifier import npclassifier_cli_options

logger = logging.getLogger(__name__)


class BgcMacClassificationStrategy(ChemicalClassificationStrategy):
    """Step 3 via ``funsuite classify``: BGC-MAC ensemble, MIBiG-hit class, FunSuite class rule
    and the NPClassifier REST answer per unique Step 2 SMILES.

    ``config["npclassifier"]`` (the ``npclassifier:`` section of ``config/config.yaml``) is
    forwarded as ``--npclassifier-*`` flags; ``enabled: false`` passes ``--skip-npclassifier``
    so no request is made (offline hosts).
    """

    name: str = "bgc_mac"

    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        cfg = config or {}
        np_cfg = cfg.get("npclassifier") or {}
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "classify",
            str(structures_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
        ]
        if np_cfg.get("enabled", True) is False:
            cmd.append("--skip-npclassifier")
        else:
            cmd.extend(npclassifier_cli_options(np_cfg, prefix="--npclassifier-"))

        logger.info(f"[BgcMacClassificationStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv
