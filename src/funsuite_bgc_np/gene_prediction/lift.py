"""Placement and lift of host-genome gene models onto the input sequence (T564, ``docs/gene_prediction.md`` §5a). Pure: it reads text and numbers and
starts no tool, reads no file and touches no network.

The input (the Starship) is the **query** and the host sequence (a contig, or a window of one) the **target** of minimap2
(:mod:`~funsuite_bgc_np.gene_prediction.minimap2`: ``-x asm5 -c --eqx --cs -N 50 --secondary=yes``, the parameters of truth set v3). This module

* reads the PAF (:func:`parse_paf`) and chooses the **placement** (:func:`choose_placements`): the alignments of one target sequence and strand,
  taken in the order of their identical bases and kept only where they cover query bases no better alignment has covered, are one chain. The
  **full-length identity** of a chain is *the number of query bases that are identical to the host at an aligned position, divided by the length
  of the whole input*: a partial alignment, an insertion or a substitution lowers it, a base the input lacks (a deletion) does not. A placement is
  accepted at ``TOOL_DEFAULTS["gene_prediction"]["host_models"]["min_identity"]`` (0.99, truth v3);
* moves a host CDS to the input's coordinates **base by base through the alignment** (:func:`lift_cds`), which is a move by offset inside every
  gap-free stretch. A CDS base that lies beyond the placed span (the element's end cuts the gene) clips the model (``clipped_5`` / ``clipped_3``,
  the end named in the transcript's orientation); a CDS base the alignment has no counterpart for (a deletion, or a gap between the chain's
  alignments) or an insertion between two CDS bases flags ``lift_indel_affected``; a substitution inside the CDS flags ``lift_seq_mismatch``. The
  phase of the first retained base is recomputed from the CDS bases lost at the 5' end: ``(phase - lost) mod 3``.

Coordinates are 1-based inclusive on the host sequence and on the input, strands ``1`` / ``-1``; PAF's 0-based half-open coordinates are converted
here and nowhere else.
"""

from __future__ import annotations

import re
from array import array
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

#: The minimap2 command's parameters (truth set v3, 2026-10-26), recorded in the report.
MINIMAP2_PARAMETERS: tuple[str, ...] = ("-x", "asm5", "-c", "--eqx", "--cs", "-N", "50", "--secondary=yes")

_CIGAR = re.compile(r"(\d+)([=XIDMSHN])")

#: Column kinds of an :class:`AlignmentMap` (one value per target base of the placed span).
UNALIGNED, EQUAL, MISMATCH, DELETED = 0, 1, 2, 3


class PafError(ValueError):
    """The PAF text is not what the placement needs (no CIGAR, a CIGAR that does not say mismatches, a field that is not a number)."""


@dataclass(frozen=True)
class PafRecord:
    """One alignment line of minimap2's PAF: coordinates as PAF writes them (0-based, half-open), the strand of the query on the target, the CIGAR
    (``--eqx``: ``=``, ``X``, ``I``, ``D``) and the counts read from it. ``equal`` counts the ``=`` columns, ``mismatches`` the ``X`` columns,
    ``inserted`` the query bases in ``I`` and ``deleted`` the target bases in ``D``; ``primary`` is minimap2's ``tp:A:P``."""

    query: str
    query_length: int
    query_start: int
    query_end: int
    strand: int
    target: str
    target_length: int
    target_start: int
    target_end: int
    cigar: str
    equal: int
    mismatches: int
    inserted: int
    deleted: int
    primary: bool = True


def cigar_counts(cigar: str) -> tuple[int, int, int, int, int, int]:
    """``(equal, mismatches, inserted, deleted, query_consumed, target_consumed)`` of an ``--eqx`` CIGAR; ``M`` (which cannot tell a mismatch) or an
    unknown operation is a :class:`PafError`."""
    equal = mismatches = inserted = deleted = 0
    text_length = 0
    for count_text, operation in _CIGAR.findall(cigar):
        count = int(count_text)
        text_length += len(count_text) + 1
        if operation == "=":
            equal += count
        elif operation == "X":
            mismatches += count
        elif operation == "I":
            inserted += count
        elif operation == "D":
            deleted += count
        else:
            raise PafError(f"the CIGAR has an operation {operation!r} the placement does not read (minimap2 is run with --eqx: = X I D)")
    if text_length != len(cigar):
        raise PafError(f"the CIGAR {cigar[:60]!r} is not made of <count><operation> pairs")
    return equal, mismatches, inserted, deleted, equal + mismatches + inserted, equal + mismatches + deleted


