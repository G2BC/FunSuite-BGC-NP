"""MetaEuk's protein evidence as Gene Prediction uses it (T563): the reading of MetaEuk's own outputs, the pre-selection of OrthoDB proteins for
miniprot, and the evidence track for EVidenceModeler. Pure functions over text and files; nothing here starts a process
(:mod:`.metaeuk` does).

**What MetaEuk is in Gene Prediction** (board decision 65, T561 N5 = A, decided 2026-10-29): a protein search over all the evidence (the light set
and the OrthoDB v13.0 Pezizomycotina partition, T562) on the one guarded sequence. Its hits choose the OrthoDB proteins that miniprot
aligns (the light set is aligned in full), and its predictions enter EVM as a protein-evidence track. **MetaEuk never calls a lesion and its
models are never written as genes**: nothing in this module makes a candidate, a gene or a flag. A MetaEuk model chains stop-to-stop
fragments with a minimal intron, so it cannot chain across a 1-2 nt frameshift or an in-frame stop; a lesion call is miniprot's (T558).

**The vocabulary of MetaEuk** (README of the release ``7-bba0d80``, "Terminology"): a **call** (a *TCS*) is the optimal set of exons of one
target (T) on one contig (C) and strand (S); after ``reduceredundancy`` the representative call of a group of calls that share an exon is a
**prediction**. The pre-selection uses every call (each target that has an exon set on the sequence), the EVM track uses the predictions.

**The header** (``unitesetstofasta``, README "The MetaEuk header")::

    >T_acc|C_acc|S|bitscore|E-value|number_exons|low_coord|high_coord|exon1|exon2|...
    exon: low[taken_low]:high[taken_high]:nucleotide_length[taken_nucleotide_length]

with 0-based inclusive coordinates; the exons are listed in transcript order (descending coordinates on the minus strand); the coordinates in
square brackets are the codons taken when two exons overlap by a few target residues. MetaEuk's own GFF is 1-based inclusive with the ``CDS``
lines at the taken coordinates and each exon's bit score in column 6. FunSuite reads the header and the GFF and requires that they agree
exactly (:func:`attach_cds_scores`), so a coordinate is never converted on trust.

**Predictions and groups do not always list the same representatives** (found on a real Starship, T563; ``reduceredundancy.cpp`` of the release): the groups file
(``groupstoacc``) lists every cluster of calls that share an exon, while the predictions it writes, by default (``--overlap 0``), leave out each representative that
overlaps a representative with a better combined E-value on the same strand (``excludeSameStrandOverlaps``; an E-value tie, such as two E-values that underflow to 0, is
broken by the lower start coordinate, so the better *bit score* can lose). The calls of such a group are still calls, so the pre-selection keeps them; the representative is
a **suppressed representative**, reported with the prediction that suppressed it and never written to the track. ``--overlap 1`` keeps them all
(``TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"]``, **on** since T578, the user's decision of 2026-10-30: the best-scoring model of the first
Starship searched was a suppressed representative; off is MetaEuk's default settings, T561 N5, and then a suppressed representative is accepted and recorded).

**The EVM track** is EVM's spliced-alignment GFF3 for the evidence class ``PROTEIN`` (the wiki of EVidenceModeler 2.1.0, "example of spliced
alignment gff3 formatting", and ``EvmUtils/misc/miniprot_GFF_2_EVM_alignment_GFF3.py``): one row per aligned segment, ``nucleotide_to_protein_match``
in column 3, the evidence type in column 2 (the name the weights file uses: :data:`EVM_PROTEIN_SOURCE`), the segments of one chain sharing
``ID`` and no parent line. ``evidence_modeler.pl`` of the release reads only the evidence type (column 2), the coordinates, the strand and
``ID=``/``Target=``/``Parent=`` of the attributes (``parse_evidence_chains``, read at the tag); column 6 is not used. Column 6 here is MetaEuk's bit
score of the exon, unchanged. **MetaEuk reports no coordinates on the target**, so ``Target=`` holds the accession alone (EVM takes the first
word; the GFF3 specification asks for the target's start and end as well): FunSuite does not invent them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import quote

#: The evidence type of MetaEuk's predictions in EVM's inputs (column 2 of the track, and the second column of a ``PROTEIN`` line of the weights
#: file, which T559 writes). The suffix is the convention of EVM's own converter for miniprot (``miniprot_protAln``).
EVM_PROTEIN_SOURCE = "metaeuk_protAln"
#: Column 3 of every row of the track (a spliced protein alignment in the sense of EVM's wiki).
EVM_PROTEIN_FEATURE = "nucleotide_to_protein_match"

#: The two sets of the MetaEuk target database, as ``metaeuk createdb`` numbers its input FASTA files in the ``.lookup`` file (T562: the light set
#: first, the partition second). ``metaeuk.check_database_order`` verifies the order against the installed manifest.
LOOKUP_FILE_LIGHT_SET = 0
LOOKUP_FILE_ORTHODB = 1
SOURCE_LIGHT_SET = "light_set"
SOURCE_ORTHODB = "orthodb"
SOURCE_BY_LOOKUP_FILE = {LOOKUP_FILE_LIGHT_SET: SOURCE_LIGHT_SET, LOOKUP_FILE_ORTHODB: SOURCE_ORTHODB}

#: The columns of ``evidence/metaeuk_hits.tsv`` and of ``evidence/metaeuk_preselection.tsv``.
HITS_COLUMNS: tuple[str, ...] = (
    "contig",
    "start",
    "end",
    "strand",
    "target_id",
    "source",
    "set",
    "organism",
    "bitscore",
    "evalue",
    "exons",
    "group",
    "is_prediction",
    "group_written",
)
PRESELECTION_COLUMNS: tuple[str, ...] = ("target_id", "organism_id", "calls", "best_bitscore", "best_evalue", "is_prediction")


class EvidenceError(RuntimeError):
    """MetaEuk wrote something FunSuite cannot account for (a header it does not know, a GFF that disagrees with it, a call outside a group)."""


# ---------------------------------------------------------------------------------------------
# The header
# ---------------------------------------------------------------------------------------------

_HEADER = re.compile(
    r"^(?P<target>[^|\s]+)\|(?P<contig>[^|\s]+)\|(?P<strand>[+-])\|(?P<bits>\d+)\|(?P<evalue>[0-9.eE+-]+)\|(?P<exons>\d+)\|"
    r"(?P<low>\d+)\|(?P<high>\d+)\|(?P<parts>.+)$"
)
_EXON = re.compile(r"^(\d+)\[(\d+)\]:(\d+)\[(\d+)\]:(\d+)\[(\d+)\]$")


@dataclass(frozen=True)
class MetaeukExon:
    """One exon of a call, 1-based inclusive and ascending whatever the strand. ``start``/``end`` is the exon as MetaEuk reports it, ``cds_start``/
    ``cds_end`` the codons it takes (they differ where two exons overlap by a few target residues). ``score`` is MetaEuk's bit score of the exon
    (its GFF, column 6), ``None`` until :func:`attach_cds_scores` read it."""

    start: int
    end: int
    cds_start: int
    cds_end: int
    score: int | None = None


@dataclass(frozen=True)
class MetaeukCall:
    """One call (TCS) of MetaEuk: the exon set of ``target_id`` on ``contig`` and ``strand``. ``bitscore`` is an integer, as MetaEuk writes it,
    and ``evalue`` the text it wrote (``5.093e-104``, ``0``), so nothing is reformatted. ``low_coord`` is MetaEuk's own 0-based start of the
    span, the last part of the call's key (:attr:`key`); ``start``/``end`` the span 1-based inclusive. ``exons`` are in transcript order."""

    target_id: str
    contig: str
    strand: str
    bitscore: int
    evalue: str
    low_coord: int
    start: int
    end: int
    exons: tuple[MetaeukExon, ...]

    @property
    def key(self) -> str:
        """``T_acc|C_acc|S|low_coord``: MetaEuk's identifier of a call (README, "Creating a TSV map"; unique with ``--max-exon-sets 1``)."""
        return f"{self.target_id}|{self.contig}|{self.strand}|{self.low_coord}"

    @property
    def evalue_number(self) -> float:
        return float(self.evalue)


