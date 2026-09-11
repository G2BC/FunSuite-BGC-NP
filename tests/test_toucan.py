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

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.toucan import (
    CDSFeature,
    ContigData,
    GenomeData,
    SlidingWindow,
    TOUCANCluster,
    TOUCANTool,
    WindowPrediction,
    apply_majority_vote,
    apply_successive_merge,
    check_toucan_assets,
    export_toucan_clusters,
    generate_sliding_windows,
    get_packaged_toucan_dir,
    is_toucan_complete,
    parse_genome_inputs,
    predict_sliding_windows,
    prepare_toucan,
    run_toucan,
    toucan_assets_dir,
    verify_toucan_dependencies,
)


def test_toucan_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_toucan"
    monkeypatch.setenv("FUNSUITE_TOUCAN_DIR", str(custom_dir))
    assert toucan_assets_dir() == custom_dir.resolve()


def test_packaged_toucan_dir_exists() -> None:
    pkg_dir = get_packaged_toucan_dir()
    assert pkg_dir is not None
    assert (pkg_dir / "toucan_vocab.json").is_file()
    assert (pkg_dir / "toucan_rf.joblib").is_file()
    assert (pkg_dir / "toucan_mlp.joblib").is_file()
    assert (pkg_dir / "toucan_logit.joblib").is_file()


def test_check_toucan_assets_returns_false_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FUNSUITE_TOUCAN_DIR", str(tmp_path))
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(tmp_path / "nonexistent.hmm"))
    with patch("funsuite_bgc_np.toucan.get_packaged_toucan_dir", return_value=None):
        assert not check_toucan_assets()


def test_check_toucan_assets_returns_true_when_present(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dummy_hmm = tmp_path / "dummy.hmm"
    dummy_hmm.write_text("HMMER3/f\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(dummy_hmm))

    # With bundled models present and dummy HMM, check_toucan_assets should succeed
    assert check_toucan_assets()


def test_verify_toucan_dependencies_reports_missing() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.toucan.check_toucan_assets", return_value=False),
    ):
        missing = verify_toucan_dependencies()
        assert any("scikit-learn" in m for m in missing)
        assert any("pyhmmer" in m for m in missing)
        assert any("biopython" in m for m in missing)
        assert any("TOUCAN assets missing" in m for m in missing)


def test_prepare_toucan_strict_rule() -> None:
    with (
        patch(
            "funsuite_bgc_np.toucan.verify_toucan_dependencies",
            return_value=["Missing model asset"],
        ),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation and NOT during initialization",
        ),
    ):
        prepare_toucan()


def test_prepare_toucan_succeeds_when_ready() -> None:
    with patch("funsuite_bgc_np.toucan.verify_toucan_dependencies", return_value=[]):
        prepare_toucan()  # Should not raise


def test_generate_sliding_windows() -> None:
    cds_list = []
    for i in range(10):
        cds = CDSFeature(
            id=f"gene_{i}",
            contig="ctg1",
            start=i * 3000,
            end=(i + 1) * 3000 - 500,
            strand=1,
            protein_id=f"prot_{i}",
            locus_tag=f"locus_{i}",
            product="test protein",
            translation="M" * 500,  # 500 aa per gene
        )
        cds_list.append(cds)

    # Window length 2000 aa (~4 genes), 50% overlap (step 1000 aa = 2 genes)
    windows = generate_sliding_windows(
        cds_list, window_length_aa=2000, overlap_fraction=0.50
    )
    assert len(windows) >= 3
    for win in windows:
        assert win.contig == "ctg1"
        assert win.total_aa >= 2000 or win.end_gene_idx == len(cds_list) - 1
        assert len(win.cds_features) >= 1


def test_apply_successive_merge() -> None:
    win1 = SlidingWindow("w1", "c1", 0, 1000, 0, 1, [], 1000)
    win2 = SlidingWindow("w2", "c1", 500, 1500, 1, 2, [], 1000)
    win3 = SlidingWindow("w3", "c1", 1000, 2000, 2, 3, [], 1000)

    preds = [
        WindowPrediction(win1, score=0.85, is_positive=True, domains=["PF00109"]),
        WindowPrediction(win2, score=0.30, is_positive=False, domains=[]),
        WindowPrediction(win3, score=0.10, is_positive=False, domains=[]),
    ]

    # With successive=1, win2 should be propagated as positive
    merged = apply_successive_merge(preds, threshold=0.50, successive=1)
    assert merged[0].is_positive
    assert merged[1].is_positive  # Propagated!
    assert not merged[2].is_positive


