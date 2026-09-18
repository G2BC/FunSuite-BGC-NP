"""Step 4 Bioactivity and Properties Prediction strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import BioactivityPredictionStrategy

logger = logging.getLogger(__name__)


class EnsembleBioactivityStrategy(BioactivityPredictionStrategy):
    """Ensemble bioactivity & ADMET property prediction strategy."""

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

        logger.info(f"[EnsembleBioactivityStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv


class ChempropBioactivityStrategy(BioactivityPredictionStrategy):
    """Deep learning Chemprop message-passing bioactivity prediction strategy."""

    name: str = "chemprop"

    def predict_bioactivity(
        self,
        structures_json: Path,
        classification_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        # Chemprop execution delegates through bioactivity runner
        return EnsembleBioactivityStrategy().predict_bioactivity(
            structures_json=structures_json,
            classification_json=classification_json,
            output_json=output_json,
            output_tsv=output_tsv,
            config=config,
            log_file=log_file,
        )