def parse_paf(text: str) -> list[PafRecord]:
    """The alignments of a PAF, in file order. A line needs the 12 PAF columns and the ``cg:Z:`` CIGAR tag (``-c``); the ``tp:A:`` tag says
    whether the alignment is primary (``P``) or secondary (``S``) and defaults to primary."""
    records: list[PafRecord] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        columns = line.split("\t")
        if len(columns) < 12:
            raise PafError(f"PAF line {number} has {len(columns)} columns, not at least 12")
        tags = {column[:2]: column[5:] for column in columns[12:] if len(column) > 5 and column[2] == ":"}
        cigar = tags.get("cg")
        if cigar is None:
            raise PafError(f"PAF line {number} has no cg:Z: tag (minimap2 needs -c)")
        try:
            query_length, query_start, query_end = int(columns[1]), int(columns[2]), int(columns[3])
            target_length, target_start, target_end = int(columns[6]), int(columns[7]), int(columns[8])
        except ValueError as exc:
            raise PafError(f"PAF line {number}: a coordinate is not an integer ({exc})") from exc
        if columns[4] not in ("+", "-"):
            raise PafError(f"PAF line {number}: the strand is {columns[4]!r}, not + or -")
        equal, mismatches, inserted, deleted, query_span, target_span = cigar_counts(cigar)
        if query_span != query_end - query_start or target_span != target_end - target_start:
            raise PafError(
                f"PAF line {number}: the CIGAR spans {query_span} query and {target_span} target bases, the coordinates "
                f"{query_end - query_start} and {target_end - target_start}"
            )
        records.append(
            PafRecord(
                query=columns[0],
                query_length=query_length,
                query_start=query_start,
                query_end=query_end,
                strand=1 if columns[4] == "+" else -1,
                target=columns[5],
                target_length=target_length,
                target_start=target_start,
                target_end=target_end,
                cigar=cigar,
                equal=equal,
                mismatches=mismatches,
                inserted=inserted,
                deleted=deleted,
                primary=tags.get("tp", "P") == "P",
            )
        )
    return records


def _columns(record: PafRecord) -> Iterator[tuple[str, int, int]]:
    """The alignment column by column in target-forward order: ``(operation, target, query)`` with 0-based positions. ``=`` and ``X`` give both;
    ``D`` gives the target base and ``-1``; ``I`` gives the target base it follows (``-1`` at the very start) and the query base. On a ``-``
    alignment the query positions run backwards from ``query_end - 1``."""
    target = record.target_start
    consumed = 0

    def query_at(offset: int) -> int:
        return record.query_start + offset if record.strand == 1 else record.query_end - 1 - offset

    for count_text, operation in _CIGAR.findall(record.cigar):
        count = int(count_text)
        if operation in "=X":
            for i in range(count):
                yield operation, target + i, query_at(consumed + i)
            target += count
            consumed += count
        elif operation == "D":
            for i in range(count):
                yield "D", target + i, -1
            target += count
        else:  # I
            for i in range(count):
                yield "I", target - 1, query_at(consumed + i)
            consumed += count


# ---------------------------------------------------------------------------------------------
# The placement
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Placement:
    """A chain of alignments of the input on one target sequence and strand: where it lies and how well.

    ``equal`` counts the distinct query bases that are identical to the host at an aligned position, ``query_covered`` those aligned at all;
    ``identity`` is the full-length identity (module docstring). ``target_start`` / ``target_end`` are the 0-based half-open span the chain covers
    on the target. ``mismatches``, ``inserted`` and ``deleted`` sum the chosen alignments' columns."""

    target: str
    target_length: int
    strand: int
    query_length: int
    records: tuple[PafRecord, ...]
    equal: int
    mismatches: int
    inserted: int
    deleted: int
    query_covered: int
    target_start: int
    target_end: int

    @property
    def identity(self) -> float:
        return self.equal / self.query_length if self.query_length else 0.0

    @property
    def start(self) -> int:
        """The first base of the span on the target, 1-based."""
        return self.target_start + 1

    @property
    def end(self) -> int:
        """The last base of the span on the target, 1-based inclusive."""
        return self.target_end


