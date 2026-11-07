"""Gene Prediction's intact-model gate: which of the candidates a predictor proposed are kept as genes (T551, ``docs/gene_prediction.md`` §5).

Pure: :func:`apply_gate` reads candidates (:class:`~funsuite_bgc_np.gene_prediction.candidates.GeneCandidate`), the one guarded sequence and the
:class:`GateParameters` (``TOOL_DEFAULTS["gene_prediction"]["gate"]``), and returns what it keeps and what it rejects with the rule and the value
that rejected each one. It starts no tool, reads no file and writes none. The user's scope (board decision 65; T544 approved as recommended on
2026-10-29): **only intact protein-coding models are written**; pseudogenes and degraded models with an internal stop or a frameshift are left for
a later module and never become a feature.

The rules, in the order a candidate is judged (every rule that fails is recorded; the first is the rejection's ``rule``):

1. ``phase_mismatch``: the GFF3 phase a tool wrote for a CDS part must be the phase its lengths imply (a frameshift at an intron otherwise);
2. ``no_start_codon``: a complete 5' end begins with a start codon (D5: ATG), and starts in the frame (phase 0);
3. ``internal_stop``: no stop codon of the genetic code (D: table 1) before the last codon;
4. ``no_stop_codon`` / ``frame_not_multiple_of_3``: a complete 3' end is a stop codon in the frame, and the CDS length after ``codon_start`` is a
   multiple of three;
5. ``boundary_partial``: only when ``keep_boundary_partial`` is false, a model cut by the sequence's end is rejected;
6. ``intron_too_short``: every CDS intron is at least ``min_intron_nt`` long (D3: 20 nt);
7. ``splice_site_class``: every CDS intron is GT-AG, GC-AG or AT-AC, read from the sequence in the transcript's orientation (D4);
8. ``translation_failed``: the protein cannot be derived the way every later step derives it
   (:func:`~funsuite_bgc_np.consolidation.genome_io.derive_cds_translation`: ``codon_start``, ``transl_table``, ``Seq.translate``).

Then, among the candidates that are intact:

9. ``non_representative_transcript``: one representative transcript per gene (D1), the predictor's own first rank among the intact ones;
10. ``same_strand_overlap``: no two kept models share a coding base on the same strand; the longer CDS is kept.

**A model is partial only where its ORF runs off the end of the sequence (D2).** A model whose 5' end is cut (no start codon, or a CDS that
starts inside a codon) is partial when the sequence has no room for the missing bases (``partial_5``); a model with no stop codon is partial
when the sequence has no room for the stop codon or the rest of the last codon (``partial_3``). Anywhere else the same shape is a rejection.
A kept partial model is flagged ``boundary_partial``; the GenBank and GFF3 writers mark it (``<`` / ``>``, ``partial``, ``start_range`` /
``end_range``).

**Ambiguity codes (D8)** are allowed: a codon with a base other than A, C, G or T translates as Biopython's standard table says (``X``, or the
one residue every resolution gives, or ``B``/``Z``/``J`` for the two-residue ambiguities) and the model is flagged ``ambiguous_residues``.

**Lesions (D6, D7).** Protein alignments that signal a lesion (a frameshift or a stop in the reference's frame) come from T558, as the *called*
lesions only (two organisms and, since T580, half of the covering alignments); the gate takes them as :class:`LesionAlignment` objects. A kept
model is kept and flagged ``possible_truncation_at_lesion`` (no model is dropped and no feature is added) in three cases, :data:`LESION_CASES`
(:func:`lesion_cases`):

* ``lesion_beyond_cds`` (D6 as T544 worded it, T551): a consensus of lesion-flagged alignments on the model's strand spans the model, and a
  called lesion that lies outside the model's CDS span but inside the consensus: the model stops short of the lesion;
* ``ends_at_called_stop`` (T581, the user's decision of 2026-10-30, option B): the model's terminal stop codon is the site of a called in-frame
  stop (the three coding bases the model ends with, or the two ends of the codon an intron splits, are exactly the site): a predictor ends the gene at
  the stop codon a lesion created, so the references continue past the model; the consensus need not span the model;
* ``frameshift_in_cds`` (T581): a called frameshift lies inside a coding segment of the model (it shares a base with one; a frameshift in an intron
  of the model is not inside its CDS): a predictor followed the shifted frame to the first downstream stop.

A fourth case is a flag of its own, ``lesion_in_intron`` (T628, board decision 72, D3): a *called* frameshift or in-frame stop lies wholly inside one of the model's own
introns (the predictor spliced around the lesion; the model's CDS never reads it). It is set whatever the consensus, on every kept gene, and drops nothing
(:func:`lesion_placements` places every called site on a model: in a coding segment, in an intron, at the terminal stop codon).

A lesion consensus on which no kept model lies is a *deferred lesion locus* (:class:`~funsuite_bgc_np.consolidation.models.LesionLocus`): listed
in the report, "uncalled", and never written as a feature. A locus a kept model lies on is not listed whatever the flag, so the lesion is told once,
on the model.

Coordinates are 1-based inclusive and the strand is ``1`` / ``-1``; every conversion to a Biopython location or slice is in
``consolidation.genome_io`` (:func:`~funsuite_bgc_np.consolidation.genome_io.segments_location`, ``interval_sequence``, ``segments_sequence``).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from Bio.Data import CodonTable
from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature

from ..annotation_contract import sequence_key
from ..consolidation.genome_io import derive_cds_translation, interval_sequence, segments_location, segments_sequence
from ..consolidation.models import LesionLocus, RejectedModel, heuristic_method
from ..defaults import TOOL_DEFAULTS
from .candidates import GeneCandidate

#: The ``method`` of everything the gate decides (a FunSuite rule, not an upstream value).
GATE_METHOD = heuristic_method("gene-prediction-intact-gate")

RULE_PHASE = "phase_mismatch"
RULE_NO_START = "no_start_codon"
RULE_INTERNAL_STOP = "internal_stop"
RULE_NO_STOP = "no_stop_codon"
RULE_FRAME = "frame_not_multiple_of_3"
RULE_BOUNDARY_PARTIAL = "boundary_partial"
RULE_INTRON_SHORT = "intron_too_short"
RULE_SPLICE = "splice_site_class"
RULE_TRANSLATION = "translation_failed"
RULE_NON_REPRESENTATIVE = "non_representative_transcript"
RULE_OVERLAP = "same_strand_overlap"

#: Every rule id the gate can reject for, in the order they are judged (the documentation and the tests list them from here).
GATE_RULES: tuple[str, ...] = (
    RULE_PHASE,
    RULE_NO_START,
    RULE_INTERNAL_STOP,
    RULE_NO_STOP,
    RULE_FRAME,
    RULE_BOUNDARY_PARTIAL,
    RULE_INTRON_SHORT,
    RULE_SPLICE,
    RULE_TRANSLATION,
    RULE_NON_REPRESENTATIVE,
    RULE_OVERLAP,
)

#: The flags a kept model can carry (``consolidation.models.GENE_PREDICTION_GENE_FLAGS``).
FLAG_AMBIGUOUS = "ambiguous_residues"
FLAG_BOUNDARY_PARTIAL = "boundary_partial"
FLAG_LESION = "possible_truncation_at_lesion"
FLAG_LESION_IN_INTRON = "lesion_in_intron"

#: The words of a lesion site, ``LesionSite.signal`` and ``LesionLocus.signals`` (T558's miniprot writes them).
SIGNAL_FRAMESHIFT = "frameshift"
SIGNAL_STOP = "internal_stop"

#: Why a kept model is flagged :data:`FLAG_LESION` (:func:`lesion_cases`): D6 as T544 worded it, and the two cases T581 added.
CASE_BEYOND_CDS = "lesion_beyond_cds"
CASE_ENDS_AT_STOP = "ends_at_called_stop"
CASE_FRAMESHIFT_IN_CDS = "frameshift_in_cds"
LESION_CASES: tuple[str, ...] = (CASE_BEYOND_CDS, CASE_ENDS_AT_STOP, CASE_FRAMESHIFT_IN_CDS)

_ACGT = frozenset("ACGT")


@dataclass(frozen=True)
class GateParameters:
    """The gate's numbers and switches, ``TOOL_DEFAULTS["gene_prediction"]["gate"]`` (a constant of the code: no option sets them)."""

    transl_table: int
    start_codons: frozenset[str]
    min_intron_nt: int
    splice_classes: frozenset[str]
    keep_boundary_partial: bool
    allow_ambiguity_codes: bool
    transcripts_per_gene: int

    @classmethod
    def from_defaults(cls) -> GateParameters:
        gate = TOOL_DEFAULTS["gene_prediction"]["gate"]
        return cls(
            transl_table=int(gate["transl_table"]),
            start_codons=frozenset(gate["start_codons"]),
            min_intron_nt=int(gate["min_intron_nt"]),
            splice_classes=frozenset(gate["splice_classes"]),
            keep_boundary_partial=bool(gate["keep_boundary_partial"]),
            allow_ambiguity_codes=bool(gate["allow_ambiguity_codes"]),
            transcripts_per_gene=int(gate["transcripts_per_gene"]),
        )

    def stop_codons(self) -> frozenset[str]:
        """The stop codons of the genetic code ``transl_table`` (DNA letters), from Biopython's table."""
        return frozenset(CodonTable.unambiguous_dna_by_id[self.transl_table].stop_codons)

    def as_record(self) -> dict[str, Any]:
        """The parameters as the report's ``metadata`` records them."""
        return {
            "transl_table": self.transl_table,
            "start_codons": sorted(self.start_codons),
            "stop_codons": sorted(self.stop_codons()),
            "min_intron_nt": self.min_intron_nt,
            "splice_classes": sorted(self.splice_classes),
            "keep_boundary_partial": self.keep_boundary_partial,
            "allow_ambiguity_codes": self.allow_ambiguity_codes,
            "transcripts_per_gene": self.transcripts_per_gene,
        }


