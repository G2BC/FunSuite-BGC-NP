"""BGC Consensus Consolidator: Pure functional comBGC interval sweeping and mobilome linking.

This module provides pure, testable, and memory-optimized functional units for Step 1
consensus merging of fungal Biosynthetic Gene Cluster (BGC) predictions across an
ensemble of mining tools (antiSMASH, f-BGM, Starfish, CoreFinder, TOUCAN, FunBGCeX,
CASSIS, SMIPS, ICSBGC).

Key Features:
- Pure comBGC sweeping-window algorithm decoupled from file I/O and state mutations.
- Rigorous boundary span calculation (min start, max end) preserving individual tool predictions.
- Robust mobilome (Starfish Starship) proximity linking using a 50kb threshold.
- Deterministic consensus tiering (High/Medium/Low) based on ensemble tool agreement.
- Lossless provenance retention under the Zero Data Loss policy.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Generator, Iterable, Sequence
from pathlib import Path
from typing import Any

from .models import ConsolidatedBGC, GeneFeature, MobilomeContext, ToolEvidence
from .ontology import calculate_interval_overlap, synthesize_consensus_class
from .parsers.base import RawBGC, RawStarship


# =============================================================================
# Pure Consensus Merging Logic (comBGC Sweeping Window)
# =============================================================================


def sweep_combgc_windows(
    intervals: Sequence[RawBGC],
    min_overlap_bp: int = 1,
    min_overlap_fraction: float = 0.0,
) -> list[list[RawBGC]]:
    """Group overlapping genomic intervals into discrete cluster components.

    Implements a comBGC-inspired sweeping window algorithm over a collection of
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


# =============================================================================
# Consolidator Class: Pure Facade
# =============================================================================


