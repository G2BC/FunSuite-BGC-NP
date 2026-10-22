from __future__ import annotations

import csv
import io
import json
import os
import subprocess
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import CompoundLocation, FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

import funsuite_bgc_np.icsbgc as icsbgc_module
from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cassis import load_cassis_manifest
from funsuite_bgc_np.consolidation.models import METHOD_LABEL_PATTERN
from funsuite_bgc_np.consolidation.parsers.cassis import CassisAnnotationRow
from funsuite_bgc_np.consolidation.parsers.icsbgc import BOUNDARY_RULE, ICSBGCParser
from funsuite_bgc_np.icsbgc import (
    BOUNDARY_NOT_COMPUTED,
    CASSIS_WORK_DIR_NAME,
    DEFAULT_EVALUE_THRESHOLD,
    ICSBGC_CASSIS_PARAMETERS,
    ICSBGC_RUN_MANIFEST,
    PFAM_BIOSYNTHETIC_SHA256,
    PFAM_BIOSYNTHETIC_URL,
    SUMMARY_FIELDNAMES,
    CassisBoundaries,
    CassisBoundary,
    CDSAnnotation,
    GenomeData,
    ICSAnchorHit,
    FLANK_PFAM_EVALUE,
    FlankPfamHit,
    FlankPfamSearch,
    ICSBGCTool,
    PredictedCluster,
    anchor_method_label,
    antismash_pfam_hmm,
    cassis_boundary_from_predictions,
    cds_key,
    check_icsbgc_assets,
    delimit_anchors_with_cassis,
    export_cluster_artifacts,
    flank_biosynthetic_pfams,
    flank_flag_method_label,
    flank_pfam_problem,
    icsbgc_assets_dir,
    icsbgc_options_from_kwargs,
    icsbgc_run_options,
    install_pfam_biosynthetic,
    is_icsbgc_complete,
    load_icsbgc_manifest,
    load_biosynthetic_pfams,
    parse_genome_inputs,
    predict_ics_clusters,
    prepare_icsbgc,
    run_icsbgc,
    verify_icsbgc_dependencies,
)
from funsuite_bgc_np.reporting import PipelineReporter

CASSIS_FIXTURE = Path(__file__).parent / "fixtures" / "cassis"
GLIOTOXIN_PREDICTIONS = (
    CASSIS_FIXTURE / "AFUA_6G09660" / "CLUSTER" / "AFUA_6G09660_all_predictions.csv"
)
FAKE_MEME = {"meme": "/opt/funsuite-meme/bin/meme", "fimo": "/opt/funsuite-meme/bin/fimo"}
#: Header line of ``<anchor>_all_predictions.csv`` as cassis.pl writes it (line 1722).
PREDICTIONS_HEADER = (
    '"# motif"\t"motif score"\t"first promoter"\t"last promoter"\t"first gene"\t"last gene"\tlength\n'
)
UPSTREAM_CASSIS_FLAGS = [
    "--prediction",
    "--meme",
    "1.0e+005",
    "--fimo",
    "0.00006",
    "--frequency",
    "14",
    "--gap-length",
    "2",
]


# ------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------


def _ready_cassis_environment(tmp_path: Path) -> ExitStack:
    """Patch every pre-flight lookup of the CASSIS wrapper to a ready state (nothing on disk)."""
    clone = tmp_path / "third_party" / "cassis"
    clone.mkdir(parents=True, exist_ok=True)
    script = clone / "cassis.pl"
    script.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    (clone / "cassis_meme.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    stack = ExitStack()
    for name, value in (
        ("upstream_cassis_script", script),
        ("upstream_cassis_meme_script", clone / "cassis_meme.pl"),
        ("perl_executable", "/opt/funsuite-cassis/bin/perl"),
        ("check_cassis_perl_modules", []),
        ("find_meme_binaries", dict(FAKE_MEME)),
        ("meme_suite_versions", {"meme": "4.11.2", "fimo": "4.11.2"}),
        ("_tool_versions", {"cassis_commit": "aacb854", "perl": "v5.32.1", "meme": "4.11.2", "fimo": "4.11.2"}),
    ):
        stack.enter_context(patch(f"funsuite_bgc_np.cassis.{name}", return_value=value))
    stack.enter_context(patch("funsuite_bgc_np.icsbgc.check_icsbgc_assets", return_value=True))
    # The flanking genes' Pfam search (T309) reads the antiSMASH databases' pressed Pfam-A.hmm: a tiny one here.
    pfam = _pressed_pfam(tmp_path / "antismash_db" / "pfam" / "35.0", {"PF00501.30": "M" + "LARTKEQW" * 15})
    stack.enter_context(patch("funsuite_bgc_np.icsbgc.antismash_pfam_hmm", return_value=pfam))
    return stack


def _same_pfam(tmp_path: Path):
    """The Pfam-A.hmm :func:`_ready_cassis_environment` made, for a later run of the same test: the run options record
    its release (T309), so a reuse check outside that environment would otherwise see another option."""
    return patch(
        "funsuite_bgc_np.icsbgc.antismash_pfam_hmm",
        return_value=tmp_path / "antismash_db" / "pfam" / "35.0" / "Pfam-A.hmm",
    )


def _pressed_pfam(directory: Path, profiles: dict[str, str]) -> Path:
    """A pressed ``Pfam-A.hmm`` in ``directory`` with one profile per ``{accession: protein}``, each built by
    pyhmmer from that single protein (so the protein, and only a protein like it, hits it)."""
    import pyhmmer

    directory.mkdir(parents=True, exist_ok=True)
    alphabet = pyhmmer.easel.Alphabet.amino()
    builder = pyhmmer.plan7.Builder(alphabet)
    background = pyhmmer.plan7.Background(alphabet)
    hmms = []
    for index, (accession, protein) in enumerate(profiles.items()):
        seq = pyhmmer.easel.TextSequence(name=f"profile{index}".encode(), sequence=protein).digitize(alphabet)
        hmm, _, _ = builder.build(seq, background)
        bytes_names = isinstance(hmm.name, bytes)
        hmm.name = f"Fake{index}".encode() if bytes_names else f"Fake{index}"
        hmm.accession = accession.encode() if bytes_names else accession
        hmms.append(hmm)
    db = directory / "Pfam-A.hmm"
    with open(db, "wb") as handle:
        for hmm in hmms:
            hmm.write(handle)
    pyhmmer.hmmer.hmmpress(hmms, db)
    return db


def _fake_cassis_run(
    calls: list[dict],
    rows: dict[str, list[str]] | None = None,
    write_table: bool = True,
):
    """Stand in for ``run_process``: record the command and write what cassis.pl would write.

    ``rows`` maps an anchor to the prediction rows of its table (default: header only).
    """

    def fake_run(cmd, cwd=None, env=None, stdout=None, stderr=None, check=False, **kwargs):
        calls.append({"cmd": list(cmd), "cwd": Path(cwd), "env": dict(env or {})})
        anchor = cmd[cmd.index("--anchor") + 1]
        if stdout is not None:
            stdout.write(f"(0) SETTINGS ... anchor {anchor}\n")
        if write_table:
            cluster = Path(cwd) / anchor / "CLUSTER"
            cluster.mkdir(parents=True, exist_ok=True)
            (cluster / f"{anchor}_all_predictions.csv").write_text(
                PREDICTIONS_HEADER + "".join((rows or {}).get(anchor, [])), encoding="utf-8"
            )
        return subprocess.CompletedProcess(cmd, 0)

    return fake_run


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


def _make_five_gene_record(contig_id: str = "contig_1") -> SeqRecord:
    """Five + strand genes ``gene1``..``gene5`` (1 kb, 1 kb apart); ``gene3`` is the ICS anchor."""
    rec = SeqRecord(Seq("ATGCGT" * 2500), id=contig_id, name=contig_id, description="")
    rec.annotations["molecule_type"] = "DNA"
    for index in range(1, 6):
        tag = f"gene{index}"
        loc = FeatureLocation(index * 2000, index * 2000 + 1000, strand=1)
        rec.features.append(SeqFeature(loc, type="gene", qualifiers={"locus_tag": [tag]}))
        rec.features.append(
            SeqFeature(
                loc,
                type="CDS",
                qualifiers={
                    "locus_tag": [tag],
                    "protein_id": [f"prot_{tag}"],
                    "product": ["isocyanide synthase" if index == 3 else "hypothetical protein"],
                    "translation": ["M" * 100],
                },
            )
        )
    return rec


def _genome_dir(tmp_path: Path, record: SeqRecord, name: str = "genome") -> Path:
    genome_dir = tmp_path / name
    genome_dir.mkdir(parents=True, exist_ok=True)
    with open(genome_dir / f"{name}.gbk", "w", encoding="utf-8") as fh:
        SeqIO.write(record, fh, "genbank")
    return genome_dir


def _annotation_rows(gdata: GenomeData) -> dict[str, CassisAnnotationRow]:
    """The gene table cassis.pl would have read (1-based inclusive), from the CDS spans."""
    return {
        cds.locus_tag: CassisAnnotationRow(
            cds.locus_tag, cds.contig_id, cds.start + 1, cds.end, "+" if cds.strand == 1 else "-"
        )
        for cds in gdata.all_cds
    }


def _hit(gdata: GenomeData, tag: str, evalue: float = 1e-50) -> ICSAnchorHit:
    return ICSAnchorHit(
        cds=next(c for c in gdata.all_cds if c.locus_tag == tag), score=250.0, evalue=evalue
    )


def _boundary(
    anchor: str, first: str, last: str, motif: str = "+3_-1", score: float = 7.7e-3, total: int = 12
) -> CassisBoundary:
    return CassisBoundary(
        anchor=anchor,
        first_gene=first,
        last_gene=last,
        motif=motif,
        motif_score=score,
        predictions_total=total,
    )


def _summary_rows(res: Path, sample: str) -> list[dict[str, str]]:
    with open(res / f"{sample}_ics_summary.tsv", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


# ------------------------------------------------------------------------------
# Assets and pre-flight
# ------------------------------------------------------------------------------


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

    # Only HMM: the package ships no pfam_biosynthetic.txt to fall back on (T65)
    hmm_file = tmp_path / "PF05141.hmm"
    hmm_file.write_text("HMMER3/f [dummy]\n", encoding="utf-8")
    assert not check_icsbgc_assets()

    # Both HMM and pfam_biosynthetic
    biosyn_file = tmp_path / "pfam_biosynthetic.txt"
    biosyn_file.write_text("PF05141\n", encoding="utf-8")
    assert check_icsbgc_assets()


def test_package_ships_no_pfam_biosynthetic_list() -> None:
    # Fungal_ICSBGCs declares no licence: setup downloads the list at a pinned commit (T65).
    import funsuite_bgc_np

    assert not (Path(funsuite_bgc_np.__file__).parent / "data" / "pfam_biosynthetic.txt").exists()
    assert PFAM_BIOSYNTHETIC_URL == (
        "https://raw.githubusercontent.com/gnick18/Fungal_ICSBGCs/"
        "dd5d13e9b2d31533a92461d53ea9c19af73fdf27/BiosyntheticDomains_List/pfam_biosynthetic.txt"
    )
    assert len(PFAM_BIOSYNTHETIC_SHA256) == 64


class _Body(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def test_install_pfam_biosynthetic_checks_the_pinned_sha256(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib

    body = b"Accession\nPF00109\nPF05141\n"
    monkeypatch.setattr(icsbgc_module, "PFAM_BIOSYNTHETIC_SHA256", hashlib.sha256(body).hexdigest())
    target = tmp_path / "icsbgc" / "pfam_biosynthetic.txt"
    urls: list[str] = []

    def urlopen(request, timeout):
        urls.append(request.full_url)
        return _Body(body)

    with patch("funsuite_bgc_np.icsbgc.urllib.request.urlopen", side_effect=urlopen):
        assert install_pfam_biosynthetic(target) == "downloaded"
        assert target.read_bytes() == body
        assert install_pfam_biosynthetic(target) == "present"  # kept, not fetched again
        target.write_bytes(b"an edited copy\n")
        assert install_pfam_biosynthetic(target) == "downloaded"  # replaced
    assert urls == [PFAM_BIOSYNTHETIC_URL] * 2
    assert target.read_bytes() == body
    assert not list(target.parent.glob("*.part"))

    # Another file at the pinned URL: deleted, nothing installed, the error names the pin.
    target.unlink()
    with (
        patch("funsuite_bgc_np.icsbgc.urllib.request.urlopen", return_value=_Body(b"moved on\n")),
        pytest.raises(RuntimeError, match="not the pinned"),
    ):
        install_pfam_biosynthetic(target)
    assert not target.exists() and not list(target.parent.glob("*.part"))

    # A network failure names the manual route.
    with (
        patch("funsuite_bgc_np.icsbgc.urllib.request.urlopen", side_effect=OSError("offline")),
        pytest.raises(RuntimeError, match="by hand"),
    ):
        install_pfam_biosynthetic(target)
    assert not target.exists()


def test_verify_icsbgc_dependencies_reports_missing_including_the_cassis_stack() -> None:
    meme_problem = "Required binary 'meme' (MEME Suite 4.11.2) not found on PATH"
    with (
        patch("importlib.util.find_spec", return_value=None),
        patch("funsuite_bgc_np.icsbgc.check_icsbgc_assets", return_value=False),
        patch(
            "funsuite_bgc_np.icsbgc.verify_cassis_dependencies", return_value=[meme_problem]
        ) as cassis_check,
    ):
        missing = verify_icsbgc_dependencies()
        assert any("pyhmmer" in m for m in missing)
        assert any("biopython" in m for m in missing)
        assert any("pandas" in m for m in missing)
        assert any("PF05141.hmm" in m for m in missing)
        # cassis.pl delimits the loci (T36): its stack is part of the gate ...
        assert f"CASSIS boundary calling: {meme_problem}" in missing
        cassis_check.assert_called_once_with(None)

        # ... except with --skip-cassis, and the MEME location is forwarded.
        assert not any("CASSIS" in m for m in verify_icsbgc_dependencies(skip_cassis=True))
        verify_icsbgc_dependencies(meme_dir="/opt/funsuite-meme/bin")
        cassis_check.assert_called_with("/opt/funsuite-meme/bin")


def test_prepare_icsbgc_strict_rule() -> None:
    with (
        patch(
            "funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies",
            return_value=["CASSIS boundary calling: Required binary 'meme' not found"],
        ),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation and NOT during initialization",
        ) as excinfo,
    ):
        prepare_icsbgc()
    assert "--skip-cassis" in str(excinfo.value)

    with (
        patch(
            "funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies",
            return_value=["Missing PF05141.hmm"],
        ),
        pytest.raises(RuntimeError, match="Missing PF05141.hmm") as excinfo,
    ):
        prepare_icsbgc(skip_cassis=True)
    assert "--skip-cassis" not in str(excinfo.value)


def test_prepare_icsbgc_succeeds_when_ready(tmp_path: Path) -> None:
    with patch("funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies", return_value=[]):
        prepare_icsbgc()  # Should not raise
        prepare_icsbgc(skip_cassis=True)

    reporter = PipelineReporter(tmp_path / "logs")
    with (
        patch("funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies", return_value=[]),
        patch("funsuite_bgc_np.icsbgc.find_meme_binaries", return_value=dict(FAKE_MEME)),
        patch(
            "funsuite_bgc_np.icsbgc.upstream_cassis_script",
            return_value=Path("/repo/third_party/cassis/cassis.pl"),
        ),
        patch("funsuite_bgc_np.icsbgc.perl_executable", return_value="/opt/funsuite-cassis/bin/perl"),
    ):
        prepare_icsbgc(reporter=reporter)
        prepare_icsbgc(reporter=reporter, skip_cassis=True)
    reporter.close()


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


# ------------------------------------------------------------------------------
# Inputs
# ------------------------------------------------------------------------------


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
    assert [cds.strand for cds in gdata.all_cds] == [1, 1, -1]
    assert gdata.notes == []  # every CDS had a strand: nothing was left out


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
    assert [cds.strand for cds in gdata.all_cds] == [1, -1]
    assert gdata.notes == []


# ------------------------------------------------------------------------------
# Strand policy (T183): a CDS with no single strand is skipped and counted, never read as forward
# ------------------------------------------------------------------------------


def _record_with_a_mixed_strand_cds() -> SeqRecord:
    """The five-gene record plus ``mixed1``: a CDS whose parts lie on both strands (declared translation).

    Biopython gives ``join(complement(11500..11800),12000..12300)`` no strand (``None``), and
    ``SeqFeature.extract`` and a GenBank writer both read such a location as forward.
    """
    rec = _make_five_gene_record()
    loc = CompoundLocation([FeatureLocation(11500, 11800, strand=-1), FeatureLocation(12000, 12300, strand=1)])
    assert loc.strand is None
    rec.features.append(
        SeqFeature(
            loc,
            type="CDS",
            qualifiers={
                "locus_tag": ["mixed1"],
                "protein_id": ["prot_mixed1"],
                "product": ["trans-spliced protein"],
                "translation": ["M" * 100],
            },
        )
    )
    return rec


def test_parse_genome_inputs_genbank_skips_a_cds_with_no_single_strand(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _record_with_a_mixed_strand_cds()))
    # The base code gave `mixed1` strand 1 (`int(strand) if strand else 1`) and kept it in `all_cds`.
    assert [cds.locus_tag for cds in gdata.all_cds] == [f"gene{i}" for i in range(1, 6)]
    assert {cds.strand for cds in gdata.all_cds} == {1}
    assert "mixed1" not in {c.locus_tag for cds_list in gdata.cds_by_contig.values() for c in cds_list}
    assert gdata.notes == [
        "1 CDS feature(s) with no single strand (a location whose parts lie on both strands, or on none) "
        "were skipped: they are not scanned for PF05141 and not placed in a locus, because their "
        "orientation would have to be invented (read as forward)"
    ]


def test_parse_genome_inputs_gff3_skips_a_cds_whose_strand_is_not_plus_or_minus(tmp_path: Path) -> None:
    genome_dir = tmp_path / "gff_strands"
    genome_dir.mkdir()
    (genome_dir / "genome.fna").write_text(">contig_1\n" + "ATGCGT" * 1000 + "\n", encoding="utf-8")
    (genome_dir / "genome.gff3").write_text(
        "##gff-version 3\n"
        "contig_1\tNCBI\tCDS\t100\t1000\t.\t+\t0\tID=cds_plus;locus_tag=plus\n"
        "contig_1\tNCBI\tCDS\t1200\t2500\t.\t-\t0\tID=cds_minus;locus_tag=minus\n"
        "contig_1\tNCBI\tCDS\t2600\t3500\t.\t.\t0\tID=cds_dot;locus_tag=dot\n"
        "contig_1\tNCBI\tCDS\t3600\t4500\t.\t?\t0\tID=cds_qmark;locus_tag=qmark\n"
        "other_contig\tNCBI\tCDS\t10\t90\t.\t.\t0\tID=cds_elsewhere;locus_tag=elsewhere\n"
        "contig_1\tNCBI\tgene\t2600\t3500\t.\t.\t.\tID=gene_dot\n",
        encoding="utf-8",
    )
    gdata = parse_genome_inputs(genome_dir)
    # The base code read the `.` and the `?` as forward: four CDS, strands 1, -1, 1, 1.
    assert [(cds.locus_tag, cds.strand) for cds in gdata.all_cds] == [("plus", 1), ("minus", -1)]
    # Only the two CDS lines of a contig of the FASTA count: a CDS elsewhere and a gene line are not skipped CDS.
    assert gdata.notes == [
        "2 CDS feature(s) with no single strand (a GFF3 strand column that is not '+' or '-') were "
        "skipped: they are not scanned for PF05141 and not placed in a locus, because their "
        "orientation would have to be invented (read as forward)"
    ]


def test_export_cluster_artifacts_writes_a_dot_for_a_strand_that_is_not_plus_or_minus(tmp_path: Path) -> None:
    """The locus GFF3 wrote `-` for any strand but 1 (and the GenBank a location without `complement`)."""
    rec = _make_five_gene_record()
    gdata = parse_genome_inputs(_genome_dir(tmp_path, rec))
    gdata.cds_by_contig["contig_1"][1].strand = -1
    gdata.cds_by_contig["contig_1"][3].strand = 0  # a producer that kept a strand it did not read
    anchor = _hit(gdata, "gene3")
    locus = PredictedCluster(
        cluster_id="ics_cluster_01",
        anchor=anchor,
        contig_id="contig_1",
        cluster_start=gdata.all_cds[0].start,
        cluster_end=gdata.all_cds[-1].end,
        start_gene="gene1",
        end_gene="gene5",
        method=anchor_method_label(),
        boundary_method=BOUNDARY_NOT_COMPUTED,
        genes=list(gdata.all_cds),
    )
    out = tmp_path / "out"
    export_cluster_artifacts([locus], gdata, out)
    columns = {}
    for line in (out / "genome_ics_cluster_01.gff").read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        columns.setdefault(fields[8].split("locus_tag=")[1].split(";")[0], set()).add(fields[6])
    assert columns == {"gene1": {"+"}, "gene2": {"-"}, "gene3": {"+"}, "gene4": {"."}, "gene5": {"+"}}


def _run_skip_cassis(tmp_path: Path, record: SeqRecord, log_dir: Path) -> tuple[Path, list[str]]:
    genome_dir = _genome_dir(tmp_path, record, "strands")
    seen: list[str] = []

    def fake_scan(genome_data: GenomeData, hmm_path: Path, evalue_threshold: float) -> list:
        seen.extend(c.locus_tag for c in genome_data.all_cds)
        return [_hit(genome_data, "gene3")]

    reporter = PipelineReporter(log_dir)
    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc"),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=fake_scan),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", skip_cassis=True, reporter=reporter)
    reporter.close()
    return res, seen


def test_run_icsbgc_records_what_it_skipped_in_its_log_manifest_and_consolidation_notes(tmp_path: Path) -> None:
    res, scanned = _run_skip_cassis(tmp_path, _record_with_a_mixed_strand_cds(), tmp_path / "logs")
    assert scanned == [f"gene{i}" for i in range(1, 6)]  # `mixed1` never reaches the PF05141 scan
    sentence = load_icsbgc_manifest(res)["notes"][0]
    assert sentence.startswith("1 CDS feature(s) with no single strand")
    assert load_icsbgc_manifest(res)["notes"] == [sentence]
    log = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "logs").rglob("*.log"))
    assert f"Note: {sentence}" in log
    # The locus slice holds no CDS it could only have written forward.
    rows = _summary_rows(res, "strands")
    assert rows[0]["gene_locus_tags"] == "gene3"
    # The consolidation says it in the run record of the tool.
    parser = ICSBGCParser()
    assert len(parser.parse(res, "strands")) == 1
    assert parser.run_notes() == [sentence]


