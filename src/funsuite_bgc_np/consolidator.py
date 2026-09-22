"""Top-level facade for the Step 1 FunSuite Consensus Merger."""

from .consolidation.consolidator import (
    CONSENSUS_SWEEP_METHOD,
    calculate_boundary_span,
    compute_consensus_tier,
    link_starship_elements,
    stream_tabular_rows,
    sweep_consensus_windows,
)
from .consolidation.etl import ConsolidationEngine, consolidate_sample

__all__ = [
    "CONSENSUS_SWEEP_METHOD",
    "ConsolidationEngine",
    "calculate_boundary_span",
    "compute_consensus_tier",
    "consolidate_sample",
    "link_starship_elements",
    "stream_tabular_rows",
    "sweep_consensus_windows",
]
