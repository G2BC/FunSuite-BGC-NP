"""FunSuite consensus sweep: pure functional interval sweeping and captain proximity.

This module provides pure, testable, and memory-optimized functional units for Step 1
consensus merging of fungal Biosynthetic Gene Cluster (BGC) predictions across an
ensemble of mining tools (antiSMASH, f-BGM, Starfish, CoreFinder, FunBGCeX, CASSIS, SMIPS,
ICSBGC).

The merge procedure is FunSuite's own code, not a wrapper around any upstream
consolidation tool, and every consolidated record it produces carries
``method = "funsuite-heuristic:consensus-sweep"`` (:data:`CONSENSUS_SWEEP_METHOD`).

Key Features:
- Pure sweeping-window algorithm decoupled from file I/O and state mutations.
- Rigorous boundary span calculation (min start, max end) preserving individual tool predictions.
- Distance from each BGC to the nearest starfish candidate captain on its contig, kept only
  within a configurable threshold (``captain_max_distance_bp``, default 1000), with the captain's
  orientation against the BGC's first gene
  (``method = "funsuite-heuristic:captain-proximity"``, :data:`CAPTAIN_PROXIMITY_METHOD`);
  never a Starship link, since a single-genome run delimits no element.
- Deterministic consensus tiering (High/Medium/Low) based on ensemble tool agreement.
- Lossless provenance retention under the Zero Data Loss policy.
"""

from __future__ import annotations

from collections.abc import Generator, Sequence
from pathlib import Path
from typing import Literal

from ..defaults import TOOL_DEFAULTS
from .models import CaptainProximity, GeneFeature, StarfishCaptain, heuristic_method
from .ontology import calculate_interval_overlap
from .parsers.base import RawBGC

#: Provenance label written to ``ConsolidatedBGC.method`` for every record produced by
#: the FunSuite consensus sweep (see docs/data_dictionary.md §0).
CONSENSUS_SWEEP_METHOD = heuristic_method("consensus-sweep")
#: Provenance label of ``MobilomeContext.nearest_captain`` (see docs/data_dictionary.md §4).
CAPTAIN_PROXIMITY_METHOD = heuristic_method("captain-proximity")
#: Distinct tools a consolidated BGC needs for each consensus confidence tier (``tier_summary`` of
#: the report): "High" from this many, "Medium" from this many, "Low" below. The one place these
#: numbers live: :func:`compute_consensus_tier` applies them and a web job records them (T126,
#: ``metadata.parameters``). No option changes them.
CONSENSUS_TIER_MIN_TOOLS: dict[str, int] = {"High": 4, "Medium": 2}


# =============================================================================
# Pure Consensus Merging Logic (FunSuite Sweeping Window)
# =============================================================================


