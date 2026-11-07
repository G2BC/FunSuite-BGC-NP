"""CoreFinder's answer for a BGC that no BGC Mining detector called is evidence only (T611).

CoreFinder is an annotator, never a detector (:data:`~funsuite_bgc_np.consolidation.models.ANNOTATOR_TOOL_KEYS`, T447). For a BGC a detector
called, ``funsuite consolidate --run-corefinder`` adds CoreFinder's product class as one more ``tool_predictions`` entry and lets it name a BGC
whose detectors said ``Other`` (``ConsolidationEngine.integrate_corefinder_results``). That is wrong for a BGC **no detector called**: the
whole-sequence BGC of a Gene Prediction Starship (T589) has no tool prediction, class ``Other`` and tier ``no_detector`` by rule, and CoreFinder's class of
a 28 kb sequence with no core and no tailoring gene (``Alkaloid``, the user's ``SSB000082.1``) must not turn it into a predicted alkaloid BGC in the
JSON, the TSV, the GFF3, the GenBank and every step after BGC Mining.

The rule (:func:`evidence_only_reason`) is about the BGC, not about the sample or the input: a BGC with **no detecting tool among its
predictions** keeps CoreFinder's answer as evidence only, whatever put it in the report. Two conditions give it today (the whole-sequence BGC
carries ``whole_sequence``; any other BGC with no detector prediction is the same case). A CoreFinder run over a whole Gene Prediction sequence (card T614, the
user's decision of 2026-10-31) applies the rule **per BGC**: its labels reach every gene; a BGC a detector called takes the sequence's product class as one
``CoreFinder`` tool prediction (``metadata.scope`` ``whole_sequence``, the sequence's id and span) and, when its detectors said ``Other``, as its class, exactly as a BGC
of a genome input takes its cluster's answer; a BGC no detector called keeps it as evidence only. What is kept (:func:`corefinder_evidence_record`, ``ConsolidatedBGC.metadata["corefinder_evidence"]``):

* CoreFinder's product class as it answered (``raw_class``) and the canonical class it maps to (``mapped_class``), with the BGC id, the
  CoreFinder input id and span, the core and tailoring genes it named and its ``method`` (``upstream:bgc-finder@<commit>``);
* the genes' own CoreFinder labels, exactly as for any BGC (``GeneFeature.annotations``, ``function``, ``is_core``, ``is_tailoring``): BGC
  Annotate's ``context_ingest`` reads them as ``corefinder_gene_role`` rows.

What is not changed: ``tool_predictions`` (no CoreFinder entry), ``consensus_class``, ``consensus_tier``, ``metadata.tool_count`` / ``tools``,
the core extent and the detector support. A BGC a detector called keeps today's behaviour exactly.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .models import (
    COREFINDER_EVIDENCE_ONLY_METHOD,
    ConsolidatedBGC,
    CorefinderEvidenceOnly,
    annotator_tool_names,
    detector_tool_names,
    tool_key,
)

#: The key of ``ConsolidatedBGC.metadata`` that holds the record (a :class:`~funsuite_bgc_np.consolidation.models.CorefinderEvidenceOnly`).
COREFINDER_EVIDENCE_KEY = "corefinder_evidence"

#: Moves with any change to the rule below (which BGCs it covers, what it keeps).
EVIDENCE_ONLY_RULE_VERSION = "1"

EVIDENCE_ONLY_REASON_WHOLE_SEQUENCE = (
    "No BGC Mining detector called this BGC: it is the whole-sequence BGC of a Gene Prediction sequence, a unit of analysis and not a "
    "detection. CoreFinder's product class and span are therefore evidence only: they add no tool prediction and change neither the class nor "
    "the tier. CoreFinder's labels of the genes are kept as gene labels."
)
EVIDENCE_ONLY_REASON_NO_DETECTOR = (
    "No BGC Mining detector predicted this BGC, so CoreFinder's product class and span are evidence only: they add no tool prediction and "
    "change neither the class nor the tier. CoreFinder's labels of the genes are kept as gene labels."
)

#: The name CoreFinder's evidence carries in ``tool_predictions`` and in the exports (``tool_key`` ``corefinder``).
COREFINDER_NAME = "CoreFinder"


def evidence_only_reason(bgc: ConsolidatedBGC) -> str | None:
    """Why CoreFinder's answer for ``bgc`` is evidence only, or ``None`` when a detector called the BGC (the answer then stays a tool prediction).

    A BGC is *called by no detector* when it is the whole-sequence BGC (``whole_sequence``) or none of its ``tool_predictions`` is a detecting
    tool's (CoreFinder, BiG-SCAPE and the MIBiG search annotate and never detect: :func:`detector_tool_names`).
    """
    if bgc.whole_sequence is not None:
        return EVIDENCE_ONLY_REASON_WHOLE_SEQUENCE
    if not detector_tool_names(evidence.tool_name for evidence in bgc.tool_predictions):
        return EVIDENCE_ONLY_REASON_NO_DETECTOR
    return None


def corefinder_evidence_record(
    bgc: ConsolidatedBGC,
    *,
    reason: str,
    raw_class: str,
    mapped_class: str,
    core_genes: Sequence[str],
    tailoring_genes: Sequence[str],
    method: str | None,
    original_id: str | None = None,
    span: tuple[int, int] | None = None,
) -> CorefinderEvidenceOnly:
    """The record of CoreFinder's answer for ``bgc`` kept as evidence only; the input id and span are the BGC's own (its cluster file's name and span) unless
    ``original_id`` and ``span`` name another input: with Gene Prediction CoreFinder reads the whole sequence (T614), and the BGC keeps the sequence's id and span."""
    return CorefinderEvidenceOnly(
        bgc_id=bgc.consolidated_id,
        original_id=original_id or bgc.consolidated_id,
        raw_class=raw_class,
        mapped_class=mapped_class,
        start=span[0] if span else bgc.max_start,
        end=span[1] if span else bgc.max_end,
        core_genes=list(core_genes),
        tailoring_genes=list(tailoring_genes),
        method=method,
        rule=COREFINDER_EVIDENCE_ONLY_METHOD,
        rule_version=EVIDENCE_ONLY_RULE_VERSION,
        reason=reason,
    )


def corefinder_evidence_of(bgc: ConsolidatedBGC) -> CorefinderEvidenceOnly | None:
    """The BGC's kept CoreFinder evidence, or ``None`` (a BGC a detector called, CoreFinder not run, or a report written before T611)."""
    raw: Any = (bgc.metadata or {}).get(COREFINDER_EVIDENCE_KEY)
    return CorefinderEvidenceOnly.model_validate(raw) if isinstance(raw, dict) else None


def evidence_only_bgc_ids(bgcs: Sequence[ConsolidatedBGC]) -> list[str]:
    """The ids of the BGCs of ``bgcs`` whose CoreFinder answer is kept as evidence only, in report order."""
    return [bgc.consolidated_id for bgc in bgcs if corefinder_evidence_of(bgc) is not None]


def bgc_annotator_names(bgc: ConsolidatedBGC) -> list[str]:
    """The annotators of ``bgc``, sorted: those with evidence in ``tool_predictions`` and CoreFinder when its answer is kept as evidence only.

    The one place the exports' ``annotators`` (GFF3 attribute, GenBank qualifier) come from: an evidence-only CoreFinder labelled the BGC's genes
    and is an annotator of it although it adds no prediction.
    """
    names = set(annotator_tool_names(evidence.tool_name for evidence in bgc.tool_predictions))
    if corefinder_evidence_of(bgc) is not None and not any(tool_key(name) == tool_key(COREFINDER_NAME) for name in names):
        names.add(COREFINDER_NAME)
    return sorted(names)
