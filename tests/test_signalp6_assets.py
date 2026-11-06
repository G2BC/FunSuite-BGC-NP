"""Tests for the licensed tools installed from the user's own copies (T293, decision 40): SignalP 6 (fast).

Every package here is a synthetic stand-in made by the test (a few bytes in the layout DTU's archive has):
no file of SignalP 6 or DeepLoc 2.1 is copied into the repository, as their licence forbids. The real install
on the author's host (the user's two packages, ``funsuite setup --check-only`` ready, SignalP 6 run in
InterProScan's container) is recorded in the T293 card.

Covered: the copy and its manifest (``licensed_tools``), the pre-flight (sizes at every run, sha256 at setup and
``--check-only``), "not chosen at setup" when the user did not choose it (T668) and strict when ``FUNSUITE_SIGNALP6_DIR``
names a directory, ``funsuite setup`` with and without ``--licensed-package``, and the helper T255 reads.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np import cli, licensed_tools, signalp6
from funsuite_bgc_np.licensed_tools import MANIFEST_NAME, NOT_CHOSEN, LicensedPackageError
from funsuite_bgc_np.setup_tools import (
    KNOWN_TOOLS,
    OPTIONAL,
    SETUP_STEP_BY_TOOL,
    bootstrap_tool,
    check_tool_health,
    deep_licensed_problems,
    licensed_sources,
    setup_all_tools,
    setup_plan,
    verify_tool,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing of a licensed package is ever downloaded: a unit test that opens a connection fails."""
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("a unit test of the licensed tools opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def make_signalp(parent: Path, *, version: str = "6.0h", model: bytes = b"stand-in distilled model\n") -> Path:
    """A synthetic SignalP 6 fast package in the layout of DTU's archive (and its macOS / Python droppings)."""
    package = parent / "signalp6_fast"
    code = package / "signalp-6-package" / "signalp"
    (code / "__pycache__").mkdir(parents=True)
    (code / "__init__.py").write_text(f'__version__ ="{version}"\n')
    (code / "predict.py").write_text("# stand-in, not SignalP\n")
    (code / "__pycache__" / "predict.cpython-310.pyc").write_bytes(b"\0")
    models = package / "signalp-6-package" / "models"
    models.mkdir()
    (models / "distilled_model_signalp6.pt").write_bytes(model)
    (package / "signalp-6.0_license.txt").write_text("stand-in licence text\n")
    (package / ".DS_Store").write_bytes(b"\0\1")
    (package / "signalp-6-package" / "._README.md").write_bytes(b"\0")
    return package


@pytest.fixture
def install_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """``third_party/`` of a fresh checkout under ``tmp_path``: the default asset roots go there."""
    import funsuite_bgc_np.tool_assets as tool_assets

    base = tmp_path / "checkout" / "third_party"
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: base)
    return base / "signalp6"


def manifest_of(root: Path) -> dict:
    return json.loads((root / MANIFEST_NAME).read_text())


# --------------------------------------------------------------------------------------------------
# The copy and its manifest
# --------------------------------------------------------------------------------------------------


