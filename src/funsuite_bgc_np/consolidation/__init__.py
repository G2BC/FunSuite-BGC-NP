"""BGC Data Consolidation Engine for FungiBGC-View (Step 1 Consensus Merging)."""

from .etl import ConsolidationEngine, consolidate_sample
from .merger import ConsensusMerger
from .models import (
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneFeature,
    MobilomeContext,
    ToolEvidence,
)
from .ontology import (
    calculate_interval_overlap,
    standardize_product_class,
    standardize_scaffold_name,
    synthesize_consensus_class,
)
from .parsers import (
    AntiSMASHParser,
    BaseParser,
    CASSISParser,
    CoreFinderParser,
    FBGMParser,
    FunBGCeXParser,
    ICSBGCParser,
    RawBGC,
    RawStarship,
    SMIPSParser,
    StarfishParser,
    TOUCANParser,
    find_parser_for_tool,
    load_all_parsers,
)

__all__ = [
    "ConsolidationEngine",
    "consolidate_sample",
    "ConsensusMerger",
    "ConsolidatedBGC",
    "ConsolidatedSampleReport",
    "GeneFeature",
    "MobilomeContext",
    "ToolEvidence",
    "calculate_interval_overlap",
    "standardize_product_class",
    "standardize_scaffold_name",
    "synthesize_consensus_class",
    "BaseParser",
    "RawBGC",
    "RawStarship",
    "AntiSMASHParser",
    "CoreFinderParser",
    "FBGMParser",
    "TOUCANParser",
    "FunBGCeXParser",
    "SMIPSParser",
    "CASSISParser",
    "ICSBGCParser",
    "StarfishParser",
    "load_all_parsers",
    "find_parser_for_tool",
]

