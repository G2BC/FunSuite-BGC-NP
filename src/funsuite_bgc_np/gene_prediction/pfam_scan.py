"""Gene Prediction's Pfam domain lookup on the DNA (T567, board decisions 65 and 67, ``docs/gene_prediction.md`` §5a).

The user proposed on 2026-10-29 a lookup for conserved domains directly on the DNA, for loci without an annotated host and for loci left empty:
it needs no host and no related proteome. **It finds domains and never makes a gene** (T568 S4, "don't do it": no gene model is adopted, rescued or
supported because a domain was found; the Pfam support rule of T561 N10 stays removed, decision 67).

**The scan** (:func:`scan_sequence`). The guarded sequence is translated stop to stop in the six frames (the standard code, ``transl_table`` of the
gate's parameters); each segment of at least ``TOOL_DEFAULTS["gene_prediction"]["pfam"]["min_segment_aa"]`` (30) residues is searched against the
profile HMMs of Pfam-A (:mod:`funsuite_bgc_np.pfam_db`: the pinned 38.2, installed by ``funsuite setup --tools pfam``) with **pyhmmer's** ``hmmsearch``
(HMMER 3.4, in process: the upstream program's own search) at each family's **gathering thresholds** (``bit_cutoffs="gathering"``: a hit and a
domain are *included* when they reach the family's own GA cut-offs), with every CPU. An envelope is mapped back to nucleotide coordinates
(:func:`segment_nt_span`; 1-based inclusive, both strands, all frames). The run is **thread invariant**: the order of the hits is fixed by
sorting, and the thresholds are bit scores, which do not depend on the number of sequences searched.

**Domain loci** (:func:`merge_domain_loci`). The hits of one family on one strand are merged into one locus when they overlap or lie within
``merge_gap_bp`` (1,000 bp, measured in T568, confirmed by the user in decision 67) of each other. A locus is **empty** when no kept gene model overlaps
it on its strand (:func:`link_domain_loci`: the one rule of "empty locus", ``starfish_families.link_loci_to_models``'s: a shared base on the same strand,
``starfish_captain_link.min_overlap_bp``), and **covered** otherwise.

**Two classes, both from committed lists, never from keywords at run time** (``resources/gene_prediction/``): ``pfam_mobile_element_families.tsv``
(families of transposases, integrases, reverse transcriptases and the like; its source is in its header and ``build_pfam_lists.py``) gives
``mobile_element_like``; ``pfam_starfish_families.tsv`` (DUF3435, DUF3723, DUF3723_N, Ferric_reduct, Myb_DNA-binding, NACHT, HET, Patatin: starfish's six
gene families by their current Pfam entries, T568 S7) gives ``starfish_family``. **An empty locus of a starfish family is registered as ``uncurated``**
(decision 67: per locus, never per hit): a domain feature at its location, never a gene and never a CDS (``domain_loci.gff3``, ``domain_loci.tsv``,
``report.pfam_scan.loci_list``); T570 writes it into the final feature files and adds starfish's own YR calls. Every other locus stays in the report with its
status (``covered`` or ``domain_only``).

**Provenance.** The hits are ``upstream:pyhmmer@<version>`` (HMMER 3.4); the merge into loci, the link to the kept models and the two classes are
FunSuite rules (``funsuite-heuristic:domain-locus-merge``, ``funsuite-heuristic:domain-locus-link``, ``funsuite-heuristic:pfam-list-class``). The Pfam release,
the file's size and sha256 and the two lists' sha256 are recorded in ``GenePredictionReport.pfam_scan``.
"""

from __future__ import annotations

import csv
import hashlib
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from ..consolidation.models import (
    PFAM_DOMAIN_LOCUS_LINK_METHOD,
    PFAM_DOMAIN_LOCUS_MERGE_METHOD,
    PFAM_LIST_CLASS_METHOD,
    GenePredictionMember,
    GenePredictorRun,
    PfamDomainLocus,
    PfamScanRecord,
    StepStatusReason,
)
from ..defaults import TOOL_DEFAULTS
from ..pfam_db import HMM_FILE, HMM_SHA256, HMM_SIZE, RELEASE, check_pfam_health, hmm_path
from .gate import GateParameters
from .input_guard import GuardResult
from .outputs import PFAM_HITS_FILE, PFAM_LOCI_GFF3_FILE, PFAM_LOCI_TSV_FILE
from .starfish_families import KeptModel, _overlap