def test_the_default_location_is_third_party_and_the_variable_overrides_it(
    install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert signalp6.signalp6_dir() == install_dir
    monkeypatch.setenv("FUNSUITE_SIGNALP6_DIR", str(tmp_path / "elsewhere"))
    assert signalp6.signalp6_dir() == (tmp_path / "elsewhere").resolve()
    assert licensed_tools.package_variable("signalp6") == "FUNSUITE_SIGNALP6_PACKAGE"
    assert signalp6.interproscan_app_config() == {
        "signalp_euk": {"dir": str((tmp_path / "elsewhere").resolve()), "mode": "fast"}
    }


def test_setup_copies_every_file_and_records_it_in_the_manifest(install_dir: Path, tmp_path: Path) -> None:
    package = make_signalp(tmp_path / "downloads")
    said: list[str] = []
    manifest = licensed_tools.install_package("signalp6", package, say=said.append)
    assert (install_dir / "signalp-6-package" / "models" / "distilled_model_signalp6.pt").read_bytes() == (
        b"stand-in distilled model\n"
    )
    assert manifest == manifest_of(install_dir)
    assert manifest["tool"] == "signalp6" and manifest["version"] == "6.0h" and manifest["format"] == 1
    assert manifest["source"] == str(package.resolve())
    paths = [record["path"] for record in manifest["files"]]
    assert paths == sorted(paths) and "signalp-6.0_license.txt" in paths
    assert not any(".DS_Store" in p or "__pycache__" in p or "/._" in p for p in paths)
    assert not (install_dir / ".DS_Store").exists() and not list(install_dir.rglob("__pycache__"))
    assert set(manifest["excluded"]) == {
        ".DS_Store",
        "signalp-6-package/._README.md",
        "signalp-6-package/signalp/__pycache__/",
    }
    for record in manifest["files"]:
        assert record["size"] == (package / record["path"]).stat().st_size
        assert record["sha256"] == licensed_tools.sha256_of(package / record["path"])
    (licence,) = manifest["licence_files"]
    assert licence == {
        "path": "signalp-6.0_license.txt",
        "sha256": licensed_tools.sha256_of(package / "signalp-6.0_license.txt"),
    }
    assert manifest["total_bytes"] == sum(r["size"] for r in manifest["files"])
    assert not list(install_dir.parent.glob(".signalp6.*"))  # no staging or replaced copy left behind
    assert any("installed in" in line for line in said)


def test_setting_up_again_from_the_same_package_copies_nothing(install_dir: Path, tmp_path: Path) -> None:
    package = make_signalp(tmp_path / "downloads")
    licensed_tools.install_package("signalp6", package, say=lambda _m: None)
    model = install_dir / "signalp-6-package" / "models" / "distilled_model_signalp6.pt"
    before = (model.stat().st_ino, (install_dir / MANIFEST_NAME).read_text())
    said: list[str] = []
    licensed_tools.install_package("signalp6", package, say=said.append)
    assert (model.stat().st_ino, (install_dir / MANIFEST_NAME).read_text()) == before
    assert any("nothing copied" in line for line in said)


def test_a_different_package_replaces_the_copy_whole(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "first"), say=lambda _m: None)
    (install_dir / "signalp-6-package" / "stale.txt").write_text("from the first copy\n")
    second = make_signalp(tmp_path / "second", version="6.0i", model=b"another distilled model\n")
    manifest = licensed_tools.install_package("signalp6", second, say=lambda _m: None)
    assert manifest["version"] == "6.0i" and manifest["source"] == str(second.resolve())
    assert not (install_dir / "signalp-6-package" / "stale.txt").exists()
    model = install_dir / "signalp-6-package" / "models" / "distilled_model_signalp6.pt"
    assert model.read_bytes() == b"another distilled model\n"


def test_a_copy_installed_on_another_machine_installs_like_the_package(install_dir: Path, tmp_path: Path) -> None:
    # Moving to a Linux host, the user rsyncs the copy setup installed (manifest included) and names it
    # with --licensed-package: the manifest's name holds "licen" and once made the licence lookup raise a
    # bare StopIteration.
    original = licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _m: None)
    copied = tmp_path / "rsynced" / "signalp6"
    shutil.copytree(install_dir, copied)
    manifest = licensed_tools.install_package("signalp6", copied, root=tmp_path / "other_host" / "signalp6", say=lambda _m: None)
    assert manifest["files"] == original["files"] and manifest["licence_files"] == original["licence_files"]
    assert manifest["source"] == str(copied.resolve())
    assert MANIFEST_NAME not in [record["path"] for record in manifest["files"]]
    assert licensed_tools.installed_problems("signalp6", tmp_path / "other_host" / "signalp6", deep=True) == []


def test_the_inner_directory_is_read_from_the_directory_that_holds_it(install_dir: Path, tmp_path: Path) -> None:
    package = make_signalp(tmp_path / "downloads")
    manifest = licensed_tools.install_package("signalp6", package / "signalp-6-package", say=lambda _m: None)
    assert manifest["source"] == str(package.resolve())
    assert manifest["licence_files"][0]["path"] == "signalp-6.0_license.txt"


@pytest.mark.parametrize(
    ("damage", "needle"),
    [
        (lambda p: (p / "signalp-6-package" / "models" / "distilled_model_signalp6.pt").unlink(), "missing signalp-6-package/models"),
        (lambda p: (p / "signalp-6-package" / "signalp" / "__init__.py").write_text('__version__ = "5.0b"\n'), "FunSuite wraps SignalP 6.0"),
        (lambda p: (p / "signalp-6-package" / "signalp" / "__init__.py").write_text("# no version\n"), "states no version"),
    ],
)
def test_a_source_that_is_not_the_package_is_refused_and_nothing_is_written(
    install_dir: Path, tmp_path: Path, damage, needle: str
) -> None:
    package = make_signalp(tmp_path / "downloads")
    damage(package)
    with pytest.raises(LicensedPackageError, match=needle):
        licensed_tools.install_package("signalp6", package, say=lambda _m: None)
    assert not install_dir.exists()


