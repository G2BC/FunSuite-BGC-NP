"""Strategies for interchangeable pipeline algorithms in FunSuite-BGC-NP."""

from __future__ import annotations

from .base import (
    BioactivityPredictionStrategy,
    ChemicalClassificationStrategy,
    MiningStrategy,
    StructurePredictionStrategy,
)
from .bioactivity_strategies import (
    ChempropBioactivityStrategy,
    EnsembleBioactivityStrategy,
)
from .classification_strategies import (
    BgcMacClassificationStrategy,
    ChemOntClassificationStrategy,
    NPClassifierClassificationStrategy,
)
from .mining_strategies import (
    ConsensusMiningStrategy,
    SingleToolMiningStrategy,
)
from .structure_strategies import (
    EnsembleStructureStrategy,
    MasprStructureStrategy,
    RaichuStructureStrategy,
)

__all__ = [
    "MiningStrategy",
    "StructurePredictionStrategy",
    "ChemicalClassificationStrategy",
    "BioactivityPredictionStrategy",
    "ConsensusMiningStrategy",
    "SingleToolMiningStrategy",
    "EnsembleStructureStrategy",
    "RaichuStructureStrategy",
    "MasprStructureStrategy",
    "BgcMacClassificationStrategy",
    "NPClassifierClassificationStrategy",
    "ChemOntClassificationStrategy",
    "EnsembleBioactivityStrategy",
    "ChempropBioactivityStrategy",
]
