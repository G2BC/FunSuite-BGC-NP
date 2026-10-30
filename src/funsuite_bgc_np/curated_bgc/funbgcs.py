"""``funbgcs_clusters.jsonl``: the FBGC entries of FunBGCs with their genes and positions (T596).

Three pinned sources are joined (the join is by entry id, and, inside an entry, by position):

* ``proteins.csv`` of ``ydmatsd/funbgcex`` at the ``refhits`` pin (:data:`funsuite_bgc_np.refhits_db.FUNBGCS`): per protein its
  ``PROT######`` id, the curated protein name, the organism, the entry, the metabolite and the sequence. Its rows are the genes.
* ``fungal_BGCs/FBGC/<id>.gb`` of ``ydmatsd/funbgcex-data`` at its pinned commit (MIT; 800 files, FBGC00001-FBGC00800): the
  entry's GenBank record, from which each gene takes its position (1-based inclusive, strand, exons), symbol, NCBI protein id and
  the entry its NCBI taxon id. The CDS of a record are in the order of the entry's rows in ``proteins.csv``, so the genes are
  matched by position and **the sequences are compared** (the GenBank translation against the ``proteins.csv`` sequence, by
  sequence key): a mismatch outside :data:`KNOWN_DIVERGENT_PROTEINS`, or a different number of CDS and rows, stops the build.
  The entries FBGC00801-FBGC00872 have no record: their genes have an order and no position (``position_basis``
  ``proteins_csv_order``).
* ``fungal_BGCs/fungal_BGCs.xlsx`` (same repository): per entry (FBGC00001-FBGC00802 and the FPROT entries) the representative
  metabolite, the organism and the primary reference (PubMed id, DOI). Read with the standard library: an xlsx is a zip of XML.

FunBGCs records no per-protein evidence, so none is claimed. A taxon id is the ``db_xref`` of the GenBank record only: the
organism's name is not resolved (against the pinned taxonomy 57 of 386 unique name matches of the FunBGCs organisms named another
taxon than the record's own).
"""

from __future__ import annotations

import csv
import re
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from Bio import SeqIO

from ..annotation_contract import NoUsableTranslation, normalize_translation, sequence_key
from ..taxonomy import Taxonomy
from .records import POSITION_GENBANK, POSITION_PROTEINS_CSV_ORDER, FunbgcsCluster, FunbgcsGene

#: The columns of ``proteins.csv`` (the first, unnamed, is a row index), the same the ``refhits`` parser demands.
PROTEINS_COLUMNS: tuple[str, ...] = ("", "protein ID", "protein", "source", "FBGC or FPROT ID", "metabolite", "sequence", "gene number")
FBGC_ID = re.compile(r"^FBGC\d{5}$")

#: Where the pinned repository keeps the files this module reads.
GENBANK_DIR = "fungal_BGCs/FBGC"
XLSX_PATH = "fungal_BGCs/fungal_BGCs.xlsx"

#: The proteins whose GenBank translation is not the ``proteins.csv`` sequence (measured on the pinned data, 2026-10-30: 6 of
#: 5,630): ``(entry, PROT id)``. The two files describe different gene models of the protein (for FBGC00069's vrtI 413 against
#: 324 residues, with no common start). The ``proteins.csv`` sequence is the one FunBGCeX and the ``refhits`` search use, so it is
#: the gene's ``sequence_key``; the GenBank position is kept and flagged ``translation_agrees: false``. A divergence outside this
#: list is a build error (the pinned data cannot change, so it would be a bug of this reader).
KNOWN_DIVERGENT_PROTEINS: frozenset[tuple[str, str]] = frozenset(
    {
        ("FBGC00069", "PROT000729"),  # vrtI
        ("FBGC00069", "PROT000731"),  # vrtB
        ("FBGC00069", "PROT000734"),  # vrtE
        ("FBGC00123", "PROT001216"),  # g430
        ("FBGC00307", "PROT002814"),  # sdnH
        ("FBGC00307", "PROT002820"),  # sdnN
    }
)


class FunbgcsInconsistent(RuntimeError):
    """The pinned FunBGCs files do not agree in a way this reader does not know (a different number of genes, a translation
    that differs from ``proteins.csv`` outside :data:`KNOWN_DIVERGENT_PROTEINS`, a malformed spreadsheet)."""


@dataclass(frozen=True)
class ProteinRow:
    """One row of ``proteins.csv``."""

    prot_id: str
    name: str
    organism: str
    entry: str
    metabolite: str
    sequence: str
    gene_number: int | None


