"""Splitting a consensus BGC that holds several independent core anchors (T443 part c).

The consensus envelope (:func:`~funsuite_bgc_np.consolidation.consolidator.calculate_boundary_span`) joins every prediction that
overlaps another by 1 bp, so one consensus BGC can hold the backbones of several clusters: on Af293 ``BGC_050`` holds the
fumitremorgin, fumagillin and pseurotin clusters (audit C02) and ``BGC_044`` the gliotoxin NRPS and an unrelated terpene synthase
(CHEM-03). This module decides, from what the consolidation already records and from antiSMASH's own protoclusters, whether a
consensus BGC is several, and where. It is a FunSuite heuristic (``method`` ``funsuite-heuristic:split-independent-anchors``);
nothing here runs a tool.

Board decisions 56 (the rule, provisional, numbers in ``TOOL_DEFAULTS["split_rule"]``, versioned) and 57 (2026-10-28, against the
recommendation: fumagillin and pseurotin are two BGCs, so **two anchors that share a FunBGCeX cluster are still independent**; only
one antiSMASH protocluster, one antiSMASH hybrid rule or one curated donor entry holding both makes them one).

**Anchors.** An anchor is a core gene (a gene a detector calls a core gene, :func:`~funsuite_bgc_np.consolidation.core_extent.backbone_calls`)
of a scaffold-forming class: NRPS, PKS, terpene synthase, isocyanide synthase and the other classes the user-approved routing mapping
marks ``scaffold`` (``routing_mapping.py``, T226; the class of a gene is read from the labels the detectors wrote: FunBGCeX's
``core_labels``, f-BGM's ``putative_core_enzyme``, icsBGC's anchors, and the rule of the antiSMASH protocluster whose core holds the
gene), or a DMATS (``INDOLE_DMATS``, a class that forms no scaffold) when no core gene of the BGC is of a scaffold-forming class.
A tailoring core (a prenyltransferase, a terpene precursor synthase) is never an anchor. A label the mapping does not have gives no class.

**Which anchors are one BGC.** Two anchors are joined (one group) when any of these holds:

1. ``protocluster``: one antiSMASH protocluster holds both (their core locations).
2. ``hybrid_candidate``: one antiSMASH candidate cluster of a hybrid kind holds a protocluster of each. antiSMASH 8.0.4
   (``candidate_cluster/__init__.py``) makes a ``chemical_hybrid`` of protoclusters that share a cluster-defining CDS, an
   ``interleaved`` one of protoclusters whose core locations overlap and share none, a ``neighbouring`` one of protoclusters whose
   neighbourhoods overlap and nothing else, and a ``single`` of one. ``chemical_hybrid`` and ``interleaved`` are "one hybrid
   rule" (their cores are one unit, no cut can separate them); ``neighbouring`` is not (it is what every cluster of a crowded
   region has).
3. ``donor``: one curated entry (MIBiG, through antiSMASH's KnownClusterBlast) paired both of them with genes of its own.
4. ``adjacent``: the anchor genes are fewer than ``min_anchor_gene_distance`` genes apart (the card's "gap of 2 or more genes":
   counted from one anchor to the next, so 2 means at least one gene lies between them; read as 2 genes *between* them, the
   fumagillin terpene cyclase ``AFUA_8G00520`` and the pseurotin synthase ``AFUA_8G00540``, one gene apart, would be one BGC, which
   decision 57 does not want).
5. ``interleaved``: the gene ranges of two groups overlap (no cut between genes can separate them).
6. ``spanning_prediction``: a prediction of a detector type listed in ``prevented_by_types`` holds both. **Empty by default**
   (decision 57 for FunBGCeX; measured for f-BGM, CASSIS and icsBGC on Af293: they span the very pairs decisions 56 and 57 want
   split, e.g. f-BGM ``BGC_18`` holds the fumagillin terpene cyclase and the pseurotin synthase and CASSIS's per-anchor windows hold
   both ends of the 2-gene gap, so letting them prevent a split would leave the supercluster whole).
7. ``no_antismash_protocluster``: no anchor of the two groups lies in an antiSMASH protocluster: antiSMASH's protoclusters are the
   rule's candidate split points, so without antiSMASH nothing splits.

**The cut.** Between two adjacent groups, at the midpoint between the end of the left group's last anchor gene and the start of the
right group's first anchor gene; each gene in between goes to the side of its own midpoint (contiguously: the first gene whose
midpoint lies right of the cut starts the right part). The envelope of each part spans its genes, the first part from the BGC's start
and the last to its end. A part's predictions are the ones whose span overlaps it.

**Ids.** The consensus BGC keeps the id its counter gives it when it is not split (``BGC_050_NC_007201.1``); a split BGC's parts are
``BGC_050a_NC_007201.1``, ``BGC_050b_...`` in coordinate order, and each part's ``split_from`` is the id the whole would have had.
The counter counts consensus BGCs, so the ids of every other BGC do not move.

**What a part says about itself (T473).** A part is built from the predictions that overlap it, which for an antiSMASH region or a
FunBGCeX cluster that spans the cut are the size of the whole, so three values are made again from what belongs to the part:
its ``consensus_class`` from the classes of its own anchors (:func:`part_class`; the same synthesis a whole BGC's class goes
through, over the anchors' canonical classes mapped to the nine classes of the report, :data:`ANCHOR_CLASS_LABELS`), its
``mibig_top_hit`` from the KnownClusterBlast ranking entries that paired a gene of the part (``merger.judge_part_mibig_hits``) and
its ``funbgcs_similar_bgc`` from the FunBGCeX cluster that holds an anchor of the part (:func:`holds_anchor`). A whole BGC keeps
every rule it had.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any

from ..defaults import TOOL_DEFAULTS
from ..routing_mapping import CLASS_BY_NAME, classify_label
from .core_extent import backbone_calls
from .detector_support import detector_type_of, membership_ways
from .ontology import synthesize_consensus_class
from .models import (
    SPLIT_METHOD,
    AnchorDonor,
    AntismashProtocluster,
    BgcAnchor,
    GeneFeature,
    SplitCut,
    SplitDecision,
    SplitJoin,
    SplitJoinBasis,
    SplitRuleMetadata,
    is_annotator_tool,
    tool_key,
)
from .parsers.base import RawBGC

#: The version of the split rule: what an anchor is, what joins two, the cut and the ids (the module docstring). The one place the
#: value lives; :func:`split_rule_version` adds the constants of ``TOOL_DEFAULTS["split_rule"]`` to it, so changing a number
#: moves the version recorded with every BGC. Change this with any change to the rule.
SPLIT_RULE_VERSION = "1"

#: The canonical class a DMATS core is (``routing_mapping``): an anchor only when no core of the BGC forms a scaffold.
DMATS_CLASS = "INDOLE_DMATS"
#: The class an icsBGC anchor is: an isocyanide synthase.
ICS_CLASS = "ICS"

#: The rule in words (``metadata.split_rule.rule``).
SPLIT_RULE_TEXT = (
    "A BGC is split when it holds two or more independent core anchors. An anchor is a core gene of a scaffold-forming class "
    "(NRPS, PKS, terpene synthase, isocyanide synthase ...: the approved routing mapping), or a DMATS when no core gene of the BGC "
    "forms a scaffold; a tailoring core is never an anchor. Two anchors are one BGC when one antiSMASH protocluster, one antiSMASH "
    "candidate cluster of a hybrid kind (chemical_hybrid, interleaved) or one curated entry of antiSMASH's KnownClusterBlast holds "
    "both, when they are fewer than min_anchor_gene_distance genes apart, when their groups interleave, when a prediction of a "
    "detector type of prevented_by_types holds both, or when no anchor of either group lies in an antiSMASH protocluster. Otherwise "
    "the BGC is cut between them at the midpoint of the anchor genes, and each gene goes to the side of its own midpoint. A FunBGCeX "
    "cluster, an f-BGM prediction, a CASSIS prediction or an icsBGC locus that holds both anchors does not keep them together."
)

#: A reason a BGC with two or more anchors is not split, by the basis that joined them all.
_NOT_SPLIT = {
    "protocluster": "every anchor is in one antiSMASH protocluster",
    "hybrid_candidate": "one antiSMASH candidate cluster of a hybrid kind holds every anchor",
    "donor": "one curated entry (MIBiG, by antiSMASH's KnownClusterBlast) holds every anchor",
    "adjacent": "the anchor genes are fewer than min_anchor_gene_distance genes apart",
    "interleaved": "the gene ranges of the anchor groups interleave",
    "spanning_prediction": "a prediction of a detector type that prevents a split holds the anchors",
    "no_antismash_protocluster": "no anchor lies in an antiSMASH protocluster",
}


@dataclass(frozen=True)
class SplitParameters:
    """The constants of ``TOOL_DEFAULTS["split_rule"]`` a split is made with (board decision 56: provisional)."""

    min_anchor_gene_distance: int
    hybrid_candidate_kinds: tuple[str, ...]
    prevented_by_types: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.min_anchor_gene_distance, bool) or not isinstance(self.min_anchor_gene_distance, int) or self.min_anchor_gene_distance < 1:
            raise ValueError(f"split_rule.min_anchor_gene_distance must be a whole number, 1 or more, got {self.min_anchor_gene_distance!r}")
        object.__setattr__(self, "hybrid_candidate_kinds", tuple(self.hybrid_candidate_kinds))
        object.__setattr__(self, "prevented_by_types", tuple(self.prevented_by_types))
        for kind in self.hybrid_candidate_kinds:
            if kind not in ("single", "chemical_hybrid", "interleaved", "neighbouring"):
                raise ValueError(f"split_rule.hybrid_candidate_kinds: {kind!r} is not an antiSMASH candidate cluster kind")
        for detector_type in self.prevented_by_types:
            if detector_type not in ("rule_hmm", "curated_homology", "learned", "promoter", "anchor"):
                raise ValueError(f"split_rule.prevented_by_types: {detector_type!r} is not a detector type")

    @classmethod
    def from_defaults(cls) -> SplitParameters:
        section = TOOL_DEFAULTS["split_rule"]
        return cls(
            min_anchor_gene_distance=section["min_anchor_gene_distance"],
            hybrid_candidate_kinds=tuple(section["hybrid_candidate_kinds"]),
            prevented_by_types=tuple(section["prevented_by_types"]),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "min_anchor_gene_distance": self.min_anchor_gene_distance,
            "hybrid_candidate_kinds": list(self.hybrid_candidate_kinds),
            "prevented_by_types": list(self.prevented_by_types),
        }


def split_rule_version(parameters: SplitParameters | None = None) -> str:
    """``<SPLIT_RULE_VERSION>:d<distance>:h<kinds>:p<types>`` (``1:d2:hchemical_hybrid+interleaved:p-``): the rule and the numbers it
    runs with, so a revised number is a revised version without touching the code."""
    p = parameters or SplitParameters.from_defaults()
    kinds = "+".join(p.hybrid_candidate_kinds) or "-"
    prevented = "+".join(p.prevented_by_types) or "-"
    return f"{SPLIT_RULE_VERSION}:d{p.min_anchor_gene_distance}:h{kinds}:p{prevented}"


def split_rule_metadata(decisions: Sequence[SplitDecision] = (), parameters: SplitParameters | None = None) -> SplitRuleMetadata:
    """``metadata["split_rule"]`` of a report: the rule version, the numbers, the rule in words and the decisions."""
    p = parameters or SplitParameters.from_defaults()
    return SplitRuleMetadata(
        rule_version=split_rule_version(p), method=SPLIT_METHOD, parameters=p.as_dict(), rule=SPLIT_RULE_TEXT, decisions=list(decisions)
    )


# ------------------------------------------------------------------------------------------------------------------------
# Anchors
# ------------------------------------------------------------------------------------------------------------------------


def _label_classes(tool: str, label: str, notes: list[str]) -> list[str]:
    row = classify_label(tool, label)
    if row is None:
        notes.append(f"{tool} calls a core gene {label!r}, which the approved routing mapping has no row for: it gives the gene no class")
        return []
    return list(row.classes)


def _detector_classes(predictions: Sequence[RawBGC], notes: list[str]) -> dict[str, set[str]]:
    """``{locus tag: canonical classes}`` from the labels FunBGCeX, f-BGM and icsBGC wrote for their own core genes."""
    classes: dict[str, set[str]] = {}
    for prediction in predictions:
        key = tool_key(prediction.tool_name)
        if key == "funbgcex":
            labels = prediction.metadata.get("core_labels") or {}
            for locus, names in labels.items():
                for name in names:
                    classes.setdefault(locus, set()).update(_label_classes("FunBGCeX", str(name), notes))
        elif key == "fbgm":
            labels = prediction.metadata.get("putative_core_enzyme") or {}
            for locus, names in labels.items():
                for name in names:
                    classes.setdefault(locus, set()).update(_label_classes("f-BGM", str(name), notes))
        elif key == "icsbgc":
            for locus in prediction.core_genes:
                classes.setdefault(locus, set()).add(ICS_CLASS)
    return classes


def _holding_protoclusters(gene: GeneFeature, predictions: Sequence[RawBGC]) -> list[AntismashProtocluster]:
    """The antiSMASH protoclusters whose core holds ``gene`` wholly (core locations, 1-based inclusive)."""
    held: list[AntismashProtocluster] = []
    for prediction in predictions:
        structure = prediction.antismash_structure
        if structure is None:
            continue
        held.extend(pc for pc in structure.protoclusters if pc.core_start <= gene.start and gene.end <= pc.core_end)
    return held


def find_anchors(
    genes: Sequence[GeneFeature],
    predictions: Sequence[RawBGC],
    parameters: SplitParameters | None = None,
) -> tuple[list[BgcAnchor], list[str]]:
    """The anchors of the BGC made of ``genes`` and the detector ``predictions`` merged into it, in coordinate order, and the notes
    on labels the approved mapping does not know. Pure; see the module docstring for the rule."""
    p = parameters or SplitParameters.from_defaults()
    notes: list[str] = []
    detectors = [pred for pred in predictions if not is_annotator_tool(pred.tool_name)]
    by_tag = {gene.locus_tag: gene for gene in genes}
    calls = {locus: tools for locus, tools in backbone_calls(detectors).items() if locus in by_tag}
    classes = _detector_classes(detectors, notes)
    antismash = [pred for pred in detectors if pred.antismash_structure is not None]
    for locus in calls:
        for protocluster in _holding_protoclusters(by_tag[locus], antismash):
            classes.setdefault(locus, set()).update(_label_classes("antiSMASH", protocluster.product, notes))
    scaffold = {locus for locus in calls if any(CLASS_BY_NAME[c].scaffold for c in classes.get(locus, ()))}
    sole = not scaffold
    anchors: list[BgcAnchor] = []
    for locus in sorted(calls, key=lambda tag: (by_tag[tag].start, by_tag[tag].end, tag)):
        gene = by_tag[locus]
        if locus in scaffold:
            basis = "scaffold"
        elif sole and DMATS_CLASS in classes.get(locus, ()):
            basis = "sole_core"
        else:
            continue
        protoclusters = _holding_protoclusters(gene, antismash)
        keys = {(pc.region, pc.index) for pc in protoclusters}
        candidates = [
            candidate
            for prediction in antismash
            for candidate in prediction.antismash_structure.candidates  # type: ignore[union-attr]
            if candidate.kind in p.hybrid_candidate_kinds
            and any((candidate.region, index) in keys for index in candidate.protoclusters)
        ]
        donors = [
            AnchorDonor(
                region=donor.region, accession=donor.accession, description=donor.description, similarity=donor.similarity,
                data_version=donor.data_version,
            )
            for prediction in antismash
            for donor in prediction.antismash_structure.donors  # type: ignore[union-attr]
            if locus in donor.genes
        ]
        anchors.append(
            BgcAnchor(
                locus_tag=locus, basis=basis, classes=sorted(classes.get(locus, ())), detectors=calls[locus],
                protoclusters=protoclusters, candidates=candidates, donors=donors,
            )
        )
    return anchors, notes


# ------------------------------------------------------------------------------------------------------------------------
# Groups and cuts
# ------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SplitPlan:
    """The decision for one consensus BGC: ``parts`` are the ``(first, last)`` indexes (inclusive) of the genes of each part in coordinate
    order (a single part ``(0, n - 1)`` when the BGC is not split), ``anchors`` the anchors of the whole, ``decision`` the record (``None``
    for a BGC with fewer than two anchors) and ``notes`` what the rule could not read."""

    parts: list[tuple[int, int]]
    anchors: list[BgcAnchor]
    decision: SplitDecision | None
    notes: list[str]

    @property
    def is_split(self) -> bool:
        return len(self.parts) > 1


def _pair_basis(x: BgcAnchor, y: BgcAnchor) -> tuple[SplitJoinBasis, str] | None:
    """What joins two anchors by antiSMASH's own structure (protocluster, hybrid candidate, donor), strongest first, or ``None``."""
    keys_x = {(pc.region, pc.index): pc for pc in x.protoclusters}
    keys_y = {(pc.region, pc.index): pc for pc in y.protoclusters}
    shared = sorted(set(keys_x) & set(keys_y))
    if shared:
        region, index = shared[0]
        return "protocluster", f"{region} protocluster {index} ({keys_x[(region, index)].product})"
    for candidate in x.candidates:
        for other in y.candidates:
            if (candidate.region, candidate.kind, candidate.protoclusters) == (other.region, other.kind, other.protoclusters):
                return "hybrid_candidate", f"{candidate.region} {candidate.kind} candidate cluster of protoclusters {candidate.protoclusters}"
    donors_y = {(d.region, d.accession) for d in y.donors}
    for donor in x.donors:
        if (donor.region, donor.accession) in donors_y:
            return "donor", f"{donor.accession} ({donor.description or 'no description'})"
    return None