class Consolidator:
    """Production-grade BGC consensus consolidator.

    Integrates pure interval sweeping, mobilome proximity linking, and consensus
    scoring into a cohesive pipeline maintaining Zero Data Loss guarantees.
    """

    def __init__(
        self,
        min_overlap_bp: int = 1,
        min_overlap_fraction: float = 0.0,
        starship_distance_cutoff: int = 50000,
    ) -> None:
        """Initialize Consolidator with spatial clustering parameters.

        Args:
            min_overlap_bp: Minimum overlap in base pairs to cluster BGC predictions.
            min_overlap_fraction: Minimum fractional overlap to cluster predictions.
            starship_distance_cutoff: Distance cutoff in base pairs for mobilome linking.
        """
        self.min_overlap_bp = min_overlap_bp
        self.min_overlap_fraction = min_overlap_fraction
        self.starship_distance_cutoff = starship_distance_cutoff

    def group_by_scaffold(
        self, predictions: Sequence[RawBGC]
    ) -> tuple[dict[str, list[RawBGC]], list[RawBGC]]:
        """Separate predictions into placed intervals by scaffold and unplaced records.

        Time Complexity:
            O(N) where N is the total number of raw predictions.

        Args:
            predictions: Raw BGC predictions from all active tools.

        Returns:
            A tuple of (by_scaffold_dict, unplaced_list).
        """
        by_scaffold: dict[str, list[RawBGC]] = defaultdict(list)
        unplaced: list[RawBGC] = []

        for p in predictions:
            if p.start > 0 and p.end >= p.start:
                by_scaffold[p.scaffold].append(p)
            else:
                unplaced.append(p)

        return dict(by_scaffold), unplaced

    def cluster_scaffold_predictions(
        self, scaffold_predictions: Sequence[RawBGC]
    ) -> list[list[RawBGC]]:
        """Cluster predictions on a single scaffold using comBGC sweeping window.

        Args:
            scaffold_predictions: Sequence of RawBGC predictions on one scaffold.

        Returns:
            List of merged prediction groups (components).
        """
        return sweep_combgc_windows(
            scaffold_predictions,
            min_overlap_bp=self.min_overlap_bp,
            min_overlap_fraction=self.min_overlap_fraction,
        )

    def synthesize_cluster(
        self,
        cluster_idx: int,
        scaffold: str,
        predictions: Sequence[RawBGC],
        starships: Sequence[RawStarship] | None = None,
        assembly_record: Any | None = None,
        unplaced_bgcs: Sequence[RawBGC] | None = None,
    ) -> ConsolidatedBGC:
        """Synthesize a unified ConsolidatedBGC schema from a component group.

        Args:
            cluster_idx: Sequential integer index for cluster identification.
            scaffold: Target scaffold name.
            predictions: Non-empty sequence of RawBGCs forming the cluster.
            starships: Optional sequence of Starship mobile elements.
            assembly_record: Optional SeqRecord for gene resolution.
            unplaced_bgcs: Optional unplaced BGCs for cross-referencing.

        Returns:
            Fully populated ConsolidatedBGC schema.
        """
        starships = starships or []
        unplaced_bgcs = unplaced_bgcs or []

        max_start, max_end = calculate_boundary_span(predictions)

        # 1. Extract refined CASSIS promoter boundaries if present
        cassis_bounds: tuple[int, int] | None = None
        for p in predictions:
            if p.tool_name.lower() == "cassis":
                cassis_bounds = (p.start, p.end)
                break

        # 2. Ensemble consensus tier
        unique_tools = {p.tool_name for p in predictions}
        tool_count = len(unique_tools)
        consensus_tier = compute_consensus_tier(tool_count)

        # 3. Consensus product class
        classes = [p.raw_class for p in predictions]
        consensus_class = synthesize_consensus_class(classes)

        # 4. Lossless tool evidence provenance (Zero Data Loss)
        tool_evidences: list[ToolEvidence] = [p.to_evidence() for p in predictions]

        # 5. Top MIBiG hit resolution (highest similarity / bitscore)
        top_mibig: dict[str, Any] | None = None
        for p in predictions:
            if p.mibig_top_hit:
                if top_mibig is None:
                    top_mibig = p.mibig_top_hit
                else:
                    cur_sim = float(top_mibig.get("similarity") or 0.0)
                    new_sim = float(p.mibig_top_hit.get("similarity") or 0.0)
                    cur_bit = float(top_mibig.get("bitscore") or 0.0)
                    new_bit = float(p.mibig_top_hit.get("bitscore") or 0.0)
                    if (new_sim, new_bit) > (cur_sim, cur_bit):
                        top_mibig = p.mibig_top_hit

        # 6. Assigned GCF ID from BiG-SCAPE
        assigned_gcf: str | None = None
        for p in predictions:
            gcf = p.metadata.get("gcf_id") or p.metadata.get("bigscape_family")
            if gcf:
                assigned_gcf = str(gcf)
                break

        # 7. Mobilome linking (Starfish Starships)
        mobilome = link_starship_elements(
            scaffold=scaffold,
            start=max_start,
            end=max_end,
            starships=starships,
            distance_cutoff=self.starship_distance_cutoff,
        )

        # 8. Gene feature consolidation
        genes = self._consolidate_genes(
            scaffold=scaffold,
            max_start=max_start,
            max_end=max_end,
            predictions=predictions,
            assembly_record=assembly_record,
            unplaced_bgcs=unplaced_bgcs,
        )

        consolidated_id = f"BGC_{cluster_idx:03d}_{scaffold}"

        # Extract organism and strain if available from assembly
        bgc_organism: str | None = None
        bgc_strain: str | None = None
        if assembly_record:
            rec = None
            if isinstance(assembly_record, dict):
                rec = assembly_record.get(scaffold)
            elif isinstance(assembly_record, list):
                rec = next((r for r in assembly_record if getattr(r, "id", "") == scaffold), None)
            elif hasattr(assembly_record, "annotations"):
                rec = assembly_record
            if rec:
                bgc_organism = rec.annotations.get("organism") or rec.annotations.get("source")
                for f in getattr(rec, "features", []):
                    if f.type == "source":
                        if "strain" in f.qualifiers:
                            bgc_strain = str(f.qualifiers["strain"][0]).strip()
                        if not bgc_organism and "organism" in f.qualifiers:
                            bgc_organism = str(f.qualifiers["organism"][0]).strip()
                        break

        meta_dict: dict[str, Any] = {
            "tool_count": tool_count,
            "tools": sorted(unique_tools),
        }
        if assigned_gcf:
            meta_dict["gcf_id"] = assigned_gcf

        return ConsolidatedBGC(
            consolidated_id=consolidated_id,
            scaffold=scaffold,
            consensus_class=consensus_class,
            consensus_tier=consensus_tier,
            max_start=max_start,
            max_end=max_end,
            organism=bgc_organism,
            strain=bgc_strain,
            cassis_boundaries=cassis_bounds,
            genes=genes,
            tool_predictions=tool_evidences,
            mobilome=mobilome,
            gcf_id=assigned_gcf,
            mibig_top_hit=top_mibig,
            metadata=meta_dict,
        )

    def _consolidate_genes(
        self,
        scaffold: str,
        max_start: int,
        max_end: int,
        predictions: Sequence[RawBGC],
        assembly_record: Any | None,
        unplaced_bgcs: Sequence[RawBGC],
    ) -> list[GeneFeature]:
        """Consolidate annotated CDS features within cluster boundaries."""
        gene_map: dict[str, GeneFeature] = {}

        # 1. Pull features from assembly record if available
        if assembly_record is not None and hasattr(assembly_record, "features"):
            for feat in assembly_record.features:
                if feat.type in ("CDS", "gene"):
                    start = int(feat.location.start) + 1
                    end = int(feat.location.end)
                    if start >= max_start and end <= max_end:
                        lt = feat.qualifiers.get("locus_tag", [None])[0]
                        if not lt:
                            lt = feat.qualifiers.get("ID", [None])[0]
                        if lt and lt not in gene_map:
                            product = feat.qualifiers.get("product", [None])[0]
                            strand = feat.location.strand or 1
                            gene_map[lt] = GeneFeature(
                                locus_tag=lt,
                                product=product,
                                start=start,
                                end=end,
                                strand=strand,
                                function="biosynthetic",
                            )

        # 2. Integrate tool gene annotations and core gene designations
        for p in predictions:
            ev = p.to_evidence()
            for cg in p.core_genes:
                if cg in gene_map:
                    gene_map[cg].is_core = True
                    gene_map[cg].function = "core"
                    if ev not in gene_map[cg].origins:
                        gene_map[cg].origins.append(ev)
                else:
                    gene_map[cg] = GeneFeature(
                        locus_tag=cg,
                        start=p.start,
                        end=p.end,
                        strand=1,
                        function="core",
                        is_core=True,
                        origins=[ev],
                    )

            for g in p.all_genes:
                if g in gene_map:
                    if ev not in gene_map[g].origins:
                        gene_map[g].origins.append(ev)
                elif g not in gene_map:
                    gene_map[g] = GeneFeature(
                        locus_tag=g,
                        start=p.start,
                        end=p.end,
                        strand=1,
                        function="biosynthetic",
                        origins=[ev],
                    )

            # Integrate tool-specific gene annotations
            for lt, gdata in p.gene_annotations.items():
                if lt in gene_map:
                    if gdata.get("is_core"):
                        gene_map[lt].is_core = True
                        gene_map[lt].function = "core"
                    if gdata.get("is_tailoring"):
                        gene_map[lt].is_tailoring = True
                        if not gene_map[lt].is_core:
                            gene_map[lt].function = "tailoring"
                    fn = gdata.get("function")
                    if fn and fn != "other":
                        gene_map[lt].function = fn

        # 3. Associate unplaced BGC annotations (e.g. CoreFinder GenBank-based predictions)
        cluster_all_genes = set(gene_map.keys())
        for unplaced in unplaced_bgcs:
            common = set(unplaced.all_genes).intersection(cluster_all_genes)
            if common or set(unplaced.core_genes).intersection(cluster_all_genes):
                ev = unplaced.to_evidence()
                for cg in unplaced.core_genes:
                    if cg in gene_map:
                        gene_map[cg].is_core = True
                        gene_map[cg].function = "core"
                        if ev not in gene_map[cg].origins:
                            gene_map[cg].origins.append(ev)
                for lt, gdata in unplaced.gene_annotations.items():
                    if lt in gene_map:
                        if gdata.get("is_core"):
                            gene_map[lt].is_core = True
                            gene_map[lt].function = "core"
                        if gdata.get("is_tailoring"):
                            gene_map[lt].is_tailoring = True
                            if not gene_map[lt].is_core:
                                gene_map[lt].function = "tailoring"
                        fn = gdata.get("function")
                        if fn and fn != "other":
                            gene_map[lt].function = fn

        return sorted(gene_map.values(), key=lambda g: (g.start, g.end))

