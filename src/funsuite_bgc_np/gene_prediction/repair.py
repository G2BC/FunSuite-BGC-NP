"""Repaired projections: a protein alignment's CDS extended in frame to a start codon and a stop codon (T570, board decisions 65 and 67, ``docs/gene_prediction.md`` §5a).

A miniprot alignment of a family reference protein covers the part of the protein that aligns. Its CDS often starts after the real ``ATG`` (the protein's first residues
did not align) or ends before the real stop (the C-terminus did not align), so the model fails the intact-model gate's rules 2 and 3 although the family domain is whole
(T568: 52 to 85 % of the family references' alignments pass once they are extended). :func:`extend_orf` is the **pure** repair: no tool runs, nothing is read but the
sequence and the CDS.

* **3' end.** When the last codon of the CDS (in transcript order) is not a stop codon, the CDS is extended downstream, codon by codon in the same frame, up to and including the
  first stop codon; no stop within ``max_extension_nt`` gives no repair.
* **5' end.** When the first codon is not a start codon, the CDS is extended upstream in frame: every start codon met before the first in-frame stop codon (the stop is not
  included) is a candidate and **the most upstream one** is taken; none within ``max_extension_nt`` (or before the stop) gives no repair.
* **The sequence ends.** An extension that reaches the end of the sequence before a stop (3') or before a start or a stop (5') goes on to the last whole codon and stays
  **partial** (T544 D2): the gate then judges it as it judges any model cut by the end of the sequence.
* The extension never crosses an in-frame stop codon at the 5' end, never adds an intron and never changes the codons the alignment holds. A CDS whose length is not a
  multiple of three, or whose first part does not start in phase 0, is not extended.

Provenance: ``method: funsuite-heuristic:orf-extension`` (the alignment itself is ``upstream:miniprot@<version>``). Coordinates are 1-based inclusive on the input sequence;
Biopython's 0-based half-open ones appear only in the slicing of the sequence below.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from Bio.Seq import Seq

from ..consolidation.models import heuristic_method
from .candidates import CandidateSegment

ORF_EXTENSION_METHOD = heuristic_method("orf-extension")

#: How an end of the CDS ended up: ``kept`` (it already was a start / stop codon), ``extended`` (a start / stop codon was found by the extension), ``sequence_end`` (the extension
#: reached the end of the sequence first: the model stays partial) or ``not_found`` (no start / stop codon within the cap or before an in-frame stop: no repair).
KEPT, EXTENDED, SEQUENCE_END, NOT_FOUND = "kept", "extended", "sequence_end", "not_found"


@dataclass(frozen=True)
class Extension:
    """The repaired CDS: its parts (ascending, phases as the alignment gave them), how each end ended and how many bases were added at each end."""

    segments: tuple[CandidateSegment, ...]
    five_prime: str
    three_prime: str
    upstream_nt: int
    downstream_nt: int

    @property
    def changed(self) -> bool:
        return bool(self.upstream_nt or self.downstream_nt)


def _codon(sequence: str, first: int, strand: int) -> str | None:
    """The codon whose bases are ``first``..``first + 2`` (1-based, ascending) read on ``strand``; ``None`` when it does not lie wholly inside the sequence."""
    if first < 1 or first + 2 > len(sequence):
        return None
    text = sequence[first - 1 : first + 2]
    return text if strand == 1 else str(Seq(text).reverse_complement())


def extend_orf(
    segments: Sequence[CandidateSegment],
    strand: int,
    sequence: str,
    *,
    start_codons: frozenset[str],
    stop_codons: frozenset[str],
    max_extension_nt: int,
) -> Extension | None:
    """The CDS ``segments`` (ascending) on ``strand`` of ``sequence`` (upper case) extended at both ends as the module docstring says; ``None`` when it cannot be repaired.

    A CDS that is already complete is returned unchanged (``kept`` at both ends)."""
    if strand not in (1, -1) or not segments:
        return None
    parts = sorted(segments, key=lambda part: part.start)
    transcript = parts if strand == 1 else parts[::-1]
    if (transcript[0].phase or 0) != 0:
        return None
    lengths = [part.end - part.start + 1 for part in parts]
    if sum(lengths) % 3:
        return None
    sequence = sequence.upper()
    cds = "".join(sequence[part.start - 1 : part.end] for part in transcript) if strand == 1 else "".join(
        str(Seq(sequence[part.start - 1 : part.end]).reverse_complement()) for part in transcript
    )
    if len(cds) < 3:
        return None
    cap = max(0, max_extension_nt) // 3 * 3

    # the 3' end
    down = 0
    three = KEPT
    if cds[-3:] not in stop_codons:
        three = NOT_FOUND
        step = 0
        while step < cap:
            if strand == 1:
                first = parts[-1].end + 1 + step
            else:
                first = parts[0].start - 3 - step
            codon = _codon(sequence, first, strand)
            if codon is None:
                three, down = SEQUENCE_END, step
                break
            step += 3
            if codon in stop_codons:
                three, down = EXTENDED, step
                break
        else:
            three = NOT_FOUND
    if three == NOT_FOUND:
        return None

    # the 5' end
    up = 0
    five = KEPT
    if cds[:3] not in start_codons:
        five = NOT_FOUND
        best = None
        step = 0
        reached_end = False
        while step < cap:
            if strand == 1:
                first = parts[0].start - 3 - step
            else:
                first = parts[-1].end + 1 + step
            codon = _codon(sequence, first, strand)
            if codon is None:
                reached_end = True
                break
            step += 3
            if codon in stop_codons:
                break
            if codon in start_codons:
                best = step
        if best is not None:
            five, up = EXTENDED, best
        elif reached_end:
            five, up = SEQUENCE_END, step
    if five == NOT_FOUND:
        return None

    extended = [(part.start, part.end, part.phase) for part in parts]
    if strand == 1:
        first_index, last_index = 0, len(extended) - 1
        extended[first_index] = (extended[first_index][0] - up, extended[first_index][1], extended[first_index][2])
        extended[last_index] = (extended[last_index][0], extended[last_index][1] + down, extended[last_index][2])
    else:
        first_index, last_index = len(extended) - 1, 0
        extended[first_index] = (extended[first_index][0], extended[first_index][1] + up, extended[first_index][2])
        extended[last_index] = (extended[last_index][0] - down, extended[last_index][1], extended[last_index][2])
    return Extension(
        segments=tuple(CandidateSegment(start, end, phase) for start, end, phase in extended),
        five_prime=five,
        three_prime=three,
        upstream_nt=up,
        downstream_nt=down,
    )


__all__ = ["EXTENDED", "KEPT", "NOT_FOUND", "ORF_EXTENSION_METHOD", "SEQUENCE_END", "Extension", "extend_orf"]
