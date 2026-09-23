"""Step 2 Chemical Structure Prediction strategies."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

from .base import StructurePredictionStrategy

logger = logging.getLogger(__name__)


class EnsembleStructureStrategy(StructurePredictionStrategy):
    """Default Step 2: antiSMASH harvest, Stachelhaus-NN for uncalled A domains, RAIChU, BGC-MAP.

    MASPR is not part of the ensemble run itself; its calls enter it through
    ``funsuite structure --maspr-output <funsuite maspr JSON>`` (see the ``maspr`` strategy).
    """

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
    """A-domain substrates from the upstream MASPR server, no RAIChU synthesis (T37).

    Runs ``funsuite structure --engine maspr``: every A domain of every Tier A BGC is sent to
    the upstream ``maspr_server.py`` (launched with the ``funsuite-maspr`` helper environment
    named by ``config["maspr_env"]`` / ``$FUNSUITE_MASPR_ENV``); AT domains keep their antiSMASH
    values. ``config["maspr_k"]``, ``config["maspr_flank"]`` and ``config["maspr_startup_timeout"]`` are forwarded.
    """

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
        cfg = config or {}
        if cfg.get("maspr_env"):
            cmd += ["--maspr-env", str(cfg["maspr_env"])]
        if cfg.get("maspr_k") is not None:
            cmd += ["--maspr-k", str(cfg["maspr_k"])]
        if cfg.get("maspr_flank") is not None:
            cmd += ["--maspr-flank", str(cfg["maspr_flank"])]
        if cfg.get("maspr_startup_timeout") is not None:
            cmd += ["--maspr-startup-timeout", str(cfg["maspr_startup_timeout"])]

        logger.info(f"[MasprStructureStrategy] Executing: {' '.join(cmd)}")
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
        else:
            subprocess.run(cmd, check=True)

        return output_json, output_tsv

