"""CASSIS (upstream ``cassis.pl`` wrapper, T32) and SMIPS (still disabled, T35).

The wrapper in ``funsuite_bgc_np.cassis`` prepares the two upstream input files, converts
the options to the spellings ``cassis.pl`` validates, runs the driver once per anchor and
records the runs; the tests pin those contracts with the subprocess mocked. One test runs
the real ``cassis.pl`` (steps 0-3, no MEME/FIMO) on generated inputs and is skipped unless a
perl with every module the driver imports is available. SMIPS keeps its disabled contract
and the reference transliteration of ``smips.pl``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cassis import (
    ANNOTATION_FILE_NAME,
    CASSIS_PERL_MODULES,
    GENOME_FILE_NAME,
    SMIPS_NOT_WRAPPED_MESSAGE,
    CassisGene,
    CASSISTool,
    SMIPSTool,
    bootstrap_cassis,
    build_cassis_command,
    cassis_assets_dir,
    cassis_manifest_path,
    check_cassis_assets,
    check_cassis_perl_modules,
    classify_smips_anchor,
    find_meme_binaries,
    format_fimo_pvalue,
    format_meme_evalue,
    frequency_cutoff_percent,
    get_packaged_cassis_dir,
    is_cassis_complete,
    load_cassis_manifest,
    meme_bin_dir,
    perl_executable,
    prepare_cassis,
    prepare_smips,
    read_anchors_file,
    read_cassis_inputs,
    resolve_anchors,
    run_cassis,
    run_smips,
    upstream_cassis_meme_script,
    upstream_cassis_script,
    upstream_smips_script,
    validate_gap_length,
    verify_cassis_dependencies,
    verify_smips_dependencies,
    write_cassis_annotation,
    write_cassis_genome,
)
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import check_tool_health

REPO_ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_SMIPS = REPO_ROOT / "third_party" / "smips" / "smips.pl"
FAKE_MEME = {"meme": "/opt/funsuite-meme/bin/meme", "fimo": "/opt/funsuite-meme/bin/fimo"}


# ------------------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------------------


def _fake_clone(tmp_path: Path) -> Path:
    clone = tmp_path / "third_party" / "cassis"
    clone.mkdir(parents=True, exist_ok=True)
    (clone / "cassis.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    (clone / "cassis_meme.pl").write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    return clone / "cassis.pl"


def _ready_environment(tmp_path: Path) -> ExitStack:
    """Patch every pre-flight lookup of the wrapper to a ready state (nothing on disk)."""
    script = _fake_clone(tmp_path)
    stack = ExitStack()
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=script)
    )
    stack.enter_context(
        patch(
            "funsuite_bgc_np.cassis.upstream_cassis_meme_script",
            return_value=script.with_name("cassis_meme.pl"),
        )
    )
    stack.enter_context(
        patch("funsuite_bgc_np.cassis.perl_executable", return_value="/opt/funsuite-cassis/bin/perl")
    )
    stack.enter_context(patch("funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=[]))
    stack.enter_context(patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value=dict(FAKE_MEME)))
    stack.enter_context(
        patch(
            "funsuite_bgc_np.cassis._tool_versions",
            return_value={"cassis_commit": "aacb854", "perl": "v5.32.1", "meme": "4.12.0"},
        )
    )
    return stack


def _dna(length: int, seed: int = 7) -> str:
    bases = "ACGT"
    return "".join(bases[(i * seed + i // 3) % 4] for i in range(length))


def _gene(start1: int, end1: int, strand: int, ftype: str = "gene", **quals: str) -> SeqFeature:
    feat = SeqFeature(FeatureLocation(start1 - 1, end1, strand=strand), type=ftype)
    for key, value in quals.items():
        feat.qualifiers[key] = [value]
    return feat


def _write_genbank(path: Path, records: list[SeqRecord]) -> Path:
    for rec in records:
        rec.annotations.setdefault("molecule_type", "DNA")
    path.parent.mkdir(parents=True, exist_ok=True)
    SeqIO.write(records, path, "genbank")
    return path


def _synthetic_genome(tmp_path: Path, name: str = "sample") -> Path:
    """Two contigs, +/- genes, a duplicated locus tag, a tRNA-style name and a CDS-only gene."""
    contig_b = SeqRecord(Seq(_dna(12000)), id="ctg_B", name="ctg_B", description="")
    contig_b.features = [
        _gene(9001, 10000, -1, locus_tag="G5"),
        _gene(2001, 3000, 1, locus_tag="G3"),
        _gene(5001, 6000, 1, locus_tag="G4"),
        _gene(5001, 5500, 1, locus_tag="G4"),  # second transcript of G4 -> merged span
        _gene(5001, 6000, 1, "CDS", locus_tag="G4"),  # CDS is ignored when gene features exist
    ]
    contig_a = SeqRecord(Seq(_dna(8000, 3)), id="ctg_A", name="ctg_A", description="")
    contig_a.features = [
        _gene(4001, 5000, -1, locus_tag="G2"),
        _gene(1001, 2000, 1, locus_tag="G1"),
        _gene(6001, 6072, 1, gene="Afu1tD(GUC)1"),  # tRNA gene: no locus_tag, parentheses
    ]
    genome_dir = tmp_path / name
    _write_genbank(genome_dir / f"{name}.gbk", [contig_b, contig_a])
    return genome_dir


def _fake_cassis_run(calls: list[dict], returncode: int = 0, write_predictions: bool = True):
    def fake_run(cmd, cwd=None, env=None, stdout=None, stderr=None, check=False, **kwargs):
        calls.append({"cmd": list(cmd), "cwd": Path(cwd), "env": dict(env or {})})
        anchor = cmd[cmd.index("--anchor") + 1]
        if stdout is not None:
            stdout.write(f"(0) SETTINGS ... anchor {anchor}\n")
        if write_predictions and returncode == 0:
            cluster = Path(cwd) / anchor / "CLUSTER"
            cluster.mkdir(parents=True, exist_ok=True)
            (cluster / f"{anchor}_all_predictions.csv").write_text(
                '"# motif"\t"motif score"\t"first promoter"\t"last promoter"\t"first gene"\t"last gene"\t"length"\n',
                encoding="utf-8",
            )
        return subprocess.CompletedProcess(cmd, returncode)

    return fake_run


# ------------------------------------------------------------------------------
# Assets, pre-flight and bootstrap
# ------------------------------------------------------------------------------


def test_cassis_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_cassis"
    monkeypatch.setenv("FUNSUITE_CASSIS_DIR", str(custom_dir))
    assert cassis_assets_dir() == custom_dir.resolve()


def test_packaged_data_holds_only_the_upstream_ipr_table() -> None:
    pkg_dir = get_packaged_cassis_dir()
    assert pkg_dir is not None and pkg_dir.is_dir()
    assert not (pkg_dir / "smips_pfam.hmm").exists()
    assert not list(pkg_dir.glob("*.hmm"))
    assert (pkg_dir / "README.md").is_file()

    data = json.loads((pkg_dir / "smips_domains.json").read_text(encoding="utf-8"))
    assert set(data) == {"source", "provenance", "ipr_to_domain"}
    assert "domains" not in data
    assert len(data["ipr_to_domain"]) == 44
    assert data["ipr_to_domain"]["IPR014030"] == "KS"
    assert data["ipr_to_domain"]["IPR017795"] == "Prenyltransferase"


def test_ipr_table_matches_upstream_smips_pl() -> None:
    if not UPSTREAM_SMIPS.is_file():
        pytest.skip("third_party/smips clone not present (run `funsuite bootstrap-cassis`)")
    source = UPSTREAM_SMIPS.read_text(encoding="utf-8", errors="replace")
    start = source.index("my %iprs = (")
    end = source.index(");", start)
    upstream = {}
    for line in source[start:end].splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        match = re.match(r'(IPR\d{6})\s*=>\s*"([^"]+)"', stripped)
        if match:
            upstream[match.group(1)] = match.group(2)
    pkg_dir = get_packaged_cassis_dir()
    assert pkg_dir is not None
    data = json.loads((pkg_dir / "smips_domains.json").read_text(encoding="utf-8"))
    assert data["ipr_to_domain"] == upstream


def test_check_cassis_assets_requires_both_upstream_scripts(tmp_path: Path) -> None:
    script = _fake_clone(tmp_path)
    smips = tmp_path / "smips.pl"
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=script),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips),
    ):
        assert check_cassis_assets() is True
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=script),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
    ):
        assert check_cassis_assets() is False


def test_check_cassis_assets_on_this_host() -> None:
    expected = (upstream_cassis_script() is not None) and (upstream_smips_script() is not None)
    assert check_cassis_assets() is expected
    if upstream_cassis_script() is not None:
        # The wrapper needs the helper script next to the driver (`require cassis_meme.pl`).
        assert upstream_cassis_meme_script() is not None


def test_meme_bin_dir_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FUNSUITE_MEME_DIR", raising=False)
    assert meme_bin_dir() is None
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(tmp_path / "env-bin"))
    assert meme_bin_dir() == (tmp_path / "env-bin").resolve()
    assert meme_bin_dir(tmp_path / "explicit") == (tmp_path / "explicit").resolve()


def test_find_meme_binaries_searches_the_configured_dir_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    meme_dir = tmp_path / "meme-bin"
    meme_dir.mkdir()
    for name in ("meme", "fimo"):
        binary = meme_dir / name
        binary.write_text("#!/bin/sh\n", encoding="utf-8")
        binary.chmod(0o755)
    monkeypatch.delenv("FUNSUITE_MEME_DIR", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert find_meme_binaries() == {"meme": None, "fimo": None}
    found = find_meme_binaries(meme_dir)
    assert Path(found["meme"]) == meme_dir / "meme"
    assert Path(found["fimo"]) == meme_dir / "fimo"
    monkeypatch.setenv("FUNSUITE_MEME_DIR", str(meme_dir))
    assert Path(find_meme_binaries()["fimo"]) == meme_dir / "fimo"


def test_check_cassis_perl_modules_reports_what_this_perl_lacks() -> None:
    assert check_cassis_perl_modules("/nonexistent/perl") == list(CASSIS_PERL_MODULES)
    perl = perl_executable()
    if perl is None:
        pytest.skip("no perl on PATH")
    missing = check_cassis_perl_modules(perl)
    assert set(missing) <= set(CASSIS_PERL_MODULES)


def test_verify_cassis_dependencies_clean(tmp_path: Path) -> None:
    with _ready_environment(tmp_path):
        assert verify_cassis_dependencies() == []


def test_verify_cassis_dependencies_reports_each_missing_piece(tmp_path: Path) -> None:
    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": FAKE_MEME["fimo"]}),
    ):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1
    assert "'meme'" in missing[0] and "workflow/envs/meme.yaml" in missing[0]
    assert "FUNSUITE_MEME_DIR" in missing[0]

    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.check_cassis_perl_modules", return_value=["Sys::CpuAffinity", "Roman"]),
    ):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1
    assert "Sys::CpuAffinity, Roman" in missing[0]
    assert "cassis.post-deploy.sh" in missing[0]

    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.perl_executable", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1 and "'perl'" in missing[0] and "cassis.yaml" in missing[0]

    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1 and "cassis_meme.pl" in missing[0]
    assert "funsuite bootstrap-cassis" in missing[0]

    with _ready_environment(tmp_path), patch("importlib.util.find_spec", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1 and "biopython" in missing[0]


def test_verify_smips_dependencies(tmp_path: Path) -> None:
    smips = tmp_path / "smips.pl"
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    with patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips):
        assert verify_smips_dependencies() == []
    with patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None):
        missing = verify_smips_dependencies()
    assert len(missing) == 1 and "Upstream SMIPS clone missing" in missing[0]


def test_prepare_cassis_zero_download_enforcement() -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": None}),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation",
        ),
    ):
        prepare_cassis()


def test_prepare_cassis_and_smips_report_status(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path / "logs")
    smips = tmp_path / "smips.pl"
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips):
        prepare_cassis(reporter=reporter)
        prepare_smips(reporter=reporter)
    reporter.close()
    init_log = reporter.initialization_log.read_text(encoding="utf-8")
    assert "CASSIS pre-flight verified" in init_log
    assert FAKE_MEME["meme"] in init_log
    assert "SMIPS pre-flight verified" in init_log and "T35" in init_log


def test_bootstrap_cassis_clones_both_upstream_repositories(tmp_path: Path) -> None:
    third_party = tmp_path / "third_party"
    assets = tmp_path / "managed"
    with (
        patch("funsuite_bgc_np.cassis.third_party_dir", return_value=third_party),
        patch("funsuite_bgc_np.cassis.subprocess.run") as mock_run,
    ):
        out = bootstrap_cassis(assets_dir=assets)
    assert out == assets.resolve()
    assert assets.is_dir()
    assert list(assets.iterdir()) == []
    cloned = [call.args[0] for call in mock_run.call_args_list]
    assert cloned == [
        ["git", "clone", "--depth", "1", "https://github.com/lu-p-us/cassis.git", str(third_party / "cassis")],
        ["git", "clone", "--depth", "1", "https://github.com/lu-p-us/smips.git", str(third_party / "smips")],
    ]


def test_bootstrap_cassis_skips_existing_clones(tmp_path: Path) -> None:
    third_party = tmp_path / "third_party"
    (third_party / "cassis").mkdir(parents=True)
    (third_party / "smips").mkdir(parents=True)
    with (
        patch("funsuite_bgc_np.cassis.third_party_dir", return_value=third_party),
        patch("funsuite_bgc_np.cassis.subprocess.run") as mock_run,
    ):
        bootstrap_cassis(assets_dir=tmp_path / "managed")
    mock_run.assert_not_called()


# ------------------------------------------------------------------------------
# Registry, health gate and CLI surface
# ------------------------------------------------------------------------------


def test_tool_registry_registration(tmp_path: Path) -> None:
    cassis_tool = registry.get("cassis")
    smips_tool = registry.get("smips")
    assert isinstance(cassis_tool, CASSISTool)
    assert isinstance(smips_tool, SMIPSTool)
    assert (cassis_tool.step, cassis_tool.step_name) == (1, "BGC Identification")
    assert (smips_tool.step, smips_tool.step_name) == (1, "BGC Identification")
    assert "cassis.pl" in cassis_tool.description and "T33" in cassis_tool.description
    assert "disabled" not in cassis_tool.description
    assert "disabled" in smips_tool.description and "T35" in smips_tool.description

    with _ready_environment(tmp_path):
        assert cassis_tool.check_dependencies() is True
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": None}),
        pytest.raises(RuntimeError, match="upstream sources are missing"),
    ):
        cassis_tool.check_dependencies()


def test_check_tool_health_cassis(tmp_path: Path) -> None:
    script = _fake_clone(tmp_path)
    ready_patches = (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"),
        patch("funsuite_bgc_np.setup_tools.upstream_cassis_script", return_value=script),
        patch(
            "funsuite_bgc_np.setup_tools.upstream_cassis_meme_script",
            return_value=script.with_name("cassis_meme.pl"),
        ),
        patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=[]),
    )
    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        health = check_tool_health("cassis")
    assert health["ready"] is True
    assert health["packages"] == {"biopython": True}
    assert health["binaries"] == {"perl": True, "meme": True, "fimo": True}
    assert health["assets"]["perl_modules"] is True

    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(
            patch("funsuite_bgc_np.setup_tools.check_cassis_perl_modules", return_value=["XML::LibXML"])
        )
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert any("XML::LibXML" in err and "cassis.post-deploy.sh" in err for err in health["errors"])

    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(
            patch("funsuite_bgc_np.setup_tools.find_meme_binaries", return_value={"meme": None, "fimo": None})
        )
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert health["binaries"] == {"perl": True, "meme": False, "fimo": False}
    assert any("workflow/envs/meme.yaml" in err for err in health["errors"])

    with ExitStack() as stack:
        for p in ready_patches:
            stack.enter_context(p)
        stack.enter_context(patch("funsuite_bgc_np.setup_tools.upstream_cassis_meme_script", return_value=None))
        health = check_tool_health("cassis")
    assert health["ready"] is False
    assert any("cassis_meme.pl" in err and "funsuite bootstrap-cassis" in err for err in health["errors"])


def test_check_tool_health_smips_keeps_its_disabled_gate() -> None:
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_assets", return_value=True),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is True
    assert health["binaries"] == {"meme": True, "fimo": True}
    with (
        patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"),
        patch("funsuite_bgc_np.setup_tools.check_cassis_assets", return_value=False),
    ):
        health = check_tool_health("smips")
    assert health["ready"] is False
    assert any("third_party/smips/smips.pl" in err for err in health["errors"])


def test_cli_cassis_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "cassis",
            "data/genomes/test",
            "--anchor",
            "AFUA_6G09660",
            "--anchor",
            "AFUA_1G09560,AFUA_1G10380",
            "--anchors-file",
            "anchors.txt",
            "--gap-length",
            "3",
            "--frequency",
            "20",
            "--meme-evalue",
            "1e5",
            "--fimo-pvalue",
            "0.0001",
            "--cpus",
            "4",
            "--meme-bin-dir",
            "/opt/funsuite-meme/bin",
        ]
    )
    assert args.command == "cassis"
    assert args.genome_folder == "data/genomes/test"
    assert args.anchors == ["AFUA_6G09660", "AFUA_1G09560,AFUA_1G10380"]
    assert args.anchors_file == "anchors.txt"
    assert (args.gap_length, args.frequency, args.max_frequency) == (3, 20, None)
    assert (args.meme_evalue, args.fimo_pvalue, args.cpus) == (1e5, 0.0001, 4)
    assert args.meme_bin_dir == "/opt/funsuite-meme/bin"

    defaults = parser.parse_args(["cassis", "data/genomes/test"])
    assert defaults.anchors is None and defaults.anchors_file is None
    assert (defaults.gap_length, defaults.frequency) == (2, 14)
    assert (defaults.meme_evalue, defaults.fimo_pvalue, defaults.cpus) == (1e5, 6e-5, 1)
    assert defaults.max_frequency is None and defaults.meme_bin_dir is None
    with pytest.raises(SystemExit):
        parser.parse_args(["cassis", "data/genomes/test", "--evalue", "1e-4"])

    legacy = parser.parse_args(["cassis", "data/genomes/test", "--max-frequency", "0.14"])
    assert legacy.max_frequency == 0.14

    args_smips = parser.parse_args(["smips", "data/genomes/test", "--evalue", "1e-5"])
    assert args_smips.command == "smips" and args_smips.evalue == 1e-5

    args_boot = parser.parse_args(["bootstrap-cassis", "--assets-dir", "/tmp/cassis"])
    assert args_boot.command == "bootstrap-cassis" and args_boot.assets_dir == "/tmp/cassis"

    args_mine = parser.parse_args(
        [
            "mine",
            "data/genomes/test",
            "--tools",
            "antismash,cassis",
            "--cassis-anchor",
            "AFUA_6G09660",
            "--cassis-gap-length",
            "1",
            "--cassis-frequency",
            "10",
            "--cassis-meme-bin-dir",
            "/opt/funsuite-meme/bin",
        ]
    )
    assert "cassis" in args_mine.tools
    assert args_mine.cassis_anchors == ["AFUA_6G09660"]
    assert (args_mine.cassis_gap_length, args_mine.cassis_frequency) == (1, 10)
    assert args_mine.cassis_max_frequency is None
    assert args_mine.cassis_meme_bin_dir == "/opt/funsuite-meme/bin"
    assert args_mine.cassis_meme_evalue == 1e5 and args_mine.cassis_fimo_pvalue == 6e-5


# ------------------------------------------------------------------------------
# Upstream inputs: annotation table and genome FASTA
# ------------------------------------------------------------------------------


def test_read_cassis_inputs_genbank(tmp_path: Path) -> None:
    inputs = read_cassis_inputs(_synthetic_genome(tmp_path))
    assert inputs.sample_name == "sample"
    assert inputs.feature_type == "gene"
    assert [r.id for r in inputs.records] == ["ctg_B", "ctg_A"]
    # Sorted by contig (genome order) then start; 1-based inclusive; +/- strands.
    assert inputs.genes == [
        CassisGene("G3", "ctg_B", 2001, 3000, "+"),
        CassisGene("G4", "ctg_B", 5001, 6000, "+"),
        CassisGene("G5", "ctg_B", 9001, 10000, "-"),
        CassisGene("G1", "ctg_A", 1001, 2000, "+"),
        CassisGene("G2", "ctg_A", 4001, 5000, "-"),
        CassisGene("Afu1tD(GUC)1", "ctg_A", 6001, 6072, "+"),
    ]
    assert inputs.gene_ids == {"G1", "G2", "G3", "G4", "G5", "Afu1tD(GUC)1"}
    assert any("merged" in note and "G4" in note for note in inputs.notes)


def test_read_cassis_inputs_falls_back_to_cds_features(tmp_path: Path) -> None:
    rec = SeqRecord(Seq(_dna(6000)), id="c1", name="c1", description="")
    rec.features = [
        _gene(3001, 4000, -1, "CDS", locus_tag="C2"),
        _gene(1001, 2000, 1, "CDS", protein_id="XP_1"),
        _gene(2500, 2500, 1, "CDS", locus_tag="degenerate"),
    ]
    genome = _write_genbank(tmp_path / "cds_only" / "cds_only.gbff", [rec])
    inputs = read_cassis_inputs(genome.parent)
    assert inputs.feature_type == "CDS"
    assert inputs.genes == [
        CassisGene("XP_1", "c1", 1001, 2000, "+"),
        CassisGene("C2", "c1", 3001, 4000, "-"),
    ]
    assert any("CDS features were used" in note for note in inputs.notes)
    assert any("start >= stop" in note for note in inputs.notes)


def test_read_cassis_inputs_fasta_gff(tmp_path: Path) -> None:
    genome = tmp_path / "gff_sample"
    genome.mkdir()
    (genome / "gff_sample.fna").write_text(f">scf1 first scaffold\n{_dna(9000)}\n>scf2\n{_dna(3000, 5)}\n", encoding="utf-8")
    (genome / "gff_sample.gff3").write_text(
        "##gff-version 3\n"
        "scf1\tsrc\tgene\t5001\t6000\t.\t-\t.\tID=gene-B;locus_tag=B\n"
        "scf1\tsrc\tmRNA\t5001\t6000\t.\t-\t.\tID=rna-B;Parent=gene-B\n"
        "scf1\tsrc\tgene\t1001\t2000\t.\t+\t.\tID=gene-A;locus_tag=A\n"
        "scf1\tsrc\tCDS\t1001\t2000\t.\t+\t0\tID=cds-A;Parent=rna-A;locus_tag=A\n"
        "scf2\tsrc\tgene\t101\t900\t.\t+\t.\tID=gene-C;Name=C\n"
        "scf3\tsrc\tgene\t101\t900\t.\t+\t.\tID=gene-D\n"
        "scf2\tsrc\tgene\t1500\t2000\t.\t.\t.\tID=gene-E\n",
        encoding="utf-8",
    )
    inputs = read_cassis_inputs(genome)
    assert inputs.feature_type == "gene"
    assert inputs.genes == [
        CassisGene("A", "scf1", 1001, 2000, "+"),
        CassisGene("B", "scf1", 5001, 6000, "-"),
        CassisGene("gene-C", "scf2", 101, 900, "+"),
    ]
    assert any("absent from the FASTA" in note for note in inputs.notes)
    assert any("without a strand" in note for note in inputs.notes)


def test_read_cassis_inputs_rejects_unusable_gene_ids(tmp_path: Path) -> None:
    rec = SeqRecord(Seq(_dna(5000)), id="c1", name="c1", description="")
    rec.features = [
        _gene(1001, 2000, 1, locus_tag="ok.gene:1"),
        _gene(2501, 3000, 1, locus_tag="bad+plus"),
        _gene(3501, 4000, 1, locus_tag="bad__double"),
    ]
    genome = _write_genbank(tmp_path / "bad" / "bad.gbk", [rec])
    with pytest.raises(ValueError, match="bad\\+plus, bad__double"):
        read_cassis_inputs(genome.parent)
    with pytest.raises(ValueError, match="GenBank"):
        read_cassis_inputs(tmp_path)


def test_write_cassis_annotation_and_genome(tmp_path: Path) -> None:
    inputs = read_cassis_inputs(_synthetic_genome(tmp_path))
    annotation = write_cassis_annotation(inputs.genes, tmp_path / "out" / ANNOTATION_FILE_NAME)
    lines = annotation.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# gene\tcontig\tstart\tstop\tstrand"
    assert lines[1] == "G3\tctg_B\t2001\t3000\t+"
    assert lines[3] == "G5\tctg_B\t9001\t10000\t-"
    assert len(lines) == 1 + len(inputs.genes)
    assert all(len(line.split("\t")) == 5 for line in lines[1:])

    genome = write_cassis_genome(inputs.records, tmp_path / "out" / GENOME_FILE_NAME)
    text = genome.read_text(encoding="utf-8")
    assert text.startswith(">ctg_B\n")
    assert ">ctg_A\n" in text
    body = [line for line in text.splitlines() if not line.startswith(">")]
    assert max(len(line) for line in body) == 60
    assert "".join(body) == str(inputs.records[0].seq) + str(inputs.records[1].seq)
    parsed = {r.id: len(r.seq) for r in SeqIO.parse(genome, "fasta")}
    assert parsed == {"ctg_B": 12000, "ctg_A": 8000}


# ------------------------------------------------------------------------------
# Options in the spellings cassis.pl validates
# ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1e5, "1.0e+005"), (100000, "1.0e+005"), ("1.0e+005", "1.0e+005"), (0.05, "5.0e-002"), (1.2e-3, "1.2e-003"), (99600, "1.0e+005")],
)
def test_format_meme_evalue(value, expected: str) -> None:
    assert format_meme_evalue(value) == expected


@pytest.mark.parametrize("value", [0, -1, "abc", float("inf"), None])
def test_format_meme_evalue_rejects(value) -> None:
    with pytest.raises(ValueError):
        format_meme_evalue(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(6e-5, "0.00006"), (0.0006, "0.0006"), ("0.0001", "0.0001"), (1e-10, "0.0000000001"), (0.5, "0.5")],
)
def test_format_fimo_pvalue(value, expected: str) -> None:
    assert format_fimo_pvalue(value) == expected


@pytest.mark.parametrize("value", [0, 1, 2, -0.1, "x", None])
def test_format_fimo_pvalue_rejects(value) -> None:
    with pytest.raises(ValueError):
        format_fimo_pvalue(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(14, 14), ("20", 20), (1, 1), (99, 99), (14.0, 14), (0.01, 1), (0.14, 14), (0.99, 99)],
)
def test_frequency_cutoff_percent(value, expected: int) -> None:
    assert frequency_cutoff_percent(value) == expected


@pytest.mark.parametrize("value", [0, 100, 0.001, 0.999, 14.5, -5, "x", None])
def test_frequency_cutoff_percent_rejects(value) -> None:
    with pytest.raises(ValueError):
        frequency_cutoff_percent(value)


def test_validate_gap_length() -> None:
    assert [validate_gap_length(v) for v in (0, "3", 5)] == [0, 3, 5]
    for bad in (-1, 6, "x", None, 2.5):
        with pytest.raises(ValueError):
            validate_gap_length(bad)


# ------------------------------------------------------------------------------
# Anchors and the command line
# ------------------------------------------------------------------------------


def test_resolve_anchors(tmp_path: Path) -> None:
    anchors_file = tmp_path / "anchors.tsv"
    anchors_file.write_text(
        "# anchor\ttype\nAFUA_6G09660\tNRPS\n\nAFUA_1G09560,PKS\nAFUA_6G09660\n", encoding="utf-8"
    )
    assert read_anchors_file(anchors_file) == ["AFUA_6G09660", "AFUA_1G09560", "AFUA_6G09660"]
    assert resolve_anchors(["A1", "B2, C3", "A1"], anchors_file) == ["A1", "B2", "C3", "AFUA_6G09660", "AFUA_1G09560"]
    assert resolve_anchors("A1,B2") == ["A1", "B2"]
    with pytest.raises(ValueError, match="at least one anchor"):
        resolve_anchors([], None)
    with pytest.raises(ValueError, match="at least one anchor"):
        resolve_anchors(None, None)
    with pytest.raises(ValueError, match="A\\+B"):
        resolve_anchors(["A+B"])
    with pytest.raises(ValueError, match="rejected by cassis.pl --anchor"):
        resolve_anchors(["Afu1tD(GUC)1"])


def test_build_cassis_command_matches_upstream_usage() -> None:
    cmd = build_cassis_command(
        "/repo/third_party/cassis/cassis.pl",
        "AFUA_6G09660",
        gap_length=2,
        frequency=14,
        meme_evalue=1e5,
        fimo_pvalue=6e-5,
        num_cpus=2,
    )
    assert cmd == [
        "perl",
        "/repo/third_party/cassis/cassis.pl",
        "--annotation",
        "annotation.tsv",
        "--genome",
        "genome.fasta",
        "--dir",
        ".",
        "--anchor",
        "AFUA_6G09660",
        "--cluster",
        "AFUA_6G09660",
        "--prediction",
        "--meme",
        "1.0e+005",
        "--fimo",
        "0.00006",
        "--frequency",
        "14",
        "--gap-length",
        "2",
        "--num-cpus",
        "2",
        "--verbose",
    ]
    converted = build_cassis_command(
        "cassis.pl", "G1", gap_length="4", frequency=0.2, meme_evalue=0.05, fimo_pvalue=0.0001, num_cpus=8,
        cluster="Gliotoxin", perl="/env/bin/perl", verbose=False,
    )
    assert converted[0] == "/env/bin/perl"
    assert converted[converted.index("--cluster") + 1] == "Gliotoxin"
    assert converted[converted.index("--meme") + 1] == "5.0e-002"
    assert converted[converted.index("--fimo") + 1] == "0.0001"
    assert converted[converted.index("--frequency") + 1] == "20"
    assert converted[converted.index("--gap-length") + 1] == "4"
    assert converted[converted.index("--num-cpus") + 1] == "8"
    assert "--verbose" not in converted
    no_prediction = build_cassis_command("cassis.pl", "G1", prediction=False)
    assert "--prediction" not in no_prediction and "--meme" not in no_prediction
    with pytest.raises(ValueError, match="num-cpus"):
        build_cassis_command("cassis.pl", "G1", num_cpus=0)
    with pytest.raises(ValueError, match="Cluster name"):
        build_cassis_command("cassis.pl", "G1", cluster="a b")


# ------------------------------------------------------------------------------
# run_cassis: one cassis.pl invocation per anchor, recorded in the manifest
# ------------------------------------------------------------------------------


def test_run_cassis_invokes_cassis_pl_per_anchor_and_records_runs(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    anchors_file = tmp_path / "anchors.txt"
    anchors_file.write_text("G5\n", encoding="utf-8")
    reporter = PipelineReporter(tmp_path / "logs")
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls)):
        out = run_cassis(
            genome,
            output_dir=tmp_path / "results",
            anchors=["G2"],
            anchors_file=anchors_file,
            gap_length=3,
            frequency=20,
            meme_evalue=1e5,
            fimo_pvalue=6e-5,
            cpus=2,
            reporter=reporter,
        )
    reporter.close()

    assert out == (tmp_path / "results" / "sample" / "cassis").resolve()
    assert (out / ANNOTATION_FILE_NAME).is_file() and (out / GENOME_FILE_NAME).is_file()
    assert [c["cmd"][c["cmd"].index("--anchor") + 1] for c in calls] == ["G2", "G5"]
    script = tmp_path / "third_party" / "cassis" / "cassis.pl"
    assert calls[0]["cmd"] == [
        "/opt/funsuite-cassis/bin/perl",
        str(script),
        "--annotation",
        "annotation.tsv",
        "--genome",
        "genome.fasta",
        "--dir",
        ".",
        "--anchor",
        "G2",
        "--cluster",
        "G2",
        "--prediction",
        "--meme",
        "1.0e+005",
        "--fimo",
        "0.00006",
        "--frequency",
        "20",
        "--gap-length",
        "3",
        "--num-cpus",
        "2",
        "--verbose",
    ]
    assert all(c["cwd"] == out for c in calls)
    assert all(c["env"]["PATH"].split(os.pathsep)[0] == "/opt/funsuite-meme/bin" for c in calls)

    manifest_file = cassis_manifest_path(out, "sample")
    assert manifest_file.is_file()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["tool"] == "cassis" and manifest["method"] == "cassis"
    assert "10.1093/bioinformatics/btv713" in manifest["citation"]
    assert manifest["tool_version"]["meme"] == "4.12.0"
    assert manifest["parameters"] == {
        "gap_length": 3,
        "frequency": 20,
        "meme_evalue": "1.0e+005",
        "fimo_pvalue": "0.00006",
        "num_cpus": 2,
    }
    assert manifest["annotation"] == {
        "feature_type": "gene",
        "features": 6,
        "contigs": 2,
        "notes": manifest["annotation"]["notes"],
    }
    assert [run["anchor"] for run in manifest["runs"]] == ["G2", "G5"]
    first = manifest["runs"][0]
    assert first["returncode"] == 0
    assert first["command"] == calls[0]["cmd"]
    assert first["log"] == "G2/cassis.log"
    assert first["predictions_csv"] == "G2/CLUSTER/G2_all_predictions.csv"
    assert (out / first["log"]).read_text(encoding="utf-8").startswith("$ /opt/funsuite-cassis/bin/perl ")
    assert "anchor G2" in (out / first["log"]).read_text(encoding="utf-8")
    assert load_cassis_manifest(out) == manifest
    assert is_cassis_complete(out) is True
    assert is_cassis_complete(out, ["G2"]) is True
    assert is_cassis_complete(out, ["G2", "G1"]) is False
    assert is_cassis_complete(out, ["G2"], manifest["parameters"]) is True
    assert is_cassis_complete(out, ["G2"], {**manifest["parameters"], "gap_length": 1}) is False
    assert registry.get("cassis").is_complete(out) is True


def test_run_cassis_reuses_completed_runs_and_reruns_on_new_anchors(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls)):
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"])
        assert len(calls) == 1
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"])
        assert len(calls) == 1  # identical request: reused, cassis.pl not invoked again
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"], gap_length=1)
        assert len(calls) == 2  # different upstream options: rerun
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2", "G3"], gap_length=1)
        assert len(calls) == 4  # new anchor: every requested anchor is run again


def test_run_cassis_legacy_max_frequency_and_tool_kwargs(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    tool = registry.get("cassis")
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls)):
        out = tool.run(
            genome,
            output_dir=tmp_path / "results" / "sample" / "cassis",
            cassis_anchors=["G1"],
            cassis_max_frequency=0.2,
            cassis_frequency=50,
            cassis_gap_length=1,
            cpus=8,
            starfish_evalue=1e-4,
            funbgcex_mode="all",
            pred_score_top_ratio=0.01,
        )
    cmd = calls[0]["cmd"]
    assert out == (tmp_path / "results" / "sample" / "cassis").resolve()
    assert cmd[cmd.index("--frequency") + 1] == "20"  # legacy fraction wins over frequency
    assert cmd[cmd.index("--gap-length") + 1] == "1"
    assert cmd[cmd.index("--num-cpus") + 1] == "8"


def test_run_cassis_fails_loudly_on_driver_error(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with (
        _ready_environment(tmp_path),
        patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls, returncode=255)),
        pytest.raises(RuntimeError, match="cassis.pl failed for anchor 'G2' \\(exit code 255\\)"),
    ):
        run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2", "G3"])
    assert len(calls) == 1  # fail fast: the second anchor is not attempted
    out = tmp_path / "results" / "sample" / "cassis"
    manifest = load_cassis_manifest(out)
    assert manifest is not None
    assert manifest["runs"][0]["returncode"] == 255
    assert manifest["runs"][0]["predictions_csv"] is None
    assert is_cassis_complete(out) is False


def test_run_cassis_rejects_bad_anchors_before_running(tmp_path: Path) -> None:
    genome = _synthetic_genome(tmp_path)
    calls: list[dict] = []
    with _ready_environment(tmp_path), patch("funsuite_bgc_np.cassis.subprocess.run", side_effect=_fake_cassis_run(calls)):
        with pytest.raises(ValueError, match="at least one anchor"):
            run_cassis(genome, output_dir=tmp_path / "results")
        with pytest.raises(ValueError, match="Anchor gene\\(s\\) not found.*G9"):
            run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2", "G9"])
        with pytest.raises(ValueError, match="gap length"):
            run_cassis(genome, output_dir=tmp_path / "results", anchors=["G2"], gap_length=7)
    assert calls == []


def test_run_cassis_preflight_failure_comes_first(tmp_path: Path) -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_cassis_meme_script", return_value=None),
        patch("funsuite_bgc_np.cassis.perl_executable", return_value=None),
        patch("funsuite_bgc_np.cassis.find_meme_binaries", return_value={"meme": None, "fimo": None}),
        pytest.raises(RuntimeError) as excinfo,
    ):
        run_cassis(tmp_path, output_dir=tmp_path / "results")
    assert "Rule: All downloads and configurations must occur during installation" in str(excinfo.value)
    assert "at least one anchor" not in str(excinfo.value)
    assert not (tmp_path / "results").exists()


def test_stale_heuristic_output_is_never_reused(tmp_path: Path) -> None:
    stale = tmp_path / "results" / "sample" / "cassis"
    stale.mkdir(parents=True)
    (stale / "sample_cassis_summary.tsv").write_text("sample\tcluster_id\n", encoding="utf-8")
    (stale / "sample_cassis_summary.json").write_text("[]", encoding="utf-8")
    (stale / "sample_cassis_cluster_001.gbk").write_text("LOCUS stale\n//\n", encoding="utf-8")
    assert registry.get("cassis").is_complete(stale) is False
    assert load_cassis_manifest(stale) is None
    (stale / "sample_cassis_runs.json").write_text("not json", encoding="utf-8")
    assert is_cassis_complete(stale) is False


def test_cassis_pl_accepts_generated_inputs(tmp_path: Path) -> None:
    """Real cassis.pl, steps 0-3 (annotation, sequence, promoters; no MEME/FIMO).

    Runs only where perl loads every module the driver imports (the funsuite-cassis env, or
    FUNSUITE_CASSIS_TEST_PERL pointing at such a perl) and the upstream clone is present.
    """
    perl = os.environ.get("FUNSUITE_CASSIS_TEST_PERL") or perl_executable()
    script = upstream_cassis_script()
    if perl is None or script is None or upstream_cassis_meme_script() is None:
        pytest.skip("perl or the third_party/cassis clone is not available")
    missing = check_cassis_perl_modules(perl)
    if missing:
        pytest.skip(f"perl at {perl} lacks cassis.pl modules: {', '.join(missing)}")

    contig = SeqRecord(Seq(_dna(30000, 11)), id="chr1", name="chr1", description="")
    contig.features = [
        _gene(start, start + 1199, 1 if index % 2 == 0 else -1, locus_tag=f"LIVE_{index}")
        for index, start in enumerate(range(2001, 27000, 3500))
    ]
    genome = _write_genbank(tmp_path / "live" / "live.gbk", [contig])
    inputs = read_cassis_inputs(genome.parent)
    work = tmp_path / "work"
    work.mkdir()
    write_cassis_annotation(inputs.genes, work / ANNOTATION_FILE_NAME)
    write_cassis_genome(inputs.records, work / GENOME_FILE_NAME)
    anchor = inputs.genes[3].gene_id
    cmd = build_cassis_command(script, anchor, perl=perl, prediction=False)
    proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, check=False, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert f"--> {len(inputs.genes)} features" in proc.stdout
    assert "--> 1 contigs" in proc.stdout
    positions = work / "PROMOTERS" / "all_promoter_positions.csv"
    assert positions.is_file()
    rows = [line.split("\t") for line in positions.read_text(encoding="utf-8").splitlines()[1:]]
    assert {row[1] for row in rows} >= {anchor}
    assert (work / "PROMOTERS" / "all_promoter_sequences.fasta").is_file()


# ------------------------------------------------------------------------------
# SMIPS: still disabled (T35)
# ------------------------------------------------------------------------------


def test_run_smips_fails_after_preflight(tmp_path: Path) -> None:
    genome_dir = tmp_path / "sample"
    genome_dir.mkdir()
    out_dir = tmp_path / "results"
    smips = tmp_path / "smips.pl"
    smips.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    assert SMIPS_NOT_WRAPPED_MESSAGE.startswith(
        "SMIPS wrapper not yet implemented; see docs/remediation/tasks/T35"
    )
    with (
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips),
        pytest.raises(RuntimeError, match=r"SMIPS wrapper not yet implemented; see docs/remediation/tasks/T35"),
    ):
        run_smips(genome_dir, output_dir=out_dir, evalue_threshold=1e-4)
    assert not out_dir.exists()

    with (
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
        pytest.raises(RuntimeError) as excinfo,
    ):
        run_smips(genome_dir, output_dir=out_dir)
    assert "Rule: All downloads and configurations must occur during installation" in str(excinfo.value)
    assert "not yet implemented" not in str(excinfo.value)

    stale_smips = tmp_path / "results" / "sample" / "smips"
    stale_smips.mkdir(parents=True)
    (stale_smips / "sample_smips_summary.tsv").write_text("sample\tgene_id\n", encoding="utf-8")
    assert registry.get("smips").is_complete(stale_smips) is False


def test_heuristic_engine_removed() -> None:
    import funsuite_bgc_np.cassis as cassis_module

    removed = (
        # SMIPS substitute (PyHMMER scan of a Pfam subset instead of InterProScan)
        "run_smips_pfam_scan",
        "find_smips_anchors",
        "load_smips_domains",
        "get_smips_domains_path",
        "get_smips_hmm_path",
        "check_smips_assets",
        # CASSIS substitute (k-mer motif, substring counting, island/syntenic heuristics)
        "extract_contig_promoters",
        "count_motif_hits",
        "run_meme_motif_discovery",
        "run_fimo_motif_scan",
        "discover_consensus_kmer_motif",
        "predict_island_borders",
        "predict_cassis_cluster",
        "export_cassis_artifacts",
        "parse_genome_inputs",
        "is_smips_complete",
        "get_third_party_cassis_dir",
        "get_third_party_smips_dir",
        "smips_assets_dir",
        # Data structures of the deleted engine
        "CDSAnnotation",
        "GenomeData",
        "SMIPSDomainHit",
        "SMIPSAnchor",
        "PromoterInfo",
        "CASSISCluster",
        # Heuristic defaults
        "DEFAULT_PROMOTER_UPSTREAM",
        "DEFAULT_GAP_LENGTH",
        "DEFAULT_MAX_FREQUENCY",
        "DEFAULT_EVALUE_THRESHOLD",
    )
    for name in removed:
        assert not hasattr(cassis_module, name), name
        assert name not in cassis_module.__all__, name

    # The wrapper never runs MEME/FIMO itself, never scans HMMs and never scores motifs:
    # everything after the input files comes from the cassis.pl subprocess.
    source = Path(cassis_module.__file__).read_text(encoding="utf-8")
    assert "import pyhmmer" not in source
    assert '"meme",' not in source.replace("MEME_BINARIES: tuple[str, ...] = (\"meme\", \"fimo\")", "")
    assert "promoter_sequence" not in source
    assert "all_predictions.csv" in source  # only as the path of the upstream output


# ------------------------------------------------------------------------------
# Reference transliteration of smips.pl:544-712 (kept, upstream branch order)
# ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("domains", "expected"),
    [
        # (1) pure PKS / NRPS-PKS hybrid
        ({"KS", "AT", "PP"}, "PKS"),
        ({"KS", "AT", "PP", "KR", "DH"}, "PKS"),
        ({"KS", "AT", "PP", "A"}, "NRPS-PKS hybrid"),
        ({"KS", "AT", "PP", "C"}, "NRPS-PKS hybrid"),
        # (2) pure NRPS / NRPS-PKS hybrid
        ({"A", "C", "PP"}, "NRPS"),
        ({"A", "C", "PP", "TE", "MT"}, "NRPS"),
        ({"A", "C", "PP", "KR"}, "NRPS-PKS hybrid"),
        # (3) KS present
        ({"KS"}, "KS-only"),
        ({"KS", "KR"}, "PKS-like"),
        ({"KS", "A"}, "NRPS-PKS hybrid-like"),
        ({"KS", "AT"}, "PKS-like"),
        # (4) C present
        ({"C"}, "C-only"),
        ({"C", "A"}, "NRPS-like"),
        ({"C", "AT"}, "NRPS-PKS hybrid-like"),
        # (5) SMURF-like classes (>= 2 domains, no KS/C)
        ({"AT", "A"}, "NRPS-PKS hybrid-like*"),
        ({"AT", "KR"}, "PKS-like*"),
        ({"A", "PP"}, "NRPS-like*"),
        ({"MT", "TE"}, None),
        # (6) trans-AT
        ({"AT"}, "trans-AT"),
        # (7) DMATS: only reachable with Prenyltransferase as the sole domain
        ({"Prenyltransferase"}, "DMATS"),
        # non-anchors
        (set(), None),
        ({"adh_short"}, None),
        ({"PP"}, None),
        ({"A"}, None),
    ],
)
def test_classify_smips_anchor_upstream_branch_order(domains: set[str], expected: str | None) -> None:
    assert classify_smips_anchor(domains) == expected


def test_classify_smips_anchor_reproduces_upstream_quirks() -> None:
    # A KS gene is settled by branch (3) before the DMATS branch is reached (smips.pl:587-608).
    assert classify_smips_anchor({"Prenyltransferase", "KS", "AT"}) == "PKS-like"
    # Any two-domain gene without KS/C reaches the SMURF-like branch (5) before branch (7),
    # so Prenyltransferase + one other domain has no anchor type upstream.
    assert classify_smips_anchor({"Prenyltransferase", "AT"}) is None
    assert classify_smips_anchor({"Prenyltransferase", "A"}) is None
    # The previous transliteration returned "DMATS-PKS hybrid" here; upstream never does.
    assert classify_smips_anchor({"Prenyltransferase", "AT", "KR"}) == "PKS-like*"