def parse_header(header: str) -> MetaeukCall:
    """Read one MetaEuk header (with or without the leading ``>``). A form other than the documented basic one (``--write-frag-coords`` and
    ``--len-scan-for-start`` change the exon fields) is an :class:`EvidenceError`, never a guess."""
    text = header[1:] if header.startswith(">") else header
    found = _HEADER.match(text.strip())
    if found is None:
        raise EvidenceError(f"not a MetaEuk header: {text[:200]!r}")
    strand = found["strand"]
    low_coord, high_coord = int(found["low"]), int(found["high"])
    if low_coord > high_coord:
        raise EvidenceError(f"MetaEuk header with low_coord {low_coord} above high_coord {high_coord}: {text[:200]!r}")
    parts = found["parts"].split("|")
    if len(parts) != int(found["exons"]):
        raise EvidenceError(f"MetaEuk header declares {found['exons']} exons but lists {len(parts)}: {text[:200]!r}")
    exons: list[MetaeukExon] = []
    for part in parts:
        match = _EXON.match(part)
        if match is None:
            raise EvidenceError(f"MetaEuk exon field {part!r} is not 'low[taken]:high[taken]:length[taken]': {text[:200]!r}")
        first, taken_first, last, taken_last, length, taken_length = (int(value) for value in match.groups())
        low, high = (first, last) if strand == "+" else (last, first)
        taken_low, taken_high = (taken_first, taken_last) if strand == "+" else (taken_last, taken_first)
        if not (low <= taken_low <= taken_high <= high) or high - low + 1 != length or taken_high - taken_low + 1 != taken_length:
            raise EvidenceError(f"MetaEuk exon field {part!r} is inconsistent (coordinates, taken coordinates and lengths): {text[:200]!r}")
        exons.append(MetaeukExon(start=low + 1, end=high + 1, cds_start=taken_low + 1, cds_end=taken_high + 1))
    span = (min(e.start for e in exons), max(e.end for e in exons))
    if (span[0] - 1, span[1] - 1) != (low_coord, high_coord):
        raise EvidenceError(f"MetaEuk header span {low_coord}-{high_coord} is not the span of its exons: {text[:200]!r}")
    return MetaeukCall(
        target_id=found["target"],
        contig=found["contig"],
        strand=strand,
        bitscore=int(found["bits"]),
        evalue=found["evalue"],
        low_coord=low_coord,
        start=span[0],
        end=span[1],
        exons=tuple(exons),
    )


