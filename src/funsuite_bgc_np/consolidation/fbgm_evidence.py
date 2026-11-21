"""An f-BGM call that nothing supports is evidence, not a BGC, on a Gene Prediction Starship (T641).

The user's decision of 2026-11-01, "Rule now, calibrate later": for an input that came from Gene Prediction (``metadata.input_from_step`` ``gene_prediction``), an f-BGM
call that **no other BGC Mining detector supports** and that holds **no putative core enzyme** is kept as evidence and is not made a BGC. No threshold is
invented: f-BGM itself (``pred_score_top_ratio`` 0.01, ``TOOL_DEFAULTS["fbgm"]``) and every genome input are unchanged. A calibrated absolute threshold is the follow-up
card T647.

Why: upstream f-BGM keeps the peptides at or above the 0.99 quantile of the scores of its own input, so on a Starship of a few dozen genes the bar is the best-scoring
gene whatever its absolute score (SSB000756.1: one DDE transposase peptide, confidence 0.0006; SSB000352.1: one ankyrin-repeat peptide, 0.0022).

The rule (:data:`FBGM_EVIDENCE_ONLY_RULE_TEXT`):

* **Which calls**: the predictions of f-BGM, grouped by the consensus sweep that makes BGCs (:func:`~funsuite_bgc_np.consolidation.consolidator.sweep_consensus_windows`,
  the same overlap rule), whose group holds **no other detecting tool's prediction** (CoreFinder, BiG-SCAPE and the MIBiG search annotate and never detect, T447:
  :func:`~funsuite_bgc_np.consolidation.models.detector_tool_names`) and in which **no f-BGM prediction names a putative core enzyme** (the parser's ``core_genes`` /
  ``metadata.putative_core_enzyme``, as f-BGM's ``putative_BGC.csv`` records it). One call with a core enzyme, or one that another detector overlaps, keeps the whole group.
* **Where it runs**: **before** the merge, on the raw predictions, right after the tools' output is read and before the MIBiG search. A group set aside never reaches the
  consensus sweep, so the BGC counter is unbroken (``BGC_001``, ``BGC_002`` ... have no gap), the split rule (T443 c: it needs a core anchor, and a group with no core
  enzyme has none), the core extent (it needs detector support) and the MIBiG search (a call that is not a BGC is not searched) never see it. What remains goes on exactly as
  before; when nothing remains the report has no BGC (T823: a BGC exists only when a BGC Mining detector called it, so a Starship no detector called is a sequence with genes
  to be annotated, every gene in ``genes_outside_bgcs``) and the f-BGM call stays in ``metadata.fbgm_evidence_only``.
* **What is kept** (:class:`~funsuite_bgc_np.consolidation.models.FbgmEvidenceOnly`): the call as f-BGM wrote it (id, span, genes, ``#pep``, mean and maximum confidence,
  the core-enzyme and Pfam dictionaries, the method and run directory) and the rule's own ``method`` and version. ``tool_runs`` still says f-BGM ran and how many predictions it
  returned; the step status is unchanged (f-BGM answered: it is not ``failed``).
"""

from __future__ import annotations

from collections.abc import Sequence

from ..defaults import TOOL_DEFAULTS
from .consolidator import sweep_consensus_windows
from .models import (
    FBGM_EVIDENCE_ONLY_METHOD,
    FbgmEvidenceOnly,
    FbgmEvidenceOnlyMetadata,
    detector_tool_names,
    tool_key,
)
from .parsers.base import RawBGC

#: ``metadata`` key of a consolidated report that holds the record of the rule (a :class:`~funsuite_bgc_np.consolidation.models.FbgmEvidenceOnlyMetadata`).
FBGM_EVIDENCE_KEY = "fbgm_evidence_only"

#: Moves with any change to the rule below (which calls it sets aside, where it runs, what it keeps).
FBGM_EVIDENCE_ONLY_RULE_VERSION = "1"

#: :func:`~funsuite_bgc_np.consolidation.models.tool_key` of f-BGM's parser name (``f-BGM``).
FBGM_TOOL_KEY = "fbgm"

FBGM_EVIDENCE_ONLY_RULE_TEXT = (
    "For an input that came from Gene Prediction, an f-BGM call that no other BGC Mining detector's prediction overlaps and that holds no putative core "
    "enzyme is kept as evidence and is not made a BGC: f-BGM keeps the peptides at the 0.99 quantile of the scores of its own input, so on a short Starship the bar "
    "is the best-scoring gene whatever its absolute score. f-BGM itself and every genome input are unchanged."
)

FBGM_EVIDENCE_ONLY_REASON = (
    "The only BGC Mining detector that predicted this region is f-BGM, and its prediction names no putative core enzyme. On a Gene Prediction sequence "
    "f-BGM's relative threshold (the top 1 % of the scores of the input itself) calls the best-scoring gene of a short sequence whatever its absolute score, so the call "
    "is kept as evidence and is not a BGC (a FunSuite rule, not a detection)."
)


