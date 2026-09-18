"""Central factory for Tool Adapters and Pipeline Strategies in FunSuite-BGC-NP.

Implements the Factory design pattern (GoF) to centralize instantiation of
external tool adapters and interchangeable strategy algorithms. Adding a new tool
or algorithmic method only requires registering it here, without altering declarative
Snakemake rules or pipeline orchestration scripts.
"""

from __future__ import annotations

import logging
from typing import Type

try:
    from .adapters import (
        AntiSmashAdapter,
        BigScapeAdapter,
        CassisAdapter,
        CoreFinderAdapter,
        FbgmAdapter,
        FunBgcExAdapter,
        IcsBgcAdapter,
        MibigBlastAdapter,
        RaichuAdapter,
        SmipsAdapter,
        StarfishAdapter,
        ToolAdapter,
        ToucanAdapter,
    )
    from .strategies import (
        BgcMacClassificationStrategy,
        BioactivityPredictionStrategy,
        ChemicalClassificationStrategy,
        ChemOntClassificationStrategy,
        ChempropBioactivityStrategy,
        ConsensusMiningStrategy,
        EnsembleBioactivityStrategy,
        EnsembleStructureStrategy,
        MasprStructureStrategy,
        MiningStrategy,
        NPClassifierClassificationStrategy,
        RaichuStructureStrategy,
        SingleToolMiningStrategy,
        StructurePredictionStrategy,
    )
except (ImportError, ValueError):
    from adapters import (
        AntiSmashAdapter,
        BigScapeAdapter,
        CassisAdapter,
        CoreFinderAdapter,
        FbgmAdapter,
        FunBgcExAdapter,
        IcsBgcAdapter,
        MibigBlastAdapter,
        RaichuAdapter,
        SmipsAdapter,
        StarfishAdapter,
        ToolAdapter,
        ToucanAdapter,
    )
    from strategies import (
        BgcMacClassificationStrategy,
        BioactivityPredictionStrategy,
        ChemicalClassificationStrategy,
        ChemOntClassificationStrategy,
        ChempropBioactivityStrategy,
        ConsensusMiningStrategy,
        EnsembleBioactivityStrategy,
        EnsembleStructureStrategy,
        MasprStructureStrategy,
        MiningStrategy,
        NPClassifierClassificationStrategy,
        RaichuStructureStrategy,
        SingleToolMiningStrategy,
        StructurePredictionStrategy,
    )

logger = logging.getLogger(__name__)


class ToolAdapterFactory:
    """Factory for instantiating external bioinformatics tool adapters."""

    _adapters: dict[str, Type[ToolAdapter]] = {
        "antismash": AntiSmashAdapter,
        "bigscape": BigScapeAdapter,
        "cassis": CassisAdapter,
        "smips": SmipsAdapter,
        "corefinder": CoreFinderAdapter,
        "fbgm": FbgmAdapter,
        "funbgcex": FunBgcExAdapter,
        "icsbgc": IcsBgcAdapter,
        "mibig_blast": MibigBlastAdapter,
        "raichu": RaichuAdapter,
        "starfish": StarfishAdapter,
        "toucan": ToucanAdapter,
    }

    @classmethod
    def register(cls, name: str, adapter_cls: Type[ToolAdapter]) -> None:
        """Register a new external tool adapter class."""
        cls._adapters[name.lower().strip()] = adapter_cls
        logger.info(f"Registered tool adapter '{name}' -> {adapter_cls.__name__}")

    @classmethod
    def get_adapter(cls, name: str) -> ToolAdapter:
        """Instantiate and return the requested tool adapter by canonical name."""
        key = name.lower().strip()
        adapter_cls = cls._adapters.get(key)
        if not adapter_cls:
            available = ", ".join(sorted(cls._adapters.keys()))
            raise ValueError(
                f"Unknown tool adapter '{name}'. Available registered tools: [{available}]"
            )
        return adapter_cls()

    @classmethod
    def list_tools(cls) -> list[str]:
        """Return sorted list of all registered tool adapter names."""
        return sorted(cls._adapters.keys())

    @classmethod
    def list_adapters(cls) -> list[str]:
        """Alias for list_tools returning sorted list of registered tool adapter names."""
        return cls.list_tools()


class StrategyFactory:
    """Factory for instantiating pipeline stage strategies."""

    _mining_strategies: dict[str, Type[MiningStrategy]] = {
        "consensus": ConsensusMiningStrategy,
        "single": SingleToolMiningStrategy,
        "single_tool": SingleToolMiningStrategy,
    }

    _structure_strategies: dict[str, Type[StructurePredictionStrategy]] = {
        "ensemble": EnsembleStructureStrategy,
        "raichu": RaichuStructureStrategy,
        "maspr": MasprStructureStrategy,
    }

    _classification_strategies: dict[str, Type[ChemicalClassificationStrategy]] = {
        "bgc_mac": BgcMacClassificationStrategy,
        "npclassifier": NPClassifierClassificationStrategy,
        "chemont": ChemOntClassificationStrategy,
    }

    _bioactivity_strategies: dict[str, Type[BioactivityPredictionStrategy]] = {
        "ensemble": EnsembleBioactivityStrategy,
        "chemprop": ChempropBioactivityStrategy,
    }

    @classmethod
    def get_mining_strategy(cls, name: str = "consensus") -> MiningStrategy:
        key = name.lower().strip()
        strat_cls = cls._mining_strategies.get(key)
        if not strat_cls:
            available = ", ".join(sorted(cls._mining_strategies.keys()))
            raise ValueError(
                f"Unknown mining strategy '{name}'. Available: [{available}]"
            )
        return strat_cls()

    @classmethod
    def get_structure_strategy(cls, engine: str = "ensemble") -> StructurePredictionStrategy:
        key = engine.lower().strip()
        strat_cls = cls._structure_strategies.get(key)
        if not strat_cls:
            available = ", ".join(sorted(cls._structure_strategies.keys()))
            raise ValueError(
                f"Unknown structure engine strategy '{engine}'. Available: [{available}]"
            )
        return strat_cls()

    @classmethod
    def get_classification_strategy(cls, method: str = "bgc_mac") -> ChemicalClassificationStrategy:
        key = method.lower().strip()
        strat_cls = cls._classification_strategies.get(key)
        if not strat_cls:
            available = ", ".join(sorted(cls._classification_strategies.keys()))
            raise ValueError(
                f"Unknown chemical classification strategy '{method}'. Available: [{available}]"
            )
        return strat_cls()

    @classmethod
    def get_bioactivity_strategy(cls, model: str = "ensemble") -> BioactivityPredictionStrategy:
        key = model.lower().strip()
        strat_cls = cls._bioactivity_strategies.get(key)
        if not strat_cls:
            available = ", ".join(sorted(cls._bioactivity_strategies.keys()))
            raise ValueError(
                f"Unknown bioactivity prediction strategy '{model}'. Available: [{available}]"
            )
        return strat_cls()