@dataclass(frozen=True)
class MapLine:
    """A line of ``<output>.headersMap.tsv`` (``unitesetstofasta``): the call and MetaEuk's internal key of its target in the database
    (the first column of the ``.lookup`` file)."""

    target_key: int
    call: MetaeukCall


def read_headers_map(path: Path) -> list[MapLine]:
    """The calls of a ``headersMap.tsv`` file in MetaEuk's order. The format (read from a real run of 7.bba0d80) is six tab-separated fields,
    ``<contig key> <low><strand><length> <contig set> <target key> <strand code> <header>``; the header is the last and the target key the fourth."""
    lines: list[MapLine] = []
    with open(path, encoding="utf-8") as handle:
        for number, raw in enumerate(handle, start=1):
            raw = raw.rstrip("\n")
            if not raw:
                continue
            fields = raw.split("\t")
            if len(fields) != 6 or not fields[3].isdigit():
                raise EvidenceError(f"{path.name} line {number}: expected 6 tab-separated fields with the target key fourth, got {len(fields)}")
            lines.append(MapLine(target_key=int(fields[3]), call=parse_header(fields[5])))
    return lines


def read_groups(path: Path) -> dict[str, tuple[str, ...]]:
    """``{representative key: member keys}`` of ``groups.tsv`` (``metaeuk groupstoacc``: ``rep<TAB>member``, a representative maps to itself).
    Members keep MetaEuk's order."""
    groups: dict[str, list[str]] = {}
    with open(path, encoding="utf-8") as handle:
        for number, raw in enumerate(handle, start=1):
            raw = raw.rstrip("\n")
            if not raw:
                continue
            fields = raw.split("\t")
            if len(fields) != 2:
                raise EvidenceError(f"{path.name} line {number}: expected 2 tab-separated fields, got {len(fields)}")
            groups.setdefault(fields[0], []).append(fields[1])
    return {rep: tuple(members) for rep, members in groups.items()}