def _holders(
    anchors: Sequence[BgcAnchor], genes: Sequence[GeneFeature], predictions: Sequence[RawBGC], types: Collection[str]
) -> list[tuple[str, frozenset[str]]]:
    """``(prediction id, anchor loci it holds)`` for every prediction of a detector type in ``types`` that holds an anchor: the genes it
    lists or that lie wholly inside its span (the membership rule of the detector support); CASSIS's kept predictions of an antiSMASH
    region count as ``promoter``."""
    if not types:
        return []
    by_tag = {gene.locus_tag: gene for gene in genes}
    loci = [anchor.locus_tag for anchor in anchors]
    found: list[tuple[str, frozenset[str]]] = []

    def hold(identity: str, listed: Collection[str], start: int, end: int) -> None:
        held = frozenset(
            locus for locus in loci if membership_ways(locus, by_tag[locus].start, by_tag[locus].end, set(listed), start, end)
        )
        if held:
            found.append((identity, held))

    for prediction in predictions:
        if is_annotator_tool(prediction.tool_name):
            continue
        kind = detector_type_of(prediction.tool_name)
        if kind in types:
            hold(f"{prediction.tool_name}:{prediction.original_id}", {*prediction.all_genes, *prediction.core_genes}, prediction.start, prediction.end)
        if "promoter" in types and kind == "rule_hmm":
            for evidence in prediction.cassis_boundary_evidence:
                if evidence.in_antismash_region is True:
                    hold(f"{prediction.tool_name}:{evidence.source_id}:cassis:{evidence.anchor}", (evidence.first_gene, evidence.last_gene), evidence.start, evidence.end)
    return found


