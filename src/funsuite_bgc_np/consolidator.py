"""Top-level facade for Step 1 BGC Consensus Consolidator."""

from .consolidation.consolidator import (
    Consolidator,
    calculate_boundary_span,
    compute_consensus_tier,
    link_starship_elements,
    stream_tabular_rows,
    sweep_combgc_windows,
)
from .consolidation.etl import ConsolidationEngine, consolidate_sample

__all__ = [
    "Consolidator",
    "ConsolidationEngine",
    "calculate_boundary_span",
    "compute_consensus_tier",
    "consolidate_sample",
    "link_starship_elements",
    "stream_tabular_rows",
    "sweep_combgc_windows",
]

