"""Unit tests for antiSMASH-style MIBiG KnownClusterBlast engine."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.consolidation.merger import RawBGC
from funsuite_bgc_np.mibig_blast import (
    MibigClusterDef,
    annotate_raw_bgcs_with_mibig,
    extract_bgc_cds_proteins,
    find_mibig_database,
    parse_mibig_clusters_txt,
    score_knownclusterblast_hits,
)


@pytest.fixture
def sample_clusters_txt(tmp_path: Path) -> Path:
    clusters_file = tmp_path / "clusters.txt"
    content = (
        "BGC0000001\tAflatoxin\t1\tPKS\tprotA;protB\tprotA;protB;protC;protD\n"
        "BGC0000002\tPenicillin\t2\tNRP\tprotP1\tprotP1;protP2;protP3\n"
    )
    clusters_file.write_text(content)
    return clusters_file


class TestMibigBlast:
    """Test MIBiG KnownClusterBlast database parsing and scoring."""

    def test_parse_mibig_clusters_txt(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)
        assert "BGC0000001" in clusters
        c1 = clusters["BGC0000001"]
        assert c1.description == "Aflatoxin"
        assert c1.cluster_type == "PKS"
        assert c1.core_proteins == ["protA", "protB"]
        assert c1.all_proteins == ["protA", "protB", "protC", "protD"]

        assert "BGC0000002" in clusters
        c2 = clusters["BGC0000002"]
        assert c2.description == "Penicillin"
        assert c2.core_proteins == ["protP1"]

    def test_find_mibig_database_real_or_missing(self):
        try:
            dmnd, fasta, clusters = find_mibig_database()
            assert dmnd.is_file()
            assert clusters.is_file()
        except FileNotFoundError as err:
            assert "MIBiG KnownClusterBlast database not found" in str(err)
            assert "funsuite setup" in str(err)

    def test_extract_bgc_cds_proteins(self):
        # Create assembly record with CDS
        seq = Seq("ATGGCCATTGTAATGGGCCGCTGAAAGGGTGCCCGATAG")
        rec = SeqRecord(seq, id="scaffold_1")
        cds1 = SeqFeature(
            FeatureLocation(0, 21, strand=1),
            type="CDS",
            qualifiers={"locus_tag": ["GENE_001"], "translation": ["MAIVMGR"]},
        )
        rec.features.append(cds1)

        raw_bgc = RawBGC(
            tool_name="antismash",
            original_id="region01",
            scaffold="scaffold_1",
            start=1,
            end=25,
            raw_class="PKS",
        )

        prots = extract_bgc_cds_proteins("antismash_region01", raw_bgc, {"scaffold_1": rec})
        # Note: length >= 10 check filters short mock seqs unless >= 10 aa
        # Let's test with a longer translation
        cds1.qualifiers["translation"] = ["MAIVMGRKKKKLLLL"]
        prots2 = extract_bgc_cds_proteins("antismash_region01", raw_bgc, {"scaffold_1": rec})
        assert len(prots2) == 1
        assert prots2[0][0] == "antismash_region01___GENE_001"
        assert prots2[0][1] == "MAIVMGRKKKKLLLL"

    def test_score_knownclusterblast_hits(self, sample_clusters_txt: Path):
        clusters = parse_mibig_clusters_txt(sample_clusters_txt)

        # Mock diamond hits
        mock_hits = [
            {
                "query": "BGC_A___gene1",
                "target": "protA",
                "pident": 85.0,
                "length": 300,
                "evalue": 1e-50,
                "bitscore": 450.0,
            },
            {
                "query": "BGC_A___gene2",
                "target": "protB",
                "pident": 78.0,
                "length": 250,
                "evalue": 1e-40,
                "bitscore": 380.0,
            },
            {
                "query": "BGC_B___gene1",
                "target": "protP1",
                "pident": 95.0,
                "length": 400,
                "evalue": 1e-90,
                "bitscore": 750.0,
            },
        ]

        scored = score_knownclusterblast_hits(mock_hits, clusters)
        assert "BGC_A" in scored
        hits_a = scored["BGC_A"]
        assert len(hits_a) > 0
        top_a = hits_a[0]
        assert top_a["accession"] == "BGC0000001"
        assert top_a["description"] == "Aflatoxin"
        assert top_a["matched_genes_count"] == 2
        # Matched 2 of 4 proteins = 50%
        assert top_a["similarity"] == 50.0
        assert top_a["bitscore"] == 830.0

        assert "BGC_B" in scored
        hits_b = scored["BGC_B"]
        top_b = hits_b[0]
        assert top_b["accession"] == "BGC0000002"
        assert top_b["similarity"] == round((1 / 3) * 100, 1)

    @patch("funsuite_bgc_np.mibig_blast.find_mibig_database")
    @patch("funsuite_bgc_np.mibig_blast.run_diamond_search")
    def test_annotate_raw_bgcs_with_mibig(
        self, mock_search, mock_find_db, tmp_path: Path, sample_clusters_txt: Path
    ):
        mock_find_db.return_value = (
            tmp_path / "proteins.dmnd",
            tmp_path / "proteins.fasta",
            sample_clusters_txt,
        )

        mock_search.return_value = [
            {
                "query": "antismash_region01___GENE_001",
                "target": "protA",
                "pident": 90.0,
                "length": 300,
                "evalue": 1e-60,
                "bitscore": 500.0,
            }
        ]

        raw_bgc = RawBGC(
            tool_name="antismash",
            original_id="region01",
            scaffold="scaffold_1",
            start=1000,
            end=5000,
            raw_class="PKS",
            gene_annotations={
                "GENE_001": {"translation": "MTESTPROTEINSEQUENCELONG12345"}
            },
        )

        out_dir = tmp_path / "mibig_out"
        count = annotate_raw_bgcs_with_mibig(
            raw_bgcs=[raw_bgc],
            assembly_records=None,
            output_dir=out_dir,
            sample_name="sample_test",
        )

        assert count == 1
        assert raw_bgc.mibig_top_hit is not None
        assert raw_bgc.mibig_top_hit["accession"] == "BGC0000001"
        assert raw_bgc.mibig_top_hit["description"] == "Aflatoxin"

        tsv_file = out_dir / "sample_test_mibig_blast.tsv"
        json_file = out_dir / "sample_test_mibig_blast.json"
        assert tsv_file.is_file()
        assert json_file.is_file()

