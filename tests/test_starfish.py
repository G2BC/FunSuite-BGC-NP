"""Starfish: the tool is disabled until the upstream CLI is wrapped (T17 / T30).

Only the installation and pre-flight shell remains in ``funsuite_bgc_np.starfish``. These
tests pin that ``run_starfish`` fails after the pre-flight, that stale outputs of the
removed heuristic engine are never reused, and that the engine itself is gone.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from funsuite_bgc_np.base import registry
from funsuite_bgc_np.cli import build_parser
from funsuite_bgc_np.reporting import PipelineReporter
from funsuite_bgc_np.setup_tools import check_tool_health
from funsuite_bgc_np.starfish import (
    REQUIRED_STARFISH_HMMS,
    STARFISH_NOT_WRAPPED_MESSAGE,
    StarfishTool,
    bootstrap_starfish,
    check_starfish_assets,
    get_packaged_starfish_dir,
    get_starfish_db_dir,
    prepare_starfish,
    run_starfish,
    starfish_assets_dir,
    verify_starfish_dependencies,
)

# ------------------------------------------------------------------------------
# Assets, pre-flight and bootstrap (kept: installation-time plumbing)
# ------------------------------------------------------------------------------


def test_starfish_assets_dir_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_dir = tmp_path / "custom_starfish"
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(custom_dir))
    assert starfish_assets_dir() == custom_dir.resolve()


def test_packaged_starfish_dir_exists() -> None:
    pkg_dir = get_packaged_starfish_dir()
    assert pkg_dir is not None
    for name in REQUIRED_STARFISH_HMMS:
        assert (pkg_dir / name).is_file(), name
    assert (pkg_dir / "YRsuperfamRefs.faa").is_file()
    # Attribution note for the upstream (AGPL-3.0) profile HMMs.
    assert (pkg_dir / "README.md").is_file()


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


# bootstrap_starfish clones the upstream repository into third_party/ when it is absent (network).
@pytest.mark.integration
def test_bootstrap_starfish_copies_assets(tmp_path: Path) -> None:
    target = tmp_path / "bootstrapped_starfish"
    out_dir = bootstrap_starfish(assets_dir=target)
    assert out_dir == target
    db_dir = target / "db"
    assert (db_dir / "YRsuperfams.p1-512.hmm").is_file()
    assert (db_dir / "duf3723.hmm").is_file()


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


@pytest.mark.integration
def test_bundled_hmms_are_byte_identical_upstream_copies() -> None:
    pkg_dir = get_packaged_starfish_dir()
    assert pkg_dir is not None
    upstream_db = Path(__file__).resolve().parents[1] / "third_party" / "starfish" / "db"
    if not upstream_db.is_dir():
        pytest.skip("third_party/starfish clone not present (run `funsuite bootstrap-starfish`)")
    for name in (*REQUIRED_STARFISH_HMMS, "YRsuperfamRefs.faa"):
        assert (pkg_dir / name).read_bytes() == (upstream_db / name).read_bytes(), name


# ------------------------------------------------------------------------------
# Registry, health gate and CLI surface (kept)
# ------------------------------------------------------------------------------


def test_starfish_tool_registry() -> None:
    tool = registry.get("starfish")
    assert isinstance(tool, StarfishTool)
    assert tool.name == "starfish"
    assert tool.step == 1
    assert tool.step_name == "BGC Identification"
    assert "disabled" in tool.description
    assert "T30" in tool.description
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


# ------------------------------------------------------------------------------
# Disabled tool: pre-flight first, then a loud failure; nothing is emitted (T17)
# ------------------------------------------------------------------------------


def test_run_starfish_fails_after_preflight(tmp_path: Path) -> None:
    genome_dir = tmp_path / "sample"
    genome_dir.mkdir()
    out_dir = tmp_path / "results"

    assert STARFISH_NOT_WRAPPED_MESSAGE.startswith(
        "starfish wrapper not yet implemented; see docs/remediation/tasks/T30"
    )
    with pytest.raises(
        RuntimeError,
        match=r"starfish wrapper not yet implemented; see docs/remediation/tasks/T30",
    ):
        run_starfish(
            genome_dir,
            output_dir=out_dir,
            evalue=1e-4,
            cargo_window=100000,
            min_dr=4,
            max_dr=40,
        )
    # No output directory or file is written.
    assert not out_dir.exists()


def test_run_starfish_preflight_failure_comes_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_dir = tmp_path / "empty_starfish"
    empty_dir.mkdir()
    monkeypatch.setenv("FUNSUITE_STARFISH_DIR", str(empty_dir))
    with (
        patch("funsuite_bgc_np.starfish.get_packaged_starfish_dir", return_value=None),
        pytest.raises(RuntimeError) as excinfo,
    ):
        run_starfish(tmp_path, output_dir=tmp_path / "results")
    message = str(excinfo.value)
    assert "Rule: All downloads and configurations must occur during installation" in message
    assert "not yet implemented" not in message


def test_starfish_tool_run_raises_and_never_reuses_stale_output(tmp_path: Path) -> None:
    tool = registry.get("starfish")

    # Output of the removed heuristic engine must never count as a completed run.
    stale = tmp_path / "results" / "sample" / "starfish"
    stale.mkdir(parents=True)
    (stale / "starfish_elements.tsv").write_text("sample\telement_id\n", encoding="utf-8")
    (stale / "starfish_summary.json").write_text("{}", encoding="utf-8")
    assert tool.is_complete(stale) is False

    reporter = PipelineReporter(tmp_path / "logs")
    with pytest.raises(RuntimeError, match="starfish wrapper not yet implemented"):
        tool.run(
            tmp_path / "results" / "sample",
            output_dir=tmp_path / "results",
            reporter=reporter,
            evalue=1e-4,
            window_size=100000,
            min_dr=4,
            max_dr=40,
        )
    reporter.close()
    assert sorted(p.name for p in stale.iterdir()) == [
        "starfish_elements.tsv",
        "starfish_summary.json",
    ]


def test_heuristic_engine_removed() -> None:
    import funsuite_bgc_np.starfish as starfish_module

    removed = (
        "predict_starships",
        "detect_starship_captains",
        "detect_accessory_genes",
        "detect_flanking_repeats",
        "classify_biosynthetic_cargo",
        "export_starship_clusters",
        "parse_genome_inputs",
        "is_starfish_complete",
        "BIOSYNTHETIC_KEYWORDS",
        "CDSAnnotation",
        "GenomeData",
        "StarshipCaptain",
        "StarshipAccessory",
        "StarshipRepeat",
        "StarshipElement",
    )
    for name in removed:
        assert not hasattr(starfish_module, name), name
        assert name not in starfish_module.__all__, name

    # The shell performs no HMM search or sequence handling of its own.
    source = Path(starfish_module.__file__).read_text(encoding="utf-8")
    assert "import pyhmmer" not in source
    assert "from Bio" not in source