def test_run_icsbgc_of_an_input_with_a_strand_on_every_cds_has_no_notes(tmp_path: Path) -> None:
    res, scanned = _run_skip_cassis(tmp_path, _make_five_gene_record(), tmp_path / "logs")
    assert scanned == [f"gene{i}" for i in range(1, 6)]
    assert load_icsbgc_manifest(res)["notes"] == []
    parser = ICSBGCParser()
    parser.parse(res, "strands")
    assert parser.run_notes() == []
    log = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "logs").rglob("*.log"))
    assert "Note: " not in log


def test_run_icsbgc_with_no_anchor_still_writes_the_notes(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _record_with_a_mixed_strand_cds(), "strands")
    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc"),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", return_value=[]),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", skip_cassis=True)
    assert load_icsbgc_manifest(res)["notes"][0].startswith("1 CDS feature(s) with no single strand")
    assert load_icsbgc_manifest(res)["loci"] == 0


def test_consolidation_parser_reads_the_manifest_notes_only_when_it_has_them(tmp_path: Path) -> None:
    summary = json.dumps(
        [{"cluster_id": "ics_cluster_01", "contig": "c", "start": 1, "end": 9, "anchor_locus_tag": "g1",
          "anchor_method": "upstream:pyhmmer-PF05141@0.0.0", "boundary_method": "not_computed"}]
    )
    tool_dir = tmp_path / "icsbgc"
    tool_dir.mkdir()
    (tool_dir / "s_ics_summary.json").write_text(summary, encoding="utf-8")
    parser = ICSBGCParser()

    # No manifest (an output written before T71) and a manifest without `notes` (before T183): nothing to say.
    assert len(parser.parse(tool_dir, "s")) == 1 and parser.run_notes() == []
    (tool_dir / ICSBGC_RUN_MANIFEST).write_text(json.dumps({"tool": "icsbgc", "loci": 1}), encoding="utf-8")
    assert len(parser.parse(tool_dir, "s")) == 1 and parser.run_notes() == []

    # `notes`: its sentences come first, before the summary's own problems.
    (tool_dir / ICSBGC_RUN_MANIFEST).write_text(json.dumps({"notes": ["2 CDS feature(s) skipped", ""]}), encoding="utf-8")
    (tool_dir / "s_ics_summary.json").write_text("[]", encoding="utf-8")
    parser.parse(tool_dir, "s")
    assert parser.run_notes()[0] == "2 CDS feature(s) skipped"
    assert "holds no locus" in parser.run_notes()[1] and len(parser.run_notes()) == 2

    # A manifest that cannot be read: its notes are unknown, and that is said.
    (tool_dir / ICSBGC_RUN_MANIFEST).write_text('{"notes": ["cut', encoding="utf-8")
    parser.parse(tool_dir, "s")
    assert parser.run_notes()[0].startswith(f"{ICSBGC_RUN_MANIFEST} cannot be read")
    assert "what the run left out of its input is unknown" in parser.run_notes()[0]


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


# ------------------------------------------------------------------------------
# Upstream's border rule and the loci built from it
# ------------------------------------------------------------------------------


def test_cassis_boundary_from_predictions_follows_upstream_first_row_rule(tmp_path: Path) -> None:
    """CassisToClusters.py takes the first row ("the best hit") and splits ``A+B`` names.

    On the real gliotoxin run the first row is motif ``+10_-1`` with ``first gene``
    ``AFUA_6G09640+AFUA_6G09650``: upstream keeps ``AFUA_6G09640``. (cassis.pl's own results
    step reports ``AFUA_6G09630``, the most abundant border; Fungal_ICSBGCs does not use it.)
    """
    assert cassis_boundary_from_predictions(GLIOTOXIN_PREDICTIONS) == CassisBoundary(
        anchor="AFUA_6G09660",
        first_gene="AFUA_6G09640",
        last_gene="AFUA_6G09785",
        motif="+10_-1",
        motif_score=7.7e-4,
        predictions_total=79,
    )

    empty = tmp_path / "X_all_predictions.csv"
    empty.write_text(PREDICTIONS_HEADER, encoding="utf-8")
    assert cassis_boundary_from_predictions(empty) is None

    unknown = tmp_path / "Y_all_predictions.csv"
    unknown.write_text("motif\tscore\n+1_-1\t0.1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unrecognised CASSIS header"):
        cassis_boundary_from_predictions(unknown)


def test_predict_ics_clusters_applies_upstream_borders(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _make_five_gene_record()))
    cassis = CassisBoundaries(
        work_dir=tmp_path,
        method="upstream:cassis@aacb854",
        annotation=_annotation_rows(gdata),
        boundaries={"gene3": _boundary("gene3", "gene2", "gene4")},
        notes={},
    )

    clusters = predict_ics_clusters(gdata, [_hit(gdata, "gene3")], cassis=cassis)

    assert len(clusters) == 1
    locus = clusters[0]
    assert locus.cluster_id == "ics_cluster_01"
    # gene2 starts at 4000 (0-based) and gene4 ends at 9000: the locus is exactly that span.
    assert (locus.cluster_start, locus.cluster_end) == (4000, 9000)
    assert [c.locus_tag for c in locus.genes] == ["gene2", "gene3", "gene4"]
    assert (locus.start_gene, locus.end_gene) == ("gene2", "gene4")
    assert locus.boundary_method == "upstream:cassis@aacb854"
    assert (locus.boundary_motif, locus.boundary_motif_score, locus.cassis_predictions) == (
        "+3_-1",
        7.7e-3,
        12,
    )
    assert locus.boundary_note is None
    assert locus.co_anchors == [] and locus.anchor_locus_tags == ["gene3"]
    assert locus.method == anchor_method_label()


def test_predict_ics_clusters_keeps_anchor_only_loci_with_the_reason(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _make_five_gene_record()))
    annotation = _annotation_rows(gdata)
    annotation["other"] = CassisAnnotationRow("other", "contig_2", 1, 500, "+")
    cassis = CassisBoundaries(
        work_dir=tmp_path,
        method="upstream:cassis@aacb854",
        annotation=annotation,
        boundaries={"gene3": _boundary("gene3", "gene2", "other")},  # borders on two contigs
        notes={"gene1": "cassis.pl wrote no prediction table for gene1 (no motif or promoter set; see boundaries/gene1/cassis.log)"},
    )

    clusters = predict_ics_clusters(
        gdata, [_hit(gdata, "gene3"), _hit(gdata, "gene1", 1e-20), _hit(gdata, "gene5", 1e-9)], cassis=cassis
    )

    assert [c.cluster_id for c in clusters] == ["ics_cluster_01", "ics_cluster_02", "ics_cluster_03"]
    cross, no_table, no_result = clusters
    for locus in clusters:
        assert locus.boundary_method == BOUNDARY_NOT_COMPUTED
        assert locus.genes == [locus.anchor.cds]
        assert locus.start_gene == locus.end_gene == locus.anchor.cds.locus_tag
        assert (locus.cluster_start, locus.cluster_end) == (locus.anchor.cds.start, locus.anchor.cds.end)
    assert "lie on different contigs" in cross.boundary_note and "ContigsDontMatch" in cross.boundary_note
    assert cross.cassis_predictions == 12 and cross.boundary_motif is None
    assert no_table.boundary_note.startswith("cassis.pl wrote no prediction table for gene1")
    assert no_result.boundary_note == "no CASSIS result for gene5"


def test_predict_ics_clusters_merges_anchors_with_identical_borders(tmp_path: Path) -> None:
    """Upstream's ``matchingAnchors``: one cluster when two anchors get the same borders."""
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _make_five_gene_record()))
    cassis = CassisBoundaries(
        work_dir=tmp_path,
        method="upstream:cassis@aacb854",
        annotation=_annotation_rows(gdata),
        boundaries={
            "gene3": _boundary("gene3", "gene2", "gene4"),
            "gene4": _boundary("gene4", "gene2", "gene4", motif="+2_-2", score=0.5, total=3),
            "gene1": _boundary("gene1", "gene1", "gene2"),
        },
        notes={},
    )
    hits = [_hit(gdata, "gene3"), _hit(gdata, "gene4", 1e-20), _hit(gdata, "gene1", 1e-9)]

    clusters = predict_ics_clusters(gdata, hits, cassis=cassis)

    assert [c.cluster_id for c in clusters] == ["ics_cluster_01", "ics_cluster_02"]
    merged, other = clusters
    assert merged.anchor_locus_tags == ["gene3", "gene4"]
    assert merged.co_anchors == [hits[1]]
    assert (merged.boundary_motif, merged.cassis_predictions) == ("+3_-1", 12)  # the first anchor's
    assert other.anchor_locus_tags == ["gene1"]
    assert [c.locus_tag for c in other.genes] == ["gene1", "gene2"]


def test_predict_ics_clusters_rejects_borders_absent_from_the_annotation(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _make_five_gene_record()))
    cassis = CassisBoundaries(
        work_dir=tmp_path,
        method="upstream:cassis@aacb854",
        annotation=_annotation_rows(gdata),
        boundaries={"gene3": _boundary("gene3", "ghost", "gene4")},
        notes={},
    )
    with pytest.raises(ValueError, match="absent from .*annotation.tsv: ghost"):
        predict_ics_clusters(gdata, [_hit(gdata, "gene3")], cassis=cassis)


def test_predict_ics_clusters_without_cassis_emits_anchor_only_loci(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _make_dummy_genbank_record()))
    anchor = gdata.all_cds[1]
    assert anchor.locus_tag == "gene2"

    # A duplicate hit on the same locus tag collapses into one locus.
    hits = [
        ICSAnchorHit(cds=anchor, score=250.0, evalue=1e-50),
        ICSAnchorHit(cds=anchor, score=250.0, evalue=1e-50),
    ]
    clusters = predict_ics_clusters(gdata, hits, boundary_note="CASSIS boundary calling skipped (--skip-cassis)")

    assert len(clusters) == 1
    locus = clusters[0]
    assert locus.cluster_id == "ics_cluster_01"
    # The locus is the anchor CDS alone: no flanking gene, no invented boundary.
    assert (locus.cluster_start, locus.cluster_end) == (anchor.start, anchor.end) == (3000, 5000)
    assert locus.start_gene == locus.end_gene == "gene2"
    assert locus.genes == [anchor]
    assert locus.method == anchor_method_label()
    assert locus.boundary_method == BOUNDARY_NOT_COMPUTED == "not_computed"
    assert locus.boundary_note == "CASSIS boundary calling skipped (--skip-cassis)"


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


def test_cassis_work_dir_is_never_mistaken_for_a_cassis_tool_run() -> None:
    """consolidation/etl.py matches tool directories by name (``"cassis" in name``) one level
    below results/<sample>/<tool>/: the cassis.pl working directory of icsbgc must not match,
    or its clusters would be ingested a second time as a standalone CASSIS run."""
    assert CASSIS_WORK_DIR_NAME == "boundaries"
    assert "cassis" not in CASSIS_WORK_DIR_NAME and CASSIS_WORK_DIR_NAME not in "cassis"
    assert ICSBGC_CASSIS_PARAMETERS == {
        "gap_length": 2,
        "frequency": 14,
        "meme_evalue": 1.0e5,
        "fimo_pvalue": 0.00006,
    }


# ------------------------------------------------------------------------------
# The wrapper call (cassis.pl faked) and the notes it produces
# ------------------------------------------------------------------------------


