"""Which assembly is the host, and which of its annotations Gene Prediction uses (T564, ``docs/gene_prediction.md`` §2 and §5a; T561 N1, N2).

**Where a host is named, in the order tried** (:func:`lookup_sources`; each source that names an INSDC assembly is tried, and what each gave is
recorded in the report's ``host_models.lookup``):

1. ``--host-assembly ACC``, then the sample sheet's ``host_assembly`` column (T552). *Explicit*: when the person names the host and it cannot be
   used, the run does not go looking for another.
2. the GenBank ``DBLINK  Assembly:`` line of the input record;
3. the Starbase structured comment's ``Host-Assembly`` (``##Starbase-Data-START##``). A value that is not a ``GCA_`` / ``GCF_`` accession (a JGI
   MycoCosm portal name such as ``Penfla1``) names no INSDC assembly: it is recorded as ``not_an_accession`` and the lookup goes on;
4. the organism (and strain) the record states, searched at NCBI Datasets among the current annotated assemblies of the taxon: those of the same
   strain first, RefSeq before GenBank, then the better assembled and the newer, at most ``host_models.name_candidates_max`` of them. A different
   assembly of the same species is a guess about where the element is, so a placement on it is accepted only at the same full-length identity.

**Which annotation of the assembly** (:func:`choose_annotation`, T561 N2 item 4): RefSeq outranks GenBank. A GenBank assembly (``GCA_``) with a
*current paired RefSeq assembly* (``GCF_``) that carries an annotation is replaced by the RefSeq one; otherwise the GenBank assembly's own
annotation is used; an assembly with no annotation is :class:`NoAnnotation`. The annotation's name, provider, pipeline, status and release date are
recorded verbatim from the Datasets assembly report; nothing is inferred.

**Where the element lies on the host** (:class:`ElementRow`): the Starbase element-feature rows ``contig:begin-end(strand)`` that name a sequence of
the annotation assembly (by its GenBank accession, RefSeq accession, sequence name or chromosome name, from the assembly's sequence report) give the
placement routes ``coordinates`` (a window around the interval) or ``contig`` (the named contig, when the coordinates are not recorded or do not
place the element). ``assembly`` (the whole genome) is the route of last resort (:mod:`~funsuite_bgc_np.gene_prediction.host_models`).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from Bio import SeqIO

from ..consolidation.models import HostAnnotation, HostAnnotationSource, HostLookupSource
from .ncbi_fetch import NcbiFetcher, NcbiNotFound

#: An INSDC assembly accession, with or without its version.
ACCESSION_PATTERN = re.compile(r"^(GC[AF]_\d{9})(\.\d+)?$", re.IGNORECASE)
#: ``row 570: penfla1_scaffold47:23760-56546(-); boundaryType=insert; ...`` (the contig may hold a dot and a version: ``NW_019208946.1``).
_ELEMENT_ROW = re.compile(r"^row\s+\d+:\s*(?P<contig>[^:;\s]+):(?P<begin>\d+)-(?P<end>\d+)\((?P<strand>[+\-.])\)")
_ELEMENT_CONTIG_ONLY = re.compile(r"^row\s+\d+:\s*(?P<contig>[^:;\s]+):not recorded")
_NOT_RECORDED = {"", "not recorded", "not written", "none", "."}


class NoAnnotation(RuntimeError):
    """The assembly exists and NCBI records no annotation for it (and none for its paired assembly). ``report`` is the assembly report."""

    def __init__(self, message: str, report: Mapping[str, Any]) -> None:
        super().__init__(message)
        self.report = dict(report)


def is_accession(text: str | None) -> bool:
    return bool(text and ACCESSION_PATTERN.match(text.strip()))


def normalise_accession(text: str) -> str:
    """The accession as NCBI writes it: upper case, whitespace removed."""
    return text.strip().upper()


def normalise_name(text: str | None) -> str:
    """Lower case letters and digits only: ``IBT14082`` and ``IBT 14082`` are one strain name."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


