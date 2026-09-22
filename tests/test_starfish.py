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
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import check_tool_health
from funsuite_bgc_np.starfish import (
    CDSAnnotation,
    GenomeData,
    StarfishTool,
    StarshipCaptain,
    StarshipElement,
    bootstrap_starfish,
    check_starfish_assets,
    classify_biosynthetic_cargo,
    detect_accessory_genes,
    detect_flanking_repeats,
    detect_starship_captains,
    export_starship_clusters,
    get_packaged_starfish_dir,
    get_starfish_db_dir,
    parse_genome_inputs,
    prepare_starfish,
    run_starfish,
    starfish_assets_dir,
    verify_starfish_dependencies,
)


def test_starfish_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_starfish"
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(custom_dir))
    assert starfish_assets_dir() == custom_dir.resolve()


def test_packaged_starfish_dir_exists() -> None:
    pkg_dir = get_packaged_starfish_dir()
    assert pkg_dir is not None
    assert (pkg_dir / "YRsuperfams.p1-512.hmm").is_file()
    assert (pkg_dir / "duf3723.hmm").is_file()
    assert (pkg_dir / "fre.hmm").is_file()
    assert (pkg_dir / "nlr.hmm").is_file()
    assert (pkg_dir / "plp.hmm").is_file()
    assert (pkg_dir / "myb.hmm").is_file()
    assert (pkg_dir / "YRsuperfamRefs.faa").is_file()


def test_check_starfish_assets_returns_true_when_present() -> None:
    assert check_starfish_assets()


def test_check_starfish_assets_returns_false_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_dir = tmp_path / "empty_starfish"
    empty_dir.mkdir()
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(empty_dir))
    with patch("funsuite_bgc_np.starfish.get_packaged_starfish_dir", return_value=None):
        assert not check_starfish_assets()


def test_verify_starfish_dependencies_raises_when_assets_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_dir = tmp_path / "empty_starfish"
    empty_dir.mkdir()
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(empty_dir))
    with (
        patch("funsuite_bgc_np.starfish.get_packaged_starfish_dir", return_value=None),
        pytest.raises(
            RuntimeError,
            match="Rule: All downloads and configurations must occur during installation",
        ),
    ):
        verify_starfish_dependencies()


def test_verify_starfish_dependencies_raises_when_package_missing() -> None:
    with (
        patch("importlib.util.find_spec", return_value=None),
        pytest.raises(
            RuntimeError,
            match="Starfish requires the following missing Python packages",
        ),
    ):
        verify_starfish_dependencies()


def test_bootstrap_starfish_copies_assets(tmp_path: Path) -> None:
    target = tmp_path / "bootstrapped_starfish"
    out_dir = bootstrap_starfish(assets_dir=target)
    assert out_dir == target
    db_dir = target / "db"
    assert (db_dir / "YRsuperfams.p1-512.hmm").is_file()
    assert (db_dir / "duf3723.hmm").is_file()


def test_detect_flanking_repeats() -> None:
    # Construct sequence with a known 8 bp DR: "ACGTACGT" upstream and downstream
    prefix = "NNNNNNNNNN"
    dr = "ACGTACGT"
    middle = "GATCGATCGATCGATCGATC" * 5
    suffix = "NNNNNNNNNN"
    full_seq = prefix + dr + middle + dr + suffix

    up_coord = (0, len(prefix) + len(dr) + 5)
    down_coord = (len(prefix) + len(dr) + len(middle) - 5, len(full_seq))

    rep = detect_flanking_repeats(
        full_seq,
        upstream_search_coord=up_coord,
        downstream_search_coord=down_coord,
        min_dr=4,
        max_dr=10,
    )
    assert rep is not None
    assert rep.dr_sequence == "ACGTACGT"
    assert rep.dr_length == 8
    assert rep.upstream_coord[0] == len(prefix)
    assert rep.downstream_coord[0] == len(prefix) + len(dr) + len(middle)