def test_delimit_anchors_with_cassis_runs_the_wrapper_with_upstream_cut_offs(tmp_path: Path) -> None:
    rec = _make_dummy_genbank_record()
    # A CDS without a gene feature: cassis.pl's annotation (gene features) never lists it.
    rec.features.append(
        SeqFeature(
            FeatureLocation(9000, 9600, strand=1),
            type="CDS",
            qualifiers={"locus_tag": ["orphan"], "translation": ["M" * 50]},
        )
    )
    genome_dir = _genome_dir(tmp_path, rec)
    calls: list[dict] = []
    rows = {"gene2": ["+3_-0\t1.2e-002\t1\t3\tgene1\tgene3\t3\n"]}
    work_dir = tmp_path / "out" / CASSIS_WORK_DIR_NAME

    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, rows)),
    ):
        result = delimit_anchors_with_cassis(
            genome_dir.resolve(),
            ["gene2", "orphan"],
            work_dir,
            "genome",
            cpus=2,
            meme_dir="/opt/funsuite-meme/bin",
        )

    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["gene2"]
    cmd = calls[0]["cmd"]
    assert cmd[:2] == ["/opt/funsuite-cassis/bin/perl", str(tmp_path / "third_party" / "cassis" / "cassis.pl")]
    assert cmd[cmd.index("--dir") :] == [
        "--dir",
        ".",
        "--anchor",
        "gene2",
        "--cluster",
        "gene2",
        *UPSTREAM_CASSIS_FLAGS,
        "--num-cpus",
        "2",
        "--verbose",
    ]
    assert calls[0]["cwd"] == work_dir.resolve()
    assert calls[0]["env"]["PATH"].split(os.pathsep)[0] == "/opt/funsuite-meme/bin"

    assert result.work_dir == work_dir
    assert result.method == "upstream:cassis@aacb854"
    assert result.boundaries == {"gene2": _boundary("gene2", "gene1", "gene3", "+3_-0", 0.012, 1)}
    assert set(result.notes) == {"orphan"}
    assert "not a gene ID of the cassis.pl annotation" in result.notes["orphan"]
    assert set(result.annotation) == {"gene1", "gene2", "gene3"}
    assert result.annotation["gene1"] == CassisAnnotationRow("gene1", "contig_1", 1001, 2000, "+")

    manifest = json.loads((work_dir / "genome_cassis_runs.json").read_text(encoding="utf-8"))
    assert manifest["sample"] == "genome"
    assert manifest["parameters"] == {
        "gap_length": 2,
        "frequency": 14,
        "meme_evalue": "1.0e+005",
        "fimo_pvalue": "0.00006",
        "num_cpus": 2,
    }
    assert manifest["runs"][0]["predictions_csv"] == "gene2/CLUSTER/gene2_all_predictions.csv"


def test_delimit_anchors_with_cassis_notes_anchors_without_a_prediction(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _make_dummy_genbank_record())
    calls: list[dict] = []
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)),
    ):
        header_only = delimit_anchors_with_cassis(
            genome_dir.resolve(), ["gene2"], tmp_path / "a" / CASSIS_WORK_DIR_NAME, "genome"
        )
    with (
        _ready_cassis_environment(tmp_path),
        patch(
            "funsuite_bgc_np.cassis.run_process",
            side_effect=_fake_cassis_run(calls, write_table=False),
        ),
    ):
        no_table = delimit_anchors_with_cassis(
            genome_dir.resolve(), ["gene2"], tmp_path / "b" / CASSIS_WORK_DIR_NAME, "genome"
        )

    assert header_only.boundaries == {} and no_table.boundaries == {}
    assert header_only.notes == {
        "gene2": "cassis.pl reported no cluster prediction for gene2 (gene2_all_predictions.csv has no rows)"
    }
    assert no_table.notes["gene2"].startswith("cassis.pl wrote no prediction table for gene2")
    assert f"{CASSIS_WORK_DIR_NAME}/gene2/cassis.log" in no_table.notes["gene2"]
    assert header_only.method == no_table.method == "upstream:cassis@aacb854"

    # No anchor of the annotation at all: cassis.pl is not started.
    with _ready_cassis_environment(tmp_path), patch("funsuite_bgc_np.cassis.run_process") as run:
        nothing = delimit_anchors_with_cassis(
            genome_dir.resolve(), ["orphan"], tmp_path / "c" / CASSIS_WORK_DIR_NAME, "genome"
        )
    run.assert_not_called()
    assert nothing.method == BOUNDARY_NOT_COMPUTED and set(nothing.notes) == {"orphan"}


# ------------------------------------------------------------------------------
# Exports
# ------------------------------------------------------------------------------


#: Three unrelated proteins: one the listed profile is built from, one an unlisted profile is built from, one neither.
_LISTED_PROTEIN = "M" + "LARTKEQW" * 15
_UNLISTED_PROTEIN = "M" + "GHSDYVNP" * 15
_PLAIN_PROTEIN = "M" + "CFIEGAWD" * 15


def _flank_genome() -> tuple[GenomeData, PredictedCluster]:
    """One locus: the anchor ``ics``, flanking genes ``listed`` / ``unlisted`` / ``plain`` / ``noted``, plus ``far``
    outside it. ``noted`` carries ``PFAM:PF00501`` in its input ``/db_xref`` (as a funannotate GenBank does) but a
    protein no listed profile hits; ``far`` has the listed protein but lies outside the locus."""
    genes = [
        ("listed", _LISTED_PROTEIN, None),
        ("ics", "M" + "WYRKDE" * 20, None),
        ("unlisted", _UNLISTED_PROTEIN, None),
        ("plain", _PLAIN_PROTEIN, None),
        ("noted", _PLAIN_PROTEIN[::-1], SeqFeature(qualifiers={"db_xref": ["PFAM:PF00501.30"], "inference": ["protein motif:PFAM:PF00501"]})),
        ("far", _LISTED_PROTEIN, None),
    ]
    cds = [
        CDSAnnotation("contig_1", tag, f"prot_{tag}", tag, "hypothetical protein", i * 1000, i * 1000 + 600, 1, protein,
                      SeqFeature() if feature is None else feature)
        for i, (tag, protein, feature) in enumerate(genes)
    ]
    gdata = GenomeData("genome", {"contig_1": _make_dummy_genbank_record()}, {"contig_1": cds}, list(cds))
    anchor = ICSAnchorHit(cds=cds[1], score=300.0, evalue=1e-90)
    locus = PredictedCluster(
        cluster_id="ics_cluster_01", anchor=anchor, contig_id="contig_1", cluster_start=0, cluster_end=4600,
        start_gene="listed", end_gene="noted", method=anchor_method_label(), boundary_method="upstream:cassis@aacb854",
        genes=cds[:5],
    )
    return gdata, locus


def test_flank_flags_come_from_upstreams_own_pfam_search_never_from_the_input(tmp_path: Path) -> None:
    """T309, decision 34: upstream flags a flanking gene from its own `hmmsearch -E 1e-4` of Pfam-A
    (ReproducipleScripts.md step 2, AddBiosyntheticFlags.py). A Pfam token in the input's qualifiers flags nothing;
    a gene whose protein hits a profile of pfam_biosynthetic.txt is flagged; one that hits an unlisted profile is not."""
    pfam = _pressed_pfam(tmp_path / "pfam" / "35.0", {"PF00501.30": _LISTED_PROTEIN, "PF99999.1": _UNLISTED_PROTEIN})
    gdata, locus = _flank_genome()

    search = flank_biosynthetic_pfams([locus], gdata, {"PF00501", "PF05141"}, pfam, cpus=1)

    by_tag = {key[-1]: hits for key, hits in search.hits.items()}
    assert sorted(by_tag) == ["listed"]  # not `unlisted` (PF99999 is not listed), not `noted`, not the anchor
    (hit,) = by_tag["listed"]
    assert (hit.accession, hit.pfam_accession) == ("PF00501", "PF00501.30")
    assert search.searched == 4 and search.z == 6  # the four flanking genes; Z = every protein of the genome

    # The E-value is the one a search of the whole proteome gives (upstream searches every protein).
    import pyhmmer

    alphabet = pyhmmer.easel.Alphabet.amino()
    proteome = pyhmmer.easel.DigitalSequenceBlock(
        alphabet,
        [pyhmmer.easel.TextSequence(name=c.locus_tag.encode(), sequence=c.protein_seq).digitize(alphabet) for c in gdata.all_cds],
    )
    with pyhmmer.plan7.HMMPressedFile(pfam) as profiles:
        whole = {
            (hits.query.accession, h.name): h.evalue
            for hits in pyhmmer.hmmsearch(list(profiles), proteome, E=FLANK_PFAM_EVALUE)
            for h in hits
            if h.reported
        }
    names = {(str(a), n.decode() if isinstance(n, bytes) else n): e for (a, n), e in whole.items()}
    assert names[("PF00501.30", "listed")] == hit.evalue
    assert search.manifest() == {
        "method": flank_flag_method_label(),
        "rule": "AddBiosyntheticFlags.py: a Pfam hit listed in pfam_biosynthetic.txt",
        "pfam_hmm": str(pfam),
        "pfam_release": "35.0",
        "evalue": FLANK_PFAM_EVALUE,
        "z": 6,
        "genes_searched": 4,
        "genes_flagged": 1,
    }
    assert METHOD_LABEL_PATTERN.match(search.manifest()["method"])


def test_antismash_pfam_hmm_is_the_newest_pressed_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUNSUITE_ANTISMASH_DIR", str(tmp_path / "db"))
    assert antismash_pfam_hmm() is None
    assert "funsuite setup --tools antismash" in (flank_pfam_problem() or "")
    old = _pressed_pfam(tmp_path / "db" / "pfam" / "34.0", {"PF00501.30": _LISTED_PROTEIN})
    unpressed = tmp_path / "db" / "pfam" / "36.0"
    unpressed.mkdir()
    (unpressed / "Pfam-A.hmm").write_text("HMMER3/f\n", encoding="utf-8")
    assert antismash_pfam_hmm() == old  # 36.0 has no press files
    assert flank_pfam_problem() is None
    newest = _pressed_pfam(tmp_path / "db" / "pfam" / "35.0", {"PF00501.30": _LISTED_PROTEIN})
    assert antismash_pfam_hmm() == newest