# ---------------------------------------------------------------------------------------------
# MetaEuk's GFF (the exon bit scores) and its agreement with the headers
# ---------------------------------------------------------------------------------------------

_CDS_ID = re.compile(r"(?:^|;)TCS_ID=(?P<key>[^;]+)_CDS_(?P<index>\d+)(?:;|$)")


def read_cds_rows(path: Path) -> dict[str, list[tuple[int, int, int, int, str]]]:
    """The ``CDS`` lines of MetaEuk's GFF by call key: ``{key: [(index, start, end, score, contig)]}`` sorted by the exon index of ``TCS_ID``
    (``..._CDS_<i>``, the exon's place in transcript order). A ``CDS`` line without that attribute is an :class:`EvidenceError`."""
    rows: dict[str, list[tuple[int, int, int, int, str]]] = {}
    with open(path, encoding="utf-8") as handle:
        for number, raw in enumerate(handle, start=1):
            raw = raw.rstrip("\n")
            if not raw or raw.startswith("#"):
                continue
            fields = raw.split("\t")
            if len(fields) != 9:
                raise EvidenceError(f"{path.name} line {number}: a GFF line has 9 fields, this one {len(fields)}")
            if fields[2] != "CDS":
                continue
            match = _CDS_ID.search(fields[8])
            if match is None:
                raise EvidenceError(f"{path.name} line {number}: a CDS line without TCS_ID=<call>_CDS_<i>: {fields[8][:200]!r}")
            try:
                score = int(fields[5])
            except ValueError as exc:
                raise EvidenceError(f"{path.name} line {number}: the CDS score {fields[5]!r} is not an integer bit score") from exc
            rows.setdefault(match["key"], []).append((int(match["index"]), int(fields[3]), int(fields[4]), score, fields[0]))
    return {key: sorted(items) for key, items in rows.items()}


def attach_cds_scores(calls: Iterable[MetaeukCall], gff_rows: Mapping[str, Sequence[tuple[int, int, int, int, str]]]) -> list[MetaeukCall]:
    """Return ``calls`` with the bit score of each exon, read from the GFF's ``CDS`` lines, after checking that the GFF holds exactly the
    codons the header takes (same number of exons, same contig, the same 1-based inclusive coordinates). Any difference is an
    :class:`EvidenceError`: the two outputs of ``unitesetstofasta`` must agree, or the run cannot be accounted for."""
    result: list[MetaeukCall] = []
    seen: set[str] = set()
    for call in calls:
        rows = gff_rows.get(call.key)
        if rows is None:
            raise EvidenceError(f"MetaEuk's GFF has no CDS line for the prediction {call.key}")
        seen.add(call.key)
        if len(rows) != len(call.exons) or [row[0] for row in rows] != list(range(len(call.exons))):
            raise EvidenceError(f"MetaEuk's GFF holds {len(rows)} CDS lines for {call.key}, its header {len(call.exons)} exons")
        exons: list[MetaeukExon] = []
        for exon, (_, start, end, score, contig) in zip(call.exons, rows, strict=True):
            if (contig, start, end) != (call.contig, exon.cds_start, exon.cds_end):
                raise EvidenceError(
                    f"MetaEuk's GFF and header disagree for {call.key}: CDS {contig}:{start}-{end} against the header's "
                    f"{call.contig}:{exon.cds_start}-{exon.cds_end}"
                )
            exons.append(replace(exon, score=score))
        result.append(replace(call, exons=tuple(exons)))
    extra = sorted(set(gff_rows) - seen)
    if extra:
        raise EvidenceError(f"MetaEuk's GFF has CDS lines for {len(extra)} call(s) that are not predictions, the first {extra[0]}")
    return result


