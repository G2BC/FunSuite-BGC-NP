"""Per-gene detector support: which BGC Mining detectors put each gene of a consensus BGC inside a prediction (T443 a).

The consensus envelope (:func:`~funsuite_bgc_np.consolidation.consolidator.calculate_boundary_span`) is the union of
every overlapping prediction, so a gene of a BGC may be in one tool's prediction and in no other's. This module records,
for every gene, which detectors predicted it and of which *type*, so the later parts of T443 (core extent, splitting,
evidence tiers) can count independent evidence instead of tools. It records only; the envelope, the tier, the genes of
a BGC and every other field of the report are not changed by it, and nothing here decides a core, a split or a tier.

The types (``docs/remediation/development_plan_2026-10-27.md`` §7 Q1; board decision 56, provisional):

======================  ==========================  =============================================================
``rule_hmm``            antiSMASH                   profile-HMM rules of the tool
``curated_homology``    FunBGCeX                    homology to curated fungal clusters (the FunBGCs database)
``learned``             f-BGM                       a learned model over the genome's proteins
``promoter``            CASSIS                      co-regulation: ``cassis.pl`` and antiSMASH's own ``--cassis``
``anchor``              icsbgc                      one anchor gene (PF05141), delimited by CASSIS when it can be
======================  ==========================  =============================================================

CASSIS counts as a type for boundaries only: antiSMASH seeds its CASSIS runs, so for a *tier* ``promoter`` is folded
into ``rule_hmm`` (:data:`TIER_TYPE_FOLD`). Both are recorded per gene (``support_types``, ``tier_types``), so a reader
that counts types for a boundary and one that counts them for a tier read the same vector. CoreFinder, BiG-SCAPE, the
MIBiG search and starfish are not detectors (:data:`~funsuite_bgc_np.consolidation.models.ANNOTATOR_TOOL_KEYS`, T447;
starfish calls no BGC): they never appear here. A BGC Mining tool this table does not know is recorded with a ``null``
type, counted nowhere and named in ``metadata.gene_support.detector_types``: never guessed.

A gene is inside a prediction when the tool lists it (``RawBGC.all_genes`` or ``core_genes``) **or** the gene lies wholly
inside the prediction's 1-based inclusive span. Both are needed: FunBGCeX lists only the two border genes of a cluster
(its ``allBGCs.csv`` gives the first and last locus tag), so its interior genes are in the span alone, and an antiSMASH
region whose GenBank is missing lists no gene while its span is known. ``membership`` says which of the two applied (both words when both do).
The CASSIS predictions counted are the ones somebody kept: the ``CASSIS`` record of ``cassis.pl`` (the anchor's one
prediction, T369) and the subregions antiSMASH kept in its regions (``CassisBoundaryEvidence.in_antismash_region``);
the other ``cassis.pl`` clusters of an anchor and the subregions antiSMASH's containment filter dropped stay boundary
evidence (``ConsolidatedBGC.cassis_boundary_evidence``) and add no support.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .models import (
    DETECTOR_TYPES,
    GENE_SUPPORT_METHOD,
    DetectorType,
    GeneDetector,
    GeneSupport,
    GeneSupportMetadata,
    is_annotator_tool,
    tool_key,
)
from .parsers.base import RawBGC

#: The version of the support rule: which tools are detectors, their types, the fold for a tier and what "inside a
#: prediction" means (the module docstring). The one place the value lives; it is written to
#: ``metadata.gene_support.rule_version`` of every report. Change it with any change to the rule, so a reader of an old
#: report knows which rule its vectors followed.
GENE_SUPPORT_RULE_VERSION = "1"

#: The detector type of a BGC Mining tool, by :func:`~funsuite_bgc_np.consolidation.models.tool_key` of its name
#: (``f-BGM`` is ``fbgm``). antiSMASH is matched by prefix (:func:`detector_type_of`), whatever its major version.
DETECTOR_TYPE_BY_TOOL_KEY: dict[str, DetectorType] = {
    "funbgcex": "curated_homology",
    "fbgm": "learned",
    "cassis": "promoter",
    "icsbgc": "anchor",
}
_ANTISMASH_KEY_PREFIX = "antismash"

#: What a *tier* counts in place of a type (decision 56): CASSIS is boundary evidence, folded into antiSMASH's type.
TIER_TYPE_FOLD: dict[DetectorType, DetectorType] = {"promoter": "rule_hmm"}

#: How a membership is worded in a record: the tool listed the gene, or the gene lies wholly inside the span.
MEMBERSHIP_LISTED = "listed"
MEMBERSHIP_SPAN = "span"

#: The words ``metadata.gene_support.membership`` carries, so a report says what "inside a prediction" meant.
MEMBERSHIP_RULE = (
    "a gene is inside a prediction when the tool lists it (all_genes or core_genes) or it lies wholly inside the "
    "prediction's 1-based inclusive span; the CASSIS predictions counted are the cassis.pl CASSIS record and the "
    "subregions antiSMASH kept in its regions"
)


def detector_type_of(tool_name: str) -> DetectorType | None:
    """The detector type of ``tool_name`` (``antiSMASH_8``, ``f-BGM``, ...), or ``None`` for a tool the table does not
    know (never guessed: the caller records the ``null``). An annotator is not asked about: see
    :func:`~funsuite_bgc_np.consolidation.models.is_annotator_tool`."""
    key = tool_key(tool_name)
    if key.startswith(_ANTISMASH_KEY_PREFIX):
        return "rule_hmm"
    return DETECTOR_TYPE_BY_TOOL_KEY.get(key)


def _ordered(types: Iterable[DetectorType]) -> list[DetectorType]:
    """``types`` without repeats, in the canonical order of :data:`~funsuite_bgc_np.consolidation.models.DETECTOR_TYPES`."""
    present = set(types)
    return [kind for kind in DETECTOR_TYPES if kind in present]


def membership_ways(
    locus_tag: str, start: int, end: int, listed: Iterable[str], span_start: int, span_end: int
) -> set[str]:
    """How the gene is inside the prediction: ``{"listed"}``, ``{"span"}``, both, or the empty set (it is not).

    Both words are kept because they differ in information: FunBGCeX's interior genes are in the span alone, an
    antiSMASH gene the region file lists is in both, and a listed gene outside the span (or a spanned gene the tool does
    not list) shows where a tool's list and its coordinates disagree.
    """
    ways: set[str] = set()
    if locus_tag in listed:
        ways.add(MEMBERSHIP_LISTED)
    if span_start <= start and end <= span_end:
        ways.add(MEMBERSHIP_SPAN)
    return ways


def compute_gene_support(locus_tag: str, start: int, end: int, predictions: Sequence[RawBGC]) -> GeneSupport:
    """The detectors of ``predictions`` (the predictions merged into one BGC) that put the gene inside one of theirs.

    ``start`` and ``end`` are the gene's 1-based inclusive coordinates. Pure: no field of a prediction or of the BGC
    is read for anything else, and the result does not depend on the order of ``predictions``.
    """
    calls: dict[tuple[str, DetectorType | None], tuple[set[str], set[str]]] = {}

    def note(tool_name: str, kind: DetectorType | None, prediction_id: str, how: set[str]) -> None:
        ids, ways = calls.setdefault((tool_name, kind), (set(), set()))
        ids.add(prediction_id)
        ways |= how

    for prediction in predictions:
        if is_annotator_tool(prediction.tool_name):
            continue
        listed = {*prediction.all_genes, *prediction.core_genes}
        how = membership_ways(locus_tag, start, end, listed, prediction.start, prediction.end)
        if how:
            note(prediction.tool_name, detector_type_of(prediction.tool_name), prediction.original_id, how)
        # antiSMASH's own CASSIS subregions that antiSMASH kept (``in_antismash_region``): a ``promoter`` prediction of
        # the antiSMASH run. The cassis.pl records of one anchor that are not its CASSIS prediction, and the subregions
        # antiSMASH dropped, are evidence only.
        for evidence in prediction.cassis_boundary_evidence:
            if evidence.in_antismash_region is not True:
                continue
            how = membership_ways(
                locus_tag, start, end, (evidence.first_gene, evidence.last_gene), evidence.start, evidence.end
            )
            if how:
                note(prediction.tool_name, "promoter", f"{evidence.source_id}:cassis:{evidence.anchor}", how)

    detectors = [
        GeneDetector(
            tool_name=tool_name,
            detector_type=kind,
            prediction_ids=sorted(ids),
            membership=sorted(ways),
        )
        for (tool_name, kind), (ids, ways) in sorted(calls.items(), key=lambda item: (item[0][0], item[0][1] or ""))
    ]
    support_types = _ordered(d.detector_type for d in detectors if d.detector_type is not None)
    return GeneSupport(
        support_types=support_types,
        tier_types=_ordered(TIER_TYPE_FOLD.get(kind, kind) for kind in support_types),
        detectors=detectors,
    )


def gene_support_metadata(predictions: Iterable[RawBGC]) -> GeneSupportMetadata:
    """``metadata["gene_support"]`` of a report: the rule version, the type of every detector it read and what the
    words of a vector mean, so a reader of a report never has to know the code that wrote it."""
    names = sorted({p.tool_name for p in predictions if not is_annotator_tool(p.tool_name)})
    return GeneSupportMetadata(
        rule_version=GENE_SUPPORT_RULE_VERSION,
        method=GENE_SUPPORT_METHOD,
        detector_types={name: detector_type_of(name) for name in names},
        tier_fold=dict(TIER_TYPE_FOLD),
        membership=MEMBERSHIP_RULE,
    )
