"""Step 3 Chemical Classification strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import ChemicalClassificationStrategy

logger = logging.getLogger(__name__)


class BgcMacClassificationStrategy(ChemicalClassificationStrategy):
    """BGC-MAC / NPClassifier hierarchical natural product taxonomy strategy."""

    name: str = "bgc_mac"

    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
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

        logger.info(f"[BgcMacClassificationStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv


class ChemOntClassificationStrategy(ChemicalClassificationStrategy):
    """ChemOnt chemical taxonomy classification strategy."""

    name: str = "chemont"

    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        # ChemOnt mapping runs through classify interface
        return BgcMacClassificationStrategy().classify(
            structures_json=structures_json,
            output_json=output_json,
            output_tsv=output_tsv,
            config=config,
            log_file=log_file,
        )


class NPClassifierClassificationStrategy(ChemicalClassificationStrategy):
    """NPClassifier structural classification strategy."""

    name: str = "npclassifier"

    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        return BgcMacClassificationStrategy().classify(
            structures_json=structures_json,
            output_json=output_json,
            output_tsv=output_tsv,
            config=config,
            log_file=log_file,
        )

