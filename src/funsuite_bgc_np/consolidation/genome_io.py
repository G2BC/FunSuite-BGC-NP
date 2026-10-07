"""Genomic assembly I/O, FASTA+GFF3 to GenBank synthesis, and GenBank enrichment.

Translation policy: a ``/translation`` qualifier is either the one declared by the assembly
annotation or derived from the scaffold sequence by :func:`derive_cds_translation` (exons in
transcript order, ``/codon_start`` and ``/transl_table`` honoured). It is never invented. A CDS
whose protein cannot be derived is flagged ``/pseudo`` with ``/note="translation unavailable: …"``
and is excluded from the CoreFinder and BiG-SCAPE inputs, which both require ``/translation``.

Strand policy (T176): a gene's strand is ``1``, ``-1`` or ``0``, "not recorded". A GFF3 ``.`` or ``?``
and a CDS whose parts lie on both strands are ``0`` and are never read as forward; such a CDS has no
derivable translation (:func:`location_strand_unknown`).
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Data.CodonTable import TranslationError
from Bio.Seq import Seq, UndefinedSequenceError
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .models import ConsolidatedBGC, ConsolidatedSampleReport, captain_export_facts
from .ontology import scaffold_version_stem

GENBANK_EXTS = (".gbk", ".gbff", ".genbank")
FASTA_EXTS = (".fasta", ".fa", ".fna")
GFF_EXTS = (".gff3", ".gff")

#: The two directories ``export_cluster_genbanks`` writes under the consolidated output directory,
#: which consolidation owns: the sliced GenBank of each consolidated BGC that CoreFinder can read
#: (``clusters/``) and those it cannot (``clusters_excluded/``). Step 3 reads a BGC's slice from the
#: first one, through :func:`cluster_slice_mismatch` (T108).
CLUSTERS_DIR = "clusters"
CLUSTERS_EXCLUDED_DIR = "clusters_excluded"

# Text of the /note qualifiers written by this module (tests and docs refer to them).
TRANSLATION_UNAVAILABLE_NOTE = "translation unavailable"
SYNTHETIC_PLACEHOLDER_NOTE = "synthetic placeholder"
# Sample-sheet columns / CLI flags accepted as explicit taxonomic metadata.
SAMPLE_METADATA_KEYS = ("organism", "strain", "taxonomy", "tax_id")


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
        as_dir = sample_dir / "antismash"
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


def extract_comprehensive_gene_annotations(
    feat: SeqFeature,
    related_gene_feat: SeqFeature | None = None,
) -> dict[str, Any]:
    """Extract all available biological annotations from a CDS (and matching gene) feature.

    Captures:
    - Name / symbol
    - Product
    - EC numbers
    - BUSCO
    - PFAM
    - InterPro
    - EggNog
    - COG
    - GO Terms (component, function, process)
    - Secreted (SignalP)
    - Membrane (TransMembrane, TMHMM, Phobius)
    - Protease (MEROPS)
    - CAZyme (CAZy, dbCAN)
    - All other qualifiers losslessly preserved in 'annotations'
    """
    qualifiers = dict(feat.qualifiers)
    if related_gene_feat:
        for k, v in related_gene_feat.qualifiers.items():
            if k not in qualifiers:
                qualifiers[k] = list(v)

    # 1. Gene name / symbol
    gene_name = (
        _first_qualifier(qualifiers, "gene")
        or _first_qualifier(qualifiers, "gene_name")
        or _first_qualifier(qualifiers, "Name")
        or _first_qualifier(qualifiers, "gene_synonym")
    )

    # 2. Product
    product = (
        _first_qualifier(qualifiers, "product")
        or _first_qualifier(qualifiers, "description")
        or _first_qualifier(qualifiers, "function")
    )

    # All notes and xref text combined for regex parsing
    notes = qualifiers.get("note", [])
    xrefs = qualifiers.get("db_xref", []) + qualifiers.get("Dbxref", [])
    combined_notes = "; ".join(notes)
    combined_xrefs = "; ".join(xrefs)
    all_text = f"{combined_notes}; {combined_xrefs}"

    # 3. EC Number
    ec_numbers: set[str] = set()
    for ec in qualifiers.get("EC_number", []) + qualifiers.get("ec_number", []):
        ec_numbers.add(str(ec).strip())
    for ec_match in re.findall(r"(?:EC[:\s]+)?(\d+\.\d+\.\d+\.(?:\d+|-))", all_text):
        ec_numbers.add(ec_match)

    # 4. BUSCO
    busco: set[str] = set()
    for m in re.findall(r"(?:BUSCO[:\s]+)?([A-Za-z0-9_]+at\d+|EOG[A-Za-z0-9_]+)", all_text):
        busco.add(m)

    # 5. PFAM
    pfam: set[str] = set()
    for x in xrefs:
        for m in re.findall(r"(?:PFAM|Pfam|pfam)[:\s]+(PF\d{5})", x):
            pfam.add(m)
    for m in re.findall(r"\b(PF\d{5})\b", combined_notes):
        pfam.add(m)

    # 6. InterPro
    interpro: set[str] = set()
    for x in xrefs:
        for m in re.findall(r"(?:InterPro|interpro|INTERPRO)[:\s]+(IPR\d{6})", x):
            interpro.add(m)
    for m in re.findall(r"\b(IPR\d{6})\b", combined_notes):
        interpro.add(m)

    # 6.5 KEGG (Orthology / Pathway)
    kegg: set[str] = set()
    for k in qualifiers.get("KEGG", []) + qualifiers.get("kegg", []):
        kegg.add(str(k).strip())
    for m in re.findall(r"(?:KEGG|kegg)[:\s]+([A-Za-z0-9_]+)", all_text):
        kegg.add(m)

    # 7. EggNOG
    eggnog: set[str] = set()
    for m in re.findall(r"(?:EggNog|EggNOG|eggnog)[:\s]+([A-Za-z0-9_]+)", combined_notes):
        eggnog.add(m)

    # 8. COG
    cog: set[str] = set()
    for m in re.findall(r"(?:COG)[:\s]+([A-Za-z0-9_]+)", combined_notes):
        cog.add(m)

    # 9. GO Terms (prioritize descriptive annotations over bare duplicate accessions)
    raw_go_ids: set[str] = set()
    for m in re.findall(r"(GO:\d{7})", all_text, re.IGNORECASE):
        raw_go_ids.add(m.upper())
    for term in qualifiers.get("Ontology_term", []) + qualifiers.get("ontology_term", []):
        for m in re.findall(r"(GO:\d{7})", str(term), re.IGNORECASE):
            raw_go_ids.add(m.upper())

    descriptive_go: set[str] = set()
    for part in re.split(r"[;\n]", combined_notes):
        part = part.strip()
        if any(part.startswith(prefix) for prefix in ("GO_component:", "GO_function:", "GO_process:")):
            descriptive_go.add(part)

    covered_go_ids = set()
    for d in descriptive_go:
        for gid in re.findall(r"(GO:\d{7})", d, re.IGNORECASE):
            covered_go_ids.add(gid.upper())

    go_terms: set[str] = set(descriptive_go)
    for gid in raw_go_ids:
        if gid not in covered_go_ids:
            go_terms.add(gid)

    # 10. Secreted / Signal Peptide
    secreted: set[str] = set()
    for part in re.split(r"[;\n]", combined_notes):
        part = part.strip()
        if re.match(r"(?:SECRETED|Secreted|signal_peptide)", part, re.IGNORECASE):
            val = re.sub(r"^(?:SECRETED|Secreted)[:\s]*", "", part).strip()
            secreted.add(val if val else "true")

    # 11. Membrane / TransMembrane
    membrane: set[str] = set()
    for part in re.split(r"[;\n]", combined_notes):
        part = part.strip()
        if re.match(r"(?:TransMembrane|Transmembrane|TMHMM|Phobius)", part, re.IGNORECASE):
            val = re.sub(r"^(?:TransMembrane|Transmembrane)[:\s]*", "", part).strip()
            membrane.add(val if val else "true")

    # 12. Protease (MEROPS)
    protease: set[str] = set()
    for part in re.split(r"[;\n]", all_text):
        part = part.strip()
        if re.match(r"(?:MEROPS|merops)", part, re.IGNORECASE):
            val = re.sub(r"^(?:MEROPS|merops)[:\s]*", "", part).strip()
            protease.add(val if val else "true")

    # 13. CAZyme (CAZy / dbCAN)
    cazyme: set[str] = set()
    for part in re.split(r"[;\n]", all_text):
        part = part.strip()
        if re.match(r"(?:CAZy|CAZyme|dbCAN)", part, re.IGNORECASE):
            val = re.sub(r"^(?:CAZy|CAZyme|dbCAN)[:\s]*", "", part).strip()
            cazyme.add(val if val else "true")

    # 14. Lossless preservation of all other qualifiers
    cleaned_annotations: dict[str, Any] = {}
    for k, v in qualifiers.items():
        if k in ("translation",):
            continue
        values = v if isinstance(v, list) else [v]
        cleaned_annotations[k] = ["" if item is None else str(item) for item in values]

    return {
        "gene_name": gene_name,
        "product": product,
        "ec_numbers": sorted(ec_numbers),
        "busco": sorted(busco),
        "pfam": sorted(pfam),
        "interpro": sorted(interpro),
        "kegg": sorted(kegg),
        "eggnog": sorted(eggnog),
        "cog": sorted(cog),
        "go_terms": sorted(go_terms),
        "secreted": sorted(secreted),
        "membrane": sorted(membrane),
        "protease": sorted(protease),
        "cazyme": sorted(cazyme),
        "db_xrefs": sorted(set(xrefs)),
        "annotations": cleaned_annotations,
    }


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


def create_records_from_fasta_gff(
    fasta_path: Path,
    gff_path: Path,
    sample_name: str | None = None,
) -> dict[str, SeqRecord]:
    """Synthesize complete GenBank SeqRecords from FASTA sequences and GFF3 annotations."""
    records: dict[str, SeqRecord] = {}

    for rec in SeqIO.parse(str(fasta_path), "fasta"):
        rec.annotations["molecule_type"] = "DNA"
        rec.annotations["topology"] = "linear"
        rec.features = []
        records[rec.id] = rec
    # Lookup aliases only (a GFF3 seqid may drop the version); never scaffold names
    add_version_aliases(records)

    # Parse GFF3 lines
    # Phase 1: Index parent attributes (gene, mRNA)
    parent_attrs: dict[str, dict[str, list[str]]] = {}
    cds_groups: dict[str, list[tuple[str, int, int, int, int, dict[str, list[str]]]]] = {}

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

            attrs: dict[str, list[str]] = {}
            for item in attr_str.split(";"):
                item = item.strip()
                if not item or "=" not in item:
                    continue
                k, v = item.split("=", 1)
                k = k.strip()
                v = v.strip()
                if "," in v:
                    attrs[k] = [val.strip() for val in v.split(",") if val.strip()]
                else:
                    attrs[k] = [v]

            feat_id = attrs.get("ID", [None])[0]
            if feat_id and feat_type.lower() in ("gene", "mrna", "transcript"):
                parent_attrs[feat_id] = attrs

            if feat_type.upper() == "CDS":
                parent_id = attrs.get("Parent", [feat_id])[0] or feat_id or f"{seqid}_{start}_{end}"
                if parent_id not in cds_groups:
                    cds_groups[parent_id] = []
                cds_groups[parent_id].append((seqid, start, end, strand, phase, attrs))

    # Phase 2: Create SeqFeatures
    for group_id, segments in cds_groups.items():
        if not segments:
            continue
        seqid, _, _, strand, _, direct_attrs = segments[0]
        rec = records.get(seqid)
        if rec is None:
            continue

        # Merge parent attributes (from mRNA or gene)
        merged_attrs: dict[str, list[str]] = {}
        # Check parent attributes
        parent_id = direct_attrs.get("Parent", [None])[0]
        if parent_id and parent_id in parent_attrs:
            for k, v in parent_attrs[parent_id].items():
                merged_attrs[k] = list(v)
            grandparent_id = parent_attrs[parent_id].get("Parent", [None])[0]
            if grandparent_id and grandparent_id in parent_attrs:
                for k, v in parent_attrs[grandparent_id].items():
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

        # Build the feature location with exons in transcript order: ascending on the plus
        # strand, descending on the minus strand. CompoundLocation.extract() concatenates the
        # parts in list order and the GenBank writer derives complement(join(...)) from it, so
        # an ascending list on the minus strand scrambles both the protein and the location.
        ordered = sorted(segments, key=lambda s: s[1], reverse=(strand == -1))
        locs = [
            FeatureLocation(seg_start - 1, seg_end, strand=seg_strand)
            for _, seg_start, seg_end, seg_strand, _, _ in ordered
        ]
        location = locs[0] if len(locs) == 1 else CompoundLocation(locs)
        first_phase = ordered[0][4]

        # Standard GenBank qualifiers
        qualifiers: dict[str, list[str]] = {"locus_tag": [locus_tag]}
        if "Name" in merged_attrs:
            qualifiers["gene"] = merged_attrs["Name"]
        if "product" in merged_attrs:
            qualifiers["product"] = merged_attrs["product"]
        if "EC_number" in merged_attrs:
            qualifiers["EC_number"] = merged_attrs["EC_number"]
        if "Dbxref" in merged_attrs:
            qualifiers["db_xref"] = merged_attrs["Dbxref"]
        elif "db_xref" in merged_attrs:
            qualifiers["db_xref"] = merged_attrs["db_xref"]
        if "Ontology_term" in merged_attrs:
            qualifiers.setdefault("Ontology_term", []).extend(merged_attrs["Ontology_term"])
            qualifiers.setdefault("db_xref", []).extend(merged_attrs["Ontology_term"])
        if "note" in merged_attrs:
            qualifiers["note"] = merged_attrs["note"]
        # GFF3 phase of the first coding segment in transcript order -> INSDC /codon_start
        qualifiers["codon_start"] = [str(first_phase + 1)]

        # Preserve all other direct and merged GFF3 attributes (KEGG, EggNog, busco, secreted, transmembrane, etc.)
        for k, v in merged_attrs.items():
            if k not in qualifiers:
                qualifiers[k] = list(v)

        cds_feat = SeqFeature(location, type="CDS", qualifiers=qualifiers)
        protein, reason = derive_cds_translation(cds_feat, rec.seq)
        if protein is not None:
            cds_feat.qualifiers["translation"] = [protein]
        else:
            mark_translation_unavailable(cds_feat, reason or "unknown")
        rec.features.append(cds_feat)

        # Add corresponding gene feature
        gene_start = min(s[1] for s in segments)
        gene_end = max(s[2] for s in segments)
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
    """Export complete genomic assembly augmented with all Step 1 consensus predictions.

    Adds:
    - type="region": Consensus super-BGC with consensus class, tier, tool list, CASSIS, MIBiG and, when
      one lies within the threshold, the nearest candidate captain (``captain_export_facts``, T195).
    - type="cand_cluster": Individual tool prediction intervals with detection class and score.
    - Enriches CDS features inside clusters with /core_gene="true", /gene_kind="biosynthetic", /cluster.
    """
    # De-duplicate records across alias keys
    seen_ids: set[int] = set()
    distinct_records: list[SeqRecord] = []
    for r in records_dict.values():
        if id(r) not in seen_ids:
            seen_ids.add(id(r))
            # Deep copy to leave original records pristine
            distinct_records.append(copy.deepcopy(r))

    # Keyed by record id; the unversioned aliases are lookup keys only, for a report whose BGC
    # names its scaffold without the version (written before T107)
    record_by_scaffold = add_version_aliases({r.id: r for r in distinct_records})

    # 1. Add Consolidated BGCs & Tool Predictions
    for bgc in report.bgcs:
        rec = record_by_scaffold.get(bgc.scaffold)
        if rec is None:
            continue

        tools_list = sorted({ev.tool_name for ev in bgc.tool_predictions})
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
                    f"Step 1 Consensus {bgc.consensus_class} BGC ({bgc.consensus_tier} tier) "
                    f"supported by {len(tools_list)} tool(s): {tools_str}"
                )
            ],
        }
        if bgc.cassis_boundaries:
            reg_qualifiers["cassis_boundaries"] = [f"{bgc.cassis_boundaries[0]}-{bgc.cassis_boundaries[1]}"]
        if bgc.mibig_top_hit:
            reg_qualifiers["mibig_hit"] = [
                f"{bgc.mibig_top_hit.get('accession')}: {bgc.mibig_top_hit.get('description')}"
            ]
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

    SeqIO.write(distinct_records, str(output_file), "genbank")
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
    in that frame, otherwise it is flagged and excluded.
    """
    feats: list[SeqFeature] = []
    for g in bgc.genes:
        g_start = max(0, g.start - bgc.max_start)
        g_end = min(seq_len, g.end - bgc.max_start + 1)
        if g_end <= g_start:
            continue
        strand = g.strand if g.strand in (1, -1) else None
        feat = SeqFeature(
            FeatureLocation(g_start, g_end, strand=strand),
            type="CDS",
            qualifiers={
                "locus_tag": [g.locus_tag],
                "product": [g.product or "hypothetical protein"],
                "codon_start": ["1"],
                "note": [
                    (
                        "single-interval CDS rebuilt from consolidated gene coordinates; "
                        "exon structure and phase unknown"
                    )
                ],
            },
        )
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
        SeqIO.write([record], str(out_file), "genbank")
    except ValueError:
        # Biopython rejects LOCUS names it cannot format (too long or with blanks).
        record.name = re.sub(r"[^A-Za-z0-9_.]", "_", record.name)[:16] or "BGC"
        SeqIO.write([record], str(out_file), "genbank")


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
    reported as usable. No translation is ever fabricated.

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
            sub_rec.id = bgc.consolidated_id
            sub_rec.name = bgc.consolidated_id[:16]
            sub_rec.description = cluster_record_description(bgc)
            sub_rec.annotations["molecule_type"] = "DNA"

            # No CDS annotation inside the window: rebuild intervals from the consolidated genes.
            if not any(f.type == "CDS" for f in sub_rec.features) and bgc.genes:
                sub_rec.features.extend(_cds_features_from_genes(bgc, len(sub_rec.seq)))

            kept: list[SeqFeature] = []
            cds_count = 0
            for feat in sub_rec.features:
                if feat.type != "CDS":
                    kept.append(feat)
                    continue
                cds_count += 1
                if "locus_tag" not in feat.qualifiers:
                    tag = (
                        feat.qualifiers.get("gene", [None])[0]
                        or feat.qualifiers.get("Name", [None])[0]
                        or feat.qualifiers.get("ID", [None])[0]
                        or f"{bgc.consolidated_id}_CDS{cds_count:03d}"
                    )
                    feat.qualifiers["locus_tag"] = [str(tag)]
                tag = str(feat.qualifiers["locus_tag"][0])
                if feature_has_translation(feat):
                    kept.append(feat)
                    continue
                if feature_is_pseudo(feat):
                    dropped.append(f"{tag}: {_translation_unavailable_reason(feat)}")
                    continue
                protein, reason = derive_cds_translation(feat, sub_rec.seq)
                if protein is None:
                    dropped.append(f"{tag}: {reason}")
                    continue
                feat.qualifiers["translation"] = [protein]
                kept.append(feat)
            kept.sort(key=lambda f: (int(f.location.start), int(f.location.end)))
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