def test_apply_majority_vote() -> None:
    cds1 = CDSFeature("g1", "c1", 100, 1000, 1, "p1", "l1", "synthase", "M" * 300)
    cds2 = CDSFeature("g2", "c1", 1100, 2000, 1, "p2", "l2", "tailoring", "M" * 300)
    cds3 = CDSFeature("g3", "c1", 2100, 3000, 1, "p3", "l3", "transporter", "M" * 300)
    cds4 = CDSFeature("g4", "c1", 5000, 6000, 1, "p4", "l4", "unrelated", "M" * 300)

    win1 = SlidingWindow("w1", "c1", 100, 3000, 0, 2, [cds1, cds2, cds3], 900)
    win2 = SlidingWindow("w2", "c1", 1100, 6000, 1, 3, [cds2, cds3, cds4], 900)

    preds = [
        WindowPrediction(
            win1, score=0.90, is_positive=True, domains=["PF00109", "PF00550"]
        ),
        WindowPrediction(win2, score=0.70, is_positive=True, domains=["PF00067"]),
    ]

    clusters = apply_majority_vote(
        predictions=preds,
        contig_cds=[cds1, cds2, cds3, cds4],
        threshold=0.50,
        min_genes=2,
        sample_name="test_sample",
    )

    assert len(clusters) == 1
    c = clusters[0]
    assert c.sample == "test_sample"
    assert c.contig == "c1"
    assert c.start == 100
    assert len(c.cds_features) >= 3
    assert any("PF00109" in d for d in c.pfam_domains)