def test_an_archive_a_missing_path_and_an_overlap_are_refused(install_dir: Path, tmp_path: Path) -> None:
    archive = tmp_path / "signalp-6.0i.fast.tar.gz"
    archive.write_bytes(b"\x1f\x8b")
    with pytest.raises(LicensedPackageError, match="is a file; extract the archive"):
        licensed_tools.install_package("signalp6", archive)
    with pytest.raises(LicensedPackageError, match="does not exist"):
        licensed_tools.install_package("signalp6", tmp_path / "nowhere")
    package = make_signalp(tmp_path / "downloads")
    with pytest.raises(LicensedPackageError, match="overlap"):
        licensed_tools.install_package("signalp6", package, root=package / "signalp-6-package", say=lambda _m: None)


def test_a_directory_setup_did_not_make_is_never_deleted(install_dir: Path, tmp_path: Path) -> None:
    install_dir.mkdir(parents=True)
    (install_dir / "my-own-notes.txt").write_text("keep me\n")
    with pytest.raises(LicensedPackageError, match="was not installed by 'funsuite setup' and is left alone"):
        licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _m: None)
    assert (install_dir / "my-own-notes.txt").read_text() == "keep me\n"


def test_a_copy_that_fails_half_way_leaves_the_installed_one_in_place(
    install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "first"), say=lambda _m: None)
    before = manifest_of(install_dir)
    second = make_signalp(tmp_path / "second", model=b"changed\n")

    def broken(source: Path, target: Path) -> str:
        raise OSError("disk full")

    monkeypatch.setattr(licensed_tools, "_copy_and_hash", broken)
    with pytest.raises(OSError, match="disk full"):
        licensed_tools.install_package("signalp6", second, say=lambda _m: None)
    assert manifest_of(install_dir) == before
    assert not list(install_dir.parent.glob(".signalp6.*"))


# --------------------------------------------------------------------------------------------------
# The pre-flight
# --------------------------------------------------------------------------------------------------


def test_with_no_choice_recorded_it_is_not_chosen_naming_the_install_command(install_dir: Path) -> None:
    health = check_tool_health("signalp6")
    assert health["ready"] is False and health["optional"] is True and health["installed"] is False
    assert health["requested"] is False and health["not_requested"] is True
    (error,) = health["errors"]
    assert error.startswith(f"{NOT_CHOSEN}: no choice is recorded for SignalP 6.0 (fast). It is licensed by DTU Health Tech")
    assert "not installed" not in error
    assert "funsuite setup --tools signalp6 --licensed-package signalp6=<the extracted directory>" in error
    assert "FUNSUITE_SIGNALP6_PACKAGE" in error and "services.healthtech.dtu.dk" in error
    assert "signalp6" in KNOWN_TOOLS


