"""Gene Prediction's choice between candidate models, and the relaxed rescue (T559, T561 N3, ``docs/gene_prediction.md`` §4.11 and §5a). Pure: no tool, no file.

The strategy ``combined`` has two places that choose between overlapping models of the five ab initio predictors: **the consensus** (TSEBRA or
EVidenceModeler, :mod:`.combine_tsebra`, :mod:`.combine_evm`) keeps the models the protein evidence supports, and **the rescue** (this module) adopts, in the loci the
consensus left empty, the models it dropped for want of evidence. The user's rule (2026-10-29, "if not overlap with other predictions, one predictor is sufficient to
keep"): a model from one predictor that no other predictor's model overlaps is kept, flagged ``single_source``; where models overlap, the one that two predictors agree
on or that an intact protein alignment supports wins, then the higher support, then the longer CDS, then the lower start. ``method`` is
``funsuite-heuristic:supported-rescue``.

**What the words mean** (every number is ``TOOL_DEFAULTS["gene_prediction"]["combined"]["rescue"]``):

* two models *overlap* when they lie on the same strand and share a coding base (the gate's rule for ``same_strand_overlap``);
* two predictors *agree* when their models lie on the same strand and the coding bases they share **in the same reading frame** are at least ``min_reciprocal_overlap``
  (0.5) of each model's CDS (the card says "reciprocal CDS overlap"; a base read in another frame is another protein, so it is not counted);
* an intact protein alignment *supports* a model when the two share the reading frame and every intron that lies inside both spans is an intron of both, and the in-frame
  bases they share are at least ``protein_support_min_overlap`` (0.5) of the shorter CDS;
* the **support** of a model is the number of independent lines of evidence for it: the predictors that agree on it (itself included) plus one if any intact alignment
  supports it (hundreds of references are one line: they are not independent). A model is *supported* when ``min_agreeing_predictors`` (2) predictors agree on it or an
  intact alignment supports it;
* **the consensus does not always win its locus (T584, option B, the user's answer of 2026-10-30):** the consensus models and the pool models the consensus did not select
  are chosen in one pass by the same preference rule; a consensus model is displaced by an overlapping pool model that ranks higher (supported, then more support, then the
  longer CDS), and wins a tie on those. The loser is listed with the model it lost to;
* the **choice** among overlapping models is greedy in this order of preference: supported first, then more support, then the longer CDS, then a consensus model, then the lower start, then
  the predictor's place in the strategy's order and the candidate id (so the answer never depends on the order the models arrive in). A model is adopted when no
  model adopted before it overlaps it; one that does is listed in ``unsupported_candidates.tsv`` with the model it lost to.

Coordinates are 1-based inclusive, strand ``1`` / ``-1``; the reading frame of a base is its position in the codon (0, 1, 2) counted from the GFF3 phase of the first segment
in transcript order.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from ..consolidation.models import heuristic_method
from ..defaults import TOOL_DEFAULTS
from .gate import GateModel

#: The ``method`` of every choice this module makes (a FunSuite rule, not an upstream value).
RESCUE_METHOD = heuristic_method("supported-rescue")

#: The stages a model can be kept or lost in, and the kinds of kept model.
STAGE_CONSENSUS = "consensus"
STAGE_RESCUE = "rescue"
#: The stage of the host-model curation (T565, :mod:`.curation`): a host model it adopted, a prediction it replaced.
STAGE_CURATION = "curation"
KIND_CONSENSUS = "consensus"
KIND_SINGLE_SOURCE = "single_source"
KIND_SUPPORTED_RESCUE = "supported_rescue"
#: The kinds of a model the curation adopted (the CurationKind words of the report).
KIND_HOST_RECOVERED = "host_recovered"
KIND_HOST_CORRECTED = "host_corrected"

Key = tuple[str, str]


# ---------------------------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RescueParameters:
    """The numbers of the rule (``TOOL_DEFAULTS["gene_prediction"]["combined"]["rescue"]``)."""

    min_reciprocal_overlap: float
    min_agreeing_predictors: int
    protein_support_min_overlap: float

    @classmethod
    def from_defaults(cls) -> RescueParameters:
        values = TOOL_DEFAULTS["gene_prediction"]["combined"]["rescue"]
        return cls(
            min_reciprocal_overlap=float(values["min_reciprocal_overlap"]),
            min_agreeing_predictors=int(values["min_agreeing_predictors"]),
            protein_support_min_overlap=float(values["protein_support_min_overlap"]),
        )

    def as_record(self) -> dict[str, float | int]:
        return {
            "min_reciprocal_overlap": self.min_reciprocal_overlap,
            "min_agreeing_predictors": self.min_agreeing_predictors,
            "protein_support_min_overlap": self.protein_support_min_overlap,
        }


# ---------------------------------------------------------------------------------------------
# Footprints: the coding bases of a model or of an alignment
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Footprint:
    """The coding bases of a model or an alignment: strand, CDS parts (ascending), and for each part the codon position (0, 1 or 2) of its first base in transcript order."""

    strand: int
    segments: tuple[tuple[int, int], ...]
    codon0: tuple[int, ...]
    cds_length: int

    @property
    def start(self) -> int:
        return self.segments[0][0]

    @property
    def end(self) -> int:
        return self.segments[-1][1]


def make_footprint(segments: Sequence[tuple[int, int]], strand: int, first_phase: int = 0) -> Footprint:
    """The :class:`Footprint` of ``segments`` (any order) on ``strand``; ``first_phase`` is the GFF3 phase of the first part in transcript order (``codon_start - 1``)."""
    if strand not in (1, -1):
        raise ValueError(f"strand must be 1 or -1, not {strand!r}")
    if not segments:
        raise ValueError("a footprint has at least one part")
    ordered = sorted(segments)
    transcript_order = ordered if strand == 1 else list(reversed(ordered))
    position = (3 - (first_phase % 3)) % 3
    first_bases: dict[tuple[int, int], int] = {}
    for part in transcript_order:
        first_bases[part] = position
        position = (position + part[1] - part[0] + 1) % 3
    return Footprint(
        strand=strand,
        segments=tuple(ordered),
        codon0=tuple(first_bases[part] for part in ordered),
        cds_length=sum(end - start + 1 for start, end in ordered),
    )


def footprint_of_model(model: GateModel) -> Footprint:
    """The footprint of a model the gate kept (its ``codon_start`` gives the first phase)."""
    return make_footprint(model.segments, model.strand, model.codon_start - 1)


def _codon_position(footprint: Footprint, index: int, position: int) -> int:
    low, high = footprint.segments[index]
    offset = position - low if footprint.strand == 1 else high - position
    return (footprint.codon0[index] + offset) % 3


def shared_coding(a: Footprint, b: Footprint) -> tuple[int, int]:
    """``(shared bases, shared bases in the same reading frame)`` of two footprints; ``(0, 0)`` on different strands."""
    if a.strand != b.strand:
        return 0, 0
    total = in_frame = 0
    i = j = 0
    while i < len(a.segments) and j < len(b.segments):
        a_low, a_high = a.segments[i]
        b_low, b_high = b.segments[j]
        low, high = max(a_low, b_low), min(a_high, b_high)
        if low <= high:
            span = high - low + 1
            total += span
            if _codon_position(a, i, low) == _codon_position(b, j, low):
                in_frame += span
        if a_high < b_high:
            i += 1
        else:
            j += 1
    return total, in_frame


def overlaps(a: Footprint, b: Footprint) -> bool:
    """Whether two footprints lie on one strand and share a coding base."""
    return shared_coding(a, b)[0] > 0


def introns(footprint: Footprint) -> tuple[tuple[int, int], ...]:
    """The introns between the parts, ``(first base, last base)`` each."""
    return tuple((before[1] + 1, after[0] - 1) for before, after in zip(footprint.segments, footprint.segments[1:], strict=False))


def agrees(a: Footprint, b: Footprint, params: RescueParameters) -> bool:
    """Whether two models agree: the same-frame coding bases they share are at least ``min_reciprocal_overlap`` of each CDS."""
    _, in_frame = shared_coding(a, b)
    return in_frame > 0 and in_frame >= params.min_reciprocal_overlap * a.cds_length and in_frame >= params.min_reciprocal_overlap * b.cds_length


def supports(alignment: Footprint, model: Footprint, params: RescueParameters) -> bool:
    """Whether an intact protein alignment supports a model (module docstring): same frame, the introns inside both spans agree, enough of the shorter CDS shared."""
    _, in_frame = shared_coding(alignment, model)
    if in_frame == 0 or in_frame < params.protein_support_min_overlap * min(alignment.cds_length, model.cds_length):
        return False
    alignment_introns, model_introns = set(introns(alignment)), set(introns(model))
    for intron in alignment_introns:
        if model.start <= intron[0] and intron[1] <= model.end and intron not in model_introns:
            return False
    for intron in model_introns:
        if alignment.start <= intron[0] and intron[1] <= alignment.end and intron not in alignment_introns:
            return False
    return True


def overlapping_pairs(left: Sequence[Footprint], right: Sequence[Footprint]) -> Iterator[tuple[int, int]]:
    """The index pairs ``(i, j)`` of ``left[i]`` and ``right[j]`` whose spans overlap on one strand (a prefilter: the coding bases are for :func:`shared_coding`).

    Sorted by the start of ``right`` with a window of the longest span, so the cost follows the number of neighbours, not the square of the number of models.
    """
    for strand in (1, -1):
        members = sorted((index for index, item in enumerate(right) if item.strand == strand), key=lambda index: right[index].start)
        if not members:
            continue
        starts = [right[index].start for index in members]
        longest = max(right[index].end - right[index].start + 1 for index in members)
        for i, item in enumerate(left):
            if item.strand != strand:
                continue
            first = bisect_left(starts, item.start - longest)
            last = bisect_right(starts, item.end)
            for slot in range(first, last):
                j = members[slot]
                if right[j].end >= item.start:
                    yield i, j


# ---------------------------------------------------------------------------------------------
# Contenders and their support
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Contender:
    """A model that can be chosen: the gate-kept model, its footprint, and its place in the strategy's order of tools (for determinism)."""

    model: GateModel
    footprint: Footprint
    order: int

    @property
    def tool(self) -> str:
        return self.model.candidate.tool

    @property
    def candidate_id(self) -> str:
        return self.model.candidate.candidate_id

    @property
    def key(self) -> Key:
        return (self.tool, self.candidate_id)

    @property
    def start(self) -> int:
        return self.model.start

    @property
    def end(self) -> int:
        return self.model.end

    @property
    def strand(self) -> int:
        return self.model.strand


