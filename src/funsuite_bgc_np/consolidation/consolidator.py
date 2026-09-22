"""FunSuite consensus sweep: pure functional interval sweeping and mobilome linking.

This module provides pure, testable, and memory-optimized functional units for Step 1
consensus merging of fungal Biosynthetic Gene Cluster (BGC) predictions across an
ensemble of mining tools (antiSMASH, f-BGM, Starfish, CoreFinder, funsuite-pfamwin, FunBGCeX,
CASSIS, SMIPS, ICSBGC).

The merge procedure is FunSuite's own code, not a wrapper around any upstream
consolidation tool, and every consolidated record it produces carries
``method = "funsuite-heuristic:consensus-sweep"`` (:data:`CONSENSUS_SWEEP_METHOD`).

Key Features:
- Pure sweeping-window algorithm decoupled from file I/O and state mutations.
- Rigorous boundary span calculation (min start, max end) preserving individual tool predictions.
- Robust mobilome (Starfish Starship) proximity linking using a 50kb threshold.
- Deterministic consensus tiering (High/Medium/Low) based on ensemble tool agreement.
- Lossless provenance retention under the Zero Data Loss policy.
"""

from __future__ import annotations

from collections.abc import Generator, Sequence
from pathlib import Path

from .models import MobilomeContext, heuristic_method
from .ontology import calculate_interval_overlap
from .parsers.base import RawBGC, RawStarship

#: Provenance label written to ``ConsolidatedBGC.method`` for every record produced by
#: the FunSuite consensus sweep (see docs/data_dictionary.md §0).
CONSENSUS_SWEEP_METHOD = heuristic_method("consensus-sweep")


# =============================================================================
# Pure Consensus Merging Logic (FunSuite Sweeping Window)
# =============================================================================


def sweep_consensus_windows(
    intervals: Sequence[RawBGC],
    min_overlap_bp: int = 1,
    min_overlap_fraction: float = 0.0,
) -> list[list[RawBGC]]:
    """Group overlapping genomic intervals into discrete cluster components.

    Implements FunSuite's sweeping window algorithm over a collection of
    genomic predictions belonging to a single scaffold. Predictions are first
    sorted by their 1-based start coordinates (and break ties by end coordinates).
    The algorithm maintains a running maximum end coordinate for the active
    component and merges intervals if the overlap satisfies the threshold.

    Time Complexity:
        - Sorting: O(N log N) where N is the number of interval predictions on the scaffold.
        - Linear Sweeping Pass: O(N) single scan across the sorted intervals.
        - Overall Time Complexity: O(N log N) dominated by sorting.
        - Space Complexity: O(N) to store grouped components.

    Args:
        intervals: Sequence of RawBGC predictions on a single scaffold.
        min_overlap_bp: Minimum base pairs of overlap required to merge intervals
            (default: 1 bp).
        min_overlap_fraction: Optional minimum fractional overlap relative to the
            shorter interval (0.0 to 1.0, default: 0.0).

    Returns:
        A list of components, where each component is a non-empty list of
        overlapping RawBGC predictions.

    Raises:
        ValueError: If min_overlap_bp < 0 or min_overlap_fraction < 0.0.
    """
    if min_overlap_bp < 0:
        raise ValueError(f"min_overlap_bp must be non-negative, got {min_overlap_bp}")
    if not (0.0 <= min_overlap_fraction <= 1.0):
        raise ValueError(
            f"min_overlap_fraction must be between 0.0 and 1.0, got {min_overlap_fraction}"
        )

    if not intervals:
        return []

    # Sort intervals by start ascending, then end ascending
    sorted_intervals = sorted(intervals, key=lambda item: (item.start, item.end))

    components: list[list[RawBGC]] = []
    current_comp: list[RawBGC] = []
    curr_max_end = -1

    for bgc in sorted_intervals:
        if not current_comp:
            current_comp = [bgc]
            curr_max_end = bgc.end
            continue

        comp_start = min(b.start for b in current_comp)
        overlap = calculate_interval_overlap(comp_start, curr_max_end, bgc.start, bgc.end)
        is_overlapping = overlap >= min_overlap_bp

        if is_overlapping and min_overlap_fraction > 0.0:
            min_len = min(curr_max_end - comp_start + 1, bgc.end - bgc.start + 1)
            if min_len > 0 and (overlap / min_len) < min_overlap_fraction:
                is_overlapping = False

        if is_overlapping:
            current_comp.append(bgc)
            curr_max_end = max(curr_max_end, bgc.end)
        else:
            components.append(current_comp)
            current_comp = [bgc]
            curr_max_end = bgc.end

    if current_comp:
        components.append(current_comp)

    return components


