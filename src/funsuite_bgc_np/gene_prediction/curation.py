"""Gene Prediction's curation of the consensus with the host-genome models (T565, T561 N2, ``docs/gene_prediction.md`` §5a). Pure: no tool, no file, no network.

The host models (T564: NCBI's annotation of the host genome, lifted onto the input and judged by the intact-model gate) are used to **retrieve genes the predictors missed** and to
**correct predictions that are wrong**, knowing that host annotations are sometimes wrong too (4.4 % of the representative host models of truth set v3 are incomplete in the host
annotation itself). :func:`curate` runs in ``combined`` after the consensus and before the rescue (:mod:`.strategies`). It never reads a file and makes no decision that is not recorded.

**The rules** (``method`` ``funsuite-heuristic:host-curation``; every number is ``TOOL_DEFAULTS["gene_prediction"]["curation"]``):

1. **Which host models take part** (:func:`select_host_models`). Only the intact ones (T564's gate, on the host and on the input). The host annotations are taken in the order of
   ``source_order`` (RefSeq, then GenBank, then a file the user gave): a model of a lower source that shares a coding base with a kept model of a higher one is not used
   (``source_outranked``). Within a source the intact-model gate chooses once more, with its own rules (one representative transcript per gene in the annotation's own order, the longer CDS
   where two genes of one annotation overlap): what it does not keep is not used (``not_representative_transcript``, ``same_strand_overlap``). Nothing here is a host annotation error.
2. **Retrieval.** An intact host model on a strand and in a locus where no model of the consensus lies is adopted: ``host_recovered``.
3. **Confirmation.** An intact host model with the very CDS structure of a consensus model (the same parts on the same strand in the same frame) is no change: the prediction stays,
   recorded as ``host_confirmed`` with the host annotation's source.
4. **Correction.** An intact host model that overlaps one or more consensus models of a different structure replaces **all** of them (``host_corrected``) **only when the protein evidence does not
   favour the prediction against any one of them**. The protein evidence compares intact miniprot alignments by their **intron chain**: an alignment *matches* a model when it shares the reading
   frame over at least ``chain_match_min_overlap`` of the shorter CDS and its introns are exactly the model's (:func:`chain_matches`). Each alignment counts once, for the model whose chain it
   has; **an alignment that has the intron chain of both models (they differ only at their ends) matches neither**, because it cannot tell them apart. The evidence *favours the prediction* when at
   least ``prediction_favoured_min_excess`` (1: strictly more) more alignments match its chain than the host model's. Then the prediction stays, flagged ``host_model_conflict`` and listed in
   ``host_model_conflicts.tsv``: **a possible host annotation error**, never silently resolved. Agreement between predictors does not count against a host model: the predictors share their training
   data, and 50 of the 55 hosts of truth set v3 are in it.
5. **Two host models, one prediction.** A host model whose rule would replace a prediction that another host model's conflict keeps is itself not adopted (it is recorded as a conflict with that
   prediction): a prediction is either kept or replaced, never both.
6. **The curated models are protected** (:class:`~funsuite_bgc_np.gene_prediction.rescue.ProtectedModel`): the rescue that follows (the T584 displacement included) adopts nothing that overlaps
   them; the models of the predictors that overlap them are listed in ``unsupported_candidates.tsv``.
7. **A host model that fails the gate** is a ``host_model_defect`` (:func:`host_defects`): T564 judged it on the host sequence and it is not intact there, so the host annotation is incomplete or wrong.
   It is never adopted, whatever the predictors say, and every one is recorded with the gate's rule and its identifiers in the host annotation, so the errors can go back to the annotation's owner.
   A lift artefact (an indel or a substitution the Starship has, the end of the input cutting a gene) is **not** a host error and is not recorded here.

Coordinates are 1-based inclusive, strand ``1`` / ``-1``; the CDS structure is the ascending parts and the codon position of the first base in each (:class:`~funsuite_bgc_np.gene_prediction.rescue.Footprint`).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..consolidation.models import GENE_PREDICTION_CURATION_METHOD
from ..defaults import TOOL_DEFAULTS
from .candidates import GeneCandidate
from .gate import GateParameters, apply_gate
from .host_models import CATEGORY_HOST_DEFECT, LiftedModel
from .rescue import (
    KIND_CONSENSUS,
    KIND_HOST_CORRECTED,
    KIND_HOST_RECOVERED,
    STAGE_CONSENSUS,
    STAGE_CURATION,
    Contender,
    Footprint,
    ProtectedModel,
    ReplacedModel,
    contender_of,
    introns,
    shared_coding,
)

#: The ``method`` of every decision of the curation (a FunSuite rule).
CURATION_METHOD = GENE_PREDICTION_CURATION_METHOD
#: The kinds the curation records (the words of the report's ``CurationKind``).
KIND_CONFIRMED = "host_confirmed"
KIND_CONFLICT = "host_model_conflict"
KIND_DEFECT = "host_model_defect"
#: The place of a host model in the strategy's order of tools (after every predictor and EVidenceModeler's 100): only a tie-break, a host model never goes through the rescue's choice.
HOST_CONTENDER_ORDER = 200
#: Why an intact host model is not used (the ``reason`` of :class:`HostNotUsed`).
NOT_USED_OUTRANKED = "source_outranked"

Key = tuple[str, str]


@dataclass(frozen=True)
class CurationParameters:
    """The numbers of the rules (``TOOL_DEFAULTS["gene_prediction"]["curation"]``)."""

    source_order: tuple[str, ...]
    chain_match_min_overlap: float
    prediction_favoured_min_excess: int

    @classmethod
    def from_defaults(cls) -> CurationParameters:
        values = TOOL_DEFAULTS["gene_prediction"]["curation"]
        return cls(
            source_order=tuple(values["source_order"]),
            chain_match_min_overlap=float(values["chain_match_min_overlap"]),
            prediction_favoured_min_excess=int(values["prediction_favoured_min_excess"]),
        )

    def as_record(self) -> dict[str, Any]:
        return {
            "source_order": list(self.source_order),
            "chain_match_min_overlap": self.chain_match_min_overlap,
            "prediction_favoured_min_excess": self.prediction_favoured_min_excess,
        }


# ---------------------------------------------------------------------------------------------
# The host models that take part
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HostModel:
    """An intact host model that takes part in the curation: its contender (tool ``host_models``) and the annotation source it comes from."""

    contender: Contender
    source: str

    @property
    def candidate(self) -> GeneCandidate:
        return self.contender.model.candidate

    @property
    def key(self) -> Key:
        return self.contender.key

    def attribute(self, name: str) -> str | None:
        value = self.candidate.attributes.get(name)
        return str(value) if value not in (None, "") else None

    @property
    def host_locus_tag(self) -> str | None:
        return self.attribute("locus_tag")

    @property
    def host_protein_id(self) -> str | None:
        return self.attribute("protein_id")

    @property
    def host_accession(self) -> str | None:
        return self.attribute("host_accession")

    @property
    def host_start(self) -> int | None:
        text = self.attribute("host_start")
        return int(text) if text and text.isdigit() else None

    @property
    def host_end(self) -> int | None:
        text = self.attribute("host_end")
        return int(text) if text and text.isdigit() else None

    @property
    def name(self) -> str:
        """How the model is named in a sentence: its identifiers in the host annotation, else the candidate id."""
        parts = [part for part in (self.host_locus_tag, self.host_protein_id) if part]
        return "/".join(parts) if parts else self.candidate.candidate_id


@dataclass(frozen=True)
class HostNotUsed:
    """An intact host model that does not take part: the ``reason`` (``source_outranked`` or the gate's rule) and the words."""

    candidate_id: str
    source: str
    reason: str
    detail: str


@dataclass(frozen=True)
class HostSelection:
    models: tuple[HostModel, ...]
    not_used: tuple[HostNotUsed, ...] = ()


def source_of(candidate: GeneCandidate) -> str:
    """The annotation source of a host candidate (``refseq``, ``genbank`` or ``user_supplied``)."""
    return str(candidate.attributes.get("host_source") or "user_supplied")


def select_host_models(
    candidates: Sequence[GeneCandidate], sequence: str, params: CurationParameters | None = None, gate_params: GateParameters | None = None
) -> HostSelection:
    """The host models that take part (rule 1): the intact candidates, source by source in ``source_order``, each source through the gate once more (one transcript per gene in the
    annotation's own order, the longer CDS between overlapping genes), a model that shares a coding base with a kept model of a higher source left out."""
    params = params or CurationParameters.from_defaults()
    order = {source: place for place, source in enumerate(params.source_order)}
    by_source: dict[str, list[GeneCandidate]] = {}
    for candidate in candidates:
        by_source.setdefault(source_of(candidate), []).append(candidate)
    kept: list[HostModel] = []
    not_used: list[HostNotUsed] = []
    for source in sorted(by_source, key=lambda name: (order.get(name, len(order)), name)):
        gated = apply_gate(by_source[source], sequence, gate_params)
        not_used.extend(HostNotUsed(item.candidate_id or "", source, item.rule, item.reason) for item in gated.rejected)
        for model in gated.kept:
            contender = contender_of(model, HOST_CONTENDER_ORDER)
            rival = next((other for other in kept if _shares(other.contender, contender)), None)
            if rival is None:
                kept.append(HostModel(contender, source))
            else:
                not_used.append(
                    HostNotUsed(
                        model.candidate.candidate_id,
                        source,
                        NOT_USED_OUTRANKED,
                        f"it shares coding bases on the same strand with the {rival.source} model {rival.name} ({rival.contender.start}-{rival.contender.end}), and {rival.source} outranks {source}",
                    )
                )
    kept.sort(key=lambda item: (item.contender.start, item.contender.end, item.contender.strand, item.key))
    return HostSelection(models=tuple(kept), not_used=tuple(not_used))


def _shares(a: Contender, b: Contender) -> bool:
    return a.strand == b.strand and shared_coding(a.footprint, b.footprint)[0] > 0


# ---------------------------------------------------------------------------------------------
# The protein evidence on a model's intron chain
# ---------------------------------------------------------------------------------------------


def chain_matches(alignment: Footprint, model: Footprint, params: CurationParameters) -> bool:
    """Whether an intact alignment *matches* a model (the module docstring, rule 4): the same strand, the reading frame shared over at least ``chain_match_min_overlap`` of the shorter CDS,
    and the very introns of the model (every one of the alignment's introns is the model's and the other way round, wherever they lie)."""
    if alignment.strand != model.strand:
        return False
    _, in_frame = shared_coding(alignment, model)
    if in_frame == 0 or in_frame < params.chain_match_min_overlap * min(alignment.cds_length, model.cds_length):
        return False
    return introns(alignment) == introns(model)


def pair_counts(host: Footprint, prediction: Footprint, alignments: Sequence[Footprint], params: CurationParameters) -> tuple[int, int]:
    """``(alignments that match the host model's chain, alignments that match the prediction's)``; each alignment counts once, for the model whose chain it has, so an alignment that
    has both chains (the two models differ only at their ends) is counted for neither."""
    if introns(host) == introns(prediction):
        return 0, 0
    return (
        sum(1 for item in alignments if chain_matches(item, host, params)),
        sum(1 for item in alignments if chain_matches(item, prediction, params)),
    )


def structure_text(footprint: Footprint) -> str:
    """The CDS parts of a footprint as text, ascending: ``"1200-1500,1600-2100"``."""
    return ",".join(f"{low}-{high}" for low, high in footprint.segments)


def same_structure(a: Footprint, b: Footprint) -> bool:
    """The very CDS structure: the same strand, the same parts and the same frame."""
    return a.strand == b.strand and a.segments == b.segments and a.codon0 == b.codon0


# ---------------------------------------------------------------------------------------------
# The curation
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CurationAction:
    """One decision of the curation about one host model.

    ``kind`` is ``host_recovered``, ``host_corrected``, ``host_confirmed`` or ``host_model_conflict``. ``predictions`` are the consensus models it concerns: the ones a corrected host model replaces, the
    one a confirmed host model equals, the ones that outweigh a conflicting host model. ``kept`` is the model that stays at the locus (the host model, or the prediction).
    ``host_alignments`` and ``prediction_alignments`` are the matching counts of the pair that decided it (the largest over the predictions).
    """

    kind: str
    host: HostModel
    predictions: tuple[Contender, ...]
    kept: Contender
    host_alignments: int
    prediction_alignments: int
    reason: str


@dataclass(frozen=True)
class CurationOutcome:
    """What :func:`curate` made: the consensus models that are left to the rescue (``consensus``), the models it decided (``protected``), the predictions it replaced (``replaced``) and every
    decision (``actions``, ascending by host model)."""

    consensus: tuple[Contender, ...]
    protected: tuple[ProtectedModel, ...]
    replaced: tuple[ReplacedModel, ...]
    actions: tuple[CurationAction, ...]

    def count_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for action in self.actions:
            counts[action.kind] = counts.get(action.kind, 0) + 1
        return counts


@dataclass
class _Verdict:
    host: HostModel
    over: list[Contender]
    kind: str
    identical: Contender | None = None
    outweighing: list[Contender] | None = None
    host_alignments: int = 0
    prediction_alignments: int = 0
    pairs: Mapping[Key, tuple[int, int]] | None = None
    demoted: bool = False


def _describe(model: Contender) -> str:
    return f"{model.tool} {model.candidate_id} ({structure_text(model.footprint)})"


def curate(
    consensus: Sequence[Contender], hosts: Sequence[HostModel], alignments: Sequence[Footprint], params: CurationParameters | None = None
) -> CurationOutcome:
    """Curate ``consensus`` with the intact ``hosts`` against the intact protein ``alignments`` (the module docstring, rules 2 to 6)."""
    params = params or CurationParameters.from_defaults()
    verdicts: list[_Verdict] = []
    for host in sorted(hosts, key=lambda item: (item.contender.start, item.contender.end, item.key)):
        over = [item for item in consensus if _shares(item, host.contender)]
        if not over:
            verdicts.append(_Verdict(host, [], KIND_HOST_RECOVERED))
            continue
        twin = next((item for item in over if same_structure(item.footprint, host.contender.footprint)), None)
        if twin is not None:
            verdicts.append(_Verdict(host, over, KIND_CONFIRMED, identical=twin))
            continue
        pairs = {item.key: pair_counts(host.contender.footprint, item.footprint, alignments, params) for item in over}
        outweighing = [item for item in over if pairs[item.key][1] - pairs[item.key][0] >= params.prediction_favoured_min_excess]
        decisive = max(outweighing or over, key=lambda item: (pairs[item.key][1] - pairs[item.key][0], pairs[item.key][1], item.start))
        verdicts.append(
            _Verdict(
                host, over, KIND_CONFLICT if outweighing else KIND_HOST_CORRECTED, outweighing=outweighing or None, pairs=pairs,
                host_alignments=pairs[decisive.key][0], prediction_alignments=pairs[decisive.key][1],
            )
        )

    # rule 5: a prediction another host model's conflict keeps is not replaced by this one
    kept_by_conflict = {item.key: item for verdict in verdicts if verdict.kind == KIND_CONFLICT for item in verdict.outweighing or []}
    for verdict in verdicts:
        if verdict.kind == KIND_HOST_CORRECTED:
            blocking = [item for item in verdict.over if item.key in kept_by_conflict]
            if blocking:
                verdict.kind, verdict.outweighing, verdict.demoted = KIND_CONFLICT, blocking, True

    actions: list[CurationAction] = []
    protected: dict[Key, ProtectedModel] = {}
    replaced: dict[Key, ReplacedModel] = {}
    for verdict in verdicts:
        host = verdict.host
        host_fp = host.contender.footprint
        if verdict.kind == KIND_HOST_RECOVERED:
            reason = (
                f"The consensus has no model at this locus; the {host.source} host model {host.name} is intact and is adopted "
                f"({structure_text(host_fp)}, CDS {host_fp.cds_length} nt). {CURATION_METHOD}"
            )
            actions.append(CurationAction(KIND_HOST_RECOVERED, host, (), host.contender, 0, 0, reason))
            protected[host.key] = ProtectedModel(host.contender, STAGE_CURATION, KIND_HOST_RECOVERED)
        elif verdict.kind == KIND_CONFIRMED:
            assert verdict.identical is not None
            twin = verdict.identical
            reason = f"The {host.source} host model {host.name} has the very CDS structure of {_describe(twin)}: the prediction stays, the host annotation agrees. {CURATION_METHOD}"
            actions.append(CurationAction(KIND_CONFIRMED, host, (twin,), twin, 0, 0, reason))
            protected[twin.key] = ProtectedModel(twin, STAGE_CONSENSUS, KIND_CONSENSUS)
        elif verdict.kind == KIND_HOST_CORRECTED:
            names = "; ".join(_describe(item) for item in verdict.over)
            reason = (
                f"The {host.source} host model {host.name} ({structure_text(host_fp)}) is intact and has a different structure from {names}; "
                f"the protein evidence does not favour the prediction against it ({verdict.host_alignments} intact alignment(s) have the host model's introns, "
                f"{verdict.prediction_alignments} the prediction's): the host model replaces it. {CURATION_METHOD}"
            )
            actions.append(CurationAction(KIND_HOST_CORRECTED, host, tuple(verdict.over), host.contender, verdict.host_alignments, verdict.prediction_alignments, reason))
            protected[host.key] = ProtectedModel(host.contender, STAGE_CURATION, KIND_HOST_CORRECTED)
            for item in verdict.over:
                replaced.setdefault(
                    item.key,
                    ReplacedModel(item, host.contender, f"curation: replaced by the {host.source} host model {host.name} ({structure_text(host_fp)}): {reason}"),
                )
        else:
            outweighing = verdict.outweighing or []
            names = "; ".join(_describe(item) for item in outweighing)
            if verdict.demoted:
                why = f"the prediction {names} is kept against another host model's conflict, so this one cannot replace it"
            else:
                why = (
                    f"the protein evidence favours the prediction: {verdict.prediction_alignments} intact alignment(s) have exactly the introns of {names}, "
                    f"{verdict.host_alignments} those of the host model"
                )
            reason = (
                f"The {host.source} host model {host.name} ({structure_text(host_fp)}) is intact and differs from {names}, but {why}: the prediction stays and the host annotation may be wrong here. "
                f"{CURATION_METHOD}"
            )
            actions.append(
                CurationAction(KIND_CONFLICT, host, tuple(outweighing), outweighing[0], verdict.host_alignments, verdict.prediction_alignments, reason)
            )
            for item in outweighing:
                protected.setdefault(item.key, ProtectedModel(item, STAGE_CONSENSUS, KIND_CONSENSUS))
    gone = set(replaced) | set(protected)
    remaining = tuple(item for item in consensus if item.key not in gone)
    protected_models = tuple(sorted(protected.values(), key=lambda item: (item.contender.start, item.contender.end, item.contender.key)))
    return CurationOutcome(
        consensus=remaining,
        protected=protected_models,
        replaced=tuple(sorted(replaced.values(), key=lambda item: (item.contender.start, item.contender.end, item.contender.key))),
        actions=tuple(actions),
    )


# ---------------------------------------------------------------------------------------------
# The host models that fail the gate
# ---------------------------------------------------------------------------------------------


def host_defects(lifted: Sequence[LiftedModel]) -> tuple[LiftedModel, ...]:
    """The lifted host models that fail the intact-model gate on the host sequence itself (rule 7): host annotation errors, in the order of their position on the input. A model that fails
    only after the lift (an indel, a substitution, a clipped end) is not one, and a model with no counterpart on the input has no place to record."""
    found = [item for item in lifted if item.category == CATEGORY_HOST_DEFECT and item.candidate is not None]
    return tuple(sorted(found, key=lambda item: (item.candidate.start, item.candidate.end, item.candidate.candidate_id)))  # type: ignore[union-attr]


def candidate_facts(candidate: GeneCandidate) -> Mapping[str, Any]:
    """The host annotation's own identifiers of a lifted candidate (what a correction goes back to its owner with)."""

    def number(name: str) -> int | None:
        text = str(candidate.attributes.get(name) or "")
        return int(text) if text.isdigit() else None

    return {
        "host_locus_tag": candidate.attributes.get("locus_tag") or None,
        "host_protein_id": candidate.attributes.get("protein_id") or None,
        "host_accession": candidate.attributes.get("host_accession") or None,
        "host_start": number("host_start"),
        "host_end": number("host_end"),
    }