def test_classify_biosynthetic_cargo() -> None:
    cds_pks = CDSAnnotation(
        contig_id="c1",
        locus_tag="gene1",
        protein_id="p1",
        gene_name="pks1",
        product="polyketide synthase type I",
        start=100,
        end=2000,
        strand=1,
        protein_seq="M" * 100,
    )
    cds_terpene = CDSAnnotation(
        contig_id="c1",
        locus_tag="gene2",
        protein_id="p2",
        gene_name="tc1",
        product="terpene synthase family protein",
        start=2500,
        end=4000,
        strand=-1,
        protein_seq="M" * 100,
    )
    cds_hypo = CDSAnnotation(
        contig_id="c1",
        locus_tag="gene3",
        protein_id="p3",
        gene_name="hyp1",
        product="hypothetical protein",
        start=4500,
        end=5000,
        strand=1,
        protein_seq="M" * 50,
    )

    biosyn_genes, classes = classify_biosynthetic_cargo(
        [cds_pks, cds_terpene, cds_hypo]
    )
    assert len(biosyn_genes) == 2
    assert "PKS" in classes
    assert "Terpene" in classes


def test_parse_genome_inputs_genbank(tmp_path: Path) -> None:
    gbk_file = tmp_path / "sample.gbk"
    rec = SeqRecord(Seq("ATGCGTAAATGCGTAA"), id="chr1", name="chr1")
    rec.annotations["molecule_type"] = "DNA"
    feat = SeqFeature(
        FeatureLocation(0, 15, strand=1),
        type="CDS",
        qualifiers={
            "locus_tag": ["GENE_01"],
            "product": ["DUF3435 domain protein"],
            "translation": ["MRKMR"],
        },
    )
    rec.features.append(feat)
    SeqIO.write([rec], gbk_file, "genbank")

    genome_data = parse_genome_inputs(gbk_file)
    assert genome_data.sample_name == "sample"
    assert "chr1" in genome_data.records
    assert len(genome_data.all_cds) == 1
    assert genome_data.all_cds[0].locus_tag == "GENE_01"


def test_parse_genome_inputs_fasta_and_gff(tmp_path: Path) -> None:
    fa_file = tmp_path / "sample.fasta"
    gff_file = tmp_path / "sample.gff3"

    rec = SeqRecord(Seq("ATGCGTAAATGCGTAA"), id="chr1")
    SeqIO.write([rec], fa_file, "fasta")

    gff_content = (
        "##gff-version 3\n"
        "chr1\tTest\tCDS\t1\t15\t.\t+\t0\tID=GENE_01;product=DUF3435 protein\n"
    )
    gff_file.write_text(gff_content, encoding="utf-8")

    sample_dir = tmp_path / "sample_folder"
    sample_dir.mkdir()
    fa_file.rename(sample_dir / "sample.fasta")
    gff_file.rename(sample_dir / "sample.gff3")

    genome_data = parse_genome_inputs(sample_dir)
    assert "chr1" in genome_data.records
    assert len(genome_data.all_cds) == 1
    assert genome_data.all_cds[0].locus_tag == "GENE_01"