# ---------------------------------------------------------------------------------------------
# The result of one search: calls, groups, predictions
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MetaeukHits:
    """Everything one search found, checked to be one thing: ``calls`` (every TCS, MetaEuk's order), ``predictions`` (the representatives MetaEuk wrote, with
    their exon scores), ``groups`` (representative key to member keys, for every cluster), ``target_keys`` (a call's key to its target's internal key) and
    ``suppressed`` (the representatives whose prediction ``reduceredundancy`` did not write because they overlap a better one on the same strand,
    each with the key of the prediction that overlaps it in ``suppressed_by``)."""

    calls: tuple[MetaeukCall, ...]
    predictions: tuple[MetaeukCall, ...]
    groups: Mapping[str, tuple[str, ...]]
    target_keys: Mapping[str, int] = field(default_factory=dict)
    suppressed: tuple[MetaeukCall, ...] = ()
    suppressed_by: Mapping[str, str] = field(default_factory=dict)

    @property
    def group_of(self) -> dict[str, str]:
        """``{call key: key of the representative it is grouped under}`` (a prediction, or a suppressed representative)."""
        return {member: rep for rep, members in self.groups.items() for member in members}


def assemble_hits(
    calls: Sequence[MapLine],
    predictions: Sequence[MapLine],
    groups: Mapping[str, Sequence[str]],
    gff_rows: Mapping[str, Sequence[tuple[int, int, int, int, str]]],
    *,
    allow_overlaps: bool = False,
) -> MetaeukHits:
    """Combine MetaEuk's four outputs and require that they account for each other: the keys of the calls are unique and each is in exactly one
    group; every prediction is the representative of a group and is one of the calls (the same header); the GFF agrees with the predictions' headers.

    A group whose representative is not among the predictions is a **suppressed representative** (see the module docstring) and is accepted only if
    it is what ``reduceredundancy`` does without ``--overlap 1``: it overlaps, on the same contig and strand, a written prediction with a combined
    E-value no worse than its own. With ``allow_overlaps`` (``--overlap 1`` was given) every representative must have been written. Anything else is an
    :class:`EvidenceError` naming the first difference.
    """
    call_keys = [line.call.key for line in calls]
    if len(set(call_keys)) != len(call_keys):
        duplicate = next(key for key in call_keys if call_keys.count(key) > 1)
        raise EvidenceError(f"MetaEuk wrote the call {duplicate} twice (the key T|C|S|low_coord is unique with --max-exon-sets 1)")
    by_key = {line.call.key: line.call for line in calls}
    members = [member for group in groups.values() for member in group]
    if len(set(members)) != len(members) or set(members) != set(by_key):
        missing = sorted(set(by_key) - set(members))
        unknown = sorted(set(members) - set(by_key))
        raise EvidenceError(
            f"MetaEuk's groups and calls differ: {len(missing)} call(s) in no group (first {missing[:1]}), {len(unknown)} grouped key(s) that "
            f"are no call (first {unknown[:1]}), {len(members) - len(set(members))} key(s) grouped twice"
        )
    for rep, group in groups.items():
        if rep not in group:
            raise EvidenceError(f"the representative {rep} is not a member of its own group")
    prediction_keys = [line.call.key for line in predictions]
    if len(set(prediction_keys)) != len(prediction_keys):
        raise EvidenceError("MetaEuk wrote a prediction twice")
    not_representatives = sorted(set(prediction_keys) - set(groups))
    if not_representatives:
        raise EvidenceError(f"{len(not_representatives)} prediction(s) are not the representative of any group, the first {not_representatives[0]}")
    for line in predictions:
        if by_key[line.call.key] != line.call:
            raise EvidenceError(f"the prediction {line.call.key} differs from the call of the same key")
    suppressed_keys = sorted(set(groups) - set(prediction_keys))
    if suppressed_keys and allow_overlaps:
        raise EvidenceError(
            f"--overlap 1 was given but {len(suppressed_keys)} representative(s) are not among MetaEuk's predictions, the first {suppressed_keys[0]}"
        )
    suppressed_by: dict[str, str] = {}
    for key in suppressed_keys:
        rep = by_key[key]
        rivals = [
            line.call
            for line in predictions
            if line.call.contig == rep.contig
            and line.call.strand == rep.strand
            and line.call.start <= rep.end
            and rep.start <= line.call.end
            and line.call.evalue_number <= rep.evalue_number
        ]
        if not rivals:
            raise EvidenceError(
                f"MetaEuk's groups have the representative {key} but its predictions do not, and no written prediction on the same strand overlaps it "
                "with a combined E-value as good: reduceredundancy does not drop a representative otherwise"
            )
        suppressed_by[key] = min(rivals, key=lambda call: (call.evalue_number, call.low_coord, call.key)).key
    scored = attach_cds_scores([line.call for line in predictions], gff_rows)
    return MetaeukHits(
        calls=tuple(line.call for line in calls),
        predictions=tuple(scored),
        groups={rep: tuple(group) for rep, group in groups.items()},
        target_keys={line.call.key: line.target_key for line in calls},
        suppressed=tuple(by_key[key] for key in suppressed_keys),
        suppressed_by=suppressed_by,
    )


