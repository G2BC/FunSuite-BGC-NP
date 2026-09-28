"""Step 4 Bioactivity and Properties Prediction strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import BioactivityPredictionStrategy

try:
    from ..adapters.admet_ai import admet_ai_cli_options
    from ..adapters.deeppk import deeppk_bioactivity_options
except (ImportError, ValueError):
    from adapters.admet_ai import admet_ai_cli_options
    from adapters.deeppk import deeppk_bioactivity_options

logger = logging.getLogger(__name__)


class EnsembleBioactivityStrategy(BioactivityPredictionStrategy):
    """Step 4 via ``funsuite bioactivity``: ADMET-AI physicochemical/ADMET profile, Deep-PK
    endpoints and PIKAChU molecular weight per predicted SMILES.

    ``config["admet_ai"]`` (the ``step4.admet_ai:`` section of ``config/config.yaml``) is
    forwarded: ``enabled: false`` passes ``--skip-admet-ai`` so ``admet_predict`` is not called
    and only the PIKAChU molecular weight is computed. ``config["deeppk"]`` (the ``deeppk:``
    section) becomes ``--deeppk-*`` flags; ``enabled: false`` passes ``--skip-deeppk`` so no
    SMILES is sent to the Deep-PK web service.
    """

    name: str = "ensemble"

    def predict_bioactivity(
        self,
        structures_json: Path,
        classification_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        cfg = config or {}
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "bioactivity",
            str(structures_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
        ]
        cmd.extend(admet_ai_cli_options(cfg.get("admet_ai") or {}))
        cmd.extend(deeppk_bioactivity_options(cfg.get("deeppk") or {}))

        logger.info(f"[EnsembleBioactivityStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv
