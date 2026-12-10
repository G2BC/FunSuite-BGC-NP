"""Where a secreted protein would go inside the HOST PLANT cell, recorded beside the role (T831; ``docs/bgc_annotate.md`` §32.16).

The pure rule that turns the ``host_localization_prediction`` rows LOCALIZER's annotator wrote (T831,
:mod:`funsuite_bgc_np.bgc_annotate.host_localization`) into :class:`~funsuite_bgc_np.consolidation.models.HostLocalizationAnnotation`
on a gene and :class:`~funsuite_bgc_np.consolidation.models.BgcHostLocalization` on a BGC. It **copies** what the rows say: it
computes no probability, moves no window and decides nothing.

**It changes nothing else about the gene.** The feature type is in the policies' ``never_informs_level``, no policy reads it, and
this module is called after the role is decided: no ``role``, ``protein_class``, ``reaction_class``, ``ec``, ``level``, ``flag`` or
``conflict`` of a gene depends on it (``tests/test_host_localization_block.py`` reconciles a tree with and without the rows and
compares every other field).

**It is not the fungal cell's localization.** ``GeneAnnotation.localization_top``, ``localization_set`` and ``secretion_class``
(T481) say where the protein goes in the fungus that makes it. This block says where LOCALIZER predicts it would go *after it has
entered a plant cell*: fungi have no chloroplast, so a chloroplast call here is never a statement about the fungal cell. Every
sentence this module writes says so.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .. import localizer as lz
from ..consolidation.models import (
    AnnotationEvidence,
    BgcHostLocalization,
    HostLocalizationAnnotation,
    HostLocalizationCall,
    HostLocalizationGene,
    heuristic_method,
)

#: The version of the rules below; it moves with any change to what a block says.
#: 2: the cluster's sentence names the signal peptide LOCALIZER is asked about (one of SignalP 6 or of TargetP 2.0).
RULE_VERSION = "2"
#: The provenance label of the two blocks: they are reconciliation's reading of the rows, a FunSuite rule.
BLOCK_METHOD = heuristic_method("host-localization-block")
#: The feature type and the two feature ids that are not a compartment. **This module owns them**, and the annotator
#: (:mod:`funsuite_bgc_np.bgc_annotate.host_localization`) imports them from here, so that reconciliation reads the rows without
#: importing the annotator (which would make the annotator a dependency of every reconciliation).
HOST_LOCALIZATION_PREDICTION = "host_localization_prediction"
NO_CALL = "none"
NOT_ASSESSED = "not_assessed"
#: The order compartments are listed in, whatever order the rows arrive in.
COMPARTMENT_ORDER: tuple[str, ...] = lz.COMPARTMENTS
#: The sentence that keeps a reader from taking a call here for the fungal cell's localization.
NOT_THE_FUNGAL_CELL = "This is where LOCALIZER predicts the protein would go inside a plant cell, not where it goes in the fungus."
#: The same point where there is no call to qualify (a protein LOCALIZER was not asked about, a cluster with none assessed).
LOCALIZERS_QUESTION = "LOCALIZER's question is where a protein would go inside a plant cell, not in the fungus that secretes it."


def _compartment_rows(rows: Sequence[AnnotationEvidence]) -> list[AnnotationEvidence]:
    return [row for row in rows if row.feature_type == HOST_LOCALIZATION_PREDICTION]


def _qualifier(row: AnnotationEvidence, name: str) -> Any:
    return (row.qualifiers or {}).get(name)


def _call_of(row: AnnotationEvidence) -> HostLocalizationCall:
    """One call, copied from its row. The window is the row's ``q_start`` / ``q_end``, which the annotator already mapped to the full protein."""
    motifs = _qualifier(row, "nls_motifs") or []
    return HostLocalizationCall(
        compartment=str(row.feature_id),
        probability=row.score,
        start=row.q_start,
        end=row.q_end,
        mature_start=_qualifier(row, "mature_start"),
        mature_end=_qualifier(row, "mature_end"),
        motifs=[str(motif) for motif in motifs],
        evidence_id=row.evidence_id,
    )


def _window_words(call: HostLocalizationCall) -> str:
    if call.compartment == lz.NUCLEUS:
        return f"a nuclear localization signal ({', '.join(call.motifs)})"
    where = f"{call.start}-{call.end}" if call.start is not None else "an unrecorded window"
    kind = "chloroplast" if call.compartment == lz.CHLOROPLAST else "mitochondrial"
    return f"a {kind} transit peptide at {where} (probability {call.probability})"


def gene_summary(block_status: str, calls: Sequence[HostLocalizationCall], signal_end: int | None, source: str | None, reason: str | None) -> str:
    """The gene block's own sentence (spec §6.1): what LOCALIZER found, where the sequence was cut, and what it is not."""
    if block_status != "assessed":
        return f"LOCALIZER was not asked about this protein: {reason}. {LOCALIZERS_QUESTION}"
    cut = f"its mature sequence was cut after residue {signal_end}" + (f", the site {source} recorded" if source else "")
    if not calls:
        return f"LOCALIZER found no transit peptide and no nuclear localization signal for this protein in the plant cell ({cut}). {NOT_THE_FUNGAL_CELL}"
    found = "; ".join(_window_words(call) for call in calls)
    return f"In the plant cell LOCALIZER predicts {found} ({cut}). {NOT_THE_FUNGAL_CELL}"


