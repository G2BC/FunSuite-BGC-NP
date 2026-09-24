"""Tests for the Pfam-window classifier (``funsuite-pfamwin``; legacy module ``toucan``)."""

from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

import funsuite_bgc_np
from funsuite_bgc_np.base import registry
from funsuite_bgc_np.consolidation.parsers.toucan import PfamWindowParser
from funsuite_bgc_np.toucan import (
    CORPUS_HELD_OUT_PREFIX,
    CORPUS_SHA256,
    CORPUS_TRAIN_PREFIX,
    MODEL_CARD_NAME,
    MODEL_FILES,
    PFAM_SUBSET_NAME,
    PFAMWIN_METHOD,
    PFAMWIN_TOOL_NAME,
    CDSFeature,
    ContigData,
    GenomeData,
    PfamWindowCluster,
    PfamWindowTool,
    SlidingWindow,
    WindowPrediction,
    apply_majority_vote,
    apply_successive_merge,
    bootstrap_toucan,
    check_toucan_assets,
    describe_missing_assets,
    ensure_corpus_archive,
    export_toucan_clusters,
    extract_pfam_subset,
    generate_sliding_windows,
    is_toucan_complete,
    load_corpus_split,
    load_model_card,
    normalize_classifier,
    parse_domains_text,
    parse_genome_inputs,
    predict_sliding_windows,
    prepare_toucan,
    run_toucan,
    toucan_assets_dir,
    train_pfamwin_models,
    verify_toucan_dependencies,
    write_model_card,
)

# The Pfam-window classifier is a FunSuite heuristic (funsuite-heuristic:pfamwin, T20).
pytestmark = pytest.mark.heuristic

POSITIVE_DOMAINS = ["PF00109", "PF02801", "PF00698", "PF00550", "PF00067", "PF08659"]
NEGATIVE_DOMAINS = ["PF07690", "PF00270", "PF00271", "PF00026", "PF00141", "PF13193"]


def _domains_text(header: str, accessions: list[str]) -> str:
    """One ``.domains`` file in the verified corpus format (``PFxxxxx.vv|name`` per line)."""
    lines = [f">{header}"] + [f"{acc}.{i + 1}|name_{acc}" for i, acc in enumerate(accessions)]
    return "\n".join(lines) + "\n"


def make_corpus_zip(path: Path, n_train: int = 12, n_held: int = 4) -> Path:
    """Synthetic archive with the verified pos50neg50 layout.

    ``train/`` and ``validation/`` hold ``BGC*.domains`` positives and
    ``ortho_*.negative.domains`` negatives; other file types are ignored by the loader.
    """
    with zipfile.ZipFile(path, "w") as zf:
        for prefix, n in ((CORPUS_TRAIN_PREFIX, n_train), (CORPUS_HELD_OUT_PREFIX, n_held)):
            for i in range(n):
                pos = POSITIVE_DOMAINS[: 3 + (i % 3)] + [POSITIVE_DOMAINS[i % 6]]
                zf.writestr(f"{prefix}BGC{i:07d}.domains", _domains_text(f"BGC{i:07d}", pos))
                neg = NEGATIVE_DOMAINS[: 3 + (i % 3)] + [NEGATIVE_DOMAINS[i % 6]]
                zf.writestr(
                    f"{prefix}ortho_{i}_{i + 7000}.negative.domains",
                    _domains_text("154538.1:0024b6|154538.1:0024b7", neg),
                )
            zf.writestr(f"{prefix}BGC0000000.fasta", ">BGC0000000\nMKT\n")
    return path


def make_pfam_hmm(path: Path, accessions: list[str]) -> Path:
    """Write one profile HMM per accession (built with pyhmmer from a synthetic sequence)."""
    import pyhmmer

    alphabet = pyhmmer.easel.Alphabet.amino()
    builder = pyhmmer.plan7.Builder(alphabet)
    background = pyhmmer.plan7.Background(alphabet)
    residues = "ACDEFGHIKLMNPQRSTVWY"
    with open(path, "wb") as fh:
        for n, acc in enumerate(accessions):
            seq_text = "".join(residues[(i * (n + 3)) % 20] for i in range(60))
            seq = pyhmmer.easel.TextSequence(
                name=acc.encode(), sequence=seq_text.encode()
            ).digitize(alphabet)
            hmm, _profile, _optimized = builder.build(seq, background)
            hmm.accession = f"{acc}.{n + 1}".encode()
            hmm.write(fh)
    return path


