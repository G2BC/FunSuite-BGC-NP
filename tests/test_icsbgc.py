from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

import funsuite_bgc_np.icsbgc as icsbgc_module
from funsuite_bgc_np.base import registry
from funsuite_bgc_np.consolidation.models import METHOD_LABEL_PATTERN
from funsuite_bgc_np.consolidation.parsers.icsbgc import ICSBGCParser
from funsuite_bgc_np.icsbgc import (
    BOUNDARY_NOT_COMPUTED,
    SUMMARY_FIELDNAMES,
    CDSAnnotation,
    GenomeData,
    ICSAnchorHit,
    ICSBGCTool,
    PredictedCluster,
    anchor_method_label,
    annotated_biosynthetic_pfams,
    check_icsbgc_assets,
    export_cluster_artifacts,
    icsbgc_assets_dir,
    is_icsbgc_complete,
    load_biosynthetic_pfams,
    parse_genome_inputs,
    predict_ics_clusters,
    prepare_icsbgc,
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


def _cds(
    locus_tag: str,
    start: int,
    end: int,
    product: str = "hypothetical protein",
    feature: SeqFeature | None = None,
) -> CDSAnnotation:
    return CDSAnnotation(
        contig_id="contig_1",
        locus_tag=locus_tag,
        protein_id=f"prot_{locus_tag}",
        gene_name=locus_tag,
        product=product,
        start=start,
        end=end,
        strand=1,
        protein_seq="M",
        feature=SeqFeature() if feature is None else feature,
    )


def test_anchor_method_label_is_a_valid_upstream_label() -> None:
    label = anchor_method_label()
    assert label.startswith("upstream:pyhmmer-PF05141@")
    assert METHOD_LABEL_PATTERN.match(label)


def test_predict_ics_clusters_emits_single_gene_loci(tmp_path: Path) -> None:
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    with open(genome_dir / "genome.gbk", "w", encoding="utf-8") as fh:
        SeqIO.write(_make_dummy_genbank_record(), fh, "genbank")
    gdata = parse_genome_inputs(genome_dir)
    anchor = gdata.all_cds[1]
    assert anchor.locus_tag == "gene2"

    # A duplicate hit on the same locus tag collapses into one locus.
    hits = [
        ICSAnchorHit(cds=anchor, score=250.0, evalue=1e-50),
        ICSAnchorHit(cds=anchor, score=250.0, evalue=1e-50),
    ]
    clusters = predict_ics_clusters(gdata, hits)

    assert len(clusters) == 1
    locus = clusters[0]
    assert locus.cluster_id == "ics_cluster_01"
    # The locus is the anchor CDS alone: no flanking gene, no invented boundary.
    assert (locus.cluster_start, locus.cluster_end) == (anchor.start, anchor.end) == (3000, 5000)
    assert locus.start_gene == locus.end_gene == "gene2"
    assert locus.genes == [anchor]
    assert locus.method == anchor_method_label()
    assert locus.boundary_method == BOUNDARY_NOT_COMPUTED == "not_computed"


def test_predict_ics_clusters_skips_hits_on_unknown_contigs() -> None:
    rec = SeqRecord(Seq("A" * 100), id="contig_1")
    gdata = GenomeData("s", {"contig_1": rec}, {"contig_1": []}, [])
    orphan = CDSAnnotation("missing_contig", "gX", "pX", "gX", "p", 0, 10, 1, "M", SeqFeature())
    assert predict_ics_clusters(gdata, [ICSAnchorHit(cds=orphan, score=1.0, evalue=1e-9)]) == []


def test_boundary_heuristics_are_gone() -> None:
    """T19: no cluster boundary is invented; the MEME/FIMO branch and synteny heuristic are gone."""
    for name in (
        "predict_syntenic_boundary",
        "run_cassis_motif_boundary",
        "extract_promoter_sequences",
        "DEFAULT_FLANKING_GENES",
        "DEFAULT_MAX_GAP_LENGTH",
    ):
        assert not hasattr(icsbgc_module, name), name
    source = Path(icsbgc_module.__file__).read_text(encoding="utf-8")
    for token in ("synteny_heuristic", "cassis_motif", "max_intergenic_gap", "gkad513", "Nicholas"):
        assert token not in source, token
    assert "10.1093/nar/gkad573" in source


def test_annotated_biosynthetic_pfams_uses_pfam_hits_not_product_names() -> None:
    biosyn = {"PF00501", "PF05141"}
    flagged = _cds(
        "g1",
        0,
        10,
        feature=SeqFeature(
            qualifiers={
                "db_xref": ["PFAM:PF00501.30", "InterPro:IPR000873"],
                "inference": ["protein motif:Pfam:PF00109"],  # not in the list
            }
        ),
    )
    by_name_only = _cds("g2", 0, 10, product="polyketide synthase")
    no_feature = CDSAnnotation("c", "g3", "p", "g3", "p450", 0, 10, 1, "M", None)

    assert annotated_biosynthetic_pfams(flagged, biosyn) == ["PF00501"]
    assert annotated_biosynthetic_pfams(by_name_only, biosyn) == []
    assert annotated_biosynthetic_pfams(no_feature, biosyn) == []
    assert annotated_biosynthetic_pfams(flagged, set()) == []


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
                    SeqFeature(qualifiers={"db_xref": ["PFAM:PF00501.30"]}),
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
        method=anchor_method_label(),
        boundary_method=BOUNDARY_NOT_COMPUTED,
        genes=gdata.all_cds,
    )

    out_dir = tmp_path / "artifacts_out"
    out_dir.mkdir()

    exported = export_cluster_artifacts(
        clusters=[cluster],
        genome_data=gdata,
        output_dir=out_dir,
        biosynthetic_pfams={"PF05141", "PF00501"},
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

    # Other genes are flagged from Pfam hits in the annotation only, never from names
    gene1_cds = next(f for f in cds_features if f.qualifiers.get("locus_tag") == ["gene1"])
    assert gene1_cds.qualifiers.get("gene_kind") == ["biosynthetic"]
    assert gene1_cds.qualifiers["gene_functions"] == [
        "biosynthetic-additional (pfam_biosynthetic.txt) PF00501"
    ]
    gene3_cds = next(f for f in cds_features if f.qualifiers.get("locus_tag") == ["gene3"])
    assert "gene_kind" not in gene3_cds.qualifiers  # "methyltransferase" product, no Pfam hit
    region = next(f for f in gbk_record.features if f.type == "region")
    assert region.qualifiers["boundary_method"] == [BOUNDARY_NOT_COMPUTED]
    assert region.qualifiers["anchor_method"] == [anchor_method_label()]

    # Validate TSV summary
    with open(tsv_file, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        assert len(rows) == 1
        assert rows[0]["cluster_id"] == "ics_cluster_1"
        assert rows[0]["anchor_locus_tag"] == "gene2"
        assert list(reader.fieldnames or []) == list(SUMMARY_FIELDNAMES)
        assert "prediction_method" not in rows[0]
        assert rows[0]["anchor_method"] == anchor_method_label()
        assert rows[0]["boundary_method"] == "not_computed"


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
        for row in rows:
            assert row["boundary_method"] == "not_computed"
            assert row["boundary_start_gene"] == row["boundary_end_gene"] == row["anchor_locus_tag"]
            assert row["gene_count"] == "1"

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
        method=anchor_method_label(),
        boundary_method=BOUNDARY_NOT_COMPUTED,
        genes=[cds],
    )

    assert cluster.contig == "chr1"
    assert cluster.start == 100
    assert cluster.end == 5000
    assert cluster.cds_features == [cds]


def test_run_icsbgc_writes_single_gene_loci(tmp_path: Path) -> None:
    genome_dir = tmp_path / "dummy_genome"
    genome_dir.mkdir()
    with open(genome_dir / "genome.gbk", "w", encoding="utf-8") as fh:
        SeqIO.write(_make_dummy_genbank_record(), fh, "genbank")

    def fake_scan(genome_data: GenomeData, hmm_path: Path, evalue_threshold: float) -> list:
        anchor = next(c for c in genome_data.all_cds if c.locus_tag == "gene2")
        return [ICSAnchorHit(cds=anchor, score=300.0, evalue=1e-60)]

    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc"),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=fake_scan),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results")

    with open(res / "dummy_genome_ics_summary.tsv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    assert len(rows) == 1
    row = rows[0]
    assert row["anchor_locus_tag"] == "gene2"
    assert row["anchor_method"] == anchor_method_label()
    assert row["boundary_start_gene"] == row["boundary_end_gene"] == "gene2"
    assert row["boundary_method"] == "not_computed"
    assert (row["start"], row["end"], row["length_bp"], row["gene_count"]) == (
        "3000",
        "5000",
        "2000",
        "1",
    )
    with open(res / "dummy_genome_ics_summary.json", encoding="utf-8") as fh:
        json_rows = json.load(fh)
    assert [r["boundary_method"] for r in json_rows] == ["not_computed"]

    rec = SeqIO.read(res / row["gbk_file"], "genbank")
    assert len(rec.seq) == 2000
    cds_feats = [f for f in rec.features if f.type == "CDS"]
    assert len(cds_feats) == 1
    assert cds_feats[0].qualifiers["locus_tag"] == ["gene2"]
    assert "gkad573" in rec.annotations["source"]
    assert not (res / "_temp_work").exists()


def test_consolidation_parser_reads_anchor_locus(tmp_path: Path) -> None:
    tool_dir = tmp_path / "icsbgc"
    tool_dir.mkdir()
    (tool_dir / "s_ics_summary.json").write_text(
        json.dumps(
            [
                {
                    "sample": "s",
                    "cluster_id": "ics_cluster_01",
                    "contig": "contig_1",
                    "start": 3000,
                    "end": 5000,
                    "anchor_locus_tag": "gene2",
                    "anchor_score": 300.0,
                    "anchor_evalue": 1e-60,
                    "anchor_method": "upstream:pyhmmer-PF05141@0.0.0",
                    "boundary_start_gene": "gene2",
                    "boundary_end_gene": "gene2",
                    "boundary_method": "not_computed",
                    "gene_count": 1,
                }
            ]
        ),
        encoding="utf-8",
    )
    raw = ICSBGCParser().parse(tool_dir, "s")
    assert len(raw) == 1
    assert raw[0].core_genes == ["gene2"]
    assert raw[0].all_genes == ["gene2"]  # anchor == both boundary genes, listed once
    assert raw[0].metadata["anchor_method"] == "upstream:pyhmmer-PF05141@0.0.0"
    assert raw[0].metadata["boundary_method"] == "not_computed"
    assert "prediction_method" not in raw[0].metadata