@dataclass(frozen=True)
class Violation:
    """One rule a candidate breaks: the rule id, the value measured (the text of the report's ``value``) and the sentence."""

    rule: str
    value: str
    reason: str


@dataclass(frozen=True)
class CandidateVerdict:
    """What the gate found on one candidate before any choice between candidates: its violations (none = intact) and, for an intact one, its
    protein (no terminal stop), ``codon_start``, the partial ends (5' and 3' of the transcript) and whether a codon holds an ambiguity code."""

    candidate: GeneCandidate
    violations: tuple[Violation, ...]
    protein: str | None = None
    codon_start: int = 1
    partial_5: bool = False
    partial_3: bool = False
    ambiguous: bool = False

    @property
    def intact(self) -> bool:
        return not self.violations


@dataclass(frozen=True)
class GateModel:
    """An intact model the gate keeps: the candidate, its protein and sequence key, ``codon_start``, the partial ends and the flags.

    ``rank`` is the candidate's place among the transcripts of its gene in the predictor's own order (0 = the predictor's first rank).
    """

    candidate: GeneCandidate
    protein: str
    protein_key: str
    codon_start: int
    partial_5: bool
    partial_3: bool
    flags: tuple[str, ...]
    rank: int

    @property
    def start(self) -> int:
        return self.candidate.start

    @property
    def end(self) -> int:
        return self.candidate.end

    @property
    def strand(self) -> int:
        return self.candidate.strand

    @property
    def segments(self) -> tuple[tuple[int, int], ...]:
        return tuple((part.start, part.end) for part in self.candidate.segments)