def test_a_variable_that_names_a_directory_without_a_copy_is_a_failure_not_optional(
    install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_SIGNALP6_DIR", str(tmp_path / "empty"))
    health = check_tool_health("signalp6")
    assert health["ready"] is False and health["optional"] is False
    assert "FUNSUITE_SIGNALP6_DIR names this directory" in health["errors"][0]


def test_installed_it_is_ready_and_reports_its_version(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _m: None)
    health = check_tool_health("signalp6")
    assert health["ready"] is True, health["errors"]
    assert health["version"] == "6.0h" and health["assets"] == {"package": True, "fast_model": True}
    assert deep_licensed_problems("signalp6") == []


def test_the_model_mode_is_a_constant_of_the_defaults_that_licensed_conf_the_run_and_the_pre_flight_follow(
    install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Card T482 (comparison row C02): ``TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"]`` is ``fast``; it is what ``funsuite
    setup`` writes into InterProScan's ``licensed.conf``, what the licensed member's settings (and so the
    ``interproscan_ingest`` cache key and the run record) say, and ``slow-sequential`` needs the full model in the copy."""
    from funsuite_bgc_np import interproscan
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _line: None)
    assert TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"] == "fast" == signalp6.signalp6_mode()
    assert signalp6.SIGNALP6_MODES == ("fast", "slow-sequential")
    settings = interproscan.licensed_member_settings()
    assert settings["SignalP-Euk"]["mode"] == "fast" and "mode = 'fast'" in interproscan.licensed_config_text(settings)
    health = check_tool_health("signalp6")
    assert health["ready"] is True and health["mode"] == "fast" and health["assets"] == {"package": True, "fast_model": True}
    assert signalp6.mode_problem() is None

    # slow-sequential on a copy that holds the distilled model only: named, never a quiet return to fast
    monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "signalp6_mode", "slow-sequential")
    assert signalp6.interproscan_app_config()["signalp_euk"]["mode"] == "slow-sequential"
    problem = signalp6.mode_problem()
    assert problem is not None and "'slow-sequential'" in problem and "signalp-6-package/models/ensemble_model_signalp6.pt" in problem
    assert "bgc_annotate.signalp6_mode" in problem and "--licensed-package signalp6=<dir>" in problem
    health = check_tool_health("signalp6")
    assert health["ready"] is True and health["mode"] == "slow-sequential" and health["assets"]["slow_model"] is False
    # the copy that has the full model runs it; the mode reaches licensed.conf and the settings (the cache key's `licensed`)
    (install_dir / "signalp-6-package" / "models" / "ensemble_model_signalp6.pt").write_bytes(b"stand-in full model\n")
    assert signalp6.mode_problem() is None
    assert interproscan.licensed_member_settings()["SignalP-Euk"]["mode"] == "slow-sequential"
    assert "mode = 'slow-sequential'" in interproscan.licensed_config_text(interproscan.licensed_member_settings())

    # `slow` (the full model in parallel, more than 14 GB) and anything else are not offered
    for mode in ("slow", "FAST", "", None):
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "signalp6_mode", mode)
        with pytest.raises(ValueError, match=r"bgc_annotate.signalp6_mode is .*'fast' or 'slow-sequential'"):
            signalp6.signalp6_mode()


def test_a_run_checks_sizes_and_setup_checks_every_sha256(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _m: None)
    model = install_dir / "signalp-6-package" / "models" / "distilled_model_signalp6.pt"
    model.write_bytes(b"x" * model.stat().st_size)  # same size, other bytes
    assert check_tool_health("signalp6")["ready"] is True  # the run-time pre-flight does not hash 1.6 GB
    (problem,) = deep_licensed_problems("signalp6")
    assert "distilled_model_signalp6.pt does not match its sha256" in problem
    health = verify_tool(SETUP_STEP_BY_TOOL["signalp6"])  # what setup and --check-only run
    assert health["ready"] is False and any("sha256" in e for e in health["errors"])
    model.write_bytes(b"short")
    health = check_tool_health("signalp6")
    assert health["ready"] is False
    assert "distilled_model_signalp6.pt is 5 bytes" in health["errors"][0]
    assert "funsuite setup --tools signalp6 --licensed-package signalp6=<your copy>" in health["errors"][0]


def test_a_missing_file_and_an_unreadable_manifest_are_named(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _m: None)
    (install_dir / "signalp-6.0_license.txt").unlink()
    assert "signalp-6.0_license.txt is missing" in check_tool_health("signalp6")["errors"][0]
    (install_dir / MANIFEST_NAME).write_text("{not json")
    assert "cannot be read" in check_tool_health("signalp6")["errors"][0]


# --------------------------------------------------------------------------------------------------
# funsuite setup
# --------------------------------------------------------------------------------------------------


def test_the_setup_steps_are_licensed_and_need_no_rule_env() -> None:
    signalp = SETUP_STEP_BY_TOOL["signalp6"]
    deeploc = SETUP_STEP_BY_TOOL["deeploc2"]
    assert signalp.licensed and deeploc.licensed
    # its only helper is the runtime InterProScan's SignalP processes use WITHOUT containers (T656; created only for a native install)
    assert signalp.env is None and signalp.helpers == ("interproscan_signalp",) and signalp.rule_envs == ()
    assert deeploc.env is None and deeploc.helpers == ("deeploc2",) and deeploc.rule_envs == ()
    assert not any(step.licensed for step in setup_plan() if step.tool not in ("signalp6", "phobius", "deeploc2", "targetp"))


@pytest.fixture
def mocked_phases(monkeypatch: pytest.MonkeyPatch):
    """The four phases of setup recorded; the licensed tools' own bootstrap and health are real."""
    calls: list[tuple] = []
    monkeypatch.delenv("FUNSUITE_DEEPLOC2_ENV", raising=False)
    def bootstrap(tool, reporter=None, force=False, package=None):
        calls.append(("install", tool, package))
        if tool == "signalp6":
            return bootstrap_tool(tool, reporter=reporter, package=package)
        return True

    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_env", side_effect=lambda spec, r=None: calls.append(("env", spec.key)) or Path(f"/envs/{spec.name}")),
        patch("funsuite_bgc_np.setup_tools.find_env_prefix", return_value=None),
        patch("funsuite_bgc_np.setup_tools._store_helper_variables", MagicMock()),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool", side_effect=bootstrap),
        patch("funsuite_bgc_np.setup_tools.prebuild_snakemake_env", side_effect=lambda f, r=None: calls.append(("rule_env", f))),
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            side_effect=lambda tool: calls.append(("verify", tool)) or {"name": tool, "ready": True, "errors": []},
        ),
    ):
        yield calls


