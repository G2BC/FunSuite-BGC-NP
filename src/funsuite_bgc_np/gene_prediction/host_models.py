"""The host-genome models: reading NCBI's annotation, lifting it onto the input sequence and judging it with the intact-model gate (T564,
``docs/gene_prediction.md`` §5a). Pure: no network, no tool and no file but the ones a function is handed or told to write; the retrieval, the
lookup and minimap2 are :mod:`~funsuite_bgc_np.gene_prediction.host_step`.

A **host transcript** (:class:`HostTranscript`) is one CDS of the host annotation: the parts, strand, first phase and the protein NCBI states for it
(the GenBank ``/translation``, or the proteins of the Datasets package). It is read from an ``efetch`` GenBank record
(:func:`transcripts_from_genbank`) or from the GFF3 of a Datasets package (:func:`transcripts_from_gff3`); pseudogenes (``/pseudo``) are out of scope
(U5) and counted, a CDS cut by the edge of a fetched window is left out and counted, and nothing is guessed.

**What is judged, and how the three kinds of failure are kept apart** (:func:`judge_transcript`). Each transcript is judged twice by the same gate
that judges a predictor's candidates (``gate.check_candidate``, T551): on the *host sequence* (does the host annotation itself describe an intact
model?) and, after the lift, on the *input* (does the moved model still?). Then

* a model that fails on the host is a ``host_model_defect``, with the gate's rule: the host annotation is incomplete or wrong (4.4 % of the
  representative models of truth set v3: no ATG, no stop, a length that is not a multiple of three);
* a model that passes on the host, whose translation is not the protein NCBI states, is an ``ncbi_translation_mismatch``: FunSuite does not read
  that record as NCBI does (an exception, a selenocysteine ...), so the model is not used;
* a model that passes on the host and fails on the input is a ``lift_indel`` (an indel or a substitution inside the CDS is the cause: the Starship
  differs from the host there) or a ``lift_clipped`` (the element's end cuts the gene), **never a host error**;
* a model that passes both, is not clipped and is not flagged, must translate to its NCBI protein, or it is a ``lift_translation_mismatch`` (a
  lift error);
* anything else is **intact**.

Coordinates are 1-based inclusive, strands ``1`` / ``-1``.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import AfterPosition, BeforePosition

from ..consolidation.genome_io import gff3_attribute_value, parse_gff3_attribute_texts
from ..consolidation.models import HostAnnotationSource, heuristic_method
from .candidates import CandidateSegment, GeneCandidate
from .gate import CandidateVerdict, GateParameters, check_candidate, implied_phases
from .lift import AlignmentMap, LiftedCds, lift_cds

#: The ``tool`` of every candidate a host annotation gives (the source, RefSeq / GenBank / user file, is in the candidate's ``attributes``).
HOST_TOOL = "host_models"
#: The ``method`` of a host model moved onto the input by the lift (a FunSuite rule; the model itself is NCBI's annotation).
HOST_LIFT_METHOD = heuristic_method("host-model-lift")
#: The ``method`` of a model read from a ``--host-models`` file (already in the input's coordinates; judged, not moved).
HOST_FILE_METHOD = heuristic_method("host-model-file")
#: GFF3 source column of ``host_models.gff3``.
GFF3_SOURCE = "FunSuite-HostModels"

CATEGORY_INTACT = "intact"
CATEGORY_HOST_DEFECT = "host_model_defect"
CATEGORY_NCBI_TRANSLATION = "ncbi_translation_mismatch"
CATEGORY_LIFT_INDEL = "lift_indel"
CATEGORY_LIFT_CLIPPED = "lift_clipped"
CATEGORY_LIFT_TRANSLATION = "lift_translation_mismatch"
CATEGORY_OUTSIDE = "outside_placement"
#: The categories of a lifted model that is not intact, i.e. the keys of ``HostModelsRecord.defects_by_reason`` that are not a gate rule.
DEFECT_CATEGORIES = (CATEGORY_NCBI_TRANSLATION, CATEGORY_LIFT_INDEL, CATEGORY_LIFT_CLIPPED, CATEGORY_LIFT_TRANSLATION)

#: The columns of ``host_model_defects.tsv`` and ``host_models/lifted.tsv``.
DEFECT_COLUMNS = (
    "category", "rule", "candidate_id", "gene_id", "locus_tag", "protein_id", "host_accession", "host_start", "host_end", "host_strand",
    "start", "end", "strand", "flags", "value", "reason",
)
LIFTED_COLUMNS = ("candidate_id", "gene_id", "locus_tag", "protein_id", "host_accession", "host_start", "host_end", "host_strand", "start", "end", "strand", "flags", "category", "rule", "value")


@dataclass(frozen=True)
class HostTranscript:
    """One CDS of the host annotation, in the coordinates of the host sequence it is judged on.

    ``segments`` are the CDS parts in ascending order, ``first_phase`` the GFF3 phase of the first base in transcript order (``codon_start - 1``),
    ``ncbi_protein`` the protein NCBI states (upper case, no stop; ``None`` when none is available to compare). ``exception`` holds NCBI's
    ``exception`` / ``transl_except`` text when the CDS has one (a translation that is not the plain one is expected to differ). ``host_partial_5`` /
    ``host_partial_3`` say the annotation itself marks that end partial (``<`` / ``>``)."""

    candidate_id: str
    gene_id: str
    locus_tag: str | None
    protein_id: str | None
    strand: int
    segments: tuple[tuple[int, int], ...]
    first_phase: int
    ncbi_protein: str | None = None
    exception: str | None = None
    host_partial_5: bool = False
    host_partial_3: bool = False

    @property
    def start(self) -> int:
        return self.segments[0][0]

    @property
    def end(self) -> int:
        return self.segments[-1][1]

    @property
    def length(self) -> int:
        return sum(end - start + 1 for start, end in self.segments)


@dataclass
class ParsedHost:
    """The transcripts of one host record and why other CDS features gave none (``left_out``, by reason)."""

    transcripts: list[HostTranscript] = field(default_factory=list)
    left_out: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.left_out[reason] = self.left_out.get(reason, 0) + 1


def _normalise_protein(text: str | None) -> str | None:
    cleaned = "".join((text or "").split()).upper().rstrip("*")
    return cleaned or None


# ---------------------------------------------------------------------------------------------
# NCBI's GenBank record (efetch gbwithparts)
# ---------------------------------------------------------------------------------------------


def _first(feature: Any, key: str) -> str | None:
    values = feature.qualifiers.get(key) or []
    text = str(values[0]).strip() if values else ""
    return text or None


def transcripts_from_genbank(text: str, *, offset: int = 0) -> tuple[ParsedHost, str]:
    """The CDS transcripts of a GenBank record and the record's sequence (upper case).

    ``offset`` is added to every coordinate (a window fetched with ``seq_start`` has its features numbered from 1: the offset puts them on the
    contig). A CDS is left out, and counted, when it is ``/pseudo`` (U5), has parts on both strands, is cut by the edge of the fetched window
    (a fuzzy ``<`` at the window's first base or ``>`` at its last: the window may have cut it, T491's rule) or has no ``/locus_tag``, ``/gene`` or
    ``/protein_id`` to name it."""
    record = SeqIO.read(io.StringIO(text), "genbank")
    length = len(record.seq)
    parsed = ParsedHost()
    for feature in record.features:
        if feature.type != "CDS":
            continue
        if "pseudo" in feature.qualifiers or "pseudogene" in feature.qualifiers:
            parsed.skip("pseudo CDS")
            continue
        parts = list(feature.location.parts)
        strands = {part.strand for part in parts}
        if len(strands) != 1 or strands == {None} or strands == {0}:
            parsed.skip("CDS with no single strand")
            continue
        strand = int(next(iter(strands)))
        fuzzy_low = any(isinstance(p.start, BeforePosition) for p in parts)
        fuzzy_high = any(isinstance(p.end, AfterPosition) for p in parts)
        low, high = min(int(p.start) for p in parts), max(int(p.end) for p in parts)
        if (fuzzy_low and low == 0) or (fuzzy_high and high == length):
            parsed.skip("CDS cut by the fetched window")
            continue
        protein_id, locus_tag, gene = _first(feature, "protein_id"), _first(feature, "locus_tag"), _first(feature, "gene")
        gene_id = locus_tag or gene or protein_id
        if gene_id is None:
            parsed.skip("CDS with no locus_tag, gene or protein_id")
            continue
        segments = tuple(sorted((int(p.start) + 1 + offset, int(p.end) + offset) for p in parts))
        try:
            codon_start = int(_first(feature, "codon_start") or 1)
        except ValueError:
            codon_start = 1
        exception = _first(feature, "exception") or _first(feature, "transl_except") or ("ribosomal_slippage" if "ribosomal_slippage" in feature.qualifiers else None)
        parsed.transcripts.append(
            HostTranscript(
                candidate_id=protein_id or f"{gene_id}_cds{len(parsed.transcripts) + 1}",
                gene_id=gene_id,
                locus_tag=locus_tag,
                protein_id=protein_id,
                strand=strand,
                segments=segments,
                first_phase=max(0, min(2, codon_start - 1)),
                ncbi_protein=_normalise_protein(_first(feature, "translation")),
                exception=exception,
                host_partial_5=fuzzy_low if strand == 1 else fuzzy_high,
                host_partial_3=fuzzy_high if strand == 1 else fuzzy_low,
            )
        )
    return parsed, str(record.seq).upper()


# ---------------------------------------------------------------------------------------------
# NCBI's GFF3 (Datasets package)
# ---------------------------------------------------------------------------------------------


def region_lines(lines: Iterable[str], seqid: str, start: int, end: int) -> Iterator[str]:
    """The feature lines of a GFF3 on ``seqid`` that overlap the 1-based inclusive interval ``start..end``, in file order."""
    for line in lines:
        if not line or line.startswith("#"):
            continue
        columns = line.split("\t", 8)
        if len(columns) < 9 or columns[0] != seqid:
            continue
        try:
            first, last = int(columns[3]), int(columns[4])
        except ValueError:
            continue
        if last >= start and first <= end:
            yield line


def transcripts_from_gff3(lines: Iterable[str], proteins: Mapping[str, str] | None = None) -> ParsedHost:
    """The CDS transcripts of NCBI GFF3 feature lines (already limited to a region and one sequence; :func:`region_lines`).

    The ``CDS`` lines that share an ``ID`` are the parts of one CDS (GFF3 v1.26; NCBI writes ``ID=cds-<protein_id>``). The gene's ``locus_tag``
    comes from the CDS line, else from its gene. ``proteins`` maps a protein accession (``protein_id``, ``Name``) to the protein NCBI states. The
    first phase is the phase column of the part that starts the transcript (the lowest start on ``+``, the highest end on ``-``); a CDS marked
    ``pseudo=true``, with parts on both strands or no name is left out and counted."""
    proteins = proteins or {}
    parsed = ParsedHost()
    genes: dict[str, dict[str, str]] = {}
    groups: dict[str, list[tuple[int, int, str, str, dict[str, str]]]] = {}
    for line in lines:
        columns = line.rstrip("\n").split("\t")
        if len(columns) < 9:
            continue
        feature = columns[2]
        attrs = parse_gff3_attribute_texts(columns[8])
        if feature in ("gene", "pseudogene"):
            genes[attrs.get("ID", "")] = attrs
        elif feature == "CDS":
            key = attrs.get("ID") or f"{columns[0]}:{columns[3]}-{columns[4]}"
            groups.setdefault(key, []).append((int(columns[3]), int(columns[4]), columns[6], columns[7], attrs))
    for parts in groups.values():
        attrs = parts[0][4]
        if attrs.get("pseudo") == "true":
            parsed.skip("pseudo CDS")
            continue
        strands = {part[2] for part in parts}
        if len(strands) != 1 or strands - {"+", "-"}:
            parsed.skip("CDS with no single strand")
            continue
        strand = 1 if strands == {"+"} else -1
        protein_id = attrs.get("protein_id") or attrs.get("Name")
        gene_attrs = next((genes[p] for p in (attrs.get("Parent", ""),) if p in genes), {})
        locus_tag = attrs.get("locus_tag") or gene_attrs.get("locus_tag")
        gene_id = locus_tag or attrs.get("gene") or gene_attrs.get("Name") or protein_id
        if not gene_id:
            parsed.skip("CDS with no locus_tag, gene or protein_id")
            continue
        ordered = sorted(parts, key=lambda part: part[0])
        transcript_first = ordered[0] if strand == 1 else ordered[-1]
        phase_text = transcript_first[3]
        first_phase = int(phase_text) if phase_text in ("0", "1", "2") else 0
        partial = attrs.get("partial") == "true"
        start_range, end_range = attrs.get("start_range"), attrs.get("end_range")
        low_partial = partial and (start_range is not None or strand == 1 and first_phase != 0)
        high_partial = partial and end_range is not None
        parsed.transcripts.append(
            HostTranscript(
                candidate_id=protein_id or f"{gene_id}_cds{len(parsed.transcripts) + 1}",
                gene_id=gene_id,
                locus_tag=locus_tag,
                protein_id=protein_id,
                strand=strand,
                segments=tuple((part[0], part[1]) for part in ordered),
                first_phase=first_phase,
                ncbi_protein=_normalise_protein(proteins.get(protein_id or "")),
                exception=attrs.get("exception") or attrs.get("transl_except"),
                host_partial_5=low_partial if strand == 1 else high_partial,
                host_partial_3=high_partial if strand == 1 else low_partial,
            )
        )
    return parsed


def read_fasta_proteins(lines: Iterable[str], wanted: set[str]) -> dict[str, str]:
    """The sequences of a protein FASTA (the Datasets package's ``protein.faa``) whose first header token is in ``wanted`` (upper case, no stop)."""
    found: dict[str, str] = {}
    name: str | None = None
    chunks: list[str] = []
    for line in lines:
        if line.startswith(">"):
            if name is not None and name in wanted:
                found[name] = "".join(chunks).upper().rstrip("*")
            name = line[1:].split()[0] if line[1:].strip() else None
            chunks = []
        elif name is not None and name in wanted:
            chunks.append(line.strip())
    if name is not None and name in wanted:
        found[name] = "".join(chunks).upper().rstrip("*")
    return found


# ---------------------------------------------------------------------------------------------
# Judging
# ---------------------------------------------------------------------------------------------


def candidate_of(
    transcript: HostTranscript,
    *,
    seqid: str,
    segments: Sequence[tuple[int, int]],
    strand: int,
    first_phase: int,
    method: str,
    attributes: Mapping[str, str] | None = None,
) -> GeneCandidate:
    """A :class:`GeneCandidate` for ``transcript`` on a sequence: the parts ascending, each with the GFF3 phase the lengths of the parts before it
    imply (so the gate's ``phase_mismatch`` rule has nothing to object to; a frameshift shows as an internal stop or a frame error)."""
    ascending = sorted(segments)
    order = ascending if strand == 1 else ascending[::-1]
    phases = dict(zip(order, implied_phases([e - s + 1 for s, e in order], first_phase), strict=True))
    return GeneCandidate(
        tool=HOST_TOOL,
        method=method,
        candidate_id=transcript.candidate_id,
        gene_id=transcript.gene_id,
        seqid=seqid,
        start=ascending[0][0],
        end=ascending[-1][1],
        strand=strand,
        segments=tuple(CandidateSegment(s, e, phases[(s, e)]) for s, e in ascending),
        attributes=dict(attributes or {}),
        protein=transcript.ncbi_protein,
    )


def proteins_agree(derived: str | None, stated: str | None, *, first_codon_is_start: bool = True) -> bool:
    """The protein FunSuite derives is the protein NCBI states. NCBI (and the INSDC convention) writes ``M`` for a CDS that starts with one of its
    genetic code's alternative start codons, where a plain translation reads ``L``, ``I`` or ``V``: the first residue alone may differ then."""
    if derived is None or stated is None:
        return False
    if derived == stated:
        return True
    return first_codon_is_start and len(derived) == len(stated) and stated[:1] == "M" and derived[1:] == stated[1:]


@dataclass(frozen=True)
class LiftedModel:
    """One host transcript, its lift and what the gate said, on the host and on the input.

    ``category`` is :data:`CATEGORY_INTACT`, :data:`CATEGORY_OUTSIDE` (no CDS base has a counterpart on the input: nothing was lifted) or one of the
    defect categories of the module docstring; ``rule`` is the gate rule (or the check) that decided it and ``value`` / ``reason`` its measurement
    and sentence. ``candidate`` is the model on the input (``None`` when it was not lifted); ``translation`` is ``checked``, ``not_checked`` (no
    NCBI protein to compare, or the model was clipped or flagged, or failed the gate) or ``mismatch``."""

    transcript: HostTranscript
    lift: LiftedCds | None
    host_verdict: CandidateVerdict
    input_verdict: CandidateVerdict | None
    candidate: GeneCandidate | None
    category: str
    rule: str | None = None
    value: str | None = None
    reason: str | None = None
    translation: str = "not_checked"

    @property
    def intact(self) -> bool:
        return self.category == CATEGORY_INTACT

    @property
    def flags(self) -> tuple[str, ...]:
        return self.lift.flags if self.lift else ()


def judge_transcript(
    transcript: HostTranscript,
    *,
    host_sequence: str,
    host_seq: Seq,
    host_seqid: str,
    amap: AlignmentMap,
    input_sequence: str,
    input_seq: Seq,
    input_seqid: str,
    params: GateParameters,
    host_source: HostAnnotationSource,
    host_offset: int = 0,
) -> LiftedModel:
    """Lift ``transcript`` through ``amap`` and judge it on the host and on the input (the module docstring). ``host_offset`` is added to a host
    coordinate to name it on the contig (recorded in the candidate's attributes)."""
    host_candidate = candidate_of(
        transcript, seqid=host_seqid, segments=transcript.segments, strand=transcript.strand, first_phase=transcript.first_phase, method=HOST_LIFT_METHOD
    )
    host_verdict = check_candidate(host_candidate, host_sequence, params, seq=host_seq)
    lift = lift_cds(transcript.segments, transcript.strand, transcript.first_phase, amap)
    if lift is None:
        return LiftedModel(transcript, None, host_verdict, None, None, CATEGORY_OUTSIDE, reason="no base of the CDS has a counterpart on the input")
    attributes = {
        "host_source": host_source,
        "host_accession": host_seqid,
        "host_start": str(transcript.start + host_offset),
        "host_end": str(transcript.end + host_offset),
        "host_strand": "+" if transcript.strand == 1 else "-",
        "protein_id": transcript.protein_id or "",
        "locus_tag": transcript.locus_tag or "",
        "flags": ",".join(lift.flags),
    }
    candidate = candidate_of(
        transcript, seqid=input_seqid, segments=lift.segments, strand=lift.strand, first_phase=lift.first_phase, method=HOST_LIFT_METHOD, attributes=attributes
    )
    verdict = check_candidate(candidate, input_sequence, params, seq=input_seq)
    if not host_verdict.intact:
        first = host_verdict.violations[0]
        return LiftedModel(transcript, lift, host_verdict, verdict, candidate, CATEGORY_HOST_DEFECT, first.rule, first.value, first.reason)
    translation = "not_checked"
    if transcript.ncbi_protein is not None and not transcript.exception:
        if not proteins_agree(host_verdict.protein, transcript.ncbi_protein):
            return LiftedModel(
                transcript, lift, host_verdict, verdict, candidate, CATEGORY_NCBI_TRANSLATION, "ncbi_translation_mismatch",
                f"{len(host_verdict.protein or '')} aa derived, {len(transcript.ncbi_protein)} aa stated",
                "the CDS translated from the host sequence is not the protein NCBI states for it",
                translation="mismatch",
            )
        translation = "checked"
    elif transcript.exception:
        translation = "not_checked"
    if not verdict.intact:
        first = verdict.violations[0]
        indel = lift.lift_indel_affected or lift.lift_seq_mismatch
        category = CATEGORY_LIFT_INDEL if indel else CATEGORY_LIFT_CLIPPED
        why = "an indel or a substitution inside the CDS" if indel else "the end of the input cuts the gene"
        return LiftedModel(
            transcript, lift, host_verdict, verdict, candidate, category, first.rule, first.value,
            f"intact on the host, rejected on the input ({first.rule}): {first.reason}. Cause: {why}.", translation,
        )
    if not lift.flags and translation == "checked" and not proteins_agree(verdict.protein, transcript.ncbi_protein):
        return LiftedModel(
            transcript, lift, host_verdict, verdict, candidate, CATEGORY_LIFT_TRANSLATION, "lift_translation_mismatch",
            f"{len(verdict.protein or '')} aa on the input, {len(transcript.ncbi_protein or '')} aa stated",
            "an unclipped, unflagged lifted CDS does not translate to the protein NCBI states for it: a lift error", "mismatch",
        )
    return LiftedModel(transcript, lift, host_verdict, verdict, candidate, CATEGORY_INTACT, translation=translation)


def judge_transcripts(
    transcripts: Sequence[HostTranscript],
    *,
    host_sequence: str,
    host_seqid: str,
    amap: AlignmentMap,
    input_sequence: str,
    input_seqid: str,
    host_source: HostAnnotationSource,
    host_offset: int = 0,
    params: GateParameters | None = None,
) -> list[LiftedModel]:
    """:func:`judge_transcript` over ``transcripts`` that overlap the placed span, ascending by their start on the input (models with no counterpart
    on the input come last, by host start). The sequences are turned into ``Seq`` once."""
    params = params or GateParameters.from_defaults()
    host_seq, input_seq = Seq(host_sequence), Seq(input_sequence)
    judged = [
        judge_transcript(
            transcript, host_sequence=host_sequence, host_seq=host_seq, host_seqid=host_seqid, amap=amap, input_sequence=input_sequence,
            input_seq=input_seq, input_seqid=input_seqid, params=params, host_source=host_source, host_offset=host_offset,
        )
        for transcript in transcripts
        if transcript.end - 1 >= amap.first and transcript.start - 1 < amap.end
    ]
    return sorted(judged, key=lambda m: (m.candidate is None, m.candidate.start if m.candidate else m.transcript.start, m.transcript.candidate_id))


def counts(models: Sequence[LiftedModel], *, moved: bool = True) -> dict[str, Any]:
    """The counts the report records: the transcripts in the span, the lifted, the intact, the clipped and indel-affected, the translations checked
    and mismatched, and the defects by reason (the gate's rule for a host defect, else the category). ``moved=False`` is the model file of
    ``--host-models``: its models were not lifted (``models_lifted`` is ``None``) and every model in it is counted."""
    lifted = [m for m in models if m.lift is not None] if moved else list(models)
    by_reason: dict[str, int] = {}
    for model in lifted:
        if model.intact:
            continue
        key = model.rule if model.category == CATEGORY_HOST_DEFECT and model.rule else model.category
        by_reason[key] = by_reason.get(key, 0) + 1
    return {
        "models_in_span": len(models),
        "models_lifted": len(lifted) if moved else None,
        "models_intact": sum(1 for m in lifted if m.intact),
        "models_clipped": sum(1 for m in lifted if m.lift and m.lift.flags and "clipped_end" in m.lift.flags),
        "models_indel_affected": sum(1 for m in lifted if m.lift and m.lift.lift_indel_affected),
        "translations_checked": sum(1 for m in lifted if m.translation in ("checked", "mismatch")),
        "translation_mismatches": sum(1 for m in lifted if m.translation == "mismatch"),
        "defects_by_reason": dict(sorted(by_reason.items())),
    }


# ---------------------------------------------------------------------------------------------
# A model file given by the user (--host-models FILE): already on the input, judged and not moved
# ---------------------------------------------------------------------------------------------


def judge_file_candidates(candidates: Sequence[GeneCandidate], input_sequence: str, params: GateParameters | None = None) -> list[LiftedModel]:
    """The models of a ``--host-models`` GFF3, read as candidates in the input's coordinates, judged by the gate on the input. There is no lift and
    no host sequence: a failure is a ``host_model_defect`` with the gate's rule."""
    params = params or GateParameters.from_defaults()
    seq = Seq(input_sequence)
    models: list[LiftedModel] = []
    for candidate in candidates:
        transcript = HostTranscript(
            candidate_id=candidate.candidate_id,
            gene_id=candidate.gene_id,
            locus_tag=None,
            protein_id=None,
            strand=candidate.strand,
            segments=tuple((part.start, part.end) for part in candidate.segments),
            first_phase=(candidate.segments[0].phase or 0) if candidate.strand == 1 else (candidate.segments[-1].phase or 0),
        )
        verdict = check_candidate(candidate, input_sequence, params, seq=seq)
        if verdict.intact:
            models.append(LiftedModel(transcript, None, verdict, verdict, candidate, CATEGORY_INTACT))
        else:
            first = verdict.violations[0]
            models.append(LiftedModel(transcript, None, verdict, verdict, candidate, CATEGORY_HOST_DEFECT, first.rule, first.value, first.reason))
    return sorted(models, key=lambda m: (m.candidate.start if m.candidate else 0, m.transcript.candidate_id))


# ---------------------------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------------------------


def _segments_text(segments: Sequence[tuple[int, int]]) -> str:
    return ",".join(f"{s}-{e}" for s, e in segments)


def _row(model: LiftedModel, host_accession: str, host_offset: int, columns: Sequence[str]) -> list[Any]:
    transcript, candidate = model.transcript, model.candidate
    values = {
        "category": model.category,
        "rule": model.rule or "",
        "candidate_id": transcript.candidate_id,
        "gene_id": transcript.gene_id,
        "locus_tag": transcript.locus_tag or "",
        "protein_id": transcript.protein_id or "",
        "host_accession": host_accession,
        "host_start": transcript.start + host_offset if transcript.segments else "",
        "host_end": transcript.end + host_offset if transcript.segments else "",
        "host_strand": "+" if transcript.strand == 1 else "-",
        "start": candidate.start if candidate else "",
        "end": candidate.end if candidate else "",
        "strand": ("+" if candidate.strand == 1 else "-") if candidate else "",
        "flags": ",".join(model.flags),
        "value": model.value or "",
        "reason": model.reason or "",
    }
    return [values[name] for name in columns]


def write_defects(path: Path, models: Sequence[LiftedModel], host_accession: str, host_offset: int = 0) -> Path:
    """``host_model_defects.tsv``: every lifted model that is not intact, with its category, the rule that decided it, both coordinates, its flags and
    the reason. The header is written even when there is none."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(DEFECT_COLUMNS)
        for model in models:
            if model.lift is not None and not model.intact:
                writer.writerow(_row(model, host_accession, host_offset, DEFECT_COLUMNS))
    return path


def write_lifted(path: Path, models: Sequence[LiftedModel], host_accession: str, host_offset: int = 0) -> Path:
    """``host_models/lifted.tsv``: every host transcript in the placed span, the lifted ones with both coordinates, whatever the gate said."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(LIFTED_COLUMNS)
        for model in models:
            writer.writerow(_row(model, host_accession, host_offset, LIFTED_COLUMNS))
    return path


def write_gff3(path: Path, record_id: str, length: int, models: Sequence[LiftedModel]) -> Path:
    """``host_models/host_models.gff3``: the intact lifted models in the input's coordinates (a ``gene``, an ``mRNA`` and the ``CDS`` lines of each
    transcript, one ``ID`` for the lines of a protein), the format ``--host-models FILE`` reads. The gene of several transcripts spans them all."""
    intact = [m for m in models if m.intact and m.candidate is not None]
    by_gene: dict[str, list[LiftedModel]] = {}
    for model in intact:
        by_gene.setdefault(model.candidate.gene_id, []).append(model)  # type: ignore[union-attr]
    lines = ["##gff-version 3", f"##sequence-region {record_id} 1 {length}"]
    for index, (gene_id, members) in enumerate(sorted(by_gene.items(), key=lambda item: min(m.candidate.start for m in item[1] if m.candidate)), start=1):  # type: ignore[union-attr]
        candidates = [m.candidate for m in members if m.candidate is not None]
        start, end, strand = min(c.start for c in candidates), max(c.end for c in candidates), candidates[0].strand
        sign = "+" if strand == 1 else "-"
        gene_key = f"hostgene{index:05d}"
        first = members[0]
        lines.append(
            f"{record_id}\t{GFF3_SOURCE}\tgene\t{start}\t{end}\t.\t{sign}\t.\tID={gene_key};locus_tag={gff3_attribute_value(first.transcript.locus_tag or gene_id)}"
        )
        for member in members:
            candidate = member.candidate
            assert candidate is not None
            mrna = f"{gene_key}_{gff3_attribute_value(candidate.candidate_id)}"
            extra = f";protein_id={gff3_attribute_value(member.transcript.protein_id)}" if member.transcript.protein_id else ""
            flags = f";flags={','.join(member.flags)}" if member.flags else ""
            source = candidate.attributes.get("host_source", "")
            lines.append(f"{record_id}\t{GFF3_SOURCE}\tmRNA\t{candidate.start}\t{candidate.end}\t.\t{sign}\t.\tID={mrna};Parent={gene_key}")
            order = list(candidate.segments) if strand == 1 else list(reversed(candidate.segments))
            for part in order:
                lines.append(
                    f"{record_id}\t{GFF3_SOURCE}\tCDS\t{part.start}\t{part.end}\t.\t{sign}\t{part.phase or 0}\tID={mrna}_CDS;Parent={mrna};host_source={source}{extra}{flags}"
                )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