def _chain(records: Sequence[PafRecord], query_length: int) -> Placement | None:
    """The alignments of one (target, strand) group taken best first, each only where it covers query bases no better alignment already covers."""
    ordered = sorted(records, key=lambda r: (-r.equal, r.target_start, r.query_start))
    covered = bytearray(query_length)  # 1: a query base an accepted alignment aligns
    identical = bytearray(query_length)  # 1: ... and identically
    chosen: list[PafRecord] = []
    for record in ordered:
        span = record.query_end - record.query_start
        if span <= 0:
            continue
        if sum(covered[record.query_start : record.query_end]) * 2 > span:
            continue  # more than half of it is placed by a better alignment: a secondary copy, not a continuation
        chosen.append(record)
        for operation, _, query in _columns(record):
            if operation in "=X" and not covered[query]:
                covered[query] = 1
                identical[query] = 1 if operation == "=" else 0
    if not chosen:
        return None
    chosen.sort(key=lambda r: (r.target_start, r.query_start))
    first = chosen[0]
    return Placement(
        target=first.target,
        target_length=first.target_length,
        strand=first.strand,
        query_length=query_length,
        records=tuple(chosen),
        equal=sum(identical),
        mismatches=sum(r.mismatches for r in chosen),
        inserted=sum(r.inserted for r in chosen),
        deleted=sum(r.deleted for r in chosen),
        query_covered=sum(covered),
        target_start=min(r.target_start for r in chosen),
        target_end=max(r.target_end for r in chosen),
    )


def choose_placements(records: Sequence[PafRecord], query_length: int) -> list[Placement]:
    """Every placement of the input in ``records``, best first: highest full-length identity, then the most identical bases, then the target's
    name and start (so the order is the same on every run). One chain per target sequence and strand."""
    groups: dict[tuple[str, int], list[PafRecord]] = {}
    for record in records:
        groups.setdefault((record.target, record.strand), []).append(record)
    placements = [chain for _, group in sorted(groups.items()) if (chain := _chain(group, query_length)) is not None]
    placements.sort(key=lambda p: (-p.identity, -p.equal, p.target, p.target_start, p.strand))
    return placements


# ---------------------------------------------------------------------------------------------
# The base-by-base map
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AlignmentMap:
    """The target bases of a placement's span (0-based ``first`` .. ``end - 1``) and what the chain says about each: the query base (0-based,
    ``-1``: none), the kind (:data:`UNALIGNED`, :data:`EQUAL`, :data:`MISMATCH`, :data:`DELETED`) and whether query bases were inserted between this
    target base and the next. ``strand`` is the query's strand on the target."""

    first: int
    query: array
    kind: bytearray
    inserted_after: bytearray
    strand: int

    @property
    def end(self) -> int:
        """One past the last target base of the span (0-based)."""
        return self.first + len(self.kind)


def alignment_map(placement: Placement) -> AlignmentMap:
    """The map of ``placement``. Alignments of the chain that overlap on the target keep their best-first order (the first to claim a base keeps
    it); a target base inside the span that no alignment covers stays :data:`UNALIGNED` (a gap between two alignments of the chain)."""
    span = placement.target_end - placement.target_start
    first = placement.target_start
    query = array("i", [-1]) * span
    kind = bytearray(span)
    inserted_after = bytearray(span)
    for record in sorted(placement.records, key=lambda r: (-r.equal, r.target_start)):
        for operation, target, q in _columns(record):
            index = target - first
            if operation in "=X":
                if kind[index] in (EQUAL, MISMATCH):
                    continue
                query[index] = q
                kind[index] = EQUAL if operation == "=" else MISMATCH
            elif operation == "D":
                if kind[index] == UNALIGNED:
                    kind[index] = DELETED
            elif index >= 0:  # I: query bases between this target base and the next
                inserted_after[index] = 1
    return AlignmentMap(first=first, query=query, kind=kind, inserted_after=inserted_after, strand=placement.strand)