def test_a_tool_the_user_does_not_choose_is_skipped_and_setup_still_succeeds(install_dir: Path, mocked_phases, capsys) -> None:
    report = setup_all_tools(tools=["signalp6", "deeploc2"], licensed=["none"])
    assert report.ok
    assert {t: o.state for t, o in report.outcomes.items()} == {"signalp6": OPTIONAL, "deeploc2": OPTIONAL}
    assert mocked_phases == []  # no environment, no install, no verification probe
    out = capsys.readouterr().out
    assert "Not chosen at setup, skipped: signalp6, deeploc2" in out
    assert "Not chosen at setup: signalp6, deeploc2." in out
    assert "not installed" not in out.lower()
    assert "Ready (0/0)" in out and "Pre-flight" not in out


def test_check_only_without_a_choice_reports_them_not_chosen_and_passes(install_dir: Path, mocked_phases, capsys) -> None:
    report = setup_all_tools(check_only=True, tools=["signalp6"])
    assert report.ok and report.outcomes["signalp6"].state == OPTIONAL
    out = capsys.readouterr().out
    assert "- signalp6: not chosen at setup: no choice is recorded for SignalP 6.0 (fast)" in out
    assert "signalp6 (SignalP 6.0 (fast)): not chosen at setup: no choice recorded, not used" in out


def test_a_given_copy_is_installed_then_verified(install_dir: Path, tmp_path: Path, mocked_phases) -> None:
    package = make_signalp(tmp_path / "downloads")
    report = setup_all_tools(tools=["signalp6"], licensed_packages={"signalp6": str(package)})
    assert report.ok and report.outcomes["signalp6"].state == "ready"
    assert ("install", "signalp6", package.resolve()) in mocked_phases
    assert ("verify", "signalp6") in mocked_phases
    assert manifest_of(install_dir)["source"] == str(package.resolve())


def test_the_package_variable_is_the_default_source(
    install_dir: Path, tmp_path: Path, mocked_phases, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = make_signalp(tmp_path / "downloads")
    monkeypatch.setenv("FUNSUITE_SIGNALP6_PACKAGE", str(package))
    assert setup_all_tools(tools=["signalp6"]).ok
    assert ("install", "signalp6", package.resolve()) in mocked_phases


def test_an_installed_copy_is_verified_again_without_a_package(install_dir: Path, tmp_path: Path, mocked_phases) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "downloads"), say=lambda _m: None)
    assert setup_all_tools(tools=["signalp6"], licensed=["signalp6"]).ok
    assert ("install", "signalp6", None) in mocked_phases and ("verify", "signalp6") in mocked_phases


def test_the_deeploc2_env_is_created_only_with_a_copy(install_dir: Path, tmp_path: Path, mocked_phases) -> None:
    setup_all_tools(tools=["deeploc2"], licensed=["none"])
    assert ("env", "deeploc2") not in mocked_phases
    # the install is mocked here: the package is only checked for being a directory (its layout has tests of its own in test_deeploc2.py)
    with patch("funsuite_bgc_np.setup_tools.resolve_source", side_effect=lambda tool, raw: Path(raw).resolve()):
        setup_all_tools(tools=["deeploc2"], licensed_packages={"deeploc2": str(tmp_path)})
    assert ("env", "deeploc2") in mocked_phases and ("install", "deeploc2", tmp_path.resolve()) in mocked_phases