def test_export_toucan_clusters(tmp_path: Path) -> None:
    cds1 = CDSFeature("g1", "ctgA", 100, 1000, 1, "p1", "locus1", "PKS", "M" * 300)
    cds2 = CDSFeature("g2", "ctgA", 1200, 2500, -1, "p2", "locus2", "P450", "M" * 400)

    contig_seq = "A" * 5000
    genome = GenomeData(
        sample_name="sample_X",
        contigs={
            "ctgA": ContigData(
                contig_id="ctgA", sequence=contig_seq, cds_list=[cds1, cds2]
            )
        },
    )

    cluster = TOUCANCluster(
        cluster_id="sample_X_toucan_cluster_001",
        sample="sample_X",
        contig="ctgA",
        start=100,
        end=2500,
        score=0.92,
        cds_features=[cds1, cds2],
        pfam_domains=["PF00109", "PF00067"],
        prediction_method="majority_vote",
    )

    out_dir = tmp_path / "toucan_results"
    export_toucan_clusters([cluster], genome, out_dir)

    gbk_file = out_dir / "sample_X_toucan_cluster_001.gbk"
    fna_file = out_dir / "sample_X_toucan_cluster_001.fna"
    gff_file = out_dir / "sample_X_toucan_cluster_001.gff"
    tsv_file = out_dir / "sample_X_toucan_summary.tsv"
    json_file = out_dir / "sample_X_toucan_summary.json"

    assert gbk_file.is_file()
    assert fna_file.is_file()
    assert gff_file.is_file()
    assert tsv_file.is_file()
    assert json_file.is_file()

    # Check BiG-SCAPE tags in GenBank
    rec = SeqIO.read(str(gbk_file), "genbank")
    cds_feats = [f for f in rec.features if f.type == "CDS"]
    assert len(cds_feats) == 2
    for cf in cds_feats:
        assert cf.qualifiers.get("gene_kind") == ["biosynthetic"]
        assert any("TOUCAN" in gf for gf in cf.qualifiers.get("gene_functions", []))

    # Check summary TSV
    with open(tsv_file, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        assert len(rows) == 1
        assert rows[0]["cluster_id"] == "sample_X_toucan_cluster_001"
        assert rows[0]["gene_count"] == "2"
        assert "PF00109" in rows[0]["pfam_domains"]


def test_is_toucan_complete(tmp_path: Path) -> None:
    assert not is_toucan_complete(tmp_path)
    (tmp_path / "test_toucan_summary.tsv").write_text(
        "sample\tcluster\n", encoding="utf-8"
    )
    assert not is_toucan_complete(tmp_path)
    (tmp_path / "test_toucan_summary.json").write_text("[]", encoding="utf-8")
    assert is_toucan_complete(tmp_path)


def test_toucan_tool_registered() -> None:
    tool = registry.get("toucan")
    assert isinstance(tool, TOUCANTool)
    assert tool.name == "toucan"
    assert tool.step == 1
    assert "TOUCAN" in tool.description or "supervised" in tool.description.lower()

    # Test resolving step 1 tools
    resolved = registry.resolve_tools_for_step(step=1, requested="toucan")
    assert len(resolved) == 1
    assert resolved[0].name == "toucan"


def test_parse_genome_inputs_genbank(tmp_path: Path) -> None:
    sample_dir = tmp_path / "sample_gbk"
    sample_dir.mkdir()

    contig = SeqRecord(Seq("ATGCGT" * 1000), id="contig1", description="test")
    contig.annotations["molecule_type"] = "DNA"
    feat = SeqFeature(
        FeatureLocation(0, 300, strand=1),
        type="CDS",
        qualifiers={
            "protein_id": ["P001"],
            "locus_tag": ["L001"],
            "product": ["hypothetical"],
            "translation": ["M" * 99],
        },
    )
    contig.features.append(feat)

    gbk_path = sample_dir / "genome.gbk"
    with open(gbk_path, "w", encoding="utf-8") as fh:
        SeqIO.write(contig, fh, "genbank")

    genome = parse_genome_inputs(sample_dir)
    assert "contig1" in genome.contigs
    assert len(genome.contigs["contig1"].cds_list) == 1
    assert genome.contigs["contig1"].cds_list[0].locus_tag == "L001"


def test_predict_sliding_windows(tmp_path: Path) -> None:
    pkg_dir = get_packaged_toucan_dir()
    assert pkg_dir is not None
    model_path = pkg_dir / "toucan_rf.joblib"
    vocab_path = pkg_dir / "toucan_vocab.json"

    cds1 = CDSFeature("g1", "c1", 100, 1000, 1, "p1", "l1", "synthase", "M" * 300)
    win1 = SlidingWindow("w1", "c1", 100, 1000, 0, 0, [cds1], 300)

    # Positive domain hits
    prot_doms = {"g1": ["PF00109", "PF00550", "PF00067", "PF00668"]}
    preds = predict_sliding_windows(
        [win1], prot_doms, model_path, vocab_path, threshold=0.50
    )
    assert len(preds) == 1
    assert preds[0].score >= 0.50
    assert preds[0].is_positive


def test_run_toucan_synthetic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample_dir = tmp_path / "sample_synthetic"
    sample_dir.mkdir()

    # Create synthetic GenBank file with 4 genes
    contig = SeqRecord(Seq("ATGCGT" * 2000), id="contig1", description="test genome")
    contig.annotations["molecule_type"] = "DNA"
    for i in range(4):
        feat = SeqFeature(
            FeatureLocation(i * 1000, (i + 1) * 1000 - 100, strand=1),
            type="CDS",
            qualifiers={
                "protein_id": [f"P{i:03d}"],
                "locus_tag": [f"L{i:03d}"],
                "product": ["biosynthetic enzyme"],
                "translation": ["M" * 299],
            },
        )
        contig.features.append(feat)

    gbk_path = sample_dir / "sample_synthetic.gbk"
    with open(gbk_path, "w", encoding="utf-8") as fh:
        SeqIO.write(contig, fh, "genbank")

    # Mock Pfam annotation to return BGC domains for these proteins
    dummy_hmm = tmp_path / "dummy.hmm"
    dummy_hmm.write_text("HMMER3/f\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(dummy_hmm))

    mock_domains = {
        "L000": ["PF00109", "PF00550"],
        "L001": ["PF00067", "PF02801"],
        "L002": ["PF00668"],
        "L003": ["PF00501"],
    }

    with patch("funsuite_bgc_np.toucan.run_pfam_annotation", return_value=mock_domains):
        out_dir = run_toucan(
            input_path=sample_dir,
            output_dir=tmp_path / "results",
            window_length=500,  # small window to fit genes
            overlap=0.50,
            threshold=0.30,
            min_genes=2,
        )

    assert out_dir.is_dir()
    assert is_toucan_complete(out_dir)
    tsv_path = out_dir / "sample_synthetic_toucan_summary.tsv"
    json_path = out_dir / "sample_synthetic_toucan_summary.json"
    assert tsv_path.is_file()
    assert json_path.is_file()

    with open(json_path, encoding="utf-8") as jf:
        clusters = json.load(jf)
    assert len(clusters) >= 1
    assert "PF00109" in clusters[0]["pfam_domains"]


def test_toucan_cluster_genes_property() -> None:
    cds = CDSFeature("g1", "c1", 0, 100, 1, "p1", "l1", "prod", "M" * 30)
    c = TOUCANCluster(
        cluster_id="c1",
        sample="s",
        contig="c",
        start=0,
        end=100,
        score=0.95,
        cds_features=[cds],
        pfam_domains=["PF00001"],
        prediction_method="rf",
    )
    assert c.genes == [cds]
    assert len(c.genes) == 1


def test_run_toucan_with_pipeline_reporter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.reporting import PipelineReporter

    sample_dir = tmp_path / "sample_rep"
    sample_dir.mkdir()

    contig = SeqRecord(Seq("ATGCGT" * 2000), id="contig1", description="test genome")
    contig.annotations["molecule_type"] = "DNA"
    for i in range(4):
        feat = SeqFeature(
            FeatureLocation(i * 1000, (i + 1) * 1000 - 100, strand=1),
            type="CDS",
            qualifiers={
                "protein_id": [f"P{i:03d}"],
                "locus_tag": [f"L{i:03d}"],
                "product": ["biosynthetic enzyme"],
                "translation": ["M" * 299],
            },
        )
        contig.features.append(feat)

    gbk_path = sample_dir / "sample_rep.gbk"
    with open(gbk_path, "w", encoding="utf-8") as fh:
        SeqIO.write(contig, fh, "genbank")

    dummy_hmm = tmp_path / "dummy.hmm"
    dummy_hmm.write_text("HMMER3/f\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(dummy_hmm))

    mock_domains = {
        "L000": ["PF00109", "PF00550"],
        "L001": ["PF00067", "PF02801"],
        "L002": ["PF00668"],
        "L003": ["PF00501"],
    }

    reporter = PipelineReporter(tmp_path / "logs")
    log_file = reporter.start_tool(1, 1, 1, "TOUCAN (sample_rep)")

    with patch("funsuite_bgc_np.toucan.run_pfam_annotation", return_value=mock_domains):
        out_dir = run_toucan(
            input_path=sample_dir,
            output_dir=tmp_path / "results",
            window_length=500,
            overlap=0.50,
            threshold=0.30,
            min_genes=2,
            reporter=reporter,
            log_file=log_file,
        )

    reporter.complete_tool(1, 1, 1, "TOUCAN (sample_rep)")
    reporter.close()

    assert out_dir.is_dir()
    assert is_toucan_complete(out_dir)
    log_content = log_file.read_text(encoding="utf-8")
    assert "TOUCAN cluster: id=" in log_content
    assert "genes=" in log_content


def test_toucan_reuses_completed_output(tmp_path: Path) -> None:
    from funsuite_bgc_np.reporting import PipelineReporter

    out_dir = tmp_path / "results" / "sample" / "toucan"
    out_dir.mkdir(parents=True)
    (out_dir / "sample_toucan_summary.tsv").write_text("sample\n", encoding="utf-8")
    (out_dir / "sample_toucan_summary.json").write_text("[]", encoding="utf-8")

    assert is_toucan_complete(out_dir) is True

    reporter = PipelineReporter(tmp_path / "logs")
    log_file = reporter.start_tool(1, 1, 1, "TOUCAN (sample)")

    with patch("funsuite_bgc_np.toucan.prepare_toucan") as mock_prep:
        res = run_toucan(
            tmp_path / "sample",
            output_dir=out_dir,
            reporter=reporter,
            log_file=log_file,
        )
        assert res == out_dir
        mock_prep.assert_not_called()

    reporter.complete_tool(1, 1, 1, "TOUCAN (sample)")
    reporter.close()

    log_content = log_file.read_text(encoding="utf-8")
    assert "Reused completed TOUCAN output:" in log_content
