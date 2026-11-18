"""Genomic assembly I/O, FASTA+GFF3 to GenBank synthesis, and GenBank enrichment.

Translation policy: a ``/translation`` qualifier is either the one declared by the assembly
annotation or derived from the scaffold sequence by :func:`derive_cds_translation` (exons in
transcript order, ``/codon_start`` and ``/transl_table`` honoured). It is never invented. A CDS
whose protein cannot be derived is flagged ``/pseudo`` with ``/note="translation unavailable: …"``
and is excluded from the CoreFinder and BiG-SCAPE inputs, which both require ``/translation``.

Strand policy (T176): a gene's strand is ``1``, ``-1`` or ``0``, "not recorded". A GFF3 ``.`` or ``?``
and a CDS whose parts lie on both strands are ``0`` and are never read as forward; such a CDS has no
derivable translation (:func:`location_strand_unknown`).

GFF3 policy (T402): one reader, :func:`read_gff3_gene_models`, serves the FASTA + GFF3 synthesis here and
``funsuite icsbgc``. The ``CDS`` lines of one coding sequence are its parts (one protein, one location in
transcript order, :func:`gff3_cds_location`); the lines that share an ``ID`` are one CDS, else those of one ``Parent``
(T409, decision 48: the GFF3 specification's and ``seqret``'s key first), and the values of column 9 are percent-decoded as the GFF3
specification (v1.26) says (:func:`gff3_decode_value`; :func:`gff3_attribute_value` is the inverse a writer uses).
A GFF3 ``Name`` is a gene label only on a ``gene`` line (decision 47, T402 part 3): an NCBI ``CDS`` or ``mRNA`` line's
``Name`` is its protein or transcript accession, never a gene symbol (:func:`gff3_gene_label`; the consolidation's
:func:`extract_gene_identity` reads a ``Name`` on a gene feature only).

Identity policy (decision 34, T261): an input annotation file gives identifiers, coordinates, strand,
gene models, translations and the ``gene`` / ``product`` labels only (:data:`IDENTITY_QUALIFIERS`).
Its functional notes (InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS,
CAZy, ``db_xref``) are never read into a gene (:func:`extract_gene_identity`) and the GenBank exports
cut the gene models they copy from the input to those qualifiers (:func:`keep_identity_qualifiers`).
Every functional annotation is computed by the pipeline (BGC Annotate).
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Data.CodonTable import TranslationError
from Bio.Seq import Seq, UndefinedSequenceError
from Bio.SeqFeature import AfterPosition, BeforePosition, CompoundLocation, ExactPosition, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .corefinder_evidence import bgc_annotator_names
from .corefinder_windows import SequenceWindow, plan_window_sizes, window_file_stem
from .mibig_label import KNOWN_CLUSTER_EXPORT_FIELD, hit_known_cluster
from .models import (
    COREFINDER_INPUT_SCOPES,
    ConsolidatedBGC,
    ConsolidatedSampleReport,
    GeneAnnotation,
    captain_export_facts,
    detector_tool_names,
    gene_annotation_export_facts,
    gene_annotation_note,
    exported_gene_symbol,
    gene_product_inferences,
    gene_product_notes,
    gene_symbol_inferences,
    gene_symbol_notes,
)
from ..genbank_writer import write_genbank
from ..results_layout import ResultsLayout
from .ontology import scaffold_version_stem

GENBANK_EXTS = (".gbk", ".gbff", ".genbank")
FASTA_EXTS = (".fasta", ".fa", ".fna")
GFF_EXTS = (".gff3", ".gff")

#: The two directories ``export_cluster_genbanks`` writes under the consolidated output directory,
#: which consolidation owns: the sliced GenBank of each consolidated BGC that CoreFinder can read
#: (``clusters/``) and those it cannot (``clusters_excluded/``). Chemical Classification reads a BGC's slice from the
#: first one, through :func:`cluster_slice_mismatch` (T108).
CLUSTERS_DIR = "clusters"
CLUSTERS_EXCLUDED_DIR = "clusters_excluded"

# Text of the /note qualifiers written by this module (tests and docs refer to them).
TRANSLATION_UNAVAILABLE_NOTE = "translation unavailable"
SYNTHETIC_PLACEHOLDER_NOTE = "synthetic placeholder"
# Sample-sheet columns / CLI flags accepted as explicit taxonomic metadata.
SAMPLE_METADATA_KEYS = ("organism", "strain", "taxonomy", "tax_id")

#: Where a gene's labels are read, in order (decision 38: ``gene`` and ``product`` are identity labels, never
#: evidence). ``Name`` is the GFF3 display name and counts only on a ``gene`` feature, never on a ``CDS``
#: (decision 47, T402 part 3: an NCBI CDS line's ``Name`` is its protein accession; :func:`extract_gene_identity`,
#: :func:`gff3_gene_label`); ``description`` is a GFF3 product label. INSDC's ``/function`` is a functional
#: annotation and is not read (decision 34).
GENE_NAME_QUALIFIERS = ("gene", "gene_name", "Name", "gene_synonym")
PRODUCT_QUALIFIERS = ("product", "description")

#: The qualifiers of an input gene model that the pipeline keeps (decision 34, T261): its identifiers, its labels
#: and what defines its protein. Everything else an annotation file writes on a gene model (``/note``,
#: ``/db_xref``, ``/EC_number``, ``/function``, ``/inference``, ``/Ontology_term``, a GFF3 attribute such as
#: ``KEGG`` or ``EggNog``) is a functional annotation of the input and is dropped.
IDENTITY_QUALIFIERS = frozenset(
    {
        # identifiers
        "locus_tag", "old_locus_tag", "protein_id", "transcript_id", "ID", "Parent",
        # labels
        *GENE_NAME_QUALIFIERS, *PRODUCT_QUALIFIERS,
        # gene model and translation
        "codon_start", "transl_table", "transl_except", "translation", "pseudo", "pseudogene",
        "exception", "artificial_location", "ribosomal_slippage", "trans_splicing", "partial", "start_range",
        "end_range",
    }
)
#: The feature types of a gene model: the ones :func:`keep_identity_qualifiers` cuts to
#: :data:`IDENTITY_QUALIFIERS`. Other features (``source``, RNAs, gaps) are copied as the input wrote them.
GENE_MODEL_FEATURE_TYPES = frozenset({"gene", "mRNA", "CDS"})


@dataclass
class GenomeSources:
    """Resolved file sources for genomic sequences and structural annotations."""

    sample_name: str
    gbk_path: Path | None = None
    fasta_path: Path | None = None
    gff_path: Path | None = None
    original_stem: str = "genome"


def resolve_sample_genome_sources(
    sample_dir: Path,
    sample_name: str | None = None,
    assembly_path: str | Path | None = None,
    fasta_path: str | Path | None = None,
    gff_path: str | Path | None = None,
) -> GenomeSources:
    """Discover or validate genomic input files for a sample (GenBank or FASTA+GFF3)."""
    s_name = sample_name or sample_dir.name
    sources = GenomeSources(sample_name=s_name)

    # 1. Explicit fasta and gff options
    if fasta_path:
        fp = Path(fasta_path).expanduser().resolve()
        if fp.is_file():
            sources.fasta_path = fp
    if gff_path:
        gp = Path(gff_path).expanduser().resolve()
        if gp.is_file():
            sources.gff_path = gp

    # 2. Check explicit assembly path
    if assembly_path:
        ap = Path(assembly_path).expanduser().resolve()
        if ap.is_file():
            suf = ap.suffix.lower()
            if suf in GENBANK_EXTS:
                sources.gbk_path = ap
                sources.original_stem = ap.stem
            elif suf in FASTA_EXTS and not sources.fasta_path:
                sources.fasta_path = ap
            elif suf in GFF_EXTS and not sources.gff_path:
                sources.gff_path = ap
        elif ap.is_dir():
            _search_folder_for_sources(ap, sources)

    # 3. If GenBank still missing, check antiSMASH output directory for assembly
    if not sources.gbk_path:
        as_dir = ResultsLayout(sample_dir).locate("antismash")
        if as_dir.is_dir():
            # Check full sequence GBK
            candidates = list(as_dir.glob("*_sequence.gbk")) + [
                f for f in as_dir.glob("*.gbk") if not ".region" in f.name
            ]
            if candidates:
                sources.gbk_path = candidates[0]
                sources.original_stem = candidates[0].stem

    # 4. Check data/genomes/<sample_name>/
    if not sources.gbk_path and not (sources.fasta_path and sources.gff_path):
        genomes_dir = sample_dir.parent.parent / "data" / "genomes" / s_name
        if genomes_dir.is_dir():
            _search_folder_for_sources(genomes_dir, sources)

    # 5. Check sample_dir directly
    if not sources.gbk_path and not (sources.fasta_path and sources.gff_path):
        _search_folder_for_sources(sample_dir, sources)

    return sources


def _search_folder_for_sources(folder: Path, sources: GenomeSources) -> None:
    """Helper to scan a folder for GenBank or FASTA+GFF3 files."""
    for item in folder.iterdir():
        if not item.is_file():
            continue
        suf = item.suffix.lower()
        if suf in GENBANK_EXTS and not sources.gbk_path and not ".region" in item.name:
            sources.gbk_path = item
            sources.original_stem = item.stem
        elif suf in FASTA_EXTS and not sources.fasta_path:
            sources.fasta_path = item
        elif suf in GFF_EXTS and not sources.gff_path:
            sources.gff_path = item


def extract_gene_identity(
    feat: SeqFeature,
    related_gene_feat: SeqFeature | None = None,
) -> dict[str, Any]:
    """The identity of one input CDS: locus tag, labels, 1-based inclusive coordinates and strand (T261).

    Decision 34: an input annotation file gives identity and gene models only. The ``locus_tag`` is the CDS's
    own; ``gene_name`` and ``product`` are its first label among :data:`GENE_NAME_QUALIFIERS` and
    :data:`PRODUCT_QUALIFIERS`, read on the CDS and then on its ``gene`` feature (``related_gene_feat``), as the
    input wrote them (identity labels, never evidence: decision 38). A ``Name`` is a gene label only on the ``gene``
    feature (decision 47, T402 part 3): the ``Name`` of a CDS is a protein accession in an NCBI GFF3, so it is not read,
    and a ``gene`` feature's ``Name`` that only repeats the locus tag is the identifier again, not a label
    (:func:`name_repeats_identifier`). The strand is ``1`` / ``-1`` as the location
    says, and ``0``, "not recorded", for a CDS with no single strand (Biopython gives ``None`` for
    ``join(complement(10..30),50..90)``), never forward (T176). No other qualifier is read: the functional notes
    of the input (InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS, CAZy,
    ``db_xref``) never reach a gene. The translation stays on the GenBank the consolidation writes
    (:func:`export_consolidated_genbank`), where BGC Annotate reads it; the consolidated gene carries none.
    """
    qualifiers = {
        key: list(values) for key, values in feat.qualifiers.items() if key in IDENTITY_QUALIFIERS and key != "Name"
    }
    if related_gene_feat is not None:
        for key, values in related_gene_feat.qualifiers.items():
            if key in IDENTITY_QUALIFIERS and key not in qualifiers:
                qualifiers[key] = list(values)
    locus_tag = feat.qualifiers.get("locus_tag", [None])[0]
    gene_identifiers = [locus_tag]
    if related_gene_feat is not None:
        gene_identifiers += [
            _first_qualifier(related_gene_feat.qualifiers, "locus_tag"), _first_qualifier(related_gene_feat.qualifiers, "ID")
        ]

    def first_of(keys: tuple[str, ...]) -> str | None:
        for key in keys:
            value = _first_qualifier(qualifiers, key)
            if value and not (key == "Name" and name_repeats_identifier(value, gene_identifiers)):
                return value
        return None

    return {
        "locus_tag": locus_tag,
        "gene_name": first_of(GENE_NAME_QUALIFIERS),
        "product": first_of(PRODUCT_QUALIFIERS),
        "start": int(feat.location.start) + 1,
        "end": int(feat.location.end),
        "strand": feat.location.strand or 0,
    }


def keep_identity_qualifiers(feature: SeqFeature) -> None:
    """Cut an input gene model to its identity (decision 34, T261), in place.

    A feature whose type is in :data:`GENE_MODEL_FEATURE_TYPES` keeps only :data:`IDENTITY_QUALIFIERS` and the
    ``/note`` lines this module wrote itself (``translation unavailable: <reason>``, :func:`mark_translation_unavailable`,
    which BGC Annotate and the cluster export read back); any other feature is left as the input wrote it.
    """
    if feature.type not in GENE_MODEL_FEATURE_TYPES:
        return
    own_notes = [
        note
        for note in feature.qualifiers.get("note", [])
        if str(note).startswith(f"{TRANSLATION_UNAVAILABLE_NOTE}:")
    ]
    kept = {key: values for key, values in feature.qualifiers.items() if key in IDENTITY_QUALIFIERS}
    if own_notes:
        kept["note"] = own_notes
    feature.qualifiers.clear()
    feature.qualifiers.update(kept)


def name_repeats_identifier(name: str, identifiers: Iterable[str | None]) -> bool:
    """True when a gene's ``Name`` is only one of its identifiers again, so it names nothing (decision 47, T402).

    NCBI writes the locus tag as the ``Name`` of a ``gene`` line that has no symbol (Af293: 8,506 of 10,085 genes,
    ``ID=gene-AFUA_1G00100;Name=AFUA_1G00100;locus_tag=AFUA_1G00100``) and gives the symbol of the other 1,579 as the
    ``gene`` attribute too. A locus tag is not a gene symbol, and the GenBank file of the same genome writes no
    ``/gene`` for those genes (T364: "no locus tag as a gene symbol"), so a ``Name`` equal to the gene's own
    ``locus_tag`` or ``ID`` adds no label. The one place the rule is written; the label stays the locus tag it
    repeats, which every record already carries.
    """
    return name.strip() in {identifier.strip() for identifier in identifiers if identifier and identifier.strip()}


def _first_qualifier(qualifiers: dict[str, list[Any]], key: str) -> str | None:
    vals = qualifiers.get(key, [])
    return str(vals[0]).strip() if vals else None


def _sequence_is_defined(seq: Any) -> bool:
    """True when ``seq`` carries real nucleotide content.

    GenBank records without an ``ORIGIN`` block parse to a length-only ``Seq(None, length=n)``:
    ``len()`` is positive but reading the letters raises ``UndefinedSequenceError``.
    """
    if seq is None:
        return False
    try:
        if len(seq) == 0:
            return False
        defined = getattr(seq, "defined", None)
        if defined is not None:
            return bool(defined)
        str(seq)
    except UndefinedSequenceError:
        return False
    return True


def location_strand_unknown(location: Any) -> bool:
    """True when a part of ``location`` is on neither the ``+`` nor the ``-`` strand (T176).

    A location whose parts lie on both strands (``join(complement(10..30),50..90)``) is not unknown:
    each part is read on its own strand. A part with strand ``0`` or ``None`` is read forward by
    ``SeqFeature.extract``, so a protein derived from it would carry an orientation nobody recorded.
    """
    return location is not None and any(part.strand not in (1, -1) for part in location.parts)


def derive_cds_translation(feature: SeqFeature, parent_seq: Any) -> tuple[str | None, str | None]:
    """Translate a CDS feature from its parent sequence, or return why that is impossible.

    Follows ``Bio.SeqFeature.SeqFeature.translate``: the location is extracted with its parts in
    transcript order (reverse-complemented on the minus strand), the ``/codon_start`` qualifier
    (GFF3 phase + 1) is applied and ``/transl_table`` is honoured. Nothing is invented: a trailing
    partial codon is dropped, one terminal stop is stripped, and ``(None, reason)`` is returned
    when the sequence is undefined, shorter than one codon, entirely ambiguous, or the frame
    contains an internal stop codon. A CDS with a part on neither strand has none either
    (:func:`location_strand_unknown`): ``extract`` would read it forward.
    """
    if not _sequence_is_defined(parent_seq):
        return None, "no nucleotide sequence in the assembly record"
    if location_strand_unknown(feature.location):
        return None, "strand unknown (a part of the CDS location is on neither strand)"
    raw_codon_start = feature.qualifiers.get("codon_start", ["1"])[0]
    try:
        codon_start = int(raw_codon_start)
    except (TypeError, ValueError):
        return None, f"invalid /codon_start qualifier ({raw_codon_start!r})"
    if codon_start not in (1, 2, 3):
        return None, f"invalid /codon_start qualifier ({codon_start})"
    try:
        nt = feature.extract(parent_seq)[codon_start - 1 :]
    except (ValueError, UndefinedSequenceError) as exc:
        return None, f"feature location could not be extracted ({exc})"
    usable = len(nt) - len(nt) % 3
    if usable < 3:
        return None, "fewer than one complete codon after applying /codon_start"
    table = feature.qualifiers.get("transl_table", ["Standard"])[0]
    try:
        protein = str(Seq(str(nt[:usable])).translate(table=table, to_stop=False))
    except (TranslationError, ValueError, KeyError) as exc:
        return None, f"translation failed ({exc})"
    protein = protein.removesuffix("*")
    if not protein:
        return None, "translation is empty"
    if "*" in protein:
        return None, "internal stop codon"
    if set(protein) <= {"X"}:
        return None, "sequence is entirely ambiguous (N)"
    return protein, None


def mark_translation_unavailable(feature: SeqFeature, reason: str) -> None:
    """Flag a CDS whose protein could not be derived: ``/pseudo`` plus an explanatory ``/note``.

    The feature keeps its coordinates and other qualifiers. CoreFinder and BiG-SCAPE input
    builders skip it because both tools read ``/translation`` unconditionally.
    """
    feature.qualifiers.pop("translation", None)
    feature.qualifiers["pseudo"] = [None]
    notes = list(feature.qualifiers.get("note", []))
    notes.append(f"{TRANSLATION_UNAVAILABLE_NOTE}: {reason}")
    feature.qualifiers["note"] = notes


def feature_has_translation(feature: SeqFeature) -> bool:
    """True when the feature carries a non-empty ``/translation`` qualifier."""
    return any(v is not None and str(v).strip() for v in feature.qualifiers.get("translation", []))


def feature_is_pseudo(feature: SeqFeature) -> bool:
    """True for features flagged ``/pseudo`` or ``/pseudogene`` (no functional translation)."""
    return "pseudo" in feature.qualifiers or "pseudogene" in feature.qualifiers


def _translation_unavailable_reason(feature: SeqFeature) -> str:
    """Reason recorded by :func:`mark_translation_unavailable`, or a generic one for upstream flags."""
    for note in feature.qualifiers.get("note", []):
        text = str(note)
        if text.startswith(TRANSLATION_UNAVAILABLE_NOTE):
            return text
    return "flagged /pseudo in the assembly annotation, no /translation"


class GenBankHoldsNoRecord(ValueError):
    """A GenBank file that parsed to no record (an empty or non-GenBank file gives zero records, never an error)."""


def _first_value(feature: SeqFeature, key: str) -> str | None:
    """The first value of the qualifier ``key``, stripped; ``None`` when absent or valueless."""
    values = feature.qualifiers.get(key) or []
    return str(values[0]).strip() if values and values[0] is not None else None


def _same_scaffold_record(record_id: str, scaffold: str) -> bool:
    """A record id is the scaffold, or the scaffold up to its version (``NC_007198`` for ``NC_007198.1``)."""
    return record_id == scaffold or scaffold_version_stem(record_id) == scaffold_version_stem(scaffold)


def read_gene_translations(
    genbank: Path | str, wanted: Mapping[str, tuple[str, int, int]]
) -> dict[str, tuple[str | None, str | None, str | None]]:
    """``locus tag -> (protein_id, translation, why none)`` for the CDS of ``genbank`` that are the genes ``wanted``.

    ``wanted`` maps a locus tag to ``(scaffold, start, end)``, 1-based inclusive as the consolidation records them: a CDS
    counts only when its locus tag, its record and its span are the gene's. The translation is the CDS's own ``/translation``
    as written, else derived from the record's sequence by :func:`derive_cds_translation`; a ``/pseudo`` CDS has none and says
    why. The one reader of a gene's protein from the GenBank BGC Mining writes beside its report: BGC Annotate's scope and
    Chemical Structure's PARAS join (a gene the antiSMASH harvest holds no protein of) both read it here. Raises
    :class:`GenBankHoldsNoRecord`, or the ``OSError`` / ``ValueError`` Biopython raises for a file it cannot read.
    """
    found: dict[str, tuple[str | None, str | None, str | None]] = {}
    records = 0
    for record in SeqIO.parse(str(genbank), "genbank"):
        records += 1
        for feature in record.features:
            if feature.type != "CDS" or feature.location is None:
                continue
            tag = _first_value(feature, "locus_tag")
            if tag is None or tag not in wanted or tag in found:
                continue
            scaffold, start, end = wanted[tag]
            if (int(feature.location.start) + 1, int(feature.location.end)) != (start, end):
                continue
            if not _same_scaffold_record(record.id, scaffold):
                continue
            protein_id = _first_value(feature, "protein_id")
            if feature_has_translation(feature):
                found[tag] = (protein_id, _first_value(feature, "translation"), None)
            elif feature_is_pseudo(feature):
                found[tag] = (protein_id, None, _translation_unavailable_reason(feature))
            else:
                translation, reason = derive_cds_translation(feature, record.seq)
                found[tag] = (protein_id, translation, reason)
    if not records:
        raise GenBankHoldsNoRecord(f"{genbank} holds no GenBank record")
    return found


def add_version_aliases(records: dict[str, SeqRecord]) -> dict[str, SeqRecord]:
    """Key each versioned record a second time under its unversioned name (``NC_007198``).

    The alias exists only so that a lookup by the unversioned name, for instance a GFF3
    ``seqid``, finds the record. It is not a scaffold name: :func:`assembly_record_ids` never
    contains it, and it is added only when it is unambiguous, that is when exactly one record
    has that name without its version and no record is already called that (``NC_007198.1`` and
    ``NC_007198.2`` give no ``NC_007198``). ``records`` is changed in place and returned.
    """
    by_stem: dict[str, list[str]] = {}
    for record_id in records:
        if "." in record_id:
            by_stem.setdefault(scaffold_version_stem(record_id), []).append(record_id)
    for stem, record_ids in by_stem.items():
        if len(record_ids) == 1 and stem not in records:
            records[stem] = records[record_ids[0]]
    return records


def assembly_record_ids(records: Mapping[str, SeqRecord]) -> set[str]:
    """The assembly's own record ids: the canonical scaffold names (T107).

    ``records`` is the dictionary of :func:`load_or_synthesize_genome_records`, whose keys also
    hold the unversioned lookup aliases of :func:`add_version_aliases`. The ids are read from the
    records, so an alias is never taken for a scaffold and ``known_scaffolds`` (the set the
    parsers resolve tool spellings against) holds exactly the ids the report will carry.
    """
    return {rec.id for rec in records.values()}


#: What the GFF3 specification (v1.26, "Column 9: attributes") requires escaped in a value: the tab,
#: newline and carriage return, the other control characters, ``%`` and, in column 9, ``;`` ``=`` ``&``
#: and ``,``.
_GFF3_ESCAPED = re.compile(r"[\x00-\x1f\x7f%;=&,]")
#: A run of ``%XX`` escapes: the bytes of one or more characters (``%C3%A9`` is one character, ``\xe9``).
@dataclass(frozen=True)
class GeneModel:
    """The exon structure of one gene as the input's GenBank records it (T627): ``cds`` and ``exons`` are 1-based inclusive ``(start, end)`` in transcription order,
    ``strand`` is ``1`` or ``-1`` and ``codon_start`` the CDS's ``/codon_start``. Read by the GFF3 writers, which draw one ``exon`` and one phased ``CDS`` line per
    segment; a gene with no model gets no ``CDS`` line, since its span alone does not say where the introns are."""

    cds: tuple[tuple[int, int], ...]
    exons: tuple[tuple[int, int], ...]
    strand: int
    codon_start: int = 1


def cds_phases(parts: Sequence[tuple[int, int]], codon_start: int = 1) -> list[int]:
    """The GFF3 phase of each CDS part, in transcription order: the bases to skip to reach the next codon (``/codon_start`` honoured)."""
    out, consumed = [], 0
    for start, end in parts:
        out.append((3 - ((consumed - (codon_start - 1)) % 3)) % 3)
        consumed += end - start + 1
    return out


def _transcription_order(feature: SeqFeature) -> tuple[tuple[tuple[int, int], ...], int]:
    strand = feature.location.strand or 1
    parts = sorted(((int(p.start) + 1, int(p.end)) for p in feature.location.parts), key=lambda p: p[0], reverse=strand < 0)
    return tuple(parts), strand


def gene_models_from_records(records: Iterable[SeqRecord]) -> dict[str, GeneModel]:
    """The :class:`GeneModel` of each CDS of ``records`` that has one strand and a locus tag, by locus tag (T627).

    The exons are the ``mRNA`` feature's parts when the record has one for the locus tag, else the CDS's own. A CDS with parts on both strands has none.
    """
    mrnas: dict[str, SeqFeature] = {}
    cdss: dict[str, SeqFeature] = {}
    for record in records:
        for feature in record.features:
            tags = feature.qualifiers.get("locus_tag")
            if not tags or feature.type not in ("mRNA", "CDS"):
                continue
            (mrnas if feature.type == "mRNA" else cdss).setdefault(tags[0], feature)
    models: dict[str, GeneModel] = {}
    for tag, cds in cdss.items():
        if cds.location.strand not in (1, -1):
            continue
        parts, strand = _transcription_order(cds)
        mrna = mrnas.get(tag)
        exons = _transcription_order(mrna)[0] if mrna is not None and mrna.location.strand == cds.location.strand else parts
        try:
            codon_start = int((cds.qualifiers.get("codon_start") or ["1"])[0])
        except ValueError:
            codon_start = 1
        models[tag] = GeneModel(parts, exons, strand, codon_start)
    return models


_GFF3_ESCAPE_RUN = re.compile(r"(?:%[0-9A-Fa-f]{2})+")


def gff3_attribute_value(value: str) -> str:
    """``value`` as one GFF3 column-9 attribute value: each reserved character as ``%XX`` (T195, T402).

    The captain attributes and the locus GFF3 ``funsuite icsbgc`` writes go through it. The attributes the
    consolidated GFF3 wrote before T195 (``tools=a,b``, ``function=...``) keep their bytes: a comma there is a list
    separator, and re-escaping them is not part of this change.
    """
    return _GFF3_ESCAPED.sub(lambda m: f"%{ord(m.group()):02X}", value)


def gff3_decode_value(value: str) -> str:
    """``value`` with its GFF3 percent-escapes decoded (GFF3 v1.26, "Description of the Format", T402).

    ``Pfs%2C NACHT`` is ``Pfs, NACHT``. A run of escapes is the UTF-8 bytes of its characters; one that is not valid
    UTF-8 (``%FF``) stays as the file wrote it, and a ``%`` that starts no escape (``100%``) is a ``%``. The
    inverse of :func:`gff3_attribute_value`, which is applied to a value after the split on ``;``, ``=`` and ``,``
    (an escaped one is text, never a separator).
    """

    def decode(match: re.Match[str]) -> str:
        try:
            return bytes.fromhex(match.group().replace("%", "")).decode("utf-8")
        except UnicodeDecodeError:
            return match.group()

    return _GFF3_ESCAPE_RUN.sub(decode, value)


def _gff3_pairs(attr_str: str) -> list[tuple[str, str]]:
    """The ``(tag, value)`` pairs of one GFF3 column 9 as written: split on ``;`` and the first ``=``, stripped."""
    pairs: list[tuple[str, str]] = []
    for item in attr_str.split(";"):
        item = item.strip()
        if not item or "=" not in item:
            continue
        key, value = item.split("=", 1)
        pairs.append((key.strip(), value.strip()))
    return pairs


def parse_gff3_attributes(attr_str: str) -> dict[str, list[str]]:
    """The ``tag=value`` pairs of one GFF3 column 9, each value as a list of decoded strings (T402).

    A value is split on its commas (the separator of the several values of one attribute: ``Parent=a,b``, NCBI's
    ``start_range=.,216``; stripped, empty ones dropped) and each part is then percent-decoded
    (:func:`gff3_decode_value`), so an escaped comma is text, never a separator. A later pair of the same tag
    replaces an earlier one.
    """
    attrs: dict[str, list[str]] = {}
    for key, value in _gff3_pairs(attr_str):
        if "," in value:
            attrs[key] = [gff3_decode_value(part.strip()) for part in value.split(",") if part.strip()]
        else:
            attrs[key] = [gff3_decode_value(value)]
    return attrs


def parse_gff3_attribute_texts(attr_str: str) -> dict[str, str]:
    """The ``tag=value`` pairs of one GFF3 column 9, each value whole and percent-decoded (T402).

    The text of a label (``product``, ``gene``, ``locus_tag``): the same pairs as :func:`parse_gff3_attributes`
    but a comma is kept where the file wrote it, so ``product=Pfs, NACHT`` of a writer that did not escape the
    comma (the specification asks for ``%2C``) is read whole, not as the two values ``Pfs`` and ``NACHT``.
    """
    return {key: gff3_decode_value(value) for key, value in _gff3_pairs(attr_str)}


@dataclass(frozen=True)
class Gff3CdsPart:
    """One ``CDS`` line of a GFF3: a part (exon) of a coding sequence. Coordinates are the file's, 1-based inclusive.

    ``attrs`` are the line's attributes as lists of values (:func:`parse_gff3_attributes`), ``texts`` the same
    attributes as whole strings (:func:`parse_gff3_attribute_texts`); ``strand`` is ``1``, ``-1``, or ``0`` for a
    GFF3 ``.`` or ``?`` (not recorded, never forward: T176).
    """

    seqid: str
    start: int
    end: int
    strand: int
    phase: int
    attrs: dict[str, list[str]]
    texts: dict[str, str]


@dataclass(frozen=True)
class Gff3ParentLine:
    """A ``gene``, ``mRNA`` or ``transcript`` line of a GFF3 that has an ``ID`` (the line a ``CDS`` points to).

    ``feat_type`` is the lower-cased column 3, ``attrs`` and ``texts`` the attributes as on :class:`Gff3CdsPart`.
    """

    feat_type: str
    attrs: dict[str, list[str]]
    texts: dict[str, str]


@dataclass
class Gff3GeneModels:
    """The gene models of a GFF3, read once for every reader of a FASTA + GFF3 pair (T402).

    ``parents`` holds its ``gene``, ``mRNA`` and ``transcript`` lines by ``ID``. ``cds_groups`` holds the ``CDS``
    lines by coding sequence, in the order of their first line: the lines of one CDS (its parts) share a key, their
    ``ID``, else their ``Parent`` transcript, else their coordinates (:func:`read_gff3_gene_models`, T409).
    """

    parents: dict[str, Gff3ParentLine] = field(default_factory=dict)
    cds_groups: dict[str, list[Gff3CdsPart]] = field(default_factory=dict)

    def ancestors(self, parts: Sequence[Gff3CdsPart]) -> list[Gff3ParentLine]:
        """The lines above a CDS, nearest first (its transcript, then its gene): the ``Parent`` chain of its first part.

        The chain stops at a ``Parent`` that names no ``gene`` / ``mRNA`` / ``transcript`` line of the file, and a
        ``Parent`` that leads back to a line already seen cannot loop it.
        """
        chain: list[Gff3ParentLine] = []
        seen: set[str] = set()
        parent_id = parts[0].attrs.get("Parent", [None])[0]
        while parent_id and parent_id not in seen and parent_id in self.parents:
            seen.add(parent_id)
            line = self.parents[parent_id]
            chain.append(line)
            parent_id = line.attrs.get("Parent", [None])[0]
        return chain

    def transcripts_with_several_cds(self) -> list[str]:
        """The ``Parent`` transcripts whose ``CDS`` lines make more than one CDS (their groups' ``ID`` differ), in file order.

        The consequence of grouping by ``ID`` (T409): the specification's two reading frames of one mRNA
        (``cds00003`` and ``cds00004``) are two proteins, and so are the exon lines of a GFF3 that numbers its exons
        (``ID=T.CDS.1``, ``ID=T.CDS.2``), which are fragments of one. The reader cannot tell the two apart, so a
        writer of notes (:func:`funsuite_bgc_np.icsbgc.parse_genome_inputs`) counts them.
        """
        keys_by_parent: dict[str, set[str]] = {}
        for key, parts in self.cds_groups.items():
            parent_id = parts[0].attrs.get("Parent", [None])[0]
            if parent_id:
                keys_by_parent.setdefault(parent_id, set()).add(key)
        return [parent_id for parent_id, keys in keys_by_parent.items() if len(keys) > 1]


def read_gff3_gene_models(gff_path: Path) -> Gff3GeneModels:
    """Read the ``gene`` / ``mRNA`` / ``transcript`` attributes and the ``CDS`` lines of a GFF3, grouped by CDS (T402, T409).

    The ``CDS`` lines of one coding sequence are its parts (exons): an NCBI GFF3 writes a multi-exon gene as one line
    per exon with one ``ID`` and one ``Parent``, and one CDS is one protein. Upstream reads it so: Fungal_ICSBGCs
    converts the GFF3 with EMBOSS ``seqret`` (``SeqretLooper.py``), whose GFF3 reader makes the lines that share an
    ``ID`` one feature (``featGff3FromLine`` in ``ajfeatread.c``) written as one ``join(...)`` CDS, and GFF3 v1.26
    says the same ("All lines that share an ID must collectively represent a single feature", ``ID`` of
    "Column 9: attributes").

    **A group's key is the line's ``ID``, else its ``Parent`` (the first), else its coordinates** (the user's decision
    of 2026-10-22, board decision 48, T409; until then the ``Parent`` came first, the rule of the synthesis since T309).
    So, as the specification and ``seqret`` read it:

    * the lines of one ``ID`` are one CDS whatever their ``Parent``, labelled by its first line (``seqret`` too takes
      the first line as the feature, hangs it under that line's ``Parent`` and adds the later lines' other tags to it;
      an NCBI GFF3 repeats the same values on every line);
    * a transcript with several CDS of different ``ID`` has several CDS: the specification's ``cds00003`` and
      ``cds00004`` (two reading frames, "alternative start codons", of one mRNA) are two proteins, where the old key
      made a chimera of their overlapping frames;
    * a GFF3 that gives every exon of a transcript its own ``ID`` (``ID=T.CDS.1``, ``ID=T.CDS.2``) has one CDS per
      line, each translated alone: the old key read them as one protein. :meth:`Gff3GeneModels.transcripts_with_several_cds`
      counts the transcripts in that position, and ``funsuite icsbgc`` says how many in its notes;
    * the lines with **no** ``ID`` fall back to their ``Parent``: a GFF3 that omits the ``ID`` of its ``CDS`` lines
      (a discontinuous feature should carry one, GFF3 v1.26) is read as one CDS per transcript. ``seqret`` instead keeps
      each such line a feature of its own, which would cut the protein into exons; the order ``ID``, ``Parent``,
      coordinates is the user's, and the ``Parent`` fallback is its second key.

    On an NCBI GFF3 and on funannotate's the ``ID`` and the ``Parent`` give the same groups (Af293: 30,114 lines,
    9,823 CDS; *Pleurotus albidus* MPD161: 86,760 lines, 13,836 CDS; the published ``Cluster_1`` of Fungal_ICSBGCs: 51
    lines, 18 CDS), so those inputs read as before.

    Values are percent-decoded (:func:`parse_gff3_attributes`). A line with fewer than nine columns or a coordinate
    that is not an integer is skipped, as the sequence of an embedded ``##FASTA`` is.
    """
    models = Gff3GeneModels()
    with open(gff_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 9:
                continue

            seqid, _, feat_type, start_s, end_s, _, strand_s, phase_s, attr_str = parts
            try:
                start = int(start_s)
                end = int(end_s)
            except ValueError:
                continue

            # GFF3 column 7: "+", "-", "." (not stranded) or "?" (stranded, unknown). Only the first
            # two are an orientation; the others are 0, "not recorded", never forward (T176).
            strand = {"+": 1, "-": -1}.get(strand_s, 0)
            phase = int(phase_s) if phase_s in ("0", "1", "2") else 0

            attrs = parse_gff3_attributes(attr_str)

            feat_id = attrs.get("ID", [None])[0]
            if feat_id and feat_type.lower() in ("gene", "mrna", "transcript"):
                models.parents[feat_id] = Gff3ParentLine(feat_type.lower(), attrs, parse_gff3_attribute_texts(attr_str))

            if feat_type.upper() == "CDS":
                # The ID first (GFF3 v1.26 and seqret: the lines that share one are a single feature), else the
                # Parent transcript, else the coordinates (T409, decision 48)
                group_id = feat_id or attrs.get("Parent", [None])[0] or f"{seqid}_{start}_{end}"
                part = Gff3CdsPart(seqid, start, end, strand, phase, attrs, parse_gff3_attribute_texts(attr_str))
                models.cds_groups.setdefault(group_id, []).append(part)
    return models


def gff3_gene_label(
    models: Gff3GeneModels, parts: Sequence[Gff3CdsPart], locus_tag: str | None = None
) -> str | None:
    """The gene label a GFF3 gives one CDS, or ``None`` when it gives none (decision 47, T402 part 3).

    In this order: the ``gene`` attribute (an explicit gene symbol; NCBI writes it on the lines of a gene that has one)
    of the CDS line, else of its transcript, else of its gene; then the ``Name`` of the ``gene`` line the CDS belongs to.
    **A ``Name`` counts only on a ``gene`` line**, never on a ``CDS`` or an ``mRNA`` line: GFF3 calls ``Name`` the display
    name of the feature, and on an NCBI ``CDS`` line it is the protein accession (``Name=XP_077660621.1``, 25,333 of
    the 30,114 CDS lines of Af293), on an ``mRNA`` line the transcript's (``Name=XM_001481640.2``), so reading it gave
    an accession as the gene symbol. A gene line's ``Name`` that only repeats its ``locus_tag`` or ``ID`` (or the CDS's
    ``locus_tag``) is no label either (:func:`name_repeats_identifier`). Values are the whole decoded strings.
    ``funsuite icsbgc`` and the FASTA + GFF3 synthesis both call this, so one genome gets one label in both.
    """
    lines = [parts[0].texts, *(ancestor.texts for ancestor in models.ancestors(parts))]
    for texts in lines:
        if texts.get("gene"):
            return texts["gene"]
    for ancestor in models.ancestors(parts):
        name = ancestor.texts.get("Name")
        if ancestor.feat_type != "gene" or not name:
            continue
        identifiers = [locus_tag, parts[0].texts.get("locus_tag"), ancestor.texts.get("locus_tag"), ancestor.texts.get("ID")]
        return None if name_repeats_identifier(name, identifiers) else name
    return None


def gff3_cds_location(parts: Sequence[Gff3CdsPart]) -> tuple[FeatureLocation | CompoundLocation, int]:
    """The location of one CDS of a GFF3 and the GFF3 phase of its first part in transcript order (T402).

    The parts are in transcript order, ascending on the plus strand and descending on the minus strand, because
    ``CompoundLocation.extract()`` concatenates them in list order and the GenBank writer derives
    ``complement(join(...))`` from it: an ascending list on the minus strand scrambles both the protein and the
    location. The strand of a part is its own; the first part decides the order.
    """
    ordered = sorted(parts, key=lambda part: part.start, reverse=(parts[0].strand == -1))
    locs = [FeatureLocation(part.start - 1, part.end, strand=part.strand) for part in ordered]
    return (locs[0] if len(locs) == 1 else CompoundLocation(locs)), ordered[0].phase


def segments_location(
    segments: Sequence[tuple[int, int]],
    strand: int,
    *,
    partial_low: bool = False,
    partial_high: bool = False,
) -> FeatureLocation | CompoundLocation:
    """The Biopython location of a feature made of ``segments`` (1-based inclusive ``(start, end)`` pairs, ascending) on ``strand`` (``1`` or ``-1``).

    The one conversion of a Gene Prediction gene model's coordinates to Biopython's 0-based half-open ones (``FeatureLocation(start - 1, end)``, like
    :func:`gff3_cds_location` for a GFF3's). The parts of a compound location are in transcript order (ascending on the plus strand, descending
    on the minus strand), so ``extract`` and the GenBank writer read ``complement(join(...))`` right. ``partial_low`` and ``partial_high`` mark
    the end at the lowest or at the highest coordinate as cut by the sequence's end (GenBank ``<start`` and ``end>``); they are genomic sides, not
    the 5' and 3' ends of the transcript, which the caller maps. An empty ``segments`` or a ``strand`` other than ``1`` / ``-1`` is a ``ValueError``.
    """
    if not segments:
        raise ValueError("a location needs at least one segment")
    if strand not in (1, -1):
        raise ValueError(f"a location needs a strand of 1 or -1, not {strand!r}")
    last = len(segments) - 1
    parts = []
    for index, (start, end) in enumerate(segments):
        if start < 1 or end < start:
            raise ValueError(f"segment {start}-{end} is not a 1-based inclusive interval")
        first_position = BeforePosition(start - 1) if partial_low and index == 0 else ExactPosition(start - 1)
        last_position = AfterPosition(end) if partial_high and index == last else ExactPosition(end)
        parts.append(FeatureLocation(first_position, last_position, strand=strand))
    if strand == -1:
        parts.reverse()
    return parts[0] if len(parts) == 1 else CompoundLocation(parts)


def interval_sequence(sequence: str | Seq, start: int, end: int, strand: int = 1) -> str:
    """The upper-case nucleotides of the 1-based inclusive interval ``start..end`` of ``sequence``, read on ``strand`` (the reverse complement for
    ``-1``). The one place a Gene Prediction check slices a sequence by 1-based coordinates."""
    text = str(sequence[start - 1 : end]).upper()
    return str(Seq(text).reverse_complement()) if strand == -1 else text


def segments_sequence(sequence: str | Seq, segments: Sequence[tuple[int, int]], strand: int) -> str:
    """The upper-case transcript-order nucleotides of the CDS parts ``segments`` (1-based inclusive, ascending) of ``sequence`` on ``strand``:
    the parts joined, then reverse-complemented on the minus strand, as ``SeqFeature.extract`` reads :func:`segments_location`'s location."""
    joined = "".join(interval_sequence(sequence, start, end) for start, end in segments)
    return str(Seq(joined).reverse_complement()) if strand == -1 else joined


def create_records_from_fasta_gff(
    fasta_path: Path,
    gff_path: Path,
    sample_name: str | None = None,
) -> dict[str, SeqRecord]:
    """Synthesize GenBank SeqRecords from FASTA sequences and the gene models of a GFF3 annotation.

    Each CDS (its segments joined in transcript order, the attributes of its mRNA and gene merged in) becomes a
    ``CDS`` feature carrying its identity only (decision 34, T309): ``/locus_tag``, the gene label as ``/gene``
    (:func:`gff3_gene_label`: the ``gene`` attribute, else the ``Name`` of the ``gene`` line, never that of the CDS or
    the mRNA, decision 47), the ``product``, ``/codon_start`` from the GFF3 phase, the derived ``/translation`` and the
    other :data:`IDENTITY_QUALIFIERS` the GFF3 gives (not ``Name``); a ``gene`` feature spans it. The GFF3's functional attributes are
    not copied. The GFF3 is read by :func:`read_gff3_gene_models`, the reader ``funsuite icsbgc`` shares (T402): its
    CDS lines are grouped there and its values percent-decoded.
    """
    records: dict[str, SeqRecord] = {}

    for rec in SeqIO.parse(str(fasta_path), "fasta"):
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["topology"] = "linear"
        rec.features = []
        records[rec.id] = rec
    # Lookup aliases only (a GFF3 seqid may drop the version); never scaffold names
    add_version_aliases(records)

    # Phase 1: the gene, mRNA and transcript attributes by ID and the CDS lines by coding sequence, read by the one
    # GFF3 reader every FASTA + GFF3 input shares (T402: `funsuite icsbgc` reads it too)
    gene_models = read_gff3_gene_models(gff_path)
    parent_lines = gene_models.parents
    cds_groups = gene_models.cds_groups

    # Phase 2: Create SeqFeatures
    for group_id, segments in cds_groups.items():
        if not segments:
            continue
        seqid, strand, direct_attrs = segments[0].seqid, segments[0].strand, segments[0].attrs
        rec = records.get(seqid)
        if rec is None:
            continue

        # Merge parent attributes (from mRNA or gene)
        merged_attrs: dict[str, list[str]] = {}
        # Check parent attributes
        parent_id = direct_attrs.get("Parent", [None])[0]
        if parent_id and parent_id in parent_lines:
            for k, v in parent_lines[parent_id].attrs.items():
                merged_attrs[k] = list(v)
            grandparent_id = parent_lines[parent_id].attrs.get("Parent", [None])[0]
            if grandparent_id and grandparent_id in parent_lines:
                for k, v in parent_lines[grandparent_id].attrs.items():
                    if k not in merged_attrs:
                        merged_attrs[k] = list(v)

        for k, v in direct_attrs.items():
            if k not in merged_attrs:
                merged_attrs[k] = list(v)

        # Determine locus tag
        locus_tag = (
            merged_attrs.get("locus_tag", [None])[0]
            or merged_attrs.get("Parent", [None])[0]
            or merged_attrs.get("ID", [None])[0]
            or group_id
        )
        if locus_tag and "-T" in locus_tag:
            locus_tag = locus_tag.split("-T")[0]
        if locus_tag and ".t" in locus_tag:
            locus_tag = locus_tag.split(".t")[0]

        # The feature location, the exons in transcript order, and the GFF3 phase of the first coding segment
        location, first_phase = gff3_cds_location(segments)

        # Standard GenBank qualifiers
        qualifiers: dict[str, list[str]] = {"locus_tag": [locus_tag]}
        # The gene label is the `gene` attribute, else the `Name` of the gene line, never the `Name` of the CDS or the
        # mRNA, which is an accession (decision 47, T402 part 3): the one rule `funsuite icsbgc` applies too.
        gene_label = gff3_gene_label(gene_models, segments, locus_tag)
        if gene_label:
            qualifiers["gene"] = [gene_label]
        if "product" in merged_attrs:
            qualifiers["product"] = merged_attrs["product"]
        # GFF3 phase of the first coding segment in transcript order -> INSDC /codon_start
        qualifiers["codon_start"] = [str(first_phase + 1)]

        # The other attributes of the gene model's identity (ID, Parent, Name, protein_id, transcript_id, a GFF3
        # description ...: IDENTITY_QUALIFIERS). The functional attributes an annotator wrote (Dbxref, Ontology_term,
        # EC_number, note, KEGG, EggNog, busco, secreted, transmembrane ...) are not copied (decision 34, T309): the
        # records feed consolidation, the MIBiG search, BiG-SCAPE, CASSIS, SMIPS and starfish, which read identity,
        # coordinates and the protein only.
        for k, v in merged_attrs.items():
            if k in IDENTITY_QUALIFIERS and k not in qualifiers and k != "Name":
                qualifiers[k] = list(v)

        cds_feat = SeqFeature(location, type="CDS", qualifiers=qualifiers)
        protein, reason = derive_cds_translation(cds_feat, rec.seq)
        if protein is not None:
            cds_feat.qualifiers["translation"] = [protein]
        else:
            mark_translation_unavailable(cds_feat, reason or "unknown")
        rec.features.append(cds_feat)

        # Add corresponding gene feature
        gene_start = min(part.start for part in segments)
        gene_end = max(part.end for part in segments)
        gene_loc = FeatureLocation(gene_start - 1, gene_end, strand=strand)
        gene_qualifiers: dict[str, list[str]] = {"locus_tag": [locus_tag]}
        if "gene" in qualifiers:
            gene_qualifiers["gene"] = qualifiers["gene"]
        rec.features.append(SeqFeature(gene_loc, type="gene", qualifiers=gene_qualifiers))

    # Sort features
    seen_rec_ids: set[int] = set()
    for r in records.values():
        if id(r) not in seen_rec_ids:
            seen_rec_ids.add(id(r))
            r.features.sort(key=lambda f: (int(f.location.start), int(f.location.end)))

    return records


def load_or_synthesize_genome_records(
    sources: GenomeSources,
) -> tuple[dict[str, SeqRecord], str, bool]:
    """Load native GenBank assembly or synthesize GenBank SeqRecords from FASTA+GFF3.

    Returns:
        (records_map, original_stem_or_filename, was_synthesized)
    """
    if sources.gbk_path and sources.gbk_path.is_file():
        records: dict[str, SeqRecord] = {}
        for rec in SeqIO.parse(str(sources.gbk_path), "genbank"):
            rec.annotations["molecule_type"] = "DNA"
            records[rec.id] = rec
        # Lookup aliases only (``records.get("NC_007198")``); never scaffold names
        add_version_aliases(records)
        return records, sources.gbk_path.name, False

    if sources.fasta_path and sources.gff_path:
        records = create_records_from_fasta_gff(
            sources.fasta_path, sources.gff_path, sample_name=sources.sample_name
        )
        return records, f"{sources.sample_name}.gbk", True

    return {}, "", False


def _clean_metadata_value(value: Any) -> str | None:
    """Normalise one sample-sheet / CLI metadata cell: blanks and pandas NaN become ``None``."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    return text or None


def _normalise_taxonomy(value: Any) -> list[str]:
    """Lineage as a list of ranks, from a list or a ``;``-separated string."""
    if isinstance(value, (list, tuple)):
        return [str(t).strip() for t in value if str(t).strip()]
    text = _clean_metadata_value(value)
    if not text:
        return []
    return [t.strip() for t in text.split(";") if t.strip()]


def _normalise_tax_id(value: Any) -> str | None:
    """NCBI taxon cross-reference in the ``taxon:NNN`` form used by INSDC ``/db_xref``."""
    text = _clean_metadata_value(value)
    if not text:
        return None
    if text.lower().startswith("taxon:"):
        digits = text.split(":", 1)[1].strip()
        return f"taxon:{digits}" if digits else None
    return f"taxon:{text}" if text.isdigit() else text


def extract_taxonomic_metadata(
    records_dict: dict[str, SeqRecord],
    sample_metadata: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve organism, taxonomy lineage, strain and NCBI taxon ID for a sample.

    Precedence, field by field:

    1. Explicit sample metadata: the optional sample-sheet columns ``organism``, ``strain``,
       ``taxonomy`` (``;``-separated lineage, or a list) and ``tax_id`` (``taxon:NNN`` or a bare
       integer), or the equivalent ``--organism/--strain/--taxonomy/--tax-id`` CLI flags.
    2. Structured INSDC fields declared by a GenBank assembly: the ``ORGANISM`` header (name and
       lineage) and the ``source`` feature's ``/organism``, ``/strain`` and ``/db_xref="taxon:…"``.
    3. ``None`` (``[]`` for the lineage).

    Nothing is scraped from FASTA headers, GFF3 pragmas or NCBI assembly reports: a FASTA+GFF3
    sample without sample-sheet metadata reports ``null`` fields.
    """
    meta = sample_metadata or {}
    organism = _clean_metadata_value(meta.get("organism"))
    strain = _clean_metadata_value(meta.get("strain"))
    taxonomy = _normalise_taxonomy(meta.get("taxonomy"))
    tax_id = _normalise_tax_id(meta.get("tax_id"))

    seen: set[int] = set()
    for rec in records_dict.values():
        if id(rec) in seen:
            continue
        seen.add(id(rec))
        if organism and strain and taxonomy and tax_id:
            break
        if not organism:
            organism = _clean_metadata_value(rec.annotations.get("organism"))
        if not taxonomy:
            lineage = rec.annotations.get("taxonomy")
            if isinstance(lineage, (list, tuple)):
                taxonomy = _normalise_taxonomy(lineage)
        for feat in getattr(rec, "features", []):
            if feat.type != "source":
                continue
            if not organism:
                organism = _clean_metadata_value(_first_qualifier(feat.qualifiers, "organism"))
            if not strain:
                strain = _clean_metadata_value(_first_qualifier(feat.qualifiers, "strain"))
            if not tax_id:
                for xref in feat.qualifiers.get("db_xref", []):
                    if str(xref).lower().startswith("taxon:"):
                        tax_id = _normalise_tax_id(xref)
                        break

    return {
        "organism": organism,
        "taxonomy": taxonomy,
        "strain": strain,
        "tax_id": tax_id,
    }


def export_consolidated_genbank(
    records_dict: dict[str, SeqRecord],
    report: ConsolidatedSampleReport,
    output_file: Path,
) -> Path:
    """Export complete genomic assembly augmented with all BGC Mining consensus predictions.

    Adds:
    - type="region": Consensus super-BGC with consensus class, tier, tool list, CASSIS, MIBiG and, when
      one lies within the threshold, the nearest candidate captain (``captain_export_facts``, T195).
    - type="cand_cluster": Individual tool prediction intervals with detection class and score.
    - Enriches CDS features inside clusters with /core_gene="true", /gene_kind="biosynthetic", /cluster.
    - A report that carries BGC Annotate's summaries (T280) also gets each gene's on its CDS
      (:func:`annotate_cds_features`); the report the consolidation writes carries none.

    The input's gene models are copied with their identity only (decision 34, T261:
    :func:`keep_identity_qualifiers`): their functional notes are not exported.
    """
    # De-duplicate records across alias keys
    seen_ids: set[int] = set()
    distinct_records: list[SeqRecord] = []
    for r in records_dict.values():
        if id(r) not in seen_ids:
            seen_ids.add(id(r))
            # Deep copy to leave original records pristine
            record = copy.deepcopy(r)
            for feat in record.features:
                keep_identity_qualifiers(feat)
            distinct_records.append(record)

    # Keyed by record id; the unversioned aliases are lookup keys only, for a report whose BGC
    # names its scaffold without the version (written before T107)
    record_by_scaffold = add_version_aliases({r.id: r for r in distinct_records})

    # 1. Add Consolidated BGCs & Tool Predictions
    for bgc in report.bgcs:
        rec = record_by_scaffold.get(bgc.scaffold)
        if rec is None:
            continue

        tools_list = detector_tool_names(ev.tool_name for ev in bgc.tool_predictions)
        annotators_list = bgc_annotator_names(bgc)
        tools_str = ", ".join(tools_list)

        # Region Feature
        reg_qualifiers: dict[str, list[str]] = {
            "region_id": [bgc.consolidated_id],
            "standard_name": [bgc.consolidated_id],
            "product": [bgc.consensus_class],
            "consensus_tier": [bgc.consensus_tier],
            "tool_count": [str(len(tools_list))],
            "tools": [tools_str],
            "note": [
                (
                    f"BGC Mining Consensus {bgc.consensus_class} BGC ({bgc.consensus_tier} tier) "
                    f"supported by {len(tools_list)} tool(s): {tools_str}"
                )
            ],
        }
        if annotators_list:  # annotators are not detecting tools (T447): their own qualifier
            reg_qualifiers["annotators"] = [", ".join(annotators_list)]
        if bgc.cassis_boundaries:
            reg_qualifiers["cassis_boundaries"] = [f"{bgc.cassis_boundaries[0]}-{bgc.cassis_boundaries[1]}"]
        if bgc.mibig_top_hit:
            reg_qualifiers["mibig_hit"] = [
                f"{bgc.mibig_top_hit.get('accession')}: {bgc.mibig_top_hit.get('description')}"
            ]
            # whether that hit may name the BGC (T503): `weak_similarity` is evidence only, never a name
            known_cluster = hit_known_cluster(bgc.mibig_top_hit)
            if known_cluster:
                reg_qualifiers[KNOWN_CLUSTER_EXPORT_FIELD] = [known_cluster]
        if bgc.funbgcs_similar_bgc:
            reg_qualifiers["funbgcs_similar_bgc"] = [
                f"{bgc.funbgcs_similar_bgc.accession}: {bgc.funbgcs_similar_bgc.description}"
            ]
        if bgc.gcf_id:
            reg_qualifiers["gcf_id"] = [bgc.gcf_id]
        # The nearest candidate captain's recorded facts, only when there is one (T195): a distance, a
        # side and an orientation under the TSV and GFF3 names, never a Starship call.
        for name, value in captain_export_facts(bgc.mobilome.nearest_captain).items():
            reg_qualifiers[name] = [value]

        reg_feat = SeqFeature(
            FeatureLocation(bgc.max_start - 1, bgc.max_end, strand=1),
            type="region",
            qualifiers=reg_qualifiers,
        )
        rec.features.append(reg_feat)

        # Cand_cluster sub-features (Zero Data Loss)
        for p in bgc.tool_predictions:
            pred_qualifiers: dict[str, list[str]] = {
                "tool_name": [p.tool_name],
                "original_id": [p.original_id],
                "detection_class": [p.raw_class],
                "parent_cluster": [bgc.consolidated_id],
            }
            if p.score is not None:
                pred_qualifiers["score"] = [f"{p.score:.3f}"]
            if p.metadata.get("scope") in COREFINDER_INPUT_SCOPES:  # CoreFinder's answer for the whole Gene Prediction sequence (T614) or a window of it (T637), not for this BGC alone
                pred_qualifiers["scope"] = [str(p.metadata["scope"])]
            pred_feat = SeqFeature(
                FeatureLocation(p.start - 1, p.end, strand=1),
                type="cand_cluster",
                qualifiers=pred_qualifiers,
            )
            rec.features.append(pred_feat)

        # Enrich CDS features inside the cluster
        core_tags = {g.locus_tag for g in bgc.genes if g.is_core}
        gene_map = {g.locus_tag: g for g in bgc.genes}

        for feat in rec.features:
            if feat.type == "CDS":
                tag = feat.qualifiers.get("locus_tag", [None])[0]
                if tag and tag in gene_map:
                    feat.qualifiers.setdefault("cluster", []).append(bgc.consolidated_id)
                    g_obj = gene_map[tag]
                    if tag in core_tags:
                        feat.qualifiers["core_gene"] = ["true"]
                        feat.qualifiers.setdefault("gene_kind", []).append("biosynthetic")
                    if g_obj.origins:
                        tool_names = sorted({ev.tool_name for ev in g_obj.origins})
                        feat.qualifiers["tool_evidence"] = [", ".join(tool_names)]

    # BGC Annotate's summary of each gene, when the report carries it (T280: never the report the consolidation
    # writes, so its GenBank keeps its bytes), on its CDS by /locus_tag
    annotations = {g.locus_tag: g.annotation for b in report.bgcs for g in b.genes if g.annotation is not None}
    # a Gene Prediction input's genes no BGC lists (T614, T636) carry the same summary: the consolidation's own report has none, so its GenBank keeps its bytes
    annotations.update({g.locus_tag: g.annotation for g in report.genes_outside_bgcs or [] if g.annotation is not None})
    if annotations:
        for rec in distinct_records:
            annotate_cds_features(rec.features, annotations)

    # 2. Sort features and serialize to GenBank
    output_file.parent.mkdir(parents=True, exist_ok=True)
    for r in distinct_records:
        r.annotations["molecule_type"] = "DNA"
        if report.organism:
            r.annotations["organism"] = report.organism
            r.annotations["source"] = report.organism
        if report.taxonomy:
            r.annotations["taxonomy"] = report.taxonomy

        # Ensure source feature has organism and strain
        for f in r.features:
            if f.type == "source":
                if report.organism and "organism" not in f.qualifiers:
                    f.qualifiers["organism"] = [report.organism]
                if report.strain and "strain" not in f.qualifiers:
                    f.qualifiers["strain"] = [report.strain]
                if report.tax_id and "db_xref" not in f.qualifiers:
                    f.qualifiers["db_xref"] = [report.tax_id]

        # Sanitize LOCUS name for Biopython writer compliance (<= 16 chars)
        if len(r.name) > 16:
            r.name = r.name[:16]
        r.features.sort(key=lambda f: (int(f.location.start), int(f.location.end)))

    write_genbank(distinct_records, output_file)
    return output_file


@dataclass
class ClusterExportResult:
    """Outcome of :func:`export_cluster_genbanks`.

    ``usable`` lists the files under ``clusters/`` that CoreFinder and BiG-SCAPE may consume:
    every CDS in them carries a genuine ``/translation``. ``excluded`` maps each file written to
    ``clusters_excluded/`` to the reason it is unusable (no scaffold sequence, or no CDS with a
    derivable translation). ``dropped_cds`` lists, per consolidated BGC, the CDS removed from a
    usable file because no translation could be derived for them.
    """

    usable: list[Path] = field(default_factory=list)
    excluded: dict[Path, str] = field(default_factory=dict)
    dropped_cds: dict[str, list[str]] = field(default_factory=dict)


def cluster_record_description(bgc: ConsolidatedBGC) -> str:
    """The DEFINITION of a BGC's sliced cluster GenBank: its id, scaffold and 1-based span.

    ``export_cluster_genbanks`` writes it and :func:`cluster_slice_mismatch` reads the id,
    scaffold and span back, so the file itself says which BGC's region it is.
    """
    return (
        f"Consolidated BGC {bgc.consolidated_id} on {bgc.scaffold}:{bgc.max_start}-{bgc.max_end} "
        f"({bgc.consensus_class}, {bgc.consensus_tier} tier)"
    )


_CLUSTER_DESCRIPTION = re.compile(
    r"Consolidated BGC (?P<id>\S+) on (?P<scaffold>.+):(?P<start>\d+)-(?P<end>\d+) \("
)


def _genbank_definition(path: Path) -> str | None:
    """The DEFINITION of the first record of a GenBank file (wrapped lines joined), or ``None``."""
    parts: list[str] = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("DEFINITION"):
                parts.append(line[len("DEFINITION") :].strip())
            elif parts:
                if not line.startswith(" "):
                    break
                parts.append(line.strip())
            elif line.startswith(("FEATURES", "ORIGIN", "//")):
                break
    return " ".join(parts) if parts else None


def cluster_slice_mismatch(genbank: Path, bgc_id: str, scaffold: str, start: int, end: int) -> str | None:
    """``None`` when ``genbank`` is the slice ``export_cluster_genbanks`` wrote for this BGC, else why not.

    The file names the BGC it was cut for in its DEFINITION (:func:`cluster_record_description`);
    a file is that BGC's region only when its id, scaffold and span equal the BGC's
    (``start``/``end`` 1-based inclusive, as in the report). A file named after the id is not
    enough: consolidated ids are renumbered on every run, so an older file of the same name can
    describe another locus. A file with no such DEFINITION (written by another version or tool)
    is refused too.
    """
    try:
        definition = _genbank_definition(genbank)
    except OSError as exc:
        return f"it cannot be read ({exc})"
    match = _CLUSTER_DESCRIPTION.search(definition or "")
    if match is None:
        return (
            "its DEFINITION does not say which BGC it was cut for "
            f"({definition!r}, not 'Consolidated BGC <id> on <scaffold>:<start>-<end> (...)')"
            if definition
            else "it has no DEFINITION saying which BGC it was cut for"
        )
    found = (match["id"], match["scaffold"], int(match["start"]), int(match["end"]))
    wanted = (bgc_id, scaffold, int(start), int(end))
    if found != wanted:
        return (
            f"its DEFINITION says {found[0]} on {found[1]}:{found[2]}-{found[3]}, "
            f"this BGC is {wanted[0]} on {wanted[1]}:{wanted[2]}-{wanted[3]}"
        )
    return None


def _remove_stale_cluster_files(directory: Path) -> None:
    """Delete the ``*.gbk`` files an earlier export left directly in ``directory``.

    Consolidation owns ``clusters/`` and ``clusters_excluded/``. The files are named by the
    consolidated id, which is renumbered on every run, so what an earlier, larger run left would
    otherwise sit beside the new files as another BGC's region (T108). Only ``*.gbk`` files of
    that one directory are removed: no other name and no sub-directory.
    """
    if not directory.is_dir():
        return
    for stale in directory.glob("*.gbk"):
        if stale.is_file() or stale.is_symlink():
            stale.unlink()


def _cds_features_from_genes(bgc: ConsolidatedBGC, seq_len: int) -> list[SeqFeature]:
    """Single-interval CDS features rebuilt from consolidated gene coordinates.

    Used only when the sliced assembly record carries no CDS annotation of its own. Exon
    structure and phase are unknown, so every feature says so in ``/note`` and gets
    ``/codon_start=1``; the translation step keeps it only when the interval translates cleanly
    in that frame, otherwise it is flagged and excluded. ``/product`` is the gene's own label and
    is left off a gene the input gave none (T310): no "hypothetical protein" is written for it.
    The tools that read these files take ``/locus_tag`` and ``/translation`` from a CDS and never its
    ``/product`` (CoreFinder's ``annotate.py``, CHAMOIS's ``CDSFinder``, BGC-MAC's ``Bgc.parse_gbk``).
    """
    feats: list[SeqFeature] = []
    for g in bgc.genes:
        g_start = max(0, g.start - bgc.max_start)
        g_end = min(seq_len, g.end - bgc.max_start + 1)
        if g_end <= g_start:
            continue
        strand = g.strand if g.strand in (1, -1) else None
        qualifiers: dict[str, list[str]] = {"locus_tag": [g.locus_tag]}
        if g.product:
            qualifiers["product"] = [g.product]
        qualifiers["codon_start"] = ["1"]
        qualifiers["note"] = [
            "single-interval CDS rebuilt from consolidated gene coordinates; exon structure and phase unknown"
        ]
        feat = SeqFeature(FeatureLocation(g_start, g_end, strand=strand), type="CDS", qualifiers=qualifiers)
        if strand is None:
            mark_translation_unavailable(feat, "strand unknown")
        feats.append(feat)
    return feats