def _count(text: str) -> int | None:
    """``gene number`` as ``proteins.csv`` writes it (``9.0``: a float column); empty for an entry with no count."""
    text = text.strip()
    if not text:
        return None
    number = float(text)
    if number != int(number):
        raise FunbgcsInconsistent(f"proteins.csv: the gene number {text!r} is not a whole number")
    return int(number)


def read_proteins_csv(path: Path) -> list[ProteinRow]:
    """The rows of ``proteins.csv``, in file order."""
    rows: list[ProteinRow] = []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != PROTEINS_COLUMNS:
            raise FunbgcsInconsistent(f"{Path(path).name} does not have the columns {PROTEINS_COLUMNS}")
        for row in reader:
            rows.append(
                ProteinRow(
                    row["protein ID"].strip(),
                    row["protein"].strip(),
                    row["source"].strip(),
                    row["FBGC or FPROT ID"].strip(),
                    row["metabolite"].strip(),
                    row["sequence"],
                    _count(row["gene number"]),
                )
            )
    return rows


# ---- the spreadsheet (standard library: an xlsx is a zip of XML parts)

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS = {"m": _MAIN}


@dataclass(frozen=True)
class CuratedRow:
    """One row of ``fungal_BGCs.xlsx``: the entry's representative metabolite, organism and primary reference (``pmid`` is
    ``None`` where the sheet says ``na``)."""

    entry: str
    metabolite: str | None
    organism: str | None
    pmid: str | None
    doi: str | None


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
    strings = []
    for item in root.findall("m:si", _NS):
        # the visible text only: plain <t> and the <t> of rich-text runs, never <rPh> (the phonetic guide of East Asian text)
        parts = [t.text or "" for t in item.findall("m:t", _NS)]
        parts += [t.text or "" for run in item.findall("m:r", _NS) for t in run.findall("m:t", _NS)]
        strings.append("".join(parts))
    return strings


def read_curated_table(path: Path) -> dict[str, CuratedRow]:
    """The entries of ``fungal_BGCs.xlsx`` (the FBGC and FPROT rows) by id. The sheet is checked against the layout this reader
    knows (one sheet; header rows ``FBGC/FPROT no.``, ``Representative metabolite``, ``Organism``, ``Primary reference``,
    ``PubMed ID``, ``DOI``): any other layout stops the build."""
    with zipfile.ZipFile(path) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        sheets = workbook.findall("m:sheets/m:sheet", _NS)
        if len(sheets) != 1:
            raise FunbgcsInconsistent(f"{Path(path).name} holds {len(sheets)} sheets, not 1")
        strings = _shared_strings(archive)
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    rows: dict[int, dict[str, str]] = {}
    for row in sheet.findall("m:sheetData/m:row", _NS):
        cells: dict[str, str] = {}
        for cell in row.findall("m:c", _NS):
            value = cell.find("m:v", _NS)
            if value is None or value.text is None:
                continue
            text = strings[int(value.text)] if cell.get("t") == "s" else value.text
            column = re.match(r"[A-Z]+", cell.get("r", ""))
            if column and text.strip():
                cells[column.group(0)] = text.strip()
        rows[int(row.get("r", "0"))] = cells
    expected_head = {
        1: {"A": "FBGC/FPROT no.", "B": "Representative metabolite", "C": "Organism", "D": "Primary reference"},
        2: {"D": "PubMed ID", "E": "DOI"},
    }
    for number, head in expected_head.items():
        if rows.get(number) != head:
            raise FunbgcsInconsistent(f"{Path(path).name}: row {number} is {rows.get(number)}, not the header {head}")
    table: dict[str, CuratedRow] = {}
    for number in sorted(rows):
        cells = rows[number]
        entry = cells.get("A", "")
        if not (FBGC_ID.match(entry) or re.match(r"^FPROT\d{5}$", entry)):
            continue
        if entry in table:
            raise FunbgcsInconsistent(f"{Path(path).name}: {entry} appears twice")
        pmid = cells.get("D")
        table[entry] = CuratedRow(
            entry,
            cells.get("B"),
            cells.get("C"),
            None if pmid in (None, "na") else pmid,
            cells.get("E"),
        )
    return table


# ---- the GenBank records


@dataclass(frozen=True)
class GenbankCds:
    """A CDS of an entry's GenBank record, as the record writes it."""

    start: int
    end: int
    strand: int
    exons: tuple[tuple[int, int], ...]
    gene: str | None
    label: str | None
    locus_tag: str | None
    product: str | None
    protein_id: str | None
    translation: str
    pseudogene: bool


