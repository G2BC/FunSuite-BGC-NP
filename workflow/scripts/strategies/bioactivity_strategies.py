"""Bioactivity & Properties prediction strategies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import run_step_command, BioactivityPredictionStrategy

try:
    from ..adapters.admet_ai import admet_ai_cli_options
    from ..adapters.deeppk import deeppk_bioactivity_options
except (ImportError, ValueError):
    from adapters.admet_ai import admet_ai_cli_options
    from adapters.deeppk import deeppk_bioactivity_options

logger = logging.getLogger(__name__)


class EnsembleBioactivityStrategy(BioactivityPredictionStrategy):
    """Bioactivity & Properties via ``funsuite bioactivity-properties``: ADMET-AI physicochemical/ADMET profile, Deep-PK
    endpoints and PIKAChU molecular weight per predicted SMILES.

    ``config["admet_ai"]`` (the ``bioactivity_properties.admet_ai:`` section of ``config/config.yaml``) is
    forwarded: ``enabled: false`` passes ``--skip-admet-ai`` so ``admet_predict`` is not called
    and only the PIKAChU molecular weight is computed. Deep-PK is opt-in (T95): only
    ``config["deeppk"]`` (the ``deeppk:`` section) with ``enabled: true`` passes ``--deeppk``
    followed by its ``--deeppk-*`` flags; otherwise no flag is passed and no SMILES is sent to
    the Deep-PK web service.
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
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        cfg = config or {}
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "bioactivity-properties",
            str(structures_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
        ]
        cmd.extend(admet_ai_cli_options(cfg.get("admet_ai") or {}))
        cmd.extend(deeppk_bioactivity_options(cfg.get("deeppk") or {}))

        run_step_command(cmd, name="EnsembleBioactivityStrategy", timeout_key="bioactivity_properties", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv
