"""Reader of the truth sets of the held-out genomes (``tests/benchmark/truth_sets/<assembly>/``).

One folder per assembly. ``clusters.csv`` has the columns that ``tests/benchmark/curated_holdout_af293.py`` reads (``cluster``, ``contig``, ``start``,
``end``, ``locus_tags`` separated by ``;``, ``backbone_genes``, ``mibig_accession``) plus the columns of the README, so the benchmark script reads it
unchanged. ``curation_status`` is ``reviewed`` for a row that was accepted in the review of the sets and ``auto`` for a row that was drafted and
not yet read: a metric is published on reviewed rows only (``load_clusters(assembly, reviewed_only=True)``).

Coordinates are 1-based inclusive CDS extents of the RefSeq annotation of the assembly, as in ``tests/fixtures/af293/``.
"""

from __future__ import annotations

import csv
import gzip
import re
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).resolve().parent

#: The assemblies with a folder, and what each is. For *P. rubens* the calibration uses ``GCF_000226395.1``, the assembly of Wisconsin 54-1255, the strain
#: of every MIBiG entry of the species. ``GCF_028828025.1`` is strain IBT 27055 and is not used; its empty set is kept as the record of why.
ASSEMBLIES: dict[str, str] = {
    "GCF_000011425.1": "Aspergillus nidulans FGSC A4",
    "GCF_000149615.1": "Aspergillus terreus NIH2624",
    "GCF_028828025.1": "Penicillium rubens IBT 27055",
    "GCF_000226395.1": "Penicillium rubens Wisconsin 54-1255",
    "GCF_000240135.3": "Fusarium graminearum PH-1",
    "GCF_000143535.2": "Botrytis cinerea B05.10",
}

EVIDENCE_CLASSES = ("experimentally_bounded", "literature_gene_set")
#: ``reviewed``: the row was accepted in the review of the sets. ``auto``: drafted, not yet read.
CURATION_STATUSES = ("auto", "reviewed")
#: What the entry's organism says about the assembly's strain. ``strain_by_sequence_record``: the entry is filed under the species or under another
#: species name, and the sequence record of its locus names the strain. ``not_assessed``: a row with no MIBiG entry.
ORGANISM_MATCHES = ("strain", "species_level_strain_not_stated", "strain_by_sequence_record", "not_assessed")
#: How a row's locus tags were found. ``literature_gene_names``: the genes a primary paper names, each placed through the reviewed UniProtKB entry of the
#: gene (``literature_genes.tsv`` has one line per locus tag); the row's MIBiG entry, if any, is named for its compounds and its gene set is not used.
LOCUS_TAG_BASES = ("exact_protein_sequence", "annotation_gene_symbol", "literature_gene_names")
KEY_SOURCES = ("MIBiG", "MIBiG (retired entry)", "PubChem (exact name)", "PubChem (CID)")

CLUSTER_COLUMNS = (
    "cluster", "product", "product_class", "backbone_genes", "backbone_basis", "backbone_only", "contig", "start", "end", "n_genes", "locus_tags",
    "locus_tag_basis", "locus_tags_complete", "unlisted_genes_inside_span", "mibig_proteins", "mibig_proteins_mapped", "unmapped_proteins",
    "ambiguous_proteins", "evidence_class", "class_basis", "boundary_doi", "organism_match", "mibig_accession", "mibig_status", "mibig_locus",
    "mibig_locus_evidence", "primary_doi", "primary_reference", "doi_check", "other_dois", "curation_status", "notes",
)
COMPOUND_COLUMNS = ("cluster", "compound", "inchikey", "key_source", "mibig_accession", "note")
NOT_INCLUDED_COLUMNS = (
    "candidate", "kind", "mibig_accession", "mibig_status", "mibig_organism", "organism_match", "n_proteins", "n_exact", "reason", "detail",
)
ENTRY_COLUMNS = (
    "mibig_accession", "status", "organism", "taxid", "organism_match", "compounds", "n_proteins", "n_exact", "n_ambiguous", "n_unmapped", "disposition",
)
COORDINATE_COLUMNS = ("locus_tag", "contig", "strand", "cds_start", "cds_end", "gene_symbol", "old_locus_tag", "product")
#: ``literature_genes.tsv``: one line per locus tag of a ``literature_gene_names`` row (a folder without such a row has no file).
LITERATURE_GENE_COLUMNS = (
    "cluster", "gene", "locus_tag", "annotation_protein", "uniprot_accession", "uniprot_locus_names", "uniprot_refseq", "row_references_cited",
    "sequence_check",
)

