"""FunSuite Consensus Merger: interval sweeping and candidate-captain proximity.

The merge is FunSuite-internal code (no upstream consolidation tool runs); every record
it emits carries ``method = CONSENSUS_SWEEP_METHOD``, and every BGC's distance to the nearest
starfish candidate captain within ``captain_max_distance_bp``, with the captain's orientation
against the BGC's first gene, carries ``method = CAPTAIN_PROXIMITY_METHOD``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .consolidator import (
    CONSENSUS_SWEEP_METHOD,
    calculate_boundary_span,
    compute_consensus_tier,
    nearest_captain_proximity,
    sweep_consensus_windows,
    validate_captain_max_distance_bp,
)
from .models import (
    ConsolidatedBGC,
    FunbgcsSimilarBgc,
    GeneFeature,
    MobilomeContext,
    StarfishCaptain,
    ToolEvidence,
)
from .ontology import (
    synthesize_consensus_class,
    version_alias_matches,
)
from .parsers.base import RawBGC


def mibig_hit_score(hit: dict[str, Any]) -> float:
    """Return the ``similarity`` percentage of a ``MibigHit`` record, whatever produced it.

    antiSMASH's KnownClusterBlast similarity (read from its JSON, or computed by
    ``mibig_blast.py``'s port of the same algorithm). FunBGCeX's "Similarity score" is not one:
    its FunBGCs entry lives in ``funbgcs_similar_bgc`` and is never compared with a MIBiG hit (T134).
    """
    value = hit.get("similarity")
    return float(value) if value is not None else 0.0


class ConsensusMerger:
    """FunSuite sweeping window consensus merger with zero data loss."""

    def __init__(
        self,
        min_overlap_bp: int = TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
        min_overlap_fraction: float = TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
        captain_max_distance_bp: int = TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"],
    ) -> None:
        self.min_overlap_bp = min_overlap_bp
        self.min_overlap_fraction = min_overlap_fraction
        # Refused here, before any tool result is read: a wrong value must not reach the report.
        self.captain_max_distance_bp = validate_captain_max_distance_bp(captain_max_distance_bp)

    def merge(
        self,
        raw_bgcs: list[RawBGC],
        assembly_record: Any | None = None,
        captains: Sequence[StarfishCaptain] | None = None,
        annotations: Sequence[RawBGC] | None = None,
    ) -> list[ConsolidatedBGC]:
        """Merge raw multi-tool predictions into consolidated super-BGCs.

        ``captains`` are the starfish candidate captains of the genome; each BGC's
        ``mobilome.nearest_captain`` is the nearest one within ``captain_max_distance_bp``, with
        its orientation against the BGC's first gene (``None`` when none lies that close). A
        single-genome starfish run delimits no Starship element, so no BGC is ever Starship-linked.

        ``annotations`` are records that carry gene roles but no span (CoreFinder's
        summaries, T108): they are never candidates, so they add no BGC, tier or tool
        evidence, and only set the role of a gene that a consolidated BGC already holds. A
        record of ``raw_bgcs`` without a span (:attr:`RawBGC.has_span`) is set aside the same way.
        """
        if not raw_bgcs:
            return []

        captains = captains or []

        # 1. Group predictions by scaffold
        from collections import defaultdict

        by_scaffold: dict[str, list[RawBGC]] = defaultdict(list)
        unplaced_bgcs: list[RawBGC] = list(annotations or [])

        for bgc in raw_bgcs:
            if bgc.has_span:
                by_scaffold[bgc.scaffold].append(bgc)
            else:
                unplaced_bgcs.append(bgc)

        consolidated_bgcs: list[ConsolidatedBGC] = []
        cluster_counter = 0

        # 2. Sweeping interval window on each scaffold
        for scaffold, bgc_list in by_scaffold.items():
            components = sweep_consensus_windows(
                bgc_list,
                min_overlap_bp=self.min_overlap_bp,
                min_overlap_fraction=self.min_overlap_fraction,
            )

            # 3. Build ConsolidatedBGC for each component
            for comp in components:
                cluster_counter += 1
                bgc_obj = self._synthesize_component(
                    cluster_idx=cluster_counter,
                    scaffold=scaffold,
                    predictions=comp,
                    captains=captains,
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
        captains: Sequence[StarfishCaptain],
        assembly_record: Any | None,
        unplaced_bgcs: list[RawBGC],
    ) -> ConsolidatedBGC:
        max_start, max_end = calculate_boundary_span(predictions)

        # Refined CASSIS promoter boundaries
        cassis_bounds: tuple[int, int] | None = None
        for p in predictions:
            if p.tool_name.lower() == "cassis":
                cassis_bounds = (p.start, p.end)
                break

        # Agreement scoring (Consensus Tier)
        unique_tools = {p.tool_name for p in predictions}
        tool_count = len(unique_tools)
        consensus_tier = compute_consensus_tier(tool_count)

        # Consensus Class
        classes = [p.raw_class for p in predictions]
        consensus_class = synthesize_consensus_class(classes)

        # Lossless tool predictions (Zero Data Loss)
        tool_evidences: list[ToolEvidence] = [p.to_evidence() for p in predictions]

        # Check top MIBiG hit across predictions (favouring highest similarity, then the
        # KnownClusterBlast cumulative ``blast_score``). Every ``mibig_top_hit`` is a MIBiG hit
        # (antiSMASH's KnownClusterBlast or FunSuite's search): FunBGCeX's own FunBGCs entry is
        # carried apart, below, and never takes part in this comparison (T134).
        top_mibig: dict[str, Any] | None = None
        for p in predictions:
            if p.mibig_top_hit:
                if top_mibig is None:
                    top_mibig = p.mibig_top_hit
                else:
                    cur_sim = mibig_hit_score(top_mibig)
                    new_sim = mibig_hit_score(p.mibig_top_hit)
                    cur_bit = top_mibig.get("blast_score") or 0.0
                    new_bit = p.mibig_top_hit.get("blast_score") or 0.0
                    if (new_sim, new_bit) > (cur_sim, cur_bit):
                        top_mibig = p.mibig_top_hit

        # FunBGCeX's "Similar BGC" (an entry of the FunBGCs database, not MIBiG): the record with
        # the highest similarity when several FunBGCeX predictions were merged into this BGC.
        funbgcs_entry: FunbgcsSimilarBgc | None = None
        for p in predictions:
            entry = p.funbgcs_similar_bgc
            if entry is not None and (
                funbgcs_entry is None or (entry.similarity or 0.0) > (funbgcs_entry.similarity or 0.0)
            ):
                funbgcs_entry = entry

        # Check GCF ID assigned from BiG-SCAPE
        assigned_gcf: str | None = None
        for p in predictions:
            gcf = p.metadata.get("gcf_id") or p.metadata.get("bigscape_family")
            if gcf:
                assigned_gcf = gcf
                break

        # Gene Features consolidation
        genes = self._consolidate_genes(
            scaffold=scaffold,
            max_start=max_start,
            max_end=max_end,
            predictions=predictions,
            assembly_record=assembly_record,
            unplaced_bgcs=unplaced_bgcs,
        )

        # Mobilome: the nearest candidate captain within the threshold and its orientation against
        # the BGC's first gene, read from the consolidated genes above; never a Starship link in
        # one genome
        mobilome = MobilomeContext(
            nearest_captain=nearest_captain_proximity(
                scaffold, max_start, max_end, captains, self.captain_max_distance_bp, genes
            ),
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
                # Structured ORGANISM header only: the free-text SOURCE line (often name + strain,
                # or a bare description) is not an organism name.
                bgc_organism = rec.annotations.get("organism") or None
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
            funbgcs_similar_bgc=funbgcs_entry,
            method=CONSENSUS_SWEEP_METHOD,
            metadata=meta_dict,
        )

    @staticmethod
    def _unique_alias_record(scaffold: str, records: Any) -> Any | None:
        """The record whose id is ``scaffold`` without its version, or ``None`` (none or several)."""
        by_id = {rid: r for r in records if (rid := getattr(r, "id", ""))}
        matches = version_alias_matches(scaffold, by_id)
        return by_id[matches[0]] if len(matches) == 1 else None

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
            # The scaffold is a record id (T107). A name that is not one is looked up as a version
            # alias of a record, and only when exactly one record has it: never the first of
            # several (``NC_007198.1`` / ``NC_007198.2``).
            if isinstance(assembly_record, dict):
                rec = assembly_record.get(scaffold)
                if rec is None:
                    rec = self._unique_alias_record(scaffold, assembly_record.values())
            elif isinstance(assembly_record, list):
                rec = next((r for r in assembly_record if getattr(r, "id", "") == scaffold), None)
                if rec is None:
                    rec = self._unique_alias_record(scaffold, assembly_record)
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
                            # 1 / -1 as the record says; 0, "not recorded", for a CDS with no single strand
                            # (Biopython gives None for join(complement(10..30),50..90)), never forward (T176).
                            strand = feat.location.strand or 0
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
                                "kegg": ann.get("kegg", []),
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
