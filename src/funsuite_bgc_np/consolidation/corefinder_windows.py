"""CoreFinder reads a long Gene Prediction sequence in windows (T637, the user's decision of 2026-11-01).

BGC-Finder scores at most 127 CDS per input (``corefinder.MAX_CDS_PER_INPUT``: 128 positions with the CLS row). With Gene Prediction every protein Gene Prediction kept must be
labelled, so a sequence of more CDS than that is cut into **non-overlapping windows of consecutive CDS in coordinate order** and each window is one CoreFinder
input. The rule (``funsuite-heuristic:corefinder-windows``, version 1): ``n`` CDS, cap ``c`` (``TOOL_DEFAULTS["corefinder"]["window_cds_max"]``) give
``ceil(n / c)`` windows whose sizes are as equal as possible (the first ``n % windows`` windows have one CDS more), so each window has at most ``c`` CDS and each gene
is labelled exactly once, by its window. A sequence of at most ``c`` CDS is **one input, the whole sequence**, as before: nothing here touches it.

This prepares CoreFinder's *input*; it reimplements nothing of the classifier. A gene at a window's edge sees one-sided context (the classifier reads each input as
one sequence of CDS), which is the cost the user accepted by choosing non-overlapping windows over overlapping ones.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..defaults import TOOL_DEFAULTS
from .models import heuristic_method

#: ``rule`` of every windowed sequence in ``metadata.corefinder.sequences`` (``CorefinderSequenceRun.window_rule``).
WINDOW_RULE = heuristic_method("corefinder-windows")

#: Moves with any change to the rule above (how many windows, how big, in which order).
WINDOW_RULE_VERSION = "1"


def window_cds_max() -> int:
    """The most CDS of one CoreFinder input (``TOOL_DEFAULTS["corefinder"]["window_cds_max"]``, the classifier's own cap)."""
    return int(TOOL_DEFAULTS["corefinder"]["window_cds_max"])


def plan_window_sizes(cds_count: int, cap: int | None = None) -> list[int]:
    """The sizes of the windows of a sequence of ``cds_count`` CDS: ``[cds_count]`` when it fits ``cap`` (one input, the whole sequence), else
    ``ceil(cds_count / cap)`` sizes as equal as possible, largest first, summing to ``cds_count``."""
    cap = window_cds_max() if cap is None else cap
    if cap < 1:
        raise ValueError(f"window_cds_max must be at least 1, not {cap}")
    if cds_count <= cap:
        return [cds_count]
    windows = -(-cds_count // cap)
    base, extra = divmod(cds_count, windows)
    return [base + 1 if index < extra else base for index in range(windows)]


def window_file_stem(sequence_stem: str, index: int) -> str:
    """The stem of a window's GenBank: ``<sequence stem>__w<index>`` (``index`` from 1), so CoreFinder's summary names the window as its region."""
    return f"{sequence_stem}__w{index}"


@dataclass(frozen=True)
class SequenceWindow:
    """One window of a sequence: its ``index`` (1-based) among ``count`` windows, the GenBank it was written to (``path``), the ``locus_tags`` of its CDS in coordinate
    order and the span (``start`` to ``end``, 1-based inclusive, in the sequence's own coordinates) from the first CDS's start to the last CDS's end."""

    sequence_id: str
    index: int
    count: int
    path: Path
    locus_tags: tuple[str, ...]
    start: int
    end: int
