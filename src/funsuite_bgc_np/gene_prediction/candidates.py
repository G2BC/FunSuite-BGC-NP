"""Candidate gene models: what a Gene Prediction predictor proposed, before the intact-model gate (T549, ``docs/gene_prediction.md`` §4.2).

A predictor (geneML, Tiberius, ...) writes its own GFF3. The runners of Gene Prediction keep that file unchanged under ``raw/<tool>/``,
make a **normalised copy** of it (:func:`normalise_gff3`) and read the copy with FunSuite's own GFF3 reader
(``consolidation.genome_io.read_gff3_gene_models``, the reader every FASTA + GFF3 input goes through) into
:class:`GeneCandidate` objects, **one per transcript**: the gate (T551) chooses between a gene's transcripts and between the
tools' proposals, so nothing is chosen here.

The normalisation changes the syntax of the file and nothing it says:

* an attribute name a predictor wrote that GFF3 does not allow is renamed (geneML writes ``TranscriptVariant``: GFF3 reserves the
  capitalised names for the specification's own attributes, so the copy has ``transcript_variant``);
* the ``CDS`` lines of one transcript get one ``ID`` (``<transcript>_CDS``). Both predictors number the parts of a CDS
  (``GML000001_mRNA1_CDS1``, ``g1_t1.CDS.1``), and FunSuite's reader, as GFF3 v1.26 and ``seqret`` do, takes the lines that share an ``ID``
  for one CDS and the lines of different ``ID`` for different ones (T409): read as written, every exon of a spliced gene would be a
  protein of its own.

Coordinates stay the file's: 1-based inclusive on the one input sequence (strand ``1`` / ``-1``). A candidate carries the tool's
own value where the tool gave one (geneML's transcript score is column 6 of its ``mRNA`` line; Tiberius gives none: ``None``).
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..consolidation.genome_io import Gff3GeneModels
from ..consolidation.models import heuristic_method

#: The ``method`` of the normalised copy of a predictor's GFF3 (a FunSuite rule on the syntax, not an upstream value).
NORMALISE_METHOD = heuristic_method("gene-prediction-gff3-normalise")

#: The columns of ``candidates/<tool>.tsv``, in order.
CANDIDATE_TSV_COLUMNS = (
    "tool",
    "method",
    "candidate_id",
    "gene_id",
    "seqid",
    "start",
    "end",
    "strand",
    "score",
    "segments",
    "attributes",
)


class CandidateError(RuntimeError):
    """A predictor's GFF3 cannot be read as gene models (a CDS with no transcript, no strand, outside the sequence ...)."""


@dataclass(frozen=True)
class CandidateSegment:
    """One CDS part of a candidate: 1-based inclusive coordinates on the input sequence and the GFF3 phase the tool wrote (``None``: none)."""

    start: int
    end: int
    phase: int | None = None


@dataclass(frozen=True)
class GeneCandidate:
    """One transcript a predictor proposed, as the predictor wrote it.

    ``candidate_id`` is the transcript's id in the tool's own file and ``gene_id`` its gene's. ``segments`` are the CDS parts in
    ascending order whatever the strand; ``start`` and ``end`` span them. ``score`` is the tool's transcript score (``None``: the tool
    gives none). ``attributes`` holds the tool's other attributes of the transcript that the run keeps (geneML's
    ``transcript_variant``). ``protein`` is the tool's own translation of the transcript where it wrote one (``None``: not recorded);
    the gate derives its own. ``method`` is ``upstream:<tool>@<version>``.
    """

    tool: str
    method: str
    candidate_id: str
    gene_id: str
    seqid: str
    start: int
    end: int
    strand: int
    segments: tuple[CandidateSegment, ...]
    score: float | None = None
    attributes: Mapping[str, str] = field(default_factory=dict, compare=True)
    protein: str | None = field(default=None, repr=False)

    @property
    def cds_length(self) -> int:
        """The summed length of the CDS parts."""
        return sum(part.end - part.start + 1 for part in self.segments)


