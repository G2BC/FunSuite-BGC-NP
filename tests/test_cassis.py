"""CASSIS / SMIPS: both tools are disabled until the upstream Perl CLIs are wrapped (T18).

Only the installation and pre-flight shell remains in ``funsuite_bgc_np.cassis``. These tests
pin that ``run_cassis`` / ``run_smips`` fail after the pre-flight, that stale outputs of the
removed heuristic engine are never reused, that the engine itself is gone, and that the kept
reference code (``classify_smips_anchor``, the InterPro table) matches the upstream sources.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cassis import (
    CASSIS_NOT_WRAPPED_MESSAGE,
    SMIPS_NOT_WRAPPED_MESSAGE,
    CASSISTool,
    SMIPSTool,
    bootstrap_cassis,
    cassis_assets_dir,
    check_cassis_assets,
    classify_smips_anchor,
    get_packaged_cassis_dir,
    prepare_cassis,
    run_cassis,
    run_smips,
    upstream_cassis_script,
    upstream_smips_script,
    verify_cassis_dependencies,
)
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import check_tool_health

REPO_ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_SMIPS = REPO_ROOT / "third_party" / "smips" / "smips.pl"


def _with_upstream_sources(tmp_path: Path):
    """Patch the two upstream script locators to existing files under ``tmp_path``."""
    cassis_pl = tmp_path / "cassis.pl"
    smips_pl = tmp_path / "smips.pl"
    cassis_pl.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    smips_pl.write_text("#!/usr/bin/env perl\n", encoding="utf-8")
    return (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=cassis_pl),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=smips_pl),
    )


# ------------------------------------------------------------------------------
# Assets, pre-flight and bootstrap (kept: installation-time plumbing)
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
    # The Pfam substitute for InterProScan is gone.
    assert not (pkg_dir / "smips_pfam.hmm").exists()
    assert not list(pkg_dir.glob("*.hmm"))
    # Attribution note for the kept table.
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
            continue  # commented-out entries (e.g. IPR011141) are not part of the table
        match = re.match(r'(IPR\d{6})\s*=>\s*"([^"]+)"', stripped)
        if match:
            upstream[match.group(1)] = match.group(2)
    pkg_dir = get_packaged_cassis_dir()
    assert pkg_dir is not None
    data = json.loads((pkg_dir / "smips_domains.json").read_text(encoding="utf-8"))
    assert data["ipr_to_domain"] == upstream


def test_check_cassis_assets_requires_both_upstream_scripts(tmp_path: Path) -> None:
    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    with patch_cassis, patch_smips:
        assert check_cassis_assets() is True
    with patch_cassis, patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None):
        assert check_cassis_assets() is False
    with patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None), patch_smips:
        assert check_cassis_assets() is False


def test_check_cassis_assets_on_this_host() -> None:
    # Reflects the real clones: True when both are present, False otherwise.
    expected = (upstream_cassis_script() is not None) and (upstream_smips_script() is not None)
    assert check_cassis_assets() is expected


def test_verify_cassis_dependencies_reports_missing_clone(tmp_path: Path) -> None:
    patch_cassis, _ = _with_upstream_sources(tmp_path)
    with patch_cassis, patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None):
        missing = verify_cassis_dependencies()
    assert len(missing) == 1
    assert "Upstream SMIPS clone missing" in missing[0]
    assert "funsuite bootstrap-cassis" in missing[0]


def test_verify_cassis_dependencies_reports_missing_package(tmp_path: Path) -> None:
    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    with patch_cassis, patch_smips, patch("importlib.util.find_spec", return_value=None):
        missing = verify_cassis_dependencies()
    assert missing == [
        (
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/cassis.yaml; nothing is installed at run time)"
        )
    ]


def test_verify_cassis_dependencies_clean(tmp_path: Path) -> None:
    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    with patch_cassis, patch_smips:
        assert verify_cassis_dependencies() == []


def test_prepare_cassis_zero_download_enforcement() -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
        pytest.raises(
            RuntimeError,
            match="All downloads and configurations must occur during installation",
        ),
    ):
        prepare_cassis()


def test_prepare_cassis_reports_disabled_status(tmp_path: Path) -> None:
    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    reporter = PipelineReporter(tmp_path / "logs")
    with patch_cassis, patch_smips:
        prepare_cassis(reporter=reporter)
    reporter.close()
    init_log = reporter.initialization_log.read_text(encoding="utf-8")
    assert "CASSIS/SMIPS pre-flight verified" in init_log
    assert "T32, T35" in init_log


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
    # Nothing is copied into the managed directory any more (no HMM, no JSON).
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
# Registry, health gate and CLI surface (kept)
# ------------------------------------------------------------------------------


def test_tool_registry_registration(tmp_path: Path) -> None:
    cassis_tool = registry.get("cassis")
    smips_tool = registry.get("smips")
    assert isinstance(cassis_tool, CASSISTool)
    assert isinstance(smips_tool, SMIPSTool)
    assert (cassis_tool.step, cassis_tool.step_name) == (1, "BGC Identification")
    assert (smips_tool.step, smips_tool.step_name) == (1, "BGC Identification")
    assert "disabled" in cassis_tool.description and "T32" in cassis_tool.description
    assert "disabled" in smips_tool.description and "T35" in smips_tool.description

    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    with patch_cassis, patch_smips:
        assert cassis_tool.check_dependencies() is True
        assert smips_tool.check_dependencies() is True
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
        pytest.raises(RuntimeError, match="upstream sources are missing"),
    ):
        cassis_tool.check_dependencies()


def test_check_tool_health_cassis_and_smips() -> None:
    # Ready only with MEME/FIMO on PATH, biopython, and both upstream clones.
    for tool in ("cassis", "smips"):
        with (
            patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"),
            patch("funsuite_bgc_np.setup_tools.check_cassis_assets", return_value=True),
        ):
            health = check_tool_health(tool)
        assert health["ready"] is True
        assert health["packages"] == {"biopython": True}
        assert health["binaries"] == {"meme": True, "fimo": True}

        with (
            patch("funsuite_bgc_np.setup_tools.shutil.which", return_value="/usr/bin/tool"),
            patch("funsuite_bgc_np.setup_tools.check_cassis_assets", return_value=False),
        ):
            health = check_tool_health(tool)
        assert health["ready"] is False
        assert any("third_party/smips/smips.pl" in err for err in health["errors"])
        assert any("funsuite bootstrap-cassis" in err for err in health["errors"])


def test_cli_cassis_and_smips_parser() -> None:
    parser = build_parser()

    args_cassis = parser.parse_args(["cassis", "data/genomes/test", "--gap-length", "3"])
    assert args_cassis.command == "cassis"
    assert args_cassis.genome_folder == "data/genomes/test"
    assert args_cassis.gap_length == 3

    args_smips = parser.parse_args(["smips", "data/genomes/test", "--evalue", "1e-5"])
    assert args_smips.command == "smips"
    assert args_smips.genome_folder == "data/genomes/test"
    assert args_smips.evalue == 1e-5

    args_boot = parser.parse_args(["bootstrap-cassis", "--assets-dir", "/tmp/cassis"])
    assert args_boot.command == "bootstrap-cassis"
    assert args_boot.assets_dir == "/tmp/cassis"

    args_mine = parser.parse_args(
        ["mine", "data/genomes/test", "--tools", "antismash,smips,cassis", "--cassis-gap-length", "1"]
    )
    assert "cassis" in args_mine.tools
    assert args_mine.cassis_gap_length == 1


# ------------------------------------------------------------------------------
# Disabled tools: pre-flight first, then a loud failure; nothing is emitted (T18)
# ------------------------------------------------------------------------------


def test_run_cassis_fails_after_preflight(tmp_path: Path) -> None:
    genome_dir = tmp_path / "sample"
    genome_dir.mkdir()
    out_dir = tmp_path / "results"
    assert CASSIS_NOT_WRAPPED_MESSAGE.startswith(
        "CASSIS wrapper not yet implemented; see docs/remediation/tasks/T32"
    )
    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    with (
        patch_cassis,
        patch_smips,
        pytest.raises(
            RuntimeError,
            match=r"CASSIS wrapper not yet implemented; see docs/remediation/tasks/T32",
        ),
    ):
        run_cassis(
            genome_dir,
            output_dir=out_dir,
            gap_length=2,
            max_frequency=0.01,
            evalue_threshold=1e-4,
        )
    assert not out_dir.exists()


def test_run_smips_fails_after_preflight(tmp_path: Path) -> None:
    genome_dir = tmp_path / "sample"
    genome_dir.mkdir()
    out_dir = tmp_path / "results"
    assert SMIPS_NOT_WRAPPED_MESSAGE.startswith(
        "SMIPS wrapper not yet implemented; see docs/remediation/tasks/T35"
    )
    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    with (
        patch_cassis,
        patch_smips,
        pytest.raises(
            RuntimeError,
            match=r"SMIPS wrapper not yet implemented; see docs/remediation/tasks/T35",
        ),
    ):
        run_smips(genome_dir, output_dir=out_dir, evalue_threshold=1e-4)
    assert not out_dir.exists()


@pytest.mark.parametrize("runner", [run_cassis, run_smips])
def test_run_preflight_failure_comes_first(runner, tmp_path: Path) -> None:
    with (
        patch("funsuite_bgc_np.cassis.upstream_cassis_script", return_value=None),
        patch("funsuite_bgc_np.cassis.upstream_smips_script", return_value=None),
        pytest.raises(RuntimeError) as excinfo,
    ):
        runner(tmp_path, output_dir=tmp_path / "results")
    message = str(excinfo.value)
    assert "Rule: All downloads and configurations must occur during installation" in message
    assert "not yet implemented" not in message
    assert not (tmp_path / "results").exists()


def test_tools_run_raise_and_never_reuse_stale_output(tmp_path: Path) -> None:
    cassis_tool = registry.get("cassis")
    smips_tool = registry.get("smips")

    # Output of the removed heuristic engine must never count as a completed run.
    stale_cassis = tmp_path / "results" / "sample" / "cassis"
    stale_cassis.mkdir(parents=True)
    (stale_cassis / "sample_cassis_summary.tsv").write_text("sample\tcluster_id\n", encoding="utf-8")
    (stale_cassis / "sample_cassis_summary.json").write_text("[]", encoding="utf-8")
    (stale_cassis / "sample_cassis_cluster_001.gbk").write_text("LOCUS stale\n//\n", encoding="utf-8")
    stale_smips = tmp_path / "results" / "sample" / "smips"
    stale_smips.mkdir(parents=True)
    (stale_smips / "sample_smips_summary.tsv").write_text("sample\tgene_id\n", encoding="utf-8")
    assert cassis_tool.is_complete(stale_cassis) is False
    assert smips_tool.is_complete(stale_smips) is False

    patch_cassis, patch_smips = _with_upstream_sources(tmp_path)
    reporter = PipelineReporter(tmp_path / "logs")
    with patch_cassis, patch_smips:
        with pytest.raises(RuntimeError, match="CASSIS wrapper not yet implemented"):
            cassis_tool.run(
                tmp_path / "results" / "sample",
                output_dir=tmp_path / "results",
                reporter=reporter,
                cassis_gap_length=2,
                cassis_max_frequency=0.01,
                cassis_evalue=1e-4,
            )
        with pytest.raises(RuntimeError, match="SMIPS wrapper not yet implemented"):
            smips_tool.run(
                tmp_path / "results" / "sample",
                output_dir=tmp_path / "results",
                reporter=reporter,
                evalue=1e-4,
            )
    reporter.close()
    assert sorted(p.name for p in stale_cassis.iterdir()) == [
        "sample_cassis_cluster_001.gbk",
        "sample_cassis_summary.json",
        "sample_cassis_summary.tsv",
    ]
    assert sorted(p.name for p in stale_smips.iterdir()) == ["sample_smips_summary.tsv"]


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
        "is_cassis_complete",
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

    # The shell performs no HMM search, sequence handling or motif scanning of its own.
    source = Path(cassis_module.__file__).read_text(encoding="utf-8")
    assert "import pyhmmer" not in source
    assert "from Bio" not in source
    assert 'shutil.which("meme")' not in source
    assert 'shutil.which("fimo")' not in source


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