TOOL = "pfam"
LABEL = "Pfam domain scan"
ROLE = "domain_scan"
#: The evidence files, relative to the step's output directory: every domain hit, then the loci made of them (written once the genes are final).
HITS_FILE = PFAM_HITS_FILE
LOCI_TSV_FILE = PFAM_LOCI_TSV_FILE
LOCI_GFF3_FILE = PFAM_LOCI_GFF3_FILE
HITS_COLUMNS = ("accession", "name", "strand", "frame", "start", "end", "envelope_aa", "segment", "bitscore", "bias", "i_evalue", "c_evalue")
LOCI_COLUMNS = (
    "locus_id", "accession", "name", "description", "strand", "start", "end", "hits", "frames", "best_bitscore", "best_i_evalue",
    "mobile_element_like", "starfish_family", "status", "models",
)  # fmt: skip
MOBILE_LIST = "pfam_mobile_element_families.tsv"
STARFISH_LIST = "pfam_starfish_families.tsv"
#: The statuses of a locus (``PfamDomainLocus.status``).
STATUS_COVERED = "covered"
STATUS_UNCURATED = "uncurated"
STATUS_DOMAIN_ONLY = "domain_only"


def pfam_settings() -> dict[str, Any]:
    return TOOL_DEFAULTS["gene_prediction"]["pfam"]


def member(*, run: bool, installed: bool = True) -> GenePredictionMember:
    """The strategy member of the scan: a ``domain_scan``, which never counts as the step having made a gene model."""
    return GenePredictionMember(tool=TOOL, label=LABEL, role=ROLE, installed=installed, run=run)


# ---------------------------------------------------------------------------------------------
# The committed lists
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FamilyList:
    """A committed list of Pfam families (``rows`` by the accession without its version) with the sha256 of the file it was read from."""

    name: str
    sha256: str
    rows: dict[str, dict[str, str]]


def accession_family(accession: str) -> str:
    """``PF05699`` from ``PF05699.20``."""
    return accession.split(".", 1)[0]


def read_list(name: str) -> FamilyList:
    """Read ``resources/gene_prediction/<name>`` (tab-separated, ``#`` comment lines, a header row; the key column is ``accession`` and has no version)."""
    raw = (resources.files("funsuite_bgc_np") / "resources" / "gene_prediction" / name).read_bytes()
    lines = [line for line in raw.decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]
    reader = csv.DictReader(lines, delimiter="\t")
    rows = {row["accession"]: dict(row) for row in reader}
    return FamilyList(name, hashlib.sha256(raw).hexdigest(), rows)


# ---------------------------------------------------------------------------------------------
# Six-frame translation and the coordinates
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Segment:
    """A stop-to-stop stretch of one frame. ``frame`` is 1, 2, 3 (forward, the first base of the sequence being frame 1's first codon start when ``frame`` is 1) or -1, -2, -3
    (the reverse complement); ``offset`` is the 0-based index of the segment's first residue in the frame's translation; ``sequence`` the residues (no stop)."""

    segment_id: str
    frame: int
    offset: int
    sequence: str
    length_nt: int

    @property
    def strand(self) -> int:
        return 1 if self.frame > 0 else -1


def six_frame_segments(sequence: str, *, min_aa: int, transl_table: int = 1) -> list[Segment]:
    """The stop-to-stop segments of at least ``min_aa`` residues of the six frames of ``sequence`` (a codon with an ambiguity code is ``X``; a trailing partial codon is dropped).

    Segments are ordered by frame (1, 2, 3, -1, -2, -3) then position, and numbered in that order: the numbering is what makes a run repeatable."""
    from Bio.Seq import Seq

    sequence = sequence.upper()
    length = len(sequence)
    reverse = str(Seq(sequence).reverse_complement())
    found: list[Segment] = []
    for frame in (1, 2, 3, -1, -2, -3):
        source = sequence if frame > 0 else reverse
        shift = abs(frame) - 1
        whole = (length - shift) // 3 * 3
        if whole < 3 * min_aa:
            continue
        protein = str(Seq(source[shift : shift + whole]).translate(table=transl_table))
        offset = 0
        for part in protein.split("*"):
            if len(part) >= min_aa:
                found.append(Segment(f"f{frame:+d}_{offset}", frame, offset, part, len(part) * 3))
            offset += len(part) + 1
    return found