@dataclass(frozen=True)
class ElementRow:
    """One element-feature row of the Starbase structured comment: the host sequence it names (``None`` when the row records none), the interval on
    it (1-based inclusive; ``None`` when not recorded) and the element's strand there (``1`` / ``-1`` / ``None``)."""

    contig: str | None
    begin: int | None
    end: int | None
    strand: int | None
    text: str

    @property
    def has_interval(self) -> bool:
        return self.begin is not None and self.end is not None and self.begin <= self.end


@dataclass(frozen=True)
class HostHints:
    """What the input record says about its host: the ``DBLINK Assembly:`` accession, the Starbase comment's ``Host-Assembly``, ``Host-Genome`` and
    ``Genome-Source`` (verbatim), the element rows, and the organism, strain and taxon id the record states."""

    dblink: str | None = None
    comment_assembly: str | None = None
    comment_genome: str | None = None
    comment_source: str | None = None
    organism: str | None = None
    strain: str | None = None
    tax_id: str | None = None
    elements: tuple[ElementRow, ...] = ()


def _clean(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return None if text.lower() in _NOT_RECORDED else text


def _element_rows(comment: Mapping[str, Any]) -> tuple[ElementRow, ...]:
    rows: list[ElementRow] = []
    seen: set[tuple[Any, ...]] = set()
    for key in sorted(comment):
        if not key.startswith("Element-Feature-"):
            continue
        text = " ".join(str(comment[key]).split())
        full = _ELEMENT_ROW.match(text)
        if full:
            strand = {"+": 1, "-": -1}.get(full["strand"])
            row = ElementRow(full["contig"], int(full["begin"]), int(full["end"]), strand, text)
        else:
            only = _ELEMENT_CONTIG_ONLY.match(text)
            row = ElementRow(only["contig"] if only else None, None, None, None, text)
        identity = (row.contig, row.begin, row.end, row.strand)
        if identity not in seen:
            seen.add(identity)
            rows.append(row)
    return tuple(rows)


def read_hints(path: Path | None, file_format: str | None, organism: Mapping[str, Any] | None = None) -> HostHints:
    """The host hints of the input file (a GenBank record; a FASTA gives none beyond what ``organism`` holds). ``organism`` is the guard's organism
    block (``organism``, ``strain``, ``tax_id``); the Starbase comment's ``Taxonomy-Strain`` and ``Taxonomy-TaxID`` take precedence over it, being
    Starbase's own statement about the element's host strain."""
    organism = dict(organism or {})
    name, strain, tax_id = _clean(organism.get("organism")), _clean(organism.get("strain")), _clean(organism.get("tax_id"))
    if path is None or file_format != "genbank":
        return HostHints(organism=name, strain=strain, tax_id=tax_id)
    record = SeqIO.read(str(path), "genbank")
    dblink = next(
        (xref.split(":", 1)[1].strip() for xref in record.dbxrefs if xref.lower().startswith("assembly:") and is_accession(xref.split(":", 1)[1])), None
    )
    comment: Mapping[str, Any] = {}
    structured = record.annotations.get("structured_comment") or {}
    if isinstance(structured, Mapping):
        comment = structured.get("Starbase-Data") or {}
    return HostHints(
        dblink=dblink,
        comment_assembly=_clean(comment.get("Host-Assembly")),
        comment_genome=_clean(comment.get("Host-Genome")),
        comment_source=_clean(comment.get("Genome-Source")),
        organism=name,
        strain=_clean(comment.get("Taxonomy-Strain")) or strain,
        tax_id=_clean(comment.get("Taxonomy-TaxID")) or tax_id,
        elements=_element_rows(comment),
    )


@dataclass(frozen=True)
class LookupSource:
    """One source of the lookup, as :func:`lookup_sources` lists it: what it names (``value``; ``None``: nothing there) and ``problem`` when it names
    something that is not an INSDC assembly accession."""

    source: HostLookupSource
    value: str | None
    explicit: bool = False
    problem: str | None = None


def lookup_sources(hints: HostHints, *, option: str | None = None, sample_sheet: str | None = None) -> list[LookupSource]:
    """The sources of the host, in the order they are tried (module docstring). Every source is listed, also the ones that name nothing, so the
    report shows the whole lookup."""

    def accession(source: HostLookupSource, value: str | None, explicit: bool) -> LookupSource:
        if not value:
            return LookupSource(source, None, explicit)
        value = value.strip()
        if is_accession(value):
            return LookupSource(source, normalise_accession(value), explicit)
        return LookupSource(source, value, explicit, f"{value!r} is not an INSDC assembly accession (GCA_ / GCF_ and nine digits)")

    sources = [
        accession("option", option, True),
        accession("sample_sheet", sample_sheet, True),
        accession("dblink", hints.dblink, False),
    ]
    comment = accession("starbase_comment", hints.comment_assembly, False)
    if comment.problem and hints.comment_assembly:
        portal = f" (Starbase's Host-Genome: {hints.comment_genome}, Genome-Source: {hints.comment_source})" if hints.comment_genome else ""
        comment = LookupSource("starbase_comment", comment.value, False, f"{comment.problem}: it names a portal or a genome, not an NCBI assembly{portal}")
    sources.append(comment)
    sources.append(LookupSource("organism_name", hints.organism, False))
    return sources


# ---------------------------------------------------------------------------------------------
# The annotation of an assembly
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AnnotatedAssembly:
    """The assembly whose annotation Gene Prediction uses: its Datasets report, ``source`` (``refseq`` for a GCF assembly, ``genbank`` for a GCA one) and the
    assembly the person named when that was replaced by a paired RefSeq assembly (``requested``)."""

    report: Mapping[str, Any]
    source: HostAnnotationSource
    requested: str

    @property
    def accession(self) -> str:
        return str(self.report["accession"])

    def annotation(self) -> HostAnnotation:
        info = self.report.get("annotation_info") or {}
        organism = self.report.get("organism") or {}
        infraspecific = organism.get("infraspecific_names") or {}
        return HostAnnotation(
            source=self.source,
            assembly_accession=self.accession,
            assembly_name=(self.report.get("assembly_info") or {}).get("assembly_name"),
            organism=organism.get("organism_name"),
            strain=infraspecific.get("strain") or infraspecific.get("isolate"),
            name=info.get("name"),
            provider=info.get("provider"),
            pipeline=info.get("pipeline"),
            status=info.get("status"),
            release_date=info.get("release_date"),
            paired_accession=self.report.get("paired_accession"),
        )


def _source_of(accession: str) -> HostAnnotationSource:
    return "refseq" if accession.startswith("GCF_") else "genbank"


def choose_annotation(fetcher: NcbiFetcher, accession: str) -> AnnotatedAssembly:
    """RefSeq before GenBank (the module docstring). :class:`~funsuite_bgc_np.gene_prediction.ncbi_fetch.NcbiNotFound` when NCBI has no such
    assembly, :class:`NoAnnotation` when neither it nor its paired assembly is annotated."""
    report = fetcher.dataset_report(accession)
    current = report.get("current_accession")
    if current and current != report.get("accession"):  # a superseded version: its current one is the host
        report = fetcher.dataset_report(str(current))
    actual = str(report["accession"])
    if actual.startswith("GCA_"):
        paired = report.get("paired_accession") or None
        status = ((report.get("assembly_info") or {}).get("paired_assembly") or {}).get("status")
        if paired and str(paired).startswith("GCF_") and status in (None, "current"):
            try:
                refseq = fetcher.dataset_report(str(paired))
            except NcbiNotFound:
                refseq = None
            if refseq is not None and refseq.get("annotation_info"):
                return AnnotatedAssembly(refseq, "refseq", accession)
    if not report.get("annotation_info"):
        raise NoAnnotation(f"NCBI records no annotation for {actual}" + (" or its paired assembly" if report.get("paired_accession") else ""), report)
    return AnnotatedAssembly(report, _source_of(actual), accession)


# ---------------------------------------------------------------------------------------------
# A search by name
# ---------------------------------------------------------------------------------------------

_LEVEL_RANK = {"complete genome": 0, "chromosome": 1, "scaffold": 2, "contig": 3}


def strain_strings(report: Mapping[str, Any]) -> list[str]:
    """Every strain, isolate and culture-collection name an assembly report and its BioSample state, verbatim, in the order read and without repeats."""
    organism = report.get("organism") or {}
    infraspecific = organism.get("infraspecific_names") or {}
    biosample = (report.get("assembly_info") or {}).get("biosample") or {}
    names = [infraspecific.get("strain"), infraspecific.get("isolate"), biosample.get("strain"), biosample.get("isolate_name_alias")]
    names += [attribute.get("value") for attribute in biosample.get("attributes") or [] if attribute.get("name") in ("strain", "isolate", "culture_collection")]
    return list(dict.fromkeys(str(name).strip() for name in names if name and str(name).strip()))


def strain_names(report: Mapping[str, Any]) -> set[str]:
    """The names of :func:`strain_strings` through :func:`normalise_name`, the one function that compares strains (T587: the lookup's ranking and the host check agree)."""
    return {normalise_name(name) for name in strain_strings(report)} - {""}


def rank_taxon_reports(reports: Sequence[Mapping[str, Any]], *, strain: str | None, limit: int) -> list[Mapping[str, Any]]:
    """The assembly reports of a taxon in the order the lookup tries them, at most ``limit``: those of the same strain first, then RefSeq before
    GenBank (a paired report counts as RefSeq), the better assembled (complete genome, chromosome, scaffold, contig), the newer, and the accession
    (so the order is the same on every run). A GenBank assembly whose paired RefSeq assembly is also listed is dropped: the RefSeq one stands for
    both."""
    wanted = normalise_name(strain)
    listed = {str(r.get("accession")) for r in reports}
    kept = [r for r in reports if not (str(r.get("paired_accession") or "").startswith("GCF_") and str(r.get("paired_accession")) in listed and str(r.get("accession")).startswith("GCA_"))]

    def key(report: Mapping[str, Any]) -> tuple[Any, ...]:
        accession = str(report.get("accession"))
        info = report.get("assembly_info") or {}
        refseq = accession.startswith("GCF_") or str(report.get("paired_accession") or "").startswith("GCF_")
        level = _LEVEL_RANK.get(str(info.get("assembly_level") or "").lower(), 4)
        date = str(info.get("release_date") or "")
        same_strain = bool(wanted) and wanted in strain_names(report)
        return (not same_strain, not refseq, level, tuple(-ord(c) for c in date), accession)

    return sorted(kept, key=key)[: max(0, limit)]


# ---------------------------------------------------------------------------------------------
# The sequences of the annotation assembly
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class HostSequence:
    """One sequence of the annotation assembly from its sequence report: the accession of the annotation (RefSeq for a GCF assembly, GenBank for a
    GCA one), the other accession, the submitter's name, the chromosome name and the length."""

    accession: str
    other_accession: str | None
    name: str | None
    chr_name: str | None
    length: int


def host_sequences(reports: Sequence[Mapping[str, Any]], source: HostAnnotationSource) -> list[HostSequence]:
    """The sequences of the assembly, with the accession that carries the chosen annotation first: ``refseq_accession`` for RefSeq, ``genbank_accession``
    for GenBank. A sequence without that accession (a RefSeq assembly's GenBank-only sequence) is left out: it has no annotation."""
    key, other = ("refseq_accession", "genbank_accession") if source == "refseq" else ("genbank_accession", "refseq_accession")
    found = []
    for report in reports:
        accession = report.get(key)
        if accession:
            found.append(HostSequence(str(accession), report.get(other), report.get("sequence_name"), report.get("chr_name"), int(report.get("length") or 0)))
    return found


def resolve_sequence(name: str, sequences: Sequence[HostSequence]) -> HostSequence | None:
    """The sequence of the assembly that ``name`` (a Starbase contig) denotes: its accession with or without the version, the other accession, the
    submitter's sequence name or the chromosome name; exact matches only (a name that is a prefix of another matches nothing)."""
    wanted = name.strip()
    bare = wanted.split(".")[0]
    for sequence in sequences:
        if wanted in (sequence.accession, sequence.other_accession, sequence.name):
            return sequence
    for sequence in sequences:
        if "." not in wanted and bare in (sequence.accession.split(".")[0], (sequence.other_accession or "").split(".")[0]):
            return sequence
    for sequence in sequences:
        if sequence.chr_name and wanted == sequence.chr_name and sequence.chr_name != "Un":
            return sequence
    return None