def contender_of(model: GateModel, order: int) -> Contender:
    return Contender(model=model, footprint=footprint_of_model(model), order=order)


@dataclass(frozen=True)
class Assessment:
    """What backs a contender, counted against the whole pool of predictors' models and the protein alignments.

    ``agreeing_tools`` are the predictors that agree on it (itself included when it is a predictor's), ``overlapping_tools`` every predictor with a model that overlaps it
    (itself included), ``identical_tools`` the predictors whose model has this very CDS structure, ``protein_alignments`` the intact alignments that support it and
    ``lesion_alignments`` the lesion-called alignments that overlap it. ``supported`` and ``support`` are the module docstring's.
    """

    contender: Contender
    agreeing_tools: tuple[str, ...]
    overlapping_tools: tuple[str, ...]
    identical_tools: tuple[str, ...]
    protein_alignments: int
    lesion_alignments: int
    supported: bool
    support: int

    @property
    def key(self) -> Key:
        return self.contender.key

    @property
    def single_source(self) -> bool:
        """Exactly one predictor has a model that overlaps this one (module docstring): the user's ``single_source``."""
        return len(self.overlapping_tools) == 1

    def preference(self, consensus: bool = False) -> tuple[int, int, int, int, int, int, str]:
        """The sort key of the choice: ascending order is the order of preference. Supported first, then more support, then the longer CDS; a consensus model (``consensus``) wins
        a tie on those three (T584, option B: the consensus decides where its evidence decides nothing), then the lower start, the predictor's place and the id."""
        c = self.contender
        return (0 if self.supported else 1, -self.support, -c.footprint.cds_length, 0 if consensus else 1, c.start, c.order, c.candidate_id)


