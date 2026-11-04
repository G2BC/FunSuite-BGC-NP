"""Tests for Phobius 1.01 installed from the user's own licensed copy (T306, board decision 77).

Every package here is a synthetic stand-in made by the test (a few bytes in the layout of the licensor's archive, ``phobius/``):
no file of Phobius is copied into the repository, as its licence ("academic users only", "private study, education or nonprofit
research") forbids redistributing it. The real install on the author's host (the user's ``phobius101_linux.tgz``, a run of
InterProScan's ``phobius`` member in its container) is recorded in the T306 card.

Covered: the copy and its manifest (``licensed_tools``: only the inner directory of a shared extraction directory, no licence file
recorded as such, the release the archive's hashes name), the layout guards (an edited ``phobius.pl``, a file that is not executable),
the pre-flight, the settings and ``licensed.conf`` InterProScan reads, the host side of the native route, the proteins InterProScan
does not give Phobius, and ``funsuite setup`` with and without ``--licensed-package``.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from funsuite_bgc_np import cli, interproscan, licensed_tools, phobius
from funsuite_bgc_np.licensed_tools import MANIFEST_NAME, NOT_CHOSEN, PHOBIUS, LicensedPackageError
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

#: The banner a stand-in decoder prints, as the real one does when started without a model.
DECODER_BANNER = f"decodeanhmm {phobius.PHOBIUS_DECODER_VERSION}"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing of a licensed package is ever downloaded: a unit test that opens a connection fails."""
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("a unit test of the licensed tools opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def make_phobius(
    parent: Path,
    *,
    version: str = "1.01",
    script: str | None = None,
    decoder: str | None = None,
    executable: bool = True,
    shared: bool = False,
) -> Path:
    """A synthetic Phobius package: the directory that holds ``phobius/`` (what ``tar -zxf phobius101_linux.tgz`` makes in ``parent``)."""
    package = parent
    inner = package / "phobius"
    inner.mkdir(parents=True)
    # the lines of the real script that matter: its interpreter and the decoder it names (rewritten by InterProScan in its own copy)
    (inner / "phobius.pl").write_text(
        script
        if script is not None
        else '#!/usr/bin/perl -w\nmy $PHOBIUS_DIR = "$FindBin::RealBin";\nmy $DECODEANHMM = "$PHOBIUS_DIR/decodeanhmm";\n# stand-in, not Phobius\n'
    )
    (inner / "decodeanhmm.64bit").write_text(
        decoder if decoder is not None else f"#!/bin/sh\necho '{DECODER_BANNER}'\necho 'Error: No modelfile given'\nexit 1\n"
    )
    (inner / "decodeanhmm").write_bytes(b"\x7fELF stand-in 32-bit decoder\n")
    (inner / "phobius.model").write_bytes(b"stand-in model\n")
    (inner / "phobius.options").write_text("# stand-in options\nPrintNumbers\n")
    (inner / "README").write_text(f"Phobius ver {version}\nA stand-in README.\n")
    (inner / "OPSD_SHEEP").write_text(">OPSD_SHEEP\nMNGTEGPNFYVPFSNKTGVV\n")
    (inner / ".DS_Store").write_bytes(b"\0\1")
    (inner / "._README").write_bytes(b"\0")
    for name in ("phobius.pl", "decodeanhmm.64bit", "decodeanhmm"):
        mode = 0o750 if executable else 0o640
        (inner / name).chmod(mode)
    if shared:
        (package / "unrelated-download.bin").write_bytes(b"not part of the package")
        (package / "other").mkdir()
        (package / "other" / "notes.txt").write_text("not part of the package\n")
    return package


@pytest.fixture
def install_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """``third_party/`` of a fresh checkout under ``tmp_path``: the default asset roots go there."""
    import funsuite_bgc_np.tool_assets as tool_assets

    base = tmp_path / "checkout" / "third_party"
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: base)
    return base / "phobius"


