"""A Gene Prediction Starship that no BGC Mining tool called is analysed as one BGC spanning the whole sequence (T589).

The user's rule of 2026-10-30: "For Starships that run step 0, even if no BGC can be predicted for the starship, the downstream analysis must
run normally considering the whole sequence as a BGC." Without it a sequence on which antiSMASH, f-BGM and the other tools call nothing gives a
zero-BGC report and BGC Annotate, Chemical Structure, Chemical Classification and Bioactivity & Properties have nothing to read.

The rule (:data:`WHOLE_STARSHIP_RULE_TEXT`) applies only when **all** of these hold:

* the input of BGC Mining is Gene Prediction's annotated GenBank (``metadata.input_from_step`` is ``gene_prediction``, T552): a genome that did not
  come through Gene Prediction with no BGC stays a zero-BGC report, as it always was;
* ``TOOL_DEFAULTS["whole_starship_bgc"]["enabled"]`` is true (the default);
* the consolidation found no BGC from any tool (no prediction that locates a BGC on the sequence);
* the input holds exactly one record (Gene Prediction takes one sequence: ``gene_prediction/input_guard.py``) and a record length is known.

The BGC it makes is the consensus BGC of nothing: no tool prediction, no per-gene detector support, so no core (the core-extent rule needs
detector support), class ``Other``, tier ``no_detector`` (T443 part d: no detector type is recorded for it, so it has no tier; until then ``Low``,
the bottom of the tool-count scale), ``method``
:data:`~funsuite_bgc_np.consolidation.models.WHOLE_STARSHIP_BGC_METHOD` and ``whole_sequence`` (what it is and why). Every gene of Gene Prediction
is in it. It is never a detection: no view and no export says a tool predicted it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..defaults import TOOL_DEFAULTS
from .models import WHOLE_STARSHIP_BGC_METHOD, WholeSequenceBgc, WholeStarshipRuleMetadata

#: Moves with any change to the rule below (its conditions, the class, the tier, the core) and is recorded with every BGC it makes and in the report.
#: Version 2 (T443 part d): the tier is ``no_detector``, not ``Low``.
WHOLE_STARSHIP_RULE_VERSION = "2"

#: ``metadata.input_from_step`` of a BGC Mining report whose input was Gene Prediction's GenBank
#: (``gene_prediction.hand_off.INPUT_FROM_STEP``; a test keeps the two equal: that module imports this package).
STEP_0_INPUT = "gene_prediction"

WHOLE_STARSHIP_RULE_TEXT = (
    "When BGC Mining's input is Gene Prediction's annotated GenBank and no BGC Mining tool calls a BGC on it, the consolidation makes one consensus BGC "
    "that spans the whole sequence with every gene of Gene Prediction, so the steps after BGC Mining run on it. No detector called it: it has no tool "
    "prediction, no detector support and no core, class Other, tier no_detector. It is a unit of analysis, never a detection."
)

#: Why a whole-sequence BGC has no core, appended to the core extent's own reason.
NO_CORE_REASON = (
    "the whole-sequence BGC of a Gene Prediction Starship has no detector support (no BGC Mining tool called it), and the core extent needs "
    "detector support, so no gene is in a core"
)


def whole_sequence_enabled() -> bool:
    return bool(TOOL_DEFAULTS["whole_starship_bgc"]["enabled"])


def from_step_0(input_from_step: Mapping[str, Any] | None) -> bool:
    """Whether the input of BGC Mining was Gene Prediction's output, as ``metadata.input_from_step`` records it."""
    return bool(input_from_step) and input_from_step.get("input_from_step") == STEP_0_INPUT


def rule_record(*, enabled: bool, applied: bool, reason: str) -> WholeStarshipRuleMetadata:
    """``metadata["whole_starship_bgc"]``: the rule and what it did for this report."""
    return WholeStarshipRuleMetadata(
        rule_version=WHOLE_STARSHIP_RULE_VERSION, enabled=enabled, applied=applied, reason=reason, rule=WHOLE_STARSHIP_RULE_TEXT
    )


def whole_sequence_record(
    *, detectors_asked: list[str], start: int, end: int, gene_count: int, fbgm_evidence_only: int = 0
) -> WholeSequenceBgc:
    """The record of the one BGC the rule makes. ``fbgm_evidence_only`` is how many f-BGM calls the T641 rule kept as evidence (``metadata.fbgm_evidence_only``) instead of a BGC."""
    return WholeSequenceBgc(
        method=WHOLE_STARSHIP_BGC_METHOD,
        rule_version=WHOLE_STARSHIP_RULE_VERSION,
        reason=(
            "No BGC Mining tool called a BGC on this sequence from Gene Prediction"
            + (f" (asked: {', '.join(detectors_asked)})" if detectors_asked else "")
            + (
                f"; f-BGM's {fbgm_evidence_only} call(s), which no other detector supports and which name no putative core enzyme, are kept as evidence only "
                "(metadata.fbgm_evidence_only)"
                if fbgm_evidence_only
                else ""
            )
            + ", so the whole sequence is analysed as one BGC (a FunSuite rule, not a detection)."
        ),
        input_from_step=STEP_0_INPUT,
        detectors_asked=list(detectors_asked),
        start=start,
        end=end,
        gene_count=gene_count,
    )
