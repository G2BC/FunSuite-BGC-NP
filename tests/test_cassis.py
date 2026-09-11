"""Tests for CASSIS promoter-motif BGC prediction and SMIPS anchor gene discovery."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cassis import (
    CASSISCluster,
    CDSAnnotation,
    GenomeData,
    SMIPSAnchor,
    SMIPSDomainHit,
    check_cassis_assets,
    classify_smips_anchor,
    export_cassis_artifacts,
    extract_contig_promoters,
    get_packaged_cassis_dir,
    get_smips_domains_path,
    get_smips_hmm_path,
    parse_genome_inputs,
    predict_island_borders,
    prepare_cassis,
    verify_cassis_dependencies,
)
from funsuite_bgc_np.cli import build_parser


def test_packaged_assets_present() -> None:
    """Verify that bundled SMIPS Pfam HMM and domain definitions are packaged."""
    pkg_dir = get_packaged_cassis_dir()
    assert pkg_dir is not None
    assert pkg_dir.is_dir()

    dom_path = get_smips_domains_path()
    assert dom_path is not None
    assert dom_path.is_file()
    assert dom_path.stat().st_size > 0

    hmm_path = get_smips_hmm_path()
    assert hmm_path is not None
    assert hmm_path.is_file()
    assert hmm_path.stat().st_size > 0

    assert check_cassis_assets() is True


def test_verify_cassis_dependencies() -> None:
    """Verify dependencies check passes in current environment."""
    missing = verify_cassis_dependencies()
    assert missing == [], f"Unexpected missing dependencies: {missing}"


def test_prepare_cassis_zero_download_enforcement() -> None:
    """Verify pre-flight failure when assets or packages are missing (strict zero-download rule)."""
    with (
        patch("funsuite_bgc_np.cassis.check_cassis_assets", return_value=False),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation",
        ),
    ):
        prepare_cassis()


def test_smips_anchor_classification() -> None:
    """Test classification rules for PKS, NRPS, DMATS, and hybrid enzymes."""
    # 1. Typical PKS: KS + AT + PP
    assert classify_smips_anchor({"KS", "AT", "PP"}) == "PKS"

    # 2. Typical NRPS: A + C + PP
    assert classify_smips_anchor({"A", "C", "PP"}) == "NRPS"

    # 3. Hybrid PKS-NRPS
    assert classify_smips_anchor({"KS", "AT", "PP", "A", "C"}) == "NRPS-PKS hybrid"

    # 4. Prenyltransferase / DMATS
    assert classify_smips_anchor({"Prenyltransferase"}) == "DMATS"
    assert (
        classify_smips_anchor({"Prenyltransferase", "KS", "AT"}) == "DMATS-PKS hybrid"
    )

    # 5. Non-anchor (empty or irrelevant)
    assert classify_smips_anchor(set()) is None
    assert classify_smips_anchor({"adh_short"}) is None


def test_parse_genome_inputs_genbank(tmp_path: Path) -> None:
    """Test GenBank parsing and CDS feature extraction."""
    from Bio import SeqIO

    seq = Seq("ATGGCCATTGTAATGGGCCGCTGAAAGGGTGCCCGATAG" * 20)
    rec = SeqRecord(seq, id="contig1", name="contig1", description="Test Contig")
    rec.annotations["molecule_type"] = "DNA"

    # Add CDS 1 (forward)
    feat1 = SeqFeature(
        FeatureLocation(0, 30, strand=1),
        type="CDS",
        qualifiers={
            "locus_tag": ["GENE_001"],
            "protein_id": ["PROT_001"],
            "product": ["polyketide synthase"],
            "translation": ["MAIVMGR*"],
        },
    )
    # Add CDS 2 (reverse)
    feat2 = SeqFeature(
        FeatureLocation(50, 90, strand=-1),
        type="CDS",
        qualifiers={
            "locus_tag": ["GENE_002"],
            "protein_id": ["PROT_002"],
            "product": ["cytochrome P450"],
            "translation": ["MYYYYLLLK*"],
        },
    )
    rec.features.extend([feat1, feat2])

    gbk_file = tmp_path / "sample.gbk"
    with open(gbk_file, "w", encoding="utf-8") as fh:
        SeqIO.write(rec, fh, "genbank")

    genome = parse_genome_inputs(tmp_path)
    assert genome.sample_name == tmp_path.name
    assert "contig1" in genome.records
    assert len(genome.all_cds) == 2
    assert genome.all_cds[0].locus_tag == "GENE_001"
    assert genome.all_cds[0].strand == 1
    assert genome.all_cds[1].locus_tag == "GENE_002"
    assert genome.all_cds[1].strand == -1


def test_extract_contig_promoters() -> None:
    """Test promoter extraction with strand orientation and intergenic boundaries."""
    seq = Seq("A" * 3000)
    rec = SeqRecord(seq, id="chr1")

    cds1 = CDSAnnotation(
        contig_id="chr1",
        locus_tag="G1",
        protein_id="P1",
        gene_name="G1",
        product="test1",
        start=500,
        end=1000,
        strand=1,
        protein_seq="M...",
    )
    cds2 = CDSAnnotation(
        contig_id="chr1",
        locus_tag="G2",
        protein_id="P2",
        gene_name="G2",
        product="test2",
        start=1200,
        end=2000,
        strand=-1,
        protein_seq="M...",
    )

    promoters = extract_contig_promoters([cds1, cds2], rec)
    assert len(promoters) == 2
    p1 = promoters[0]
    assert p1.gene_id == "G1"
    assert p1.start == 0
    assert p1.end == 550
    assert p1.strand == 1

    p2 = promoters[1]
    assert p2.gene_id == "G2"
    assert p2.start == 1950
    assert p2.end == 3000
    assert p2.strand == -1


def test_predict_island_borders() -> None:
    """Test CASSIS island gap border expansion algorithm."""
    # 7 genes: G0, G1, G2 (anchor), G3, G4, G5, G6
    # Motif matches in: G1, G2 (anchor), G3, G4
    # Non-matches: G0 (left: gap=1), G5, G6 (right: gap=2)
    bs_counts = [0, 1, 1, 1, 1, 0, 0]

    left_idx, right_idx = predict_island_borders(
        anchor_idx=2,
        bs_per_promoter=bs_counts,
        max_gap_length=1,
    )
    assert left_idx == 1
    assert right_idx == 4


def test_export_cassis_artifacts(tmp_path: Path) -> None:
    """Test exporting BiG-SCAPE-compatible GenBank, GFF, FNA, TSV, and JSON."""
    seq = Seq("ATGCGATCGATCGATCGATCGATCGATCGA" * 50)
    rec = SeqRecord(seq, id="chr1")

    cds1 = CDSAnnotation(
        contig_id="chr1",
        locus_tag="G1",
        protein_id="P1",
        gene_name="G1",
        product="polyketide synthase",
        start=50,
        end=500,
        strand=1,
        protein_seq="MAIV*",
    )
    cds2 = CDSAnnotation(
        contig_id="chr1",
        locus_tag="G2",
        protein_id="P2",
        gene_name="G2",
        product="tailoring oxidoreductase",
        start=600,
        end=900,
        strand=-1,
        protein_seq="MYYY*",
    )

    genome = GenomeData(sample_name="sample_test")
    genome.records["chr1"] = rec
    genome.cds_by_contig["chr1"] = [cds1, cds2]
    genome.all_cds = [cds1, cds2]

    hit1 = SMIPSDomainHit("G1", "PKS_KS", "KS", "PF00109", 10, 200, 100.0, 1e-40)
    hit2 = SMIPSDomainHit("G1", "PKS_AT", "AT", "PF00698", 250, 450, 90.0, 1e-30)
    hit3 = SMIPSDomainHit("G1", "PP-binding", "PP", "PF00550", 460, 490, 40.0, 1e-15)

    anchor = SMIPSAnchor(
        cds=cds1,
        backbone_type="PKS",
        domains=["AT", "KS", "PP"],
        domain_hits=[hit1, hit2, hit3],
        architecture="AT-KS-PP",
    )

    cluster = CASSISCluster(
        cluster_id="sample_test_cassis_cluster_001",
        sample="sample_test",
        contig="chr1",
        anchor_gene="G1",
        anchor_type="PKS",
        start=50,
        end=900,
        start_gene="G1",
        end_gene="G2",
        score=1.0,
        motif_consensus="TTCGAA",
        method="CASSIS_kmer",
        cds_features=[cds1, cds2],
    )

    out_dir = tmp_path / "cassis_out"
    export_cassis_artifacts([cluster], [anchor], genome, out_dir)

    tsv_file = out_dir / "sample_test_cassis_summary.tsv"
    json_file = out_dir / "sample_test_cassis_summary.json"
    smips_tsv = out_dir / "sample_test_smips_summary.tsv"
    gbk_file = out_dir / "sample_test_cassis_cluster_001.gbk"
    fna_file = out_dir / "sample_test_cassis_cluster_001.fna"
    gff_file = out_dir / "sample_test_cassis_cluster_001.gff"

    assert tsv_file.is_file()
    assert json_file.is_file()
    assert smips_tsv.is_file()
    assert gbk_file.is_file()
    assert fna_file.is_file()
    assert gff_file.is_file()

    # Check BiG-SCAPE compatibility in GenBank
    gbk_content = gbk_file.read_text(encoding="utf-8")
    assert "/gene_kind=" in gbk_content
    assert "biosynthetic" in gbk_content
    assert "/gene_functions=" in gbk_content

    # Check JSON structure
    with open(json_file, encoding="utf-8") as fh:
        data = json.load(fh)
    assert len(data) == 1
    assert data[0]["cluster_id"] == "sample_test_cassis_cluster_001"
    assert data[0]["anchor_gene"] == "G1"
    assert data[0]["anchor_type"] == "PKS"


def test_tool_registry_registration() -> None:
    """Verify CASSIS and SMIPS tools are registered in the global ToolRegistry."""
    cassis_tool = registry.get("cassis")
    smips_tool = registry.get("smips")

    assert cassis_tool.name == "cassis"
    assert cassis_tool.step == 1
    assert smips_tool.name == "smips"
    assert smips_tool.step == 1


def test_cli_cassis_and_smips_parser() -> None:
    """Verify CLI parser parses cassis, smips, and bootstrap-cassis subcommands."""
    parser = build_parser()

    # cassis command
    args_cassis = parser.parse_args(
        ["cassis", "data/genomes/test", "--gap-length", "3"]
    )
    assert args_cassis.command == "cassis"
    assert args_cassis.genome_folder == "data/genomes/test"
    assert args_cassis.gap_length == 3

    # smips command
    args_smips = parser.parse_args(["smips", "data/genomes/test", "--evalue", "1e-5"])
    assert args_smips.command == "smips"
    assert args_smips.genome_folder == "data/genomes/test"
    assert args_smips.evalue == 1e-5

    # bootstrap-cassis command
    args_boot = parser.parse_args(["bootstrap-cassis", "--assets-dir", "/tmp/cassis"])
    assert args_boot.command == "bootstrap-cassis"
    assert args_boot.assets_dir == "/tmp/cassis"


def test_is_cassis_complete(tmp_path: Path) -> None:
    """Verify is_cassis_complete checks for TSV and JSON summary outputs."""
    from funsuite_bgc_np.cassis import is_cassis_complete

    sample_dir = tmp_path / "sample_test"
    assert is_cassis_complete(sample_dir) is False

    sample_dir.mkdir(parents=True)
    assert is_cassis_complete(sample_dir) is False

    (sample_dir / "sample_test_cassis_summary.tsv").write_text("test", encoding="utf-8")
    assert is_cassis_complete(sample_dir) is False

    (sample_dir / "sample_test_cassis_summary.json").write_text("[]", encoding="utf-8")
    assert is_cassis_complete(sample_dir) is True


def test_cassis_tool_wrapper() -> None:
    """Verify CASSISTool wrapper check_dependencies and run delegation."""
    tool = registry.get("cassis")
    assert tool.name == "cassis"
    assert tool.step == 1
    assert tool.check_dependencies() is True

    with patch(
        "funsuite_bgc_np.cassis.run_cassis", return_value=Path("/tmp/out")
    ) as mock_run:
        res = tool.run(input_path="/dummy/in", output_dir="/dummy/out")
        assert res == Path("/tmp/out")
        mock_run.assert_called_once()


def test_smips_tool_wrapper() -> None:
    """Verify SMIPSTool wrapper check_dependencies and run delegation."""
    tool = registry.get("smips")
    assert tool.name == "smips"
    assert tool.step == 1
    assert tool.check_dependencies() is True

    with patch(
        "funsuite_bgc_np.cassis.run_smips", return_value=Path("/tmp/out")
    ) as mock_run:
        res = tool.run(input_path="/dummy/in", output_dir="/dummy/out")
        assert res == Path("/tmp/out")
        mock_run.assert_called_once()


def test_run_cassis_integration_real_genome(tmp_path: Path) -> None:
    """End-to-end integration test of CASSIS on chromosome NC_007194.1."""
    import csv

    from Bio import SeqIO

    from funsuite_bgc_np.cassis import run_cassis

    test_genome = Path("data/genomes/NC_007194.1")
    if not test_genome.is_dir() or not check_cassis_assets():
        pytest.skip("Test genome or CASSIS assets not available for integration test.")

    out_dir = tmp_path / "cassis_real_out"
    res = run_cassis(test_genome, output_dir=out_dir)
    assert res.is_dir()

    tsv_file = res / "NC_007194.1_cassis_summary.tsv"
    assert tsv_file.is_file()

    with open(tsv_file, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        assert len(rows) >= 1
        for row in rows:
            gbk = res / row["gbk_file"]
            assert gbk.is_file()
            rec = SeqIO.read(gbk, "genbank")
            assert len(rec.features) > 1


def test_cassis_and_smips_compatibility_properties() -> None:
    from funsuite_bgc_np.cassis import (
        CASSISCluster,
        CDSAnnotation,
        SMIPSAnchor,
        SMIPSDomainHit,
    )

    cds = CDSAnnotation(
        contig_id="chr1",
        locus_tag="L1",
        protein_id="P1",
        gene_name="g1",
        product="core",
        start=100,
        end=2000,
        strand=1,
        protein_seq="M" * 50,
    )
    domain_hit = SMIPSDomainHit("L1", "PKS_KS", "KS", "PF00109", 50, 150, 120.0, 1e-15)
    anchor = SMIPSAnchor(
        cds=cds,
        backbone_type="PKS_Type_I",
        domains=["PF00109"],
        domain_hits=[domain_hit],
        architecture="PKS_KS",
    )
    assert anchor.evalue == 1e-15

    cluster = CASSISCluster(
        cluster_id="cid_01",
        sample="s1",
        contig="chr1",
        anchor_gene="L1",
        anchor_type="PKS_Type_I",
        start=100,
        end=5000,
        start_gene="L1",
        end_gene="L1",
        score=0.88,
        motif_consensus="TGACGTCA",
        method="cassis_island",
        cds_features=[cds],
    )
    assert cluster.genes == [cds]
    assert len(cluster.genes) == 1


def test_smips_and_cassis_reuse_completed_output(tmp_path: Path) -> None:
    from funsuite_bgc_np.cassis import (
        is_cassis_complete,
        is_smips_complete,
        run_cassis,
        run_smips,
    )
    from funsuite_bgc_np.reporting import PipelineReporter

    # 1. Test SMIPS reuse
    smips_dir = tmp_path / "results" / "sample" / "smips"
    smips_dir.mkdir(parents=True)
    (smips_dir / "sample_smips_summary.tsv").write_text("sample\n", encoding="utf-8")
    assert is_smips_complete(smips_dir, "sample") is True

    reporter = PipelineReporter(tmp_path / "logs")
    log_smips = reporter.start_tool(1, 1, 2, "SMIPS (sample)")

    with patch("funsuite_bgc_np.cassis.find_smips_anchors") as mock_anchors:
        res = run_smips(
            tmp_path / "sample",
            output_dir=smips_dir,
            reporter=reporter,
            log_file=log_smips,
        )
        assert res == smips_dir
        mock_anchors.assert_not_called()

    reporter.complete_tool(1, 1, 2, "SMIPS (sample)")
    assert "Reused completed SMIPS output:" in log_smips.read_text(encoding="utf-8")

    # 2. Test CASSIS reuse
    cassis_dir = tmp_path / "results" / "sample" / "cassis"
    cassis_dir.mkdir(parents=True)
    (cassis_dir / "sample_cassis_summary.tsv").write_text("sample\n", encoding="utf-8")
    (cassis_dir / "sample_cassis_summary.json").write_text("[]", encoding="utf-8")
    assert is_cassis_complete(cassis_dir) is True

    log_cassis = reporter.start_tool(1, 2, 2, "CASSIS (sample)")
    with patch("funsuite_bgc_np.cassis.find_smips_anchors") as mock_anchors2:
        res_cassis = run_cassis(
            tmp_path / "sample",
            output_dir=cassis_dir,
            reporter=reporter,
            log_file=log_cassis,
        )
        assert res_cassis == cassis_dir
        mock_anchors2.assert_not_called()

    reporter.complete_tool(1, 2, 2, "CASSIS (sample)")
    reporter.close()
    assert "Reused completed CASSIS output:" in log_cassis.read_text(encoding="utf-8")
