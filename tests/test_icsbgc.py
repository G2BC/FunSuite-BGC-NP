from __future__ import annotations

import csv
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.icsbgc import (
    CDSAnnotation,
    GenomeData,
    ICSAnchorHit,
    ICSBGCTool,
    PredictedCluster,
    check_icsbgc_assets,
    export_cluster_artifacts,
    extract_promoter_sequences,
    icsbgc_assets_dir,
    is_icsbgc_complete,
    load_biosynthetic_pfams,
    parse_genome_inputs,
    predict_syntenic_boundary,
    prepare_icsbgc,
    run_cassis_motif_boundary,
    run_icsbgc,
    verify_icsbgc_dependencies,
)


def test_icsbgc_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_ics"
    monkeypatch.setenv("FUNSUITE_ICSBGC_DIR", str(custom_dir))
    assert icsbgc_assets_dir() == custom_dir.resolve()


def test_check_icsbgc_assets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNSUITE_ICSBGC_DIR", str(tmp_path))

    # Empty directory
    assert not check_icsbgc_assets()

    # Only HMM
    hmm_file = tmp_path / "PF05141.hmm"
    hmm_file.write_text("HMMER3/f [dummy]\n", encoding="utf-8")
    assert check_icsbgc_assets()  # True because get_packaged_biosynthetic_file exists

    # Both HMM and custom pfam_biosynthetic
    biosyn_file = tmp_path / "pfam_biosynthetic.txt"
    biosyn_file.write_text("PF05141\n", encoding="utf-8")
    assert check_icsbgc_assets()


def test_verify_icsbgc_dependencies_reports_missing() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.icsbgc.check_icsbgc_assets", return_value=False),
    ):
        missing = verify_icsbgc_dependencies()
        assert any("pyhmmer" in m for m in missing)
        assert any("biopython" in m for m in missing)
        assert any("pandas" in m for m in missing)
        assert any("PF05141.hmm" in m for m in missing)


def test_prepare_icsbgc_strict_rule() -> None:
    with (
        patch(
            "funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies",
            return_value=["Missing PF05141.hmm"],
        ),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation and NOT during initialization",
        ),
    ):
        prepare_icsbgc()


def test_prepare_icsbgc_succeeds_when_ready() -> None:
    with patch("funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies", return_value=[]):
        prepare_icsbgc()  # Should not raise


def test_load_biosynthetic_pfams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom_dir = tmp_path / "ics_assets"
    custom_dir.mkdir()
    monkeypatch.setenv("FUNSUITE_ICSBGC_DIR", str(custom_dir))

    pfam_file = custom_dir / "pfam_biosynthetic.txt"
    pfam_file.write_text(
        "# Curated list\nAccession\nPF05141.15\nPF00501.30\n\n",
        encoding="utf-8",
    )

    pfams = load_biosynthetic_pfams()
    assert "PF05141" in pfams
    assert "PF00501" in pfams
    assert "Accession" not in pfams