def segment_nt_span(segment: Segment, aa_from: int, aa_to: int, sequence_length: int) -> tuple[int, int]:
    """The nucleotides of residues ``aa_from``..``aa_to`` (1-based inclusive, within the segment) as 1-based inclusive coordinates on the input sequence, whatever the frame.

    Forward frame ``f``: residue ``i`` of the frame's translation (0-based) is bases ``f-1 + 3i`` to ``f-1 + 3i + 2`` (0-based). Reverse frame ``-f``: the same on the reverse
    complement, whose base ``p`` is the input's base ``L - 1 - p``."""
    if not 1 <= aa_from <= aa_to <= len(segment.sequence):
        raise ValueError(f"residues {aa_from}..{aa_to} are not inside segment {segment.segment_id} of {len(segment.sequence)} residues")
    shift = abs(segment.frame) - 1
    first = shift + 3 * (segment.offset + aa_from - 1)  # 0-based, in the frame's own strand
    last = shift + 3 * (segment.offset + aa_to) - 1
    if segment.frame > 0:
        return first + 1, last + 1
    return sequence_length - last, sequence_length - first


# ---------------------------------------------------------------------------------------------
# The hits
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DomainHit:
    """One included domain: the family (versioned accession and name), the nucleotides of its envelope on the input (1-based inclusive) and on which strand and frame, the residues
    of the envelope in its segment, and HMMER's scores. ``bitscore`` is the domain's, ``i_evalue`` / ``c_evalue`` HMMER's own."""

    accession: str
    name: str
    description: str | None
    strand: int
    frame: int
    start: int
    end: int
    segment: str
    env_from: int
    env_to: int
    bitscore: float
    bias: float
    i_evalue: float
    c_evalue: float

    @property
    def family(self) -> str:
        return accession_family(self.accession)


def _text(value: Any) -> str | None:
    if value is None:
        return None
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


def search_segments(segments: Sequence[Segment], hmms: Path, sequence_length: int, *, cpus: int) -> list[DomainHit]:
    """``hmmsearch`` of every Pfam-A profile against ``segments`` at the gathering thresholds (pyhmmer; every CPU), the hits sorted by position, family and strand so that the answer does not
    depend on the number of CPUs. A segment shorter than the profile's own minimum is searched like any other."""
    import pyhmmer

    if not segments:
        return []
    alphabet = pyhmmer.easel.Alphabet.amino()
    block = pyhmmer.easel.DigitalSequenceBlock(
        alphabet, [pyhmmer.easel.TextSequence(name=segment.segment_id.encode(), sequence=segment.sequence).digitize(alphabet) for segment in segments]
    )
    by_id = {segment.segment_id: segment for segment in segments}
    found: list[DomainHit] = []
    with pyhmmer.plan7.HMMFile(str(hmms)) as handle:
        for top in pyhmmer.hmmsearch(handle, block, cpus=max(1, cpus), bit_cutoffs="gathering"):
            query = top.query
            accession = _text(query.accession) or ""
            for hit in top:
                if not hit.included:
                    continue
                segment = by_id[_text(hit.name) or ""]
                for domain in hit.domains:
                    if not domain.included:
                        continue
                    start, end = segment_nt_span(segment, domain.env_from, domain.env_to, sequence_length)
                    found.append(
                        DomainHit(
                            accession=accession,
                            name=_text(query.name) or accession,
                            description=_text(query.description),
                            strand=segment.strand,
                            frame=segment.frame,
                            start=start,
                            end=end,
                            segment=segment.segment_id,
                            env_from=domain.env_from,
                            env_to=domain.env_to,
                            bitscore=float(domain.score),
                            bias=float(domain.bias),
                            i_evalue=float(domain.i_evalue),
                            c_evalue=float(domain.c_evalue),
                        )
                    )
    found.sort(key=lambda h: (h.start, h.end, h.strand, h.accession, h.segment, h.env_from))
    return found