def test_export_starship_clusters(tmp_path: Path) -> None:
    contig_seq = "ACGT" * 1000  # 4000 bp
    rec = SeqRecord(Seq(contig_seq), id="contig1")

    genome_data = GenomeData(sample_name="test_sample")
    genome_data.records["contig1"] = rec

    captain = StarshipCaptain(
        locus_tag="CAP01",
        contig_id="contig1",
        start=500,
        end=1500,
        strand=1,
        family="hephaestusFam",
        evalue=1e-100,
        score=450.0,
        protein_seq="M" * 200,
    )

    cargo1 = CDSAnnotation(
        contig_id="contig1",
        locus_tag="CARGO01",
        protein_id="P_CARGO01",
        gene_name="tc1",
        product="terpene synthase",
        start=1600,
        end=2500,
        strand=1,
        protein_seq="M" * 150,
    )

    elem = StarshipElement(
        element_id="test_sample_starship_001",
        sample="test_sample",
        contig_id="contig1",
        start=400,
        end=3000,
        strand=1,
        length=2600,
        captain=captain,
        cargo_genes=[
            CDSAnnotation(
                contig_id="contig1",
                locus_tag="CAP01",
                protein_id="P_CAP01",
                gene_name="cap",
                product="DUF3435 domain protein",
                start=500,
                end=1500,
                strand=1,
                protein_seq="M" * 200,
            ),
            cargo1,
        ],
        biosynthetic_genes=[cargo1],
        bgc_classes=["Terpene"],
    )

    out_dir = tmp_path / "starfish_out"
    results = export_starship_clusters([elem], genome_data, output_dir=out_dir)

    assert (out_dir / "starfish_elements.gff3").is_file()
    assert (out_dir / "starfish_elements.tsv").is_file()
    assert (out_dir / "starfish_summary.json").is_file()
    assert (out_dir / "starfish_elements.fna").is_file()
    assert (out_dir / "starfish_captains.faa").is_file()
    assert len(results["genbank_files"]) == 1

    gbk_path = results["genbank_files"][0]
    assert gbk_path.is_file()

    # Verify BiG-SCAPE compatibility of exported GenBank record
    loaded_gbk = SeqIO.read(gbk_path, "genbank")
    assert loaded_gbk.id == "test_sample_starship_001"

    types = [f.type for f in loaded_gbk.features]
    assert "cluster" in types
    assert "CDS" in types

    # Check qualifiers
    captain_cds = next(
        f
        for f in loaded_gbk.features
        if f.type == "CDS" and f.qualifiers.get("locus_tag") == ["CAP01"]
    )
    assert captain_cds.qualifiers.get("gene_kind") == ["biosynthetic"]
    assert "Starship Captain" in captain_cds.qualifiers.get("gene_functions", [""])[0]

    cargo_cds = next(
        f
        for f in loaded_gbk.features
        if f.type == "CDS" and f.qualifiers.get("locus_tag") == ["CARGO01"]
    )
    assert cargo_cds.qualifiers.get("gene_kind") == ["biosynthetic"]
    assert "Terpene" in cargo_cds.qualifiers.get("gene_functions", [""])[0]


def test_starfish_tool_registry() -> None:
    tool = registry.get("starfish")
    assert isinstance(tool, StarfishTool)
    assert tool.name == "starfish"
    assert tool.step == 1
    assert tool.step_name == "BGC Identification"
    assert tool.check_dependencies() is True


def test_check_tool_health_starfish() -> None:
    # Ready only with the upstream starfish toolkit (starfish + cnef) on PATH.
    with patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"):
        health = check_tool_health("starfish")
    assert health["name"] == "starfish"
    assert health["ready"] is True
    assert health["packages"]["pyhmmer"] is True
    assert health["packages"]["biopython"] is True
    assert health["assets"]["models_and_databases"] is True
    assert health["binaries"]["starfish"] is True
    assert health["binaries"]["cnef"] is True

    with patch("funsuite_bgc_np.setup_tools.shutil.which", return_value=None):
        health = check_tool_health("starfish")
    assert health["ready"] is False
    assert health["binaries"]["starfish"] is False


def test_cli_parser_starfish() -> None:
    parser = build_parser()

    args_starfish = parser.parse_args(
        [
            "starfish",
            "data/genomes/GCF_000002655.1",
            "--output-dir",
            "results/starfish",
            "--evalue",
            "1e-5",
            "--window-size",
            "120000",
            "--min-dr",
            "6",
            "--max-dr",
            "30",
        ]
    )
    assert args_starfish.command == "starfish"
    assert args_starfish.genome_folder == "data/genomes/GCF_000002655.1"
    assert args_starfish.evalue == 1e-5
    assert args_starfish.window_size == 120000
    assert args_starfish.min_dr == 6
    assert args_starfish.max_dr == 30

    args_bootstrap = parser.parse_args(
        [
            "bootstrap-starfish",
            "--assets-dir",
            "/tmp/starfish",
        ]
    )
    assert args_bootstrap.command == "bootstrap-starfish"
    assert args_bootstrap.assets_dir == "/tmp/starfish"

    args_mine = parser.parse_args(
        [
            "mine",
            "data/genomes/GCF_000002655.1",
            "--tools",
            "antismash,starfish",
            "--starfish-evalue",
            "1e-6",
            "--starfish-window-size",
            "80000",
        ]
    )
    assert args_mine.command == "mine"
    assert "starfish" in args_mine.tools
    assert args_mine.starfish_evalue == 1e-6
    assert args_mine.starfish_window_size == 80000


