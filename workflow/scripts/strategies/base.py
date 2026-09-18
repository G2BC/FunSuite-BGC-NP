"""Base strategy interfaces for interchangeable pipeline stages in FunSuite-BGC-NP.

Implements the Strategy design pattern (GoF) allowing execution algorithms to
be selected dynamically at runtime via config/config.yaml rather than through
hardcoded branching in Snakemake rules or monolithic scripts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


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