DOI_URL = re.compile(r"https://doi\.org/10\.\d{4,9}/\S+")
INCHIKEY = re.compile(r"[A-Z]{14}-[A-Z]{10}-[A-Z]")
MIBIG_ACCESSION = re.compile(r"BGC\d{7}")
UNIPROT_ACCESSION = re.compile(r"[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2}")


@dataclass(frozen=True)
class TruthCluster:
    """One cluster: what a benchmark needs of a row."""

    name: str
    contig: str
    start: int
    end: int
    locus_tags: tuple[str, ...]
    backbone_tags: tuple[str, ...]
    backbone_only: bool
    evidence_class: str
    primary_doi: str
    mibig_accessions: tuple[str, ...]
    curation_status: str

    @property
    def scores_boundary(self) -> bool:
        """A backbone-only cluster counts for recall only; its boundary is never scored."""
        return not self.backbone_only

    @property
    def reviewed(self) -> bool:
        """The row was accepted in the review of the sets; a row that is still ``auto`` supports no published metric."""
        return self.curation_status == "reviewed"


def read_table(assembly: str, name: str, delimiter: str = ",") -> list[dict[str, str]]:
    with (FOLDER / assembly / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter=delimiter))


def read_header(assembly: str, name: str, delimiter: str = ",") -> tuple[str, ...]:
    with (FOLDER / assembly / name).open(newline="", encoding="utf-8") as handle:
        return tuple(next(csv.reader(handle, delimiter=delimiter)))


def locus_tags(assembly: str) -> frozenset[str]:
    """Every protein-coding locus tag of the assembly's RefSeq annotation (``locus_tags.txt.gz``)."""
    with gzip.open(FOLDER / assembly / "locus_tags.txt.gz", "rt", encoding="utf-8") as handle:
        return frozenset(line.strip() for line in handle if line.strip())


def coordinates(assembly: str) -> dict[str, dict[str, str]]:
    """The CDS extents of the locus tags the clusters use (``locus_tag_coordinates.tsv``)."""
    return {row["locus_tag"]: row for row in read_table(assembly, "locus_tag_coordinates.tsv", "\t")}


def literature_genes(assembly: str) -> list[dict[str, str]]:
    """The gene, reviewed UniProtKB entry and sequence check behind each locus tag of the ``literature_gene_names`` rows (``literature_genes.tsv``).

    Empty for an assembly that has no such row: the file is then absent.
    """
    if not (FOLDER / assembly / "literature_genes.tsv").is_file():
        return []
    return read_table(assembly, "literature_genes.tsv", "\t")


def cluster_of(row: dict[str, str]) -> TruthCluster:
    tags = tuple(row["locus_tags"].split(";")) if row["locus_tags"] else ()
    backbone = tuple(row["backbone_genes"].split(";")) if row["backbone_genes"] else ()
    return TruthCluster(
        name=row["cluster"],
        contig=row["contig"],
        start=int(row["start"]),
        end=int(row["end"]),
        locus_tags=tags,
        backbone_tags=backbone,
        backbone_only=row["backbone_only"] == "true",
        evidence_class=row["evidence_class"],
        primary_doi=row["primary_doi"],
        mibig_accessions=tuple(MIBIG_ACCESSION.findall(row["mibig_accession"])),
        curation_status=row["curation_status"],
    )


def load_clusters(assembly: str, reviewed_only: bool = False) -> list[TruthCluster]:
    """The clusters of an assembly; with ``reviewed_only`` the rows a metric may be published on."""
    clusters = [cluster_of(row) for row in read_table(assembly, "clusters.csv")]
    return [c for c in clusters if c.reviewed] if reviewed_only else clusters
