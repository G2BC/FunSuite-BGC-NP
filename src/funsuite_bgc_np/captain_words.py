"""The word for a starfish YR call (T634, board decision 74, the user's decision of 2026-11-01).

On a **Starship sequence** (Gene Prediction's output: the report's ``metadata.input_from_step`` is ``gene_prediction``) a starfish YR call is a **captain**; on a **whole
genome** it stays a **candidate captain**, because one genome delimits no element. This module is the ONE place that decides which word a report is spoken in:
the BGC Annotate class label (``annotation_class_map.yaml`` ``label`` / ``label_step_0``), the reconciliation's role words and the exports' notes ask it, and
the web asks its own mirror of it (``web/src/utils/captainOrientation.ts`` ``captainWords``, kept equal to this by ``captainWords.test.mjs``). Nothing is
inferred from anything else: not the presence of Gene Prediction's report, of ``starship_components`` or of a captain's gene origin.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

#: ``metadata.input_from_step`` of a report whose input was Gene Prediction's annotated GenBank (T552).
STEP_0_INPUT = "gene_prediction"


@dataclass(frozen=True)
class CaptainWords:
    """The two forms of the word, for one input."""

    singular: str
    plural: str

    @property
    def possessive(self) -> str:
        """``the captain's``: for a sentence about the role a captain gives."""
        return f"{self.singular}'s"


CAPTAIN = CaptainWords("captain", "captains")
CANDIDATE_CAPTAIN = CaptainWords("candidate captain", "candidate captains")


def reads_step_zero(metadata: Mapping[str, Any] | None) -> bool:
    """Whether a report's input was Gene Prediction's output (``metadata.input_from_step == "gene_prediction"``): a Starship sequence."""
    return isinstance(metadata, Mapping) and metadata.get("input_from_step") == STEP_0_INPUT


def captain_words(step_0: bool) -> CaptainWords:
    """``captain`` for a Starship sequence (``step_0`` true), ``candidate captain`` for a whole genome."""
    return CAPTAIN if step_0 else CANDIDATE_CAPTAIN