def test_verify_requires_the_antismash_pfam_only_when_loci_have_flanking_genes() -> None:
    with (
        patch("funsuite_bgc_np.icsbgc.check_icsbgc_assets", return_value=True),
        patch("funsuite_bgc_np.icsbgc.verify_cassis_dependencies", return_value=[]),
        patch("funsuite_bgc_np.icsbgc.antismash_pfam_hmm", return_value=None),
    ):
        assert [m for m in verify_icsbgc_dependencies() if "Flanking-gene flags" in m]
        assert verify_icsbgc_dependencies(skip_cassis=True) == []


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
    co_anchor = ICSAnchorHit(cds=gdata.all_cds[2], score=120.0, evalue=1e-30)
    cluster = PredictedCluster(
        cluster_id="ics_cluster_1",
        anchor=anchor,
        contig_id="contig_1",
        cluster_start=500,
        cluster_end=8000,
        start_gene="gene1",
        end_gene="gene3",
        method=anchor_method_label(),
        boundary_method="upstream:cassis@aacb854",
        genes=gdata.all_cds,
        boundary_motif="+4_-0",
        boundary_motif_score=0.085,
        cassis_predictions=79,
        co_anchors=[co_anchor],
    )

    out_dir = tmp_path / "artifacts_out"
    out_dir.mkdir()

    flank = FlankPfamSearch(
        pfam_hmm=Path("pfam/35.0/Pfam-A.hmm"),
        z=3,
        searched=1,
        hits={cds_key(gdata.all_cds[0]): [FlankPfamHit("PF00501", "PF00501.30", 2.1e-50, 171.3)]},
    )
    exported = export_cluster_artifacts(
        clusters=[cluster],
        genome_data=gdata,
        output_dir=out_dir,
        flank_pfams=flank,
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
    assert "anchor gene2, gene3" in gbk_record.description
    cds_features = [f for f in gbk_record.features if f.type == "CDS"]
    assert len(cds_features) == 3

    # Anchor gene must have standard biosynthetic tags for BiG-SCAPE compatibility
    anchor_cds = next(
        f for f in cds_features if f.qualifiers.get("locus_tag") == ["gene2"]
    )
    assert anchor_cds.qualifiers.get("gene_kind") == ["biosynthetic"]
    assert "PF05141" in anchor_cds.qualifiers.get("gene_functions", [""])[0]
    assert "bitscore: 350.0" in anchor_cds.qualifiers["sec_met_domain"][0]

    # A flanking gene is flagged from upstream's own Pfam search only (T309), never from names or input notes
    gene1_cds = next(f for f in cds_features if f.qualifiers.get("locus_tag") == ["gene1"])
    assert gene1_cds.qualifiers.get("gene_kind") == ["biosynthetic"]
    assert gene1_cds.qualifiers["gene_functions"] == [
        "biosynthetic-additional (pfam_biosynthetic.txt) PF00501 (E-value: 2.10e-50, bitscore: 171.3)"
    ]
    assert "db_xref" not in gene1_cds.qualifiers
    # Without the search, the PF00501 token of gene1's input /db_xref flags nothing (decision 34).
    again = tmp_path / "no_search"
    export_cluster_artifacts(clusters=[cluster], genome_data=gdata, output_dir=again)
    plain = next(
        f for f in SeqIO.read(again / "sample_test_ics_cluster_1.gbk", "genbank").features
        if f.type == "CDS" and f.qualifiers.get("locus_tag") == ["gene1"]
    )
    assert "gene_kind" not in plain.qualifiers and "gene_functions" not in plain.qualifiers
    # A co-anchor merged into the locus carries its own PF05141 evidence.
    gene3_cds = next(f for f in cds_features if f.qualifiers.get("locus_tag") == ["gene3"])
    assert gene3_cds.qualifiers["gene_kind"] == ["biosynthetic"]
    assert "bitscore: 120.0" in gene3_cds.qualifiers["sec_met_domain"][0]
    region = next(f for f in gbk_record.features if f.type == "region")
    assert region.qualifiers["boundary_method"] == ["upstream:cassis@aacb854"]
    assert region.qualifiers["boundary_motif"] == ["+4_-0"]
    assert "boundary_note" not in region.qualifiers
    assert region.qualifiers["anchor_method"] == [anchor_method_label()]

    # Validate TSV summary (1-based inclusive coordinates, list columns comma-joined)
    with open(tsv_file, encoding="utf-8") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        rows = list(reader)
        assert len(rows) == 1
        assert list(reader.fieldnames or []) == list(SUMMARY_FIELDNAMES)
    row = rows[0]
    assert row["cluster_id"] == "ics_cluster_1"
    assert row["anchor_locus_tag"] == "gene2"
    assert "prediction_method" not in row
    assert row["anchor_method"] == anchor_method_label()
    assert (row["start"], row["end"], row["length_bp"]) == ("501", "8000", "7500")
    assert (row["boundary_start_gene"], row["boundary_end_gene"]) == ("gene1", "gene3")
    assert row["boundary_method"] == "upstream:cassis@aacb854"
    assert (row["boundary_motif"], row["boundary_motif_score"], row["cassis_predictions"]) == (
        "+4_-0",
        "0.085",
        "79",
    )
    assert row["boundary_note"] == ""
    assert row["co_anchor_locus_tags"] == "gene3"
    assert (row["gene_count"], row["gene_locus_tags"]) == ("3", "gene1,gene2,gene3")

    with open(json_file, encoding="utf-8") as fh:
        json_rows = json.load(fh)
    assert json_rows[0]["start"] == 501 and json_rows[0]["boundary_note"] is None
    assert json_rows[0]["gene_locus_tags"] == ["gene1", "gene2", "gene3"]
    assert json_rows[0]["co_anchor_locus_tags"] == ["gene3"]


# ------------------------------------------------------------------------------
# Labels (T364, decisions 34 and 38): /gene and /product only when the input gave one
# ------------------------------------------------------------------------------


def _labelled_genbank_record() -> SeqRecord:
    """Five genes on one contig; ``gene3`` is the PF05141 anchor. What each one's input gave:

    ``gene1`` a /gene and a /product, ``gene2`` neither (only a ``Name``, an accession: no label), ``gene3`` (the
    anchor) a /product that is not "isocyanide synthase" and no /gene, ``gene4`` a /product only, ``gene5`` an empty
    /gene and /product.
    """
    rec = SeqRecord(Seq("ATGCGT" * 2500), id="contig_1", name="contig_1", description="")
    rec.annotations["molecule_type"] = "DNA"
    labels = {
        "gene1": {"gene": ["pksA"], "product": ["polyketide synthase"]},
        "gene2": {"Name": ["XP_000002.1"]},  # a Name is not INSDC: a leftover of a GFF3 conversion, no gene label
        "gene3": {"product": ["conserved hypothetical protein"]},
        "gene4": {"product": ["transporter"]},
        "gene5": {"gene": [""], "product": [""]},
    }
    for index in range(1, 6):
        tag = f"gene{index}"
        loc = FeatureLocation(index * 2000, index * 2000 + 1000, strand=1)
        rec.features.append(SeqFeature(loc, type="gene", qualifiers={"locus_tag": [tag], **labels[tag]}))
        rec.features.append(
            SeqFeature(
                loc,
                type="CDS",
                qualifiers={
                    "locus_tag": [tag],
                    "protein_id": [f"prot_{tag}"],
                    "translation": ["M" * 100],
                    **labels[tag],
                },
            )
        )
    return rec


def _labelled_gff3_dir(tmp_path: Path) -> Path:
    """The same five CDS as a FASTA + GFF3 input (the GFF3 reader): the same labels, ``gene3`` the anchor."""
    genome_dir = tmp_path / "labelled_gff"
    genome_dir.mkdir()
    (genome_dir / "genome.fna").write_text(">contig_1\n" + "ATGCGT" * 2500 + "\n", encoding="utf-8")
    attributes = {
        1: "gene=pksA;product=polyketide synthase",
        2: "",
        3: "product=conserved hypothetical protein",
        4: "product=transporter",
        5: "gene=;product=",
        6: "",  # a gene line named it (below): that Name is the gene label, 6 has no product
        7: "Name=XP_000007.1;protein_id=XP_000007.1",  # a CDS Name is an accession (NCBI): no label (T402 part 3)
    }
    lines = ["##gff-version 3\n"]
    for index, extra in attributes.items():
        start = index * 2000 + 1
        attrs = f"ID=cds{index};locus_tag=gene{index}" + (f";{extra}" if extra else "")
        if index == 6:
            lines.append(f"contig_1\tNCBI\tgene\t{start}\t{start + 999}\t.\t+\t.\tID=gene-6;Name=named6;locus_tag=gene6\n")
            attrs += ";Parent=gene-6"
        if index == 7:  # the gene line only repeats the locus tag, the mRNA and the CDS carry accessions
            lines.append(f"contig_1\tNCBI\tgene\t{start}\t{start + 999}\t.\t+\t.\tID=gene-7;Name=gene7;locus_tag=gene7\n")
            lines.append(
                f"contig_1\tNCBI\tmRNA\t{start}\t{start + 999}\t.\t+\t.\t"
                "ID=rna-7;Parent=gene-7;Name=XM_000007.1;locus_tag=gene7\n"
            )
            attrs += ";Parent=rna-7"
        lines.append(f"contig_1\tNCBI\tCDS\t{start}\t{start + 999}\t.\t+\t0\t{attrs}\n")
    (genome_dir / "genome.gff3").write_text("".join(lines), encoding="utf-8")
    return genome_dir


def _export_labelled_locus(gdata: GenomeData, out: Path, anchor_tag: str = "gene3") -> SeqRecord:
    anchor = _hit(gdata, anchor_tag)
    locus = PredictedCluster(
        cluster_id="ics_cluster_01",
        anchor=anchor,
        contig_id="contig_1",
        cluster_start=gdata.all_cds[0].start,
        cluster_end=gdata.all_cds[-1].end,
        start_gene="gene1",
        end_gene=gdata.all_cds[-1].locus_tag,
        method=anchor_method_label(),
        boundary_method=BOUNDARY_NOT_COMPUTED,
        genes=list(gdata.all_cds),
    )
    export_cluster_artifacts([locus], gdata, out)
    return SeqIO.read(out / f"{gdata.sample_name}_ics_cluster_01.gbk", "genbank")


def _labels(record: SeqRecord, feature_type: str) -> dict[str, dict[str, list[str]]]:
    """``{locus_tag: {"gene": [...], "product": [...]}}`` of the features of a type, a label only when it is written."""
    return {
        f.qualifiers["locus_tag"][0]: {k: f.qualifiers[k] for k in ("gene", "product") if k in f.qualifiers}
        for f in record.features
        if f.type == feature_type
    }


def test_the_genbank_reader_keeps_the_labels_the_input_gave_or_none(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_genome_dir(tmp_path, _labelled_genbank_record()))
    assert {c.locus_tag: (c.gene_name, c.product) for c in gdata.all_cds} == {
        "gene1": ("pksA", "polyketide synthase"),
        "gene2": (None, None),  # not the locus tag, not "hypothetical protein"
        "gene3": (None, "conserved hypothetical protein"),
        "gene4": (None, "transporter"),
        "gene5": (None, None),  # an empty label is no label
    }


def test_the_gff3_reader_keeps_the_labels_the_input_gave_or_none(tmp_path: Path) -> None:
    gdata = parse_genome_inputs(_labelled_gff3_dir(tmp_path))
    assert {c.locus_tag: (c.gene_name, c.product) for c in gdata.all_cds} == {
        "gene1": ("pksA", "polyketide synthase"),
        "gene2": (None, None),
        "gene3": (None, "conserved hypothetical protein"),
        "gene4": (None, "transporter"),
        "gene5": (None, None),
        "gene6": ("named6", None),  # the Name of its gene line
        "gene7": (None, None),  # the Name of its CDS (XP_000007.1) and mRNA (XM_000007.1) are accessions
    }
    # The CDS feature the GFF3 reader builds carries a /product only when the GFF3 gave one.
    products = {c.locus_tag: c.feature.qualifiers.get("product") for c in gdata.all_cds}
    assert products["gene2"] is None and products["gene5"] is None and products["gene6"] is None
    assert products["gene1"] == ["polyketide synthase"]


@pytest.mark.parametrize("source", ["genbank", "gff3"])
def test_the_region_files_write_gene_and_product_only_when_the_input_gave_one(tmp_path: Path, source: str) -> None:
    """In from either reader, out of the GenBank, the GFF3 and the FASTA of a locus: a label is there only if the input's was."""
    genome_dir = (
        _genome_dir(tmp_path, _labelled_genbank_record()) if source == "genbank" else _labelled_gff3_dir(tmp_path)
    )
    gdata = parse_genome_inputs(genome_dir)
    out = tmp_path / "out"
    record = _export_labelled_locus(gdata, out)

    # /product is on the CDS and /gene on the gene feature (as before), each only when the input gave one. The anchor
    # keeps the product its input gave it: no "isocyanide synthase" is written over it.
    expected_products = {
        "gene1": ["polyketide synthase"],
        "gene3": ["conserved hypothetical protein"],
        "gene4": ["transporter"],
    }
    expected_genes = {"gene1": ["pksA"]}
    if source == "gff3":
        expected_genes["gene6"] = ["named6"]  # gene7's CDS Name is an accession: no /gene (T402 part 3)
    tags = [f"gene{i}" for i in range(1, 8 if source == "gff3" else 6)]
    assert _labels(record, "CDS") == {
        tag: ({"product": expected_products[tag]} if tag in expected_products else {}) for tag in tags
    }
    # The gene feature carries /locus_tag alone, as upstream's does, and a /gene only for a named gene.
    assert _labels(record, "gene") == {
        tag: ({"gene": expected_genes[tag]} if tag in expected_genes else {}) for tag in tags
    }

    anchor = next(f for f in record.features if f.type == "CDS" and f.qualifiers["locus_tag"] == ["gene3"])
    assert anchor.qualifiers["gene_kind"] == ["biosynthetic"]  # the call is carried by the PF05141 evidence
    assert "PF05141" in anchor.qualifiers["gene_functions"][0] and "PF05141" in anchor.qualifiers["sec_met_domain"][0]

    text = (out / "genome_ics_cluster_01.gbk").read_text(encoding="utf-8") if source == "genbank" else (
        out / "labelled_gff_ics_cluster_01.gbk"
    ).read_text(encoding="utf-8")
    assert "hypothetical protein" not in text.replace("conserved hypothetical protein", "")
    assert "isocyanide synthase" not in text
    gff = next(out.glob("*_ics_cluster_01.gff")).read_text(encoding="utf-8")
    for tag in ("gene2", "gene5"):
        rows = [line for line in gff.splitlines() if f"locus_tag={tag};" in line + ";"]
        assert rows, tag
        assert not any("product=" in line or "gene=" in line for line in rows), tag


def test_an_anchor_with_no_product_in_the_input_gets_none_written(tmp_path: Path) -> None:
    """The anchor's evidence is /gene_kind, /gene_functions and /sec_met_domain; its /product is the input's or absent."""
    rec = _labelled_genbank_record()
    gdata = parse_genome_inputs(_genome_dir(tmp_path, rec))
    out = tmp_path / "out"
    record = _export_labelled_locus(gdata, out, anchor_tag="gene2")
    anchor = next(f for f in record.features if f.type == "CDS" and f.qualifiers["locus_tag"] == ["gene2"])
    assert "product" not in anchor.qualifiers and "gene" not in anchor.qualifiers
    assert anchor.qualifiers["gene_kind"] == ["biosynthetic"]
    # The summary names the anchor by its identifiers, not by a label.
    with open(out / "genome_ics_summary.tsv", encoding="utf-8") as fh:
        row = next(csv.DictReader(fh, delimiter="\t"))
    assert (row["anchor_locus_tag"], row["anchor_protein_id"]) == ("gene2", "prot_gene2")


# ------------------------------------------------------------------------------
# The GFF3 reader: one CDS per gene model, GFF3 values decoded (T402)
# ------------------------------------------------------------------------------

#: A 153 nt coding sequence: M, 19 K, 27 W, 3 G, then the stop codon.
CODING = "ATG" + "AAA" * 19 + "TGG" * 27 + "GGT" * 3 + "TAA"
PROTEIN = "M" + "K" * 19 + "W" * 27 + "G" * 3
#: ``locus_tag, strand, [(start, end) 1-based of each exon in TRANSCRIPT order], GFF3 phase of the first exon``.
EXON_GENES = [
    ("PLUS2", 1, [(101, 190), (301, 363)], 0),  # exons of 90 + 63 nt, an intron of 110 nt between them
    ("MINUS2", -1, [(801, 863), (601, 690)], 0),  # transcript order: the exon at the higher coordinates first
    ("ONE", 1, [(1001, 1153)], 0),
]


def _genome_of_exon_genes() -> str:
    """The contig of :data:`EXON_GENES`: every exon holds its slice of :data:`CODING` (reverse-complemented on the
    minus strand), the rest is a filler that would translate to something else."""
    genome = list("C" * 1200)
    for _tag, strand, exons, _phase in EXON_GENES:
        offset = 0
        for start, end in exons:
            piece = CODING[offset : offset + (end - start + 1)]
            offset += end - start + 1
            genome[start - 1 : end] = list(piece if strand == 1 else str(Seq(piece).reverse_complement()))
        assert offset == len(CODING), _tag
    return "".join(genome)


def _gff3_of_exon_genes(*, ascending: bool = True, extra: str = "") -> str:
    """An NCBI-style GFF3 of :data:`EXON_GENES`: a ``gene``, an ``mRNA`` and one ``CDS`` line per exon, all sharing
    the ``ID`` and the ``Parent``, with the labels on every CDS line."""
    lines = ["##gff-version 3\n"]
    for tag, strand, exons, phase in EXON_GENES:
        sign = "+" if strand == 1 else "-"
        first, last = min(s for s, _ in exons), max(e for _, e in exons)
        lines.append(f"contig_1\tRefSeq\tgene\t{first}\t{last}\t.\t{sign}\t.\tID=gene-{tag};Name={tag};locus_tag={tag}\n")
        lines.append(f"contig_1\tRefSeq\tmRNA\t{first}\t{last}\t.\t{sign}\t.\tID=rna-{tag};Parent=gene-{tag};locus_tag={tag}\n")
        in_file_order = sorted(exons) if ascending else sorted(exons, reverse=True)
        for start, end in in_file_order:
            part_phase = phase if (start, end) == exons[0] else 0
            lines.append(
                f"contig_1\tRefSeq\tCDS\t{start}\t{end}\t.\t{sign}\t{part_phase}\t"
                f"ID=cds-{tag};Parent=rna-{tag};Name=XP_{tag};locus_tag={tag};protein_id=XP_{tag};product=protein of {tag}\n"
            )
    return "".join(lines) + extra


def _exon_gff3_dir(tmp_path: Path, gff3: str, sequence: str | None = None, name: str = "exons") -> Path:
    genome_dir = tmp_path / name
    genome_dir.mkdir()
    (genome_dir / "genome.fna").write_text(f">contig_1\n{sequence or _genome_of_exon_genes()}\n", encoding="utf-8")
    (genome_dir / "genome.gff3").write_text(gff3, encoding="utf-8")
    return genome_dir


@pytest.mark.parametrize("ascending", [True, False], ids=["lines-ascending", "lines-descending"])
def test_the_gff3_reader_makes_one_cds_of_the_exons_of_a_gene_model(tmp_path: Path, ascending: bool) -> None:
    """The base made one CDS (and one translation) of every CDS line: 5 records for these 3 genes."""
    gdata = parse_genome_inputs(_exon_gff3_dir(tmp_path, _gff3_of_exon_genes(ascending=ascending)))
    by_tag = {c.locus_tag: c for c in gdata.all_cds}
    assert sorted(by_tag) == ["MINUS2", "ONE", "PLUS2"] and len(gdata.all_cds) == 3
    assert gdata.notes == []
    for tag, strand, exons, _phase in EXON_GENES:
        cds = by_tag[tag]
        # the protein of the JOINED exons, not of one exon, and the span of the whole gene model
        assert cds.protein_seq == PROTEIN, tag
        assert cds.strand == strand and cds.protein_id == f"XP_{tag}" and cds.product == f"protein of {tag}"
        assert (cds.start, cds.end) == (min(s for s, _ in exons) - 1, max(e for _, e in exons)), tag
        # the parts are in transcript order, whatever the order of the lines (descending on the minus strand)
        assert [(int(p.start) + 1, int(p.end)) for p in cds.feature.location.parts] == exons, tag
        assert {p.strand for p in cds.feature.location.parts} == {strand}
    assert [c.locus_tag for c in gdata.cds_by_contig["contig_1"]] == ["PLUS2", "MINUS2", "ONE"]  # by start


def test_the_gff3_reader_applies_the_phase_of_the_first_part(tmp_path: Path) -> None:
    """GFF3 phase 1: the first nucleotide of the CDS completes the previous codon; the base translated from it."""
    sequence = "C" * 99 + "G" + CODING + "C" * 50  # one nucleotide ahead of the codon frame, at 100
    gff3 = (
        "##gff-version 3\n"
        "contig_1\tRefSeq\tCDS\t100\t253\t.\t+\t1\tID=cds-P;Parent=rna-P;locus_tag=P\n"
    )
    cds = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3, sequence)).all_cds[0]
    assert cds.protein_seq == PROTEIN
    assert cds.feature.qualifiers["codon_start"] == ["2"]


def test_the_two_readers_make_the_same_cds_of_the_same_genome(tmp_path: Path) -> None:
    """The GenBank of the genome (joined CDS locations, the declared translations) and its FASTA + GFF3 read alike."""
    sequence = _genome_of_exon_genes()
    rec = SeqRecord(Seq(sequence), id="contig_1", name="contig_1", annotations={"molecule_type": "DNA"})
    for tag, strand, exons, _phase in EXON_GENES:
        parts = [FeatureLocation(s - 1, e, strand=strand) for s, e in exons]
        rec.features.append(
            SeqFeature(
                CompoundLocation(parts) if len(parts) > 1 else parts[0],
                type="CDS",
                qualifiers={
                    "locus_tag": [tag],
                    "protein_id": [f"XP_{tag}"],
                    "product": [f"protein of {tag}"],
                    "translation": [PROTEIN],
                },
            )
        )
    from_genbank = parse_genome_inputs(_genome_dir(tmp_path, rec, "from_gbk"))
    from_gff3 = parse_genome_inputs(_exon_gff3_dir(tmp_path, _gff3_of_exon_genes()))

    def view(gdata: GenomeData) -> list[tuple]:
        return [
            (c.locus_tag, c.protein_id, c.gene_name, c.product, c.start, c.end, c.strand, c.protein_seq)
            for c in gdata.all_cds
        ]

    # gene_name too (T402 part 3): the GFF3 gives these CDS an accession as their Name (`Name=XP_PLUS2`), and a gene line
    # whose Name is the locus tag, where the GenBank gives no /gene: the two readers agree on "no label"
    assert view(from_gff3) == view(from_genbank)
    assert len(view(from_gff3)) == 3
    assert {c.gene_name for c in from_gff3.all_cds} == {None}


def test_the_gff3_reader_and_the_synthesis_group_the_cds_lines_alike(tmp_path: Path) -> None:
    """One GFF3 reader serves the FASTA + GFF3 synthesis of the consolidation and icsbgc (T402): never two parsers."""
    from funsuite_bgc_np.consolidation.genome_io import create_records_from_fasta_gff

    genome_dir = _exon_gff3_dir(tmp_path, _gff3_of_exon_genes())
    gdata = parse_genome_inputs(genome_dir)
    synthesized = create_records_from_fasta_gff(genome_dir / "genome.fna", genome_dir / "genome.gff3")["contig_1"]
    cds_features = {f.qualifiers["locus_tag"][0]: f for f in synthesized.features if f.type == "CDS"}
    assert sorted(cds_features) == sorted(c.locus_tag for c in gdata.all_cds)
    for cds in gdata.all_cds:
        feature = cds_features[cds.locus_tag]
        assert str(feature.location) == str(cds.feature.location), cds.locus_tag
        assert feature.qualifiers["translation"] == [cds.protein_seq], cds.locus_tag
        assert feature.qualifiers["codon_start"] == cds.feature.qualifiers["codon_start"], cds.locus_tag


def _plus2_cds_lines(*specs: tuple[int, int, str]) -> str:
    """PLUS2's exons as CDS lines of an NCBI-shaped GFF3: ``(start, end, attributes)`` each, phase 0, plus strand."""
    header = (
        "##gff-version 3\n"
        "contig_1\tRefSeq\tgene\t101\t363\t.\t+\t.\tID=gene-PLUS2;locus_tag=PLUS2\n"
        "contig_1\tRefSeq\tmRNA\t101\t363\t.\t+\t.\tID=rna-PLUS2;Parent=gene-PLUS2;locus_tag=PLUS2\n"
    )
    return header + "".join(f"contig_1\tRefSeq\tCDS\t{start}\t{end}\t.\t+\t0\t{attrs}\n" for start, end, attrs in specs)


