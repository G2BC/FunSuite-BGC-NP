"""Step 2 Chemical Structure Prediction strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import StructurePredictionStrategy

logger = logging.getLogger(__name__)


class EnsembleStructureStrategy(StructurePredictionStrategy):
    """Ensemble structure prediction strategy merging MASPR, RAIChU, and rule-based algorithms."""

    name: str = "ensemble"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "structure",
            str(consolidated_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            "ensemble",
        ]

        logger.info(f"[EnsembleStructureStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv


class RaichuStructureStrategy(StructurePredictionStrategy):
    """RAIChU enzymatic combinatorial structure assembly strategy."""

    name: str = "raichu"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "structure",
            str(consolidated_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            "raichu",
        ]

        logger.info(f"[RaichuStructureStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv


class MasprStructureStrategy(StructurePredictionStrategy):
    """MASPR deep learning SMILES prediction strategy."""

    name: str = "maspr"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "funsuite",
            "structure",
            str(consolidated_json),
            "--output",
            str(output_json),
            "--output-tsv",
            str(output_tsv),
            "--engine",
            "maspr",
        ]

        logger.info(f"[MasprStructureStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv

