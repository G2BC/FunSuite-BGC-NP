"""BGC Data Consolidation Engine for FungiBGC-View (Step 1 Consensus Merging)."""

from .consolidator import (
    Consolidator,
    calculate_boundary_span,
    compute_consensus_tier,
    link_starship_elements,
    stream_tabular_rows,
    sweep_combgc_windows,
)
from .etl import ConsolidationEngine, consolidate_sample
from .genome_io import (
    GenomeSources,
    create_records_from_fasta_gff,
    export_cluster_genbanks,
    export_consolidated_genbank,
    extract_comprehensive_gene_annotations,
    extract_taxonomic_metadata,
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
    "Consolidator",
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
    "calculate_boundary_span",
    "calculate_interval_overlap",
    "compute_consensus_tier",
    "consolidate_sample",
    "create_records_from_fasta_gff",
    "export_consolidated_genbank",
    "extract_comprehensive_gene_annotations",
    "extract_taxonomic_metadata",
    "find_parser_for_tool",
    "link_starship_elements",
    "load_all_parsers",
    "load_or_synthesize_genome_records",
    "resolve_sample_genome_sources",
    "standardize_product_class",
    "standardize_scaffold_name",
    "stream_tabular_rows",
    "sweep_combgc_windows",
    "synthesize_consensus_class",
]

