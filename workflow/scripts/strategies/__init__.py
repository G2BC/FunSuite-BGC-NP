"""Strategies for interchangeable pipeline algorithms in FunSuite-BGC-NP."""

from __future__ import annotations

from .annotation_strategies import EnsembleAnnotationStrategy
from .base import (
    BgcAnnotateStrategy,
    BioactivityPredictionStrategy,
    ChemicalClassificationStrategy,
    MiningStrategy,
    StructurePredictionStrategy,
)
from .bioactivity_strategies import EnsembleBioactivityStrategy
from .classification_strategies import BgcMacClassificationStrategy
from .mining_strategies import ConsensusMiningStrategy
from .structure_strategies import (
    EnsembleStructureStrategy,
    MasprStructureStrategy,
    RaichuStructureStrategy,
)

__all__ = [
    "MiningStrategy",
    "BgcAnnotateStrategy",
    "StructurePredictionStrategy",
    "ChemicalClassificationStrategy",
    "BioactivityPredictionStrategy",
    "ConsensusMiningStrategy",
    "EnsembleAnnotationStrategy",
    "EnsembleStructureStrategy",
    "RaichuStructureStrategy",
    "MasprStructureStrategy",
    "BgcMacClassificationStrategy",
    "EnsembleBioactivityStrategy",
]