# ---------------------------------------------------------------------------------------------
# The loci
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DomainLocusRaw:
    """The hits of one family on one strand that overlap or lie within the merge gap of each other (1-based inclusive span)."""

    locus_id: str
    accession: str
    name: str
    description: str | None
    strand: int
    start: int
    end: int
    hits: int
    frames: tuple[int, ...]
    best_bitscore: float
    best_i_evalue: float
    #: The hits the locus merges (T570 registers each of them as a feature when the locus is empty and a starfish family's).
    members: tuple[DomainHit, ...] = ()

    @property
    def family(self) -> str:
        return accession_family(self.accession)


def _locus_of(strand: int, members: Sequence[DomainHit]) -> tuple[str, str, str | None, int, int, int, int, tuple[int, ...], float, float, tuple[DomainHit, ...]]:
    """The merged span and the best numbers of the hits of one locus (the best domain's accession, name and description: the one with the highest bit score, then the lowest start)."""
    best = max(members, key=lambda h: (h.bitscore, -h.start))
    return (
        best.accession, best.name, best.description, strand, min(h.start for h in members), max(h.end for h in members), len(members),
        tuple(sorted({h.frame for h in members})), best.bitscore, min(h.i_evalue for h in members), tuple(sorted(members, key=lambda h: (h.start, h.end, h.segment, h.env_from))),
    )  # fmt: skip


def merge_domain_loci(hits: Iterable[DomainHit], *, gap_bp: int | None = None) -> list[DomainLocusRaw]:
    """Merge the hits of one family (the accession without its version) on one strand: a hit joins the open locus when it starts no later than ``gap_bp`` bases after the locus' end
    (``start - end - 1 <= gap_bp``, so an overlap and a gap of up to ``gap_bp`` bases both merge). Loci are numbered by start, end, strand and family (``DL001``...). Pure."""
    gap = pfam_settings()["merge_gap_bp"] if gap_bp is None else gap_bp
    groups: dict[tuple[str, int], list[DomainHit]] = {}
    for hit in hits:
        groups.setdefault((hit.family, hit.strand), []).append(hit)
    raw: list[tuple[str, str, str | None, int, int, int, int, tuple[int, ...], float, float, tuple[DomainHit, ...]]] = []
    for (_family, strand), members in groups.items():
        members.sort(key=lambda h: (h.start, h.end, h.segment, h.env_from))
        current: list[DomainHit] = []
        end = 0
        for hit in members:
            if current and hit.start - end - 1 <= gap:
                current.append(hit)
                end = max(end, hit.end)
            else:
                if current:
                    raw.append(_locus_of(strand, current))
                current, end = [hit], hit.end
        if current:
            raw.append(_locus_of(strand, current))
    raw.sort(key=lambda r: (r[4], r[5], -r[3], accession_family(r[0])))
    return [
        DomainLocusRaw(f"DL{index:03d}", accession, name, description, strand, start, stop, count, frames, score, evalue, members)
        for index, (accession, name, description, strand, start, stop, count, frames, score, evalue, members) in enumerate(raw, 1)
    ]


@dataclass(frozen=True)
class DomainLocusLink:
    """A locus with the kept models that overlap it on its strand (the one with the largest overlap first) and the class and status it ends with."""

    locus: DomainLocusRaw
    models: tuple[str, ...]
    mobile_element_like: bool
    starfish_family: str | None

    @property
    def status(self) -> str:
        if self.models:
            return STATUS_COVERED
        return STATUS_UNCURATED if self.starfish_family else STATUS_DOMAIN_ONLY


