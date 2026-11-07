"""Gene Prediction's input guard: exactly one small genomic sequence per file (T546, ``docs/gene_prediction.md`` §2).

Gene prediction enters FunSuite as opt-in Gene Prediction (board decision 65, the user's answers of 2026-10-29). It predicts the
protein-coding genes of **one small genomic sequence per input file**, typically one Starship exported by Starbase, and it
never accepts a whole genome or a file that holds more than one sequence. This module is the one place those rules are
enforced; every path (CLI, Snakemake, web) asks it before any predictor runs.

:func:`check_single_sequence_input` is pure: it reads the input and returns a :class:`GuardResult`, it writes nothing and
starts nothing. A refusal is data (:class:`GuardRefusal`), so a caller can show every reason at once; each one names the
file, the value measured, the limit and the option that changes it (or says that none does).

The rules (``docs/gene_prediction.md`` §2; T542 D1-D6 decided on 2026-10-29):

* the input is a sample folder holding **exactly one** candidate sequence file, or one file named by ``--assembly``; the
  first-file pick of ``consolidation.genome_io._search_folder_for_sources`` is never used;
* the file is a GenBank file (``.gbk``, ``.gbff``, ``.genbank``) or a FASTA file (``.fasta``, ``.fa``, ``.fna``) with
  **exactly one record**;
* ``1 <= length <= max_sequence_bp`` (``TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]``, 1,192,580 bp, set by
  ``--max-sequence-bp``); there is no hard ceiling above the limit that is used;
* the alphabet is IUPAC DNA (A, C, G, T, N and the ambiguity codes), case ignored, and at least one A, C, G or T; the
  sequence is uppercased before any predictor reads it (Vipsania reads lowercase as repeats, and Starbase's case is not
  masking);
* an input that already carries gene models (a GenBank with ``gene``, ``mRNA`` or ``CDS`` features, a GFF3 beside the FASTA)
  is refused: the input's identities and the predicted genes are never mixed (decision 34, T542 D3).

The value of ``max_sequence_bp`` that was used is part of the result, so the report can record it.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import UndefinedSequenceError
from Bio.SeqRecord import SeqRecord

from ..consolidation.genome_io import (
    FASTA_EXTS,
    GENBANK_EXTS,
    GENE_MODEL_FEATURE_TYPES,
    GFF_EXTS,
    extract_taxonomic_metadata,
)

#: The ``method`` of a value this guard decides (a FunSuite rule, not an upstream tool's value).
GUARD_METHOD = "funsuite-heuristic:gene-prediction-input-guard"

#: IUPAC DNA: A, C, G, T, N and the ambiguity codes (R, Y, S, W, K, M, B, D, H, V). RNA's U is not DNA and is refused.
IUPAC_DNA = frozenset("ACGTRYSWKMBDHVN")
_NOT_IUPAC_DNA = re.compile("[^ACGTRYSWKMBDHVN]")
#: Letters that are an amino acid and no IUPAC DNA code (nor RNA's U): a sequence with one is a protein.
_PROTEIN_ONLY_LETTERS = frozenset("EFIJLOPQXZ")

#: The option that sets the length limit, named by the refusal of a longer sequence.
MAX_SEQUENCE_OPTION = "--max-sequence-bp"
#: The option that names the one file to read in a folder that holds several (or none).
ASSEMBLY_OPTION = "--assembly"

#: The codes of :attr:`GuardRefusal.code`, one per rule.
REFUSAL_CODES = (
    "not_found",
    "no_sequence_file",
    "several_sequence_files",
    "unknown_format",
    "unreadable",
    "record_count",
    "no_sequence",
    "empty_sequence",
    "too_long",
    "alphabet",
    "no_nucleotide",
    "existing_gene_models",
)

_NO_OPTION = "no option changes this rule"
_FILE_CHUNK = 1 << 20


@dataclass(frozen=True)
class GuardRefusal:
    """One reason the input is refused: the rule, the file, the value measured, the limit and the option that changes it."""

    code: str
    path: Path
    measured: str
    limit: str
    option: str | None
    message: str


@dataclass(frozen=True)
class GuardResult:
    """What the guard found: an accepted input (no refusal) or the list of reasons it was refused.

    ``sequence`` (uppercased) and ``sequence_sha256`` are set only for an accepted input; ``file_sha256`` is the sha256 of the
    input file's bytes (what a later step compares to know that the input changed). ``organism`` holds the organism fields as
    ``consolidation.genome_io.extract_taxonomic_metadata`` reads them (a FASTA gives ``None`` and an empty lineage: nothing is
    taken from a header). ``max_sequence_bp`` is the limit that was applied, for the report.
    """

    given: Path
    max_sequence_bp: int
    refusals: tuple[GuardRefusal, ...]
    sequence_file: Path | None = None
    file_format: str | None = None
    record_id: str | None = None
    length: int | None = None
    sequence: str | None = field(default=None, repr=False)
    sequence_sha256: str | None = None
    file_sha256: str | None = None
    organism: dict[str, Any] | None = None
    #: How many bases are an ambiguity code or N (not A, C, G or T) in an accepted sequence.
    non_acgt_bp: int | None = None
    method: str = GUARD_METHOD

    @property
    def accepted(self) -> bool:
        return not self.refusals

    def messages(self) -> list[str]:
        """The refusals as sentences, one per reason."""
        return [refusal.message for refusal in self.refusals]


def _refusal(code: str, path: Path, what: str, measured: str, limit: str, option: str | None) -> GuardRefusal:
    """A refusal whose message names the file, the value measured, the limit and the option (or that no option exists)."""
    option_text = f"option: {option}" if option else _NO_OPTION
    message = f"{path}: {what}. Measured: {measured}. Limit: {limit}. {option_text[0].upper()}{option_text[1:]}."
    return GuardRefusal(code=code, path=path, measured=measured, limit=limit, option=option, message=message)


def _suffix(path: Path) -> str:
    return path.suffix.lower()


def _format_of(path: Path) -> str | None:
    """``genbank`` or ``fasta`` by the extension (as the pipeline's genome readers decide), else ``None``."""
    if _suffix(path) in GENBANK_EXTS:
        return "genbank"
    if _suffix(path) in FASTA_EXTS:
        return "fasta"
    return None


def _names(files: Iterable[Path], shown: int = 4) -> str:
    names = [file.name for file in files]
    listed = ", ".join(names[:shown])
    return f"{len(names)} files ({listed}{', ...' if len(names) > shown else ''})"


def _folder_files(folder: Path) -> tuple[list[Path], list[Path]]:
    """The candidate sequence files and the GFF3 files directly inside ``folder`` (not its subfolders), by name."""
    sequences: list[Path] = []
    annotations: list[Path] = []
    for item in sorted(folder.iterdir(), key=lambda p: p.name):
        if not item.is_file():
            continue
        if _suffix(item) in GENBANK_EXTS or _suffix(item) in FASTA_EXTS:
            sequences.append(item)
        elif _suffix(item) in GFF_EXTS:
            annotations.append(item)
    return sequences, annotations


def _gff_beside(file: Path) -> list[Path]:
    """The GFF3 files that share ``file``'s name (``genome.fasta`` and ``genome.gff3``) in its folder."""
    stem = file.stem.lower()
    return sorted(
        (item for item in file.parent.iterdir() if item.is_file() and _suffix(item) in GFF_EXTS and item.stem.lower() == stem),
        key=lambda p: p.name,
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_FILE_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_records(path: Path, file_format: str) -> tuple[SeqRecord | None, list[tuple[str, int]]]:
    """The first record of ``path`` and the ``(id, length)`` of every record, read lazily (a whole genome is never held)."""
    first: SeqRecord | None = None
    seen: list[tuple[str, int]] = []
    with path.open("r", encoding="utf-8") as handle:
        for record in SeqIO.parse(handle, file_format):
            if first is None:
                first = record
            seen.append((record.id, len(record)))
    return first, seen


def _alphabet_hint(offending: set[str]) -> str:
    """A few words on what the characters outside IUPAC DNA look like: a protein sequence, or RNA."""
    if offending & _PROTEIN_ONLY_LETTERS:
        return " (letters such as " + repr(sorted(offending & _PROTEIN_ONLY_LETTERS)[0]) + " are amino acids; Gene Prediction reads nucleotide sequences)"
    if offending == {"U"}:
        return " (U is RNA; Gene Prediction reads DNA)"
    return ""


def _gene_model_counts(record: SeqRecord) -> Counter[str]:
    return Counter(feature.type for feature in record.features if feature.type in GENE_MODEL_FEATURE_TYPES)


def check_single_sequence_input(path: str | Path, max_sequence_bp: int) -> GuardResult:
    """Check that ``path`` is exactly one small genomic sequence that Gene Prediction may predict genes on.

    ``path`` is a sample folder (exactly one GenBank or FASTA file in it) or one file (``--assembly``). ``max_sequence_bp``
    is the longest sequence accepted (``TOOL_DEFAULTS["gene_prediction"]["max_sequence_bp"]`` unless the caller set another).
    The result lists every reason the input is refused, or holds the uppercased sequence, its sha256, the record id and the
    organism fields. A ``max_sequence_bp`` below 1 is a caller error (``ValueError``), not a refusal of the input.
    """
    if isinstance(max_sequence_bp, bool) or not isinstance(max_sequence_bp, int) or max_sequence_bp < 1:
        raise ValueError(f"max_sequence_bp must be a whole number of bp, 1 or more, got {max_sequence_bp!r}")
    given = Path(path).expanduser()

    def refused(*refusals: GuardRefusal, **found: Any) -> GuardResult:
        return GuardResult(given=given, max_sequence_bp=max_sequence_bp, refusals=refusals, **found)

    if not given.exists():
        return refused(
            _refusal(
                "not_found",
                given,
                "does not exist",
                "no such file or folder",
                "an existing sample folder with one GenBank or FASTA file, or the file itself",
                ASSEMBLY_OPTION + " FILE names the file",
            )
        )

    # 1. The one sequence file: the file itself, or the single candidate of a sample folder.
    gene_files: list[Path] = []
    if given.is_dir():
        candidates, annotations = _folder_files(given)
        gene_files = annotations
        if not candidates:
            return refused(
                _refusal(
                    "no_sequence_file",
                    given,
                    "no sequence file in the folder",
                    "0 GenBank or FASTA files",
                    f"exactly 1 file ({', '.join(GENBANK_EXTS + FASTA_EXTS)})",
                    ASSEMBLY_OPTION + " FILE names the file",
                ),
                *_gene_file_refusals(given, annotations),
            )
        if len(candidates) > 1:
            return refused(
                _refusal(
                    "several_sequence_files",
                    given,
                    "more than one sequence file in the folder, and Gene Prediction does not pick the first",
                    _names(candidates),
                    "exactly 1 sequence file per sample folder",
                    ASSEMBLY_OPTION + " FILE names the one to read",
                ),
                *_gene_file_refusals(given, annotations),
            )
        sequence_file = candidates[0]
    else:
        sequence_file = given
        gene_files = _gff_beside(sequence_file)

    file_format = _format_of(sequence_file)
    if file_format is None:
        return refused(
            _refusal(
                "unknown_format",
                sequence_file,
                f"the extension {sequence_file.suffix!r} is neither GenBank nor FASTA",
                f"extension {sequence_file.suffix or '(none)'}",
                f"GenBank ({', '.join(GENBANK_EXTS)}) or FASTA ({', '.join(FASTA_EXTS)})",
                None,
            ),
            *_gene_file_refusals(sequence_file, gene_files),
            sequence_file=sequence_file,
        )

    # 2. Exactly one record. A GenBank or FASTA file is read lazily so that a whole genome costs a count, not its memory.
    try:
        first, seen = _read_records(sequence_file, file_format)
    except Exception as exc:  # Biopython's parsers raise whatever a malformed text trips (ValueError, KeyError, ...)
        return refused(
            _refusal(
                "unreadable",
                sequence_file,
                f"cannot be read as {file_format}: {type(exc).__name__}: {exc}",
                "unreadable",
                f"a well-formed {file_format} file",
                None,
            ),
            sequence_file=sequence_file,
            file_format=file_format,
        )
    if len(seen) != 1 or first is None:
        total = sum(length for _, length in seen)
        listed = ", ".join(record_id for record_id, _ in seen[:3]) + (", ..." if len(seen) > 3 else "")
        measured = (
            "0 records"
            if not seen
            else f"{len(seen)} records ({listed}; {total:,} bp in all)"
        )
        return refused(
            _refusal(
                "record_count",
                sequence_file,
                (
                    f"no {file_format} record was found"
                    if not seen
                    else "Gene Prediction predicts genes on one small sequence per file; a whole genome or a file with more than one "
                    "sequence is never accepted"
                ),
                measured,
                "exactly 1 record",
                None,
            ),
            *_gene_file_refusals(sequence_file, gene_files),
            sequence_file=sequence_file,
            file_format=file_format,
        )

    # 3. The one record: sequence present, length, alphabet and gene models. These are independent, so every reason is listed.
    record_id = first.id
    refusals: list[GuardRefusal] = []
    sequence: str | None
    try:
        sequence = str(first.seq).upper()
    except UndefinedSequenceError:  # a GenBank record with no ORIGIN section
        sequence = None
    length = len(first)
    if sequence is None:
        refusals.append(
            _refusal(
                "no_sequence",
                sequence_file,
                f"record {record_id} has no sequence data (a GenBank record needs an ORIGIN section)",
                "no sequence data",
                f"1 to {max_sequence_bp:,} bp",
                None,
            )
        )
    else:
        if length < 1:
            refusals.append(
                _refusal(
                    "empty_sequence",
                    sequence_file,
                    f"record {record_id} holds no nucleotides",
                    "0 bp",
                    f"1 to {max_sequence_bp:,} bp",
                    None,
                )
            )
        elif length > max_sequence_bp:
            refusals.append(
                _refusal(
                    "too_long",
                    sequence_file,
                    f"record {record_id} is longer than Gene Prediction accepts",
                    f"{length:,} bp",
                    f"{max_sequence_bp:,} bp at most (1.5 x the largest Starship, unless set otherwise)",
                    f"{MAX_SEQUENCE_OPTION} N sets another limit",
                )
            )
        where = _NOT_IUPAC_DNA.search(sequence)
        if where is not None:
            offending = _NOT_IUPAC_DNA.findall(sequence)
            refusals.append(
                _refusal(
                    "alphabet",
                    sequence_file,
                    f"record {record_id} has characters outside IUPAC DNA{_alphabet_hint(set(offending))}",
                    f"{len(offending):,} character(s), the first {where.group()!r} at position {where.start() + 1:,}",
                    "IUPAC DNA only (A, C, G, T, N and R, Y, S, W, K, M, B, D, H, V), case ignored",
                    None,
                )
            )
        elif length >= 1 and not set(sequence) & set("ACGT"):
            refusals.append(
                _refusal(
                    "no_nucleotide",
                    sequence_file,
                    f"record {record_id} has no A, C, G or T",
                    f"{length:,} characters, all ambiguity codes or N",
                    "at least one A, C, G or T",
                    None,
                )
            )

    counts = _gene_model_counts(first)
    if counts:
        listed = ", ".join(f"{counts[kind]} {kind}" for kind in ("gene", "mRNA", "CDS") if counts[kind])
        refusals.append(
            _refusal(
                "existing_gene_models",
                sequence_file,
                f"record {record_id} already carries gene models; Gene Prediction predicts the genes and never mixes them with an input's own",
                f"{listed} feature(s)",
                "a sequence without gene, mRNA or CDS features",
                None,
            )
        )
    refusals.extend(_gene_file_refusals(sequence_file, gene_files))

    found: dict[str, Any] = {
        "sequence_file": sequence_file,
        "file_format": file_format,
        "record_id": record_id,
        "length": length,
    }
    if refusals:
        return refused(*refusals, **found)

    assert sequence is not None
    return GuardResult(
        given=given,
        max_sequence_bp=max_sequence_bp,
        refusals=(),
        sequence=sequence,
        sequence_sha256=hashlib.sha256(sequence.encode("ascii")).hexdigest(),
        file_sha256=_file_sha256(sequence_file),
        organism=extract_taxonomic_metadata({record_id: first}),
        non_acgt_bp=sum(1 for base in sequence if base not in "ACGT"),
        **found,
    )


def _gene_file_refusals(where: Path, gff_files: list[Path]) -> list[GuardRefusal]:
    """The refusal of a GFF3 beside the sequence: the input already carries gene models (T542 D3)."""
    if not gff_files:
        return []
    return [
        _refusal(
            "existing_gene_models",
            where,
            "a GFF3 file sits beside the sequence, so the input already carries gene models; Gene Prediction predicts the genes and "
            "never mixes them with an input's own",
            _names(gff_files),
            "no GFF3 file beside the sequence",
            None,
        )
    ]