# ---------------------------------------------------------------------------------------------
# Where a hit's target came from (the database's .lookup file)
# ---------------------------------------------------------------------------------------------


def read_lookup(path: Path, keys: Iterable[int]) -> dict[int, tuple[str, int]]:
    """``{internal key: (FASTA id, input file number)}`` for ``keys`` from the target database's ``.lookup`` file (``createdb``'s own record of
    where each sequence came from: three tab-separated columns, the internal id, the FASTA id and the number of the input FASTA). One streamed
    pass; a key the file does not hold is an :class:`EvidenceError`."""
    wanted = set(keys)
    found: dict[int, tuple[str, int]] = {}
    if not wanted:
        return found
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            fields = raw.rstrip("\n").split("\t")
            if len(fields) != 3 or not fields[0].isdigit():
                continue
            key = int(fields[0])
            if key in wanted:
                found[key] = (fields[1], int(fields[2]))
                if len(found) == len(wanted):
                    break
    missing = sorted(wanted - set(found))
    if missing:
        raise EvidenceError(f"{len(missing)} target key(s) of MetaEuk's output are not in {path.name}, the first {missing[0]}")
    return found


def resolve_sources(hits: MetaeukHits, lookup: Mapping[int, tuple[str, int]]) -> dict[str, str]:
    """``{target id: 'light_set' | 'orthodb'}`` for every target of ``hits``, from the lookup rows of their internal keys. The FASTA id in the
    lookup must be the id in the header, and the input file number one of the two sets; a target that appears under two sets is an error."""
    sources: dict[str, str] = {}
    for call in hits.calls:
        key = hits.target_keys[call.key]
        fasta_id, file_number = lookup[key]
        if fasta_id != call.target_id:
            raise EvidenceError(f"the target key {key} is {fasta_id!r} in the database's lookup but {call.target_id!r} in MetaEuk's header")
        if file_number not in SOURCE_BY_LOOKUP_FILE:
            raise EvidenceError(f"the target {fasta_id!r} comes from input file {file_number} of the database, which is neither the light set nor OrthoDB")
        source = SOURCE_BY_LOOKUP_FILE[file_number]
        if sources.setdefault(call.target_id, source) != source:
            raise EvidenceError(f"the target {fasta_id!r} is in both the light set and the OrthoDB partition")
    return sources