def test_the_gff3_reader_groups_the_cds_lines_by_id_first(tmp_path: Path) -> None:
    """T409, decision 48: the lines that share an ID are one CDS whatever their Parent (GFF3 v1.26, seqret)."""
    same_id = "ID=cds-PLUS2;locus_tag=PLUS2;product=protein of PLUS2"
    gff3 = _plus2_cds_lines((101, 190, f"{same_id};Parent=rna-PLUS2"), (301, 363, f"{same_id};Parent=rna-OTHER"))
    gdata = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3))
    (cds,) = gdata.all_cds  # by the old key (Parent first) two fragments, each translated alone
    assert cds.protein_seq == PROTEIN and (cds.start, cds.end) == (100, 363) and gdata.notes == []


def test_the_gff3_reader_falls_back_to_the_parent_for_a_cds_line_with_no_id(tmp_path: Path) -> None:
    """A CDS line without an ID is grouped by its Parent: the exons of a GFF3 that omits the ID are still one protein
    (seqret would keep each line a feature of its own; the order ID, Parent, coordinates is the user's)."""
    gff3 = _plus2_cds_lines((101, 190, "Parent=rna-PLUS2;locus_tag=PLUS2"), (301, 363, "Parent=rna-PLUS2;locus_tag=PLUS2"))
    (cds,) = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3)).all_cds
    assert cds.protein_seq == PROTEIN and cds.locus_tag == "PLUS2"


def test_a_transcript_with_two_reading_frames_gives_two_proteins_and_a_note(tmp_path: Path) -> None:
    """The specification's cds00003 / cds00004: one mRNA, two translation starts, two IDs. The second starts 12 nt later
    in the same frame, so its protein is the first without its first four residues. Parent first, they were one CDS
    of overlapping frames (one CDS of four exon parts)."""
    gff3 = _plus2_cds_lines(
        (101, 190, "ID=cds-A;Parent=rna-PLUS2"),
        (301, 363, "ID=cds-A;Parent=rna-PLUS2"),
        (113, 190, "ID=cds-B;Parent=rna-PLUS2"),
        (301, 363, "ID=cds-B;Parent=rna-PLUS2"),
    )
    gdata = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3))
    by_tag = {c.locus_tag: c for c in gdata.all_cds}
    assert sorted(by_tag) == ["cds-A", "cds-B"]
    assert by_tag["cds-A"].protein_seq == PROTEIN and by_tag["cds-B"].protein_seq == PROTEIN[4:]
    assert (by_tag["cds-A"].start, by_tag["cds-B"].start) == (100, 112)
    (note,) = gdata.notes
    assert note.startswith("1 transcript(s) of the GFF3 have CDS lines with more than one ID (first: rna-PLUS2)")


def test_a_gff3_that_gives_every_exon_its_own_id_is_read_as_fragments_and_says_so(tmp_path: Path) -> None:
    """The layout of T402's bug, now what the ID rule makes of a GFF3 that numbers its exons (`ID=T.CDS.1`, `T.CDS.2`):
    one CDS per line, each exon translated alone, and a note that counts the transcripts so it is not silent.
    By the old key (Parent first) this was one protein."""
    gff3 = _plus2_cds_lines((101, 190, "ID=PLUS2.CDS.1;Parent=rna-PLUS2"), (301, 363, "ID=PLUS2.CDS.2;Parent=rna-PLUS2"))
    gdata = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3))
    assert {c.locus_tag: c.protein_seq for c in gdata.all_cds} == {"PLUS2.CDS.1": PROTEIN[:30], "PLUS2.CDS.2": PROTEIN[30:]}
    (note,) = gdata.notes
    assert "1 transcript(s)" in note and "the CDS lines of a protein must share one ID" in note


def _region_features(record: SeqRecord) -> list[tuple]:
    """Every feature of a region GenBank as ``(type, location, qualifiers)``, but the ``source`` (organism, the sample)."""
    return [
        (f.type, str(f.location), {k: v for k, v in sorted(f.qualifiers.items())})
        for f in record.features
        if f.type != "source"
    ]


def test_the_region_files_of_the_two_readers_are_the_same_feature_by_feature(tmp_path: Path) -> None:
    """The same genome from its GenBank and from its NCBI-shaped FASTA + GFF3 (T402 part 3, decision 47).

    The GFF3 gives every CDS ``Name=XP_<tag>`` (its protein accession) and every gene line ``Name=<tag>`` (its locus
    tag, what NCBI writes for a gene with no symbol), where the GenBank gives no ``/gene``: the region files must not
    differ by a ``/gene`` (the base wrote ``/gene="XP_PLUS2"`` on the GFF3 route's gene features).
    """
    sequence = _genome_of_exon_genes()
    rec = SeqRecord(Seq(sequence), id="contig_1", name="contig_1", annotations={"molecule_type": "DNA"})
    for tag, strand, exons, _phase in EXON_GENES:
        parts = [FeatureLocation(s - 1, e, strand=strand) for s, e in exons]
        rec.features.append(
            SeqFeature(
                CompoundLocation(parts) if len(parts) > 1 else parts[0],
                type="CDS",
                qualifiers={
                    "locus_tag": [tag],
                    "protein_id": [f"XP_{tag}"],
                    "product": [f"protein of {tag}"],
                    "translation": [PROTEIN],
                },
            )
        )
    records = {}
    for name, genome_dir in (
        ("genbank", _genome_dir(tmp_path, rec, "from_gbk")),
        ("gff3", _exon_gff3_dir(tmp_path, _gff3_of_exon_genes(), name="from_gff3")),
    ):
        gdata = parse_genome_inputs(genome_dir)
        records[name] = _export_labelled_locus(gdata, tmp_path / f"out_{name}", anchor_tag="ONE")
    assert [f for f in _region_features(records["gff3"]) if f[0] == "gene"], "the locus holds gene features"
    assert _region_features(records["gff3"]) == _region_features(records["genbank"])
    assert all("gene" not in f.qualifiers for f in records["gff3"].features)


def test_a_gene_line_name_that_is_a_symbol_reaches_the_region_files(tmp_path: Path) -> None:
    """The label the input gave on the gene line is written as `/gene` on the gene feature, the accession is not."""
    gff3 = _gff3_of_exon_genes().replace("ID=gene-ONE;Name=ONE;", "ID=gene-ONE;Name=xanB;")
    gdata = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3))
    assert {c.locus_tag: c.gene_name for c in gdata.all_cds} == {"PLUS2": None, "MINUS2": None, "ONE": "xanB"}
    record = _export_labelled_locus(gdata, tmp_path / "out", anchor_tag="ONE")
    assert _labels(record, "gene") == {"PLUS2": {}, "MINUS2": {}, "ONE": {"gene": ["xanB"]}}
    assert "XP_ONE" not in str([f.qualifiers.get("gene") for f in record.features])


def test_the_gff3_reader_skips_and_says_a_cds_whose_parts_disagree_on_strand(tmp_path: Path) -> None:
    """Never forced to one strand: parts on both strands (trans-splicing), and a part whose strand column is `.`."""
    gff3 = _gff3_of_exon_genes() + (
        "contig_1\tRefSeq\tCDS\t1\t60\t.\t+\t0\tID=cds-MIXED;Parent=rna-MIXED;locus_tag=MIXED\n"
        "contig_1\tRefSeq\tCDS\t601\t660\t.\t-\t0\tID=cds-MIXED;Parent=rna-MIXED;locus_tag=MIXED\n"
        "contig_1\tRefSeq\tCDS\t1\t60\t.\t+\t0\tID=cds-HALF;Parent=rna-HALF;locus_tag=HALF\n"
        "contig_1\tRefSeq\tCDS\t601\t660\t.\t.\t0\tID=cds-HALF;Parent=rna-HALF;locus_tag=HALF\n"
    )
    gdata = parse_genome_inputs(_exon_gff3_dir(tmp_path, gff3))
    assert sorted(c.locus_tag for c in gdata.all_cds) == ["MINUS2", "ONE", "PLUS2"]
    assert gdata.notes == [
        "1 CDS feature(s) with no single strand (the CDS lines of one gene model on both strands) were "
        "skipped: they are not scanned for PF05141 and not placed in a locus, because their "
        "orientation would have to be invented (read as forward)",
        "1 CDS feature(s) with no single strand (a GFF3 strand column that is not '+' or '-') were "
        "skipped: they are not scanned for PF05141 and not placed in a locus, because their "
        "orientation would have to be invented (read as forward)",
    ]


def test_the_gff3_reader_skips_and_says_a_cds_on_two_records_and_one_it_cannot_translate(tmp_path: Path) -> None:
    sequence = _genome_of_exon_genes()
    with_stop = sequence[:1099] + "TAA" + sequence[1102:]  # an in-frame stop inside ONE (1001..1153, +)
    genome_dir = _exon_gff3_dir(
        tmp_path,
        _gff3_of_exon_genes()
        + "contig_1\tRefSeq\tCDS\t1\t60\t.\t+\t0\tID=cds-SPLIT;Parent=rna-SPLIT;locus_tag=SPLIT\n"
        + "contig_2\tRefSeq\tCDS\t1\t60\t.\t+\t0\tID=cds-SPLIT;Parent=rna-SPLIT;locus_tag=SPLIT\n"
        + "contig_9\tRefSeq\tCDS\t1\t60\t.\t+\t0\tID=cds-ELSEWHERE;Parent=rna-ELSEWHERE;locus_tag=ELSEWHERE\n",
        with_stop,
    )
    with open(genome_dir / "genome.fna", "a", encoding="utf-8") as fh:
        fh.write(">contig_2\n" + "ATG" * 40 + "\n")
    gdata = parse_genome_inputs(genome_dir)
    by_tag = {c.locus_tag: c for c in gdata.all_cds}
    assert sorted(by_tag) == ["MINUS2", "ONE", "PLUS2"]  # SPLIT is on two records, ELSEWHERE on none of the FASTA
    assert by_tag["ONE"].protein_seq == ""  # the base scanned the prefix before the stop
    assert gdata.notes == [
        "1 CDS feature(s) whose CDS lines lie on more than one record of the FASTA were skipped: they are not "
        "scanned for PF05141 and not placed in a locus, because a locus lies on one record",
        "1 CDS feature(s) with no protein derivable from the FASTA and the GFF3 (1 internal stop codon) were not "
        "scanned for PF05141",
    ]


def _escaped_gff3_dir(tmp_path: Path) -> Path:
    attributes = {
        "A": "product=Pfs%2C NACHT and Ankyrin domain protein;gene=pks%3BA",  # escaped comma, semicolon
        "B": "product=x%3Dy %26 z %25 100%25;gene=n%C3%A9",  # =, &, %, a two-byte character
        "C": "product=conserved, hypothetical;gene=bad%FF",  # an unescaped comma stays; invalid UTF-8 stays
        "D": "product=50% pure",  # a % that starts no escape
    }
    genome_dir = tmp_path / "escaped"
    genome_dir.mkdir()
    (genome_dir / "genome.fna").write_text(">contig_1\n" + "ATGCGT" * 2500 + "\n", encoding="utf-8")
    lines = ["##gff-version 3\n"]
    for index, (tag, extra) in enumerate(attributes.items()):
        start = index * 2000 + 1
        lines.append(
            f"contig_1\tNCBI\tCDS\t{start}\t{start + 998}\t.\t+\t0\tID=cds{tag};locus_tag=gene{tag};{extra}\n"
        )
    (genome_dir / "genome.gff3").write_text("".join(lines), encoding="utf-8")
    return genome_dir


def test_the_gff3_reader_decodes_the_percent_escapes_of_the_labels(tmp_path: Path) -> None:
    """GFF3 v1.26: `,` `;` `=` `&` and `%` in a value are written `%2C` `%3B` `%3D` `%26` `%25`; the base kept them."""
    gdata = parse_genome_inputs(_escaped_gff3_dir(tmp_path))
    assert {c.locus_tag: (c.gene_name, c.product) for c in gdata.all_cds} == {
        "geneA": ("pks;A", "Pfs, NACHT and Ankyrin domain protein"),
        "geneB": ("n\u00e9", "x=y & z % 100%"),
        "geneC": ("bad%FF", "conserved, hypothetical"),
        "geneD": (None, "50% pure"),
    }
    assert all(c.feature.qualifiers.get("product") == [c.product] for c in gdata.all_cds)


def test_the_locus_files_write_the_decoded_label_and_the_gff3_encodes_it_again(tmp_path: Path) -> None:
    """`product=a%2C b` reads `a, b`, the GenBank says `a, b` and the locus GFF3 writes `a%2C b` back (T402)."""
    from funsuite_bgc_np.consolidation.genome_io import parse_gff3_attribute_texts

    gdata = parse_genome_inputs(_escaped_gff3_dir(tmp_path))
    anchor = next(c for c in gdata.all_cds if c.locus_tag == "geneA")
    locus = PredictedCluster(
        cluster_id="ics_cluster_01",
        anchor=ICSAnchorHit(cds=anchor, score=250.0, evalue=1e-50),
        contig_id="contig_1",
        cluster_start=gdata.all_cds[0].start,
        cluster_end=gdata.all_cds[-1].end,
        start_gene="geneA",
        end_gene="geneD",
        method=anchor_method_label(),
        boundary_method=BOUNDARY_NOT_COMPUTED,
        genes=list(gdata.all_cds),
    )
    out = tmp_path / "out"
    export_cluster_artifacts([locus], gdata, out)

    record = SeqIO.read(out / "escaped_ics_cluster_01.gbk", "genbank")
    products = {f.qualifiers["locus_tag"][0]: f.qualifiers.get("product") for f in record.features if f.type == "CDS"}
    assert products["geneA"] == ["Pfs, NACHT and Ankyrin domain protein"]
    assert products["geneB"] == ["x=y & z % 100%"]

    rows = {}
    for line in (out / "escaped_ics_cluster_01.gff").read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) == 9 and fields[2] == "CDS":
            rows[fields[8].split("locus_tag=")[1].split(";")[0]] = fields[8]
    assert "product=Pfs%2C NACHT and Ankyrin domain protein;" in rows["geneA"] + ";"
    assert "product=x%3Dy %26 z %25 100%25" in rows["geneB"]
    assert "%2C" in rows["geneA"] and "," not in rows["geneA"].split("translation=")[0].replace(";", "").replace("=", "")
    # the written GFF3 reads back to the labels it was made from (the sec_met_domain comma of the anchor is escaped too)
    read_back = parse_gff3_attribute_texts(rows["geneA"])
    assert read_back["product"] == "Pfs, NACHT and Ankyrin domain protein"
    assert read_back["sec_met_domain"].startswith("PF05141 (E-value: 1.00e-50, bitscore: 250.0)")


# ------------------------------------------------------------------------------
# run_icsbgc
# ------------------------------------------------------------------------------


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
        patch("funsuite_bgc_np.icsbgc.delimit_anchors_with_cassis") as delimit,
    ):
        res = run_icsbgc(genome_dir, output_dir=out_dir)
        assert res == out_dir / "dummy_genome" / "icsbgc"
        tsv_file = res / "dummy_genome_ics_summary.tsv"
        assert tsv_file.is_file()
        with open(tsv_file, encoding="utf-8") as fh:
            lines = fh.readlines()
            assert len(lines) == 1  # Header only
    delimit.assert_not_called()  # nothing to delimit: cassis.pl is not started


def test_is_icsbgc_complete(tmp_path: Path) -> None:
    out_dir = tmp_path / "sample_out"
    assert not is_icsbgc_complete(out_dir)

    out_dir.mkdir()
    assert not is_icsbgc_complete(out_dir)

    tsv_file = out_dir / "sample_out_ics_summary.tsv"
    tsv_file.write_text("sample\tcluster_id\n", encoding="utf-8")
    assert is_icsbgc_complete(out_dir, "sample_out")
    assert is_icsbgc_complete(out_dir)

    # With the requested options (T71) only a run manifest recording the same ones counts.
    delimit = icsbgc_run_options(skip_cassis=False, evalue_threshold=1e-4)
    scan_only = icsbgc_run_options(skip_cassis=True, evalue_threshold=1e-4)
    assert delimit["cassis_parameters"] == ICSBGC_CASSIS_PARAMETERS
    assert scan_only["cassis_parameters"] is None
    assert not is_icsbgc_complete(out_dir, "sample_out", delimit)  # written before the manifest
    (out_dir / ICSBGC_RUN_MANIFEST).write_text(
        json.dumps({"options": scan_only, "summary_tsv": tsv_file.name}), encoding="utf-8"
    )
    assert is_icsbgc_complete(out_dir, "sample_out", scan_only)
    assert not is_icsbgc_complete(out_dir, "sample_out", delimit)
    assert not is_icsbgc_complete(
        out_dir, "sample_out", icsbgc_run_options(skip_cassis=True, evalue_threshold=1e-6)
    )
    tsv_file.unlink()
    assert not is_icsbgc_complete(out_dir, "sample_out", scan_only)