@pytest.fixture
def trained_assets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Train tiny models into a managed assets directory and point the tool at it."""
    assets = tmp_path / "assets"
    assets.mkdir()
    corpus = make_corpus_zip(tmp_path / "corpus.zip")
    card = train_pfamwin_models(corpus, assets)
    n_vocab = len(card["vocabulary"])
    card["pfam"] = {
        "source": "synthetic",
        "subset": str(assets / PFAM_SUBSET_NAME),
        "profiles_expected": n_vocab,
        "profiles_found": n_vocab,
        "extracted_at": "test",
    }
    write_model_card(card, assets / MODEL_CARD_NAME)
    (assets / PFAM_SUBSET_NAME).write_text("HMMER3/f\n", encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_TOUCAN_DIR", str(assets))
    monkeypatch.delenv("FUNSUITE_PFAM_HMM", raising=False)
    return assets


def _synthetic_genome(sample_dir: Path, name: str) -> Path:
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
    gbk_path = sample_dir / f"{name}.gbk"
    with open(gbk_path, "w", encoding="utf-8") as fh:
        SeqIO.write(contig, fh, "genbank")
    return gbk_path


MOCK_DOMAINS = {
    "L000": ["PF00109", "PF00550"],
    "L001": ["PF00067", "PF02801"],
    "L002": ["PF00698"],
    "L003": ["PF08659"],
}


# ---------------------------------------------------------------------------------------
# Assets, naming, corpus
# ---------------------------------------------------------------------------------------
def test_no_models_are_bundled_with_the_package() -> None:
    assert not (Path(funsuite_bgc_np.__file__).parent / "data" / "toucan").exists()


def test_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_assets"
    monkeypatch.setenv("FUNSUITE_TOUCAN_DIR", str(custom_dir))
    assert toucan_assets_dir() == custom_dir.resolve()


def test_normalize_classifier_aliases_and_rejects_unknown() -> None:
    assert normalize_classifier("randomforest") == "randomforest"
    assert normalize_classifier("RF") == "randomforest"
    assert normalize_classifier("logistic") == "logit"
    assert normalize_classifier("mlp") == "mlp"
    with pytest.raises(ValueError, match="unknown classifier"):
        normalize_classifier("svm")


def test_parse_domains_text_strips_versions_and_header() -> None:
    counts = parse_domains_text(
        ">BGC0000003\nPF00109.26|ketoacyl-synt\nPF02801.22|Ketoacyl-synt_C\nPF00109.26|ketoacyl-synt\n\n"
    )
    assert counts == {"PF00109": 2, "PF02801": 1}


def test_load_corpus_split_labels_negatives_by_file_name(tmp_path: Path) -> None:
    corpus = make_corpus_zip(tmp_path / "corpus.zip", n_train=3, n_held=2)
    train = load_corpus_split(corpus, CORPUS_TRAIN_PREFIX)
    assert len(train) == 6
    assert {inst.label for inst in train if ".negative." in inst.name} == {0}
    assert {inst.label for inst in train if "/BGC" in inst.name} == {1}
    assert all(inst.counts for inst in train)
    with pytest.raises(RuntimeError, match="no .domains files"):
        load_corpus_split(corpus, "pos50neg50/test/")


def test_ensure_corpus_archive_rejects_unpinned_content(tmp_path: Path) -> None:
    archive = tmp_path / "pos50neg50.zip"
    archive.write_bytes(b"stale content")

    def fake_download(url: str, dest: str) -> None:
        Path(dest).write_bytes(b"not the pinned archive")

    with (
        patch("funsuite_bgc_np.toucan.urllib.request.urlretrieve", side_effect=fake_download),
        pytest.raises(RuntimeError, match=CORPUS_SHA256),
    ):
        ensure_corpus_archive(archive)
    assert not archive.exists()
    assert not list(tmp_path.glob("*.part"))


# ---------------------------------------------------------------------------------------
# Training and model card
# ---------------------------------------------------------------------------------------
def test_train_records_held_out_metrics_for_every_classifier(tmp_path: Path) -> None:
    corpus = make_corpus_zip(tmp_path / "corpus.zip")
    assets = tmp_path / "assets"
    card = train_pfamwin_models(corpus, assets)

    assert card["tool"] == PFAMWIN_TOOL_NAME
    assert card["method"] == PFAMWIN_METHOD == "funsuite-heuristic:pfamwin"
    assert card["vocabulary"] == sorted(POSITIVE_DOMAINS + NEGATIVE_DOMAINS)
    assert card["corpus"]["train"] == {
        "prefix": CORPUS_TRAIN_PREFIX,
        "instances": 24,
        "positives": 12,
        "negatives": 12,
    }
    assert card["corpus"]["held_out"]["instances"] == 8
    assert card["corpus"]["dropped_accessions"] == []
    assert card["training"]["random_seed"] == 42
    assert card["pfam"] is None
    for key, filename in MODEL_FILES.items():
        assert (assets / filename).stat().st_size > 0
        held_out = card["classifiers"][key]["held_out"]
        assert held_out["n"] == 8
        for metric in ("precision", "recall", "f1", "accuracy"):
            assert 0.0 <= held_out[metric] <= 1.0
    assert card["classifiers"]["randomforest"]["held_out"]["f1"] == 1.0
    assert load_model_card(assets / MODEL_CARD_NAME)["vocabulary"] == card["vocabulary"]


def test_train_restricts_vocabulary_to_available_profiles(tmp_path: Path) -> None:
    corpus = make_corpus_zip(tmp_path / "corpus.zip")
    available = set(POSITIVE_DOMAINS + NEGATIVE_DOMAINS) - {"PF00109", "PF07690"}
    card = train_pfamwin_models(corpus, tmp_path / "assets", allowed_accessions=available)
    assert "PF00109" not in card["vocabulary"]
    assert card["corpus"]["dropped_accessions"] == ["PF00109", "PF07690"]


def test_load_model_card_rejects_cards_without_metrics(tmp_path: Path) -> None:
    card_path = tmp_path / MODEL_CARD_NAME
    card_path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot read"):
        load_model_card(card_path)
    write_model_card(
        {"schema_version": 1, "vocabulary": ["PF00109"], "classifiers": {"randomforest": {}}},
        card_path,
    )
    with pytest.raises(ValueError, match="held-out metrics"):
        load_model_card(card_path)


def test_extract_pfam_subset_copies_only_requested_profiles(tmp_path: Path) -> None:
    import pyhmmer

    source = make_pfam_hmm(tmp_path / "Pfam-A.hmm", ["PF00109", "PF00067", "PF07690"])
    dest = tmp_path / PFAM_SUBSET_NAME
    found = extract_pfam_subset(source, {"PF00109", "PF07690", "PF99999"}, dest)
    assert found == {"PF00109", "PF07690"}
    with pyhmmer.plan7.HMMFile(str(dest)) as hmm_file:
        accessions = sorted(
            (acc.decode() if isinstance(acc, bytes) else str(acc)).split(".")[0]
            for acc in (hmm.accession for hmm in hmm_file)
        )
    assert accessions == ["PF00109", "PF07690"]


# ---------------------------------------------------------------------------------------
# Pre-flight
# ---------------------------------------------------------------------------------------
def test_describe_missing_assets_lists_every_gap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FUNSUITE_TOUCAN_DIR", str(tmp_path))
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(tmp_path / "nonexistent.hmm"))
    with patch("funsuite_bgc_np.toucan._pfam_candidates", return_value=iter([])):
        problems = describe_missing_assets()
        assert not check_toucan_assets()
    joined = "\n".join(problems)
    assert "classifier model" in joined
    assert "model card" in joined
    assert "no Pfam HMM database" in joined


def test_check_assets_true_with_trained_assets(trained_assets: Path) -> None:
    for key in MODEL_FILES:
        assert describe_missing_assets(key) == []
    assert check_toucan_assets("mlp")


def test_model_card_without_pfam_extraction_is_not_ready(trained_assets: Path) -> None:
    card = load_model_card(trained_assets / MODEL_CARD_NAME)
    card["pfam"] = None
    write_model_card(card, trained_assets / MODEL_CARD_NAME)
    problems = describe_missing_assets()
    assert any("extracted Pfam" in p for p in problems)


def test_verify_dependencies_reports_missing() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.toucan.describe_missing_assets", return_value=["model missing"]),
    ):
        missing = verify_toucan_dependencies()
    assert any("scikit-learn" in m for m in missing)
    assert any("pyhmmer" in m for m in missing)
    assert any("biopython" in m for m in missing)
    assert any(PFAMWIN_TOOL_NAME in m and "model missing" in m for m in missing)


def test_prepare_strict_rule() -> None:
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


def test_prepare_reports_held_out_f1(trained_assets: Path) -> None:
    reporter = MagicMock()
    prepare_toucan(reporter=reporter, classifier="logit")
    message = reporter.initialization.call_args.args[0]
    assert message.startswith(PFAMWIN_TOOL_NAME)
    assert "classifier=logit" in message
    assert "held-out F1=" in message
    assert PFAMWIN_METHOD in message


# ---------------------------------------------------------------------------------------
# Windows, merge, vote, export
# ---------------------------------------------------------------------------------------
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
        classifier="mlp",
    )

    assert len(clusters) == 1
    c = clusters[0]
    assert c.cluster_id == "test_sample_pfamwin_cluster_001"
    assert c.classifier == "mlp"
    assert c.sample == "test_sample"
    assert c.contig == "c1"
    assert c.start == 100
    assert len(c.cds_features) >= 3
    assert any("PF00109" in d for d in c.pfam_domains)


def test_export_attributes_every_artifact_to_the_heuristic(tmp_path: Path) -> None:
    cds1 = CDSFeature("g1", "ctgA", 100, 1000, 1, "p1", "locus1", "PKS", "M" * 300)
    cds2 = CDSFeature("g2", "ctgA", 1200, 2500, -1, "p2", "locus2", "P450", "M" * 400)

    genome = GenomeData(
        sample_name="sample_X",
        contigs={
            "ctgA": ContigData(contig_id="ctgA", sequence="A" * 5000, cds_list=[cds1, cds2])
        },
    )
    cluster = PfamWindowCluster(
        cluster_id="sample_X_pfamwin_cluster_001",
        sample="sample_X",
        contig="ctgA",
        start=100,
        end=2500,
        score=0.92,
        cds_features=[cds1, cds2],
        pfam_domains=["PF00109", "PF00067"],
        classifier="randomforest",
    )

    out_dir = tmp_path / "toucan"
    export_toucan_clusters([cluster], genome, out_dir)

    gbk_file = out_dir / "sample_X_pfamwin_cluster_001.gbk"
    gff_file = out_dir / "sample_X_pfamwin_cluster_001.gff"
    tsv_file = out_dir / "sample_X_pfamwin_summary.tsv"
    json_file = out_dir / "sample_X_pfamwin_summary.json"
    assert (out_dir / "sample_X_pfamwin_cluster_001.fna").is_file()
    assert gbk_file.is_file() and gff_file.is_file() and tsv_file.is_file() and json_file.is_file()

    # GenBank: producer and provenance on the region and on every CDS
    rec = SeqIO.read(str(gbk_file), "genbank")
    region = next(f for f in rec.features if f.type == "region")
    assert region.qualifiers["tool"] == [PFAMWIN_TOOL_NAME]
    assert region.qualifiers["method"] == [PFAMWIN_METHOD]
    cds_feats = [f for f in rec.features if f.type == "CDS"]
    assert len(cds_feats) == 2
    for cf in cds_feats:
        assert cf.qualifiers.get("gene_kind") == ["biosynthetic"]
        assert any(PFAMWIN_METHOD in gf for gf in cf.qualifiers.get("gene_functions", []))

    # GFF3: source column and method attribute; 1-based coordinates
    gff_lines = [ln.split("\t") for ln in gff_file.read_text().splitlines() if not ln.startswith("#")]
    assert {cols[1] for cols in gff_lines} == {PFAMWIN_TOOL_NAME}
    assert gff_lines[0][2] == "region" and gff_lines[0][3] == "101"
    assert f"method={PFAMWIN_METHOD}" in gff_lines[0][8]

    # Summary TSV/JSON: method, tool and classifier columns
    with open(tsv_file, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    assert len(rows) == 1
    assert rows[0]["cluster_id"] == "sample_X_pfamwin_cluster_001"
    assert rows[0]["method"] == PFAMWIN_METHOD
    assert rows[0]["tool"] == PFAMWIN_TOOL_NAME
    assert rows[0]["classifier"] == "randomforest"
    assert rows[0]["gene_count"] == "2"
    assert "PF00109" in rows[0]["pfam_domains"]
    assert json.loads(json_file.read_text())[0]["method"] == PFAMWIN_METHOD

    # Nothing written attributes the locus to the upstream tool
    for artefact in out_dir.iterdir():
        assert "toucan" not in artefact.name.lower()
        assert "toucan" not in artefact.read_text(encoding="utf-8").lower()


def test_is_toucan_complete(tmp_path: Path) -> None:
    assert not is_toucan_complete(tmp_path)
    (tmp_path / "test_pfamwin_summary.tsv").write_text("sample\tcluster\n", encoding="utf-8")
    assert not is_toucan_complete(tmp_path)
    (tmp_path / "test_pfamwin_summary.json").write_text("[]", encoding="utf-8")
    assert is_toucan_complete(tmp_path)
    # The pre-relabel file names are not recognised as a finished run
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    (legacy / "test_toucan_summary.tsv").write_text("", encoding="utf-8")
    (legacy / "test_toucan_summary.json").write_text("[]", encoding="utf-8")
    assert not is_toucan_complete(legacy)


def test_tool_registered_under_legacy_key_without_upstream_attribution() -> None:
    tool = registry.get("toucan")
    assert isinstance(tool, PfamWindowTool)
    assert tool.name == "toucan"
    assert tool.step == 1
    assert "TOUCAN" not in tool.description
    assert PFAMWIN_METHOD in tool.description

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


# ---------------------------------------------------------------------------------------
# End-to-end with models trained in the test
# ---------------------------------------------------------------------------------------
def test_predict_sliding_windows_uses_the_trained_model(trained_assets: Path) -> None:
    card = load_model_card(trained_assets / MODEL_CARD_NAME)
    model_path = trained_assets / MODEL_FILES["randomforest"]

    cds1 = CDSFeature("g1", "c1", 100, 1000, 1, "p1", "l1", "synthase", "M" * 300)
    cds2 = CDSFeature("g2", "c1", 2000, 3000, 1, "p2", "l2", "helicase", "M" * 300)
    win_pos = SlidingWindow("w1", "c1", 100, 1000, 0, 0, [cds1], 300)
    win_neg = SlidingWindow("w2", "c1", 2000, 3000, 1, 1, [cds2], 300)

    prot_doms = {"g1": POSITIVE_DOMAINS[:4], "g2": NEGATIVE_DOMAINS[:4]}
    preds = predict_sliding_windows(
        [win_pos, win_neg], prot_doms, model_path, card["vocabulary"], threshold=0.50
    )
    assert len(preds) == 2
    assert preds[0].is_positive and preds[0].score >= 0.50
    assert not preds[1].is_positive and preds[1].score < 0.50


def test_run_toucan_synthetic_end_to_end(trained_assets: Path, tmp_path: Path) -> None:
    sample_dir = tmp_path / "sample_synthetic"
    _synthetic_genome(sample_dir, "sample_synthetic")

    with patch("funsuite_bgc_np.toucan.run_pfam_annotation", return_value=MOCK_DOMAINS):
        out_dir = run_toucan(
            input_path=sample_dir,
            output_dir=tmp_path / "results",
            window_length=500,  # small window to fit genes
            overlap=0.50,
            threshold=0.30,
            min_genes=2,
        )

    assert out_dir == (tmp_path / "results" / "sample_synthetic" / "toucan").resolve()
    assert is_toucan_complete(out_dir)
    with open(out_dir / "sample_synthetic_pfamwin_summary.json", encoding="utf-8") as jf:
        clusters = json.load(jf)
    assert len(clusters) >= 1
    assert clusters[0]["cluster_id"] == "sample_synthetic_pfamwin_cluster_001"
    assert clusters[0]["method"] == PFAMWIN_METHOD
    assert clusters[0]["tool"] == PFAMWIN_TOOL_NAME
    assert clusters[0]["classifier"] == "randomforest"
    assert "PF00109" in clusters[0]["pfam_domains"]

    # The consolidation parser owns the legacy directory and stamps the heuristic label
    parser = PfamWindowParser()
    assert parser.output_dir_names == ("toucan",)
    assert parser.can_parse(out_dir)
    raw = parser.parse(out_dir, "sample_synthetic")
    assert len(raw) == len(clusters)
    assert raw[0].tool_name == PFAMWIN_TOOL_NAME
    assert raw[0].method == PFAMWIN_METHOD
    assert raw[0].start == clusters[0]["start"]
    assert raw[0].metadata["classifier"] == "randomforest"
    assert all(d["source"] == PFAMWIN_TOOL_NAME for d in raw[0].domains)


def test_run_toucan_with_pipeline_reporter(trained_assets: Path, tmp_path: Path) -> None:
    from funsuite_bgc_np.reporting import PipelineReporter

    sample_dir = tmp_path / "sample_rep"
    _synthetic_genome(sample_dir, "sample_rep")

    reporter = PipelineReporter(tmp_path / "logs")
    log_file = reporter.start_tool(1, 1, 1, f"{PFAMWIN_TOOL_NAME} (sample_rep)")

    with patch("funsuite_bgc_np.toucan.run_pfam_annotation", return_value=MOCK_DOMAINS):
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

    reporter.complete_tool(1, 1, 1, f"{PFAMWIN_TOOL_NAME} (sample_rep)")
    reporter.close()

    assert is_toucan_complete(out_dir)
    log_content = log_file.read_text(encoding="utf-8")
    assert f"{PFAMWIN_TOOL_NAME} locus: id=" in log_content
    assert f"method={PFAMWIN_METHOD}" in log_content
    assert "TOUCAN" not in log_content


def test_run_toucan_reuses_completed_output(tmp_path: Path) -> None:
    from funsuite_bgc_np.reporting import PipelineReporter

    out_dir = tmp_path / "results" / "sample" / "toucan"
    out_dir.mkdir(parents=True)
    (out_dir / "sample_pfamwin_summary.tsv").write_text("sample\n", encoding="utf-8")
    (out_dir / "sample_pfamwin_summary.json").write_text("[]", encoding="utf-8")

    reporter = PipelineReporter(tmp_path / "logs")
    log_file = reporter.start_tool(1, 1, 1, f"{PFAMWIN_TOOL_NAME} (sample)")

    with patch("funsuite_bgc_np.toucan.prepare_toucan") as mock_prep:
        res = run_toucan(
            tmp_path / "sample",
            output_dir=out_dir,
            reporter=reporter,
            log_file=log_file,
        )
        assert res == out_dir
        mock_prep.assert_not_called()

    reporter.complete_tool(1, 1, 1, f"{PFAMWIN_TOOL_NAME} (sample)")
    reporter.close()

    log_content = log_file.read_text(encoding="utf-8")
    assert f"Reused completed {PFAMWIN_TOOL_NAME} output:" in log_content


# ---------------------------------------------------------------------------------------
# Bootstrap (installation step), fully offline
# ---------------------------------------------------------------------------------------
def test_bootstrap_reuses_complete_assets_without_network(trained_assets: Path) -> None:
    with patch(
        "funsuite_bgc_np.toucan.ensure_corpus_archive",
        side_effect=AssertionError("must not download"),
    ):
        assert bootstrap_toucan(assets_dir=trained_assets) == trained_assets


def test_bootstrap_builds_subset_models_and_card_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = make_corpus_zip(tmp_path / "corpus.zip")
    all_accessions = POSITIVE_DOMAINS + NEGATIVE_DOMAINS
    # A "full" Pfam that lacks one corpus accession: it is dropped and recorded
    pfam = make_pfam_hmm(tmp_path / "Pfam-A.hmm", [a for a in all_accessions if a != "PF08659"])
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(pfam))
    assets = tmp_path / "assets"

    with patch("funsuite_bgc_np.toucan.ensure_corpus_archive", return_value=corpus):
        bootstrap_toucan(assets_dir=assets)

    card = load_model_card(assets / MODEL_CARD_NAME)
    assert "PF08659" not in card["vocabulary"]
    assert card["corpus"]["dropped_accessions"] == ["PF08659"]
    assert card["pfam"]["profiles_found"] == card["pfam"]["profiles_expected"] == 11
    assert card["pfam"]["source"] == str(pfam)
    assert (assets / PFAM_SUBSET_NAME).stat().st_size > 0
    for key in MODEL_FILES:
        assert describe_missing_assets(key, assets) == []


def test_bootstrap_refuses_a_partial_pfam_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = make_corpus_zip(tmp_path / "corpus.zip")
    pfam = make_pfam_hmm(tmp_path / "PF05141.hmm", ["PF00109"])
    monkeypatch.setenv("FUNSUITE_PFAM_HMM", str(pfam))
    assets = tmp_path / "assets"

    with (
        patch("funsuite_bgc_np.toucan.ensure_corpus_archive", return_value=corpus),
        pytest.raises(RuntimeError, match="not a complete Pfam-A.hmm"),
    ):
        bootstrap_toucan(assets_dir=assets)
    assert not (assets / PFAM_SUBSET_NAME).exists()
    assert not (assets / MODEL_CARD_NAME).exists()


# ---------------------------------------------------------------------------------------
# Consolidation ETL: the legacy results directory is matched through the parser alias
# ---------------------------------------------------------------------------------------
def test_consolidation_etl_owns_the_legacy_toucan_directory(tmp_path: Path) -> None:
    from funsuite_bgc_np.consolidation import consolidate_sample

    sample_dir = tmp_path / "sample_etl"
    _synthetic_genome(sample_dir, "genome")
    tool_dir = sample_dir / "toucan"
    tool_dir.mkdir()
    record = {
        "sample": "sample_etl",
        "cluster_id": "sample_etl_pfamwin_cluster_001",
        "contig": "contig1",
        "start": 1,
        "end": 2900,
        "length_bp": 2900,
        "score": "0.8100",
        "classifier": "randomforest",
        "method": PFAMWIN_METHOD,
        "tool": PFAMWIN_TOOL_NAME,
        "gene_count": 3,
        "genes": "L000,L001,L002",
        "pfam_domains": "PF00109,PF00550,PF00067",
        "gbk_file": "sample_etl_pfamwin_cluster_001.gbk",
    }
    (tool_dir / "sample_etl_pfamwin_summary.json").write_text(json.dumps([record]), encoding="utf-8")

    report = consolidate_sample(
        sample_dir=sample_dir,
        assembly_path=sample_dir / "genome.gbk",
        skip_bigscape=True,
        skip_corefinder=True,
        skip_mibig_blast=True,
    )

    assert PFAMWIN_TOOL_NAME in report.tools_detected
    assert "TOUCAN" not in report.tools_detected
    assert report.total_consolidated_bgcs == 1
    prediction = report.bgcs[0].tool_predictions[0]
    assert prediction.tool_name == PFAMWIN_TOOL_NAME
    assert prediction.method == PFAMWIN_METHOD
    assert prediction.start == 1 and prediction.end == 2900