def _placeholder_cluster_record(bgc: ConsolidatedBGC, reason: str) -> SeqRecord:
    """All-``N`` stand-in for a BGC whose scaffold sequence is unavailable.

    It preserves the gene layout for inspection, says so in ``/note="synthetic placeholder: …"``
    on its ``source`` feature, marks every CDS ``/pseudo`` and is never handed to CoreFinder or
    BiG-SCAPE.
    """
    seq_len = max(bgc.max_end - bgc.max_start + 1, 1)
    sub_rec = SeqRecord(
        Seq("N" * seq_len),
        id=bgc.consolidated_id,
        name=bgc.consolidated_id[:16],
        description=f"Consolidated BGC {bgc.consolidated_id} ({SYNTHETIC_PLACEHOLDER_NOTE}: {reason})",
    )
    sub_rec.annotations["molecule_type"] = "DNA"
    sub_rec.features.append(
        SeqFeature(
            FeatureLocation(0, seq_len, strand=1),
            type="source",
            qualifiers={
                "mol_type": ["genomic DNA"],
                "note": [
                    (
                        f"{SYNTHETIC_PLACEHOLDER_NOTE}: {reason}; "
                        "excluded from CoreFinder and BiG-SCAPE input"
                    )
                ],
            },
        )
    )
    for feat in _cds_features_from_genes(bgc, seq_len):
        if not feature_is_pseudo(feat):
            mark_translation_unavailable(feat, "no nucleotide sequence")
        sub_rec.features.append(feat)
    return sub_rec


def _write_genbank(record: SeqRecord, out_file: Path) -> None:
    try:
        write_genbank([record], out_file)
    except ValueError:
        # Biopython rejects LOCUS names it cannot format (too long or with blanks).
        record.name = re.sub(r"[^A-Za-z0-9_.]", "_", record.name)[:16] or "BGC"
        write_genbank([record], out_file)


#: The directory of BGC Annotate's GenBank exports (T280) under ``bgc_annotate/exports/``: one file per consolidated BGC.
ANNOTATED_CLUSTERS_DIR = "clusters"


def add_gene_annotation_qualifiers(feature: SeqFeature, annotation: GeneAnnotation) -> None:
    """Write a gene's BGC Annotate summary on its CDS ``feature`` (T280): each of ``GENE_ANNOTATION_EXPORT_FIELDS``
    the summary holds as one qualifier (``/fs_role``, ``/fs_class``, ``/fs_subclass``, ``/fs_cazy_families``, ``/fs_level``,
    ``/fs_integrity``, ``/fs_method``) and its template summary as one more ``/note``. The qualifiers the feature
    carried stay as they were (a ``/note`` it had keeps its place, first). Every value is a new list: a feature cut
    from a record (``record[start:end]``) shares its qualifier lists with the record's feature, so appending to one
    would write the note into the record, and into the next BGC cut from it, again.

    **The product (T475, decision 58 U3).** A summary that records a product writes it as ``/product``: the input's product
    verbatim when the input annotated the gene, else the name FunSuite predicted, else ``hypothetical protein``. A
    FunSuite-named CDS also gets ``/note="product name: FunSuite <rule> (<rule version>)"`` and the INSDC ``/inference`` values
    that cite the evidence; a CDS the input annotated gets nothing of the kind. ``/gene`` is the input's gene name, written only on
    a CDS that had none, and never changed; **where the input gave the gene no name, a characterized gene of the same species
    (T782) takes the symbol its source records** (``gene_symbol``) as ``/gene``, with the ``/inference`` that cites the entry and a
    ``/note`` that says where the symbol comes from, its release, identity and taxon relation. A summary written before T475
    records no product, and the CDS keeps the ``/product`` the input wrote."""
    for name, value in gene_annotation_export_facts(annotation).items():
        feature.qualifiers[name] = [value]
    feature.qualifiers["note"] = [*feature.qualifiers.get("note", []), gene_annotation_note(annotation)]
    if annotation.product is None:
        return
    feature.qualifiers["product"] = [annotation.product]
    symbol_notes: list[str] = []
    inferences = gene_product_inferences(annotation)
    if annotation.gene_name and not feature.qualifiers.get("gene"):
        feature.qualifiers["gene"] = [annotation.gene_name]
    elif exported_gene_symbol(annotation) is not None and not feature.qualifiers.get("gene"):
        feature.qualifiers["gene"] = [str(exported_gene_symbol(annotation))]
        symbol_notes = gene_symbol_notes(annotation)
        inferences = [*inferences, *(value for value in gene_symbol_inferences(annotation) if value not in inferences)]
    feature.qualifiers["note"] = [*feature.qualifiers["note"], *gene_product_notes(annotation), *symbol_notes]
    if inferences:
        feature.qualifiers["inference"] = [*feature.qualifiers.get("inference", []), *inferences]


def annotate_cds_features(features: Iterable[SeqFeature], annotations: Mapping[str, GeneAnnotation]) -> list[str]:
    """Put each gene's BGC Annotate summary on its CDS, matched by ``/locus_tag``, never by position (T280).

    ``annotations`` holds the summaries by locus tag. A CDS whose ``/protein_id`` and the summary's ``protein_id`` are
    both recorded and differ is another protein of that locus tag (an isoform the annotation was not computed on) and
    is left as it is; a CDS with no summary is left as it is. Returns the locus tags of the CDS annotated, in order.
    """
    annotated: list[str] = []
    features = list(features)
    gene_features = {tag: feature for feature in features if feature.type == "gene" and (tag := _first_qualifier(feature.qualifiers, "locus_tag"))}
    for feature in features:
        if feature.type != "CDS":
            continue
        tag = _first_qualifier(feature.qualifiers, "locus_tag")
        annotation = annotations.get(tag) if tag else None
        if annotation is None:
            continue
        protein_id = _first_qualifier(feature.qualifiers, "protein_id")
        if protein_id and annotation.protein_id and protein_id != annotation.protein_id:
            continue
        add_gene_annotation_qualifiers(feature, annotation)
        annotated.append(tag)
        # T782: the symbol a characterized gene took is the name of its `gene` feature too (the final GFF3 reads its `Name` there), where the input gave that feature none
        symbol = exported_gene_symbol(annotation)
        gene_feature = gene_features.get(tag)
        if symbol is not None and gene_feature is not None and not gene_feature.qualifiers.get("gene") and feature.qualifiers.get("gene") == [symbol]:
            gene_feature.qualifiers["gene"] = [symbol]
    return annotated


def annotated_slice_description(bgc: ConsolidatedBGC, start: int, end: int) -> str:
    """The DEFINITION of a BGC's GenBank in BGC Annotate's exports: the BGC (its id, scaffold, span, class and tier,
    as :func:`cluster_record_description` words them) and the stretch of the scaffold the record holds, 1-based
    inclusive, which may be wider than the span: it holds every gene of the BGC whole."""
    return (
        f"BGC Annotate export of {cluster_record_description(bgc)}; "
        f"the record is {bgc.scaffold}:{start}-{end}, with every gene of the BGC whole"
    )


@dataclass
class AnnotatedSliceResult:
    """Outcome of :func:`export_annotated_bgc_genbanks`: the files written, by BGC id, and each BGC that has none
    with the reason (its scaffold is not in the GenBank, or the record carries no nucleotide sequence)."""

    written: dict[str, Path] = field(default_factory=dict)
    not_written: dict[str, str] = field(default_factory=dict)
    cds_annotated: int = 0