@dataclass(frozen=True)
class LesionSite:
    """One position a protein alignment flagged: 1-based inclusive ``start``-``end`` on the sequence and the ``signal`` (``frameshift`` or ``internal_stop``, the words of ``LesionLocus.signals``).

    ``call`` is the id of the lesion call the site belongs to (``LC027``, T628: miniprot's numbering, the ``call`` column of ``evidence/miniprot_lesions.tsv``); ``None`` when the caller does not know it."""

    start: int
    end: int
    signal: str
    call: str | None = None


@dataclass(frozen=True)
class LesionAlignment:
    """A protein alignment that signals a lesion (T558's miniprot, D6, D7): the aligner, its span on the sequence, its strand and the sites it flagged."""

    tool: str
    start: int
    end: int
    strand: int
    lesions: tuple[LesionSite, ...]


@dataclass(frozen=True)
class GateResult:
    """The gate's answer: the kept models (ascending by start), the rejections, the deferred lesion loci and the counts the report records."""

    kept: tuple[GateModel, ...]
    rejected: tuple[RejectedModel, ...]
    deferred_lesion_loci: tuple[LesionLocus, ...] = ()
    candidates: int = 0
    genes: int = 0
    representative_not_first_rank: int = 0
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def rejected_by_rule(self) -> dict[str, int]:
        """How many candidates each rule rejected (by the rejection's own rule), in the order of :data:`GATE_RULES`."""
        counts = Counter(item.rule for item in self.rejected)
        return {rule: counts[rule] for rule in GATE_RULES if counts[rule]}

    def as_record(self) -> dict[str, Any]:
        """The counts as the report's ``metadata`` records them."""
        return {
            "method": GATE_METHOD,
            "parameters": dict(self.parameters),
            "candidates": self.candidates,
            "genes_proposed": self.genes,
            "kept": len(self.kept),
            "rejected": len(self.rejected),
            "rejected_by_rule": self.rejected_by_rule(),
            "representative_not_first_rank": self.representative_not_first_rank,
            "boundary_partial": sum(1 for model in self.kept if model.partial_5 or model.partial_3),
            "ambiguous_residues": sum(1 for model in self.kept if FLAG_AMBIGUOUS in model.flags),
            "possible_truncation_at_lesion": sum(1 for model in self.kept if FLAG_LESION in model.flags),
            "lesion_in_intron": sum(1 for model in self.kept if FLAG_LESION_IN_INTRON in model.flags),
            "deferred_lesion_loci": len(self.deferred_lesion_loci),
        }