def test_run_starfish_on_real_genome(tmp_path: Path) -> None:
    genome_dir = Path("data/genomes/GCF_000002655.1")
    if not genome_dir.is_dir():
        pytest.skip("Test genome data not found")

    out_dir = tmp_path / "starfish_live"
    result_path = run_starfish(
        genome_dir,
        output_dir=out_dir,
        evalue=1e-4,
        cargo_window=50000,
    )

    assert result_path.is_dir()
    sample_res = result_path
    assert (sample_res / "starfish_elements.gff3").is_file()
    assert (sample_res / "starfish_elements.tsv").is_file()
    assert (sample_res / "starfish_summary.json").is_file()

    # Read summary TSV
    with open(sample_res / "starfish_elements.tsv", encoding="utf-8") as f:
        reader = list(csv.DictReader(f, delimiter="\t"))

    assert len(reader) > 0
    cap_fams = {r["captain_family"] for r in reader}
    # Aspergillus nidulans carries canonical Starship Captains
    assert any("Fam" in fam or "clade" in fam for fam in cap_fams)


def test_get_starfish_db_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # 1. Default packaged dir
    db_dir = get_starfish_db_dir()
    assert db_dir.is_dir()
    assert (db_dir / "YRsuperfams.p1-512.hmm").is_file()

    # 2. Managed assets fallback
    custom_assets = tmp_path / "custom_assets"
    managed_db = custom_assets / "db"
    managed_db.mkdir(parents=True)
    (managed_db / "YRsuperfams.p1-512.hmm").touch()
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(custom_assets))
    with patch("funsuite_bgc_np.starfish.get_packaged_starfish_dir", return_value=None):
        assert get_starfish_db_dir() == managed_db


def test_prepare_starfish(tmp_path: Path) -> None:
    # prepare_starfish performs pre-flight verification without download
    prepare_starfish()

    # with PipelineReporter
    reporter = PipelineReporter(tmp_path)
    prepare_starfish(reporter=reporter)


def test_detect_captains_and_accessories_direct() -> None:
    db_dir = get_starfish_db_dir()
    yr_hmm = db_dir / "YRsuperfams.p1-512.hmm"

    # Known canonical Hephaestus captain sequence
    hep_seq = (
        "MAPVSVPPAQVDEHQFWTDPILCEETRARLNHFRSLGWLPPNFKPRTLIGIAVVERYWRKYCIQSNQDYVDYLLLEDQAIYMNFFDWMFKTSRKKALQS"
        "YDEYWRRLCQYFELFARRSVNDDIHKQMRRFLNGVFPAERKISRRTKDKHTLDVDVFCVIYRHHWVHSRFFRHGSMIVQFATIQLWSAITGTRPGVLLPQ"
        "NTSLPGDSSLSKRKLNPTFQSDLPKHIPVTDLPDSVCYRDIELFYLRDPQSKRDVLCAVIEFRNLKGRPEGADGTKFFMHGDYQLAYCPITQIISFAFRD"
        "GAFVNTDLTPELIWRLRVPKRSSSLPLRWKPEILNTPLLRRFDRTTCGYELHPSLPMTYDSSRRALNELGRDARFENDIGHYNFRRWAANEVNRNFTSQE"
        "RQRVLGQSGDAVFERHYQSQFIGRDLQHVVLLRPPQEGLLRVAGSMLRKRDPLAPSELTDTLKRAICRHPEMLALKREKRELMAEMRSLAGTVKNAQKPF"
        "PHLYQRHKAVDKEMTKLRKALATDTRETARKDYFRNAPVLEVDRQIKQLLGEPDVESCDAGSSDDEDWELPTPKYVFLERARLVENFYGSEAENYDEDKL"
        "LARRIQVTKDMVALLRLCEPSRRGNRVDWKFDSESDEPSEQPQESSPPEEDSQRCPTDVCIICYGISRRSASNPPPHRFPANRPDSLRRHLIDSHLCYAH"
        "DGISCNWEACRNLPRFASITGFLAHANNEHKYDIKIKLCHLPRMPQFSPSDGPSRDASTESETRQGTETPASSLDFDMANIDPRLMEPGPITVMEPSTCP"
        "PSTEISASSAGYPVASTDSNSTEICTGRVTRGAAKAANLEPGPQLGSPSQHATRSSRKRGHPEEQPGGEQKGKGRPGRIKASTIKLTPRRSKRLRAR"
    )

    cds_cap = CDSAnnotation(
        contig_id="chr1",
        locus_tag="HEP_CAP_01",
        protein_id="P_HEP01",
        gene_name="hep1",
        product="Tyrosine recombinase captain",
        start=1000,
        end=3500,
        strand=1,
        protein_seq=hep_seq,
    )

    cds_dummy = CDSAnnotation(
        contig_id="chr1",
        locus_tag="DUMMY_01",
        protein_id="P_DUM01",
        gene_name="dum1",
        product="Hypothetical protein",
        start=4000,
        end=4500,
        strand=1,
        protein_seq="MKLLIIFFL",
    )

    captains = detect_starship_captains(
        [cds_cap, cds_dummy], yr_hmm_file=yr_hmm, evalue_threshold=1e-5
    )
    assert len(captains) == 1
    assert captains[0].locus_tag == "HEP_CAP_01"
    assert captains[0].family == "hephaestusFam"
    assert captains[0].evalue < 1e-10

    # Direct accessory gene screening
    accessories = detect_accessory_genes([cds_dummy], db_dir=db_dir)
    assert isinstance(accessories, dict)
    assert len(accessories) == 0  # dummy does not match accessories