# ---------------------------------------------------------------------------------------------
# The normalised copy
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class NormalisedGff3:
    """The result of :func:`normalise_gff3`: where the copy is and the transcript scores that were read from the tool's file
    (column 6 of the ``mRNA`` lines; a transcript whose column is ``.`` has none)."""

    path: Path
    scores: Mapping[str, float]
    renamed_attributes: int
    shared_cds_ids: int


def _split_attributes(column: str) -> list[tuple[str, str]]:
    """The ``key=value`` pairs of column 9 in file order (a piece with no ``=`` keeps an empty key and its text as the value)."""
    pairs: list[tuple[str, str]] = []
    for piece in column.split(";"):
        if not piece:
            continue
        key, separator, value = piece.partition("=")
        pairs.append((key, value) if separator else ("", piece))
    return pairs


def _join_attributes(pairs: Iterable[tuple[str, str]]) -> str:
    return ";".join(f"{key}={value}" if key else value for key, value in pairs)


def normalise_gff3(
    raw: Path, normalised: Path, *, rename: Mapping[str, str] | None = None, tool: str = "the predictor"
) -> NormalisedGff3:
    """Write the normalised copy of ``raw`` (see the module docstring) and return what was read on the way.

    ``rename`` maps an attribute name the tool wrote to the name the copy uses. Everything else, comments and column values
    included, is copied byte for byte. A ``CDS`` line with no ``Parent`` cannot be given a transcript's ``ID`` and is an error
    (:class:`CandidateError`): the file is not gene models.
    """
    rename = dict(rename or {})
    scores: dict[str, float] = {}
    renamed = 0
    shared = 0
    lines: list[str] = []
    with open(raw, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            text = line.rstrip("\n")
            if not text.strip() or text.startswith("#"):
                lines.append(text)
                continue
            columns = text.split("\t")
            if len(columns) < 9:
                lines.append(text)
                continue
            pairs = _split_attributes(columns[8])
            changed = False
            for index, (key, value) in enumerate(pairs):
                if key in rename:
                    pairs[index] = (rename[key], value)
                    renamed += 1
                    changed = True
            feature = columns[2]
            attrs = dict(pairs)
            if feature == "mRNA" and "ID" in attrs:
                try:
                    scores[attrs["ID"]] = float(columns[5])
                except ValueError:
                    pass  # "." = the tool gives no score
            if feature == "CDS":
                parent = attrs.get("Parent", "").split(",")[0]
                if not parent:
                    raise CandidateError(f"{raw}:{number}: a CDS line of {tool} has no Parent transcript")
                shared_id = f"{parent}_CDS"
                pairs = [(key, shared_id if key == "ID" else value) for key, value in pairs]
                if not any(key == "ID" for key, _ in pairs):
                    pairs.insert(0, ("ID", shared_id))
                shared += 1
                changed = True
            if changed:
                columns[8] = _join_attributes(pairs)
            lines.append("\t".join(columns))
    normalised.parent.mkdir(parents=True, exist_ok=True)
    normalised.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return NormalisedGff3(path=normalised, scores=scores, renamed_attributes=renamed, shared_cds_ids=shared)


# ---------------------------------------------------------------------------------------------
# Reading the candidates
# ---------------------------------------------------------------------------------------------


def gene_line_count(models: Gff3GeneModels) -> int:
    """How many ``gene`` lines the GFF3 has (a gene with no CDS is counted: the log of a tool counts genes the same way)."""
    return sum(1 for line in models.parents.values() if line.feat_type == "gene")


def candidates_from_models(
    models: Gff3GeneModels,
    *,
    tool: str,
    method: str,
    seqid: str,
    length: int,
    source: Path,
    scores: Mapping[str, float] | None = None,
    proteins: Mapping[str, str] | None = None,
    keep_attributes: Sequence[str] = (),
) -> list[GeneCandidate]:
    """The transcripts of a normalised GFF3 read by ``genome_io.read_gff3_gene_models``, one :class:`GeneCandidate` each, in file order.

    ``cds_groups`` are the transcripts (after :func:`normalise_gff3`). Every CDS must lie on ``seqid`` (the one input sequence) within
    ``1..length``, have one strand (``+`` or ``-``) and point to an ``mRNA`` line of the file with a ``Parent`` gene; anything else is a
    :class:`CandidateError` naming the transcript: a predictor's output that is not gene models on this input is never repaired or
    guessed. ``keep_attributes`` names the attributes of the ``mRNA`` line that the candidate keeps (whole, as written). ``source`` is
    the file, for the messages.
    """
    scores = scores or {}
    proteins = proteins or {}
    found: list[GeneCandidate] = []
    seen: set[str] = set()
    for parts in models.cds_groups.values():
        first = parts[0]
        transcript_id = first.attrs.get("Parent", [None])[0]
        if not transcript_id or transcript_id not in models.parents:
            raise CandidateError(f"{source}: a CDS of {tool} at {first.seqid}:{first.start}-{first.end} has no transcript line to point to")
        transcript = models.parents[transcript_id]
        if transcript_id in seen:
            raise CandidateError(f"{source}: the transcript {transcript_id} of {tool} has CDS lines under more than one ID")
        seen.add(transcript_id)
        gene_id = transcript.attrs.get("Parent", [None])[0]
        if not gene_id or gene_id not in models.parents:
            raise CandidateError(f"{source}: the transcript {transcript_id} of {tool} has no gene line to point to")
        strands = {part.strand for part in parts}
        if len(strands) != 1 or strands == {0}:
            raise CandidateError(f"{source}: the transcript {transcript_id} of {tool} has no single strand (+ or -) on its CDS lines")
        wrong = sorted({part.seqid for part in parts if part.seqid != seqid})
        if wrong:
            raise CandidateError(
                f"{source}: the transcript {transcript_id} of {tool} lies on {wrong[0]!r}, not on the input sequence {seqid!r}"
            )
        ordered = sorted(parts, key=lambda part: part.start)
        if ordered[0].start < 1 or ordered[-1].end > length:
            raise CandidateError(
                f"{source}: the transcript {transcript_id} of {tool} spans {ordered[0].start}-{ordered[-1].end}, outside the input's 1-{length:,}"
            )
        for before, after in zip(ordered, ordered[1:], strict=False):
            if after.start <= before.end:
                raise CandidateError(f"{source}: the CDS parts of {transcript_id} ({tool}) overlap")
        found.append(
            GeneCandidate(
                tool=tool,
                method=method,
                candidate_id=transcript_id,
                gene_id=gene_id,
                seqid=seqid,
                start=ordered[0].start,
                end=ordered[-1].end,
                strand=first.strand,
                segments=tuple(CandidateSegment(part.start, part.end, part.phase) for part in ordered),
                score=scores.get(transcript_id),
                attributes={name: transcript.texts[name] for name in keep_attributes if name in transcript.texts},
                protein=proteins.get(transcript_id),
            )
        )
    return found


# ---------------------------------------------------------------------------------------------
# The candidates table
# ---------------------------------------------------------------------------------------------


def segments_text(candidate: GeneCandidate) -> str:
    """``63-821:0,943-2418:0``: the CDS parts, ascending, each with its phase (``.``: none)."""
    return ",".join(f"{part.start}-{part.end}:{'.' if part.phase is None else part.phase}" for part in candidate.segments)


def write_candidates_tsv(candidates: Iterable[GeneCandidate], path: Path) -> Path:
    """Write ``candidates`` to a tab-separated file with the columns :data:`CANDIDATE_TSV_COLUMNS` (deterministic: file order)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(CANDIDATE_TSV_COLUMNS)
        for candidate in candidates:
            writer.writerow(
                [
                    candidate.tool,
                    candidate.method,
                    candidate.candidate_id,
                    candidate.gene_id,
                    candidate.seqid,
                    candidate.start,
                    candidate.end,
                    "+" if candidate.strand == 1 else "-",
                    "" if candidate.score is None else f"{candidate.score:.3f}",
                    segments_text(candidate),
                    ";".join(f"{key}={value}" for key, value in sorted(candidate.attributes.items())),
                ]
            )
    return path