def test_run_icsbgc_reuses_complete_results_of_the_same_mode_only(tmp_path: Path) -> None:
    genome_dir = tmp_path / "genome"
    genome_dir.mkdir()
    out_dir = tmp_path / "out" / "genome" / "icsbgc"
    out_dir.mkdir(parents=True)
    (out_dir / "genome_ics_summary.tsv").write_text(
        "sample\tcluster_id\n", encoding="utf-8"
    )

    # An output written before the run manifest records no mode: it is never reused (T71).
    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc", side_effect=RuntimeError("rerun")) as mock_prep,
        pytest.raises(RuntimeError, match="rerun"),
    ):
        run_icsbgc(genome_dir, output_dir=tmp_path / "out")
    mock_prep.assert_called_once()

    options = icsbgc_run_options(skip_cassis=False, evalue_threshold=DEFAULT_EVALUE_THRESHOLD)
    (out_dir / ICSBGC_RUN_MANIFEST).write_text(
        json.dumps({"options": options, "summary_tsv": "genome_ics_summary.tsv"}), encoding="utf-8"
    )
    with patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as mock_prep:
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "out")
        assert res == out_dir
        mock_prep.assert_not_called()

    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc", side_effect=RuntimeError("rerun")) as mock_prep,
        pytest.raises(RuntimeError, match="rerun"),
    ):
        run_icsbgc(genome_dir, output_dir=tmp_path / "out", skip_cassis=True)
    mock_prep.assert_called_once_with(reporter=None, skip_cassis=True, meme_dir=None)
    # A failed pre-flight leaves the earlier output untouched.
    assert load_icsbgc_manifest(out_dir)["options"] == options


def test_run_icsbgc_reruns_when_the_other_mode_is_asked_for(tmp_path: Path) -> None:
    """T71: re-running a sample in the other mode never returns the previous mode's loci."""
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    results = tmp_path / "results"
    res = results / "five" / "icsbgc"
    # cassis.pl gives both anchors the same borders, so the delimited run merges them.
    same_borders = "+3_-1\t7.7e-003\t12\t14\tgene2\tgene4\t3\n"
    calls: list[dict] = []

    def fake_scan(genome_data: GenomeData, hmm_path: Path, evalue_threshold: float) -> list:
        return [_hit(genome_data, "gene3"), _hit(genome_data, "gene4", 1e-20)]

    def run(**kwargs) -> list[dict[str, str]]:
        with (
            _ready_cassis_environment(tmp_path),
            patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(
                calls, {"gene3": [same_borders], "gene4": [same_borders]}
            )),
            patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=fake_scan),
        ):
            assert run_icsbgc(genome_dir, output_dir=results, **kwargs) == res
        return _summary_rows(res, "five")

    # 1. Anchor scan only: two single-gene loci.
    rows = run(skip_cassis=True)
    assert calls == []
    assert [r["boundary_method"] for r in rows] == ["not_computed", "not_computed"]
    assert sorted(p.name for p in res.glob("five_ics_cluster_*.gbk")) == [
        "five_ics_cluster_01.gbk",
        "five_ics_cluster_02.gbk",
    ]
    manifest = load_icsbgc_manifest(res)
    assert manifest["options"] == icsbgc_run_options(skip_cassis=True, evalue_threshold=DEFAULT_EVALUE_THRESHOLD)
    assert (manifest["loci"], manifest["loci_delimited"], manifest["loci_not_computed"]) == (2, 0, 2)

    # 2. The same sample with cassis.pl: rerun, not the anchor-only loci; one merged locus and
    #    no GenBank file of the second anchor-only locus left behind.
    reporter = PipelineReporter(tmp_path / "logs")
    rows = run(reporter=reporter)
    reporter.close()
    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["gene3", "gene4"]
    assert len(rows) == 1
    assert rows[0]["boundary_method"] == "upstream:cassis@aacb854"
    assert rows[0]["co_anchor_locus_tags"] == "gene4"
    assert [p.name for p in res.glob("five_ics_cluster_*")] and not list(res.glob("five_ics_cluster_02.*"))
    assert load_icsbgc_manifest(res)["options"]["skip_cassis"] is False
    log = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "logs").rglob("*.log"))
    assert "Not reusing the ICS-BGC output" in log and "anchor scan only (--skip-cassis)" in log

    # 3. The same mode again is reused: cassis.pl does not run and no pre-flight is needed.
    with patch("funsuite_bgc_np.cassis.run_process") as sub, patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as prep, _same_pfam(tmp_path):
        assert run_icsbgc(genome_dir, output_dir=results) == res
    sub.assert_not_called()
    prep.assert_not_called()

    # 4. Back to the anchor scan: rerun again; cassis.pl's own work directory is kept.
    calls.clear()
    rows = run(skip_cassis=True)
    assert calls == []
    assert [r["boundary_method"] for r in rows] == ["not_computed", "not_computed"]
    assert {r["boundary_note"] for r in rows} == {"CASSIS boundary calling skipped (--skip-cassis)"}
    assert (res / CASSIS_WORK_DIR_NAME / "five_cassis_runs.json").is_file()

    # 5. Another anchor cut-off is another run as well.
    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc", side_effect=RuntimeError("rerun")),
        pytest.raises(RuntimeError, match="rerun"),
    ):
        run_icsbgc(genome_dir, output_dir=results, skip_cassis=True, evalue_threshold=1e-10)


def test_icsbgc_tool_wrapper() -> None:
    tool = registry.get("icsbgc")
    assert isinstance(tool, ICSBGCTool)
    assert tool.name == "icsbgc"
    assert tool.step == "bgc_mining"
    assert "isocyanide synthases" in tool.description
    assert "cassis.pl" in tool.description

    with (
        patch("funsuite_bgc_np.icsbgc.verify_icsbgc_dependencies", return_value=[]),
        patch(
            "funsuite_bgc_np.icsbgc.run_icsbgc", return_value=Path("/tmp/out")
        ) as mock_run,
    ):
        assert tool.check_dependencies() is True
        # discover_bgcs forwards every CLI option to every tool: only icsbgc's own survive.
        res = tool.run(
            input_path="/dummy/in",
            output_dir="/dummy/out",
            cpus=4,
            evalue=1e-6,
            icsbgc_skip_cassis=True,
            cassis_meme_bin_dir="/opt/funsuite-meme/bin",
            cassis_anchors_file="/x/anchors.txt",
            skip_corefinder=True,
        )
        assert res == Path("/tmp/out")
        mock_run.assert_called_once_with(
            "/dummy/in",
            output_dir="/dummy/out",
            reporter=None,
            log_file=None,
            tool_idx=1,
            total_tools=1,
            evalue_threshold=1e-6,
            skip_cassis=True,
            meme_dir="/opt/funsuite-meme/bin",
            cpus=4,
        )

    assert icsbgc_options_from_kwargs({"skip_cassis": False, "meme_bin_dir": None, "sample_name": "s"}) == {
        "skip_cassis": False,
        "sample_name": "s",
    }


def test_run_icsbgc_delimits_each_anchor_with_the_upstream_cassis_pl(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _make_dummy_genbank_record(), "dummy_genome")
    calls: list[dict] = []
    rows = {"gene2": ["+3_-0\t1.2e-002\t1\t3\tgene1\tgene3\t3\n"]}

    def fake_scan(genome_data: GenomeData, hmm_path: Path, evalue_threshold: float) -> list:
        anchor = next(c for c in genome_data.all_cds if c.locus_tag == "gene2")
        return [ICSAnchorHit(cds=anchor, score=300.0, evalue=1e-60)]

    reporter = PipelineReporter(tmp_path / "logs")
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, rows)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=fake_scan),
    ):
        res = run_icsbgc(
            genome_dir,
            output_dir=tmp_path / "results",
            cpus=2,
            meme_dir="/opt/funsuite-meme/bin",
            reporter=reporter,
        )
    reporter.close()

    assert res == tmp_path / "results" / "dummy_genome" / "icsbgc"
    work = res / CASSIS_WORK_DIR_NAME
    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["gene2"]
    assert calls[0]["cmd"][calls[0]["cmd"].index("--prediction") :] == [
        *UPSTREAM_CASSIS_FLAGS,
        "--num-cpus",
        "2",
        "--verbose",
    ]
    assert calls[0]["cwd"] == work
    assert (work / "annotation.tsv").is_file() and (work / "genome.fasta").is_file()
    assert (work / "dummy_genome_cassis_runs.json").is_file()

    rows_tsv = _summary_rows(res, "dummy_genome")
    assert len(rows_tsv) == 1
    row = rows_tsv[0]
    assert row["anchor_locus_tag"] == "gene2"
    assert row["anchor_method"] == anchor_method_label()
    # gene1 starts at 1001 (1-based) and gene3 ends at 7500: upstream's first/last gene span.
    assert (row["start"], row["end"], row["length_bp"]) == ("1001", "7500", "6500")
    assert (row["boundary_start_gene"], row["boundary_end_gene"]) == ("gene1", "gene3")
    assert row["boundary_method"] == "upstream:cassis@aacb854"
    assert (row["boundary_motif"], row["boundary_motif_score"], row["cassis_predictions"]) == (
        "+3_-0",
        "0.012",
        "1",
    )
    assert row["boundary_note"] == "" and row["co_anchor_locus_tags"] == ""
    assert (row["gene_count"], row["gene_locus_tags"]) == ("3", "gene1,gene2,gene3")

    rec = SeqIO.read(res / row["gbk_file"], "genbank")
    assert len(rec.seq) == 6500
    cds_feats = [f for f in rec.features if f.type == "CDS"]
    assert [f.qualifiers["locus_tag"][0] for f in cds_feats] == ["gene1", "gene2", "gene3"]
    assert cds_feats[1].qualifiers["gene_kind"] == ["biosynthetic"]
    assert "gene_kind" not in cds_feats[0].qualifiers  # no Pfam hit in the input annotation
    region = next(f for f in rec.features if f.type == "region")
    assert region.qualifiers["boundary_method"] == ["upstream:cassis@aacb854"]
    assert region.qualifiers["boundary_motif"] == ["+3_-0"]
    assert "gkad573" in rec.annotations["source"]

    # Consolidation reads the delimited locus with cassis.pl as the border producer.
    raw = ICSBGCParser().parse(res, "dummy_genome")
    assert len(raw) == 1
    assert (raw[0].start, raw[0].end) == (1001, 7500)
    assert raw[0].method == "upstream:cassis@aacb854"
    assert raw[0].core_genes == ["gene2"]
    assert raw[0].all_genes == ["gene1", "gene2", "gene3"]
    assert raw[0].metadata["boundary_rule"] == BOUNDARY_RULE
    assert raw[0].metadata["anchor_method"] == anchor_method_label()
    assert (raw[0].metadata["boundary_motif"], raw[0].metadata["cassis_predictions"]) == ("+3_-0", 1)

    # A second run reuses the complete output: cassis.pl is not started again.
    with patch("funsuite_bgc_np.cassis.run_process") as run, patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as prep, _same_pfam(tmp_path):
        assert run_icsbgc(genome_dir, output_dir=tmp_path / "results") == res
    run.assert_not_called()
    prep.assert_not_called()


def test_run_icsbgc_skip_cassis_writes_anchor_only_loci(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _make_dummy_genbank_record(), "dummy_genome")

    def fake_scan(genome_data: GenomeData, hmm_path: Path, evalue_threshold: float) -> list:
        anchor = next(c for c in genome_data.all_cds if c.locus_tag == "gene2")
        return [ICSAnchorHit(cds=anchor, score=300.0, evalue=1e-60)]

    with (
        patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as prep,
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=fake_scan),
        patch("funsuite_bgc_np.icsbgc.delimit_anchors_with_cassis") as delimit,
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", skip_cassis=True)
    prep.assert_called_once_with(reporter=None, skip_cassis=True, meme_dir=None)
    delimit.assert_not_called()
    assert not (res / CASSIS_WORK_DIR_NAME).exists()

    rows = _summary_rows(res, "dummy_genome")
    assert len(rows) == 1
    row = rows[0]
    assert row["anchor_locus_tag"] == "gene2"
    assert row["anchor_method"] == anchor_method_label()
    assert row["boundary_start_gene"] == row["boundary_end_gene"] == "gene2"
    assert row["boundary_method"] == "not_computed"
    assert row["boundary_note"] == "CASSIS boundary calling skipped (--skip-cassis)"
    assert (row["boundary_motif"], row["cassis_predictions"]) == ("", "")
    assert (row["start"], row["end"], row["length_bp"], row["gene_count"], row["gene_locus_tags"]) == (
        "3001",
        "5000",
        "2000",
        "1",
        "gene2",
    )
    with open(res / "dummy_genome_ics_summary.json", encoding="utf-8") as fh:
        json_rows = json.load(fh)
    assert [r["boundary_method"] for r in json_rows] == ["not_computed"]

    rec = SeqIO.read(res / row["gbk_file"], "genbank")
    assert len(rec.seq) == 2000
    cds_feats = [f for f in rec.features if f.type == "CDS"]
    assert len(cds_feats) == 1
    assert cds_feats[0].qualifiers["locus_tag"] == ["gene2"]
    region = next(f for f in rec.features if f.type == "region")
    assert region.qualifiers["boundary_note"] == ["CASSIS boundary calling skipped (--skip-cassis)"]
    assert "gkad573" in rec.annotations["source"]
    assert not (res / "_temp_work").exists()

    raw = ICSBGCParser().parse(res, "dummy_genome")
    assert raw[0].method == anchor_method_label()
    assert raw[0].all_genes == ["gene2"] and raw[0].metadata["boundary_rule"] is None


@pytest.mark.integration
def test_run_icsbgc_integration_real_genome(tmp_path: Path) -> None:
    """The PF05141 scan on the real A. fumigatus Af293 genome (anchor scan only, fast)."""
    real_genome = Path("data/genomes/GCF_000002655.1")
    if not real_genome.is_dir() or not check_icsbgc_assets():
        pytest.skip(
            "Real genome data or ICS BGC assets are not available for integration test."
        )

    out_dir = tmp_path / "integration_results"
    res = run_icsbgc(real_genome, output_dir=out_dir, skip_cassis=True)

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
            assert row["boundary_note"] == "CASSIS boundary calling skipped (--skip-cassis)"
            assert row["boundary_start_gene"] == row["boundary_end_gene"] == row["anchor_locus_tag"]
            assert row["gene_count"] == "1"

        # Verify cluster GenBank exists for each
        for row in rows:
            gbk_path = res / row["gbk_file"]
            assert gbk_path.is_file()
            rec = SeqIO.read(gbk_path, "genbank")
            assert len(rec.features) > 1