def assess(
    contenders: Sequence[Contender],
    voters: Sequence[Contender],
    alignments: Sequence[Footprint],
    lesion_alignments: Sequence[Footprint],
    params: RescueParameters,
) -> dict[Key, Assessment]:
    """The :class:`Assessment` of every contender. ``voters`` are the predictors' models (the pool): a contender that is not one of them (EVM's model) is judged
    against them without being counted as a predictor."""
    voter_tools = {item.tool for item in voters}
    agreeing: list[set[str]] = [set() for _ in contenders]
    overlapping: list[set[str]] = [set() for _ in contenders]
    identical: list[set[str]] = [set() for _ in contenders]
    protein: list[int] = [0] * len(contenders)
    lesion: list[int] = [0] * len(contenders)
    for index, contender in enumerate(contenders):
        if contender.tool in voter_tools:
            agreeing[index].add(contender.tool)
            overlapping[index].add(contender.tool)
            identical[index].add(contender.tool)
    contender_prints = [item.footprint for item in contenders]
    for i, j in overlapping_pairs(contender_prints, [item.footprint for item in voters]):
        mine, theirs = contenders[i], voters[j]
        if mine.key == theirs.key or not overlaps(mine.footprint, theirs.footprint):
            continue
        overlapping[i].add(theirs.tool)
        if agrees(mine.footprint, theirs.footprint, params):
            agreeing[i].add(theirs.tool)
        if mine.footprint.segments == theirs.footprint.segments and mine.footprint.strand == theirs.footprint.strand:
            identical[i].add(theirs.tool)
    for i, j in overlapping_pairs(contender_prints, alignments):
        if supports(alignments[j], contender_prints[i], params):
            protein[i] += 1
    for i, j in overlapping_pairs(contender_prints, lesion_alignments):
        if overlaps(lesion_alignments[j], contender_prints[i]):
            lesion[i] += 1
    result: dict[Key, Assessment] = {}
    order = {tool: place for place, tool in sorted((item.order, item.tool) for item in voters)}

    def tools(found: set[str]) -> tuple[str, ...]:
        return tuple(sorted(found, key=lambda tool: (order.get(tool, 999), tool)))

    for index, contender in enumerate(contenders):
        supported = len(agreeing[index]) >= params.min_agreeing_predictors or protein[index] > 0
        result[contender.key] = Assessment(
            contender=contender,
            agreeing_tools=tools(agreeing[index]),
            overlapping_tools=tools(overlapping[index]),
            identical_tools=tools(identical[index]),
            protein_alignments=protein[index],
            lesion_alignments=lesion[index],
            supported=supported,
            support=len(agreeing[index]) + (1 if protein[index] > 0 else 0),
        )
    return result