@pytest.fixture
def stand_in_release(monkeypatch: pytest.MonkeyPatch):
    """Phobius's package spec with a release made from a synthetic package (the real one pins the licensor's files, which a test never has)."""

    def adopt(package: Path, **changes) -> licensed_tools.PackageRelease:
        files = tuple(
            (path.relative_to(package).as_posix(), licensed_tools.sha256_of(path))
            for path in sorted((package / "phobius").iterdir())
            if not path.name.startswith((".", "._"))
        )
        release = licensed_tools.PackageRelease("phobius-stand-in.tgz", "ab" * 32, 123, files, "2026-11-04")
        monkeypatch.setitem(licensed_tools.PACKAGES, "phobius", dataclasses.replace(PHOBIUS, release=release, **changes))
        return release

    return adopt


def manifest_of(root: Path) -> dict:
    return json.loads((root / MANIFEST_NAME).read_text())


# --------------------------------------------------------------------------------------------------
# The package, its location and what InterProScan is told
# --------------------------------------------------------------------------------------------------


def test_the_default_location_is_third_party_and_the_variable_overrides_it(
    install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert phobius.phobius_dir() == install_dir
    assert phobius.phobius_program_dir() == install_dir / "phobius"
    assert phobius.interproscan_app_config() == {"phobius": {"dir": str(install_dir / "phobius")}}
    monkeypatch.setenv("FUNSUITE_PHOBIUS_DIR", str(tmp_path / "elsewhere"))
    assert phobius.phobius_dir() == (tmp_path / "elsewhere").resolve()
    assert phobius.interproscan_app_config()["phobius"] == {"dir": str((tmp_path / "elsewhere").resolve() / "phobius")}  # no mode
    assert licensed_tools.package_variable("phobius") == "FUNSUITE_PHOBIUS_PACKAGE"
    assert "phobius" in licensed_tools.LICENSED_TOOLS and "phobius" in KNOWN_TOOLS


def test_the_package_names_its_licensor_and_download_page_and_wraps_only_1_01() -> None:
    assert PHOBIUS.url == "https://software.sbc.su.se/phobius.html" and PHOBIUS.label == "Phobius 1.01"
    assert "Stockholm" in PHOBIUS.licensor and "academic" in PHOBIUS.licence_terms
    assert "nonprofit research" in PHOBIUS.licence_terms
    assert PHOBIUS.inner_dir == "phobius" and PHOBIUS.only_inner and PHOBIUS.version_prefix == "1.01"
    # the files InterProScan's SEARCH_PHOBIUS runs: the script, the 64-bit decoder its sed names, the model and the options
    assert set(PHOBIUS.required) == {
        "phobius/phobius.pl",
        "phobius/decodeanhmm.64bit",
        "phobius/phobius.model",
        "phobius/phobius.options",
    }
    assert licensed_tools.PHOBIUS_DECODER_TEXT == '/decodeanhmm";'  # the pattern of the sed in modules/phobius/main.nf
    assert phobius.PHOBIUS_IPS_CONTAINER == "interpro/phobius:1.01" and phobius.PHOBIUS_IPS_CONTAINER in interproscan.INTERPROSCAN_IMAGE_DIGESTS


def test_the_release_is_the_users_archive_by_name_size_and_sha256() -> None:
    release = licensed_tools.PHOBIUS_RELEASE
    assert release.archive == "phobius101_linux.tgz" and release.archive_bytes == 608_972
    assert release.archive_sha256 == "caf6256d04f8977578b8f0914ee4f4a5bf7bd82af1e67af3932c7762a6627f3e"
    names = [name for name, _ in release.files]
    assert names == sorted(names) and len(names) == 8 and all(name.startswith("phobius/") for name in names)
    assert all(len(sha) == 64 for _, sha in release.files)
    # every file the guard and the run need is in the table, with the sha256 the card recorded
    table = dict(release.files)
    assert table["phobius/phobius.pl"].startswith("4847c051") and table["phobius/decodeanhmm.64bit"].startswith("1d314da5")
    assert set(PHOBIUS.required) <= set(table)


# --------------------------------------------------------------------------------------------------
# The copy and its manifest
# --------------------------------------------------------------------------------------------------


def test_setup_copies_the_inner_directory_alone_and_records_what_it_knows(install_dir: Path, tmp_path: Path, stand_in_release) -> None:
    package = make_phobius(tmp_path / "downloads", shared=True)
    release = stand_in_release(package)
    said: list[str] = []
    manifest = licensed_tools.install_package("phobius", package, say=said.append)
    assert manifest == manifest_of(install_dir)
    paths = [record["path"] for record in manifest["files"]]
    assert paths == sorted(paths) and paths == [f"phobius/{name}" for name in sorted(
        ["OPSD_SHEEP", "README", "decodeanhmm", "decodeanhmm.64bit", "phobius.model", "phobius.options", "phobius.pl"]
    )]
    # the directory that held the package is shared with unrelated files: none of them is copied
    assert not (install_dir / "unrelated-download.bin").exists() and not (install_dir / "other").exists()
    assert not (install_dir / "phobius" / ".DS_Store").exists() and not (install_dir / "phobius" / "._README").exists()
    assert set(manifest["excluded"]) == {"phobius/.DS_Store", "phobius/._README"}
    assert manifest["tool"] == "phobius" and manifest["version"] == "1.01" and manifest["format"] == 1
    assert manifest["source"] == str(package.resolve())
    for record in manifest["files"]:
        assert record["size"] == (package / record["path"]).stat().st_size
        assert record["sha256"] == licensed_tools.sha256_of(package / record["path"])
    # the modes are kept: InterProScan starts the script and the decoder by name
    assert os.access(install_dir / "phobius" / "phobius.pl", os.X_OK) and os.access(install_dir / "phobius" / "decodeanhmm.64bit", os.X_OK)
    # no licence file in the archive: said, not invented
    assert manifest["licence_files"] == []
    assert manifest["licence_statement"]["licence_files_in_package"] == [] and manifest["licence_statement"]["verified"] is False
    assert "naming this package to 'funsuite setup'" in manifest["licence_statement"]["stated_by"]
    assert manifest["licence_statement"]["terms_url"] == "https://software.sbc.su.se/phobius.html"
    assert "private study, education or nonprofit research" in manifest["licence"] and "never redistributed" in manifest["licence"]
    assert manifest["release"] == {
        "archive": release.archive,
        "archive_sha256": release.archive_sha256,
        "archive_bytes": 123,
        "read_on": "2026-11-04",
        "files_checked": 7,
        "identical": True,
        "differing": [],
        "missing": [],
        "not_in_archive": [],
        "summary": "every file identical",
    }
    assert any("no licence file in the package" in line and "you hold the licence" in line for line in said)
    assert any("every file is identical to the one in phobius-stand-in.tgz" in line for line in said)
    assert not list(install_dir.parent.glob(".phobius.*"))
    assert licensed_tools.installed_problems("phobius", deep=True) == []


def test_a_file_that_differs_from_the_archive_is_recorded_and_not_refused(install_dir: Path, tmp_path: Path, stand_in_release) -> None:
    package = make_phobius(tmp_path / "downloads")
    stand_in_release(package)
    (package / "phobius" / "phobius.model").write_bytes(b"another model\n")  # not the file the release names
    (package / "phobius" / "notes.txt").write_text("added by the user\n")
    manifest = licensed_tools.install_package("phobius", package, say=lambda _m: None)
    release = manifest["release"]
    assert release["identical"] is False
    assert release["differing"] == ["phobius/phobius.model"] and release["not_in_archive"] == ["phobius/notes.txt"]
    assert release["summary"] == "1 file(s) differ (phobius/phobius.model); 1 not in the archive (phobius/notes.txt)"


def test_the_real_release_marks_a_stand_in_package_as_not_identical(install_dir: Path, tmp_path: Path) -> None:
    manifest = licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    assert manifest["release"]["identical"] is False and manifest["release"]["archive"] == "phobius101_linux.tgz"
    assert "phobius/phobius.pl" in manifest["release"]["differing"]


@pytest.mark.parametrize("which", ["package", "inner", "installed"])
def test_the_package_is_found_from_the_directory_the_user_names(install_dir: Path, tmp_path: Path, which: str) -> None:
    package = make_phobius(tmp_path / "downloads", shared=True)
    licensed_tools.install_package("phobius", package, root=tmp_path / "first" / "phobius", say=lambda _m: None)
    source = {"package": package, "inner": package / "phobius", "installed": tmp_path / "first" / "phobius"}[which]
    # "installed": the copy setup made, moved to another host (the rsync of docs/linux_host.md) and named there
    manifest = licensed_tools.install_package("phobius", source, say=lambda _m: None)
    assert manifest["version"] == "1.01"
    assert manifest["source"] == str((package if which != "installed" else tmp_path / "first" / "phobius").resolve())
    assert MANIFEST_NAME not in [record["path"] for record in manifest["files"]]
    assert not (install_dir / "unrelated-download.bin").exists()
    assert licensed_tools.installed_problems("phobius", deep=True) == []


def test_setting_up_again_from_the_same_package_copies_nothing(install_dir: Path, tmp_path: Path) -> None:
    package = make_phobius(tmp_path / "downloads")
    licensed_tools.install_package("phobius", package, say=lambda _m: None)
    script = install_dir / "phobius" / "phobius.pl"
    before = (script.stat().st_ino, (install_dir / MANIFEST_NAME).read_text())
    said: list[str] = []
    licensed_tools.install_package("phobius", package, say=said.append)
    assert (script.stat().st_ino, (install_dir / MANIFEST_NAME).read_text()) == before
    assert any("nothing copied" in line for line in said)


@pytest.mark.parametrize(
    ("damage", "needle"),
    [
        (lambda p: (p / "phobius" / "decodeanhmm.64bit").unlink(), "missing phobius/decodeanhmm.64bit"),
        (lambda p: (p / "phobius" / "phobius.model").unlink(), "missing phobius/phobius.model"),
        (lambda p: (p / "phobius" / "README").write_text("Phobius ver 2.0\n"), "FunSuite wraps Phobius 1.01"),
        (lambda p: (p / "phobius" / "README").write_text("no version here\n"), "states no version"),
        # a script InterProScan's sed cannot rewrite was edited (for instance by hand to name the 64-bit decoder): refused, not repaired
        (
            lambda p: (p / "phobius" / "phobius.pl").write_text('my $DECODEANHMM = "$PHOBIUS_DIR/decodeanhmm.64bit";\n'),
            "phobius/phobius.pl does not hold '/decodeanhmm\";': it was edited",
        ),
        (lambda p: (p / "phobius" / "decodeanhmm.64bit").chmod(0o640), "phobius/decodeanhmm.64bit is not executable"),
        (lambda p: (p / "phobius" / "phobius.pl").chmod(0o640), "phobius/phobius.pl is not executable"),
    ],
)
def test_a_source_that_is_not_the_package_is_refused_and_nothing_is_written(
    install_dir: Path, tmp_path: Path, damage, needle: str
) -> None:
    package = make_phobius(tmp_path / "downloads")
    damage(package)
    with pytest.raises(LicensedPackageError, match=needle):
        licensed_tools.install_package("phobius", package, say=lambda _m: None)
    assert not install_dir.exists()


def test_an_archive_a_missing_path_and_a_directory_without_the_package_are_refused(install_dir: Path, tmp_path: Path) -> None:
    archive = tmp_path / "phobius101_linux.tgz"
    archive.write_bytes(b"\x1f\x8b")
    with pytest.raises(LicensedPackageError, match="is a file; extract the archive"):
        licensed_tools.install_package("phobius", archive)
    with pytest.raises(LicensedPackageError, match="does not exist"):
        licensed_tools.install_package("phobius", tmp_path / "nowhere")
    (tmp_path / "empty").mkdir()
    with pytest.raises(LicensedPackageError, match="missing phobius/phobius.pl"):
        licensed_tools.install_package("phobius", tmp_path / "empty")


def test_a_directory_setup_did_not_make_is_never_deleted(install_dir: Path, tmp_path: Path) -> None:
    install_dir.mkdir(parents=True)
    (install_dir / "my-own-notes.txt").write_text("keep me\n")
    with pytest.raises(LicensedPackageError, match="was not installed by 'funsuite setup' and is left alone"):
        licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    assert (install_dir / "my-own-notes.txt").read_text() == "keep me\n"


# --------------------------------------------------------------------------------------------------
# The pre-flight
# --------------------------------------------------------------------------------------------------


def test_with_no_choice_recorded_it_is_not_chosen_naming_the_install_command(install_dir: Path) -> None:
    health = check_tool_health("phobius")
    assert health["ready"] is False and health["optional"] is True and health["installed"] is False
    (error,) = health["errors"]
    assert error.startswith(f"{NOT_CHOSEN}: no choice is recorded for Phobius 1.01. It is licensed by Stockholm University")
    assert "not installed" not in error
    assert "funsuite setup --tools phobius --licensed-package phobius=<the extracted directory>" in error
    assert "FUNSUITE_PHOBIUS_PACKAGE" in error and "software.sbc.su.se/phobius.html" in error


def test_a_variable_that_names_a_directory_without_a_copy_is_a_failure_not_optional(
    install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_PHOBIUS_DIR", str(tmp_path / "empty"))
    health = check_tool_health("phobius")
    assert health["ready"] is False and health["optional"] is False
    assert "FUNSUITE_PHOBIUS_DIR names this directory" in health["errors"][0]


def test_installed_it_is_ready_and_reports_its_version(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    health = check_tool_health("phobius")
    assert health["ready"] is True, health["errors"]
    assert health["version"] == "1.01" and health["assets"] == {"package": True, "decoder_64bit": True}
    assert deep_licensed_problems("phobius") == []


def test_a_run_checks_sizes_and_setup_checks_every_sha256(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    model = install_dir / "phobius" / "phobius.model"
    model.write_bytes(b"x" * model.stat().st_size)  # same size, other bytes
    assert check_tool_health("phobius")["ready"] is True
    (problem,) = deep_licensed_problems("phobius")
    assert "phobius/phobius.model does not match its sha256" in problem
    assert verify_tool(SETUP_STEP_BY_TOOL["phobius"])["ready"] is False
    model.write_bytes(b"short")
    health = check_tool_health("phobius")
    assert health["ready"] is False and "phobius/phobius.model is 5 bytes" in health["errors"][0]
    assert "funsuite setup --tools phobius --licensed-package phobius=<your copy>" in health["errors"][0]


def test_an_installed_script_that_lost_its_exec_bit_or_was_edited_makes_the_copy_not_ready(install_dir: Path, tmp_path: Path) -> None:
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    decoder = install_dir / "phobius" / "decodeanhmm.64bit"
    decoder.chmod(stat.S_IRUSR | stat.S_IWUSR)
    health = check_tool_health("phobius")
    assert health["ready"] is False and "phobius/decodeanhmm.64bit is not executable" in "\n".join(health["errors"])


# --------------------------------------------------------------------------------------------------
# What InterProScan is told
# --------------------------------------------------------------------------------------------------


def test_the_member_settings_name_the_installed_phobius_directory_and_no_mode(install_dir: Path, tmp_path: Path) -> None:
    assert interproscan.licensed_member_settings() == {}
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    settings = interproscan.licensed_member_settings()
    assert settings == {"Phobius": {"key": "phobius", "tool": "phobius", "dir": str(install_dir / "phobius")}}
    text = interproscan.licensed_config_text(settings)
    # the layout of docs/licensed_applications.md: params { appsConfig { phobius { dir = ... } } }, no mode
    assert text.count("phobius {\n      dir = '") == 1 and "mode" not in text
    assert f"dir = '{install_dir / 'phobius'}'" in text
    assert interproscan.expected_applications(settings) == [*interproscan.DEFAULT_APPLICATIONS, "Phobius"]
    assert interproscan.interproscan_images(["Phobius"]) == ["interpro/phobius:1.01", "interpro/groovy:4.0.27-1"]
    assert interproscan.licensed_member_notes(settings).keys() == {"SignalP-Euk"}
    # a copy that is not ready is left out of the run, as an absent one is
    (install_dir / "phobius" / "phobius.model").write_bytes(b"short")
    assert interproscan.licensed_member_settings() == {}


def test_both_licensed_members_share_one_licensed_config(install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    signalp = {"SignalP-Euk": {"key": "signalp_euk", "tool": "signalp6", "dir": "/opt/signalp6", "mode": "fast"}}
    text = interproscan.licensed_config_text({**signalp, **interproscan.licensed_member_settings()})
    assert text.index("phobius {") < text.index("signalp_euk {")  # sorted by member name
    assert "      mode = 'fast'\n" in text and text.count("mode") == 1


def test_phobius_is_a_member_a_run_can_ask_for_by_any_spelling() -> None:
    assert interproscan.member("phobius").licensed_tool == "phobius" and interproscan.member("Phobius").key == "phobius"
    assert interproscan.includes_phobius(["Pfam", "phobius"]) and not interproscan.includes_phobius(["Pfam", "SignalP-Euk"])


# --------------------------------------------------------------------------------------------------
# The proteins InterProScan does not give Phobius
# --------------------------------------------------------------------------------------------------


def test_a_protein_with_a_residue_outside_phobius_alphabet_is_named_in_the_run_record() -> None:
    proteins = [
        SimpleNamespace(gene_id="G1", sequence="MKLVAAGX"),  # X and U are accepted by InterProScan's FASTA writer
        SimpleNamespace(gene_id="G2", sequence="MKLVBAAG"),  # B, J, O and Z are dropped (modules/phobius/main.nf)
        SimpleNamespace(gene_id="G3", sequence="mklvaaju"),  # lower case is upper-cased first
        SimpleNamespace(gene_id="G4", sequence="MKLV*AAG"),  # outside the protein alphabet
        SimpleNamespace(gene_id="G5", sequence="MKLVAAGU"),
        SimpleNamespace(gene_id="G6", sequence="MOKLVAAG"),
        SimpleNamespace(gene_id="G7", sequence="MKZLVAAG"),
    ]
    assert phobius.skipped_proteins(proteins) == ["G2", "G3", "G4", "G6", "G7"]
    record = interproscan.record_phobius_proteins(proteins, ran=True)
    assert record["proteins"] == 7 and record["proteins_not_given"] == 5 and record["protein_ids"] == ["G2", "G3", "G4", "G6", "G7"]
    assert record["ran"] is True and "not 'no helix and no signal peptide'" in record["reason"]
    assert interproscan.record_phobius_proteins(proteins, ran=False) is None  # a run without Phobius keeps the record it always had
    many = [SimpleNamespace(gene_id=f"G{i}", sequence="MB") for i in range(250)]
    capped = interproscan.record_phobius_proteins(many, ran=True)
    assert capped["proteins_not_given"] == 250 and len(capped["protein_ids"]) == 200 and capped["protein_ids_listed"] == 200


# --------------------------------------------------------------------------------------------------
# The host side of the native route
# --------------------------------------------------------------------------------------------------


def stand_in_perl(path: Path, body: str) -> Path:
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def native_host(install_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An installed synthetic Phobius and a stand-in for ``/usr/bin/perl`` that loads every module."""
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "downloads"), say=lambda _m: None)
    perl = stand_in_perl(tmp_path / "perl", "echo ok")
    monkeypatch.setattr(phobius, "PHOBIUS_PERL", str(perl))
    return perl


def test_the_host_is_ready_for_a_native_run_when_perl_loads_the_modules_and_the_decoder_starts(native_host: Path) -> None:
    assert phobius.native_runtime_problems() == []


def test_a_host_without_the_scripts_interpreter_is_named(native_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(phobius, "PHOBIUS_PERL", str(tmp_path / "no-perl-here"))
    (problem,) = phobius.native_runtime_problems()
    assert "no-perl-here not found" in problem and "never edits your copy" in problem


def test_a_perl_that_cannot_load_a_module_phobius_uses_is_named(native_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(phobius, "PHOBIUS_PERL", str(stand_in_perl(tmp_path / "perl2", "echo \"Can't locate IPC/Open2.pm in @INC\" >&2; exit 2")))
    (problem,) = phobius.native_runtime_problems()
    assert "cannot load IPC::Open2, Fcntl, POSIX, FindBin" in problem and "Can't locate IPC/Open2.pm" in problem


def test_a_decoder_that_does_not_start_is_named_with_the_message_phobius_would_hide(native_host: Path, install_dir: Path) -> None:
    decoder = install_dir / "phobius" / "decodeanhmm.64bit"
    decoder.write_bytes(b"\x7fELF not a program\n")
    decoder.chmod(0o755)
    (problem,) = phobius.native_runtime_problems()
    assert "decodeanhmm.64bit does not start" in problem and "Could not read provided fasta sequence" in problem
    assert "noexec" in problem


@pytest.mark.parametrize(
    ("script", "needle"),
    [
        ("#!/bin/sh\necho 'something else'\n", "states no 'decodeanhmm <version>' banner"),
        ("#!/bin/sh\necho 'decodeanhmm 9.9'\n", "is decodeanhmm 9.9, not the 1.2211d of Phobius 1.01"),
    ],
)
def test_a_decoder_that_is_not_phobius_1_01_is_named(native_host: Path, install_dir: Path, script: str, needle: str) -> None:
    decoder = install_dir / "phobius" / "decodeanhmm.64bit"
    decoder.write_text(script)
    decoder.chmod(0o755)
    (problem,) = phobius.native_runtime_problems()
    assert needle in problem


def test_a_missing_decoder_names_the_install_command(native_host: Path, install_dir: Path) -> None:
    (install_dir / "phobius" / "decodeanhmm.64bit").unlink()
    (problem,) = phobius.native_runtime_problems()
    assert "decodeanhmm.64bit not found" in problem and "funsuite setup --tools phobius" in problem


def test_the_native_pre_flight_checks_phobius_only_when_a_run_asks_for_it(
    native_host: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np import interproscan_native

    monkeypatch.setattr(interproscan_native, "native_platform_problem", lambda *a, **k: None)
    monkeypatch.setattr(interproscan_native, "native_env_problems", lambda applications, deep=False: [])
    monkeypatch.setattr(interproscan_native, "launcher_problem", lambda install: None)
    monkeypatch.setattr(phobius, "PHOBIUS_PERL", str(tmp_path / "gone"))
    assert interproscan_native.native_problems(tmp_path, ["Pfam"], signalp=False) == []
    (problem,) = interproscan_native.native_problems(tmp_path, ["Pfam", "Phobius"], signalp=False)
    assert "Phobius:" in problem and "gone not found" in problem
    record = interproscan_native.native_record(["Pfam", "Phobius"], signalp=False, bin_dir=tmp_path)
    assert record["phobius"]["perl"] == str(tmp_path / "gone")
    assert record["phobius"]["decoder_version"] == phobius.PHOBIUS_DECODER_VERSION
    assert "Phobius" not in record["not_installed"] and "phobius" not in interproscan_native.native_record(["Pfam"], signalp=False, bin_dir=tmp_path)


# --------------------------------------------------------------------------------------------------
# funsuite setup
# --------------------------------------------------------------------------------------------------


def test_the_setup_step_is_licensed_needs_no_env_and_comes_before_interproscan() -> None:
    step = SETUP_STEP_BY_TOOL["phobius"]
    assert step.licensed and step.env is None and step.helpers == () and step.rule_envs == () and step.requires == ()
    assert SETUP_STEP_BY_TOOL["interproscan"].after == ("signalp6", "phobius")
    plan = [s.tool for s in setup_plan(["interproscan", "phobius"])]
    assert plan == ["phobius", "interproscan"]


@pytest.fixture
def mocked_phases(monkeypatch: pytest.MonkeyPatch):
    """The four phases of setup recorded; the licensed tools' own bootstrap and health are real."""
    calls: list[tuple] = []

    def bootstrap(tool, reporter=None, force=False, package=None):
        calls.append(("install", tool, package))
        if tool == "phobius":
            return bootstrap_tool(tool, reporter=reporter, package=package)  # the real one, imported before the patch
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


def test_when_it_is_not_chosen_setup_skips_it_and_still_succeeds(install_dir: Path, mocked_phases, capsys) -> None:
    report = setup_all_tools(tools=["phobius"], licensed=["none"])
    assert report.ok and report.outcomes["phobius"].state == OPTIONAL
    assert mocked_phases == []
    out = capsys.readouterr().out
    assert "Not chosen at setup, skipped: phobius" in out and "Not chosen at setup: phobius." in out


def test_a_given_copy_is_installed_then_verified_and_the_package_variable_is_the_default(
    install_dir: Path, tmp_path: Path, mocked_phases, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = make_phobius(tmp_path / "downloads", shared=True)
    report = setup_all_tools(tools=["phobius"], licensed_packages={"phobius": str(package)})
    assert report.ok and report.outcomes["phobius"].state == "ready"
    assert ("install", "phobius", package.resolve()) in mocked_phases and ("verify", "phobius") in mocked_phases
    assert manifest_of(install_dir)["source"] == str(package.resolve())
    shutil.rmtree(install_dir)
    mocked_phases.clear()
    monkeypatch.setenv("FUNSUITE_PHOBIUS_PACKAGE", str(package))
    assert setup_all_tools(tools=["phobius"]).ok
    assert ("install", "phobius", package.resolve()) in mocked_phases


def test_a_broken_package_fails_setup_with_the_reason(install_dir: Path, tmp_path: Path, mocked_phases) -> None:
    package = make_phobius(tmp_path / "downloads", version="2.0")
    report = setup_all_tools(tools=["phobius"], licensed_packages={"phobius": str(package)})
    assert not report.ok and report.outcomes["phobius"].state == "installation failed"
    assert "FunSuite wraps Phobius 1.01" in report.outcomes["phobius"].errors[0]


def test_licensed_package_names_are_checked_against_the_plan(tmp_path: Path) -> None:
    plan = setup_plan(["phobius"])
    assert licensed_sources(plan, {" Phobius ": str(tmp_path)}) == {"phobius": tmp_path.resolve()}
    with pytest.raises(ValueError, match="which --tools does not select: add it to --tools"):
        licensed_sources(setup_plan(["signalp6"]), {"phobius": str(tmp_path)})
    with pytest.raises(ValueError, match="licensed tools: signalp6, deeploc2, phobius"):
        licensed_sources(plan, {"antismash": str(tmp_path)})


def test_the_setup_command_passes_phobius_and_names_it_in_its_help(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    with patch("funsuite_bgc_np.cli.setup_all_tools", return_value=MagicMock(ok=True)) as setup:
        cli.main(["setup", "--tools", "phobius,interproscan", "--log-dir", str(tmp_path / "a"), "--licensed-package", "phobius=/x/phobius"])
    assert setup.call_args.kwargs["licensed_packages"] == {"phobius": "/x/phobius"}
    with pytest.raises(SystemExit):
        cli.main(["setup", "--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "signalp6, deeploc2, phobius" in help_text and "phobius/" in help_text


def test_nothing_of_the_package_is_tracked_by_git() -> None:
    """The licence forbids redistribution: the installed copy is under the ignored third_party/ and no tracked file is named like a file
    of the package (the licensor's archive holds ``phobius/phobius.pl``, ``decodeanhmm``, ``decodeanhmm.64bit``, ``phobius.model``,
    ``phobius.options``)."""
    import subprocess

    root = Path(__file__).resolve().parents[1]
    tracked = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=False, timeout=60).stdout.splitlines()
    if not tracked:
        pytest.fail("git ls-files listed nothing: run the tests from a git checkout")
    forbidden = ("decodeanhmm", "decodeanhmm.64bit", "phobius.model", "phobius.options", "phobius101_linux.tgz")
    assert [name for name in tracked if name.endswith(forbidden) or name.endswith("/phobius.pl") or "/third_party/phobius/" in name] == []
    ignored = subprocess.run(
        ["git", "-C", str(root), "check-ignore", "third_party/phobius/phobius/phobius.pl"], capture_output=True, text=True, check=False, timeout=60
    )
    assert ignored.stdout.split() == ["third_party/phobius/phobius/phobius.pl"]