def orthodb_organism(target_id: str) -> str:
    """The OrthoDB organism id of a protein id (``330879_0:000157`` -> ``330879_0``: the part before the colon, OrthoDB's own naming)."""
    return target_id.split(":", 1)[0]


# ---------------------------------------------------------------------------------------------
# The tables
# ---------------------------------------------------------------------------------------------


def hit_rows(hits: MetaeukHits, sources: Mapping[str, str], light_set: Mapping[str, Mapping[str, str]]) -> list[dict[str, str]]:
    """One row per call for ``evidence/metaeuk_hits.tsv``, ordered by contig, start, end, strand, then target id. ``set`` is the light set's
    own source (``swissprot_fungi``, ``mibig``) or ``orthodb``; ``organism`` the organism name of a light-set protein (``light_set.tsv``) or
    the OrthoDB organism id; ``group`` the key of the representative the call is grouped under, ``is_prediction`` ``yes`` for a prediction MetaEuk wrote and
    ``group_written`` ``no`` for a call of a suppressed representative (its group has no prediction in the track)."""
    group_of = hits.group_of
    written = {call.key for call in hits.predictions}
    rows: list[dict[str, str]] = []
    for call in hits.calls:
        source = sources[call.target_id]
        if source == SOURCE_LIGHT_SET:
            record = light_set.get(call.target_id)
            if record is None:
                raise EvidenceError(f"the light-set protein {call.target_id!r} is not in light_set.tsv")
            set_name, organism = record.get("source", ""), record.get("organism", "")
        else:
            set_name, organism = SOURCE_ORTHODB, orthodb_organism(call.target_id)
        group = group_of[call.key]
        rows.append(
            {
                "contig": call.contig,
                "start": str(call.start),
                "end": str(call.end),
                "strand": call.strand,
                "target_id": call.target_id,
                "source": source,
                "set": set_name,
                "organism": organism,
                "bitscore": str(call.bitscore),
                "evalue": call.evalue,
                "exons": str(len(call.exons)),
                "group": group,
                "is_prediction": "yes" if call.key in written else "no",
                "group_written": "yes" if group in written else "no",
            }
        )
    rows.sort(key=lambda row: (row["contig"], int(row["start"]), int(row["end"]), row["strand"], row["target_id"]))
    return rows


@dataclass(frozen=True)
class PreselectedProtein:
    """An OrthoDB protein with at least one call on the sequence: how many calls, the best of them and whether any is a prediction."""

    target_id: str
    organism_id: str
    calls: int
    best_bitscore: int
    best_evalue: str
    is_prediction: bool


def preselect(hits: MetaeukHits, sources: Mapping[str, str]) -> list[PreselectedProtein]:
    """The OrthoDB proteins miniprot aligns (T561 N5): every OrthoDB target that has a call (not only the predictions: the closest relatives
    of a locus' protein are the calls that share its exons, and they are what the pre-selection is for). The light set is aligned in full and
    is not listed. Nothing is cut: no limit on the number of proteins and no score threshold beyond MetaEuk's own (``--metaeuk-eval`` and
    ``--metaeuk-tcov``). Ordered by best bit score (highest first), then target id, so the file does not depend on MetaEuk's thread count."""
    per_target: dict[str, list[MetaeukCall]] = {}
    for call in hits.calls:
        if sources[call.target_id] == SOURCE_ORTHODB:
            per_target.setdefault(call.target_id, []).append(call)
    prediction_keys = {call.key for call in hits.predictions}
    rows = []
    for target, calls in per_target.items():
        best = max(calls, key=lambda call: (call.bitscore, -call.evalue_number, call.key))
        rows.append(
            PreselectedProtein(
                target_id=target,
                organism_id=orthodb_organism(target),
                calls=len(calls),
                best_bitscore=best.bitscore,
                best_evalue=min((call.evalue for call in calls), key=float),
                is_prediction=any(call.key in prediction_keys for call in calls),
            )
        )
    rows.sort(key=lambda row: (-row.best_bitscore, row.target_id))
    return rows