def _make_dummy_genbank_record(seq_len: int = 15000) -> SeqRecord:
    seq = Seq("ATGCGT" * (seq_len // 6))
    rec = SeqRecord(seq, id="contig_1", name="contig_1", description="test contig")
    rec.annotations["molecule_type"] = "DNA"

    # Add 3 genes: gene1, anchor gene2 (ICS), gene3
    genes = [
        ("gene1", 1000, 2000, 1, "MRLA" * 80, "oxidoreductase"),
        ("gene2", 3000, 5000, 1, "MICS" * 150, "isocyanide synthase"),
        ("gene3", 6000, 7500, -1, "MTRS" * 120, "methyltransferase"),
    ]

    for tag, start, end, strand, trans, prod in genes:
        loc = FeatureLocation(start, end, strand=strand)
        gene_feat = SeqFeature(loc, type="gene", qualifiers={"locus_tag": [tag]})
        cds_feat = SeqFeature(
            loc,
            type="CDS",
            qualifiers={
                "locus_tag": [tag],
                "protein_id": [f"prot_{tag}"],
                "product": [prod],
                "translation": [trans],
            },
        )
        rec.features.extend([gene_feat, cds_feat])

    return rec


def test_parse_genome_inputs_genbank(tmp_path: Path) -> None:
    genome_dir = tmp_path / "sample_gbk"
    genome_dir.mkdir()
    gbk_file = genome_dir / "genome.gbk"

    rec = _make_dummy_genbank_record()
    with open(gbk_file, "w", encoding="utf-8") as fh:
        SeqIO.write(rec, fh, "genbank")

    gdata = parse_genome_inputs(genome_dir)
    assert gdata.sample_name == "sample_gbk"
    assert "contig_1" in gdata.records
    assert len(gdata.all_cds) == 3
    assert gdata.all_cds[0].locus_tag == "gene1"
    assert gdata.all_cds[1].locus_tag == "gene2"
    assert gdata.all_cds[2].locus_tag == "gene3"


def test_parse_genome_inputs_fasta_and_gff(tmp_path: Path) -> None:
    genome_dir = tmp_path / "sample_fna_gff"
    genome_dir.mkdir()
    fna_file = genome_dir / "genome.fna"
    gff_file = genome_dir / "genome.gff3"

    fna_file.write_text(">contig_1\n" + "ATGCGT" * 1000 + "\n", encoding="utf-8")
    gff_file.write_text(
        "##gff-version 3\n"
        "contig_1\tNCBI\tCDS\t100\t1000\t.\t+\t0\tID=cds1;locus_tag=gene1;product=test_protein\n"
        "contig_1\tNCBI\tCDS\t1200\t2500\t.\t-\t0\tID=cds2;locus_tag=gene2;product=isocyanide synthase\n",
        encoding="utf-8",
    )

    gdata = parse_genome_inputs(genome_dir)
    assert gdata.sample_name == "sample_fna_gff"
    assert "contig_1" in gdata.records
    assert len(gdata.all_cds) == 2
    assert gdata.all_cds[0].locus_tag == "gene1"
    assert gdata.all_cds[1].locus_tag == "gene2"


def test_parse_genome_inputs_missing_raises(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_genome"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="must contain either a GenBank"):
        parse_genome_inputs(empty_dir)


def test_extract_promoter_sequences() -> None:
    seq_str = "A" * 1500 + "ATGCCC" + "G" * 1500
    rec = SeqRecord(Seq(seq_str), id="contig_1")
    cds_fwd = CDSAnnotation(
        contig_id="contig_1",
        locus_tag="cds_fwd",
        protein_id="p1",
        gene_name="g1",
        product="test",
        start=1500,
        end=1506,
        strand=1,
        protein_seq="MP",
        feature=SeqFeature(),
    )
    cds_rev = CDSAnnotation(
        contig_id="contig_1",
        locus_tag="cds_rev",
        protein_id="p2",
        gene_name="g2",
        product="test",
        start=1500,
        end=1506,
        strand=-1,
        protein_seq="MP",
        feature=SeqFeature(),
    )

    promoters = extract_promoter_sequences(
        [cds_fwd, cds_rev], contig_rec=rec, upstream=500, downstream=10
    )
    assert "cds_fwd" in promoters
    assert "cds_rev" in promoters
    assert len(promoters["cds_fwd"]) == 510
    assert len(promoters["cds_rev"]) == 510


def test_predict_syntenic_boundary() -> None:
    cds_list: list[CDSAnnotation] = []
    # Create 5 genes: g0, g1, anchor(g2), g3, g4
    # Make gap between g3 and g4 large (10,000 bp)
    coords = [
        ("g0", 1000, 2000),
        ("g1", 3000, 4000),
        ("g2", 5000, 6000),  # Anchor
        ("g3", 7000, 8000),
        ("g4", 19000, 20000),  # 11,000 bp gap > 8,000
    ]
    for tag, start, end in coords:
        cds_list.append(
            CDSAnnotation(
                contig_id="c1",
                locus_tag=tag,
                protein_id=tag,
                gene_name=tag,
                product="dummy",
                start=start,
                end=end,
                strand=1,
                protein_seq="M",
                feature=SeqFeature(),
            )
        )

    anchor_hit = ICSAnchorHit(cds=cds_list[2], score=250.0, evalue=1e-50)
    start_gene, end_gene, method = predict_syntenic_boundary(
        anchor_hit, cds_list, max_genes=6, max_intergenic_gap=8000
    )

    assert start_gene == "g0"
    assert end_gene == "g3"  # Stopped before g4 due to large gap
    assert method == "synteny_heuristic"


def test_run_cassis_motif_boundary_fallback() -> None:
    cds_list: list[CDSAnnotation] = [
        CDSAnnotation(
            contig_id="c1",
            locus_tag="g1",
            protein_id="p1",
            gene_name="g1",
            product="dummy",
            start=1000,
            end=2000,
            strand=1,
            protein_seq="M",
            feature=SeqFeature(),
        ),
        CDSAnnotation(
            contig_id="c1",
            locus_tag="g2",
            protein_id="p2",
            gene_name="g2",
            product="dummy",
            start=3000,
            end=4000,
            strand=1,
            protein_seq="M",
            feature=SeqFeature(),
        ),
    ]
    anchor = ICSAnchorHit(cds=cds_list[0], score=100.0, evalue=1e-20)
    rec = SeqRecord(Seq("A" * 5000), id="c1")

    # When meme/fimo binaries do not exist
    with patch("shutil.which", return_value=None):
        start_gene, _end_gene, method = run_cassis_motif_boundary(
            anchor, cds_list, rec, work_dir=Path("/tmp")
        )
        assert start_gene == "g1"
        assert method == "synteny_heuristic"


def test_export_cluster_artifacts(tmp_path: Path) -> None:
    rec = _make_dummy_genbank_record()
    gdata = GenomeData(
        sample_name="sample_test",
        records={"contig_1": rec},
        cds_by_contig={
            "contig_1": [
                CDSAnnotation(
                    "contig_1",
                    "gene1",
                    "p1",
                    "gene1",
                    "oxidoreductase",
                    1000,
                    2000,
                    1,
                    "M" * 50,
                    SeqFeature(),
                ),
                CDSAnnotation(
                    "contig_1",
                    "gene2",
                    "p2",
                    "gene2",
                    "isocyanide synthase",
                    3000,
                    5000,
                    1,
                    "M" * 150,
                    SeqFeature(),
                ),
                CDSAnnotation(
                    "contig_1",
                    "gene3",
                    "p3",
                    "gene3",
                    "methyltransferase",
                    6000,
                    7500,
                    -1,
                    "M" * 100,
                    SeqFeature(),
                ),
            ]
        },
        all_cds=[],
    )
    gdata.all_cds = gdata.cds_by_contig["contig_1"]

    anchor = ICSAnchorHit(cds=gdata.all_cds[1], score=350.0, evalue=1e-80)
    cluster = PredictedCluster(
        cluster_id="ics_cluster_1",
        anchor=anchor,
        contig_id="contig_1",
        cluster_start=500,
        cluster_end=8000,
        start_gene="gene1",
        end_gene="gene3",
        method="cassis_motif",
        genes=gdata.all_cds,
    )

    out_dir = tmp_path / "artifacts_out"
    out_dir.mkdir()

    exported = export_cluster_artifacts(
        clusters=[cluster],
        genome_data=gdata,
        output_dir=out_dir,
        biosynthetic_pfams={"PF05141"},
    )
    assert len(exported) == 5

    # Check that .gbk, .fna, .gff, .tsv, .json files were produced
    gbk_file = out_dir / "sample_test_ics_cluster_1.gbk"
    fna_file = out_dir / "sample_test_ics_cluster_1.fna"
    gff_file = out_dir / "sample_test_ics_cluster_1.gff"
    tsv_file = out_dir / "sample_test_ics_summary.tsv"
    json_file = out_dir / "sample_test_ics_summary.json"

    assert gbk_file.is_file()
    assert fna_file.is_file()
    assert gff_file.is_file()
    assert tsv_file.is_file()
    assert json_file.is_file()

    # Validate GenBank content
    gbk_record = SeqIO.read(gbk_file, "genbank")
    assert gbk_record.id == "sample_test_ics_cluster_1"
    cds_features = [f for f in gbk_record.features if f.type == "CDS"]
    assert len(cds_features) == 3

    # Anchor gene must have standard biosynthetic tags for BiG-SCAPE compatibility
    anchor_cds = next(
        f for f in cds_features if f.qualifiers.get("locus_tag") == ["gene2"]
    )
    assert anchor_cds.qualifiers.get("gene_kind") == ["biosynthetic"]
    assert "PF05141" in anchor_cds.qualifiers.get("gene_functions", [""])[0]

    # Validate TSV summary
    with open(tsv_file, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        assert len(rows) == 1
        assert rows[0]["cluster_id"] == "ics_cluster_1"
        assert rows[0]["anchor_locus_tag"] == "gene2"
        assert rows[0]["prediction_method"] == "cassis_motif"


def test_run_icsbgc_zero_hits(tmp_path: Path) -> None:
    # Build a small genome with no ICS enzyme
    genome_dir = tmp_path / "dummy_genome"
    genome_dir.mkdir()
    rec = _make_dummy_genbank_record()
    # Remove gene2 (the anchor)
    rec.features = [
        f for f in rec.features if f.qualifiers.get("locus_tag") != ["gene2"]
    ]
    with open(genome_dir / "genome.gbk", "w", encoding="utf-8") as fh:
        SeqIO.write(rec, fh, "genbank")

    out_dir = tmp_path / "results"
    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc"),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", return_value=[]),
    ):
        res = run_icsbgc(genome_dir, output_dir=out_dir)
        assert res == out_dir / "dummy_genome" / "icsbgc"
        tsv_file = res / "dummy_genome_ics_summary.tsv"
        assert tsv_file.is_file()
        with open(tsv_file, encoding="utf-8") as fh:
            lines = fh.readlines()
            assert len(lines) == 1  # Header only


def test_is_icsbgc_complete(tmp_path: Path) -> None:
    out_dir = tmp_path / "sample_out"
    assert not is_icsbgc_complete(out_dir)

    out_dir.mkdir()
    assert not is_icsbgc_complete(out_dir)

    tsv_file = out_dir / "sample_out_ics_summary.tsv"
    tsv_file.write_text("sample\tcluster_id\n", encoding="utf-8")
    assert is_icsbgc_complete(out_dir, "sample_out")
    assert is_icsbgc_complete(out_dir)


def test_run_icsbgc_reuses_complete_results(tmp_path: Path) -> None:
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    out_dir = tmp_path / "out" / "genome" / "icsbgc"
    out_dir.mkdir(parents=True)
    (out_dir / "genome_ics_summary.tsv").write_text(
        "sample\tcluster_id\n", encoding="utf-8"
    )

    with patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as mock_prep:
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "out")
        assert res == out_dir
        mock_prep.assert_not_called()


def test_icsbgc_tool_wrapper() -> None:
    tool = registry.get("icsbgc")
    assert isinstance(tool, ICSBGCTool)
    assert tool.name == "icsbgc"
    assert tool.step == 1
    assert "isocyanide synthases" in tool.description

    with (
        patch("funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies", return_value=[]),
        patch(
            "funsuite_bgc_np.icsbgc.run_icsbgc", return_value=Path("/tmp/out")
        ) as mock_run,
    ):
        assert tool.check_dependencies() is True
        res = tool.run(input_path="/dummy/in", output_dir="/dummy/out")
        assert res == Path("/tmp/out")
        mock_run.assert_called_once()


def test_run_icsbgc_integration_real_genome(tmp_path: Path) -> None:
    real_genome = Path("data/genomes/GCF_000002655.1")
    if not real_genome.is_dir() or not check_icsbgc_assets():
        pytest.skip(
            "Real genome data or ICS BGC assets are not available for integration test."
        )

    out_dir = tmp_path / "integration_results"
    res = run_icsbgc(real_genome, output_dir=out_dir)

    assert res.is_dir()
    summary_tsv = res / "GCF_000002655.1_ics_summary.tsv"
    assert summary_tsv.is_file()

    with open(summary_tsv, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        # Should detect at least the xanthocillin BGC (AFUA_5G02660)
        assert len(rows) >= 1
        anchor_tags = [r["anchor_locus_tag"] for r in rows]
        assert "AFUA_5G02660" in anchor_tags

        # Verify cluster GenBank exists for each
        for row in rows:
            gbk_path = res / row["gbk_file"]
            assert gbk_path.is_file()
            rec = SeqIO.read(gbk_path, "genbank")
            assert len(rec.features) > 1


def test_predicted_cluster_compatibility_properties() -> None:
    from funsuite_bgc_np.icsbgc import CDSAnnotation, ICSAnchorHit, PredictedCluster

    cds = CDSAnnotation(
        contig_id="chr1",
        locus_tag="L1",
        protein_id="P1",
        gene_name="g1",
        product="synthase",
        start=100,
        end=5000,
        strand=1,
        protein_seq="M" * 100,
        feature=None,
    )
    hit = ICSAnchorHit(cds=cds, score=120.0, evalue=1e-20)
    cluster = PredictedCluster(
        cluster_id="c1",
        anchor=hit,
        contig_id="chr1",
        cluster_start=100,
        cluster_end=5000,
        start_gene="L1",
        end_gene="L1",
        method="heuristic",
        genes=[cds],
    )

    assert cluster.contig == "chr1"
    assert cluster.start == 100
    assert cluster.end == 5000
    assert cluster.cds_features == [cds]