def link_domain_loci(
    loci: Iterable[DomainLocusRaw],
    kept: Sequence[KeptModel],
    *,
    mobile: FamilyList,
    starfish: FamilyList,
    min_overlap_bp: int | None = None,
) -> tuple[DomainLocusLink, ...]:
    """For each locus, the kept models that overlap it **on its strand** by at least ``min_overlap_bp`` (default ``starfish_captain_link.min_overlap_bp``, the rule of the starfish
    family loci), the largest overlap first, then the lowest start, then the lowest tag; the class from the two committed lists. A locus with no overlapping model is empty;
    an empty locus of a starfish family is ``uncurated`` (a domain feature at its location, never a gene), any other empty locus is ``domain_only``. Pure."""
    floor = max(1, TOOL_DEFAULTS["gene_prediction"]["starfish_captain_link"]["min_overlap_bp"] if min_overlap_bp is None else min_overlap_bp)
    links = []
    for locus in loci:
        scored = []
        for model in kept:
            if model.strand != locus.strand:
                continue
            size = _overlap(locus.start, locus.end, model.start, model.end)
            if size >= floor:
                scored.append((-size, model.start, model.tag))
        scored.sort()
        family = locus.family
        entry = starfish.rows.get(family)
        links.append(DomainLocusLink(locus, tuple(item[2] for item in scored), family in mobile.rows, entry["family"] if entry else None))
    return tuple(links)


def locus_records(links: Sequence[DomainLocusLink], *, scan_method: str) -> list[PfamDomainLocus]:
    """The report's typed loci."""
    return [
        PfamDomainLocus(
            locus_id=link.locus.locus_id,
            accession=link.locus.accession,
            name=link.locus.name,
            description=link.locus.description,
            strand=link.locus.strand,  # type: ignore[arg-type]
            start=link.locus.start,
            end=link.locus.end,
            hits=link.locus.hits,
            frames=list(link.locus.frames),
            best_bitscore=link.locus.best_bitscore,
            best_i_evalue=link.locus.best_i_evalue,
            mobile_element_like=link.mobile_element_like,
            starfish_family=link.starfish_family,  # type: ignore[arg-type]
            status=link.status,  # type: ignore[arg-type]
            models=list(link.models),
            method=scan_method,
            merge_method=PFAM_DOMAIN_LOCUS_MERGE_METHOD,
            link_method=PFAM_DOMAIN_LOCUS_LINK_METHOD,
            class_method=PFAM_LIST_CLASS_METHOD,
        )
        for link in links
    ]


# ---------------------------------------------------------------------------------------------
# The files
# ---------------------------------------------------------------------------------------------


def _cell(value: object) -> str:
    return "" if value is None else str(value)


def write_hits_tsv(path: Path, hits: Sequence[DomainHit]) -> Path:
    """``evidence/pfam_domain_hits.tsv``: every included domain (:data:`HITS_COLUMNS`)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\t".join(HITS_COLUMNS) + "\n")
        for hit in hits:
            row = [
                hit.accession, hit.name, "+" if hit.strand == 1 else "-", hit.frame, hit.start, hit.end, f"{hit.env_from}-{hit.env_to}", hit.segment,
                f"{hit.bitscore:.1f}", f"{hit.bias:.1f}", f"{hit.i_evalue:.3g}", f"{hit.c_evalue:.3g}",
            ]  # fmt: skip
            handle.write("\t".join(_cell(value) for value in row) + "\n")
    return path


def write_loci_tsv(path: Path, links: Sequence[DomainLocusLink]) -> Path:
    """``evidence/domain_loci.tsv``: one row per locus (:data:`LOCI_COLUMNS`), the kept models that overlap it in the last column."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\t".join(LOCI_COLUMNS) + "\n")
        for link in links:
            locus = link.locus
            row = [
                locus.locus_id, locus.accession, locus.name, locus.description, "+" if locus.strand == 1 else "-", locus.start, locus.end, locus.hits,
                ",".join(str(frame) for frame in locus.frames), f"{locus.best_bitscore:.1f}", f"{locus.best_i_evalue:.3g}",
                str(link.mobile_element_like).lower(), link.starfish_family, link.status, ",".join(link.models),
            ]  # fmt: skip
            handle.write("\t".join(_cell(value) for value in row) + "\n")
    return path


def _gff3_value(text: object) -> str:
    return str(text).replace("%", "%25").replace(";", "%3B").replace("=", "%3D").replace("&", "%26").replace(",", "%2C").replace("\t", " ").replace("\n", " ")