def format_table(columns: Sequence[str], rows: Iterable[Mapping[str, str]]) -> str:
    """A TSV with a header line and ``\\n`` line ends."""
    lines = ["\t".join(columns)]
    for row in rows:
        lines.append("\t".join(str(row[column]) for column in columns))
    return "\n".join(lines) + "\n"


def format_preselection(rows: Iterable[PreselectedProtein]) -> str:
    return format_table(
        PRESELECTION_COLUMNS,
        (
            {
                "target_id": row.target_id,
                "organism_id": row.organism_id,
                "calls": str(row.calls),
                "best_bitscore": str(row.best_bitscore),
                "best_evalue": row.best_evalue,
                "is_prediction": "yes" if row.is_prediction else "no",
            }
            for row in rows
        ),
    )


def read_preselection_ids(path: Path) -> list[str]:
    """The target ids of ``metaeuk_preselection.tsv`` in file order (what miniprot's evidence file is extracted by, T558)."""
    with open(path, encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        if tuple(header) != PRESELECTION_COLUMNS:
            raise EvidenceError(f"{path.name} does not have the columns {', '.join(PRESELECTION_COLUMNS)}")
        return [line.split("\t", 1)[0] for line in handle if line.strip()]


# ---------------------------------------------------------------------------------------------
# The EVM track
# ---------------------------------------------------------------------------------------------

#: The characters of an attribute value that stay as they are (GFF3 escapes tab, newline, ``;``, ``=``, ``&``, ``,`` and ``%``; EVM reads ``ID=([^; ]+)``).
_ATTRIBUTE_SAFE = "|:+._-~"


def attribute_value(value: str) -> str:
    """A value for a GFF3 attribute: percent-encoded outside letters, digits and ``|:+._-~`` (so an identifier of MetaEuk, with pipes and a
    colon, stays readable and a contig name with a ``;`` or ``=`` cannot break the line)."""
    return quote(value, safe=_ATTRIBUTE_SAFE)


def evm_protein_alignment_rows(predictions: Sequence[MetaeukCall], *, source: str = EVM_PROTEIN_SOURCE) -> list[str]:
    """The lines of the EVM track for ``predictions``: one ``nucleotide_to_protein_match`` per exon (at the codons it takes), the exons of a
    prediction sharing ``ID`` (MetaEuk's key of the call, so a row traces to ``raw/metaeuk/``) and ``Target`` the protein's accession, column 6 the
    exon's MetaEuk bit score. Chains are ordered by their start, then end, strand and ID; the exons of a chain by position. Every exon must
    have its score (:func:`attach_cds_scores` ran)."""
    chains = []
    for call in predictions:
        if any(exon.score is None for exon in call.exons):
            raise EvidenceError(f"the prediction {call.key} has an exon without a bit score: read MetaEuk's GFF first")
        chains.append(call)
    chains.sort(key=lambda call: (call.contig, call.start, call.end, call.strand, call.key))
    lines: list[str] = []
    for call in chains:
        identifier = attribute_value(call.key)
        target = attribute_value(call.target_id)
        for exon in sorted(call.exons, key=lambda item: (item.cds_start, item.cds_end)):
            lines.append(
                "\t".join(
                    (
                        call.contig,
                        source,
                        EVM_PROTEIN_FEATURE,
                        str(exon.cds_start),
                        str(exon.cds_end),
                        str(exon.score),
                        call.strand,
                        ".",
                        f"ID={identifier};Target={target}",
                    )
                )
            )
    return lines


def format_evm_track(predictions: Sequence[MetaeukCall], *, source: str = EVM_PROTEIN_SOURCE) -> str:
    """The text of ``evidence/metaeuk_protein_alignments.gff3``: ``##gff-version 3`` and the rows (a search with no prediction is the header alone)."""
    return "\n".join(["##gff-version 3", *evm_protein_alignment_rows(predictions, source=source)]) + "\n"