# ---------------------------------------------------------------------------------------------
# The lift
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LiftedCds:
    """A host CDS moved to the input: the segments in ascending input coordinates (1-based inclusive), the strand on the input, the phase of the
    first base in transcript order after the lift (``first_phase``, 0-2) and what the move found.

    ``clipped_5`` / ``clipped_3``: the placed span ends inside the CDS, so CDS bases of that end (in the transcript's orientation) are not in the
    input. ``lift_indel_affected``: a deletion, a gap between the chain's alignments or an insertion lies inside the CDS. ``lift_seq_mismatch``: a
    substitution lies inside the CDS. ``lost_5`` / ``lost_3`` count the CDS bases with no counterpart at the 5' / 3' end of the transcript,
    ``deleted`` all CDS bases that are deleted (not clipped), ``inserted`` the insertions between CDS bases and ``mismatches`` the substitutions.
    ``flags`` names the first three in the words of the report (``clipped_end``, ``lift_indel_affected``, ``lift_seq_mismatch``)."""

    segments: tuple[tuple[int, int], ...]
    strand: int
    first_phase: int
    clipped_5: bool
    clipped_3: bool
    lift_indel_affected: bool
    lift_seq_mismatch: bool
    lost_5: int
    lost_3: int
    deleted: int
    inserted: int
    mismatches: int
    flags: tuple[str, ...]


def lift_cds(
    segments: Sequence[tuple[int, int]],
    strand: int,
    first_phase: int,
    amap: AlignmentMap,
) -> LiftedCds | None:
    """Move a host CDS to the input through ``amap``.

    ``segments`` are the CDS parts in ascending coordinates of the aligned host sequence (1-based inclusive), ``strand`` the host strand and
    ``first_phase`` the GFF3 phase of the first base in transcript order (0 for a complete 5' end, ``codon_start - 1`` otherwise). Returns ``None``
    when no CDS base has a counterpart on the input (the model lies outside the placement)."""
    ascending = sorted(segments)
    bases: list[tuple[int, int, bool]] = []  # per CDS base in ascending order: (query base or -1, kind, beyond the placed span)
    slices: list[tuple[int, int]] = []
    inserted = 0
    for start, end in ascending:
        begin = len(bases)
        for host in range(start - 1, end):
            if host < amap.first or host >= amap.end:
                bases.append((-1, UNALIGNED, True))
                continue
            index = host - amap.first
            bases.append((amap.query[index], amap.kind[index], False))
            if host < end - 1 and amap.inserted_after[index]:
                inserted += 1
        slices.append((begin, len(bases)))
    transcript = bases if strand == 1 else bases[::-1]
    retained = [i for i, base in enumerate(transcript) if base[0] >= 0]
    if not retained:
        return None
    lost_5, lost_3 = retained[0], len(transcript) - 1 - retained[-1]
    clipped_5 = any(base[2] for base in transcript[:lost_5])
    clipped_3 = any(base[2] for base in transcript[len(transcript) - lost_3 :])
    deleted = sum(1 for base in bases if base[0] < 0 and not base[2])
    mismatches = sum(1 for base in bases if base[0] >= 0 and base[1] == MISMATCH)
    lifted: list[tuple[int, int]] = []
    for begin, finish in slices:
        positions = [base[0] for base in bases[begin:finish] if base[0] >= 0]
        if positions:
            lifted.append((min(positions) + 1, max(positions) + 1))
    indel = deleted > 0 or inserted > 0
    flags = [name for name, on in (("clipped_end", clipped_5 or clipped_3), ("lift_indel_affected", indel), ("lift_seq_mismatch", mismatches > 0)) if on]
    return LiftedCds(
        segments=tuple(sorted(lifted)),
        strand=strand * amap.strand,
        first_phase=(first_phase - lost_5) % 3,
        clipped_5=clipped_5,
        clipped_3=clipped_3,
        lift_indel_affected=indel,
        lift_seq_mismatch=mismatches > 0,
        lost_5=lost_5,
        lost_3=lost_3,
        deleted=deleted,
        inserted=inserted,
        mismatches=mismatches,
        flags=tuple(flags),
    )