def sweep_consensus_windows(
    intervals: Sequence[RawBGC],
    min_overlap_bp: int = TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
    min_overlap_fraction: float = TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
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
            (default: ``TOOL_DEFAULTS["consolidation"]["min_overlap_bp"]``, 1 bp).
        min_overlap_fraction: Optional minimum fractional overlap relative to the
            shorter interval (0.0 to 1.0; default:
            ``TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"]``, 0.0).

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

    Scoring Tiers (:data:`CONSENSUS_TIER_MIN_TOOLS`):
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
    if unique_tool_count >= CONSENSUS_TIER_MIN_TOOLS["High"]:
        return "High"
    if unique_tool_count >= CONSENSUS_TIER_MIN_TOOLS["Medium"]:
        return "Medium"
    return "Low"


# =============================================================================
# Pure Mobilome Proximity
# =============================================================================


def validate_captain_max_distance_bp(value: object) -> int:
    """``value`` as the captain distance threshold: a whole number of bp, ``0`` or more.

    Raises ``ValueError`` naming the setting for anything else (a negative number, a float, a
    string, a bool), so a wrong value stops a run before any tool result is read instead of
    silently reporting every captain or none.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"captain_max_distance_bp must be a whole number of bp, 0 or more, got {value!r}")
    return value


def _gap_bp(start: int, end: int, other_start: int, other_end: int) -> int:
    """Bases between two 1-based inclusive intervals: ``0`` when they overlap or touch."""
    if calculate_interval_overlap(start, end, other_start, other_end) > 0:
        return 0
    return max(start, other_start) - min(end, other_end) - 1


def first_bgc_gene(captain: StarfishCaptain, genes: Sequence[GeneFeature]) -> GeneFeature | None:
    """The first gene of a BGC as ``captain`` meets it: the one reached first walking from the
    captain into the BGC (T192).

    That is the gene of ``genes`` (the consolidated genes of the BGC, all on the captain's contig)
    nearest the captain by the gap measure of ``distance_bp`` (``0`` when they overlap or touch),
    ties to the lower start, then to the locus tag. For a captain left of the BGC it is the BGC's
    lowest-start gene, for a captain right of it the gene that ends last. The captain's own gene
    (the locus tag ``captain.gene_id``, or the very same coordinates) is never the first gene: a
    captain inside the BGC is not its own reference. ``None`` when there is no other gene.

    This is the ONE place the reading of "first gene" lives. The user confirmed it on 2026-10-06
    ("the BGC gene nearest the captain"); the other reading of the words, the gene with the lowest
    start whatever side the captain is on, gives the same gene only for a captain left of the BGC.
    """
    best: tuple[tuple[int, int, str], GeneFeature] | None = None
    for gene in genes:
        if gene.locus_tag == captain.gene_id or (gene.start, gene.end) == (captain.start, captain.end):
            continue
        key = (_gap_bp(captain.start, captain.end, gene.start, gene.end), gene.start, gene.locus_tag)
        if best is None or key < best[0]:
            best = (key, gene)
    return best[1] if best else None


def captain_strand_relation(
    captain_strand: int, gene: GeneFeature | None
) -> Literal["same", "opposite", "undetermined"]:
    """``"same"`` when the captain and ``gene`` are on one strand, ``"opposite"`` when not.

    ``"undetermined"`` when there is no gene or its strand is not recorded (``0``, T176 / T183):
    an unrecorded strand is never read as forward, so it is never "same" by default.
    """
    if gene is None or gene.strand not in (1, -1) or captain_strand not in (1, -1):
        return "undetermined"
    return "same" if gene.strand == captain_strand else "opposite"


def _placed_captains(
    scaffold: str, start: int, end: int, captains: Sequence[StarfishCaptain]
) -> list[tuple[tuple[int, bool, int, int, str], StarfishCaptain, str]]:
    """Every captain of ``captains`` on ``scaffold`` with its place against the BGC ``[start, end]``.

    One entry per captain, in coordinate order (start, end, gene id): ``(key, captain, side)``, where
    ``key = (distance_bp, side != "overlaps", start, end, gene_id)`` is what picks the nearest (the
    smallest key) and ``key[0]`` is the distance. ``side`` is ``"overlaps"`` when the intervals
    overlap, else ``"3prime"`` when the BGC lies downstream of the captain (higher coordinates for a
    ``+1`` captain, lower for a ``-1`` one), else ``"5prime"``.
    """
    placed = []
    for captain in captains:
        if captain.contig != scaffold:
            continue
        distance = _gap_bp(start, end, captain.start, captain.end)
        if distance == 0 and calculate_interval_overlap(start, end, captain.start, captain.end) > 0:
            side = "overlaps"
        else:
            downstream = start > captain.end if captain.strand == 1 else end < captain.start
            side = "3prime" if downstream else "5prime"
        placed.append(((distance, side != "overlaps", captain.start, captain.end, captain.gene_id), captain, side))
    placed.sort(key=lambda item: (item[1].start, item[1].end, item[1].gene_id))
    return placed


def _proximity_record(
    captain: StarfishCaptain, distance: int, side: str, genes: Sequence[GeneFeature]
) -> CaptainProximity:
    """The :class:`CaptainProximity` of one captain: its place and its orientation against the BGC's first gene."""
    first = first_bgc_gene(captain, genes)
    return CaptainProximity(
        gene_id=captain.gene_id,
        captain_family=captain.captain_family,
        contig=captain.contig,
        distance_bp=distance,
        bgc_side=side,
        captain_strand=captain.strand,
        first_gene_id=first.locus_tag if first else None,
        first_gene_strand=first.strand if first and first.strand in (1, -1) else None,
        strand_relation=captain_strand_relation(captain.strand, first),
        method=CAPTAIN_PROXIMITY_METHOD,
    )


def captain_proximities(
    scaffold: str,
    start: int,
    end: int,
    captains: Sequence[StarfishCaptain],
    genes: Sequence[GeneFeature] = (),
) -> list[CaptainProximity]:
    """The distance, side and orientation to the BGC of EVERY starfish captain on its contig (T632, board decision 74).

    One :class:`CaptainProximity` for each captain whose ``contig`` equals ``scaffold``, in
    coordinate order (start, end, gene id), whatever its distance: ``captain_max_distance_bp`` is
    the filter of :func:`nearest_captain_proximity` alone and decides nothing here. A record is
    computed exactly as the nearest captain's is (same distance, side and first gene, same
    ``method``), so the nearest captain's record is one entry of this list when it has any.
    An empty list is "recorded: no captain on this contig".

    Time Complexity:
        O(K * G) where K is the number of captains on the contig and G the genes of the BGC (one
        first-gene search for each captain).

    Args:
        scaffold: Scaffold / contig identifier of the BGC.
        start: BGC start coordinate (1-based inclusive).
        end: BGC end coordinate (1-based inclusive).
        captains: Every candidate captain of the genome.
        genes: The consolidated genes of the BGC.

    Returns:
        The records, in coordinate order; ``[]`` when no captain lies on ``scaffold``.
    """
    return [_proximity_record(captain, key[0], side, genes) for key, captain, side in _placed_captains(scaffold, start, end, captains)]


def nearest_captain_proximity(
    scaffold: str,
    start: int,
    end: int,
    captains: Sequence[StarfishCaptain],
    max_distance_bp: int,
    genes: Sequence[GeneFeature] = (),
) -> CaptainProximity | None:
    """The nearest candidate captain within ``max_distance_bp`` of a BGC on its own contig, and
    the captain's orientation against the BGC's first gene.

    Only captains whose ``contig`` equals ``scaffold`` count, and only those with ``distance_bp <=
    max_distance_bp`` (inclusive: a captain exactly at the threshold counts, ``0`` keeps the ones
    that overlap or touch the BGC). Starfish gives no element extent in a single genome, so no
    upstream rule gives a distance (``starfish insert`` accepts elements of 15 kb to 800 kb by
    default): the threshold is the user's choice (``TOOL_DEFAULTS["consolidation"]
    ["captain_max_distance_bp"]``, 1000). The result is a distance and an orientation, never a
    Starship link, and carries ``method = CAPTAIN_PROXIMITY_METHOD``.

    ``distance_bp`` is ``0`` when the intervals overlap, otherwise the number of bases between
    them on the 1-based inclusive convention (``max(starts) - min(ends) - 1``, so adjacent
    intervals give ``0``). ``bgc_side`` is ``"overlaps"``, or relative to the captain's strand:
    ``"3prime"`` downstream of the captain, where starfish expects cargo ("a 'captain' gene
    with zero or more 'cargo' genes downstream of its 3' end", starfish README), ``"5prime"``
    upstream. Ties go to an overlapping captain, then to the lower start, end and gene ID.

    ``genes`` are the consolidated genes of the BGC. The winner's ``first_gene_id`` /
    ``first_gene_strand`` / ``strand_relation`` come from :func:`first_bgc_gene` and
    :func:`captain_strand_relation`; with no ``genes`` the relation is ``"undetermined"``. The
    record is the one :func:`captain_proximities` gives the same captain (T632: that list keeps
    every captain whatever its distance; this one is the filter).

    Time Complexity:
        O(K + G) where K is the number of candidate captains in the genome and G the genes of the BGC.

    Args:
        scaffold: Scaffold / contig identifier of the BGC.
        start: BGC start coordinate (1-based inclusive).
        end: BGC end coordinate (1-based inclusive).
        captains: Every candidate captain of the genome.
        max_distance_bp: The farthest a captain may lie, in bp (whole number, 0 or more).
        genes: The consolidated genes of the BGC.

    Returns:
        The nearest captain's proximity record, or ``None`` when no captain on ``scaffold`` lies
        within ``max_distance_bp``.

    Raises:
        ValueError: If ``max_distance_bp`` is not a whole number of bp, 0 or more.
    """
    max_distance_bp = validate_captain_max_distance_bp(max_distance_bp)
    within = [item for item in _placed_captains(scaffold, start, end, captains) if item[0][0] <= max_distance_bp]
    if not within:
        return None
    key, captain, side = min(within, key=lambda item: item[0])
    return _proximity_record(captain, key[0], side, genes)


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