# ---------------------------------------------------------------------------------------------
# The choice
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Lost:
    """A model that was not adopted: the model it overlaps that was (``winner``), and the reason in words. ``identical`` is true when it has the very CDS structure of the
    winner (another predictor's copy of the same gene: not a separate candidate, so it is not listed as unsupported; the kept gene's ``sources`` name it)."""

    assessment: Assessment
    winner: Contender
    reason: str
    identical: bool = False


def _describe(assessment: Assessment) -> str:
    return (
        f"{len(assessment.agreeing_tools)} predictor(s) agree on it"
        + (f", {assessment.protein_alignments} intact protein alignment(s) support it" if assessment.protein_alignments else ", no intact protein alignment supports it")
        + f", CDS {assessment.contender.footprint.cds_length} nt"
    )


def choose(
    assessments: Iterable[Assessment],
    blockers: Sequence[Contender] = (),
    *,
    stage: str = STAGE_RESCUE,
    consensus_keys: frozenset[Key] = frozenset(),
) -> tuple[list[Assessment], list[Lost]]:
    """Adopt models greedily in order of preference (module docstring): a model is adopted when no ``blockers`` model and no model adopted before it overlaps it.

    ``consensus_keys`` are the models the consensus selected: they win a tie of the preference rule (:meth:`Assessment.preference`) and their losses are worded ``consensus``.
    Returns ``(adopted, lost)``, both ascending by start. A lost model names the model it lost to (``winner``) and why: ``stage`` words the reason of any other model.
    """
    adopted: list[Assessment] = []
    lost: list[Lost] = []
    blocker_keys = {item.key for item in blockers}
    # the models taken so far, by strand, sorted by start, with the longest span among them (a window of starts bounds the search)
    starts: dict[int, list[int]] = {1: [], -1: []}
    taken: dict[int, list[Contender]] = {1: [], -1: []}
    longest: dict[int, int] = {1: 0, -1: 0}

    def take(item: Contender) -> None:
        slot = bisect_right(starts[item.strand], item.start)
        starts[item.strand].insert(slot, item.start)
        taken[item.strand].insert(slot, item)
        longest[item.strand] = max(longest[item.strand], item.end - item.start + 1)

    for blocker in blockers:
        take(blocker)
    for assessment in sorted(assessments, key=lambda item: item.preference(item.key in consensus_keys)):
        mine = assessment.contender
        first = bisect_left(starts[mine.strand], mine.start - longest[mine.strand])
        last = bisect_right(starts[mine.strand], mine.end)
        rivals = [other for other in taken[mine.strand][first:last] if other.key != mine.key and other.end >= mine.start and overlaps(mine.footprint, other.footprint)]
        if not rivals:
            adopted.append(assessment)
            take(mine)
            continue
        same = next((other for other in rivals if other.footprint.segments == mine.footprint.segments), None)
        rival = same or rivals[0]
        where = f"{rival.tool} {rival.candidate_id} ({rival.start}-{rival.end})"
        what = "the host-curated model" if rival.key in blocker_keys else "the consensus model" if rival.key in consensus_keys else "the model chosen before it"
        mine_stage = STAGE_CONSENSUS if mine.key in consensus_keys else stage
        if rival.key in blocker_keys and same is None:
            reason = f"{mine_stage}: it shares coding bases on the same strand with {what} {where}, which the host-model curation decided (T565): it is not adopted ({_describe(assessment)})."
        else:
            reason = (
                f"{mine_stage}: it has the same CDS structure as {what} {where}: another predictor's copy of the same gene."
                if same is not None
                else f"{mine_stage}: it shares coding bases on the same strand with {what} {where} and ranks below it ({_describe(assessment)})."
            )
        lost.append(Lost(assessment=assessment, winner=rival, reason=reason, identical=same is not None))
    adopted.sort(key=lambda item: (item.contender.start, item.contender.end, item.contender.strand, item.contender.order, item.contender.candidate_id))
    lost.sort(key=lambda item: (item.assessment.contender.start, item.assessment.contender.end, item.assessment.contender.strand, item.assessment.contender.candidate_id))
    return adopted, lost


