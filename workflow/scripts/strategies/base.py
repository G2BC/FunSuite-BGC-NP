"""Base strategy interfaces for interchangeable pipeline stages in FunSuite-BGC-NP.

Implements the Strategy design pattern (GoF) allowing execution algorithms to
be selected dynamically at runtime via config/config.yaml rather than through
hardcoded branching in Snakemake rules or monolithic scripts.
"""

from __future__ import annotations

import logging
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

try:
    from ..adapters.base import cpus_options, log_dir_options, run_logged_command
except (ImportError, ValueError):
    from adapters.base import cpus_options, log_dir_options, run_logged_command

logger = logging.getLogger(__name__)


def run_step_command(
    cmd: list[str],
    *,
    name: str,
    timeout_key: str,
    config: dict[str, Any] | None,
    log_file: Path | None = None,
    threads: int | None = None,
) -> None:
    """Run a strategy's ``funsuite`` command, output appended to ``log_file`` (T88).

    ``config["timeout_min"]`` is the rule's ``timeouts.<timeout_key>`` value: it is forwarded as
    ``--timeout-min`` (the command bounds every program it runs by it) and the command itself is
    stopped past it, its whole process group killed, with an error naming the step and the key.
    Unset, the command applies its own default and no limit is added here. ``threads`` (the
    rule's) becomes ``--cpus``; ``None`` adds no flag, so the command uses every available CPU
    (T100). The command's run logs go to the directory of ``log_file`` (``--log-dir``, T129), so the
    rule leaves no ``logs/run-*`` in Snakemake's working directory. A non-zero exit raises
    ``CalledProcessError``.
    """
    cmd = [*cmd, *cpus_options(threads), *log_dir_options(log_file)]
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
    """Strategy interface for the consolidation of BGC Mining, selected by ``consolidation.strategy``."""

    name: str

    @abstractmethod
    def mine(
        self,
        sample_dir: Path,
        output_dir: Path,
        assembly: Path | None = None,
        gff: Path | None = None,
        sample_metadata: Mapping[str, str] | None = None,
        config: dict[str, Any] | None = None,
        threads: int | None = None,
        log_file: Path | None = None,
    ) -> Path:
        """Consolidate the mining tools' outputs of one sample; return its consolidated JSON.

        ``sample_dir`` is the sample's results directory (``results/<sample>``, holding one
        sub-directory per mining tool) and ``output_dir`` the consolidation's own directory
        (``results/<sample>/consolidated``, the ``bgc_consolidation`` rule's output). ``assembly``
        and ``gff`` locate the genome when it is not found from ``sample_dir``; ``sample_metadata``
        holds the sample sheet's ``organism`` / ``strain`` / ``taxonomy`` / ``tax_id`` values.
        ``config`` carries the rule's parameters (a key that is absent or ``None`` is not
        forwarded, so the command's own default applies) and ``timeout_min``
        (``timeouts.consolidation``); ``threads`` sizes the searches made inside the consolidation
        (``None``: every available CPU).
        """
        pass


class BgcAnnotateStrategy(ABC):
    """Strategy interface for BGC Annotate, selected by ``bgc_annotate.strategy`` (T265)."""

    name: str

    @abstractmethod
    def annotate(
        self,
        consolidated_json: Path,
        output_json: Path,
        annotators: Sequence[str],
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> Path:
        """Annotate the genes of the consolidated BGCs with ``annotators`` (the ``tools.bgc_annotate`` list; empty:
        no annotator runs and the report says so) and return the report ``output_json`` (``bgc_annotate.json``).

        ``config`` carries ``timeout_min`` (``timeouts.bgc_annotate``); ``threads`` is the rule's CPU allocation,
        forwarded as ``--cpus`` (``None``: every available CPU)."""
        pass


class GenePredictionStrategy(ABC):
    """Strategy interface for Step 0, Gene Prediction, selected by ``gene_prediction.strategy`` (T549, T552)."""

    name: str

    @abstractmethod
    def predict(
        self,
        input_path: Path,
        output_dir: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> Path:
        """Predict the genes of the one sequence of ``input_path`` (a sample folder with one GenBank or FASTA file, or that file) into
        ``output_dir`` and return the primary output (the candidates table until the intact-model gate, T551, exists).

        ``config`` carries ``timeout_min`` (``timeouts.gene_prediction``) and, when set, ``max_sequence_bp``; ``threads`` is the rule's CPU
        allocation, forwarded as ``--cpus`` (``None``: every available CPU)."""
        pass


class StructurePredictionStrategy(ABC):
    """Strategy interface for Chemical Structure."""

    name: str

    @abstractmethod
    def predict(
        self,
        consolidated_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        """Execute structure prediction strategy and return (output_json, output_tsv).

        ``threads`` is the rule's CPU allocation, forwarded as ``--cpus`` (``None``: the
        command's default, every available CPU)."""
        pass


class ChemicalClassificationStrategy(ABC):
    """Strategy interface for Chemical Classification."""

    name: str

    @abstractmethod
    def classify(
        self,
        structures_json: Path,
        output_json: Path,
        output_tsv: Path,
        config: dict[str, Any] | None = None,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        """Execute chemical classification strategy and return (output_json, output_tsv).

        ``threads`` is the rule's CPU allocation, forwarded as ``--cpus`` (``None``: the
        command's default, every available CPU)."""
        pass


class BioactivityPredictionStrategy(ABC):
    """Strategy interface for Bioactivity & Properties."""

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
        threads: int | None = None,
    ) -> tuple[Path, Path]:
        """Execute bioactivity prediction strategy and return (output_json, output_tsv).

        ``threads`` is the rule's CPU allocation, forwarded as ``--cpus`` (``None``: the
        command's default, every available CPU)."""
        pass

