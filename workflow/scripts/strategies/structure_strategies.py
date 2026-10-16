"""Step 2 Chemical Structure Prediction strategies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .base import run_step_command, StructurePredictionStrategy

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
        threads: int | None = None,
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

        run_step_command(cmd, name="EnsembleStructureStrategy", timeout_key="step2", config=config, log_file=log_file, threads=threads)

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
        threads: int | None = None,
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

        run_step_command(cmd, name="RaichuStructureStrategy", timeout_key="step2", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv


class MasprStructureStrategy(StructurePredictionStrategy):
    """A-domain substrates from upstream MASPR, no RAIChU synthesis (T37, T190).

    Runs ``funsuite structure --engine maspr``: every A domain the structure route allows (the NRPS assembly
    line that passed gates G1 to G6, the NRPS-like cores; T233) is answered by upstream's predictor
    (``maspr_server.py``'s route function), called in-process by a batch driver in the ``funsuite-maspr``
    helper environment named by ``config["maspr_env"]`` / ``$FUNSUITE_MASPR_ENV`` (no server, no port);
    AT domains keep their antiSMASH values.
    ``config["maspr_k"]`` and ``config["maspr_flank"]`` are forwarded; the driver runs under
    ``timeouts.step2``. ``config["maspr_startup_timeout"]`` (the wait for the server that no
    longer exists) was removed in T190 and is refused.
    """

    name: str = "maspr"

    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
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
        if cfg.get("maspr_startup_timeout") is not None:
            raise ValueError(
                "step2.maspr_startup_timeout was removed in T190: MASPR no longer runs a server, so "
                "there is no start-up to wait for; upstream's predictor is called by a batch driver "
                "process in the funsuite-maspr environment. Drop the key: the driver run is bounded "
                "by timeouts.step2 (--timeout-min)."
            )
        if cfg.get("maspr_env"):
            cmd += ["--maspr-env", str(cfg["maspr_env"])]
        if cfg.get("maspr_k") is not None:
            cmd += ["--maspr-k", str(cfg["maspr_k"])]
        if cfg.get("maspr_flank") is not None:
            cmd += ["--maspr-flank", str(cfg["maspr_flank"])]

        run_step_command(cmd, name="MasprStructureStrategy", timeout_key="step2", config=config, log_file=log_file, threads=threads)

        return output_json, output_tsv

