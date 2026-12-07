"""Schema of the Af293 ground truth (T459): ``tests/fixtures/af293/``.

Unit tier. The fixture is the audit's list of 21 characterised clusters of *A. fumigatus* Af293 plus the T459 columns; these
tests load every row and check what a later regression test relies on: the audit's own cells are untouched, the minimum
evidence of plan section 7 is there (a primary DOI, a locus-tag mapping, the evidence class), and the coordinates are the
1-based inclusive RefSeq CDS extents of the listed locus tags (``af293_locus_tags.tsv``, which carries them so that CI checks
it without the genome). ``test_coordinates_follow_the_refseq_gff3`` re-derives that table from the real GFF3 on a host that has
it (integration tier).
"""

from __future__ import annotations

import csv
import importlib.util
import os
import re
from collections import Counter
from pathlib import Path

import pytest

from af293_ground_truth import (
    AUDIT_COLUMNS,
    AUDIT_CSV,
    BOUNDARY_SOURCES,
    CONTIG_OF_CHROMOSOME,
    CURATION_STATUSES,
    DOI_URL,
    EVIDENCE_CLASSES,
    FIXTURE_DIR,
    LOCUS_TAG,
    REVIEW_COLUMNS,
    SCORING_USES,
    T459_COLUMNS,
    load_ground_truth,
    read_locus_tag_rows,
    read_rows,
)

ROWS = read_rows()
CLUSTERS = load_ground_truth()
LOCUS_ROWS = read_locus_tag_rows()
NAMES = [cluster.name for cluster in CLUSTERS]


def _by_name(name: str) -> dict[str, str]:
    return next(row for row in ROWS if row["cluster"] == name)


class TestTheFile:
    def test_has_the_21_clusters_of_the_audit_and_the_columns_in_order(self):
        assert len(ROWS) == 21
        assert len(set(NAMES)) == 21
        with (FIXTURE_DIR / "af293_ground_truth.csv").open(newline="", encoding="utf-8") as handle:
            assert tuple(next(csv.reader(handle))) == AUDIT_COLUMNS + T459_COLUMNS + REVIEW_COLUMNS

    def test_audit_cells_are_copied_unchanged(self):
        # A correction to a number of the audit goes in a T459 column or note, never in these cells (README.md).
        audit_rows = read_rows(AUDIT_CSV)
        assert [row["cluster"] for row in audit_rows] == NAMES
        for audit, ours in zip(audit_rows, ROWS, strict=True):
            assert tuple(audit) == AUDIT_COLUMNS
            for column in AUDIT_COLUMNS:
                assert ours[column] == audit[column], f"{ours['cluster']}: column {column} differs from the audit's file"

    def test_no_cell_is_empty_but_the_ones_that_may_be(self):
        may_be_empty = {"notes", "t459_note", "mibig_evidence"}
        for row in ROWS:
            for column in AUDIT_COLUMNS + T459_COLUMNS + REVIEW_COLUMNS:
                if column not in may_be_empty:
                    assert row[column].strip(), f"{row['cluster']}: {column} is empty"

    def test_every_row_was_accepted_in_the_review(self):
        # The 21 rows were reviewed as they stand; a row added or changed later is ``auto`` until it is read (README.md).
        assert all(row["curation_status"] in CURATION_STATUSES for row in ROWS)
        assert [row["cluster"] for row in ROWS if row["curation_status"] != "reviewed"] == []

    def test_readme_states_how_a_change_is_made(self):
        text = (FIXTURE_DIR / "README.md").read_text(encoding="utf-8").lower()
        assert "pull request" in text and "citation" in text
        assert "1-based inclusive" in text