@pytest.mark.integration
def test_run_icsbgc_real_cassis_on_a_chromosome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real cassis.pl + MEME/FIMO on A. fumigatus Af293 chromosome 5 (xanthocillin anchor AFUA_5G02660).

    Opt-in with FUNSUITE_ICSBGC_REAL_CASSIS=1 (several minutes). Needs the GCF_000002655.1
    GenBank under data/genomes, the PF05141 assets, and a ready CASSIS stack: perl loading the
    cassis.pl modules (PATH, or FUNSUITE_CASSIS_TEST_PERL), the third_party/cassis clone and
    meme/fimo (PATH or FUNSUITE_MEME_DIR).
    """
    if os.environ.get("FUNSUITE_ICSBGC_REAL_CASSIS") != "1":
        pytest.skip("set FUNSUITE_ICSBGC_REAL_CASSIS=1 to run the real cassis.pl (minutes)")
    gbff = Path("data/genomes/GCF_000002655.1/GCF_000002655.1.gbff")
    if not gbff.is_file() or not check_icsbgc_assets():
        pytest.skip("GCF_000002655.1.gbff or the ICS BGC assets are not available")
    test_perl = os.environ.get("FUNSUITE_CASSIS_TEST_PERL")
    if test_perl:
        monkeypatch.setenv("PATH", os.pathsep.join([str(Path(test_perl).parent), os.environ.get("PATH", "")]))
    missing = verify_icsbgc_dependencies()
    if missing:
        pytest.skip("CASSIS stack not ready: " + "; ".join(missing))

    chromosome = next(r for r in SeqIO.parse(gbff, "genbank") if r.id == "NC_007198.1")
    genome_dir = _genome_dir(tmp_path, chromosome, "NC_007198.1")

    res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", cpus=os.cpu_count() or 2)

    rows = _summary_rows(res, "NC_007198.1")
    xan = next(r for r in rows if r["anchor_locus_tag"] == "AFUA_5G02660")
    assert xan["boundary_method"].startswith("upstream:cassis@")
    assert int(xan["gene_count"]) > 1
    assert xan["boundary_start_gene"] != xan["boundary_end_gene"]
    assert xan["boundary_motif"] and int(xan["cassis_predictions"]) >= 1
    assert int(xan["start"]) <= int(xan["end"])
    work = res / CASSIS_WORK_DIR_NAME
    assert (work / "AFUA_5G02660" / "CLUSTER" / "AFUA_5G02660_all_predictions.csv").is_file()
    manifest = json.loads((work / "NC_007198.1_cassis_runs.json").read_text(encoding="utf-8"))
    assert all(run["returncode"] == 0 for run in manifest["runs"])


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
    assert cluster.anchor_locus_tags == ["L1"]
    assert cluster.boundary_note is None and cluster.co_anchors == []


# ------------------------------------------------------------------------------
# Consolidation parser
# ------------------------------------------------------------------------------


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
                    "start": 3001,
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
    assert raw[0].score == 300.0
    assert raw[0].method == "upstream:pyhmmer-PF05141@0.0.0"  # the anchor scan produced it
    assert raw[0].metadata["anchor_method"] == "upstream:pyhmmer-PF05141@0.0.0"
    assert raw[0].metadata["boundary_method"] == "not_computed"
    assert raw[0].metadata["boundary_rule"] is None
    assert raw[0].metadata["boundary_note"] is None
    assert "prediction_method" not in raw[0].metadata


def test_consolidation_parser_reads_a_cassis_delimited_locus(tmp_path: Path) -> None:
    record = {
        "sample": "s",
        "cluster_id": "ics_cluster_01",
        "contig": "contig_1",
        "start": 1001,
        "end": 7500,
        "length_bp": 6500,
        "anchor_locus_tag": "gene2",
        "anchor_protein_id": "prot_gene2",
        "anchor_score": 300.0,
        "anchor_evalue": 1e-60,
        "anchor_method": "upstream:pyhmmer-PF05141@0.0.0",
        "boundary_start_gene": "gene1",
        "boundary_end_gene": "gene3",
        "boundary_method": "upstream:cassis@aacb854",
        "boundary_motif": "+3_-0",
        "boundary_motif_score": 0.012,
        "cassis_predictions": 1,
        "boundary_note": None,
        "co_anchor_locus_tags": ["gene3"],
        "gene_count": 3,
        "gene_locus_tags": ["gene1", "gene2", "gene3"],
        "gbk_file": "s_ics_cluster_01.gbk",
    }
    json_dir = tmp_path / "json" / "icsbgc"
    json_dir.mkdir(parents=True)
    (json_dir / "s_ics_summary.json").write_text(json.dumps([record]), encoding="utf-8")

    tsv_dir = tmp_path / "tsv" / "icsbgc"
    tsv_dir.mkdir(parents=True)
    with open(tsv_dir / "s_ics_summary.tsv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(SUMMARY_FIELDNAMES), delimiter="\t")
        writer.writeheader()
        writer.writerow(
            {
                key: ",".join(value) if isinstance(value, list) else ("" if value is None else value)
                for key, value in record.items()
            }
        )

    for tool_dir in (json_dir, tsv_dir):
        raw = ICSBGCParser().parse(tool_dir, "s")
        assert len(raw) == 1, tool_dir
        bgc = raw[0]
        assert (bgc.start, bgc.end) == (1001, 7500)
        assert bgc.method == "upstream:cassis@aacb854"
        assert bgc.core_genes == ["gene2", "gene3"]
        assert bgc.all_genes == ["gene1", "gene2", "gene3"]
        assert bgc.raw_class == "Isocyanide" and bgc.score == 300.0
        meta = bgc.metadata
        assert meta["boundary_method"] == "upstream:cassis@aacb854"
        assert meta["boundary_rule"] == BOUNDARY_RULE
        assert (meta["boundary_start_gene"], meta["boundary_end_gene"]) == ("gene1", "gene3")
        assert (meta["boundary_motif"], meta["boundary_motif_score"], meta["cassis_predictions"]) == (
            "+3_-0",
            0.012,
            1,
        )
        assert meta["boundary_note"] is None
        assert meta["co_anchor_locus_tags"] == ["gene3"] and meta["gene_count"] == 3
        assert meta["anchor_evalue"] == 1e-60


# ------------------------------------------------------------------------------
# CASSIS once per anchor gene (T260, decision 35)
# ------------------------------------------------------------------------------


def _five_gene_antismash(
    tmp_path: Path, *, predictions: bool = True, record_id: str = "contig_1", best_is_dropped: bool = False
) -> Path:
    """antiSMASH (`full`) on :func:`_make_five_gene_record`: gene3 is a core gene (an ICS-TauD fusion, rule
    `isocyanide`) and antiSMASH keeps its CASSIS prediction gene2..gene4 (3 genes) in its region. That is its best
    prediction and an alternative is gene3 alone; or, with ``best_is_dropped`` (as for xanthocillin's AFUA_5G02660 on
    Af293 chromosome 5), the best one is gene3..gene4 (2 genes), which antiSMASH drops for the alternative that contains
    it. Each prediction carries antiSMASH's gene count (``genes``), as antiSMASH 8.0.4 writes it."""
    from antismash_cassis_testkit import antismash_report, cassis_record, cassis_subregion, cds_feature

    features = [cds_feature(f"gene{index}", index * 2000, index * 2000 + 1000, core=index == 3) for index in range(1, 6)]
    kept = cassis_subregion(
        "gene3", 4000, 9000, "gene2", "gene4", motif_score="1.2e+01", best=not best_is_dropped, genes=3
    )
    other = (
        cassis_subregion("gene3", 6000, 9000, "gene3", "gene4", motif_left="+07_-09", motif_score="7.3e+03", genes=2)
        if best_is_dropped
        else cassis_subregion("gene3", 6000, 7000, "gene3", "gene3", best=False, genes=1)
    )
    subregions = ([other, kept] if best_is_dropped else [kept, other]) if predictions else []
    record = cassis_record(record_id, features, subregions, kept=[(4000, 9000, "gene3")] if predictions else None)
    return antismash_report(tmp_path / "results" / "five" / "antismash", [record], name="five")


def _ics_scan(*tags: str):
    def fake_scan(genome_data: GenomeData, hmm_path: Path, evalue_threshold: float) -> list:
        return [
            ICSAnchorHit(cds=next(c for c in genome_data.all_cds if c.locus_tag == tag), score=300.0, evalue=1e-60)
            for tag in tags
        ]

    return fake_scan


@pytest.mark.parametrize("best_is_dropped", [False, True])
def test_run_icsbgc_takes_antismash_cassis_borders_for_an_antismash_core_gene(tmp_path: Path, best_is_dropped: bool) -> None:
    """Decision 35: the ICS anchor antiSMASH's CASSIS already delimited is not given to cassis.pl; its locus takes the
    prediction with the most genes (T369, decision 42), even when antiSMASH ranks a smaller one first, a deviation
    from Fungal_ICSBGCs it records. The other anchor runs as before."""
    from funsuite_bgc_np.consolidation.parsers.icsbgc import BOUNDARY_RULE_ANTISMASH, MOTIF_SCORE_TYPE_ANTISMASH

    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    antismash_dir = _five_gene_antismash(tmp_path, best_is_dropped=best_is_dropped)
    calls: list[dict] = []
    rows = {"gene5": ["+1_-0\t2.0e-002\t4\t5\tgene4\tgene5\t2\n"]}
    reporter = PipelineReporter(tmp_path / "logs")
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, rows)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3", "gene5")),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir, reporter=reporter)
    reporter.close()

    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["gene5"]
    by_anchor = {row["anchor_locus_tag"]: row for row in _summary_rows(res, "five")}
    ics = by_anchor["gene3"]
    # antiSMASH's [4000:9000] is 4001-9000, gene2..gene4.
    assert (ics["start"], ics["end"], ics["boundary_start_gene"], ics["boundary_end_gene"]) == ("4001", "9000", "gene2", "gene4")
    assert ics["boundary_method"] == "upstream:antismash-cassis@8.0.4"
    assert (ics["boundary_motif"], ics["boundary_motif_score"], ics["cassis_predictions"]) == ("+03_-04", "12.0", "2")
    rank = "rank 2 in antiSMASH's order" if best_is_dropped else "its best (most abundant)"
    assert ics["boundary_note"].startswith(
        "borders from antiSMASH's own CASSIS (upstream:antismash-cassis@8.0.4): of its 2 prediction(s) for this "
        f"antiSMASH core gene, the one with the most genes (3 genes; {rank}; kept in antiSMASH's region), kept by "
        "FunSuite's rule funsuite-heuristic:most-genes (decision 42), not by antiSMASH's ranking"
    )
    assert "deviate from it" in ics["boundary_note"] and "decision 35" in ics["boundary_note"]
    assert (ics["boundary_selection"], ics["boundary_rank"]) == (
        "funsuite-heuristic:most-genes",
        "2" if best_is_dropped else "1",
    )
    # cassis.pl's locus: upstream's first row, no FunSuite rule.
    assert (by_anchor["gene5"]["boundary_selection"], by_anchor["gene5"]["boundary_rank"]) == ("", "1")
    assert ics["gene_locus_tags"] == "gene2,gene3,gene4"
    assert by_anchor["gene5"]["boundary_method"] == "upstream:cassis@aacb854"
    assert (by_anchor["gene5"]["boundary_start_gene"], by_anchor["gene5"]["boundary_end_gene"]) == ("gene4", "gene5")

    work = load_cassis_manifest(res / CASSIS_WORK_DIR_NAME)
    assert [run["anchor"] for run in work["runs"]] == ["gene5"]
    assert [entry["anchor"] for entry in work["skipped_anchors"]] == ["gene3"]
    manifest = load_icsbgc_manifest(res)
    assert manifest["skipped_anchors"] == work["skipped_anchors"]
    assert manifest["antismash_cassis"]["method"] == "upstream:antismash-cassis@8.0.4"
    assert manifest["loci_by_boundary_method"] == {
        "upstream:antismash-cassis@8.0.4": 1,
        "upstream:cassis@aacb854": 1,
    }
    assert list(manifest["options"]["antismash_cassis_reports"]) == ["five.json"]
    assert manifest["options"]["antismash_cassis_selection"] == "funsuite-heuristic:most-genes"
    log = "\n".join(path.read_text(encoding="utf-8") for path in (tmp_path / "logs").rglob("*.log"))
    assert "1 delimited by cassis.pl, 1 by antiSMASH's CASSIS, 0 anchor-only" in log

    raw = {bgc.core_genes[0]: bgc for bgc in ICSBGCParser().parse(res, "five")}
    assert raw["gene3"].method == "upstream:antismash-cassis@8.0.4"
    assert (raw["gene3"].start, raw["gene3"].end) == (4001, 9000)
    assert raw["gene3"].metadata["boundary_rule"] == BOUNDARY_RULE_ANTISMASH
    assert raw["gene3"].metadata["boundary_motif_score_type"] == MOTIF_SCORE_TYPE_ANTISMASH
    assert (raw["gene3"].metadata["boundary_selection"], raw["gene3"].metadata["boundary_rank"]) == (
        "funsuite-heuristic:most-genes",
        2 if best_is_dropped else 1,
    )
    assert raw["gene5"].metadata["boundary_rule"] == BOUNDARY_RULE
    assert (raw["gene5"].metadata["boundary_selection"], raw["gene5"].metadata["boundary_rank"]) == (None, 1)
    parser = ICSBGCParser()
    parser.parse(res, "five")
    assert any(note.startswith("anchor gene3: cassis.pl not run (delimited_by_antismash_cassis)") for note in parser.run_notes())

    # The same antiSMASH output: reused. Another antiSMASH report: the loci are made again.
    with patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as prep, _same_pfam(tmp_path):
        run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir)
    prep.assert_not_called()
    (antismash_dir / "five.json").write_text(
        (antismash_dir / "five.json").read_text(encoding="utf-8").replace("8.0.4", "8.0.5"), encoding="utf-8"
    )
    with patch("funsuite_bgc_np.icsbgc.prepare_icsbgc", side_effect=RuntimeError("rerun")), pytest.raises(RuntimeError, match="rerun"):
        run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir)


def test_an_antismash_core_gene_antismash_predicted_nothing_for_keeps_the_anchor_only_locus(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    antismash_dir = _five_gene_antismash(tmp_path, predictions=False)
    calls: list[dict] = []
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir)
    assert calls == []  # no second CASSIS run, even though the first predicted nothing
    (row,) = _summary_rows(res, "five")
    assert (row["boundary_method"], row["start"], row["end"]) == (BOUNDARY_NOT_COMPUTED, "6001", "7000")
    assert "predicted no subregion for it; cassis.pl is not run on it a second time" in row["boundary_note"]
    assert load_icsbgc_manifest(res)["skipped_anchors"][0]["antismash_predictions"] == 0


@pytest.mark.parametrize(
    ("record_id", "start0", "end0", "expected"),
    [
        ("contig_2", 4000, 9000, "lie on record contig_2, not on contig_1"),
        ("contig_1", 8000, 11000, "does not hold its CDS (6001-7000)"),
    ],
)
def test_antismash_borders_that_do_not_hold_the_anchor_keep_the_anchor_only_locus(
    record_id: str, start0: int, end0: int, expected: str
) -> None:
    from funsuite_bgc_np.consolidation.parsers.antismash import AntismashCassisPrediction
    from funsuite_bgc_np.icsbgc import AntismashCassisBorder

    gdata = GenomeData("five", {"contig_1": _make_five_gene_record()}, {}, [])
    for feature in _make_five_gene_record().features:
        if feature.type == "CDS":
            tag = feature.qualifiers["locus_tag"][0]
            cds = _cds(tag, int(feature.location.start), int(feature.location.end))
            gdata.all_cds.append(cds)
            gdata.cds_by_contig.setdefault("contig_1", []).append(cds)
    prediction = AntismashCassisPrediction(record_id, "gene3", start0 + 1, end0, "geneX", "geneY", True, {})
    cassis = CassisBoundaries(
        Path("boundaries"), BOUNDARY_NOT_COMPUTED, {}, {}, {},
        antismash={"gene3": AntismashCassisBorder(prediction, 1, "upstream:antismash-cassis@8.0.4")},
    )
    (locus,) = predict_ics_clusters(gdata, [_hit(gdata, "gene3")], cassis=cassis)
    assert locus.boundary_method == BOUNDARY_NOT_COMPUTED and expected in locus.boundary_note
    assert (locus.cluster_start, locus.cluster_end, locus.cassis_predictions) == (6000, 7000, 1)


# ------------------------------------------------------------------------------
# The CASSIS prediction with the most genes (T369, decision 42)
# ------------------------------------------------------------------------------


def _antismash_prediction(start: int, end: int, genes: object = None, *, kept: bool = True, **metadata: object):
    """One prediction of antiSMASH's CASSIS for gene3, 1-based; ``genes`` is antiSMASH's gene count (left out when
    ``None`` is not wanted as a value: pass ``metadata`` instead)."""
    from funsuite_bgc_np.consolidation.parsers.antismash import AntismashCassisPrediction

    meta = {"genes": genes, **metadata} if genes is not None else dict(metadata)
    return AntismashCassisPrediction("contig_1", "gene3", start, end, f"L{start}", f"R{end}", kept, meta)


@pytest.mark.parametrize(
    ("counts", "kept", "expected_rank"),
    [
        # Xanthocillin on Af293 chromosome 5: the best (2 genes) is the one antiSMASH drops; its alternative has 8.
        ([2, 8], [False, True], 2),
        # The best already has the most genes: nothing changes.
        ([8, 2], [True, False], 1),
        # Two predictions antiSMASH kept: T260 took the first kept, the rule takes the one with more genes.
        ([2, 3], [True, True], 2),
        # Equal counts: the first in antiSMASH's order, kept in its region or not.
        ([4, 4, 3], [False, True, True], 1),
        ([3, 5, 5], [True, True, True], 2),
        # A count antiSMASH wrote as text is the number it spells.
        (["7", 5], [True, True], 1),
    ],
)
def test_antismash_cassis_border_keeps_the_prediction_with_the_most_genes(
    counts: list[object], kept: list[bool], expected_rank: int
) -> None:
    from funsuite_bgc_np.icsbgc import antismash_cassis_border

    predictions = [
        _antismash_prediction(1000 * index, 1000 * index + 500, count, kept=flag)
        for index, (count, flag) in enumerate(zip(counts, kept, strict=True), start=1)
    ]
    border = antismash_cassis_border(predictions, "upstream:antismash-cassis@8.0.4")
    assert border.prediction is predictions[expected_rank - 1]
    assert (border.rank, border.gene_count, border.predictions_total, border.problem) == (
        expected_rank,
        int(counts[expected_rank - 1]),
        len(counts),
        None,
    )


@pytest.mark.parametrize("bad", ["missing", None, "many", True, 2.5])
def test_a_prediction_antismash_counted_no_genes_for_keeps_the_anchor_only_locus(bad: object) -> None:
    """The rule needs every count antiSMASH wrote: without one nothing is guessed, and the locus says why."""
    from funsuite_bgc_np.icsbgc import antismash_cassis_border

    second = (
        _antismash_prediction(4001, 9000) if bad == "missing" else _antismash_prediction(4001, 9000, **{"genes": bad})
    )
    predictions = [_antismash_prediction(6001, 7000, 1), second]
    border = antismash_cassis_border(predictions, "upstream:antismash-cassis@8.0.4")
    assert border.problem is not None and "prediction(s) 2 of the 2" in border.problem
    assert "funsuite-heuristic:most-genes" in border.problem and border.gene_count is None

    gdata = GenomeData("five", {"contig_1": _make_five_gene_record()}, {}, [])
    for feature in _make_five_gene_record().features:
        if feature.type == "CDS":
            cds = _cds(feature.qualifiers["locus_tag"][0], int(feature.location.start), int(feature.location.end))
            gdata.all_cds.append(cds)
            gdata.cds_by_contig.setdefault("contig_1", []).append(cds)
    cassis = CassisBoundaries(Path("boundaries"), BOUNDARY_NOT_COMPUTED, {}, {}, {}, antismash={"gene3": border})
    (locus,) = predict_ics_clusters(gdata, [_hit(gdata, "gene3")], cassis=cassis)
    assert (locus.boundary_method, locus.boundary_note) == (BOUNDARY_NOT_COMPUTED, border.problem)
    assert (locus.cluster_start, locus.cluster_end, locus.cassis_predictions) == (6000, 7000, 2)
    assert (locus.boundary_selection, locus.boundary_rank) == (None, None)


