"""FunSuite Consensus Merger: interval sweeping and candidate-captain proximity.

The merge is FunSuite-internal code (no upstream consolidation tool runs); every record
it emits carries ``method = CONSENSUS_SWEEP_METHOD``, and every BGC's distance to the nearest
starfish candidate captain within ``captain_max_distance_bp``, with the captain's orientation
against the BGC's first gene, carries ``method = CAPTAIN_PROXIMITY_METHOD``.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .consolidator import (
    CONSENSUS_SWEEP_METHOD,
    calculate_boundary_span,
    captain_proximities,
    nearest_captain_proximity,
    sweep_consensus_windows,
    validate_captain_max_distance_bp,
)
from .core_extent import apply_core_to_genes, compute_core_extent, envelope_extent
from .detector_support import compute_gene_support
from .evidence_tier import compute_evidence_tier, evidence_tier_version
from .mibig_label import LabelRule, annotate_hit, choose_analogue, pairs_no_gene_of_bgc
from .models import (
    BgcAnchor,
    CassisBoundaryEvidence,
    ConsolidatedBGC,
    CoreExtent,
    FunbgcsSimilarBgc,
    GeneFeature,
    MibigBgcSearch,
    MobilomeContext,
    OutsideBgcGene,
    ReferenceFamily,
    ReferenceFamilyMember,
    WHOLE_STARSHIP_BGC_METHOD,
    SplitDecision,
    StarfishCaptain,
    ToolEvidence,
    detector_tool_names,
)
from .ontology import (
    calculate_interval_overlap,
    synthesize_consensus_class,
    version_alias_matches,
)
from .parsers.base import RawBGC
from .whole_sequence import NO_CORE_REASON, whole_sequence_record
from .split import SplitParameters, anchors_of_part, holds_anchor, part_class, part_ids, plan_split, split_rule_version


def rollup_mibig_search(predictions: Sequence[RawBGC]) -> MibigBgcSearch | None:
    """Whether the MIBiG search covered a consolidated BGC, from what it did for each of its tool predictions (T444), or ``None``.

    ``searched`` when at least one prediction had a protein sent to DIAMOND, else ``skipped_parser_hit`` when one kept its own tool's
    MIBiG hit (antiSMASH's KnownClusterBlast), else ``no_query_proteins``, whose ``reason`` is the first prediction's. The predictions'
    records are kept in the order of ``predictions``. ``None`` when no prediction carries a record: the search was skipped, or the BGC has
    no tool prediction (the whole-sequence BGC of a Gene Prediction input); a view then reads "not recorded", never "not searched".
    """
    records = [p.mibig_search for p in predictions if p.mibig_search is not None]
    if not records:
        return None
    states = {record.status for record in records}
    if "searched" in states:
        return MibigBgcSearch(status="searched", predictions=records)
    if "skipped_parser_hit" in states:
        return MibigBgcSearch(status="skipped_parser_hit", predictions=records)
    reason = next((record.reason for record in records if record.reason), None)
    return MibigBgcSearch(status="no_query_proteins", reason=reason, predictions=records)


def merge_reference_family(predictions: Sequence[RawBGC]) -> ReferenceFamily | None:
    """The MIBiG entries in the BiG-SCAPE families of a consolidated BGC's tool predictions (T451), or ``None``.

    Each prediction's staged record may sit in a family that holds MIBiG entries
    (:func:`~funsuite_bgc_np.bigscape.annotate_raw_bgcs_with_bigscape`); an entry that two of them reach is listed once, with
    the smallest pair distance BiG-SCAPE wrote for it (an entry reached with no pair last) and every record and tool that
    reached it. Nothing is scored: the order is BiG-SCAPE's distance and then the accession.
    """
    entries: dict[str, dict[str, Any]] = {}
    run: dict[str, Any] = {}
    for p in predictions:
        for member in p.metadata.get("reference_family") or []:
            run = run or p.metadata.get("reference_family_run") or {}
            entry = entries.setdefault(
                member["accession"], {**{k: member.get(k) for k in ("family_id", "distance", "jaccard", "adjacency", "dss")}, "via_records": [], "via_tools": []}
            )
            if member.get("distance") is not None and (entry["distance"] is None or member["distance"] < entry["distance"]):
                entry.update({k: member.get(k) for k in ("family_id", "distance", "jaccard", "adjacency", "dss")})
            if member["via_record"] not in entry["via_records"]:
                entry["via_records"].append(member["via_record"])
            if member["via_tool"] not in entry["via_tools"]:
                entry["via_tools"].append(member["via_tool"])
    if not entries:
        return None
    ordered = sorted(entries.items(), key=lambda kv: (kv[1]["distance"] is None, kv[1]["distance"] or 0.0, kv[0]))
    members = [ReferenceFamilyMember(accession=accession, **entry) for accession, entry in ordered]
    return ReferenceFamily(
        method=run["method"],
        mibig_version=run["mibig_version"],
        cutoff=run["cutoff"],
        family_ids=sorted({m.family_id for m in members}),
        references=members,
    )


def _base_accession(accession: str) -> str:
    """A MIBiG accession without its version suffix (``BGC0001067.5`` and ``BGC0001067`` are one entry)."""
    return accession.split(".")[0]


def part_predictions(predictions: Sequence[RawBGC], start: int, end: int) -> tuple[list[RawBGC], list[RawBGC]]:
    """``(own, spanning)``: the predictions that lie wholly inside the part ``start``-``end`` of a split BGC, and the others, which
    overlap it and reach into another part (the antiSMASH region, a FunBGCeX cluster that holds two anchors). A record of the first kind
    belongs to the part alone; a record of the second is shared by every part it spans (T443 part c)."""
    own = [p for p in predictions if start <= p.start and p.end <= end]
    return own, [p for p in predictions if not (start <= p.start and p.end <= end)]


def part_reference_family(
    predictions: Sequence[RawBGC], genes: Sequence[GeneFeature], start: int, end: int
) -> tuple[ReferenceFamily | None, list[str]]:
    """``(reference family, accessions left out)`` of the part ``start``-``end`` of a split BGC (T443 part c, T451).

    BiG-SCAPE puts each *record* in a family, so what a family says belongs to the part only for a record that lies wholly inside
    it. The MIBiG entries reached through the part's own records are the part's. An entry reached only through a record that spans
    the cut is the part's only when antiSMASH's KnownClusterBlast paired that entry with a gene of the part (the donor pairings of
    the antiSMASH regions among ``predictions``, by accession without version); an entry with no such pairing cannot be placed in
    one part (no pairing at all) and is **left out of every part's family** and returned, sorted, so the BGC can say so: nothing is copied from the
    whole and nothing is guessed.
    """
    own, spanning = part_predictions(predictions, start, end)
    paired: dict[str, set[str]] = {}
    for p in predictions:
        if p.antismash_structure is not None:
            for donor in p.antismash_structure.donors:
                paired.setdefault(_base_accession(donor.accession), set()).update(donor.genes)
    tags = {gene.locus_tag for gene in genes}
    kept = list(own)
    for p in spanning:
        members = p.metadata.get("reference_family") or []
        placed = [m for m in members if paired.get(_base_accession(m["accession"]), set()) & tags]
        if placed:
            kept.append(p.model_copy(update={"metadata": {**p.metadata, "reference_family": placed}}))
    family = merge_reference_family(kept)
    held = {m.accession for m in family.references} if family is not None else set()
    unplaced = {
        m["accession"] for p in spanning for m in (p.metadata.get("reference_family") or []) if not paired.get(_base_accession(m["accession"]))
    }
    return family, sorted(unplaced - held)


def part_funbgcs_similar(
    predictions: Sequence[RawBGC],
    anchors: Sequence[BgcAnchor],
    component_anchors: Sequence[BgcAnchor],
    component_genes: Sequence[GeneFeature],
) -> tuple[FunbgcsSimilarBgc | None, str | None]:
    """``(FunBGCeX's "Similar BGC", where it came from)`` for a part of a split BGC (T473).

    The entry is the one of a FunBGCeX cluster that **holds an anchor of the part** (:func:`~funsuite_bgc_np.consolidation.split.holds_anchor`),
    the highest similarity when several do; a cluster that only overlaps the part, and holds none of its anchors, says nothing about it.
    FunBGCeX gives no per-gene pairing, so a cluster that holds the anchors of several parts cannot be told per part: every one of them
    takes its entry and the second item is ``<tool>:<original id>`` of that cluster (``metadata.funbgcs_similar_bgc_from``, the other
    parts share it); it is ``None`` when the cluster holds this part's anchors alone.
    """
    by_tag = {gene.locus_tag: gene for gene in component_genes}
    best: RawBGC | None = None
    best_entry: FunbgcsSimilarBgc | None = None
    for prediction in predictions:
        entry = prediction.funbgcs_similar_bgc
        if entry is None or not any(a.locus_tag in by_tag and holds_anchor(prediction, a, by_tag[a.locus_tag]) for a in anchors):
            continue
        if best_entry is None or (entry.similarity or 0.0) > (best_entry.similarity or 0.0):
            best, best_entry = prediction, entry
    if best is None:
        return None, None
    own = {a.locus_tag for a in anchors}
    shared = any(
        a.locus_tag not in own and a.locus_tag in by_tag and holds_anchor(best, a, by_tag[a.locus_tag]) for a in component_anchors
    )
    return best_entry, (f"{best.tool_name}:{best.original_id}" if shared else None)


def core_extent_genes_of(core: CoreExtent | None) -> frozenset[str] | None:
    """The locus tags of a BGC's core extent (the genes of all its runs), ``frozenset()`` for an empty core and ``None`` for a BGC
    that records none (a report written before T443 part b): the denominator of the MIBiG label rule's query-coverage floor (T503)."""
    if core is None:
        return None
    return frozenset(tag for run in core.runs for tag in run.genes)


def judge_mibig_hits(
    predictions: Sequence[RawBGC],
    evidences: Sequence[ToolEvidence],
    genes: Sequence[GeneFeature],
    core_extent_genes: Collection[str] | None = None,
) -> dict[str, Any] | None:
    """The MIBiG analogue of one consolidated BGC, and the judged hits kept in its tool predictions' evidence (T479).

    ``evidences`` are the predictions' ``ToolEvidence`` in the same order. For each prediction with a rank-1 hit
    (``RawBGC.mibig_top_hit``) the hit is judged against this BGC's own genes and the prediction's core genes
    (:func:`~funsuite_bgc_np.consolidation.mibig_label.annotate_hit`; the query-coverage floor is read over ``core_extent_genes``, the
    genes of this BGC's core extent, T503: the caller computes the core first); the prediction's evidence then holds it, and the
    ranked hits FunSuite's search kept after it, as ``metadata["mibig_hits"]`` (an antiSMASH prediction held none until now,
    so ``tool_predictions_ranked_first`` of BGC Annotate's ``mibig_hit`` could not name it). Nothing of a ``RawBGC`` is
    changed, because a split BGC's parts share their predictions (T443 part c) and judge the same hit for different genes.
    The analogue is :func:`~funsuite_bgc_np.consolidation.mibig_label.choose_analogue` over the rank-1 hits, leaving out a
    hit none of whose recorded pairs is a gene of this BGC: the prediction spans a split BGC (T443 part c), the hit belongs to
    the part that holds the paired genes, and the other part has no hit.
    """
    rule = LabelRule.from_defaults()
    bgc_genes = {gene.locus_tag for gene in genes}
    query_genes = [(gene.locus_tag, gene.strand) for gene in genes]  # the BGC's order, for the collinearity of each hit (T599)
    firsts: list[dict[str, Any]] = []
    for prediction, evidence in zip(predictions, evidences, strict=True):
        first = prediction.mibig_top_hit
        if not first:
            continue
        core = set(prediction.core_genes or [])
        judged_first = annotate_hit(
            first, bgc_genes=bgc_genes, core_genes=core, core_extent_genes=core_extent_genes, rule=rule, query_genes=query_genes
        )
        kept = prediction.metadata.get("mibig_hits")
        later = [hit for hit in kept[1:] if isinstance(hit, dict)] if isinstance(kept, list) else []
        evidence.metadata["mibig_hits"] = [
            judged_first,
            *(
                annotate_hit(hit, bgc_genes=bgc_genes, core_genes=core, core_extent_genes=core_extent_genes, rule=rule, query_genes=query_genes)
                for hit in later
            ),
        ]
        if pairs_no_gene_of_bgc(judged_first):
            continue  # every pair lies on another part of a split BGC: it stays in the evidence above, but is no hit of THIS BGC
        firsts.append(judged_first)
    chosen = choose_analogue(firsts)
    return dict(chosen) if chosen is not None else None


def part_ranked_hits(prediction: RawBGC) -> list[dict[str, Any]]:
    """Every ranked MIBiG hit of a tool prediction, in the tool's ranking order (T473): the whole of antiSMASH's KnownClusterBlast
    ranking of a region (``AntismashDonor.hit`` of the entries that paired a gene; rank 1 alone is ``RawBGC.mibig_top_hit``), else the
    ranking FunSuite's search kept (``metadata["mibig_hits"]``), else the rank-1 hit alone. A part of a split BGC chooses among them
    because the rank-1 hit of a prediction that spans the cut names one of the parts."""
    structure = prediction.antismash_structure
    hits = [donor.hit for donor in structure.donors if donor.hit] if structure is not None else []
    if not hits:
        kept = prediction.metadata.get("mibig_hits")
        hits = [hit for hit in kept if isinstance(hit, dict)] if isinstance(kept, list) else []
    if not hits and prediction.mibig_top_hit:
        hits = [prediction.mibig_top_hit]
    return hits


def _cut_to_genes(hit: dict[str, Any], genes: Collection[str]) -> dict[str, Any]:
    """``hit`` with ``synteny_genes`` cut to the pairs whose query gene is one of ``genes`` (``pairs_outside_bgc`` counts the others)."""
    pairs = hit.get("synteny_genes")
    if not isinstance(pairs, list):
        return hit
    return {**hit, "synteny_genes": [pair for pair in pairs if not isinstance(pair, dict) or pair.get("source_locus") in genes]}


def judge_part_mibig_hits(
    predictions: Sequence[RawBGC],
    evidences: Sequence[ToolEvidence],
    genes: Sequence[GeneFeature],
    core_extent_genes: Collection[str] | None = None,
) -> dict[str, Any] | None:
    """The MIBiG hit of one **part of a split BGC**, and the hits kept in its tool predictions' evidence (T473).

    :func:`judge_mibig_hits` reads the rank-1 hit of each prediction, which for an antiSMASH region or a FunBGCeX cluster that spans the
    cut names one of the parts and leaves the others none. Here every ranked hit of every prediction (:func:`part_ranked_hits`: the
    whole KnownClusterBlast ranking of an antiSMASH region) is judged for the part by the same functions
    (:func:`~funsuite_bgc_np.consolidation.mibig_label.annotate_hit`: its pairs on the part's genes only, the query-coverage floor over
    the part's core extent), a hit that paired no gene of the part is left out, and the part's hit is
    :func:`~funsuite_bgc_np.consolidation.mibig_label.choose_analogue` over what is left: a hit that may name the part first, then
    the highest KnownClusterBlast score. Every record keeps ``synteny_genes`` cut to the part's genes (``pairs_outside_bgc`` counts the
    pairs that lay in another part), and a prediction's evidence holds the hits that paired a gene of the part, in its ranking order.
    """
    rule = LabelRule.from_defaults()
    bgc_genes = {gene.locus_tag for gene in genes}
    query_genes = [(gene.locus_tag, gene.strand) for gene in genes]  # the part's order, for the collinearity of each hit (T599)
    judged_all: list[dict[str, Any]] = []
    for prediction, evidence in zip(predictions, evidences, strict=True):
        core = set(prediction.core_genes or [])
        judged: list[dict[str, Any]] = []
        for hit in part_ranked_hits(prediction):
            one = annotate_hit(hit, bgc_genes=bgc_genes, core_genes=core, core_extent_genes=core_extent_genes, rule=rule, query_genes=query_genes)
            if not one.get("query_genes_hit"):
                continue  # no pair lies on a gene of the part (every one is on another part, or none is recorded): it is no hit of this part
            judged.append(_cut_to_genes(one, bgc_genes))
        if judged:
            evidence.metadata["mibig_hits"] = judged
        else:
            evidence.metadata.pop("mibig_hits", None)  # the prediction's own ranking is another part's: none of it is this part's evidence
        judged_all.extend(judged)
    chosen = choose_analogue(judged_all)
    return dict(chosen) if chosen is not None else None


#: The gene kinds ``GeneFeature.function`` holds: antiSMASH's own vocabulary (its region GenBank's ``gene_kind``),
#: which CoreFinder's five labels share (``docs/data_dictionary.md`` §3).
CORE_GENE_KIND = "biosynthetic"
TAILORING_GENE_KIND = "biosynthetic-additional"
NO_GENE_KIND = "other"
#: The kinds a label writes as they are, when it calls the gene neither core nor tailoring.
CARRIED_GENE_KINDS = ("transport", "regulatory")


def gene_kind_after_label(
    function: str,
    is_core: bool,
    *,
    label_is_core: bool,
    label_is_tailoring: bool,
    label_kind: str | None,
) -> tuple[bool, str]:
    """``(is_core, function)`` of a gene once one BGC Mining tool's label of it is read: the one rule of both routes (T358).

    A label reaches a gene in two ways, and both apply this rule, in the order the labels are read: the merger
    (:meth:`ConsensusMerger._consolidate_genes`: prediction by prediction, its core genes then its ``gene_annotations``,
    antiSMASH's ``gene_kind`` among them; the CoreFinder summary of the ``corefinder_annotation`` rule after the
    predictions that place a BGC) and the CoreFinder run of ``funsuite consolidate --run-corefinder``
    (``ConsolidationEngine.integrate_corefinder_results``, read after the merge).

    - A core call makes the gene core and ``biosynthetic``, whatever it was.
    - A core gene keeps ``biosynthetic`` against any later label.
    - Otherwise a tailoring call gives ``biosynthetic-additional`` and a ``transport`` or ``regulatory`` kind gives that
      kind, replacing what an earlier tool gave.
    - ``other``, no kind, or any other word (antiSMASH's ``resistance`` is not carried) changes nothing.
    """
    if label_is_core:
        return True, CORE_GENE_KIND
    if is_core:
        return True, function
    if label_is_tailoring:
        return False, TAILORING_GENE_KIND
    if label_kind in CARRIED_GENE_KINDS:
        return False, label_kind
    return False, function


class ConsensusMerger:
    """FunSuite sweeping window consensus merger with zero data loss."""

    def __init__(
        self,
        min_overlap_bp: int = TOOL_DEFAULTS["consolidation"]["min_overlap_bp"],
        min_overlap_fraction: float = TOOL_DEFAULTS["consolidation"]["min_overlap_fraction"],
        captain_max_distance_bp: int = TOOL_DEFAULTS["consolidation"]["captain_max_distance_bp"],
        split_parameters: SplitParameters | None = None,
    ) -> None:
        self.min_overlap_bp = min_overlap_bp
        self.min_overlap_fraction = min_overlap_fraction
        #: The constants of the split rule (T443 part c): ``TOOL_DEFAULTS["split_rule"]``, unless a caller hands others (a test).
        self.split_parameters = split_parameters or SplitParameters.from_defaults()
        #: What the split rule decided for each consensus BGC that held two or more anchors, in the order of the last :meth:`merge`.
        self.split_decisions: list[SplitDecision] = []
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
        Each gene's ``origins`` carry the ``method`` of the record they came from (T269: BGC
        Annotate's ``context_ingest`` cites CoreFinder's labels by it).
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
        self.split_decisions = []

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
                consolidated_bgcs.extend(
                    self._synthesize_component(
                        cluster_idx=cluster_counter,
                        scaffold=scaffold,
                        predictions=comp,
                        captains=captains,
                        assembly_record=assembly_record,
                        unplaced_bgcs=unplaced_bgcs,
                    )
                )

        return consolidated_bgcs

    def whole_sequence_bgcs(
        self,
        assembly_record: Any | None,
        captains: Sequence[StarfishCaptain] | None = None,
        *,
        detectors_asked: Sequence[str] = (),
        fbgm_evidence_only: int = 0,
    ) -> tuple[list[ConsolidatedBGC], str | None]:
        """The one consensus BGC of a Gene Prediction Starship no tool called (T589): ``([bgc], None)``, or ``([], why not)``.

        The BGC spans the record (1 to its length) with every CDS of it; it has no tool prediction, so no detector support, tier
        ``Low``, class ``Other`` and an empty core (a FunSuite rule, ``WholeSequenceBgc``). It is built by the same code as any consensus BGC,
        with no prediction to read, so its envelope, core record, split record, captain proximity and organism are made as theirs. Only
        a single-record assembly with a known length and at least one gene is made: what Gene Prediction hands over is one sequence; anything else is not guessed.
        """
        if isinstance(assembly_record, dict):
            records = {rec.id: rec for rec in assembly_record.values() if getattr(rec, "id", "")}
        elif isinstance(assembly_record, list):
            records = {rec.id: rec for rec in assembly_record if getattr(rec, "id", "")}
        elif assembly_record is not None and getattr(assembly_record, "id", ""):
            records = {assembly_record.id: assembly_record}
        else:
            records = {}
        if len(records) != 1:
            return [], (
                f"the input holds {len(records)} sequence record(s) and the rule needs exactly one (Gene Prediction takes one sequence); "
                "no whole-sequence BGC is made"
            )
        (scaffold, record), = records.items()
        length = self._contig_length(scaffold, assembly_record)
        if not length:
            return [], "the length of the sequence is not known, so no span can be recorded; no whole-sequence BGC is made"
        genes = self._consolidate_genes(
            scaffold=scaffold, max_start=1, max_end=length, predictions=[], assembly_record=assembly_record, unplaced_bgcs=[]
        )
        if not genes:
            return [], "Gene Prediction kept no gene on the sequence, so there is nothing to analyse as a BGC; no whole-sequence BGC is made"
        bgc = self._build_bgc(
            f"BGC_001_{scaffold}", scaffold, [], genes, 1, length, list(captains or []), assembly_record, [],
            anchors=[], split_from=None, split_version=split_rule_version(self.split_parameters),
        )
        bgc.method = WHOLE_STARSHIP_BGC_METHOD
        bgc.whole_sequence = whole_sequence_record(
            detectors_asked=list(detectors_asked), start=1, end=length, gene_count=len(genes), fbgm_evidence_only=fbgm_evidence_only
        )
        if bgc.core is not None and bgc.core.status == "empty":
            bgc.core = bgc.core.model_copy(update={"reason": f"{bgc.core.reason}; {NO_CORE_REASON}" if bgc.core.reason else NO_CORE_REASON})
        return [bgc], None

    def genes_outside_bgcs(self, assembly_record: Any | None, bgcs: Sequence[ConsolidatedBGC]) -> list[OutsideBgcGene]:
        """Every gene of the input that no BGC of ``bgcs`` lists, in record then position order (T614: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept).

        The genes are made by the same code as a BGC's (:meth:`_consolidate_genes` over the whole record, with no prediction to read): the input's identity (locus
        tag, labels, coordinates, strand), the kind ``NO_GENE_KIND`` and no detector support. A gene a BGC lists, in any of its parts, is not outside. Each record of the
        assembly is read once (the dictionary's unversioned aliases are not records of their own).
        """
        if isinstance(assembly_record, dict):
            records = {rec.id: rec for rec in assembly_record.values() if getattr(rec, "id", "")}
        elif isinstance(assembly_record, list):
            records = {rec.id: rec for rec in assembly_record if getattr(rec, "id", "")}
        elif assembly_record is not None and getattr(assembly_record, "id", ""):
            records = {assembly_record.id: assembly_record}
        else:
            records = {}
        listed = {gene.locus_tag for bgc in bgcs for gene in bgc.genes}
        outside: list[OutsideBgcGene] = []
        for scaffold in records:
            length = self._contig_length(scaffold, assembly_record)
            if not length:
                continue
            genes = self._consolidate_genes(
                scaffold=scaffold, max_start=1, max_end=length, predictions=[], assembly_record=assembly_record, unplaced_bgcs=[]
            )
            outside.extend(
                OutsideBgcGene(**gene.model_dump(), scaffold=scaffold) for gene in genes if gene.locus_tag not in listed
            )
        return outside

    def _synthesize_component(
        self,
        cluster_idx: int,
        scaffold: str,
        predictions: list[RawBGC],
        captains: Sequence[StarfishCaptain],
        assembly_record: Any | None,
        unplaced_bgcs: list[RawBGC],
    ) -> list[ConsolidatedBGC]:
        """The consensus BGC(s) of one component: one, or, when it holds several independent core anchors, one per part (T443 part c).

        The component's genes and anchors are read once; an unsplit component is built exactly as it always was (its id is the one the
        counter gives it), a split one becomes ``BGC_<NNN><letter>_<scaffold>`` parts, each built from its own genes, the predictions
        that overlap it and its own span (the whole's start for the first part and end for the last; a gene hull between parts).
        """
        max_start, max_end = calculate_boundary_span(predictions)
        genes = self._consolidate_genes(
            scaffold=scaffold,
            max_start=max_start,
            max_end=max_end,
            predictions=predictions,
            assembly_record=assembly_record,
            unplaced_bgcs=unplaced_bgcs,
        )
        whole_id = f"BGC_{cluster_idx:03d}_{scaffold}"
        plan = plan_split(genes, predictions, bgc_id=whole_id, parameters=self.split_parameters)
        version = split_rule_version(self.split_parameters)
        if not plan.is_split:
            if plan.decision is not None:
                self.split_decisions.append(plan.decision)
            return [
                self._build_bgc(
                    whole_id, scaffold, predictions, genes, max_start, max_end, captains, assembly_record, unplaced_bgcs,
                    anchors=plan.anchors, split_from=None, split_version=version,
                )
            ]
        ordered = sorted(genes, key=lambda gene: (gene.start, gene.end, gene.locus_tag))
        ids = part_ids(cluster_idx, scaffold, len(plan.parts))
        bgcs: list[ConsolidatedBGC] = []
        for k, (first, last) in enumerate(plan.parts):
            part_genes = ordered[first : last + 1]
            start = max_start if k == 0 else min(gene.start for gene in part_genes)
            end = max_end if k == len(plan.parts) - 1 else max(gene.end for gene in part_genes)
            overlapping = [
                p for p in predictions if calculate_interval_overlap(start, end, p.start, p.end) >= max(1, self.min_overlap_bp)
            ]
            bgcs.append(
                self._build_bgc(
                    ids[k], scaffold, overlapping or predictions, part_genes, start, end, captains, assembly_record, unplaced_bgcs,
                    anchors=anchors_of_part(plan.anchors, part_genes), split_from=whole_id, split_version=version,
                    component_anchors=plan.anchors, component_genes=genes,
                )
            )
        decision = plan.decision.model_copy(update={"parts": ids})  # type: ignore[union-attr]
        self.split_decisions.append(decision)
        return bgcs

    def _build_bgc(
        self,
        bgc_id: str,
        scaffold: str,
        predictions: list[RawBGC],
        genes: list[GeneFeature],
        max_start: int,
        max_end: int,
        captains: Sequence[StarfishCaptain],
        assembly_record: Any | None,
        unplaced_bgcs: list[RawBGC],
        *,
        anchors: list[BgcAnchor],
        split_from: str | None,
        split_version: str,
        component_anchors: Sequence[BgcAnchor] = (),
        component_genes: Sequence[GeneFeature] = (),
    ) -> ConsolidatedBGC:
        # Refined CASSIS promoter boundaries: the span of the first cassis.pl (``CASSIS``) record (T33). Since T369
        # an anchor has one such record, its cluster with the most genes (``parsers/cassis.py``), so a second record
        # here is another anchor's: the choice below is between anchors, never between two predictions of one.
        cassis_bounds: tuple[int, int] | None = None
        for p in predictions:
            if p.tool_name.lower() == "cassis":
                cassis_bounds = (p.start, p.end)
                break

        # Every CASSIS prediction that came with these records, of antiSMASH's own CASSIS and of cassis.pl alike
        # (T259), the ones FunSuite did not keep as the anchor's prediction too (T369): boundary evidence, listed and
        # never chosen between here; it adds no tool to the tier below.
        cassis_evidence: list[CassisBoundaryEvidence] = sorted(
            (evidence for p in predictions for evidence in p.cassis_boundary_evidence),
            key=lambda e: (e.start, e.end, e.anchor, e.method, e.source_id),
        )

        # Detectors only (T447): an annotator is never a tool that predicted the BGC (``detector_tool_names``)
        unique_tools = detector_tool_names(p.tool_name for p in predictions)
        tool_count = len(unique_tools)

        # Consensus Class. A part of a split BGC is the synthesis of the classes of its own anchors, not of the predictions that overlap
        # it (an antiSMASH region or a FunBGCeX cluster that spans the cut names every part's class), and records how (T473).
        classes = [p.raw_class for p in predictions]
        class_basis: dict[str, Any] | None = None
        if split_from:
            consensus_class, class_basis = part_class(anchors)
        else:
            consensus_class = synthesize_consensus_class(classes)

        # Lossless tool predictions (Zero Data Loss)
        tool_evidences: list[ToolEvidence] = [p.to_evidence() for p in predictions]

        # The two nested extents (T443 part b): the envelope is the span and the genes above, the core the genes the detectors
        # agree on inside it. Every gene's detector_support then says whether it is in the core and why. Nothing above changes.
        # The core is computed BEFORE the MIBiG analogue below (T503, board decision 61): the label rule's query-coverage floor
        # is read over the genes of the core extent, not over the envelope.
        contig_length = self._contig_length(scaffold, assembly_record)
        envelope = envelope_extent(max_start, max_end, len(genes), contig_length)
        core = compute_core_extent(
            genes,
            predictions,
            contig_length=contig_length,
            captain_gene_ids={captain.gene_id for captain in captains if captain.contig == scaffold},
        )
        apply_core_to_genes(genes, core.bases)

        # The evidence tier (T443 part d, board decisions 56 and 77): how many independent detector types support the genes of the core, read
        # from each gene's detector_support AFTER the core has marked its genes. It replaces the tool-count tier; nothing above or below moves.
        consensus_tier, tier_basis = compute_evidence_tier(genes, unique_tools)

        # The BGC's MIBiG analogue (T479, board decisions 56 and 58, comparison rows C14-C16). Each tool prediction's rank-1 hit is
        # judged for THIS BGC (its coverage metrics, its one-to-one similarity, whether it may name the BGC) and every kept ranked
        # hit stays in that prediction's evidence; the BGC's ``mibig_top_hit`` is the hit that may name it with the highest
        # KnownClusterBlast score, else the best hit by the same key as evidence only (``label_eligible`` false). Every
        # ``mibig_top_hit`` is a MIBiG hit (antiSMASH's KnownClusterBlast or FunSuite's search): FunBGCeX's own FunBGCs entry is
        # carried apart, below, and never takes part in this comparison (T134).
        # A part of a split BGC chooses among every ranked hit of its predictions, the whole KnownClusterBlast ranking of the region
        # included, the pairs on its own genes alone (T473).
        if split_from:
            top_mibig = judge_part_mibig_hits(predictions, tool_evidences, genes, core_extent_genes_of(core.core))
        else:
            top_mibig = judge_mibig_hits(predictions, tool_evidences, genes, core_extent_genes_of(core.core))

        # FunBGCeX's "Similar BGC" (an entry of the FunBGCs database, not MIBiG): the record with
        # the highest similarity when several FunBGCeX predictions were merged into this BGC. A part of a split BGC takes the
        # entry of the FunBGCeX cluster that holds one of its anchors (T473).
        funbgcs_entry: FunbgcsSimilarBgc | None = None
        funbgcs_from: str | None = None
        if split_from:
            funbgcs_entry, funbgcs_from = part_funbgcs_similar(predictions, anchors, component_anchors, component_genes)
        else:
            for p in predictions:
                entry = p.funbgcs_similar_bgc
                if entry is not None and (
                    funbgcs_entry is None or (entry.similarity or 0.0) > (funbgcs_entry.similarity or 0.0)
                ):
                    funbgcs_entry = entry

        # Check GCF ID assigned from BiG-SCAPE. A part of a split BGC (T443 part c) takes the family of its own records first; a record
        # that spans the cut belongs to every part it spans, so its family is the part's only when no own record has one, and the BGC says so.
        own, spanning = part_predictions(predictions, max_start, max_end) if split_from else (list(predictions), [])
        if split_from:  # a spanning record names the part's family only when it holds one of the part's own anchors (T473)
            by_tag = {gene.locus_tag: gene for gene in component_genes}
            spanning = [p for p in spanning if any(a.locus_tag in by_tag and holds_anchor(p, a, by_tag[a.locus_tag]) for a in anchors)]
        assigned_gcf: str | None = None
        gcf_from: str | None = None
        for p in [*own, *spanning]:
            gcf = p.metadata.get("gcf_id") or p.metadata.get("bigscape_family")
            if gcf:
                assigned_gcf = gcf
                gcf_from = f"{p.tool_name}:{p.original_id}" if p in spanning else None
                break

        reference_family_left_out: list[str] = []
        if split_from:
            reference_family, reference_family_left_out = part_reference_family(predictions, genes, max_start, max_end)
        else:
            reference_family = merge_reference_family(predictions)
        for evidence in tool_evidences:  # the BGC's reference_family holds them once, with the records they came through (T451)
            evidence.metadata.pop("reference_family", None)
            evidence.metadata.pop("reference_family_run", None)

        # Mobilome: the nearest candidate captain within the threshold and its orientation against
        # the BGC's first gene, read from the consolidated genes above, and (T632) the same facts
        # for every captain on the contig, whatever its distance; never a Starship link in one genome
        mobilome = MobilomeContext(
            nearest_captain=nearest_captain_proximity(
                scaffold, max_start, max_end, captains, self.captain_max_distance_bp, genes
            ),
            captains=captain_proximities(scaffold, max_start, max_end, captains, genes),
        )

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
            "tools": unique_tools,
        }
        if assigned_gcf:
            meta_dict["gcf_id"] = assigned_gcf
        if gcf_from:  # a part whose family is that of a record spanning the cut (shared with the other parts)
            meta_dict["gcf_id_from"] = gcf_from
        if reference_family_left_out:  # entries reached only through a record spanning the cut that no pairing places in this part
            meta_dict["reference_family_unplaced"] = reference_family_left_out
        if class_basis is not None:  # how a part's consensus_class was made (T473)
            meta_dict["class_basis"] = class_basis
        if funbgcs_from:  # a part whose FunBGCs entry is that of a FunBGCeX cluster that holds the anchors of other parts too (T473)
            meta_dict["funbgcs_similar_bgc_from"] = funbgcs_from

        return ConsolidatedBGC(
            consolidated_id=bgc_id,
            scaffold=scaffold,
            consensus_class=consensus_class,
            consensus_tier=consensus_tier,
            max_start=max_start,
            max_end=max_end,
            organism=bgc_organism,
            strain=bgc_strain,
            cassis_boundaries=cassis_bounds,
            cassis_boundary_evidence=cassis_evidence,
            genes=genes,
            envelope=envelope,
            core=core.core,
            split_from=split_from,
            split_rule_version=split_version,
            anchors=anchors,
            tier_rule_version=evidence_tier_version(),
            tier_basis=tier_basis,
            tool_predictions=tool_evidences,
            mobilome=mobilome,
            gcf_id=assigned_gcf,
            reference_family=reference_family,
            mibig_top_hit=top_mibig,
            mibig_search=rollup_mibig_search(predictions),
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

    def _assembly_record_of(self, scaffold: str, assembly_record: Any | None) -> Any | None:
        """The assembly record of ``scaffold``, or ``None``: the one place the lookup lives (genes and contig length read it).

        The scaffold is a record id (T107). A name that is not one is looked up as a version alias of a record, and only when
        exactly one record has it: never the first of several (``NC_007198.1`` / ``NC_007198.2``).
        """
        if assembly_record is None:
            return None
        if isinstance(assembly_record, dict):
            rec = assembly_record.get(scaffold)
            return rec if rec is not None else self._unique_alias_record(scaffold, assembly_record.values())
        if isinstance(assembly_record, list):
            rec = next((r for r in assembly_record if getattr(r, "id", "") == scaffold), None)
            return rec if rec is not None else self._unique_alias_record(scaffold, assembly_record)
        if hasattr(assembly_record, "features"):
            r_id = getattr(assembly_record, "id", "")
            if not r_id or r_id == scaffold or r_id.split(".")[0] == scaffold.split(".")[0]:
                return assembly_record
        return None

    def _contig_length(self, scaffold: str, assembly_record: Any | None) -> int | None:
        """The length of the contig of ``scaffold`` in bp, or ``None`` when no assembly record gives it (never guessed)."""
        rec = self._assembly_record_of(scaffold, assembly_record)
        try:
            return len(rec.seq) if rec is not None and getattr(rec, "seq", None) is not None else None
        except TypeError:  # a record whose sequence has no length
            return None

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
        rec = self._assembly_record_of(scaffold, assembly_record)

        from .genome_io import extract_gene_identity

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
                    # Identity only (decision 34, T261): locus tag, labels, coordinates (1-based inclusive) and strand
                    # (0, "not recorded", for a CDS with no single strand, never forward: T176). No functional
                    # annotation of the input file reaches the gene.
                    identity = extract_gene_identity(
                        feat, related_gene_feat=gene_feat_map.get(feat.qualifiers.get("locus_tag", [None])[0])
                    )
                    locus = identity["locus_tag"]
                    if locus and identity["start"] <= max_end and identity["end"] >= max_start:
                        gene_map[locus] = {
                            **identity,
                            "function": NO_GENE_KIND,
                            "is_core": False,
                            "domains": [],
                            "origins": [],
                        }

        # 2. Gather gene annotations and origins across predictions
        all_preds = list(predictions) + unplaced_bgcs
        for p in all_preds:
            # Check core genes
            for cg in p.core_genes:
                if cg in gene_map:
                    gene_map[cg]["is_core"], gene_map[cg]["function"] = gene_kind_after_label(
                        gene_map[cg]["function"],
                        gene_map[cg]["is_core"],
                        label_is_core=True,
                        label_is_tailoring=False,
                        label_kind=CORE_GENE_KIND,
                    )
                    gene_map[cg]["origins"].append(
                        ToolEvidence(
                            tool_name=p.tool_name,
                            original_id=p.original_id,
                            raw_class=p.raw_class,
                            start=gene_map[cg]["start"],
                            end=gene_map[cg]["end"],
                            score=p.score,
                            method=p.method,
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
                                method=p.method,
                                metadata={"role": "cluster_member"},
                            )
                        )

            # The gene kinds a tool labelled (antiSMASH's gene_kind, CoreFinder's labels): the rule both routes share
            if p.gene_annotations:
                for locus, ann in p.gene_annotations.items():
                    if locus in gene_map:
                        gene_map[locus]["is_core"], gene_map[locus]["function"] = gene_kind_after_label(
                            gene_map[locus]["function"],
                            gene_map[locus]["is_core"],
                            label_is_core=bool(ann.get("is_core", False)),
                            label_is_tailoring=bool(ann.get("is_tailoring", False)),
                            label_kind=ann.get("function"),
                        )

                        gene_map[locus]["origins"].append(
                            ToolEvidence(
                                tool_name=p.tool_name,
                                original_id=p.original_id,
                                raw_class=p.raw_class,
                                start=gene_map[locus]["start"],
                                end=gene_map[locus]["end"],
                                score=p.score,
                                method=p.method,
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
                    domains=g_data["domains"],
                    origins=g_data["origins"],
                    # Which detectors predicted the gene, by type (T443 a): a record only, the genes above are unchanged
                    detector_support=compute_gene_support(
                        g_data["locus_tag"], g_data["start"], g_data["end"], predictions
                    ),
                )
            )

        return features