def export_annotated_bgc_genbanks(
    genbank: Path,
    bgcs: Sequence[ConsolidatedBGC],
    annotations: Mapping[str, GeneAnnotation],
    output_dir: Path,
) -> AnnotatedSliceResult:
    """One GenBank per consolidated BGC with BGC Annotate's summaries on its CDS, for clinker and BiG-SCAPE (T280).

    Each file is cut from the GenBank the consolidation wrote (``genbank``: the input's records with their identity
    qualifiers only and the consolidated ``region`` / ``cand_cluster`` features, decision 34), so every qualifier is the
    consolidation's, and the summaries are added by ``/locus_tag`` (:func:`annotate_cds_features`). The record covers
    the BGC's span widened to its genes, so a gene that overlaps the span only in part is in the file whole (a slice
    keeps only the features wholly inside it); its DEFINITION says both (:func:`annotated_slice_description`). A BGC is
    matched to its record as the scope of BGC Annotate matched its genes (the record id, else the same scaffold without
    the version). The records are read one at a time, so a genome is never held whole. The files are
    ``<output_dir>/<consolidated_id>.gbk``.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    result = AnnotatedSliceResult()
    pending = list(bgcs)
    for record in SeqIO.parse(str(genbank), "genbank"):
        mine = [bgc for bgc in pending if bgc.scaffold == record.id]
        mine += [
            bgc
            for bgc in pending
            if bgc not in mine and scaffold_version_stem(bgc.scaffold) == scaffold_version_stem(record.id)
        ]
        for bgc in mine:
            pending.remove(bgc)
            if not _sequence_is_defined(record.seq):
                result.not_written[bgc.consolidated_id] = f"the record {record.id} carries no nucleotide sequence"
                continue
            start = min([bgc.max_start, *(g.start for g in bgc.genes)])
            end = max([bgc.max_end, *(g.end for g in bgc.genes)])
            start_0, end_0 = max(0, start - 1), min(len(record.seq), end)
            piece = record[start_0:end_0]
            piece.id = bgc.consolidated_id
            piece.name = bgc.consolidated_id[:16]
            piece.description = annotated_slice_description(bgc, start_0 + 1, end_0)
            piece.annotations["molecule_type"] = record.annotations.get("molecule_type", "DNA")
            for key in ("organism", "source", "taxonomy"):
                if key in record.annotations:
                    piece.annotations[key] = copy.deepcopy(record.annotations[key])
            result.cds_annotated += len(annotate_cds_features(piece.features, annotations))
            out_file = output_dir / f"{bgc.consolidated_id}.gbk"
            _write_genbank(piece, out_file)
            result.written[bgc.consolidated_id] = out_file
    for bgc in pending:
        result.not_written[bgc.consolidated_id] = f"its scaffold {bgc.scaffold} is not a record of {genbank.name}"
    return result


def _translated_cds_features(
    features: Sequence[SeqFeature], seq: Any, fallback_prefix: str
) -> tuple[list[SeqFeature], list[str]]:
    """``(kept features, dropped CDS)`` of a record that is going to be a tool input (CoreFinder, BiG-SCAPE): every CDS carries a ``/locus_tag``
    (one made from ``gene`` / ``Name`` / ``ID`` or ``<fallback_prefix>_CDS<n>`` when it had none) and a genuine ``/translation`` (the input's, else derived from
    ``seq``); a CDS with no derivable translation is dropped and named with the reason. The features come back sorted by position.
    The one rule of :func:`export_cluster_genbanks` and :func:`export_sequence_genbanks`."""
    kept: list[SeqFeature] = []
    dropped: list[str] = []
    cds_count = 0
    for feat in features:
        if feat.type != "CDS":
            kept.append(feat)
            continue
        cds_count += 1
        if "locus_tag" not in feat.qualifiers:
            tag = (
                feat.qualifiers.get("gene", [None])[0]
                or feat.qualifiers.get("Name", [None])[0]
                or feat.qualifiers.get("ID", [None])[0]
                or f"{fallback_prefix}_CDS{cds_count:03d}"
            )
            feat.qualifiers["locus_tag"] = [str(tag)]
        tag = str(feat.qualifiers["locus_tag"][0])
        if feature_has_translation(feat):
            kept.append(feat)
            continue
        if feature_is_pseudo(feat):
            dropped.append(f"{tag}: {_translation_unavailable_reason(feat)}")
            continue
        protein, reason = derive_cds_translation(feat, seq)
        if protein is None:
            dropped.append(f"{tag}: {reason}")
            continue
        feat.qualifiers["translation"] = [protein]
        kept.append(feat)
    kept.sort(key=lambda f: (int(f.location.start), int(f.location.end)))
    return kept, dropped


def export_cluster_genbanks(
    assembly_records: dict[str, SeqRecord],
    bgcs: list[ConsolidatedBGC],
    output_dir: Path,
) -> ClusterExportResult:
    """Slice one regional GenBank file per consolidated BGC for CoreFinder / BiG-SCAPE.

    Files under ``<output_dir>/clusters/`` are tool input: every CDS carries a ``/translation``
    that either came from the assembly annotation or was derived from the scaffold sequence by
    :func:`derive_cds_translation`. A CDS whose translation cannot be derived is removed from the
    file and listed in the record's ``COMMENT`` block (upstream BGC-Finder reads
    ``/translation`` unconditionally). A BGC whose scaffold has no sequence, or no CDS with a
    derivable translation, is written to ``<output_dir>/clusters_excluded/`` instead and is not
    reported as usable. No translation is ever fabricated. The input's gene models keep their identity
    only (decision 34, T261: :func:`keep_identity_qualifiers`).

    Both directories are consolidation's: the ``*.gbk`` files an earlier export left in them are
    removed first, so they hold exactly this run's files (consolidated ids are renumbered on every
    run; T108). Each file's DEFINITION names its BGC, scaffold and span
    (:func:`cluster_record_description`).
    """
    clusters_dir = output_dir / CLUSTERS_DIR
    excluded_dir = output_dir / CLUSTERS_EXCLUDED_DIR
    _remove_stale_cluster_files(clusters_dir)
    _remove_stale_cluster_files(excluded_dir)
    clusters_dir.mkdir(parents=True, exist_ok=True)
    result = ClusterExportResult()

    # Map records by original, case-folded, punctuation-normalised and version-stripped keys.
    # The version-stripped key is a lookup alias only (T107), and only for a name no other
    # record shares: an ambiguous one is never resolved to whichever record comes first.
    norm_records: dict[str, SeqRecord] = {}
    for k, v in assembly_records.items():
        norm_records[k] = v
        norm_records[k.lower()] = v
        clean_k = re.sub(r"[^a-zA-Z0-9_.]", "_", k).lower()
        norm_records[clean_k] = v
    for alias, rec in add_version_aliases({r.id: r for r in assembly_records.values()}).items():
        norm_records.setdefault(alias.lower(), rec)

    for bgc in bgcs:
        scaff = bgc.scaffold
        rec = (
            assembly_records.get(scaff)
            or norm_records.get(scaff.lower())
            or norm_records.get(re.sub(r"[^a-zA-Z0-9_.]", "_", scaff).lower())
        )
        dropped: list[str] = []
        exclusion: str | None = None

        if rec is None:
            exclusion = f"scaffold '{scaff}' is not present in the loaded assembly"
            sub_rec = _placeholder_cluster_record(bgc, exclusion)
        elif not _sequence_is_defined(rec.seq):
            exclusion = f"assembly record '{scaff}' carries no nucleotide sequence"
            sub_rec = _placeholder_cluster_record(bgc, exclusion)
        else:
            rec_len = len(rec.seq)
            start_0 = min(max(0, bgc.max_start - 1), rec_len)
            end_0 = max(start_0, min(rec_len, bgc.max_end))
            # Biopython slicing keeps only features fully inside the window and re-bases their
            # locations (CompoundLocation parts included).
            sub_rec = copy.deepcopy(rec[start_0:end_0])
            # The input's gene models with their identity only (decision 34, T261)
            for feat in sub_rec.features:
                keep_identity_qualifiers(feat)
            sub_rec.id = bgc.consolidated_id
            sub_rec.name = bgc.consolidated_id[:16]
            sub_rec.description = cluster_record_description(bgc)
            sub_rec.annotations["molecule_type"] = "DNA"

            # No CDS annotation inside the window: rebuild intervals from the consolidated genes.
            if not any(f.type == "CDS" for f in sub_rec.features) and bgc.genes:
                sub_rec.features.extend(_cds_features_from_genes(bgc, len(sub_rec.seq)))

            kept, dropped = _translated_cds_features(sub_rec.features, sub_rec.seq, bgc.consolidated_id)
            sub_rec.features = kept
            if not any(f.type == "CDS" for f in kept):
                exclusion = "no CDS feature with a derivable translation"

        if dropped:
            result.dropped_cds[bgc.consolidated_id] = dropped
            comment = (
                "CDS excluded from CoreFinder/BiG-SCAPE input (no derivable translation): "
                + "; ".join(dropped)
            )
            existing = sub_rec.annotations.get("comment")
            if isinstance(existing, list):
                existing = "\n".join(str(x) for x in existing)
            sub_rec.annotations["comment"] = f"{existing}\n{comment}" if existing else comment

        if exclusion is None:
            out_file = clusters_dir / f"{bgc.consolidated_id}.gbk"
            _write_genbank(sub_rec, out_file)
            result.usable.append(out_file)
        else:
            excluded_dir.mkdir(parents=True, exist_ok=True)
            out_file = excluded_dir / f"{bgc.consolidated_id}.gbk"
            _write_genbank(sub_rec, out_file)
            result.excluded[out_file] = exclusion

    return result


#: The directory of the whole-sequence CoreFinder inputs (T614) under the consolidated output directory.
SEQUENCES_DIR = "sequences"


@dataclass
class SequenceExportResult:
    """Outcome of :func:`export_sequence_genbanks`: ``files`` maps each GenBank written under ``sequences/`` (CoreFinder's input of a Gene Prediction sequence) to the
    id of the record it holds, ``cds_counts`` the CDS each holds (all of them carry ``/locus_tag`` and ``/translation``), ``dropped_cds`` the CDS of a
    record removed from its file because no translation could be derived, and ``excluded`` the records that cannot be an input, with the reason."""

    files: dict[Path, str] = field(default_factory=dict)
    cds_counts: dict[str, int] = field(default_factory=dict)
    dropped_cds: dict[str, list[str]] = field(default_factory=dict)
    excluded: dict[str, str] = field(default_factory=dict)
    # A sequence of more CDS than one CoreFinder input holds (T637) is written as windows: its id to its windows, in order. ``files`` then holds one file per window
    # (each mapped to the record's id) and none for the whole sequence; a sequence that fits is one file and has no entry here.
    windows: dict[str, list[SequenceWindow]] = field(default_factory=dict)


def sequence_file_stem(record_id: str) -> str:
    """The file stem of a record's GenBank under ``sequences/``: its id with every character that is not a letter, digit, ``_``, ``.`` or ``-`` made ``_``."""
    return re.sub(r"[^A-Za-z0-9_.\-]", "_", record_id)


def export_sequence_genbanks(assembly_records: Mapping[str, SeqRecord], output_dir: Path, *, window_cds_max: int | None = None) -> SequenceExportResult:
    """One GenBank per record of the assembly, the whole record, for CoreFinder (T614: with Gene Prediction CoreFinder's input is the sequence, not a cluster).

    The files are ``<output_dir>/sequences/<record id>.gbk``, tool input exactly as the cluster files are (:func:`export_cluster_genbanks`): the input's gene
    models with their identity only (:func:`keep_identity_qualifiers`), every CDS with a ``/locus_tag`` and a genuine ``/translation`` (a CDS with none derivable is
    removed and listed), and the ``*.gbk`` files an earlier export left in ``sequences/`` are removed first. A record with no nucleotide sequence or no CDS with a
    translation is not written and is listed in ``excluded``. The records are the assembly's own (the id keys carry unversioned aliases: each record once).

    **A record with more CDS than ``window_cds_max`` (``TOOL_DEFAULTS["corefinder"]["window_cds_max"]``, 127, the classifier's cap) is written as windows** (T637,
    ``consolidation/corefinder_windows.py``): ``<record id>__w<k>.gbk``, non-overlapping, each the consecutive CDS (in coordinate order) the rule plans, sliced from the
    record over the window's span with only the window's own CDS (each carries its ``/locus_tag`` and ``/translation``). Every CDS is in exactly one window.
    """
    sequences_dir = output_dir / SEQUENCES_DIR
    _remove_stale_cluster_files(sequences_dir)
    sequences_dir.mkdir(parents=True, exist_ok=True)
    result = SequenceExportResult()
    seen: set[int] = set()
    for rec in assembly_records.values():
        if id(rec) in seen:
            continue
        seen.add(id(rec))
        if not _sequence_is_defined(rec.seq):
            result.excluded[rec.id] = f"assembly record '{rec.id}' carries no nucleotide sequence"
            continue
        whole = copy.deepcopy(rec)
        for feat in whole.features:
            keep_identity_qualifiers(feat)
        whole.annotations["molecule_type"] = "DNA"
        kept, dropped = _translated_cds_features(whole.features, whole.seq, whole.id)
        whole.features = kept
        cds = sum(1 for feat in kept if feat.type == "CDS")
        if dropped:
            result.dropped_cds[rec.id] = dropped
            comment = "CDS excluded from CoreFinder input (no derivable translation): " + "; ".join(dropped)
            existing = whole.annotations.get("comment")
            if isinstance(existing, list):
                existing = "\n".join(str(x) for x in existing)
            whole.annotations["comment"] = f"{existing}\n{comment}" if existing else comment
        if not cds:
            result.excluded[rec.id] = "no CDS feature with a derivable translation"
            continue
        result.cds_counts[rec.id] = cds
        stem = sequence_file_stem(rec.id)
        sizes = plan_window_sizes(cds, window_cds_max)
        if len(sizes) == 1:
            out_file = sequences_dir / f"{stem}.gbk"
            _write_genbank(whole, out_file)
            result.files[out_file] = rec.id
            continue
        cds_features = [feat for feat in kept if feat.type == "CDS"]
        position = 0
        for index, size in enumerate(sizes, start=1):
            group = cds_features[position : position + size]
            position += size
            tags = tuple(str(feat.qualifiers["locus_tag"][0]) for feat in group)
            first = min(int(feat.location.start) for feat in group)
            last = max(int(feat.location.end) for feat in group)
            # the slice keeps the features wholly inside the span, re-based; a CDS of a neighbouring window that lies inside it (overlapping genes) is not this window's
            window = copy.deepcopy(whole[first:last])
            window.features = [feat for feat in window.features if feat.type != "CDS" or str(feat.qualifiers["locus_tag"][0]) in tags]
            window.id, window.name = f"{rec.id}__w{index}", f"{rec.name or rec.id}__w{index}"
            window.annotations["molecule_type"] = "DNA"
            window.description = f"Window {index} of {len(sizes)} of {rec.id}: CDS {tags[0]} to {tags[-1]} ({len(tags)} CDS)"
            out_file = sequences_dir / f"{window_file_stem(stem, index)}.gbk"
            _write_genbank(window, out_file)
            result.files[out_file] = rec.id
            result.windows.setdefault(rec.id, []).append(
                SequenceWindow(sequence_id=rec.id, index=index, count=len(sizes), path=out_file, locus_tags=tags, start=first + 1, end=last)
            )
    return result