def plan_split(
    genes: Sequence[GeneFeature],
    predictions: Sequence[RawBGC],
    *,
    bgc_id: str,
    parameters: SplitParameters | None = None,
) -> SplitPlan:
    """Decide whether the consensus BGC made of ``genes`` (in any order; the plan indexes them in coordinate order) and ``predictions`` is one
    BGC or several, and where it is cut. Pure: it reads the arguments and :data:`SPLIT_RULE_VERSION`, writes nothing, and the result
    does not depend on the order of ``predictions``. ``bgc_id`` is the id the BGC has unsplit (the decision's ``bgc``)."""
    p = parameters or SplitParameters.from_defaults()
    ordered = sorted(genes, key=lambda gene: (gene.start, gene.end, gene.locus_tag))
    whole = [(0, len(ordered) - 1)] if ordered else [(0, -1)]
    anchors, notes = find_anchors(ordered, predictions, p)
    if len(anchors) < 2:
        return SplitPlan(whole, anchors, None, notes)

    index = {gene.locus_tag: i for i, gene in enumerate(ordered)}
    n = len(anchors)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    joins: list[SplitJoin] = []
    for i in range(n):
        for j in range(i + 1, n):
            joined = _pair_basis(anchors[i], anchors[j])
            if joined is not None:
                basis, detail = joined
                joins.append(SplitJoin(anchors=[anchors[i].locus_tag, anchors[j].locus_tag], basis=basis, detail=detail))
                parent[find(i)] = find(j)

    def groups_now() -> list[list[int]]:
        grouped: dict[int, list[int]] = {}
        for i in range(n):
            grouped.setdefault(find(i), []).append(i)
        return sorted(grouped.values(), key=lambda members: index[anchors[members[0]].locus_tag])

    def merge(left: list[int], right: list[int], basis: SplitJoinBasis, detail: str | None) -> None:
        joins.append(SplitJoin(anchors=[anchors[left[-1]].locus_tag, anchors[right[0]].locus_tag], basis=basis, detail=detail))
        parent[find(left[0])] = find(right[0])

    def first_idx(members: list[int]) -> int:
        return index[anchors[members[0]].locus_tag]

    def last_idx(members: list[int]) -> int:
        return index[anchors[members[-1]].locus_tag]

    holders = _holders(anchors, ordered, predictions, p.prevented_by_types)
    # Merge adjacent groups until nothing changes: interleaved ranges, anchors too close, a preventing prediction, no antiSMASH protocluster.
    changed = True
    while changed:
        changed = False
        groups = groups_now()
        for left, right in zip(groups, groups[1:], strict=False):
            if last_idx(left) > first_idx(right):
                merge(left, right, "interleaved", f"{anchors[left[0]].locus_tag}..{anchors[left[-1]].locus_tag} and {anchors[right[0]].locus_tag}..{anchors[right[-1]].locus_tag}")
            elif first_idx(right) - last_idx(left) < p.min_anchor_gene_distance:
                merge(left, right, "adjacent", f"{anchors[left[-1]].locus_tag} and {anchors[right[0]].locus_tag} are {first_idx(right) - last_idx(left)} gene(s) apart")
            else:
                spanning = next(
                    (name for name, held in holders if anchors[left[-1]].locus_tag in held and anchors[right[0]].locus_tag in held), None
                )
                if spanning is not None:
                    merge(left, right, "spanning_prediction", spanning)
                elif not any(anchors[i].protoclusters for i in (*left, *right)):
                    merge(left, right, "no_antismash_protocluster", f"{anchors[left[-1]].locus_tag} and {anchors[right[0]].locus_tag}")
                else:
                    continue
            changed = True
            break
    groups = groups_now()
    names = [[anchors[i].locus_tag for i in members] for members in groups]
    all_anchors = [anchor.locus_tag for anchor in anchors]
    if len(groups) == 1:
        basis = next((j.basis for j in joins), "protocluster")
        return SplitPlan(
            whole, anchors,
            SplitDecision(bgc=bgc_id, anchors=all_anchors, groups=names, joins=joins, reason=_NOT_SPLIT[basis] if len({j.basis for j in joins}) <= 1 else "its anchors are joined by " + ", ".join(sorted({j.basis for j in joins}))),
            notes,
        )

    cuts: list[SplitCut] = []
    boundaries: list[int] = []  # the index of the first gene of each part after the first
    for left, right in zip(groups, groups[1:], strict=False):
        a, b = ordered[last_idx(left)], ordered[first_idx(right)]
        cut_bp = max(1, (a.end + b.start) // 2)
        first_right = last_idx(left) + 1
        while first_right < first_idx(right) and (ordered[first_right].start + ordered[first_right].end) // 2 <= cut_bp:
            first_right += 1
        boundaries.append(first_right)
        cuts.append(
            SplitCut(
                left_anchor=a.locus_tag, right_anchor=b.locus_tag, index_distance=first_idx(right) - last_idx(left),
                intervening_genes=first_idx(right) - last_idx(left) - 1, cut_bp=cut_bp, left_gene=ordered[first_right - 1].locus_tag,
                right_gene=ordered[first_right].locus_tag,
            )
        )
    edges = [0, *boundaries, len(ordered)]
    parts = [(edges[k], edges[k + 1] - 1) for k in range(len(edges) - 1)]
    decision = SplitDecision(bgc=bgc_id, anchors=all_anchors, groups=names, joins=joins, cuts=cuts)
    return SplitPlan(parts, anchors, decision, notes)


# ------------------------------------------------------------------------------------------------------------------------
# Ids and the parts of a split BGC
# ------------------------------------------------------------------------------------------------------------------------


#: The version of what a part says about its class (:func:`part_class`): the table below and the way it is read. Recorded in a part's
#: ``metadata.class_basis``; the split rule's own version (:data:`SPLIT_RULE_VERSION`) is not moved by it, so no whole BGC changes.
PART_CLASS_RULE_VERSION = "1"
#: ``method`` of a part's ``metadata.class_basis``: a FunSuite rule over the classes the approved routing mapping gave its anchors.
PART_CLASS_METHOD = "funsuite-heuristic:anchor-classes"

#: The canonical class of the approved routing mapping (``routing_mapping.CLASSES``) -> the class of the report it counts as (one of
#: ``ontology.CANONICAL_CLASSES``), written as the label :func:`~funsuite_bgc_np.consolidation.ontology.synthesize_consensus_class`
#: reads. Each row follows the report's own reading of the same words (``ontology.CLASS_MAP``: ``dmats`` and ``prenyltransferase`` are
#: ``Alkaloid``, ``tc`` is ``Terpene``); a class that makes no product scaffold, or that no fungal class of the report names (a
#: cyclodipeptide synthase, a phosphonate, a bacterial-type cluster), is ``Other``. ``tests`` keep it complete: a new routing class
#: needs a row.
ANCHOR_CLASS_LABELS: dict[str, str] = {
    "NRPS_MODULAR": "NRPS",
    "NRPS_ITERATIVE": "NRPS",
    "NRPS_LIKE": "NRPS",
    "NRPS_BACTERIAL_TYPE": "NRPS",
    "PKS_HR": "PKS",
    "PKS_PR": "PKS",
    "PKS_NR": "PKS",
    "PKS_T1_UNRESOLVED": "PKS",
    "PKS_NRPS_FUSED": "Hybrid PKS-NRPS",
    "PKS_NRPS_MODULAR": "Hybrid PKS-NRPS",
    "PKS_T3": "PKS",
    "PKS_BACTERIAL_TYPE": "PKS",
    "TERPENE_SYNTHASE": "Terpene",
    "TERPENE_PRECURSOR": "Terpene",
    "INDOLE_DMATS": "Alkaloid",
    "PT_TAILORING": "Alkaloid",
    "RIPP_FUNGAL": "RiPP",
    "RIPP_BACTERIAL_TYPE": "RiPP",
    "ICS": "Isocyanide",
    "CDPS": "Other",
    "PHOSPHONATE": "Other",
    "OTHER_FUNGAL_REPORTED": "Other",
    "OTHER_BACTERIAL_TYPE": "Other",
    "PRIMARY_OR_ACCESSORY": "Other",
    "NO_CORE": "Other",
    "OTHER": "Other",
}


def part_class(anchors: Sequence[BgcAnchor]) -> tuple[str, dict[str, Any]]:
    """``(consensus class, basis)`` of a part of a split BGC, made from the classes of its own anchors (T473).

    Each anchor contributes one label per distinct report class its canonical classes map to (:data:`ANCHOR_CLASS_LABELS`: an anchor
    that is both an NRPS and a PKS gene counts as such once each, never twice for two PKS classes), anchors in coordinate order, and
    the labels go through :func:`~funsuite_bgc_np.consolidation.ontology.synthesize_consensus_class`, the synthesis the class of a
    whole BGC goes through: one class stands, an NRPS and a PKS are a "Hybrid PKS-NRPS", otherwise the most frequent class wins. **A
    tie goes to the class of the first anchor in coordinate order** (the synthesis takes the first of equal counts), and the basis
    says so (``tie``): the report has no class for a PKS beside a terpene synthase (the fumagillin meroterpenoid) or for an isocyanide
    synthase that is also an NRPS-like gene, so such a part names one of the two.

    ``basis`` is the record ``metadata.class_basis`` of the part: ``method``, ``rule_version``, ``anchors`` (locus tag -> its
    canonical classes), ``labels`` (what the synthesis read) and ``tie``. An anchor with no class (it cannot have one: an anchor is a
    gene of a scaffold-forming class, or a DMATS) gives no label, and a part with none is ``Other``.
    """
    labels: list[str] = []
    for anchor in anchors:
        for label in dict.fromkeys(ANCHOR_CLASS_LABELS[name] for name in anchor.classes if name in ANCHOR_CLASS_LABELS):
            labels.append(label)
    chosen = synthesize_consensus_class(labels)
    return chosen, {
        "method": PART_CLASS_METHOD,
        "rule_version": PART_CLASS_RULE_VERSION,
        "anchors": {anchor.locus_tag: list(anchor.classes) for anchor in anchors},
        "labels": labels,
        "tie": _is_tie(labels),
    }


def _is_tie(labels: Sequence[str]) -> bool:
    """Whether :func:`~funsuite_bgc_np.consolidation.ontology.synthesize_consensus_class` chose among ``labels`` by order: more than one
    class, no PKS and NRPS to make a hybrid of, and two or more classes with the highest count among the classes that are not ``Other``."""
    unique = set(labels)
    if len(unique) < 2 or (any("PKS" in label for label in unique) and any("NRPS" in label for label in unique)):
        return False
    counts = Counter(label for label in labels if label != "Other")
    return len(counts) > 1 and list(counts.values()).count(max(counts.values())) > 1


def holds_anchor(prediction: RawBGC, anchor: BgcAnchor, gene: GeneFeature) -> bool:
    """Whether ``prediction`` holds the anchor gene ``gene`` of ``anchor``: the tool lists it or it lies wholly inside the
    prediction's span (the membership rule of the detector support, ``detector_support.membership_ways``)."""
    listed = {*prediction.all_genes, *prediction.core_genes}
    return bool(membership_ways(anchor.locus_tag, gene.start, gene.end, listed, prediction.start, prediction.end))


def part_letters(count: int) -> list[str]:
    """``a``, ``b`` ... ``z``, ``aa``, ``ab`` ...: the suffix of each part of a split BGC, in coordinate order."""
    letters: list[str] = []
    for k in range(count):
        word, number = "", k
        while True:
            word = chr(ord("a") + number % 26) + word
            number = number // 26 - 1
            if number < 0:
                break
        letters.append(word)
    return letters


def part_ids(cluster_idx: int, scaffold: str, count: int) -> list[str]:
    """The ids of the ``count`` parts of consensus BGC ``cluster_idx``: ``BGC_<NNN><letter>_<scaffold>``."""
    return [f"BGC_{cluster_idx:03d}{letter}_{scaffold}" for letter in part_letters(count)]


def anchors_of_part(anchors: Sequence[BgcAnchor], genes: Sequence[GeneFeature]) -> list[BgcAnchor]:
    """The anchors whose gene is one of ``genes``, in the order given."""
    tags = {gene.locus_tag for gene in genes}
    return [anchor for anchor in anchors if anchor.locus_tag in tags]