@dataclass(frozen=True)
class GenbankRecord:
    """An entry's GenBank record: its length, the NCBI taxon id of its ``source`` feature (``db_xref`` ``taxon:<id>``; ``None``
    where there is none) with that feature's ``/organism``, and its CDS in file order."""

    accession: str
    length: int
    taxid: int | None
    taxon_organism: str | None
    cds: tuple[GenbankCds, ...]


def _first(qualifiers: Mapping[str, Sequence[str]], key: str) -> str | None:
    values = qualifiers.get(key)
    return values[0].strip() or None if values else None


def parse_genbank(path: Path) -> GenbankRecord:
    """The GenBank record of an entry (Biopython's parser, the one the consolidation reads GenBank with). A coordinate is
    1-based inclusive: Biopython's 0-based half-open start is moved by one, the end is as it is. A CDS whose parts lie on both
    strands is an error (the repository's rule: no strand is ever defaulted)."""
    record = SeqIO.read(str(path), "genbank")
    taxid: int | None = None
    organism: str | None = None
    for feature in record.features:
        if feature.type != "source":
            continue
        for xref in feature.qualifiers.get("db_xref", []):
            if xref.startswith("taxon:") and taxid is None:
                taxid = int(xref.removeprefix("taxon:"))
                organism = _first(feature.qualifiers, "organism")
    cds: list[GenbankCds] = []
    for feature in record.features:
        if feature.type != "CDS":
            continue
        strands = {part.strand for part in feature.location.parts}
        if len(strands) != 1 or strands == {None} or strands == {0}:
            raise FunbgcsInconsistent(f"{path.name}: a CDS with the strands {sorted(map(str, strands))} has no single strand")
        exons = tuple(sorted((int(part.start) + 1, int(part.end)) for part in feature.location.parts))
        qualifiers = feature.qualifiers
        translation = _first(qualifiers, "translation")
        if translation is None:
            raise FunbgcsInconsistent(f"{path.name}: a CDS at {exons[0][0]}..{exons[-1][1]} has no translation")
        cds.append(
            GenbankCds(
                exons[0][0],
                exons[-1][1],
                int(strands.pop()),
                exons,
                _first(qualifiers, "gene"),
                _first(qualifiers, "label"),
                _first(qualifiers, "locus_tag"),
                _first(qualifiers, "product"),
                _first(qualifiers, "protein_id"),
                translation,
                "pseudogene" in qualifiers,
            )
        )
    return GenbankRecord(record.name, len(record.seq), taxid, organism, tuple(cds))


# ---- the join


def _key(sequence: str) -> str | None:
    try:
        return sequence_key(sequence)
    except NoUsableTranslation:
        return None


def _gene_without_record(order: int, row: ProteinRow) -> FunbgcsGene:
    return FunbgcsGene(
        order=order,
        prot_id=row.prot_id,
        name=row.name or None,
        position_basis=POSITION_PROTEINS_CSV_ORDER,
        length=len(normalize_translation(row.sequence)),
        sequence_key=_key(row.sequence),
    )


def _gene_with_record(order: int, row: ProteinRow, cds: GenbankCds) -> FunbgcsGene:
    key, genbank_key = _key(row.sequence), _key(cds.translation)
    agrees = normalize_translation(row.sequence) == normalize_translation(cds.translation)  # equal as proteins, whether or not usable
    return FunbgcsGene(
        order=order,
        prot_id=row.prot_id,
        name=row.name or None,
        position_basis=POSITION_GENBANK,
        gene=cds.gene,
        label=cds.label,
        locus_tag=cds.locus_tag,
        genbank_product=cds.product,
        ncbi_protein_id=cds.protein_id,
        start=cds.start,
        end=cds.end,
        strand=cds.strand,
        exons=cds.exons if len(cds.exons) > 1 else (),
        pseudogene=True if cds.pseudogene else None,
        length=len(normalize_translation(row.sequence)),
        sequence_key=key,
        genbank_sequence_key=genbank_key,
        translation_agrees=agrees,
    )


