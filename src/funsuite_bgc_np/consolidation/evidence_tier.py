"""The evidence tier of a consensus BGC: how many independent kinds of detector support the genes of its core (T443 part d).

Until part (d) a BGC's tier counted tools: ``High`` from four, ``Medium`` from two, ``Low`` below (``consolidator.compute_consensus_tier``).
``High`` was unreachable (Af293: High 0, Medium 40, Low 13, audit C11) and two tools that are one kind of evidence (antiSMASH and the CASSIS
run it seeds) counted as two. The tier is now read from the detector *types* of the genes of the BGC's core (T443 part a's
``GeneSupport``, part b's ``in_core``), so it says how many independent kinds of detector evidence stand behind the genes the later steps
read. It is a FunSuite heuristic (``method`` ``funsuite-heuristic:evidence-tier``) over the consolidation's own records; nothing here runs a
tool, and it moves no gene, extent, class or MIBiG hit.

Board decision 56 (the tier words are the codes as they are, the rule is provisional and versioned, calibrated on the held-out genomes) and
decision 77 of 2026-11-04 (the user: detector tiers only; the curated tier of the original card is not built, BGC Annotate's S1-S4 label and
``known_cluster`` give the curated side, and neither ``donor_relation`` nor ``policy_version`` is built).

**The types** are the five of :mod:`~funsuite_bgc_np.consolidation.detector_support` (``rule_hmm`` antiSMASH, ``curated_homology`` FunBGCeX,
``learned`` f-BGM, ``promoter`` CASSIS, ``anchor`` icsbgc). CoreFinder, BiG-SCAPE and the MIBiG search are annotators and never a type
(T447). *As a tier counts them* CASSIS is folded into antiSMASH's ``rule_hmm``: antiSMASH seeds its own CASSIS run, so the two are one kind
of evidence.

**The rule (version** :data:`TIER_RULE_VERSION` **).** Take the genes of the BGC's core extent (``GeneSupport.in_core``); the types are the
union of their types:

1. no type at all -> ``no_detector``. Not a tier: nothing a detector predicted is in this BGC (the whole-sequence BGC of a Gene Prediction Starship
   that no tool called). It is never a detection and never ranks above a tier.
2. every type, counted as a boundary counts them (CASSIS apart), is one of ``anchor_only_types`` (``anchor``, ``promoter``) -> ``anchor_only``:
   the BGC is an anchor gene icsbgc located or a CASSIS window and no tool predicted a cluster around it ("a BGC with only an anchor never
   rises above the lowest tier", decision 56).
3. at least ``multi_evidence_min_types`` (2) types, counted as a tier counts them -> ``multi_evidence``.
4. otherwise (one type) -> ``single_evidence``.

Where the types are read, when the core is not there to read them from, is recorded (``TierBasis.scope``):

* ``core``: the genes with ``in_core`` (the normal case);
* ``envelope``: the core is empty (no gene met a core rule), so the types of every gene of the BGC are read, and ``reason`` says so. An empty
  core is never the envelope for a *step* (part b); for the tier it only decides which genes are counted, and the record says it;
* ``predictions``: the BGC records no gene that a detector supports (an assembly that gave none), so the detectors of its predictions are read.

A part of a split BGC (part c) has its own genes and its own core, so it has its own tier; a part is not given its whole's.

The numbers are ``TOOL_DEFAULTS["evidence_tier"]``, provisional until T441; :func:`evidence_tier_version` adds them to :data:`TIER_RULE_VERSION`
so a revised number is a revised version without touching the code.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .detector_support import TIER_TYPE_FOLD, detector_type_of
from .models import (
    DETECTOR_TYPES,
    EVIDENCE_TIER_METHOD,
    EVIDENCE_TIERS,
    DetectorType,
    GeneFeature,
    TierBasis,
    TierRuleMetadata,
    TierScope,
)

#: The version of the tier rule: the order of the checks, what is read and where, and what a fallback scope is (the module docstring). The one
#: place the value lives; :func:`evidence_tier_version` adds the constants of ``TOOL_DEFAULTS["evidence_tier"]``. Change it with any change to
#: the rule.
TIER_RULE_VERSION = "1"

#: What each tier word means, written to ``metadata.tier_rule.tiers`` so a reader of a report never has to know the code.
TIER_MEANINGS: dict[str, str] = {
    "multi_evidence": (
        "the genes of the BGC's core are supported by at least multi_evidence_min_types distinct detector types, counted as a tier counts "
        "them (CASSIS folded into antiSMASH)"
    ),
    "single_evidence": "the genes of the BGC's core are supported by one detector type",
    "anchor_only": (
        "every detector type supporting the BGC's core genes is an anchor gene or a CASSIS window (icsbgc, cassis.pl): no tool predicted a "
        "cluster around it"
    ),
    "no_detector": (
        "no detector type is recorded for the BGC: no BGC Mining tool predicted it (the whole-sequence BGC of a Gene Prediction Starship); not a tier, "
        "and never a detection"
    ),
}
if tuple(TIER_MEANINGS) != EVIDENCE_TIERS:  # the words and their meanings are one list
    raise RuntimeError("TIER_MEANINGS must list the words of models.EvidenceTier in order")

#: The rule in words (``metadata.tier_rule.rule``).
TIER_RULE_TEXT = (
    "The tier is read from the detector types (antiSMASH rule_hmm, FunBGCeX curated_homology, f-BGM learned, CASSIS promoter, icsbgc anchor) of the "
    "genes of the BGC's core extent. A BGC with no type is no_detector (nothing a detector predicted). One whose every type is an anchor or a "
    "promoter one is anchor_only. One with at least multi_evidence_min_types types, counted with CASSIS folded into antiSMASH, is "
    "multi_evidence; one with a single type is single_evidence. When the core is empty the types of every gene of the BGC are read, and when "
    "the BGC records no supported gene the detectors of its predictions are; the record says which. Annotators (CoreFinder, BiG-SCAPE, the "
    "MIBiG search) are never a type."
)

_NO_TYPE_REASON = "no detector type is recorded for any gene or prediction of the BGC, so no BGC Mining tool predicted it"
_EMPTY_CORE_REASON = "the BGC's core has no gene with a detector type (it is empty), so the detector types of every gene of the BGC were read"
_NO_SUPPORTED_GENE_REASON = (
    "the BGC records no gene that a detector supports (no assembly gave its genes), so the detectors of its predictions were read"
)


@dataclass(frozen=True)
class TierParameters:
    """The constants of ``TOOL_DEFAULTS["evidence_tier"]`` a tier is made with (board decision 56: provisional)."""

    multi_evidence_min_types: int
    anchor_only_types: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            isinstance(self.multi_evidence_min_types, bool)
            or not isinstance(self.multi_evidence_min_types, int)
            or self.multi_evidence_min_types < 1
        ):
            raise ValueError(
                f"evidence_tier.multi_evidence_min_types must be a whole number, 1 or more, got {self.multi_evidence_min_types!r}"
            )
        unknown = [kind for kind in self.anchor_only_types if kind not in DETECTOR_TYPES]
        if unknown:
            raise ValueError(f"evidence_tier.anchor_only_types names no detector type: {unknown} (the types are {list(DETECTOR_TYPES)})")

    @classmethod
    def from_defaults(cls) -> TierParameters:
        section = TOOL_DEFAULTS["evidence_tier"]
        return cls(
            multi_evidence_min_types=section["multi_evidence_min_types"], anchor_only_types=tuple(section["anchor_only_types"])
        )

    def as_dict(self) -> dict[str, Any]:
        return {"multi_evidence_min_types": self.multi_evidence_min_types, "anchor_only_types": list(self.anchor_only_types)}


def evidence_tier_version(parameters: TierParameters | None = None) -> str:
    """``<TIER_RULE_VERSION>:m<multi_evidence_min_types>:a<anchor_only_types joined by +>`` (``1:m2:aanchor+promoter``): the rule and the numbers
    it runs with, so a revised number is a revised version without touching the code."""
    p = parameters or TierParameters.from_defaults()
    return f"{TIER_RULE_VERSION}:m{p.multi_evidence_min_types}:a{'+'.join(p.anchor_only_types) or '-'}"


def evidence_tier_metadata(parameters: TierParameters | None = None) -> TierRuleMetadata:
    """``metadata["tier_rule"]`` of a report: the rule version, the numbers and what every tier word means."""
    p = parameters or TierParameters.from_defaults()
    return TierRuleMetadata(
        rule_version=evidence_tier_version(p),
        method=EVIDENCE_TIER_METHOD,
        parameters=p.as_dict(),
        tiers=dict(TIER_MEANINGS),
        tier_fold=dict(TIER_TYPE_FOLD),
        rule=TIER_RULE_TEXT,
    )


def _ordered(types: Iterable[DetectorType]) -> list[DetectorType]:
    """``types`` without repeats, in the canonical order of :data:`~funsuite_bgc_np.consolidation.models.DETECTOR_TYPES`."""
    present = set(types)
    return [kind for kind in DETECTOR_TYPES if kind in present]  # type: ignore[misc]


def _types_of(genes: Sequence[GeneFeature], tier: bool) -> list[DetectorType]:
    """The distinct detector types of ``genes``: ``tier_types`` (CASSIS folded) when ``tier``, else ``support_types``."""
    return _ordered(
        kind
        for gene in genes
        if gene.detector_support is not None
        for kind in (gene.detector_support.tier_types if tier else gene.detector_support.support_types)
    )


def compute_evidence_tier(
    genes: Sequence[GeneFeature],
    detector_tool_names: Iterable[str] = (),
    *,
    parameters: TierParameters | None = None,
) -> tuple[str, TierBasis]:
    """The tier of the BGC made of ``genes`` (each with its ``detector_support`` and ``in_core``) and the detectors of its predictions.

    Returns ``(tier, basis)``: the tier word (:data:`~funsuite_bgc_np.consolidation.models.EvidenceTier`) and what it rests on. Pure: the result
    does not depend on the order of the arguments, and nothing is written. ``detector_tool_names`` are the names of the *detector* tools that
    predicted the BGC (annotators are not detectors: ``consolidator.detector_tool_names``); they are read only when no gene carries a type.
    """
    p = parameters or TierParameters.from_defaults()
    in_core = [gene for gene in genes if gene.detector_support is not None and gene.detector_support.in_core]
    # The genes the types are read from, in the order they are tried: the core's, then every gene of the BGC (an empty core)
    readings: list[tuple[TierScope, list[GeneFeature], str | None]] = []
    if in_core:
        readings.append(("core", in_core, None))
    if genes:
        readings.append(("envelope", list(genes), _EMPTY_CORE_REASON))  # reached only when the core's genes carry no type
    for scope, read, reason in readings:
        support = _types_of(read, tier=False)
        if support:
            tier_types = _types_of(read, tier=True)
            genes_per_type = {
                kind: sum(1 for gene in read if gene.detector_support is not None and kind in gene.detector_support.tier_types)
                for kind in tier_types
            }
            basis = TierBasis(
                scope=scope, reason=reason, genes=len(read), support_types=support, types=tier_types, genes_per_type=genes_per_type
            )
            return tier_for_types(support, tier_types, p), basis
    # No gene carries a detector type: the detectors of the BGC's predictions are the only evidence left
    support = _ordered(kind for kind in (detector_type_of(name) for name in detector_tool_names) if kind is not None)
    if support:
        tier_types = _ordered(TIER_TYPE_FOLD.get(kind, kind) for kind in support)
        basis = TierBasis(scope="predictions", reason=_NO_SUPPORTED_GENE_REASON, support_types=support, types=tier_types)
        return tier_for_types(support, tier_types, p), basis
    basis = TierBasis(scope="envelope" if genes else "predictions", reason=_NO_TYPE_REASON, genes=len(genes))
    return "no_detector", basis


def tier_for_types(
    support: Sequence[DetectorType], tier_types: Sequence[DetectorType], parameters: TierParameters | None = None
) -> str:
    """The tier word for the types a BGC's core genes carry: ``support`` as a boundary counts them, ``tier_types`` as a tier counts them.

    The one place the four tiers are decided (:func:`compute_evidence_tier` reads the types and calls it; a test checks a recorded tier against
    the types its own ``tier_basis`` records with it).
    """
    p = parameters or TierParameters.from_defaults()
    if not support:
        return "no_detector"
    if all(kind in p.anchor_only_types for kind in support):
        return "anchor_only"
    if len(tier_types) >= p.multi_evidence_min_types:
        return "multi_evidence"
    return "single_evidence"


def tier_summary(tiers: Iterable[str]) -> dict[str, int]:
    """``ConsolidatedSampleReport.tier_summary``: how many BGCs have each tier. The three tiers are always keys (0 when none); ``no_detector`` is
    a key only when a BGC has it, and a word that is not one of the four (a tool-count word an older report holds) is counted as written."""
    counts = {"multi_evidence": 0, "single_evidence": 0, "anchor_only": 0}
    for tier in tiers:
        counts[tier] = counts.get(tier, 0) + 1
    return counts
