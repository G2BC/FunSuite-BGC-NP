"""BGC Data Consolidation Engine for FungiBGC-View (Step 1 Consensus Merging)."""

from .etl import ConsolidationEngine, consolidate_sample
from .genome_io import (
    GenomeSources,
    create_records_from_fasta_gff,
    export_cluster_genbanks,
    export_consolidated_genbank,
    extract_comprehensive_gene_annotations,
    load_or_synthesize_genome_records,
    resolve_sample_genome_sources,
)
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
    "AntiSMASHParser",
    "BaseParser",
    "CASSISParser",
    "ConsensusMerger",
    "ConsolidatedBGC",
    "ConsolidatedSampleReport",
    "ConsolidationEngine",
    "CoreFinderParser",
    "FBGMParser",
    "FunBGCeXParser",
    "GeneFeature",
    "GenomeSources",
    "ICSBGCParser",
    "MobilomeContext",
    "RawBGC",
    "RawStarship",
    "SMIPSParser",
    "StarfishParser",
    "TOUCANParser",
    "ToolEvidence",
    "calculate_interval_overlap",
    "consolidate_sample",
    "create_records_from_fasta_gff",
    "export_consolidated_genbank",
    "extract_comprehensive_gene_annotations",
    "find_parser_for_tool",
    "load_all_parsers",
    "load_or_synthesize_genome_records",
    "resolve_sample_genome_sources",
    "standardize_product_class",
    "standardize_scaffold_name",
    "synthesize_consensus_class",
]