# ---------------------------------------------------------------------------------------------
# The whole combination of a strategy
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class KeptModel:
    """A model the combination kept: its assessment, the stage that adopted it (``consensus`` or ``rescue``) and its kind (``consensus``, ``single_source`` or
    ``supported_rescue``: the last two are the rescue's, the first is a consensus model). ``displaced`` are the consensus models this (rescue) model replaced (T584, option B)."""

    assessment: Assessment
    stage: str
    kind: str
    displaced: tuple[Key, ...] = ()

    @property
    def single_source(self) -> bool:
        return self.assessment.single_source


@dataclass(frozen=True)
class LostModel:
    """A model the combination did not keep, the stage that decided it and the model it lost to."""

    lost: Lost
    stage: str


@dataclass(frozen=True)
class ProtectedModel:
    """A model the host-model curation decided (T565): it is kept as it is and nothing overlapping it is adopted. ``stage`` and ``kind`` are what the kept model reports
    (``curation`` and ``host_recovered`` / ``host_corrected`` for a host model it adopted; ``consensus`` and ``consensus`` for a prediction it kept against a host model)."""

    contender: Contender
    stage: str
    kind: str


@dataclass(frozen=True)
class ReplacedModel:
    """A consensus model the curation replaced by a host model (``winner``), with the reason in words."""

    contender: Contender
    winner: Contender
    reason: str