def test_starship_element_compatibility_properties() -> None:
    from funsuite_bgc_np.starfish import StarshipRepeat

    cap = StarshipCaptain(
        "CAP_01", "c1", 100, 500, 1, "hephaestusFam", 1e-12, 150.0, "M" * 100
    )
    repeat = StarshipRepeat(
        dr_sequence="ACGTACGT",
        dr_length=8,
        upstream_coord=(50, 60),
        downstream_coord=(990, 1000),
    )
    cds_cargo = CDSAnnotation(
        contig_id="c1",
        locus_tag="CARGO_01",
        protein_id="P_CARGO",
        gene_name="car1",
        product="transferase",
        start=600,
        end=900,
        strand=1,
        protein_seq="M" * 50,
    )
    element = StarshipElement(
        element_id="el_001",
        sample="sample1",
        contig_id="c1",
        start=50,
        end=1000,
        strand=1,
        length=950,
        captain=cap,
        cargo_genes=[cds_cargo],
        flanking_repeat=repeat,
    )

    assert element.contig == "c1"
    assert element.captain_locus_tag == "CAP_01"
    assert element.cargo_cds == [cds_cargo]
    assert element.target_site_dr == "ACGTACGT"


def test_starfish_reuses_completed_output(tmp_path: Path) -> None:
    from funsuite_bgc_np.reporting import PipelineReporter
    from funsuite_bgc_np.starfish import is_starfish_complete

    out_dir = tmp_path / "results" / "sample" / "starfish"
    out_dir.mkdir(parents=True)
    (out_dir / "starfish_elements.tsv").write_text("sample\n", encoding="utf-8")
    (out_dir / "starfish_summary.json").write_text("{}", encoding="utf-8")

    assert is_starfish_complete(out_dir) is True

    reporter = PipelineReporter(tmp_path / "logs")
    log_file = reporter.start_tool(1, 1, 1, "Starfish (sample)")

    with patch("funsuite_bgc_np.starfish.predict_starships") as mock_pred:
        res = run_starfish(
            tmp_path / "sample",
            output_dir=out_dir,
            reporter=reporter,
            log_file=log_file,
        )
        assert res == out_dir
        mock_pred.assert_not_called()

    reporter.complete_tool(1, 1, 1, "Starfish (sample)")
    reporter.close()

    log_content = log_file.read_text(encoding="utf-8")
    assert "Reused completed Starfish output:" in log_content