class TestEachCluster:
    @pytest.mark.parametrize("cluster", CLUSTERS, ids=NAMES)
    def test_coordinates_and_gene_set(self, cluster):
        row = _by_name(cluster.name)
        assert cluster.contig in CONTIG_OF_CHROMOSOME.values()
        assert 1 <= cluster.start <= cluster.end
        tags = cluster.locus_tags
        assert len(tags) == int(row["n_genes"]) == len(set(tags))
        assert (row["afu_first"], row["afu_last"]) == (tags[0], tags[-1])
        assert set(cluster.backbone_tags) <= set(tags) and cluster.backbone_tags
        for tag in tags:
            match = LOCUS_TAG.fullmatch(tag)
            assert match, f"{tag} is not an Af293 locus tag"
            # the digit after AFUA_ is the chromosome: it must agree with the contig
            assert CONTIG_OF_CHROMOSOME[int(match.group(1))] == cluster.contig

    @pytest.mark.parametrize("cluster", CLUSTERS, ids=NAMES)
    def test_minimum_evidence_a_primary_doi_a_locus_tag_mapping_and_the_evidence_class(self, cluster):
        row = _by_name(cluster.name)
        titles = [title.strip() for title in row["citation_titles"].split("||")]
        assert cluster.dois and len(cluster.dois) == len(titles) == len(set(cluster.dois))
        assert all(DOI_URL.fullmatch(doi) for doi in cluster.dois), cluster.dois
        assert all(titles)
        assert cluster.locus_tags
        assert row["evidence_class"] in EVIDENCE_CLASSES
        assert row["boundary_source"] in BOUNDARY_SOURCES
        assert row["scoring_use"] in SCORING_USES
        # the stated coordinate system: RefSeq of this assembly, 1-based inclusive
        assert "GCF_000002655.1" in row["coordinate_system"] and "1-based inclusive" in row["coordinate_system"]

    @pytest.mark.parametrize("cluster", CLUSTERS, ids=NAMES)
    def test_boundary_and_scoring_rules(self, cluster):
        row = _by_name(cluster.name)
        assert row["boundary_defined"] in ("True", "False")
        if cluster.boundary_defined:
            # a bounded cluster scores its boundary; its evidence class is one the audit's basis states
            assert cluster.scoring_use == "boundary_and_recall"
            assert cluster.evidence_class in ("experimentally_bounded", "literature_gene_set")
            assert row["boundary_source"] != "backbone_only"
        else:
            # a backbone-only cluster counts for recall only and has no boundary to class (plan section 7, Q8)
            assert cluster.scoring_use == "recall_only"
            assert cluster.evidence_class == "not_stated"
            assert row["boundary_source"] == "backbone_only"
            assert len(cluster.locus_tags) == 1 == len(cluster.backbone_tags)

    def test_the_two_classes_are_never_pooled_unnamed(self):
        counts = Counter(cluster.evidence_class for cluster in CLUSTERS)
        assert set(counts) <= set(EVIDENCE_CLASSES)
        # The audit's file states no experimental delimitation of any boundary, so none is `experimentally_bounded`;
        # promoting one is a reviewed change with its citation (README.md).
        assert counts == {"literature_gene_set": 19, "not_stated": 2}

    def test_no_locus_tag_belongs_to_two_clusters(self):
        tags = Counter(tag for cluster in CLUSTERS for tag in cluster.locus_tags)
        assert not [tag for tag, n in tags.items() if n > 1]
        assert sum(tags.values()) == 158


class TestLocusTagTable:
    def test_one_row_per_locus_tag_of_each_cluster_in_order(self):
        assert [(row["cluster"], row["locus_tag"]) for row in LOCUS_ROWS] == [
            (cluster.name, tag) for cluster in CLUSTERS for tag in cluster.locus_tags
        ]

    @pytest.mark.parametrize("cluster", CLUSTERS, ids=NAMES)
    def test_start_end_are_the_min_max_cds_extent_of_the_locus_tags(self, cluster):
        rows = [row for row in LOCUS_ROWS if row["cluster"] == cluster.name]
        assert {row["contig"] for row in rows} == {cluster.contig}
        assert min(int(row["cds_start"]) for row in rows) == cluster.start
        assert max(int(row["cds_end"]) for row in rows) == cluster.end

    def test_each_row_is_a_valid_extent(self):
        for row in LOCUS_ROWS:
            gene_start, gene_end = int(row["gene_start"]), int(row["gene_end"])
            cds_start, cds_end = int(row["cds_start"]), int(row["cds_end"])
            assert 1 <= gene_start <= cds_start <= cds_end <= gene_end, row["locus_tag"]
            assert row["strand"] in ("+", "-")

    def test_the_derived_columns_agree_with_the_table(self):
        for row in ROWS:
            tags = [r for r in LOCUS_ROWS if r["cluster"] == row["cluster"]]
            n = len(tags)
            assert row["refseq_check"].startswith(f"{n}/{n} locus tags found")
            named = sum(1 for r in tags if r["gene_symbol"])
            assert row["refseq_symbols"].startswith(f"{named}/{n} locus tags carry a gene symbol")
            doi_n = len(row["citation_dois"].split(";"))
            assert row["doi_check"].startswith(f"{doi_n}/{doi_n} DOIs resolve")

    def test_the_symbol_gaps_the_audits_basis_does_not_state_are_flagged_in_the_note(self):
        # Where RefSeq names fewer locus tags than the audit's "RefSeq gene names" basis implies, t459_note says so.
        for row in ROWS:
            tags = [r for r in LOCUS_ROWS if r["cluster"] == row["cluster"]]
            named = sum(1 for r in tags if r["gene_symbol"])
            if row["boundary_source"] == "refseq_gene_names" and named < len(tags):
                assert "RefSeq" in row["t459_note"], row["cluster"]


def _builder():
    spec = importlib.util.spec_from_file_location("af293_build_locus_tags", FIXTURE_DIR / "build_locus_tags.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.integration
def test_coordinates_follow_the_refseq_gff3():
    # FUNSUITE_AF293_GFF3: the NCBI RefSeq GFF3 of GCF_000002655.1 (ASM265v1), the file named in the fixture README
    # (checkout: data/genomes/GCF_000002655.1/GCF_000002655.1_ASM265v1_genomic.gff).
    variable = "FUNSUITE_AF293_GFF3"
    value = os.environ.get(variable)
    if not value or not Path(value).is_file():
        pytest.skip(f"{variable} is not set to the RefSeq GFF3 of GCF_000002655.1 (ASM265v1): tests/fixtures/af293/README.md")
    text = _builder().build(Path(value))
    assert (FIXTURE_DIR / "af293_locus_tags.tsv").read_text(encoding="utf-8") == text
    # and the locus-tag table the clusters' start/end rest on is the one the GFF3 gives
    assert re.search(r"AFUA_6G09660\tgliotoxin\tNC_007199.1\t-\t2352620\t2359124\t2352620\t2359124\tgliP", text)