def write_loci_gff3(path: Path, links: Sequence[DomainLocusLink], seqid: str, release: str) -> Path:
    """``evidence/domain_loci.gff3``: one ``protein_hmm_match`` (SO:0000349, a match to a protein profile HMM such as Pfam) for each locus, on the input sequence, with the
    ``status`` (``uncurated`` for the empty loci of starfish's families: a domain feature, **never a gene, a CDS or a pseudogene**). The features are not in the gene files."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("##gff-version 3\n")
        for link in links:
            locus = link.locus
            attributes = [
                ("ID", locus.locus_id),
                ("Name", locus.name),
                ("Dbxref", f"Pfam:{locus.accession}"),
                ("pfam_release", release),
                ("status", link.status),
                ("mobile_element_like", str(link.mobile_element_like).lower()),
                ("hits", locus.hits),
                ("frames", ",".join(str(frame) for frame in locus.frames)),
                ("models", ",".join(link.models)),
                ("Note", f"{locus.description}" if locus.description else None),
            ]
            if link.starfish_family:
                attributes.insert(5, ("starfish_family", link.starfish_family))
            handle.write(
                "\t".join(
                    [
                        seqid, "Pfam", "protein_hmm_match", str(locus.start), str(locus.end), f"{locus.best_bitscore:.1f}", "+" if locus.strand == 1 else "-", ".",
                        ";".join(f"{key}={_gff3_value(value)}" for key, value in attributes if value not in (None, "")),
                    ]
                )
                + "\n"
            )
    return path


# ---------------------------------------------------------------------------------------------
# The stage
# ---------------------------------------------------------------------------------------------


@dataclass
class PfamScanResult:
    """What the scan made before the genes exist: the run record (``answered`` or ``failed`` with the reason), the member, the hits and what the record needs (the sequence
    counts, the release and the file's pin, the lists), and the files by role. :func:`finish` makes the loci once the genes are final."""

    run: GenePredictorRun
    member: GenePredictionMember
    hits: tuple[DomainHit, ...] = ()
    segments: int = 0
    residues: int = 0
    sequence_id: str = ""
    cpus: int = 1
    wall_time_s: float = 0.0
    scan_method: str = ""
    files: dict[str, Path] = field(default_factory=dict)

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        return "; ".join(item.reason or "" for item in self.run.reasons)


def scan_method() -> str:
    import pyhmmer

    return f"upstream:pyhmmer@{pyhmmer.__version__}"


def run_pfam_scan(guard: GuardResult, output_dir: Path, *, cpus: int) -> PfamScanResult:
    """The scan stage (the module docstring): never raises. A missing or damaged Pfam installation is the pre-flight's, so it is only re-checked here (a run that got past the pre-flight
    cannot fail on it); any other failure is a ``failed`` run record with the reason (the step is degraded: the scan is evidence, never required)."""
    assert guard.sequence is not None and guard.record_id is not None
    started = time.monotonic()
    settings = pfam_settings()
    method = scan_method()
    try:
        health = check_pfam_health()
        if not health["ready"]:
            raise RuntimeError("; ".join(health["errors"]))
        params = GateParameters.from_defaults()
        segments = six_frame_segments(guard.sequence, min_aa=int(settings["min_segment_aa"]), transl_table=params.transl_table)
        hits = search_segments(segments, hmm_path(), len(guard.sequence), cpus=cpus)
        files = {"pfam_hits": write_hits_tsv(output_dir / HITS_FILE, hits)}
    except Exception as exc:  # noqa: BLE001 - the stage records what failed and the step goes on, degraded
        reason = f"the Pfam domain scan failed: {exc}"
        run = GenePredictorRun(tool=TOOL, label=LABEL, role=ROLE, state="failed", reasons=[StepStatusReason(reason=reason, count=1)], method=method)
        return PfamScanResult(run=run, member=member(run=True), sequence_id=guard.record_id, cpus=cpus, scan_method=method)
    elapsed = round(time.monotonic() - started, 3)
    residues = sum(len(segment.sequence) for segment in segments)
    run = GenePredictorRun(
        tool=TOOL,
        label=LABEL,
        role=ROLE,
        state="answered",
        method=method,
        parameters={"pfam": {**{key: settings[key] for key in ("min_segment_aa", "merge_gap_bp", "bit_cutoffs")}, "release": RELEASE, "transl_table": params.transl_table}},
        wall_time_s=elapsed,
        note=f"{len(segments)} six-frame segment(s) of at least {settings['min_segment_aa']} aa ({residues} residues); {len(hits)} domain(s) at the gathering thresholds",
    )
    return PfamScanResult(
        run=run, member=member(run=True), hits=tuple(hits), segments=len(segments), residues=residues, sequence_id=guard.record_id, cpus=cpus,
        wall_time_s=elapsed, scan_method=method, files=files,
    )  # fmt: skip


@dataclass
class PfamLoci:
    """What :func:`finish` made once the genes are final: the report block, the loci's links and the files by role."""

    record: PfamScanRecord
    links: tuple[DomainLocusLink, ...] = ()
    files: dict[str, Path] = field(default_factory=dict)


def finish(result: PfamScanResult, output_dir: Path, kept: Sequence[KeptModel]) -> PfamLoci:
    """Merge the hits into loci, link them to the kept models, write ``domain_loci.tsv`` and ``domain_loci.gff3`` and build the report's record (``result`` must have answered)."""
    settings = pfam_settings()
    mobile, starfish = read_list(MOBILE_LIST), read_list(STARFISH_LIST)
    loci = merge_domain_loci(result.hits, gap_bp=int(settings["merge_gap_bp"]))
    links = link_domain_loci(loci, kept, mobile=mobile, starfish=starfish)
    files = {
        "domain_loci_tsv": write_loci_tsv(output_dir / LOCI_TSV_FILE, links),
        "domain_loci_gff3": write_loci_gff3(output_dir / LOCI_GFF3_FILE, links, result.sequence_id, RELEASE),
        **{role: path for role, path in result.files.items()},
    }
    records = locus_records(links, scan_method=result.scan_method)
    by_status = {name: sum(1 for link in links if link.status == name) for name in (STATUS_COVERED, STATUS_UNCURATED, STATUS_DOMAIN_ONLY)}
    by_family: dict[str, int] = {}
    for link in links:
        if link.starfish_family:
            by_family[link.starfish_family] = by_family.get(link.starfish_family, 0) + 1
    record = PfamScanRecord(
        state="applied",
        release=RELEASE,
        database_file=HMM_FILE,
        database_size=HMM_SIZE,
        database_sha256=HMM_SHA256,
        method=result.scan_method,
        parameters={key: settings[key] for key in ("min_segment_aa", "merge_gap_bp", "bit_cutoffs")},
        segments=result.segments,
        residues=result.residues,
        hits=len(result.hits),
        loci=len(links),
        covered=by_status[STATUS_COVERED],
        uncurated=by_status[STATUS_UNCURATED],
        domain_only=by_status[STATUS_DOMAIN_ONLY],
        mobile_element_like=sum(1 for link in links if link.mobile_element_like),
        uncurated_by_family={
            family: sum(1 for link in links if link.status == STATUS_UNCURATED and link.starfish_family == family) for family in sorted(by_family)
        },
        mobile_list={"file": mobile.name, "sha256": mobile.sha256, "families": len(mobile.rows)},
        starfish_list={"file": starfish.name, "sha256": starfish.sha256, "families": len(starfish.rows)},
        cpus=result.cpus,
        wall_time_s=result.wall_time_s,
        loci_list=records,
    )
    return PfamLoci(record=record, links=links, files=files)


__all__ = [
    "HITS_FILE",
    "LABEL",
    "LOCI_GFF3_FILE",
    "LOCI_TSV_FILE",
    "TOOL",
    "DomainHit",
    "DomainLocusLink",
    "DomainLocusRaw",
    "PfamLoci",
    "PfamScanResult",
    "Segment",
    "finish",
    "link_domain_loci",
    "member",
    "merge_domain_loci",
    "run_pfam_scan",
    "search_segments",
    "segment_nt_span",
    "six_frame_segments",
]