def calculate_boundary_span(predictions: Sequence[RawBGC]) -> tuple[int, int]:
    """Calculate the outer bounding span for a group of merged BGC predictions.

    Time Complexity:
        O(M) where M is the number of predictions in the merged cluster.

    Args:
        predictions: A non-empty sequence of RawBGC predictions.

    Returns:
        A tuple of (max_start, max_end), representing the earliest start and
        furthest end coordinate observed across all tools.

    Raises:
        ValueError: If predictions sequence is empty.
    """
    if not predictions:
        raise ValueError("Cannot calculate boundary span for an empty set of predictions.")

    max_start = min(p.start for p in predictions)
    max_end = max(p.end for p in predictions)
    return max_start, max_end


def compute_consensus_tier(unique_tool_count: int) -> str:
    """Compute the consensus confidence tier from the count of distinct agreeing tools.

    Scoring Tiers:
        - "High": Predicted by 4 or more distinct tools.
        - "Medium": Predicted by 2 or 3 distinct tools.
        - "Low": Predicted by a single standalone tool.

    Time Complexity:
        O(1).

    Args:
        unique_tool_count: Number of unique tools supporting the cluster.

    Returns:
        Confidence tier string: "High", "Medium", or "Low".
    """
    if unique_tool_count >= 4:
        return "High"
    if unique_tool_count >= 2:
        return "Medium"
    return "Low"


# =============================================================================
# Pure Mobilome Proximity Linking
# =============================================================================


def link_starship_elements(
    scaffold: str,
    start: int,
    end: int,
    starships: Sequence[RawStarship],
    distance_cutoff: int = 50000,
) -> MobilomeContext:
    """Evaluate genomic proximity between a BGC and mobile Starship elements.

    Calculates the shortest distance between the BGC coordinates [start, end]
    and any candidate Starship element on the same scaffold. If the distance
    falls within the distance_cutoff (default 50,000 bp), the BGC is marked as
    starship-linked. Multiple candidate elements are ranked first by proximity
    and secondly by whether they carry annotated secondary metabolism cargo.

    Time Complexity:
        O(K log K) where K is the number of Starships on the target scaffold.

    Args:
        scaffold: Scaffold / contig identifier.
        start: BGC start coordinate (1-based inclusive).
        end: BGC end coordinate (1-based inclusive).
        starships: Sequence of all identified Starship elements in the genome.
        distance_cutoff: Maximum distance in base pairs for mobilome association
            (default: 50,000 bp).

    Returns:
        A populated MobilomeContext schema detailing association status, distance,
        element identifier, captain locus, and terminal inverted repeat boundaries.
    """
    candidates = [s for s in starships if s.scaffold == scaffold]
    if not candidates:
        return MobilomeContext(is_starship_linked=False, distance_to_bgc=-1)

    linked_ships: list[tuple[int, RawStarship]] = []
    for s in candidates:
        # Check direct coordinate overlap
        if start <= s.end and end >= s.start:
            dist = 0
        else:
            dist = min(abs(start - s.end), abs(s.start - end))

        if dist <= distance_cutoff:
            linked_ships.append((int(dist), s))

    if not linked_ships:
        return MobilomeContext(is_starship_linked=False, distance_to_bgc=-1)

    # Sort: closest distance first, then prefer elements carrying secondary metabolism cargo
    linked_ships.sort(
        key=lambda item: (
            item[0],
            0
            if (
                item[1].bgc_classes
                and any("unclassified" not in c.lower() for c in item[1].bgc_classes)
            )
            else 1,
        )
    )

    best_dist, best_ship = linked_ships[0]
    all_ids = [s.element_id for _, s in linked_ships]

    return MobilomeContext(
        is_starship_linked=True,
        element_id=", ".join(all_ids),
        captain_gene=best_ship.captain_locus,
        distance_to_bgc=best_dist,
        tir_boundaries=(best_ship.start, best_ship.end),
    )


# =============================================================================
# Memory-Efficient Streaming Parsers / Generators
# =============================================================================


def stream_tabular_rows(
    file_path: Path, delimiter: str = "\t"
) -> Generator[dict[str, str], None, None]:
    """Memory-efficient generator yielding dictionary rows from a delimited file.

    Avoids loading large files entirely into memory by streaming line by line.

    Args:
        file_path: Path to the TSV or CSV file.
        delimiter: Column delimiter (default: tab).

    Yields:
        Dictionary mapping column header to row value.
    """
    import csv

    if not file_path.is_file() or file_path.stat().st_size == 0:
        return

    with open(file_path, encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh, delimiter=delimiter)
        for row in reader:
            if row:
                yield {k.strip(): (v.strip() if v else "") for k, v in row.items() if k}
