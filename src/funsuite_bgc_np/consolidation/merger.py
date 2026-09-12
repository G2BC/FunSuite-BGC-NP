"""Consensus merger implementing comBGC-style interval sweeping and mobilome linking."""

from __future__ import annotations

from typing import Any

from .models import ConsolidatedBGC, GeneFeature, MobilomeContext, ToolEvidence
from .ontology import (
    calculate_interval_overlap,
    synthesize_consensus_class,
)
from .parsers.base import RawBGC, RawStarship


class ConsensusMerger:
    """comBGC-inspired sweeping window consensus merger with zero data loss."""

    def __init__(
        self,
        min_overlap_bp: int = 1,
        min_overlap_fraction: float = 0.0,
        starship_distance_cutoff: int = 50000,
    ) -> None:
        self.min_overlap_bp = min_overlap_bp
        self.min_overlap_fraction = min_overlap_fraction
        self.starship_distance_cutoff = starship_distance_cutoff

    def merge(
        self,
        raw_bgcs: list[RawBGC],
        starships: list[RawStarship] | None = None,
        assembly_record: Any | None = None,
    ) -> list[ConsolidatedBGC]:
        """Merge raw multi-tool predictions into consolidated super-BGCs."""
        if not raw_bgcs:
            return []

        starships = starships or []

        # 1. Group predictions by scaffold
        from collections import defaultdict

        by_scaffold: dict[str, list[RawBGC]] = defaultdict(list)
        unplaced_bgcs: list[RawBGC] = []

        for bgc in raw_bgcs:
            if bgc.start > 0 and bgc.end >= bgc.start:
                by_scaffold[bgc.scaffold].append(bgc)
            else:
                unplaced_bgcs.append(bgc)

        consolidated_bgcs: list[ConsolidatedBGC] = []
        cluster_counter = 0

        # 2. Sweeping interval window on each scaffold
        for scaffold, bgc_list in by_scaffold.items():
            # Sort by start coordinate
            bgc_list.sort(key=lambda b: (b.start, b.end))

            # Connected components / sweeping window
            components: list[list[RawBGC]] = []
            current_comp: list[RawBGC] = []
            curr_max_end = -1

            for bgc in bgc_list:
                if not current_comp:
                    current_comp = [bgc]
                    curr_max_end = bgc.end
                else:
                    # Check overlap with current component
                    comp_start = min(b.start for b in current_comp)
                    overlap = calculate_interval_overlap(comp_start, curr_max_end, bgc.start, bgc.end)
                    is_overlapping = overlap >= self.min_overlap_bp

                    if is_overlapping and self.min_overlap_fraction > 0:
                        min_len = min(curr_max_end - comp_start + 1, bgc.end - bgc.start + 1)
                        if (overlap / min_len) < self.min_overlap_fraction:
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

            # 3. Build ConsolidatedBGC for each component
            for comp in components:
                cluster_counter += 1
                bgc_obj = self._synthesize_component(
                    cluster_idx=cluster_counter,
                    scaffold=scaffold,
                    predictions=comp,
                    starships=starships,
                    assembly_record=assembly_record,
                    unplaced_bgcs=unplaced_bgcs,
                )
                consolidated_bgcs.append(bgc_obj)

        return consolidated_bgcs

    def _synthesize_component(
        self,
        cluster_idx: int,
        scaffold: str,
        predictions: list[RawBGC],
        starships: list[RawStarship],
        assembly_record: Any | None,
        unplaced_bgcs: list[RawBGC],
    ) -> ConsolidatedBGC:
        max_start = min(p.start for p in predictions)
        max_end = max(p.end for p in predictions)

        # Refined CASSIS promoter boundaries
        cassis_bounds: tuple[int, int] | None = None
        for p in predictions:
            if p.tool_name.lower() == "cassis":
                cassis_bounds = (p.start, p.end)
                break

        # Agreement scoring (Consensus Tier)
        unique_tools = {p.tool_name for p in predictions}
        tool_count = len(unique_tools)
        if tool_count >= 4:
            consensus_tier = "High"
        elif tool_count >= 2:
            consensus_tier = "Medium"
        else:
            consensus_tier = "Low"

        # Consensus Class
        classes = [p.raw_class for p in predictions]
        consensus_class = synthesize_consensus_class(classes)

        # Lossless tool predictions (Zero Data Loss)
        tool_evidences: list[ToolEvidence] = [p.to_evidence() for p in predictions]

        # Check top MIBiG hit across predictions (favoring highest similarity/bitscore)
        top_mibig: dict[str, Any] | None = None
        for p in predictions:
            if p.mibig_top_hit:
                if top_mibig is None:
                    top_mibig = p.mibig_top_hit
                else:
                    cur_sim = top_mibig.get("similarity") or 0.0
                    new_sim = p.mibig_top_hit.get("similarity") or 0.0
                    cur_bit = top_mibig.get("bitscore") or 0.0
                    new_bit = p.mibig_top_hit.get("bitscore") or 0.0
                    if (new_sim, new_bit) > (cur_sim, cur_bit):
                        top_mibig = p.mibig_top_hit

        # Check GCF ID assigned from BiG-SCAPE
        assigned_gcf: str | None = None
        for p in predictions:
            gcf = p.metadata.get("gcf_id") or p.metadata.get("bigscape_family")
            if gcf:
                assigned_gcf = gcf
                break

        # Mobilome linking (Starfish Starships)
        mobilome = self._link_mobilome(scaffold, max_start, max_end, starships)

        # Gene Features consolidation
        genes = self._consolidate_genes(
            scaffold=scaffold,
            max_start=max_start,
            max_end=max_end,
            predictions=predictions,
            assembly_record=assembly_record,
            unplaced_bgcs=unplaced_bgcs,
        )

        consolidated_id = f"BGC_{cluster_idx:03d}_{scaffold}"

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
            cassis_boundaries=cassis_bounds,
            genes=genes,
            tool_predictions=tool_evidences,
            mobilome=mobilome,
            gcf_id=assigned_gcf,
            mibig_top_hit=top_mibig,
            metadata=meta_dict,
        )

    def _link_mobilome(
        self,
        scaffold: str,
        start: int,
        end: int,
        starships: list[RawStarship],
    ) -> MobilomeContext:
        """Cross-reference with Starfish giant mobile elements."""
        candidates = [s for s in starships if s.scaffold == scaffold]
        if not candidates:
            return MobilomeContext(is_starship_linked=False, distance_to_bgc=-1)

        linked_ships: list[tuple[int, RawStarship]] = []
        for s in candidates:
            # Overlapping
            if start <= s.end and end >= s.start:
                dist = 0
            else:
                dist = min(abs(start - s.end), abs(s.start - end))

            if dist <= self.starship_distance_cutoff:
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

    def _consolidate_genes(
        self,
        scaffold: str,
        max_start: int,
        max_end: int,
        predictions: list[RawBGC],
        assembly_record: Any | None,
        unplaced_bgcs: list[RawBGC],
    ) -> list[GeneFeature]:
        """Extract and harmonize all gene features inside the consolidated BGC."""

        gene_map: dict[str, dict[str, Any]] = {}

        # 1. If an assembly GenBank record is available, extract all CDS features in [max_start, max_end]
        rec = None
        if assembly_record is not None:
            if isinstance(assembly_record, dict):
                rec = assembly_record.get(scaffold)
                if rec is None:
                    for k, v in assembly_record.items():
                        if k.split(".")[0] == scaffold.split(".")[0]:
                            rec = v
                            break
            elif isinstance(assembly_record, list):
                for r in assembly_record:
                    r_id = getattr(r, "id", "")
                    if r_id == scaffold or r_id.split(".")[0] == scaffold.split(".")[0]:
                        rec = r
                        break
            elif hasattr(assembly_record, "features"):
                r_id = getattr(assembly_record, "id", "")
                if not r_id or r_id == scaffold or r_id.split(".")[0] == scaffold.split(".")[0]:
                    rec = assembly_record

        from .genome_io import extract_comprehensive_gene_annotations

        if rec is not None and hasattr(rec, "features"):
            # Index corresponding 'gene' features for symbol lookups
            gene_feat_map = {}
            for f in rec.features:
                if f.type == "gene":
                    tag = f.qualifiers.get("locus_tag", [None])[0]
                    if tag:
                        gene_feat_map[tag] = f

            for feat in rec.features:
                if feat.type == "CDS":
                    f_start = int(feat.location.start) + 1  # 1-based inclusive
                    f_end = int(feat.location.end)
                    if f_start <= max_end and f_end >= max_start:
                        locus = feat.qualifiers.get("locus_tag", [None])[0]
                        if locus:
                            strand = feat.location.strand if feat.location.strand is not None else 1
                            ann = extract_comprehensive_gene_annotations(
                                feat, related_gene_feat=gene_feat_map.get(locus)
                            )
                            gene_map[locus] = {
                                "locus_tag": locus,
                                "gene_name": ann["gene_name"],
                                "product": ann["product"],
                                "start": f_start,
                                "end": f_end,
                                "strand": strand,
                                "function": "other",
                                "is_core": False,
                                "ec_numbers": ann["ec_numbers"],
                                "busco": ann["busco"],
                                "pfam": ann["pfam"],
                                "interpro": ann["interpro"],
                                "eggnog": ann["eggnog"],
                                "cog": ann["cog"],
                                "go_terms": ann["go_terms"],
                                "secreted": ann["secreted"],
                                "membrane": ann["membrane"],
                                "protease": ann["protease"],
                                "cazyme": ann["cazyme"],
                                "db_xrefs": ann["db_xrefs"],
                                "annotations": ann["annotations"],
                                "domains": [],
                                "origins": [],
                            }

        # 2. Gather gene annotations and origins across predictions
        all_preds = list(predictions) + unplaced_bgcs
        for p in all_preds:
            # Check core genes
            for cg in p.core_genes:
                if cg in gene_map:
                    gene_map[cg]["is_core"] = True
                    gene_map[cg]["function"] = "biosynthetic"
                    gene_map[cg]["origins"].append(
                        ToolEvidence(
                            tool_name=p.tool_name,
                            original_id=p.original_id,
                            raw_class=p.raw_class,
                            start=gene_map[cg]["start"],
                            end=gene_map[cg]["end"],
                            score=p.score,
                            metadata={"role": "core_enzyme"},
                        )
                    )

            # Check all genes in prediction
            for g in p.all_genes:
                if g in gene_map and not any(ev.tool_name == p.tool_name for ev in gene_map[g]["origins"]):
                    gene_map[g]["origins"].append(
                            ToolEvidence(
                                tool_name=p.tool_name,
                                original_id=p.original_id,
                                raw_class=p.raw_class,
                                start=gene_map[g]["start"],
                                end=gene_map[g]["end"],
                                score=p.score,
                                metadata={"role": "cluster_member"},
                            )
                        )

            # CoreFinder specific gene roles
            if p.gene_annotations:
                for locus, ann in p.gene_annotations.items():
                    if locus in gene_map:
                        is_core = ann.get("is_core", False)
                        is_tailoring = ann.get("is_tailoring", False)
                        func = ann.get("function", "other")
                        if is_core:
                            gene_map[locus]["is_core"] = True
                            gene_map[locus]["function"] = "biosynthetic"
                        elif is_tailoring and not gene_map[locus]["is_core"]:
                            gene_map[locus]["function"] = "biosynthetic-additional"
                        elif func in ("transport", "regulatory") and not gene_map[locus]["is_core"]:
                            gene_map[locus]["function"] = func

                        gene_map[locus]["origins"].append(
                            ToolEvidence(
                                tool_name=p.tool_name,
                                original_id=p.original_id,
                                raw_class=p.raw_class,
                                start=gene_map[locus]["start"],
                                end=gene_map[locus]["end"],
                                score=p.score,
                                metadata=ann,
                            )
                        )

            # Add domain features
            for d in p.domains:
                locus = d.get("locus_tag")
                if locus and locus in gene_map:
                    gene_map[locus]["domains"].append(d)

        # 3. Convert to sorted list of GeneFeature objects
        features: list[GeneFeature] = []
        for g_data in sorted(gene_map.values(), key=lambda x: x["start"]):
            features.append(
                GeneFeature(
                    locus_tag=g_data["locus_tag"],
                    gene_name=g_data.get("gene_name"),
                    product=g_data.get("product"),
                    start=g_data["start"],
                    end=g_data["end"],
                    strand=g_data["strand"],
                    function=g_data["function"],
                    is_core=g_data["is_core"],
                    ec_numbers=g_data.get("ec_numbers", []),
                    busco=g_data.get("busco", []),
                    pfam=g_data.get("pfam", []),
                    interpro=g_data.get("interpro", []),
                    eggnog=g_data.get("eggnog", []),
                    cog=g_data.get("cog", []),
                    go_terms=g_data.get("go_terms", []),
                    secreted=g_data.get("secreted", []),
                    membrane=g_data.get("membrane", []),
                    protease=g_data.get("protease", []),
                    cazyme=g_data.get("cazyme", []),
                    db_xrefs=g_data.get("db_xrefs", []),
                    annotations=g_data.get("annotations", {}),
                    domains=g_data["domains"],
                    origins=g_data["origins"],
                )
            )

        return features