def test_a_broken_package_fails_setup_with_the_reason(install_dir: Path, tmp_path: Path, mocked_phases, capsys) -> None:
    package = make_signalp(tmp_path / "downloads", version="5.0")
    report = setup_all_tools(tools=["signalp6"], licensed_packages={"signalp6": str(package)})
    assert not report.ok and report.outcomes["signalp6"].state == "installation failed"
    assert "FunSuite wraps SignalP 6.0" in report.outcomes["signalp6"].errors[0]


def test_licensed_package_names_are_checked_against_the_plan(tmp_path: Path) -> None:
    plan = setup_plan(["signalp6"])
    with pytest.raises(ValueError, match="not a licensed tool"):
        licensed_sources(plan, {"antismash": str(tmp_path)})
    with pytest.raises(ValueError, match="which --tools does not select: add it to --tools"):
        licensed_sources(plan, {"deeploc2": str(tmp_path)})
    assert licensed_sources(plan, {" SignalP6 ": str(tmp_path)}) == {"signalp6": tmp_path.resolve()}
    with pytest.raises(ValueError, match="cannot be combined with --check-only"):
        setup_all_tools(check_only=True, tools=["signalp6"], licensed_packages={"signalp6": str(tmp_path)})


def test_the_setup_command_passes_every_licensed_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    with patch("funsuite_bgc_np.cli.setup_all_tools", return_value=MagicMock(ok=True)) as setup:
        assert cli.main(
            [
                "setup", "--tools", "signalp6,deeploc2", "--log-dir", str(tmp_path / "a"),
                "--licensed-package", "signalp6=/a b", "--licensed-package", "DeepLoc2=/c",
            ]
        ) in (0, None)
    assert setup.call_args.kwargs["licensed_packages"] == {"signalp6": "/a b", "deeploc2": "/c"}
    with patch("funsuite_bgc_np.cli.setup_all_tools", return_value=MagicMock(ok=True)) as setup:
        cli.main(["setup", "--check-only", "--log-dir", str(tmp_path / "b")])
    assert setup.call_args.kwargs["licensed_packages"] is None
    with pytest.raises(SystemExit):
        cli.main(["setup", "--licensed-package", "signalp6", "--log-dir", str(tmp_path / "c")])


def test_the_variable_of_the_deeploc2_env_is_missing_only_once_it_was_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    """A user without the licence never gets a warning about FUNSUITE_DEEPLOC2_ENV; one whose setup stored it does."""
    from funsuite_bgc_np import setup_envs

    monkeypatch.setattr(setup_envs, "conda_stored_variables", lambda: {})
    missing = setup_envs.missing_env_variables({})
    assert "FUNSUITE_DEEPLOC2_ENV" not in missing["not_stored"] and "FUNSUITE_PARAS_ENV" in missing["not_stored"]
    monkeypatch.setattr(setup_envs, "conda_stored_variables", lambda: {"FUNSUITE_DEEPLOC2_ENV": "/p"})
    assert "FUNSUITE_DEEPLOC2_ENV" in setup_envs.missing_env_variables({})["stored_not_set"]
    assert setup_envs.TOOL_ENVS["deeploc2"].licensed and not setup_envs.TOOL_ENVS["paras"].licensed


def test_nothing_of_a_licensed_package_is_tracked_by_git() -> None:
    """The licence forbids redistribution: the installed copies are under the ignored third_party/ and no tracked
    file of the repository is named like a file of either package."""
    import subprocess

    root = Path(__file__).resolve().parents[1]
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=False, timeout=60
    ).stdout.splitlines()
    if not tracked:
        pytest.fail("git ls-files listed nothing: run the tests from a git checkout")
    forbidden = ("distilled_model_signalp6.pt", "ESM1b_alphabet.pkl", "_1Layer.ckpt", "_1Layer_memtype.ckpt")
    assert [name for name in tracked if name.endswith(forbidden) or "/DeepLoc2/" in name or "signalp-6-package" in name] == []
    ignored = subprocess.run(
        ["git", "-C", str(root), "check-ignore", "third_party/signalp6/x", "third_party/deeploc2/x"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert ignored.stdout.split() == ["third_party/signalp6/x", "third_party/deeploc2/x"]