@dataclass(frozen=True)
class CombinationOutcome:
    """What the consensus and the rescue made of the pool: the kept models (ascending by start), the lost ones and every assessment (by key)."""

    kept: tuple[KeptModel, ...]
    lost: tuple[LostModel, ...]
    assessments: Mapping[Key, Assessment] = field(default_factory=dict)
    parameters: RescueParameters = field(default_factory=RescueParameters.from_defaults)

    def kept_by_stage(self) -> dict[str, int]:
        """The kept models by the stage that adopted them; ``curation`` is there only when the host-model curation adopted a model (a run without host models keeps the two keys it always had)."""
        counts: dict[str, int] = {STAGE_CONSENSUS: 0, STAGE_RESCUE: 0}
        for item in self.kept:
            counts[item.stage] = counts.get(item.stage, 0) + 1
        return counts

    def kept_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {KIND_CONSENSUS: 0, KIND_SINGLE_SOURCE: 0, KIND_SUPPORTED_RESCUE: 0}
        for item in self.kept:
            counts[item.kind] = counts.get(item.kind, 0) + 1
        return counts


def combine(
    pool: Sequence[Contender],
    consensus: Sequence[Contender],
    alignments: Sequence[Footprint] = (),
    lesion_alignments: Sequence[Footprint] = (),
    params: RescueParameters | None = None,
    protected: Sequence[ProtectedModel] = (),
    replaced: Sequence[ReplacedModel] = (),
) -> CombinationOutcome:
    """The two choices of ``combined`` over the predictors' pool.

    ``pool`` is every predictor's gate-kept model; ``consensus`` the models the consensus step selected (members of the pool for TSEBRA, EVM's own models for EVM; its
    tools are not predictors, so they cast no vote). **One greedy choice over all of them** by the preference rule (supported, more support, longer CDS; a consensus model wins a
    tie): a pool model the consensus did not select is adopted where no better model overlaps it, that is where the consensus left the locus empty (the rescue: ``single_source``
    when only its own predictor has a model there, else ``supported_rescue``) **or where it outranks the consensus model there** (T584, option B, the user's answer of 2026-10-30:
    the consensus model is displaced and listed among the losses; the kept model's ``displaced`` names it).

    The host-model curation (T565, :mod:`.curation`) decides first: its ``protected`` models are kept as they are (a host model it adopted, a prediction it kept against a host model;
    they are not in ``consensus``), every model that overlaps one loses to it, and the ``replaced`` consensus models are listed among the losses at the stage ``curation``.
    A protected model is assessed like any other (its support is reported); it is never displaced and never adopted twice.
    """
    params = params or RescueParameters.from_defaults()
    selected = frozenset(item.key for item in consensus)
    protected_keys = {item.contender.key for item in protected}
    replaced_keys = {item.contender.key for item in replaced}
    contenders = [*consensus, *(item for item in pool if item.key not in selected and item.key not in protected_keys and item.key not in replaced_keys)]
    voters = list(pool)
    assessments = assess([*contenders, *(item.contender for item in protected), *(item.contender for item in replaced)], voters, alignments, lesion_alignments, params)
    adopted, lost_all = choose(
        [assessments[item.key] for item in contenders],
        blockers=[item.contender for item in protected],
        stage=STAGE_RESCUE,
        consensus_keys=selected,
    )
    displaced: dict[Key, list[Key]] = {}
    for item in lost_all:
        if item.assessment.key in selected and not item.identical:
            displaced.setdefault(item.winner.key, []).append(item.assessment.key)
    kept = [
        KeptModel(item, STAGE_CONSENSUS, KIND_CONSENSUS)
        if item.key in selected
        else KeptModel(item, STAGE_RESCUE, KIND_SINGLE_SOURCE if item.single_source else KIND_SUPPORTED_RESCUE, tuple(displaced.get(item.key, ())))
        for item in adopted
    ]
    kept.extend(KeptModel(assessments[item.contender.key], item.stage, item.kind) for item in protected)
    kept.sort(key=lambda item: (item.assessment.contender.start, item.assessment.contender.end, item.assessment.contender.strand, item.assessment.contender.candidate_id))
    lost = [LostModel(item, STAGE_CONSENSUS if item.assessment.key in selected else STAGE_RESCUE) for item in lost_all]
    lost.extend(LostModel(Lost(assessment=assessments[item.contender.key], winner=item.winner, reason=item.reason), STAGE_CURATION) for item in replaced)
    lost.sort(key=lambda item: (item.lost.assessment.contender.start, item.lost.assessment.contender.end, item.lost.assessment.contender.strand, item.lost.assessment.contender.candidate_id))
    return CombinationOutcome(kept=tuple(kept), lost=tuple(lost), assessments=assessments, parameters=params)
