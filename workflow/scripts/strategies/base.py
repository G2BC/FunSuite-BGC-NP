"""Base strategy interfaces for interchangeable pipeline stages in FunSuite-BGC-NP.

Implements the Strategy design pattern (GoF) allowing execution algorithms to
be selected dynamically at runtime via config/config.yaml rather than through
hardcoded branching in Snakemake rules or monolithic scripts.
"""

from __future__ import annotations

import logging
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

try:
    from ..adapters.base import run_logged_command
except (ImportError, ValueError):
    from adapters.base import run_logged_command

logger = logging.getLogger(__name__)


def run_step_command(
    cmd: list[str],
    *,
    name: str,
    timeout_key: str,
    config: dict[str, Any] | None,
    log_file: Path | None = None,
) -> None:
    """Run a strategy's ``funsuite`` command, output appended to ``log_file`` (T88).

    ``config["timeout_min"]`` is the rule's ``timeouts.<timeout_key>`` value: it is forwarded as
    ``--timeout-min`` (the command bounds every program it runs by it) and the command itself is
    stopped past it, its whole process group killed, with an error naming the step and the key.
    Unset, the command applies its own default and no limit is added here. A non-zero exit
    raises ``CalledProcessError``.
    """
    timeout_min = (config or {}).get("timeout_min")
    if timeout_min is not None:
        cmd = [*cmd, "--timeout-min", str(timeout_min)]
    logger.info(f"[{name}] Executing: {' '.join(str(c) for c in cmd)}")
    returncode = run_logged_command(
        cmd, name=name, log_file=log_file, timeout_min=timeout_min, timeout_key=timeout_key
    )
    if returncode != 0:
        raise subprocess.CalledProcessError(returncode, cmd)


class MiningStrategy(ABC):
    """Strategy interface for Step 1 BGC Identification and Consolidation."""

    name: str

    @abstractmethod
    def mine(
        self,
        genome_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        threads: int = 1,
        log_file: Path | None = None,
    ) -> Path:
        """Execute BGC mining strategy and return path to consolidated JSON."""
        pass


class StructurePredictionStrategy(ABC):
    """Strategy interface for Step 2 Chemical Structure Prediction."""

    name: str

    @abstractmethod
    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        """Execute structure prediction strategy and return (output_json, output_tsv)."""
        pass


class ChemicalClassificationStrategy(ABC):
    """Strategy interface for Step 3 Chemotaxonomy Classification."""

    name: str

    @abstractmethod
    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        """Execute chemical classification strategy and return (output_json, output_tsv)."""
        pass


class BioactivityPredictionStrategy(ABC):
    """Strategy interface for Step 4 Bioactivity & ADMET Prediction."""

    name: str

    @abstractmethod
    def predict_bioactivity(
        self,
        structures_json: Path,
        classification_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
    ) -> tuple[Path, Path]:
        """Execute bioactivity prediction strategy and return (output_json, output_tsv)."""
        pass