def fbgm_evidence_only_enabled() -> bool:
    return bool(TOOL_DEFAULTS["fbgm_step0_evidence_only"]["enabled"])


def is_fbgm_prediction(prediction: RawBGC) -> bool:
    return tool_key(prediction.tool_name) == FBGM_TOOL_KEY


def names_a_core_enzyme(prediction: RawBGC) -> bool:
    """Whether f-BGM named a putative core enzyme for the call, as its ``putative_BGC.csv`` records it (the parser's ``core_genes`` and ``metadata.putative_core_enzyme``)."""
    return bool(prediction.core_genes) or bool(prediction.metadata.get("putative_core_enzyme"))


def is_evidence_only_group(group: Sequence[RawBGC]) -> bool:
    """Whether a group of overlapping predictions is one the rule sets aside: f-BGM is its only detector and none of its f-BGM predictions names a core enzyme."""
    if not group or {tool_key(name) for name in detector_tool_names(p.tool_name for p in group)} != {FBGM_TOOL_KEY}:
        return False
    return not any(names_a_core_enzyme(p) for p in group if is_fbgm_prediction(p))


def set_aside_fbgm_calls(
    raw_bgcs: Sequence[RawBGC], *, min_overlap_bp: int, min_overlap_fraction: float
) -> tuple[list[RawBGC], list[RawBGC]]:
    """``(kept, set_aside)``: ``raw_bgcs`` without the f-BGM calls the rule keeps as evidence, in their order, and those calls.

    The groups are the consensus sweep's own (same overlap numbers, per scaffold), so "supported by no other detector" means exactly "no other detector's prediction would
    have been merged into its BGC". A prediction with no span is never a candidate BGC and is left alone.
    """
    by_scaffold: dict[str, list[RawBGC]] = {}
    for prediction in raw_bgcs:
        if prediction.has_span:
            by_scaffold.setdefault(prediction.scaffold, []).append(prediction)
    aside_ids: set[int] = set()
    for predictions in by_scaffold.values():
        for group in sweep_consensus_windows(predictions, min_overlap_bp=min_overlap_bp, min_overlap_fraction=min_overlap_fraction):
            if is_evidence_only_group(group):
                aside_ids.update(id(p) for p in group if is_fbgm_prediction(p))
    return [p for p in raw_bgcs if id(p) not in aside_ids], [p for p in raw_bgcs if id(p) in aside_ids]


def fbgm_evidence_record(prediction: RawBGC) -> FbgmEvidenceOnly:
    """The record of one f-BGM prediction kept as evidence only: what f-BGM wrote for it, read as the parser recorded it."""
    metadata = prediction.metadata
    pfam: dict[str, list[str]] = {}
    for domain in prediction.domains:
        pfam.setdefault(str(domain.get("locus_tag", "")), []).append(str(domain.get("domain", "")))
    core = {str(gene): [str(label) for label in labels] for gene, labels in (metadata.get("putative_core_enzyme") or {}).items()}
    return FbgmEvidenceOnly(
        original_id=prediction.original_id,
        scaffold=prediction.scaffold,
        start=prediction.start,
        end=prediction.end,
        genes=list(prediction.all_genes),
        pep_count=metadata.get("pep_count"),
        confidence_score_mean=prediction.score,
        confidence_score_max=metadata.get("confidence_score_max"),
        putative_core_enzyme=core,
        pfam_domains=pfam,
        raw_class=prediction.raw_class,
        tool_method=prediction.method,
        run_dir=metadata.get("run_dir"),
        method=FBGM_EVIDENCE_ONLY_METHOD,
        rule_version=FBGM_EVIDENCE_ONLY_RULE_VERSION,
        reason=FBGM_EVIDENCE_ONLY_REASON,
    )


def fbgm_evidence_metadata(set_aside: Sequence[RawBGC], *, enabled: bool) -> FbgmEvidenceOnlyMetadata:
    """``metadata["fbgm_evidence_only"]``: the rule and the calls it kept as evidence, in f-BGM's order."""
    return FbgmEvidenceOnlyMetadata(
        rule_version=FBGM_EVIDENCE_ONLY_RULE_VERSION,
        enabled=enabled,
        rule=FBGM_EVIDENCE_ONLY_RULE_TEXT,
        records=[fbgm_evidence_record(p) for p in set_aside],
    )


def evidence_note(set_aside: Sequence[RawBGC]) -> str:
    """The sentence ``tool_runs["f-BGM"]["notes"]`` and the progress log carry when the rule set calls aside."""
    spans = ", ".join(f"{p.original_id} ({p.scaffold}:{p.start}-{p.end}, confidence {p.score})" for p in set_aside)
    return (
        f"{len(set_aside)} f-BGM prediction(s) kept as evidence only, not made a BGC on this Gene Prediction sequence: no other BGC Mining detector "
        f"overlaps them and none names a putative core enzyme (metadata.fbgm_evidence_only; {spans})"
    )
