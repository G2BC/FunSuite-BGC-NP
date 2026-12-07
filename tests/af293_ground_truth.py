"""The Af293 ground truth of the audit as tests read it (T459): the loader of ``tests/fixtures/af293/``.

``af293_ground_truth.csv`` holds the 21 characterised secondary-metabolite clusters of *A. fumigatus* Af293
(GCF_000002655.1) that the 2026-10-23 audit curated, with their primary literature; ``af293_locus_tags.tsv`` holds the RefSeq
coordinates of each locus tag. The fixture README says what each column means and how a change is made. This module only
reads them, so the regression test of T449 (``test_af293_regression.py``) and the schema test (``test_af293_ground_truth.py``)
share one reading of the file.

Coordinates are 1-based inclusive, as everywhere in the package.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "af293"
GROUND_TRUTH_CSV = FIXTURE_DIR / "af293_ground_truth.csv"
LOCUS_TAGS_TSV = FIXTURE_DIR / "af293_locus_tags.tsv"
#: The audit's own file (a snapshot kept with the tests), which the fixture's first columns copy cell for cell.
AUDIT_CSV = FIXTURE_DIR.parent / "snapshots" / "af293_ground_truth.csv"

#: The 19 columns of the audit's file, in its order: never edited in the fixture (a correction is a T459 column or note).
AUDIT_COLUMNS = (
    "cluster", "product", "product_class", "backbone_genes", "afu_first", "afu_last", "contig", "start", "end",
    "n_genes", "locus_tags", "boundary_defined", "boundary_basis", "mibig_accession", "mibig_evidence",
    "citation_dois", "notes", "citation_titles", "coordinate_system",
)
#: The columns T459 appends after them.
T459_COLUMNS = (
    "evidence_class", "boundary_source", "scoring_use", "refseq_check", "refseq_symbols", "doi_check", "mibig_check",
    "t459_note",
)
#: The review column, last in the file: ``reviewed`` once the row was accepted in the review of the truth sets, ``auto`` before.
REVIEW_COLUMNS = ("curation_status",)
CURATION_STATUSES = ("auto", "reviewed")

#: The evidence class of a cluster's boundary. The two named classes are never pooled unnamed (plan section 7, Q8);
#: ``not_stated`` is what the audit's file leaves open (a backbone-only cluster has no boundary).
EVIDENCE_CLASSES = ("experimentally_bounded", "literature_gene_set", "not_stated")
#: What the audit's ``boundary_basis`` names as the source of the gene set.
BOUNDARY_SOURCES = ("literature_gene_names", "refseq_gene_names", "mibig_locus", "backbone_only")
#: ``recall_only``: the cluster's backbone counts for recall and its boundary is never scored (plan: backbone-only).
SCORING_USES = ("boundary_and_recall", "recall_only")

#: Chromosome number -> RefSeq accession of Af293 (locus tags AFUA_<n>G<digits>).
CONTIG_OF_CHROMOSOME = {n: f"NC_{7193 + n:06d}.1" for n in range(1, 9)}

LOCUS_TAG = re.compile(r"AFUA_(\d)G\d{5}")
DOI_URL = re.compile(r"https://doi\.org/10\.\d{4,9}/\S+")


@dataclass(frozen=True)
class GroundTruthCluster:
    """One characterised cluster: its RefSeq gene set, backbone genes and the class of evidence behind the boundary."""

    name: str
    product: str
    product_class: str
    contig: str
    start: int
    end: int
    locus_tags: tuple[str, ...]
    backbone_tags: tuple[str, ...]
    boundary_defined: bool
    evidence_class: str
    scoring_use: str
    dois: tuple[str, ...]

    @property
    def scores_boundary(self) -> bool:
        return self.scoring_use == "boundary_and_recall"


def read_rows(path: Path = GROUND_TRUTH_CSV) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_locus_tag_rows(path: Path = LOCUS_TAGS_TSV) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def cluster_of(row: dict[str, str]) -> GroundTruthCluster:
    return GroundTruthCluster(
        name=row["cluster"],
        product=row["product"],
        product_class=row["product_class"],
        contig=row["contig"],
        start=int(row["start"]),
        end=int(row["end"]),
        locus_tags=tuple(row["locus_tags"].split(";")),
        backbone_tags=tuple(re.findall(r"AFUA_\d+G\d+", row["backbone_genes"])),
        boundary_defined=row["boundary_defined"] == "True",
        evidence_class=row["evidence_class"],
        scoring_use=row["scoring_use"],
        dois=tuple(row["citation_dois"].split(";")),
    )


def load_ground_truth(path: Path = GROUND_TRUTH_CSV) -> list[GroundTruthCluster]:
    """The 21 clusters of the fixture, in the audit's order."""
    return [cluster_of(row) for row in read_rows(path)]