# ---------------------------------------------------------------------------------------------
# One candidate
# ---------------------------------------------------------------------------------------------


def _merge_touching(segments: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """The ascending segments with those that touch (no base between them) joined: two parts with nothing between them are one stretch of CDS, not an intron."""
    merged: list[tuple[int, int]] = []
    for start, end in segments:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def implied_phases(lengths: Sequence[int], first_phase: int) -> list[int]:
    """The GFF3 phase every CDS part (in transcript order) has when the first one has ``first_phase`` and the parts have ``lengths``: the number of bases to
    skip at the start of the part to reach the next codon boundary."""
    phases = [first_phase]
    consumed = lengths[0] - first_phase
    for length in lengths[1:]:
        phases.append((3 - consumed % 3) % 3)
        consumed += length
    return phases


def check_candidate(candidate: GeneCandidate, sequence: str, params: GateParameters, *, seq: Seq | None = None) -> CandidateVerdict:
    """Judge one candidate against the rules 1-8 of the module docstring on ``sequence`` (upper-case, the one guarded record).

    Every rule that fails is a :class:`Violation`, in the order of :data:`GATE_RULES`; a candidate with none is intact and carries its protein.
    ``seq`` is ``Seq(sequence)`` when the caller judges many candidates on one sequence (it is built once, not per candidate).
    """
    stops = params.stop_codons()
    length = len(sequence)
    strand = candidate.strand
    ascending = [(part.start, part.end) for part in candidate.segments]
    transcript_order = ascending if strand == 1 else ascending[::-1]
    declared = [part.phase for part in candidate.segments]
    declared = declared if strand == 1 else declared[::-1]
    first_phase = declared[0] or 0
    violations: list[Violation] = []

    # 1. the declared phases are the phases the lengths imply
    lengths = [end - start + 1 for start, end in transcript_order]
    implied = implied_phases(lengths, first_phase)
    for index, (given, expected) in enumerate(zip(declared, implied, strict=True)):
        if given is not None and given != expected:
            violations.append(
                Violation(
                    RULE_PHASE,
                    f"part {index + 1}: phase {given}, implied {expected}",
                    f"the GFF3 phase of CDS part {index + 1} (in transcript order) is {given}, but the lengths of the parts before it imply {expected}: "
                    "a frameshift at an intron",
                )
            )
            break

    cds = segments_sequence(sequence, ascending, strand)
    body = cds[first_phase:]
    codons = len(body) // 3
    remainder = len(body) % 3
    if strand == 1:
        room_5, room_3 = ascending[0][0] - 1, length - ascending[-1][1]
    else:
        room_5, room_3 = length - ascending[-1][1], ascending[0][0] - 1

    partial_5 = partial_3 = False
    if codons == 0:
        violations.append(
            Violation(RULE_TRANSLATION, "no complete codon", f"the CDS holds {len(body)} base(s) after codon_start {first_phase + 1}, fewer than one codon")
        )
    else:
        # 2. the 5' end
        if first_phase:
            head = 3 - first_phase  # bases of the first codon that lie before the CDS
            if room_5 < head:
                partial_5 = True
            else:
                violations.append(
                    Violation(
                        RULE_NO_START,
                        f"starts at codon position {first_phase + 1} with {room_5} bp of sequence upstream",
                        f"the CDS begins inside a codon (phase {first_phase}) although the sequence holds {room_5} bp upstream of it: the model is not cut by the "
                        "end of the sequence",
                    )
                )
        elif body[:3] not in params.start_codons:
            if room_5 < 3:
                partial_5 = True
            else:
                violations.append(
                    Violation(
                        RULE_NO_START,
                        f"first codon {body[:3]}, {room_5} bp of sequence upstream",
                        f"a complete model begins with {'/'.join(sorted(params.start_codons))}, but the first codon is {body[:3]} and the sequence holds "
                        f"{room_5} bp upstream of it",
                    )
                )
        # 3. internal stops, and the 3' end
        terminal_stop = remainder == 0 and body[len(body) - 3 :] in stops
        scanned = codons - 1 if terminal_stop else codons
        internal = [index for index in range(scanned) if body[3 * index : 3 * index + 3] in stops]
        if internal:
            violations.append(
                Violation(
                    RULE_INTERNAL_STOP,
                    f"residue {internal[0] + 1} ({body[3 * internal[0] : 3 * internal[0] + 3]}); {len(internal)} stop codon(s)",
                    f"the CDS holds {len(internal)} stop codon(s) before its last codon, the first at residue {internal[0] + 1}: a pseudogene or a "
                    "degraded model, which Gene Prediction does not keep",
                )
            )
        if not terminal_stop:
            needed = 3 if remainder == 0 else 3 - remainder  # bases the sequence would need after the CDS to finish the last codon or add a stop
            if room_3 < needed:
                partial_3 = True
            elif remainder == 0:
                violations.append(
                    Violation(
                        RULE_NO_STOP,
                        f"last codon {body[len(body) - 3 :]}, {room_3} bp of sequence downstream",
                        f"a complete model ends with a stop codon, but the last codon is {body[len(body) - 3 :]} and the sequence holds {room_3} bp downstream of it",
                    )
                )
            else:
                violations.append(
                    Violation(
                        RULE_FRAME,
                        f"{len(body)} nt after codon_start {first_phase + 1}: {remainder} extra",
                        f"the CDS length after codon_start {first_phase + 1} is {len(body)} nt, not a multiple of 3 ({remainder} base(s) over), and the model is not "
                        "cut by the end of the sequence",
                    )
                )
        # 5. a partial model where the user keeps none
        if (partial_5 or partial_3) and not params.keep_boundary_partial:
            ends = " and ".join(name for name, partial in (("5'", partial_5), ("3'", partial_3)) if partial)
            violations.append(Violation(RULE_BOUNDARY_PARTIAL, f"cut at the {ends} end", f"the model is cut by the end of the sequence at its {ends} end and partial models are not kept"))

    # 6-7. introns: length, then the splice class read from the sequence
    stretches = _merge_touching(ascending)
    short = None
    odd = None
    for (_, previous_end), (next_start, _) in zip(stretches, stretches[1:], strict=False):
        intron_start, intron_end = previous_end + 1, next_start - 1
        size = intron_end - intron_start + 1
        if size < params.min_intron_nt and (short is None or size < short[0]):
            short = (size, intron_start, intron_end)
        intron = interval_sequence(sequence, intron_start, intron_end, strand)
        splice_class = f"{intron[:2]}-{intron[-2:]}"
        if splice_class not in params.splice_classes and odd is None:
            odd = (splice_class, intron_start, intron_end)
    if short is not None:
        violations.append(
            Violation(
                RULE_INTRON_SHORT,
                f"{short[0]} nt at {short[1]}-{short[2]}",
                f"a CDS intron of {short[0]} nt at {short[1]}-{short[2]} is shorter than the {params.min_intron_nt} nt minimum",
            )
        )
    if odd is not None:
        violations.append(
            Violation(
                RULE_SPLICE,
                f"{odd[0]} at {odd[1]}-{odd[2]}",
                f"the CDS intron at {odd[1]}-{odd[2]} is {odd[0]} (donor-acceptor, in the transcript's orientation); accepted classes: "
                f"{', '.join(sorted(params.splice_classes))}",
            )
        )

    # the codons that hold an ambiguity code (D8)
    used = body[: codons * 3]
    ambiguous = any(base not in _ACGT for base in used)
    if ambiguous and not params.allow_ambiguity_codes:
        violations.append(Violation(RULE_TRANSLATION, "ambiguity code in a codon", "a codon holds a base other than A, C, G or T and ambiguity codes are not allowed"))

    # 8. the protein, derived the way every later step derives it
    protein: str | None = None
    if not violations:
        feature = SeqFeature(
            segments_location(ascending, strand),
            type="CDS",
            qualifiers={"codon_start": [str(first_phase + 1)], "transl_table": [str(params.transl_table)]},
        )
        protein, reason = derive_cds_translation(feature, seq if seq is not None else Seq(sequence))
        if protein is None:
            violations.append(Violation(RULE_TRANSLATION, reason or "no translation", f"the protein cannot be derived: {reason}"))
    return CandidateVerdict(
        candidate=candidate,
        violations=tuple(violations),
        protein=protein,
        codon_start=first_phase + 1,
        partial_5=partial_5,
        partial_3=partial_3,
        ambiguous=ambiguous,
    )


# ---------------------------------------------------------------------------------------------
# Lesions (D6, D7)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _LesionConsensus:
    start: int
    end: int
    strand: int
    alignments: tuple[LesionAlignment, ...]

    def sites(self) -> list[LesionSite]:
        return [site for alignment in self.alignments for site in alignment.lesions]


def _lesion_consensus(lesions: Iterable[LesionAlignment]) -> list[_LesionConsensus]:
    """The lesion-flagged alignments merged into consensus spans: same strand, overlapping (transitively) alignments are one consensus."""
    found: list[_LesionConsensus] = []
    for strand in (1, -1):
        current: list[LesionAlignment] = []
        span_end = 0
        for alignment in sorted((a for a in lesions if a.strand == strand), key=lambda a: (a.start, a.end, a.tool)):
            if current and alignment.start <= span_end:
                current.append(alignment)
                span_end = max(span_end, alignment.end)
                continue
            if current:
                found.append(_LesionConsensus(min(a.start for a in current), span_end, strand, tuple(current)))
            current, span_end = [alignment], alignment.end
        if current:
            found.append(_LesionConsensus(min(a.start for a in current), span_end, strand, tuple(current)))
    return sorted(found, key=lambda c: (c.start, c.end, c.strand))


def terminal_stop_extent(model: GateModel) -> tuple[int, int] | None:
    """The first and last genomic base of the model's terminal stop codon, or ``None`` for a model that has none (``partial_3``: the sequence ends first).

    The stop codon is the last three coding bases in transcript order: the high end of the last segment on the plus strand, the low end of the first segment on the
    minus strand. A codon an intron splits has its bases in two segments, and its extent runs across the intron, as the site of a stop that miniprot reads across a phase-1
    or phase-2 intron does (``alignment_sites``)."""
    if model.partial_3:
        return None
    needed = 3
    bases: list[int] = []
    for start, end in reversed(model.segments) if model.strand == 1 else model.segments:
        take = min(needed, end - start + 1)
        bases += [end, end - take + 1] if model.strand == 1 else [start, start + take - 1]
        needed -= take
        if not needed:
            break
    return min(bases), max(bases)


def lesion_cases(model: GateModel, consensus: Sequence[_LesionConsensus]) -> tuple[str, ...]:
    """Why the lesion consensuses on the model's strand flag the model ``possible_truncation_at_lesion``: the cases of :data:`LESION_CASES` that hold, in that order (empty: not flagged)."""
    found: set[str] = set()
    stop = terminal_stop_extent(model)
    for item in consensus:
        if item.strand != model.strand:
            continue
        spans_model = item.start <= model.start and item.end >= model.end
        for site in item.sites():
            if spans_model and item.start <= site.start and site.end <= item.end and (site.end < model.start or site.start > model.end):
                found.add(CASE_BEYOND_CDS)
            if site.signal == SIGNAL_STOP and stop is not None and (site.start, site.end) == stop:
                found.add(CASE_ENDS_AT_STOP)
            if site.signal == SIGNAL_FRAMESHIFT and any(site.start <= end and site.end >= start for start, end in model.segments):
                found.add(CASE_FRAMESHIFT_IN_CDS)
    return tuple(case for case in LESION_CASES if case in found)


@dataclass(frozen=True)
class LesionPlacement:
    """A called lesion site placed on a model (:func:`lesion_placements`, T628): the call id, the signal, the site, where it lies (``cds``, ``intron`` or ``terminal_stop``), the model's
    intron it lies in (``intron``) and how many protein alignments flagged exactly this site."""

    call: str | None
    signal: str
    start: int
    end: int
    where: str
    intron: tuple[int, int] | None
    alignments: int


def introns_of(model: Any) -> list[tuple[int, int]]:
    """The introns of a model (anything with ``segments``): the gaps between its consecutive coding segments, 1-based inclusive."""
    parts = sorted(model.segments)
    return [(a_end + 1, b_start - 1) for (_, a_end), (b_start, _) in zip(parts, parts[1:], strict=False) if b_start - a_end > 1]


def lesion_placements(model: Any, lesions: Iterable[LesionAlignment]) -> list[LesionPlacement]:
    """Where each called lesion site of the model's strand lies on the model (T628, board decision 72, D3): the model is anything with ``segments``, ``strand`` and ``partial_3``.

    ``terminal_stop``: a called in-frame stop whose site is exactly the model's terminal stop codon (``terminal_stop_extent``). ``intron``: a called frameshift or stop whose site lies wholly inside
    one of the model's introns. ``cds``: a called frameshift that shares a base with a coding segment (T581's reading), or a called stop of at most three bases inside a coding segment. A stop the
    aligned protein's own intron splits (a site wider than three bases that is not inside an intron) is read at its two ends, which are bases of that alignment's exons and not the model's coding bases:
    it is not placed. Sites flagged by several alignments are one placement with their count; the order is by position, then call, then signal."""
    stop = terminal_stop_extent(model)
    introns = introns_of(model)
    segments = list(model.segments)
    found: dict[tuple[str | None, str, int, int, str, tuple[int, int] | None], int] = {}
    for alignment in lesions:
        if alignment.strand != model.strand:
            continue
        for site in alignment.lesions:
            where: str | None = None
            intron: tuple[int, int] | None = None
            if site.signal == SIGNAL_STOP and stop is not None and (site.start, site.end) == stop:
                where = "terminal_stop"
            else:
                intron = next(((a, b) for a, b in introns if a <= site.start and site.end <= b), None)
                if intron is not None:
                    where = "intron"
                elif site.signal == SIGNAL_FRAMESHIFT and any(site.start <= end and site.end >= start for start, end in segments):
                    where = "cds"
                elif site.signal == SIGNAL_STOP and site.end - site.start + 1 <= 3 and any(start <= site.start and site.end <= end for start, end in segments):
                    where = "cds"
            if where is None:
                continue
            key = (site.call, site.signal, site.start, site.end, where, intron)
            found[key] = found.get(key, 0) + 1
    return [
        LesionPlacement(call, signal, start, end, where, intron, count)
        for (call, signal, start, end, where, intron), count in sorted(found.items(), key=lambda item: (item[0][2], item[0][3], item[0][0] or "", item[0][1]))
    ]


def _lesion_in_intron(model: GateModel, lesions: Sequence[LesionAlignment]) -> bool:
    """T628: the model holds a called frameshift or stop wholly inside one of its introns (:func:`lesion_placements`)."""
    return any(placement.where == "intron" for placement in lesion_placements(model, lesions))


def _truncated_at_lesion(model: GateModel, consensus: Sequence[_LesionConsensus]) -> bool:
    """D6 with T581's two cases: the model is flagged when any of :func:`lesion_cases` holds."""
    return bool(lesion_cases(model, consensus))


def deferred_lesion_loci(consensus: Sequence[_LesionConsensus], kept: Sequence[GateModel]) -> list[LesionLocus]:
    """D7: the lesion consensus spans on which no kept model of the same strand lies, as the report's ``deferred_lesion_loci``."""
    loci: list[LesionLocus] = []
    for item in consensus:
        if any(model.strand == item.strand and model.start <= item.end and model.end >= item.start for model in kept):
            continue
        tools = sorted({alignment.tool for alignment in item.alignments})
        signals = sorted({site.signal for site in item.sites()})
        loci.append(
            LesionLocus(
                start=item.start,
                end=item.end,
                strand=item.strand,
                alignments=len(item.alignments),
                signals=signals,
                tool="+".join(tools),
                reason="uncalled: protein alignments flag a lesion here and no intact model lies on it (pseudogenes and degraded models are not kept)",
            )
        )
    return loci


# ---------------------------------------------------------------------------------------------
# All candidates
# ---------------------------------------------------------------------------------------------


def _rejection(verdict: CandidateVerdict) -> RejectedModel:
    first = verdict.violations[0]
    extra = [item.rule for item in verdict.violations[1:]]
    reason = f"{first.reason[0].upper()}{first.reason[1:]}."
    if extra:
        reason += f" Also broken: {', '.join(extra)}."
    candidate = verdict.candidate
    return RejectedModel(
        tool=candidate.tool,
        start=candidate.start,
        end=candidate.end,
        strand=candidate.strand,
        rule=first.rule,
        reason=reason,
        value=first.value,
        candidate_id=candidate.candidate_id,
    )


def _coding_overlap(first: GateModel, second: GateModel) -> int:
    """How many coding bases two models share (their CDS parts' intersection; an intron of one holding the other is no overlap)."""
    shared = 0
    for a_start, a_end in first.segments:
        for b_start, b_end in second.segments:
            shared += max(0, min(a_end, b_end) - max(a_start, b_start) + 1)
    return shared


def apply_gate(
    candidates: Sequence[GeneCandidate],
    sequence: str,
    params: GateParameters | None = None,
    *,
    lesions: Sequence[LesionAlignment] = (),
) -> GateResult:
    """Judge every candidate, keep one intact representative transcript per gene and resolve overlaps (the module docstring).

    ``candidates`` are in the order the tools wrote them: the transcripts of one gene (same ``tool`` and ``gene_id``) are in the predictor's own
    rank order, which is the order of representatives (geneML's ``_mRNA1`` is its ``PRIMARY``: the longest CDS of the locus, then the highest
    score, ``geneml/produce_genes.py`` ``assign_transcripts_to_genes`` of 1.3.2). ``sequence`` is the upper-case guarded record. The result is
    deterministic: the kept models are ascending by start, the rejections ascending by start, end, strand, tool and candidate id.
    """
    params = params or GateParameters.from_defaults()
    if params.transcripts_per_gene != 1:
        raise ValueError(f"the gate keeps one transcript per gene (T544 D1); transcripts_per_gene={params.transcripts_per_gene} (isoforms) is not built")
    seq = Seq(sequence)
    verdicts = [check_candidate(candidate, sequence, params, seq=seq) for candidate in candidates]
    rejected: list[RejectedModel] = []
    groups: dict[tuple[str, str], list[tuple[int, CandidateVerdict]]] = {}
    for verdict in verdicts:
        group = groups.setdefault((verdict.candidate.tool, verdict.candidate.gene_id), [])
        group.append((len(group), verdict))

    representatives: list[GateModel] = []
    fallbacks = 0
    for group in groups.values():
        chosen = 0
        for rank, verdict in group:
            if not verdict.intact:
                rejected.append(_rejection(verdict))
                continue
            if chosen:
                first = next(v.candidate.candidate_id for _, v in group if v.intact)
                candidate = verdict.candidate
                rejected.append(
                    RejectedModel(
                        tool=candidate.tool,
                        start=candidate.start,
                        end=candidate.end,
                        strand=candidate.strand,
                        rule=RULE_NON_REPRESENTATIVE,
                        reason=f"Another transcript of gene {candidate.gene_id} is its representative ({first}): one transcript per gene is kept, the "
                        "predictor's own first rank among the intact ones.",
                        value=f"rank {rank + 1} of {len(group)}",
                        candidate_id=candidate.candidate_id,
                    )
                )
                continue
            chosen += 1
            assert verdict.protein is not None  # an intact verdict carries its protein
            flags: list[str] = []
            if verdict.partial_5 or verdict.partial_3:
                flags.append(FLAG_BOUNDARY_PARTIAL)
            if verdict.ambiguous:
                flags.append(FLAG_AMBIGUOUS)
            if rank > 0:
                fallbacks += 1
            representatives.append(
                GateModel(
                    candidate=verdict.candidate,
                    protein=verdict.protein,
                    protein_key=sequence_key(verdict.protein),
                    codon_start=verdict.codon_start,
                    partial_5=verdict.partial_5,
                    partial_3=verdict.partial_3,
                    flags=tuple(flags),
                    rank=rank,
                )
            )

    # 10. no shared coding base on one strand: the longer CDS stays (ties: the earlier start, then tool and id)
    kept: list[GateModel] = []
    for model in sorted(
        representatives, key=lambda m: (-m.candidate.cds_length, m.start, m.end, m.candidate.tool, m.candidate.candidate_id)
    ):
        rival = next(
            (other for other in kept if other.strand == model.strand and other.start <= model.end and other.end >= model.start and _coding_overlap(model, other)),
            None,
        )
        if rival is None:
            kept.append(model)
            continue
        candidate = model.candidate
        shared = _coding_overlap(model, rival)
        rejected.append(
            RejectedModel(
                tool=candidate.tool,
                start=candidate.start,
                end=candidate.end,
                strand=candidate.strand,
                rule=RULE_OVERLAP,
                reason=f"Its CDS shares {shared} coding base(s) on the same strand with the longer CDS of {rival.candidate.tool} {rival.candidate.candidate_id} "
                f"({rival.start}-{rival.end}), which is kept.",
                value=f"{shared} nt",
                candidate_id=candidate.candidate_id,
            )
        )
    kept.sort(key=lambda m: (m.start, m.end, m.strand, m.candidate.tool, m.candidate.candidate_id))

    consensus = _lesion_consensus(lesions)
    if consensus:
        kept = [
            replace(model, flags=(*model.flags, FLAG_LESION)) if _truncated_at_lesion(model, consensus) else model
            for model in kept
        ]
        kept = [replace(model, flags=(*model.flags, FLAG_LESION_IN_INTRON)) if _lesion_in_intron(model, lesions) else model for model in kept]
    rejected.sort(key=lambda r: (r.start, r.end, r.strand, r.tool, r.candidate_id or ""))
    return GateResult(
        kept=tuple(kept),
        rejected=tuple(rejected),
        deferred_lesion_loci=tuple(deferred_lesion_loci(consensus, kept)),
        candidates=len(candidates),
        genes=len(groups),
        representative_not_first_rank=fallbacks,
        parameters=params.as_record(),
    )