def test_run_icsbgc_takes_the_antismash_prediction_with_the_most_genes_not_the_first_kept(tmp_path: Path) -> None:
    """antiSMASH keeps two predictions of gene3 that neither contains (gene2..gene3, its best, and gene3..gene5): T260
    took the first kept, T369 the one with more genes. An output made with T260's rule is not reused."""
    from antismash_cassis_testkit import antismash_report, cassis_record, cassis_subregion, cds_feature

    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    features = [cds_feature(f"gene{index}", index * 2000, index * 2000 + 1000, core=index == 3) for index in range(1, 6)]
    subregions = [
        cassis_subregion("gene3", 4000, 7000, "gene2", "gene3", genes=2),
        cassis_subregion("gene3", 6000, 11000, "gene3", "gene5", best=False, motif_score="3.4e+01", genes=3),
    ]
    record = cassis_record("contig_1", features, subregions, kept=[(4000, 7000, "gene3"), (6000, 11000, "gene3")])
    antismash_dir = antismash_report(tmp_path / "results" / "five" / "antismash", [record], name="five")
    calls: list[dict] = []
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir)
    assert calls == []
    (row,) = _summary_rows(res, "five")
    assert (row["start"], row["end"], row["boundary_start_gene"], row["boundary_end_gene"]) == (
        "6001",
        "11000",
        "gene3",
        "gene5",
    )
    assert (row["gene_count"], row["cassis_predictions"], row["boundary_rank"]) == ("3", "2", "2")
    assert row["boundary_selection"] == "funsuite-heuristic:most-genes"
    assert "(3 genes; rank 2 in antiSMASH's order; kept in antiSMASH's region)" in row["boundary_note"]
    assert row["boundary_motif_score"] == "34.0"

    # The output of a run that took antiSMASH's first kept prediction (T260: no selection rule in its options) is
    # made again.
    manifest_path = res / ICSBGC_RUN_MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    del manifest["options"]["antismash_cassis_selection"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with patch("funsuite_bgc_np.icsbgc.prepare_icsbgc", side_effect=RuntimeError("rerun")), pytest.raises(
        RuntimeError, match="rerun"
    ):
        run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir)


def test_the_selection_rule_is_a_run_option_only_when_an_antismash_output_is_read() -> None:
    reports = {"five.json": "0" * 64}
    assert "antismash_cassis_selection" not in icsbgc_run_options(skip_cassis=False, evalue_threshold=1e-4)
    assert "antismash_cassis_selection" not in icsbgc_run_options(
        skip_cassis=True, evalue_threshold=1e-4, antismash_reports=reports
    )
    assert (
        icsbgc_run_options(skip_cassis=False, evalue_threshold=1e-4, antismash_reports=reports)[
            "antismash_cassis_selection"
        ]
        == "funsuite-heuristic:most-genes"
    )


def test_the_summary_records_the_selection_beside_the_number_of_predictions() -> None:
    columns = list(SUMMARY_FIELDNAMES)
    assert columns.index("boundary_selection") == columns.index("cassis_predictions") + 1
    assert columns.index("boundary_rank") == columns.index("boundary_selection") + 1


def test_skip_cassis_reads_no_antismash_output_and_a_named_one_must_hold_a_report(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    with patch("funsuite_bgc_np.icsbgc.check_icsbgc_assets", return_value=True), patch(
        "funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", skip_cassis=True, antismash_dir=tmp_path / "nowhere")
    assert load_icsbgc_manifest(res)["options"]["antismash_cassis_reports"] is None
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError, match="no antiSMASH JSON report"):
        run_icsbgc(genome_dir, output_dir=tmp_path / "results", antismash_dir=tmp_path / "empty")


# ------------------------------------------------------------------------------
# An anchor both icsbgc and standalone CASSIS list (T321, decision 42)
# ------------------------------------------------------------------------------

#: cassis.pl's first-row border for the ICS anchor gene3 of :func:`_make_five_gene_record`, and for gene5.
_STANDALONE_ROWS = {
    "gene3": ["+3_-1\t7.7e-003\t2\t4\tgene2\tgene4\t3\n", "+5_-2\t9.1e-002\t3\t3\tgene3\tgene3\t1\n"],
    "gene5": ["+1_-0\t2.0e-002\t4\t5\tgene4\tgene5\t2\n"],
}


def _anchors_run(calls: list[dict]) -> list[str]:
    return [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls]


def _standalone_cassis(genome_dir: Path, tmp_path: Path, calls: list[dict], anchors=("gene3",), **options) -> Path:
    """`funsuite cassis` on the sample with the anchors given (its default cut-offs, Fungal_ICSBGCs' unless told
    otherwise): the run icsbgc reads."""
    from funsuite_bgc_np.cassis import run_cassis

    with _ready_cassis_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, _STANDALONE_ROWS)
    ):
        return run_cassis(genome_dir, output_dir=tmp_path / "results", anchors=list(anchors), **options)


def test_icsbgc_reads_the_standalone_cassis_run_instead_of_running_cassis_pl_twice(tmp_path: Path) -> None:
    """Decision 42 (option A): the ICS anchor gene3 that standalone CASSIS already gave to cassis.pl, with the same
    input and cut-offs, is not given to cassis.pl again; icsbgc reads that run's table with its first-row rule, so its
    loci and summary are those of a run that delimited gene3 itself, and the skip is recorded."""
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    calls: list[dict] = []
    standalone = _standalone_cassis(genome_dir, tmp_path, calls)
    assert standalone == tmp_path / "results" / "five" / "cassis" and _anchors_run(calls) == ["gene3"]

    # Base: no standalone run named, icsbgc runs cassis.pl on both anchors itself (in its own output tree).
    base_calls: list[dict] = []
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(base_calls, _STANDALONE_ROWS)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3", "gene5")),
    ):
        base = run_icsbgc(genome_dir, output_dir=tmp_path / "base")
    assert _anchors_run(base_calls) == ["gene3", "gene5"]

    reporter = PipelineReporter(tmp_path / "logs")
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, _STANDALONE_ROWS)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3", "gene5")),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", standalone_cassis_dir=standalone, reporter=reporter)
    reporter.close()

    # cassis.pl ran once per anchor gene in the sample: gene3 by standalone CASSIS, gene5 by icsbgc.
    assert _anchors_run(calls) == ["gene3", "gene5"]
    # The loci and the summary are the base's, byte for byte.
    assert (res / "five_ics_summary.json").read_bytes() == (base / "five_ics_summary.json").read_bytes()
    assert (res / "five_ics_summary.tsv").read_bytes() == (base / "five_ics_summary.tsv").read_bytes()
    by_anchor = {row["anchor_locus_tag"]: row for row in _summary_rows(res, "five")}
    ics = by_anchor["gene3"]
    assert (ics["boundary_start_gene"], ics["boundary_end_gene"], ics["boundary_method"]) == (
        "gene2",
        "gene4",
        "upstream:cassis@aacb854",
    )
    assert (ics["boundary_motif"], ics["cassis_predictions"], ics["boundary_note"]) == ("+3_-1", "2", "")
    assert ics["gene_locus_tags"] == "gene2,gene3,gene4"

    work = load_cassis_manifest(res / CASSIS_WORK_DIR_NAME)
    assert [run["anchor"] for run in work["runs"]] == ["gene5"]
    (entry,) = work["skipped_anchors"]
    assert entry == {
        "anchor": "gene3",
        "reason": "delimited_by_standalone_cassis",
        "standalone_cassis_dir": str(standalone),
        "standalone_manifest": "five_cassis_runs.json",
        "standalone_method": "upstream:cassis@aacb854",
        "standalone_predictions_csv": "gene3/CLUSTER/gene3_all_predictions.csv",
        "standalone_log": "gene3/cassis.log",
    }
    record = work["standalone_cassis"]
    assert (record["directory"], record["manifest"], record["reused_anchors"], record["not_reused"]) == (
        str(standalone),
        "five_cassis_runs.json",
        ["gene3"],
        None,
    )
    manifest = load_icsbgc_manifest(res)
    assert manifest["skipped_anchors"] == work["skipped_anchors"]
    assert manifest["standalone_cassis"] == record
    assert manifest["loci_by_boundary_method"] == {"upstream:cassis@aacb854": 2}
    assert list(manifest["options"]["standalone_cassis_run"]) == ["five_cassis_runs.json"]
    assert "standalone_cassis_run" not in load_icsbgc_manifest(base)["options"]
    log = "\n".join(path.read_text(encoding="utf-8") for path in (tmp_path / "logs").rglob("*.log"))
    assert "cassis.pl skips anchor gene3: cassis.pl not run (delimited_by_standalone_cassis)" in log
    assert "1 skipped: 1 delimited by the standalone CASSIS run" in log

    raw = {bgc.core_genes[0]: bgc for bgc in ICSBGCParser().parse(res, "five")}
    assert raw["gene3"].metadata["boundary_rule"] == BOUNDARY_RULE
    assert (raw["gene3"].start, raw["gene3"].end) == (4001, 9000)
    parser = ICSBGCParser()
    parser.parse(res, "five")
    (note,) = [note for note in parser.run_notes() if note.startswith("anchor gene3")]
    assert note == (
        "anchor gene3: cassis.pl not run (delimited_by_standalone_cassis): the standalone CASSIS run of this sample "
        "(cassis/, upstream:cassis@aacb854) already ran cassis.pl on it with the same input and cut-offs; its "
        "prediction table cassis/gene3/CLUSTER/gene3_all_predictions.csv is read instead; CASSIS runs once per "
        "anchor gene"
    )

    # The same standalone run: reused. Standalone CASSIS run again (another anchor added): icsbgc makes its loci again
    # from the new run, still without running cassis.pl on gene3 or gene5 a second time.
    with patch("funsuite_bgc_np.icsbgc.prepare_icsbgc") as prep, _same_pfam(tmp_path):
        run_icsbgc(genome_dir, output_dir=tmp_path / "results", standalone_cassis_dir=standalone)
    prep.assert_not_called()
    _standalone_cassis(genome_dir, tmp_path, calls, anchors=("gene3", "gene1"))
    assert _anchors_run(calls)[2:] == ["gene3", "gene1"]
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, _STANDALONE_ROWS)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3", "gene5")),
    ):
        run_icsbgc(genome_dir, output_dir=tmp_path / "results", standalone_cassis_dir=standalone)
    assert _anchors_run(calls)[4:] == []
    refreshed = load_cassis_manifest(res / CASSIS_WORK_DIR_NAME)["standalone_cassis"]
    assert refreshed["manifest_sha256"] != record["manifest_sha256"]
    assert load_icsbgc_manifest(res)["standalone_cassis"] == refreshed
    assert (res / "five_ics_summary.json").read_bytes() == (base / "five_ics_summary.json").read_bytes()


def test_an_anchor_the_standalone_run_found_nothing_for_is_not_run_again(tmp_path: Path) -> None:
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    calls: list[dict] = []
    from funsuite_bgc_np.cassis import run_cassis

    with _ready_cassis_environment(tmp_path), patch(
        "funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, write_table=False)
    ):
        standalone = run_cassis(genome_dir, output_dir=tmp_path / "results", anchors=["gene3"])
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", standalone_cassis_dir=standalone)
    assert _anchors_run(calls) == ["gene3"]  # the standalone run's only
    (row,) = _summary_rows(res, "five")
    assert (row["boundary_method"], row["start"], row["end"]) == (BOUNDARY_NOT_COMPUTED, "6001", "7000")
    assert row["boundary_note"].startswith(
        "cassis.pl wrote no prediction table for gene3 in the standalone CASSIS run cassis/"
    )
    assert "not run a second time (CASSIS once per anchor gene, decision 42)" in row["boundary_note"]
    assert load_icsbgc_manifest(res)["skipped_anchors"][0]["standalone_predictions_csv"] is None


def test_a_standalone_run_with_other_cut_offs_is_not_read_and_says_why(tmp_path: Path) -> None:
    """Decision 42 takes a table only from a run with the same cut-offs: one made with others answered another
    question, so icsbgc runs cassis.pl with Fungal_ICSBGCs' own and records why it did not read that run."""
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    calls: list[dict] = []
    standalone = _standalone_cassis(genome_dir, tmp_path, calls, frequency=20)
    reporter = PipelineReporter(tmp_path / "logs")
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, _STANDALONE_ROWS)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")),
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "results", standalone_cassis_dir=standalone, reporter=reporter)
    reporter.close()
    assert _anchors_run(calls) == ["gene3", "gene3"]
    assert "--frequency" in calls[1]["cmd"] and calls[1]["cmd"][calls[1]["cmd"].index("--frequency") + 1] == "14"
    record = load_icsbgc_manifest(res)["standalone_cassis"]
    assert record["reused_anchors"] == [] and "'frequency': 20" in record["not_reused"]
    assert "'frequency': 14" in record["not_reused"] and load_icsbgc_manifest(res)["skipped_anchors"] == []
    log = "\n".join(path.read_text(encoding="utf-8") for path in (tmp_path / "logs").rglob("*.log"))
    assert f"Not reading the standalone CASSIS run in {standalone}: its cut-offs" in log


def test_antismash_cassis_comes_first_for_an_anchor_both_list(tmp_path: Path) -> None:
    """An antiSMASH core gene antiSMASH's CASSIS delimited keeps antiSMASH's borders (decision 35) even when a
    standalone CASSIS run made without the antiSMASH output also ran cassis.pl on it."""
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    antismash_dir = _five_gene_antismash(tmp_path)
    calls: list[dict] = []
    standalone = _standalone_cassis(genome_dir, tmp_path, calls, anchors=("gene3", "gene5"))
    with (
        _ready_cassis_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls, _STANDALONE_ROWS)),
        patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3", "gene5")),
    ):
        res = run_icsbgc(
            genome_dir, output_dir=tmp_path / "results", antismash_dir=antismash_dir, standalone_cassis_dir=standalone
        )
    assert _anchors_run(calls) == ["gene3", "gene5"]  # standalone CASSIS's; icsbgc ran none
    skipped = {entry["anchor"]: entry["reason"] for entry in load_icsbgc_manifest(res)["skipped_anchors"]}
    assert skipped == {"gene3": "delimited_by_antismash_cassis", "gene5": "delimited_by_standalone_cassis"}
    by_anchor = {row["anchor_locus_tag"]: row for row in _summary_rows(res, "five")}
    assert by_anchor["gene3"]["boundary_method"] == "upstream:antismash-cassis@8.0.4"
    assert (by_anchor["gene5"]["boundary_method"], by_anchor["gene5"]["boundary_start_gene"]) == (
        "upstream:cassis@aacb854",
        "gene4",
    )
    # icsbgc ran cassis.pl on no anchor: its own manifest has no annotation, the borders come from standalone's.
    assert load_cassis_manifest(res / CASSIS_WORK_DIR_NAME)["annotation_file"] is None


def test_a_named_standalone_run_that_is_missing_or_unfinished_stops_icsbgc(tmp_path: Path) -> None:
    """The run is named only when the order says it is done: a missing or unfinished one is an error, never a second
    cassis.pl run, and a run made on another input is not this sample's."""
    genome_dir = _genome_dir(tmp_path, _make_five_gene_record(), "five")
    calls: list[dict] = []

    def run(standalone: Path):
        with (
            _ready_cassis_environment(tmp_path),
            patch("funsuite_bgc_np.cassis.run_process", side_effect=_fake_cassis_run(calls)),
            patch("funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")),
        ):
            return run_icsbgc(genome_dir, output_dir=tmp_path / "results", standalone_cassis_dir=standalone)

    with pytest.raises(FileNotFoundError, match="does not exist: icsbgc was told that standalone CASSIS ran"):
        run(tmp_path / "results" / "five" / "cassis")
    (tmp_path / "results" / "five" / "cassis").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="holds no readable cassis.pl run manifest"):
        run(tmp_path / "results" / "five" / "cassis")
    standalone = _standalone_cassis(genome_dir, tmp_path, [])
    manifest_file = standalone / "five_cassis_runs.json"
    finished = json.loads(manifest_file.read_text(encoding="utf-8"))
    failed = {**finished, "runs": [{**finished["runs"][0], "returncode": 1}]}
    manifest_file.write_text(json.dumps(failed), encoding="utf-8")
    with pytest.raises(RuntimeError, match="records an unfinished run"):
        run(standalone)
    manifest_file.write_text(json.dumps({**finished, "input": "/elsewhere/genome"}), encoding="utf-8")
    with pytest.raises(ValueError, match="read /elsewhere/genome, not .*: it is not this sample's run"):
        run(standalone)
    manifest_file.write_text(json.dumps(finished), encoding="utf-8")
    (standalone / "gene3" / "CLUSTER" / "gene3_all_predictions.csv").unlink()
    with pytest.raises(FileNotFoundError, match="records the prediction table gene3/CLUSTER/gene3_all_predictions.csv"):
        run(standalone)
    assert calls == []
    # --skip-cassis reads no standalone run at all.
    with patch("funsuite_bgc_np.icsbgc.check_icsbgc_assets", return_value=True), patch(
        "funsuite_bgc_np.icsbgc.find_ics_anchors", side_effect=_ics_scan("gene3")
    ):
        res = run_icsbgc(genome_dir, output_dir=tmp_path / "scan", skip_cassis=True, standalone_cassis_dir=tmp_path / "x")
    assert "standalone_cassis_run" not in load_icsbgc_manifest(res)["options"]
    assert icsbgc_options_from_kwargs({"standalone_cassis_dir": "d"}) == {"standalone_cassis_dir": "d"}