def build_clusters(
    rows: Sequence[ProteinRow],
    curated: Mapping[str, CuratedRow],
    genbank_dir: Path,
    taxonomy: Taxonomy,
    known_divergences: Iterable[tuple[str, str]] = KNOWN_DIVERGENT_PROTEINS,
) -> list[FunbgcsCluster]:
    """Every FBGC entry of ``rows`` as a :class:`FunbgcsCluster`, sorted by id. ``genbank_dir`` holds ``<id>.gb`` for the entries
    that have a record. The FPROT entries (single proteins of the same ``proteins.csv``) are not clusters and are left out."""
    by_entry: dict[str, list[ProteinRow]] = {}
    for row in rows:
        if FBGC_ID.match(row.entry):
            by_entry.setdefault(row.entry, []).append(row)
    allowed = set(known_divergences)
    seen_divergences: set[tuple[str, str]] = set()
    clusters: list[FunbgcsCluster] = []
    for entry in sorted(by_entry):
        entry_rows = by_entry[entry]
        counts = {row.gene_number for row in entry_rows}
        if counts != {len(entry_rows)}:
            raise FunbgcsInconsistent(f"{entry}: proteins.csv gives {len(entry_rows)} rows and the gene numbers {sorted(counts)}")
        organisms, metabolites = {r.organism for r in entry_rows}, {r.metabolite for r in entry_rows}
        if len(organisms) != 1 or len(metabolites) != 1:
            raise FunbgcsInconsistent(f"{entry}: proteins.csv names several organisms or metabolites for one entry")
        path = Path(genbank_dir) / f"{entry}.gb"
        record = parse_genbank(path) if path.is_file() else None
        if record is None:
            genes = tuple(_gene_without_record(index, row) for index, row in enumerate(entry_rows, start=1))
            basis = POSITION_PROTEINS_CSV_ORDER
        else:
            if record.accession != entry:
                raise FunbgcsInconsistent(f"{path.name} is the record {record.accession}")
            if len(record.cds) != len(entry_rows):
                raise FunbgcsInconsistent(f"{entry}: the GenBank record has {len(record.cds)} CDS, proteins.csv {len(entry_rows)} rows")
            genes = tuple(_gene_with_record(index, row, cds) for index, (row, cds) in enumerate(zip(entry_rows, record.cds, strict=True), start=1))
            for gene in genes:
                if gene.translation_agrees is False:
                    if (entry, gene.prot_id) not in allowed:
                        raise FunbgcsInconsistent(
                            f"{entry}: the GenBank translation of {gene.prot_id} (CDS {gene.order}) is not its proteins.csv sequence, "
                            "and this divergence is not one of the known ones"
                        )
                    seen_divergences.add((entry, gene.prot_id))
            basis = POSITION_GENBANK
        table = curated.get(entry)
        taxid = record.taxid if record else None
        resolved = taxonomy.lineage(taxid) if taxid is not None else None
        clusters.append(
            FunbgcsCluster(
                fbgc_id=entry,
                organism=entry_rows[0].organism or None,
                metabolite=entry_rows[0].metabolite or None,
                position_basis=basis,
                genes=genes,
                taxid=taxid,
                taxid_current=resolved.taxid if resolved is not None and resolved.found else None,
                taxon_organism=record.taxon_organism if record else None,
                representative_metabolite=table.metabolite if table else None,
                curated_table_organism=table.organism if table else None,
                pmid=table.pmid if table else None,
                doi=table.doi if table else None,
                record_length=record.length if record else None,
                gene_count=len(entry_rows),
            )
        )
    with_record = {cluster.fbgc_id for cluster in clusters if cluster.position_basis == POSITION_GENBANK}
    missing = {pair for pair in allowed - seen_divergences if pair[0] in with_record}  # a known divergence of an entry this build has
    if missing:
        raise FunbgcsInconsistent(f"known divergent proteins that this build did not find divergent: {sorted(missing)}")
    return clusters


def cluster_summary(clusters: Sequence[FunbgcsCluster]) -> dict[str, Any]:
    """The counts the manifest records."""
    genes = [gene for cluster in clusters for gene in cluster.genes]
    return {
        "fbgc_entries": len(clusters),
        "position_basis_genbank": sum(1 for c in clusters if c.position_basis == POSITION_GENBANK),
        "position_basis_proteins_csv_order": sum(1 for c in clusters if c.position_basis == POSITION_PROTEINS_CSV_ORDER),
        "genes": len(genes),
        "genes_with_position": sum(1 for g in genes if g.start is not None),
        "genes_with_ncbi_protein_id": sum(1 for g in genes if g.ncbi_protein_id),
        "genes_with_symbol": sum(1 for g in genes if g.gene),
        "genes_without_usable_sequence": sum(1 for g in genes if g.sequence_key is None),
        "entries_with_taxid": sum(1 for c in clusters if c.taxid is not None),
        "entries_with_curated_table_row": sum(1 for c in clusters if c.representative_metabolite or c.curated_table_organism or c.doi),
        "entries_with_pmid": sum(1 for c in clusters if c.pmid),
        "entries_with_doi": sum(1 for c in clusters if c.doi),
        "translation_divergences": sorted(f"{c.fbgc_id}:{g.prot_id}" for c in clusters for g in c.genes if g.translation_agrees is False),
    }