def gene_block(rows: Sequence[AnnotationEvidence]) -> HostLocalizationAnnotation | None:
    """The gene's ``host_localization`` block, or ``None`` when the annotator wrote no row for it.

    ``None`` is "not recorded", never "nothing is targeted": the annotator writes a row for every protein of its scope, so a gene
    with none is a gene of a run in which ``host_localization`` did not run (the host gate, or a failure) or of a report written
    before the card.
    """
    found = _compartment_rows(rows)
    if not found:
        return None
    by_feature = {str(row.feature_id): row for row in found}
    refused = by_feature.get(NOT_ASSESSED)
    signal = None
    for row in found:
        recorded = _qualifier(row, "signal_peptide")
        if isinstance(recorded, Mapping):
            signal = recorded
            break
    signal_end = None if signal is None else signal.get("end")
    source = None if signal is None else signal.get("tool")
    if refused is not None:
        reason = str(_qualifier(refused, "not_assessed_reason") or "the run recorded no reason")
        return HostLocalizationAnnotation(
            status="not_assessed",
            reason=reason,
            signal_peptide_end=signal_end,
            signal_peptide_source=source,
            evidence_ids=[refused.evidence_id],
            summary=gene_summary("not_assessed", (), signal_end, source, reason),
            rule_version=RULE_VERSION,
            method=BLOCK_METHOD,
        )
    calls = [_call_of(by_feature[name]) for name in COMPARTMENT_ORDER if name in by_feature]
    # The contract asks for the ids sorted and each once (`_require_ids`); `calls` keeps the compartment order, which is not that one.
    evidence_ids = sorted({call.evidence_id for call in calls} or {row.evidence_id for row in found})
    return HostLocalizationAnnotation(
        status="assessed",
        compartments=[call.compartment for call in calls],
        calls=calls,
        signal_peptide_end=signal_end,
        signal_peptide_source=source,
        evidence_ids=evidence_ids,
        summary=gene_summary("assessed", calls, signal_end, source, None),
        rule_version=RULE_VERSION,
        method=BLOCK_METHOD,
    )


def bgc_summary_text(assessed: int, not_assessed: int, by_compartment: Mapping[str, int]) -> str:
    """The BGC block's own sentence (spec §6.1)."""
    if not assessed:
        return (
            f"No protein of this cluster was asked about: {not_assessed} gene(s) have no signal peptide SignalP 6 or TargetP 2.0 recorded, or could not be assessed. "
            f"{LOCALIZERS_QUESTION}"
        )
    if not by_compartment:
        return (
            f"LOCALIZER was asked about {assessed} secreted protein(s) of this cluster and called no compartment of the plant cell for any of them. "
            f"{NOT_THE_FUNGAL_CELL}"
        )
    found = ", ".join(f"{count} {compartment}" for compartment, count in sorted(by_compartment.items()))
    return (
        f"Of {assessed} secreted protein(s) of this cluster asked about, LOCALIZER predicts a compartment of the plant cell for some ({found}). "
        f"{NOT_THE_FUNGAL_CELL}"
    )


def bgc_block(blocks: Sequence[tuple[str, HostLocalizationAnnotation | None]]) -> BgcHostLocalization | None:
    """The BGC's ``host_localization`` block from the blocks of its genes (``(locus tag, block)``), or ``None`` when no gene has one.

    ``None`` is "not recorded" (the annotator did not run), never "nothing is targeted"; a cluster whose proteins were all asked
    about and none called keeps a block with an empty ``genes``, which is a result.
    """
    recorded = [(tag, block) for tag, block in blocks if block is not None]
    if not recorded:
        return None
    assessed = sum(1 for _, block in recorded if block.status == "assessed")
    not_assessed = sum(1 for _, block in recorded if block.status != "assessed")
    reasons: dict[str, int] = {}
    genes: list[HostLocalizationGene] = []
    by_compartment: dict[str, int] = {}
    for tag, block in recorded:
        if block.status != "assessed":
            reason = block.reason or "not recorded"
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        if not block.calls:
            continue
        probabilities = {call.compartment: call.probability for call in block.calls}
        genes.append(
            HostLocalizationGene(
                locus_tag=tag,
                compartments=list(block.compartments),
                chloroplast_probability=probabilities.get(lz.CHLOROPLAST),
                mitochondrion_probability=probabilities.get(lz.MITOCHONDRION),
            )
        )
        for compartment in block.compartments:
            by_compartment[compartment] = by_compartment.get(compartment, 0) + 1
    return BgcHostLocalization(
        genes_assessed=assessed,
        genes_not_assessed=not_assessed,
        by_compartment=dict(sorted(by_compartment.items())),
        not_assessed_reasons=dict(sorted(reasons.items())),
        genes=sorted(genes, key=lambda gene: gene.locus_tag),
        summary=bgc_summary_text(assessed, not_assessed, by_compartment),
        rule_version=RULE_VERSION,
        method=BLOCK_METHOD,
    )
