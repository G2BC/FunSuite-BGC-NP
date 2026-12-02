"""InterProScan 6.0.3.0: the member set, the install at setup, the pre-flight and the command (T80, T255).

``funsuite_bgc_np.interproscan`` installs every free member's data and images and the licensed members
whose copy the user installed, and verifies all of it offline before a run. The tests replace the
network (``urllib``), the clone (``git``) and the container engine (shell scripts on a ``PATH`` of their
own); ``tar`` is the real one. Nothing leaves the host.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.request
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from interproscan_testkit import (
    IPR_DATA_DIRS,
    IPR_DATABASES_JSON,
    IPR_NEXTFLOW_CONFIG,
    IPR_VERSIONS,
    PINNED_TREEGRAFTER,
    STAND_IN_FIXED_SHA256,
    STAND_IN_FIXED_TREEGRAFTER,
    STAND_IN_RELEASE_SHA256,
    STAND_IN_RELEASE_TREEGRAFTER,
    executable,
    fake_docker,
    fake_interproscan_install,
    install_record,
    stand_in_treegrafter_pins,
    write_treegrafter,
)

from funsuite_bgc_np import cassis, interproscan, interproscan_native
from funsuite_bgc_np.interproscan import (
    DEFAULT_APPLICATIONS,
    INTERPRO_DATA_VERSION,
    INTERPROSCAN_COMMIT,
    INTERPROSCAN_CONTAINER_ENGINES,
    INTERPROSCAN_DATA_ARCHIVES,
    INTERPROSCAN_DATA_URL,
    INTERPROSCAN_IMAGE_DIGESTS,
    INTERPROSCAN_VERSION,
    LICENSED_CONFIG,
    LICENSED_MEMBERS,
    MEMBERS,
    NOT_OFFERED,
    bootstrap_interproscan,
    build_interproscan_command,
    canonical_interproscan_application,
    check_interproscan,
    check_interproscan_health,
    container_engine_problem,
    container_engine_problems,
    container_engine_remedy,
    data_archives,
    detect_container_engine,
    expected_applications,
    find_interproscan,
    interproscan_container_problems,
    interproscan_data_problems,
    interproscan_dir,
    interproscan_images,
    interproscan_install_problems,
    interproscan_install_record,
    interproscan_no_engine_hint,
    interproscan_pipeline_version,
    interproscan_run_environment,
    licensed_config_files,
    licensed_config_problems,
    licensed_config_text,
    licensed_member_notes,
    managed_interproscan_dir,
    nextflow_image_file,
    nextflow_problem,
    nextflow_version,
    normalise_applications,
)


@pytest.fixture(autouse=True)
def _container_route_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests are the container route's and were written on macOS. On a Linux x86_64 host (the CI runners) setup's ``auto`` is the
    native route (T656, tested in tests/test_interproscan_native.py), so the host is stated: macOS arm64 unless a test names another."""
    real = interproscan_native.native_platform_problem

    def as_macos(system: str | None = None, machine: str | None = None) -> str | None:
        return real("darwin" if system is None else system, "arm64" if machine is None else machine)

    monkeypatch.setattr(interproscan, "native_platform_problem", as_macos)
    monkeypatch.setattr(interproscan_native, "native_platform_problem", as_macos)

# The conftest answers "not reported" for these three probes in every unit test (the host's engine is not read); the
# tests of the probes themselves run the functions as the module defined them, against an engine of their own.
_ENGINE_MEMORY_BYTES = interproscan.engine_memory_bytes
_ENGINE_ARCHITECTURE = interproscan.engine_architecture
_IMAGE_PLATFORM = interproscan.image_platform

#: The settings of an installed SignalP 6 copy, as :func:`interproscan.licensed_member_settings` gives them.
SIGNALP = {
    "SignalP-Euk": {"key": "signalp_euk", "tool": "signalp6", "dir": "/opt/third_party/signalp6", "mode": "fast"}
}
#: ... and of an installed Phobius copy (card T306): the directory is the installed ``phobius/``, and it has no mode.
PHOBIUS = {"Phobius": {"key": "phobius", "tool": "phobius", "dir": "/opt/third_party/phobius/phobius"}}


@pytest.fixture(autouse=True)
def _no_licensed_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    """No licensed copy is installed unless a test says so (conftest also hides the checkout's)."""
    monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: {})


@pytest.fixture(autouse=True)
def _stand_in_treegrafter(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake installs hold a stand-in for upstream's fixed TreeGrafter script (card T343): its sha256 is the pin for
    every unit test of this module (the real pins are ``PINNED_TREEGRAFTER``, checked by their own test). An integration
    test reads the real install, with the real pins."""
    if request.node.get_closest_marker("integration") is None:
        stand_in_treegrafter_pins(monkeypatch)


# ------------------------------------------------------------------------------
# The member set of 6.0.3.0 (decisions 32, 39, 40)
# ------------------------------------------------------------------------------


def test_the_default_set_is_every_free_member_of_the_release_but_tmbed() -> None:
    # docs/analyses.md at 6.0.3.0: every analysis without a separately licensed application, TMbed aside (card T329)
    assert DEFAULT_APPLICATIONS == (
        "AntiFam", "CATH-Gene3D", "CATH-FunFam", "CDD", "COILS", "DeepTMHMM2", "HAMAP", "MobiDB-lite",
        "NCBIFAM", "PANTHER", "Pfam", "PIRSF", "PIRSR", "PRINTS", "PROSITE-patterns", "PROSITE-profiles",
        "SFLD", "SMART", "SUPERFAMILY",
    )
    # FunFam and PANTHER included (decision 32); DeepTMHMM2, the free deep-learning member FunSuite runs, too
    assert {"CATH-FunFam", "PANTHER", "DeepTMHMM2"} <= set(DEFAULT_APPLICATIONS)
    assert {m.name for m in MEMBERS if m.ml} == {"DeepTMHMM2"}
    # TMbed is not run (decision 41, card T329: a near subset of DeepTMHMM2's output at 1.4-1.5 times its run time):
    # no member, no image pinned or pulled, and the record of a run or an install says why
    assert interproscan.member("TMbed") is None and canonical_interproscan_application("tmbed") is None
    assert "TMbed" not in DEFAULT_APPLICATIONS and "TMbed" in NOT_OFFERED and "decision" not in NOT_OFFERED["TMbed"] and "T329" not in NOT_OFFERED["TMbed"]
    assert not any("tmbed" in image for image in INTERPROSCAN_IMAGE_DIGESTS)
    # the licensed members are wired, never in the default set
    assert [m.name for m in LICENSED_MEMBERS] == ["SignalP-Euk", "Phobius"]
    assert all(m.licensed and m.name not in DEFAULT_APPLICATIONS for m in LICENSED_MEMBERS)
    assert [m.licensed_tool for m in LICENSED_MEMBERS] == ["signalp6", "phobius"]  # Phobius: card T306 (decision 77)
    assert set(NOT_OFFERED) == {"SignalP-Prok", "DeepTMHMM", "TMbed", "InterPro-N"}
    # DeepTMHMM2 is InterProScan's own image (decision 40), not DeepTMHMM 1.0
    deeptmhmm2 = next(m for m in MEMBERS if m.name == "DeepTMHMM2")
    assert deeptmhmm2.images == ("interpro/deeptmhmm2:0.1.0-ffccb76",) and deeptmhmm2.data is None


def test_every_archive_and_image_the_set_needs_is_pinned() -> None:
    needed = {("interpro", INTERPRO_DATA_VERSION), *data_archives(DEFAULT_APPLICATIONS, IPR_VERSIONS)}
    assert needed == set(INTERPROSCAN_DATA_ARCHIVES)
    assert all(re.fullmatch(r"[0-9a-f]{32}", md5) and size > 0 for md5, size in INTERPROSCAN_DATA_ARCHIVES.values())
    # CATH-Gene3D and CATH-FunFam share one archive, PROSITE patterns and profiles another
    assert data_archives(["CATH-Gene3D", "CATH-FunFam"], IPR_VERSIONS) == [("cath", "4.3.0")]
    assert data_archives(["PROSITE-patterns", "PROSITE-profiles"], IPR_VERSIONS) == [("prosite", "2026_01")]
    assert INTERPROSCAN_DATA_URL == "https://ftp.ebi.ac.uk/pub/software/unix/iprscan/6/6.0"
    images = interproscan_images([*DEFAULT_APPLICATIONS, *(m.name for m in LICENSED_MEMBERS)])
    assert set(images) == set(INTERPROSCAN_IMAGE_DIGESTS)
    assert all(re.fullmatch(r"sha256:[0-9a-f]{64}", digest) for digest in INTERPROSCAN_IMAGE_DIGESTS.values())
    # the FIND_DATABASES directories of the default set under InterPro 110.0
    assert "cath/4.3.0/gene3d" in IPR_DATA_DIRS and "cath/4.3.0/funfam" in IPR_DATA_DIRS
    assert "prosite/2026_01" in IPR_DATA_DIRS and "panther/19.0" in IPR_DATA_DIRS


def test_the_nextflow_env_is_the_smips_env() -> None:
    assert interproscan.NEXTFLOW_ENV_VAR == cassis.SMIPS_ENV_VAR
    assert interproscan.NEXTFLOW_ENV_FILE == cassis.SMIPS_ENV_FILE
    assert interproscan.NEXTFLOW_ENV_NAME == cassis.SMIPS_ENV_NAME
    assert set(cassis.SMIPS_APPLICATIONS) <= set(DEFAULT_APPLICATIONS)


@pytest.mark.parametrize(
    ("name", "canonical"),
    [
        ("PROSITE-patterns", "PROSITE-patterns"),
        ("PROSITE patterns", "PROSITE-patterns"),  # the name in conf/applications.config
        ("ProSitePatterns", "PROSITE-patterns"),  # InterProScan 5
        ("prosite_patterns", "PROSITE-patterns"),
        ("NCBIfam", "NCBIFAM"),
        ("superfamily", "SUPERFAMILY"),
        ("PANTHER", "PANTHER"),
        ("gene3d", "CATH-Gene3D"),  # an appsConfig alias
        ("funfam", "CATH-FunFam"),
        ("MobiDB Lite", "MobiDB-lite"),  # the databases.json spelling
        ("signalp_euk", "SignalP-Euk"),
        ("deeptmhmm2", "DeepTMHMM2"),
        ("PfamA", None),  # smips.pl's InterProScan 5.19-5.33 name is not an InterProScan 6 name
        ("SignalP-Prok", None),  # offered by the release, not run by FunSuite
        ("DeepTMHMM", None),
        ("InterPro-N", None),
    ],
)
def test_canonical_application_names_follow_the_upstream_normalisation(name: str, canonical: str | None) -> None:
    assert canonical_interproscan_application(name) == canonical


def test_normalise_applications() -> None:
    assert normalise_applications(None) == list(DEFAULT_APPLICATIONS)
    assert normalise_applications(None, default=("Pfam",)) == ["Pfam"]
    assert normalise_applications(" Pfam, gene3d ,funfam") == ["Pfam", "CATH-Gene3D", "CATH-FunFam"]
    assert normalise_applications("Pfam,NoSuchThing") == ["Pfam", "NoSuchThing"]  # refused at pre-flight
    with pytest.raises(ValueError, match="must not be empty"):
        normalise_applications(" , ")


# ------------------------------------------------------------------------------
# Locations and the install record
# ------------------------------------------------------------------------------


def test_find_interproscan_resolution(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    third_party = tmp_path / "third_party"
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: third_party)
    # The default is the install of `funsuite setup`, named after the pinned release.
    managed = third_party / "interproscan-6.0.3.0"
    assert managed_interproscan_dir() == managed
    assert interproscan_dir() == managed
    assert find_interproscan() is None
    install = fake_interproscan_install(tmp_path / "elsewhere")
    # explicit directory; an install needs pipeline/main.nf
    assert find_interproscan(install) == str(install.resolve())
    assert find_interproscan(tmp_path / "nowhere") is None
    # FUNSUITE_INTERPROSCAN_DIR beats the managed install
    fake_interproscan_install(third_party)
    assert find_interproscan() == str(managed)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    assert interproscan_dir() == install.resolve()
    assert find_interproscan() == str(install.resolve())
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(tmp_path / "empty"))
    assert find_interproscan() is None
    # InterProScan 6 has no executable of its own: nothing is looked up on PATH
    with patch("funsuite_bgc_np.interproscan.shutil.which", return_value="/usr/bin/interproscan.sh"):
        assert find_interproscan() is None


def test_interproscan_pipeline_version_reads_the_manifest(tmp_path: Path) -> None:
    install = fake_interproscan_install(tmp_path)
    assert interproscan_pipeline_version(install) == INTERPROSCAN_VERSION == "6.0.3.0"
    old = fake_interproscan_install(tmp_path / "old", version="6.0.2.2")
    assert interproscan_pipeline_version(old) == "6.0.2.2"
    (old / "pipeline" / "nextflow.config").write_text('params {\n    version = "1"\n}\n')
    assert interproscan_pipeline_version(old) is None  # a version outside manifest {} is not it
    assert interproscan_pipeline_version(tmp_path / "nowhere") is None


# ------------------------------------------------------------------------------
# Pre-flight: data, images, licensed members, Nextflow
# ------------------------------------------------------------------------------


def test_interproscan_data_problems_mirror_find_databases(tmp_path: Path) -> None:
    install = fake_interproscan_install(tmp_path)
    assert interproscan_data_problems(install) == []
    assert interproscan_data_problems(install, ["pfam", "NCBIfam", "COILS", "DeepTMHMM2"]) == []
    # TMbed is no member FunSuite runs (card T329): asked for by name, it is refused, saying so
    [refused] = interproscan_data_problems(install, ["Pfam", "tmbed"])
    assert refused.startswith("TMbed: an application of InterProScan 6.0.3.0 that FunSuite does not run: TMbed 1.0.2")
    assert "decision" not in refused and "T329" not in refused and refused.endswith("Remove it from --applications / smips.applications.")

    # a missing database directory is named with its member, CATH's at its subdirectory
    (install / "data" / "pfam" / "38.2").rmdir()
    (install / "data" / "cath" / "4.3.0" / "funfam").rmdir()
    [problem] = interproscan_data_problems(install)
    assert f"Pfam: {install / 'data' / 'pfam' / '38.2'}" in problem
    assert f"CATH-FunFam: {install / 'data' / 'cath' / '4.3.0' / 'funfam'}" in problem
    assert "CATH-Gene3D" not in problem
    assert "funsuite setup --tools interproscan" in problem and "--interproscan-tsv" in problem
    assert interproscan_data_problems(install, ["SUPERFAMILY", "CATH-Gene3D"]) == []

    # a member the install does not hold (a licensed one without its copy) is refused, with the reason
    [problem] = interproscan_data_problems(install, ["SUPERFAMILY", "SignalP-Euk"])
    assert "not installed by 'funsuite setup'" in problem and "SignalP-Euk" in problem
    assert "not chosen at setup" in problem and "until T" not in problem and "not installed (licensed" not in problem
    # a member another install did not record is refused too (it would be downloaded)
    partial = fake_interproscan_install(tmp_path / "partial", applications=["Pfam"])
    [problem] = interproscan_data_problems(partial, ["Pfam", "PANTHER"])
    assert "not installed by 'funsuite setup'" in problem and "PANTHER" in problem
    # a name that is no application of the release
    [problem] = interproscan_data_problems(install, ["SUPERFAMILY", "PfamA"])
    assert "PfamA: not an application of InterProScan 6.0.3.0" in problem and "SignalP-Prok" in problem

    # without the InterPro release nothing else can be resolved
    bare = fake_interproscan_install(tmp_path / "bare", data=False)
    [problem] = interproscan_data_problems(bare)
    assert f"InterPro {INTERPRO_DATA_VERSION} data missing" in problem
    assert str(bare / "data" / "interpro" / INTERPRO_DATA_VERSION / "databases.json") in problem

    # a release that does not list a member
    listing = install / "data" / "interpro" / INTERPRO_DATA_VERSION / "databases.json"
    listing.write_text(json.dumps({"Pfam": "38.2"}), encoding="utf-8")
    assert "NCBIFAM: no entry in databases.json" in interproscan_data_problems(install, ["NCBIFAM"])[0]
    listing.write_text("not json", encoding="utf-8")
    assert "Unreadable" in interproscan_data_problems(install)[0]


def test_interproscan_images_and_nextflow_image_names() -> None:
    assert interproscan_images(DEFAULT_APPLICATIONS) == [
        "interpro/hmmer:3.3",
        "interpro/cath:0.16.10",
        "interpro/cdd:1.0",
        "interpro/ncoils:2.2.1",
        "interpro/deeptmhmm2:0.1.0-ffccb76",
        "interpro/pftools:3.2.12",
        "interpro/idrpred:1.0.3",
        "interpro/panther:1.0",
        "interpro/fingerprintscan:3.597.ebiftp",
        "interpro/sfld:ebiftp",
        "interpro/smart:1.0",
        "interpro/groovy:4.0.27-1",
    ]
    assert interproscan_images(["Pfam", "ncbifam"]) == ["interpro/hmmer:3.3", "interpro/groovy:4.0.27-1"]
    assert interproscan_images(["SignalP-Euk"]) == ["interpro/signalp:6.0i", "interpro/groovy:4.0.27-1"]
    assert interproscan_images(["NoSuchThing"]) == ["interpro/groovy:4.0.27-1"]
    # Nextflow's SingularityCache.simpleName
    assert nextflow_image_file("interpro/hmmer:3.3") == "interpro-hmmer-3.3.img"
    assert nextflow_image_file("interpro/groovy:4.0.27-1") == "interpro-groovy-4.0.27-1.img"


def test_container_engine_problem_and_detection(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    assert container_engine_problem("docker") == "'docker' not found on PATH"
    assert detect_container_engine() is None
    assert "Docker, Podman, Apptainer or SingularityCE" in interproscan_no_engine_hint()
    executable(
        bin_dir / "docker",
        'echo "Cannot connect to the Docker daemon at unix:///var/run/docker.sock." >&2\nexit 1\n',
    )
    assert container_engine_problem("docker") == (
        "'docker info' failed: Cannot connect to the Docker daemon at unix:///var/run/docker.sock."
    )
    assert detect_container_engine() is None
    executable(bin_dir / "apptainer", '[ "$1" = --version ] && echo "apptainer version 1.3.4"\n')
    assert container_engine_problem("apptainer") is None
    assert detect_container_engine() == "apptainer"
    executable(bin_dir / "podman", '[ "$1" = info ] && echo "host: {}"\n')
    assert detect_container_engine() == "podman"  # docker (down) < podman < apptainer


def test_interproscan_container_problems(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    monkeypatch.setenv("PATH", str(bin_dir))
    fake_docker(bin_dir, ["interpro/hmmer:3.3", "interpro/groovy:4.0.27-1"])
    install = fake_interproscan_install(tmp_path)
    [problem] = interproscan_container_problems(install)
    assert "interpro/cath:0.16.10 (not in the local docker images)" in problem
    assert "interpro/deeptmhmm2:0.1.0-ffccb76 (not in the local docker images)" in problem
    assert "tmbed" not in problem  # TMbed is not run (card T329): its image is never expected
    assert "interpro/hmmer:3.3" not in problem and "Nextflow would pull them" in problem
    assert interproscan_container_problems(install, ["Pfam", "NCBIFAM"]) == []
    fake_docker(bin_dir, interproscan_images())
    assert interproscan_container_problems(install) == []

    # an image at another digest than the pin is the tag moved upstream: Nextflow would not pull it,
    # but the run would not be the pinned one
    other = "sha256:" + "1" * 64
    fake_docker(bin_dir, interproscan_images(), digests={"interpro/panther:1.0": other})
    [problem] = interproscan_container_problems(install)
    assert f"interpro/panther:1.0 (local image is {other}, not the pinned " in problem

    # the engine the images were pulled with must still run
    executable(bin_dir / "docker", "echo 'Cannot connect to the Docker daemon' >&2; exit 1\n")
    [problem] = interproscan_container_problems(install)
    assert "docker containers" in problem and "Cannot connect to the Docker daemon" in problem

    # Apptainer/Singularity: image files in the install's library directory
    executable(bin_dir / "apptainer", "echo 'apptainer version 1.3.4'\n")
    appt = fake_interproscan_install(tmp_path / "appt", engine="apptainer")
    [problem] = interproscan_container_problems(appt)
    assert str(appt / "containers") in problem
    (appt / "containers").mkdir()
    for image in interproscan_images():
        (appt / "containers" / nextflow_image_file(image)).touch()
    assert interproscan_container_problems(appt) == []
    assert interproscan_run_environment(appt, "apptainer")["NXF_APPTAINER_LIBRARYDIR"] == str(appt / "containers")
    assert interproscan_run_environment(appt, "docker")["NXF_OFFLINE"] == "true"

    # no record: the install was not made by funsuite setup
    unrecorded = fake_interproscan_install(tmp_path / "manual", engine=None)
    [problem] = interproscan_container_problems(unrecorded)
    assert "No container engine recorded" in problem and "funsuite setup" in problem


def test_licensed_config_follows_the_copies_installed(tmp_path: Path) -> None:
    text = licensed_config_text(SIGNALP)
    # the layout of docs/licensed_applications.md, in single-quoted Groovy strings (no $ interpolation)
    assert "params {\n  appsConfig {\n    signalp_euk {\n" in text
    assert "      dir = '/opt/third_party/signalp6'\n      mode = 'fast'\n" in text
    assert licensed_config_text({"SignalP-Euk": {**SIGNALP["SignalP-Euk"], "dir": "/a'b\\$c"}}).count(
        "dir = '/a\\'b\\\\$c'"
    ) == 1

    install = fake_interproscan_install(tmp_path)
    assert licensed_config_problems(install, {}) == []
    # a copy installed after InterProScan was set up: a run would silently skip it
    [problem] = licensed_config_problems(install, SIGNALP)
    assert "SignalP-Euk: your copy is installed (/opt/third_party/signalp6)" in problem
    assert "funsuite setup --tools interproscan" in problem
    # set up with it: record and licensed.conf agree
    record = install_record([*DEFAULT_APPLICATIONS, "SignalP-Euk"], licensed=SIGNALP)
    (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
    (install / LICENSED_CONFIG).write_text(text, encoding="utf-8")
    assert licensed_config_problems(install, SIGNALP) == []
    # written by an earlier version: another header comment, the same settings, so no setup is asked for again
    earlier = text.replace("(FunSuite-BGC-NP)", "(FunSuite-BGC-NP, an earlier version)")
    assert earlier != text and earlier.startswith("// Written by 'funsuite setup'")
    (install / LICENSED_CONFIG).write_text(earlier, encoding="utf-8")
    assert licensed_config_problems(install, SIGNALP) == []
    (install / LICENSED_CONFIG).write_text(text, encoding="utf-8")
    # edited by hand, or gone
    (install / LICENSED_CONFIG).write_text(text.replace("fast", "slow"), encoding="utf-8")
    [problem] = licensed_config_problems(install, SIGNALP)
    assert "missing or was changed by hand" in problem
    (install / LICENSED_CONFIG).unlink()
    assert "missing or was changed by hand" in licensed_config_problems(install, SIGNALP)[0]
    # the copy was removed after setup: the install names a directory without it
    [problem, *_] = licensed_config_problems(install, {})
    assert "SignalP-Euk: the InterProScan install" in problem and "no longer holds a usable installed copy" in problem
    # a licensed.conf without any licensed copy
    plain = fake_interproscan_install(tmp_path / "plain")
    (plain / LICENSED_CONFIG).write_text(text, encoding="utf-8")
    assert "exists although no licensed member is installed" in licensed_config_problems(plain, {})[0]
    # a run of a licensed member reads licensed.conf with -c; a run without one does not
    (install / LICENSED_CONFIG).write_text(text, encoding="utf-8")
    assert licensed_config_files(install, ["Pfam", "SignalP-Euk"]) == [install / LICENSED_CONFIG]
    assert licensed_config_files(install, ["Pfam"]) == []


def test_licensed_member_notes_say_not_chosen_and_name_the_command_that_gives_the_copy() -> None:
    # Decisions 77 and 78 (T306 item 3 replaced by T668): a licensed member is the user's choice at setup; one not chosen is "not chosen at
    # setup", never "not installed", and the note names the command that gives the copy.
    notes = licensed_member_notes({})
    assert set(notes) == {"SignalP-Euk", "Phobius"}
    assert notes["SignalP-Euk"].startswith("SignalP-Euk: not chosen at setup: no choice is recorded for SignalP 6.0 (fast). ")
    assert "--licensed-package signalp6=" in notes["SignalP-Euk"] and "--tools signalp6,interproscan" in notes["SignalP-Euk"]
    assert notes["Phobius"].startswith("Phobius: not chosen at setup: no choice is recorded for Phobius 1.01. It is licensed by Stockholm University")
    assert "software.sbc.su.se/phobius.html" in notes["Phobius"] and "--licensed-package phobius=" in notes["Phobius"]
    assert "--tools phobius,interproscan" in notes["Phobius"] and "FUNSUITE_PHOBIUS_PACKAGE" in notes["Phobius"]
    assert all("until T" not in note and "no installer" not in note for note in notes.values())
    assert set(licensed_member_notes(SIGNALP)) == {"Phobius"} and set(licensed_member_notes(PHOBIUS)) == {"SignalP-Euk"}
    assert licensed_member_notes({**SIGNALP, **PHOBIUS}) == {}
    assert expected_applications({}) == list(DEFAULT_APPLICATIONS)
    assert expected_applications(SIGNALP) == [*DEFAULT_APPLICATIONS, "SignalP-Euk"]
    assert expected_applications(PHOBIUS) == [*DEFAULT_APPLICATIONS, "Phobius"]
    assert expected_applications({**PHOBIUS, **SIGNALP}) == [*DEFAULT_APPLICATIONS, "SignalP-Euk", "Phobius"]


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ('echo "      N E X T F L O W"; echo "      version 26.04.3 build 12259"\n', None),
        ('echo "      version 25.10.4 build 10000"\n', None),
        ('echo "      version 24.10.5 build 5935"\n', "is Nextflow 24.10.5; InterProScan 6.0.3.0 requires >= 25.10.4"),
        (
            (
                "echo 'Cannot find Java or it'\"'\"'s a wrong version -- please make sure that Java 17 "
                "or later (up to 26) is installed' >&2; exit 1\n"
            ),
            "Java 17 or later (up to 26) is installed",
        ),
    ],
)
def test_nextflow_problem(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, script: str, expected: str | None) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    executable(tmp_path / "bin" / "nextflow", script)
    problem = nextflow_problem()
    if expected is None:
        assert problem is None
    else:
        assert expected in problem and "workflow/envs/smips.yaml" in problem


def test_nextflow_problem_without_nextflow_and_its_version(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    problem = nextflow_problem()
    assert "'nextflow' (>= 25.10.4) not found on PATH" in problem and "funsuite-smips" in problem
    assert nextflow_version() is None
    # probed offline, as the pre-flight never lets Nextflow reach the network
    executable(tmp_path / "bin" / "nextflow", 'echo "version 26.04.3 build 12259 offline=$NXF_OFFLINE"\n')
    assert nextflow_version() == "26.04.3"


def test_check_interproscan_items(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party")
    monkeypatch.setattr("funsuite_bgc_np.interproscan.nextflow_problem", lambda: None)
    managed = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"

    checks = check_interproscan()
    [problem] = checks["interproscan_pipeline"]
    assert f"not installed in {managed}" in problem and "Run 'funsuite setup --tools interproscan'" in problem
    assert "6.4 GB" in problem and "--interproscan-tsv" in problem
    assert checks["interproscan_data"] == checks["interproscan_containers"] == checks["nextflow"] == []
    [problem] = check_interproscan(tmp_path / "elsewhere")["interproscan_pipeline"]
    assert f"not installed in {tmp_path / 'elsewhere'}" in problem

    fake_interproscan_install(tmp_path / "third_party")
    with patch("funsuite_bgc_np.interproscan.interproscan_container_problems", return_value=[]) as images:
        assert all(problems == [] for problems in check_interproscan().values())
        images.assert_called_with(str(managed), list(DEFAULT_APPLICATIONS))
        assert all(problems == [] for problems in check_interproscan(applications=["Pfam"]).values())
    images.assert_called_with(str(managed), ["Pfam"])
    # the release, the data, the licensed members and Nextflow are each reported
    (managed / "pipeline" / "nextflow.config").write_text(
        IPR_NEXTFLOW_CONFIG.replace("{version}", "6.0.2.2"), encoding="utf-8"
    )
    (managed / "data" / "ncbifam" / "20.0").rmdir()
    (managed / LICENSED_CONFIG).write_text("params {}\n", encoding="utf-8")
    monkeypatch.setattr("funsuite_bgc_np.interproscan.nextflow_problem", lambda: "no nextflow")
    with patch("funsuite_bgc_np.interproscan.interproscan_container_problems", return_value=[]):
        checks = check_interproscan()
        smips = check_interproscan(applications=["Pfam", "NCBIFAM"])
    assert "has release 6.0.2.2; FunSuite requires 6.0.3.0" in checks["interproscan_pipeline"][0]
    assert "NCBIFAM: " in checks["interproscan_data"][0]
    assert "exists although no licensed member is installed" in checks["interproscan_licensed"][0]
    assert checks["nextflow"] == ["no nextflow"]
    # a run of free members only is not concerned by the licensed configuration
    assert smips["interproscan_licensed"] == []


def test_check_interproscan_health_notes_the_licensed_members_and_stays_ready(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(fake_interproscan_install(tmp_path)))
    monkeypatch.setattr("funsuite_bgc_np.interproscan.nextflow_problem", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.interproscan.interproscan_container_problems", lambda *_: [])
    health = check_interproscan_health()
    assert health["ready"] is True, health["errors"]
    assert health["version"] == "6.0.3.0" and health["applications"] == list(DEFAULT_APPLICATIONS)
    assert [note.split(":")[0] for note in health["notes"]] == ["SignalP-Euk", "Phobius"]
    assert health["assets"] == {
        "interproscan_pipeline": True,
        "interproscan_data": True,
        "interproscan_containers": True,
        "interproscan_engine_memory": True,
        "interproscan_licensed": True,
    }
    # an installed copy the install does not run makes it not ready, with the remedy
    monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: SIGNALP)
    health = check_interproscan_health()
    assert health["ready"] is False and health["assets"]["interproscan_licensed"] is False
    assert any("SignalP-Euk: your copy is installed" in error for error in health["errors"])
    assert [note.split(":")[0] for note in health["notes"]] == ["Phobius"]


# ------------------------------------------------------------------------------
# The command line of a run
# ------------------------------------------------------------------------------


def test_build_interproscan_command_for_the_full_set(tmp_path: Path) -> None:
    install = "/opt/interproscan-6.0.3.0"
    cmd = build_interproscan_command(
        install,
        "/run/proteins.faa",
        "/run/ips",
        engine="docker",
        cpus=4,
        applications=[*DEFAULT_APPLICATIONS, "SignalP-Euk"],
        work_dir="/run/work",
        log_file="/run/nextflow.log",
        formats=("tsv", "json"),
        outprefix="sample",
        goterms=True,
        pathways=True,
        max_workers=2,
        config_files=[f"{install}/licensed.conf"],
    )
    assert cmd == [
        "nextflow", "-log", "/run/nextflow.log",
        "run", f"{install}/pipeline/main.nf",
        "-profile", "docker",
        "-c", f"{install}/licensed.conf",
        "-work-dir", "/run/work",
        "--input", "/run/proteins.faa",
        "--datadir", f"{install}/data",
        "--interpro", "110.0",
        "--skip-interpro-version-check",
        "--applications", ",".join([*DEFAULT_APPLICATIONS, "SignalP-Euk"]),
        "--formats", "tsv,json",
        "--outdir", "/run/ips",
        "--outprefix", "sample",
        "--goterms",
        "--pathways",
        "--cpus", "4",
        "--max-workers", "2",
        "--no-matches-api",
    ]
    # never --run-ml: the deep-learning members run because --applications names them
    assert "--run-ml" not in cmd
    default = build_interproscan_command(install, "p.faa", ".", engine="docker", cpus=1)
    assert default[default.index("--applications") + 1] == ",".join(DEFAULT_APPLICATIONS)
    assert "--goterms" not in default and "-c" not in default and "--cpus" not in default


# ------------------------------------------------------------------------------
# bootstrap_interproscan: downloads, clone and engine are mocked; nothing leaves the host
# ------------------------------------------------------------------------------


def _tarball(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _fake_data_archives() -> dict[tuple[str, str], bytes]:
    """One tarball per pinned archive, laid out as the EBI archives unpack (``<archive>/<version>/``)."""
    archives = {
        ("interpro", INTERPRO_DATA_VERSION): _tarball(
            {
                f"interpro/{INTERPRO_DATA_VERSION}/databases.json": json.dumps(IPR_DATABASES_JSON).encode(),
                f"interpro/{INTERPRO_DATA_VERSION}/goterms.json": b"{}",
            }
        )
    }
    files: dict[tuple[str, str], dict[str, bytes]] = {}
    for rel in IPR_DATA_DIRS:
        archive, version = rel.split("/")[:2]
        files.setdefault((archive, version), {})[f"{rel}/README"] = b"data\n"
    archives.update({key: _tarball(content) for key, content in files.items()})
    return archives


class _FakeEbi:
    """``urllib.request.urlopen`` over the EBI FTP layout, with the published ``.md5`` files, and GitHub's raw file of
    upstream's fixed TreeGrafter script (``treegrafter``: what it answers, by default the stand-in, card T343)."""

    def __init__(
        self,
        archives: dict[tuple[str, str], bytes],
        versions: str = '["109.0", "110.0"]',
        treegrafter: bytes = STAND_IN_FIXED_TREEGRAFTER,
    ):
        self.archives = {f"{INTERPROSCAN_DATA_URL}/{d}/{d}-{v}.tar.gz": payload for (d, v), payload in archives.items()}
        self.published = {url: hashlib.md5(p).hexdigest() for url, p in self.archives.items()}
        self.versions = versions
        self.treegrafter = treegrafter
        self.calls: list[str] = []

    def __call__(self, request: urllib.request.Request, timeout: float | None = None) -> io.BytesIO:
        url = request.full_url
        self.calls.append(url)
        if url == interproscan.TREEGRAFTER_FIX_URL:
            return io.BytesIO(self.treegrafter)
        if url == f"{INTERPROSCAN_DATA_URL}/versions.json":
            return io.BytesIO(f'{{"interpro": {self.versions}}}'.encode())
        if url.endswith(".md5"):
            return io.BytesIO(f"{self.published[url[:-4]]}  {url.rsplit('/', 1)[1][:-4]}\n".encode())
        return io.BytesIO(self.archives[url])


class _FakeHost:
    """``subprocess.run`` for git, tar (real) and a docker holding the images it pulled."""

    def __init__(self, commit: str = INTERPROSCAN_COMMIT, digests: dict[str, str] | None = None):
        self.commit = commit
        self.digests = {**INTERPROSCAN_IMAGE_DIGESTS, **(digests or {})}
        self.images: set[str] = set()
        self.commands: list[list[str]] = []
        self.real_run = subprocess.run

    def __call__(self, command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        command = [str(c) for c in command]
        self.commands.append(command)
        if command[:2] == ["git", "clone"]:
            pipeline = Path(command[-1])
            pipeline.mkdir(parents=True)
            (pipeline / ".git").mkdir()  # what a real clone has
            (pipeline / "main.nf").write_text("workflow {}\n", encoding="utf-8")
            (pipeline / "nextflow.config").write_text(
                IPR_NEXTFLOW_CONFIG.replace("{version}", INTERPROSCAN_VERSION), encoding="utf-8"
            )
            write_treegrafter(pipeline.parent, STAND_IN_RELEASE_TREEGRAFTER)  # the release's own script (card T326)
            return subprocess.CompletedProcess(command, 0, "", "")
        if command[:2] == ["git", "-C"]:
            return subprocess.CompletedProcess(command, 0, f"{self.commit}\n", "")
        if command[0] == "tar":
            return self.real_run(command, **kwargs)
        if command[:3] == ["docker", "image", "inspect"]:
            image = command[-1]
            if image not in self.images:
                return subprocess.CompletedProcess(command, 1, "", "No such image")
            if "RepoDigests" in command[4]:
                repository = image.split(":", 1)[0]
                return subprocess.CompletedProcess(command, 0, json.dumps([f"{repository}@{self.digests[image]}"]), "")
            return subprocess.CompletedProcess(command, 0, "123456\n", "")
        if command[:2] == ["docker", "pull"]:
            self.images.add(command[-1])
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(f"unexpected command {command}")


def _pinned(archives: dict[tuple[str, str], bytes]) -> dict[tuple[str, str], tuple[str, int]]:
    return {key: (hashlib.md5(p).hexdigest(), len(p)) for key, p in archives.items()}


def _bootstrap_context(tmp_path: Path, ebi: _FakeEbi, host: _FakeHost, archives) -> ExitStack:
    stack = ExitStack()
    stack.enter_context(patch("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party"))
    stack.enter_context(patch.dict(os.environ, {}, clear=False))
    os.environ.pop("FUNSUITE_INTERPROSCAN_DIR", None)
    stack.enter_context(patch("funsuite_bgc_np.interproscan.container_engine_problem", return_value=None))
    stack.enter_context(patch("funsuite_bgc_np.interproscan.INTERPROSCAN_DATA_ARCHIVES", _pinned(archives)))
    stack.enter_context(patch("funsuite_bgc_np.interproscan.urllib.request.urlopen", side_effect=ebi))
    stack.enter_context(patch("funsuite_bgc_np.interproscan.subprocess.run", side_effect=host))
    # the commit of the clone is read by provenance.git_commit_or_reason (T645), through run_process: the same stand-in answers it
    stack.enter_context(patch("funsuite_bgc_np.provenance.run_process", side_effect=lambda command, **kwargs: host(command)))
    return stack


#: The archives of the default set, in the order setup installs them (InterPro first, then by member).
ARCHIVE_ORDER = [
    ("interpro", "110.0"), ("antifam", "8.0"), ("cath", "4.3.0"), ("cdd", "3.21"), ("hamap", "2026_01"),
    ("ncbifam", "20.0"), ("panther", "19.0"), ("pfam", "38.2"), ("pirsf", "3.10"), ("pirsr", "2025_05"),
    ("prints", "42.0"), ("prosite", "2026_01"), ("sfld", "4"), ("smart", "9.0"), ("superfamily", "1.75"),
]


def test_bootstrap_interproscan_downloads_nothing_without_a_container_engine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("FUNSUITE_INTERPROSCAN_DIR", raising=False)
    monkeypatch.setattr("funsuite_bgc_np.tool_assets.third_party_dir", lambda: tmp_path / "third_party")
    nothing_found = {engine: f"'{engine}' not found on PATH" for engine in INTERPROSCAN_CONTAINER_ENGINES}
    with (
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value=None),
        patch("funsuite_bgc_np.interproscan.container_engine_problems", return_value=nothing_found),
        patch("funsuite_bgc_np.interproscan.urllib.request.urlopen") as urlopen,
        patch("funsuite_bgc_np.interproscan.subprocess.run") as run,
    ):
        assert bootstrap_interproscan() is None
    urlopen.assert_not_called()
    run.assert_not_called()
    assert not (tmp_path / "third_party").exists()
    out = capsys.readouterr().out
    assert "needs Docker, Podman, Apptainer or SingularityCE" in out and "--interproscan-tsv" in out


def test_bootstrap_interproscan_installs_pipeline_data_and_images(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    archives = _fake_data_archives()
    assert list(archives) == ARCHIVE_ORDER
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"
    with _bootstrap_context(tmp_path, ebi, host, archives), patch(
        "funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"
    ):
        assert bootstrap_interproscan() == install
        clone = host.commands[0]
        assert clone == [
            "git", "clone", "--depth", "1", "--branch", "6.0.3.0",
            "https://github.com/ebi-pf-team/interproscan6.git", str(install / "pipeline"),
        ]
        # upstream's fixed TreeGrafter script first (card T343), then versions.json, the InterPro archive and one
        # archive per database it names
        base = INTERPROSCAN_DATA_URL
        assert ebi.calls == [
            interproscan.TREEGRAFTER_FIX_URL,
            f"{base}/versions.json",
            *(url for a, v in ARCHIVE_ORDER for url in (f"{base}/{a}/{a}-{v}.tar.gz.md5", f"{base}/{a}/{a}-{v}.tar.gz")),
        ]
        tars = [c for c in host.commands if c[0] == "tar"]
        # each archive unpacks into a staging directory moved into place once complete
        assert tars[0] == ["tar", "-C", str(install / "data" / ".staging-interpro-110.0"), "-zxf",
                           str(install / "data" / "interpro-110.0.tar.gz")]
        assert len(tars) == 15 and not list((install / "data").glob("*.tar.gz*"))
        assert not list((install / "data").glob(".staging-*"))
        assert (install / "data" / "cath" / "4.3.0" / "funfam" / "README").is_file()
        pulls = [c for c in host.commands if c[:2] == ["docker", "pull"]]
        assert pulls == [["docker", "pull", "--platform", "linux/amd64", i] for i in interproscan_images()]
        record = interproscan_install_record(install)
        assert record["format"] == 2 and record["interproscan"] == "6.0.3.0"
        assert record["container_engine"] == "docker" and record["commit"] == INTERPROSCAN_COMMIT
        assert record["interpro"] == INTERPRO_DATA_VERSION
        assert record["applications"] == list(DEFAULT_APPLICATIONS)
        assert record["licensed"] == {} and record["licensed_config"] is None
        assert set(record["not_requested"]) == {"SignalP-Euk", "Phobius"}
        assert set(record["not_offered"]) == set(NOT_OFFERED)
        assert record["member_data"]["CATH-FunFam"] == "4.3.0" and record["member_data"]["PANTHER"] == "19.0"
        entries = record["data_archives"]
        assert [(e["archive"], e["version"]) for e in entries] == ARCHIVE_ORDER
        cath = entries[2]
        payload = archives[("cath", "4.3.0")]
        assert cath["md5"] == hashlib.md5(payload).hexdigest()
        assert cath["sha256"] == hashlib.sha256(payload).hexdigest()
        assert cath["bytes"] == len(payload) and cath["files"] == 2 and cath["unpacked_bytes"] == 10
        assert cath["download_seconds"] >= 0 and cath["extract_seconds"] >= 0
        assert [i["image"] for i in record["images"]] == interproscan_images()
        assert all(i["digest"] == INTERPROSCAN_IMAGE_DIGESTS[i["image"]] and i["bytes"] == 123456 for i in record["images"])
        assert not (install / LICENSED_CONFIG).exists()
        script = install / "pipeline" / "bin" / "treegrafter.py"
        assert script.read_bytes() == STAND_IN_FIXED_TREEGRAFTER and script.stat().st_mode & 0o777 == 0o755
        assert not list(script.parent.glob(".*.part"))
        entry = record["treegrafter_script"]
        assert entry == {
            "script": "pipeline/bin/treegrafter.py",
            "source": "upstream's fix, in no release",
            "commit": "3c7942bd927886987d52f1dec06bf46a03521366",
            "url": "https://raw.githubusercontent.com/ebi-pf-team/interproscan6/3c7942bd927886987d52f1dec06bf46a03521366/"
            "bin/treegrafter.py",
            "pull_request": "https://github.com/ebi-pf-team/interproscan6/pull/360",
            "license": "Apache-2.0",
            "sha256": STAND_IN_FIXED_SHA256,
            "bytes": len(STAND_IN_FIXED_TREEGRAFTER),
            "replaced_sha256": STAND_IN_RELEASE_SHA256,
            "installed": entry["installed"],
        }
        assert entry["installed"]
        assert interproscan_install_problems(install) == []
        out = capsys.readouterr().out
        assert "19 members" in out and "Replacing the release's bin/treegrafter.py" in out and "(commit 3c7942b" in out

        # idempotent: a complete install is left alone, nothing is fetched, cloned or pulled
        ebi.calls.clear()
        host.commands.clear()
        assert bootstrap_interproscan() == install
        assert ebi.calls == []
        assert all(c[:3] == ["docker", "image", "inspect"] for c in host.commands)
        assert "already installed" in capsys.readouterr().out


def test_bootstrap_interproscan_writes_licensed_conf_for_an_installed_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"
    with _bootstrap_context(tmp_path, ebi, host, archives), patch(
        "funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"
    ):
        bootstrap_interproscan()
        assert not (install / LICENSED_CONFIG).exists()
        # the user installs their SignalP 6 copy afterwards: the next setup configures it
        monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: SIGNALP)
        assert interproscan_install_problems(install)  # stale until setup runs again
        ebi.calls.clear()
        host.commands.clear()
        assert bootstrap_interproscan() == install
        assert [url for url in ebi.calls if url.endswith(".tar.gz")] == []  # no data downloaded again
        assert [c[-1] for c in host.commands if c[:2] == ["docker", "pull"]] == ["interpro/signalp:6.0i"]
        assert (install / LICENSED_CONFIG).read_text(encoding="utf-8") == licensed_config_text(SIGNALP)
        record = interproscan_install_record(install)
        assert record["applications"] == [*DEFAULT_APPLICATIONS, "SignalP-Euk"]
        assert record["licensed"] == SIGNALP and record["licensed_config"] == LICENSED_CONFIG
        assert set(record["not_requested"]) == {"Phobius"}
        assert interproscan_install_problems(install) == []
        # the user installs their Phobius copy (card T306): the next setup pulls its image, names it in licensed.conf and records it
        both = {**SIGNALP, **PHOBIUS}
        monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: both)
        assert any("Phobius: your copy is installed" in problem for problem in interproscan_install_problems(install))
        host.commands.clear()
        assert bootstrap_interproscan() == install
        assert [c[-1] for c in host.commands if c[:2] == ["docker", "pull"]] == ["interpro/phobius:1.01"]
        text = (install / LICENSED_CONFIG).read_text(encoding="utf-8")
        assert text == licensed_config_text(both) and "phobius {\n      dir = '/opt/third_party/phobius/phobius'\n    }" in text
        record = interproscan_install_record(install)
        assert record["applications"] == [*DEFAULT_APPLICATIONS, "SignalP-Euk", "Phobius"]
        assert record["licensed"] == both and record["not_requested"] == {}
        assert [i["image"] for i in record["images"]] == interproscan_images(record["applications"])
        assert interproscan_install_problems(install) == []
        # and removed again: licensed.conf goes with it
        monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: {})
        bootstrap_interproscan()
        assert not (install / LICENSED_CONFIG).exists()
        assert interproscan_install_record(install)["applications"] == list(DEFAULT_APPLICATIONS)


def test_bootstrap_interproscan_keeps_present_data_and_reuses_the_recorded_engine(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    host.images.update(interproscan_images())
    install = fake_interproscan_install(tmp_path / "third_party", engine="docker")
    for rel in ("pfam/38.2", "cath/4.3.0/gene3d", "cath/4.3.0/funfam", "cath/4.3.0", "cath"):
        (install / "data" / rel).rmdir()
    with _bootstrap_context(tmp_path, ebi, host, archives), patch(
        "funsuite_bgc_np.interproscan.detect_container_engine"
    ) as detect:
        bootstrap_interproscan()
    detect.assert_not_called()  # the engine of the install record still works
    assert [url for url in ebi.calls if url.endswith(".tar.gz")] == [
        f"{INTERPROSCAN_DATA_URL}/cath/cath-4.3.0.tar.gz",
        f"{INTERPROSCAN_DATA_URL}/pfam/pfam-38.2.tar.gz",
    ]
    assert not any(c[:2] == ["git", "clone"] for c in host.commands)
    assert not any(c[:2] == ["docker", "pull"] for c in host.commands)


def test_bootstrap_interproscan_refuses_an_image_whose_tag_moved(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    moved = "sha256:" + "2" * 64
    ebi, host = _FakeEbi(archives), _FakeHost(digests={"interpro/cdd:1.0": moved})
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match=f"interpro/cdd:1.0 \\(local image is {moved}, not the pinned"),
    ):
        bootstrap_interproscan()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"
    assert interproscan_install_record(install) is None  # nothing recorded as installed


def test_bootstrap_interproscan_refuses_a_changed_published_md5(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    interpro = f"{INTERPROSCAN_DATA_URL}/interpro/interpro-{INTERPRO_DATA_VERSION}.tar.gz"
    ebi.published[interpro] = "0" * 32
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="not the pinned md5"),
    ):
        bootstrap_interproscan()
    assert interpro not in ebi.calls  # the archive itself was never requested


def test_bootstrap_interproscan_refuses_an_archive_with_another_md5(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    interpro = f"{INTERPROSCAN_DATA_URL}/interpro/interpro-{INTERPRO_DATA_VERSION}.tar.gz"
    ebi.archives[interpro] = b"tampered"
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="the download was deleted"),
    ):
        bootstrap_interproscan()
    data = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}" / "data"
    assert list(data.iterdir()) == []
    assert not any(c[0] == "tar" for c in host.commands)


def test_bootstrap_interproscan_refuses_an_archive_with_another_layout(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    archives[("antifam", "8.0")] = _tarball({"antifam/8.0/AntiFam.hmm": b"x", "elsewhere/file": b"y"})
    ebi, host = _FakeEbi(archives), _FakeHost()
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="unpacked into elsewhere besides antifam/8.0/"),
    ):
        bootstrap_interproscan()
    data = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}" / "data"
    assert not (data / "antifam").exists()  # nothing half-installed where the pipeline looks


def test_bootstrap_interproscan_refuses_an_unlisted_data_release_and_a_moved_tag(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives, versions='["111.0"]'), _FakeHost()
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match="not the pinned 110.0"),
    ):
        bootstrap_interproscan()
    assert ebi.calls == [interproscan.TREEGRAFTER_FIX_URL, f"{INTERPROSCAN_DATA_URL}/versions.json"]

    ebi, host = _FakeEbi(archives), _FakeHost(commit="0" * 40)
    with (
        _bootstrap_context(tmp_path / "moved", ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match=f"not {INTERPROSCAN_COMMIT}"),
    ):
        bootstrap_interproscan()
    assert ebi.calls == []


def test_bootstrap_interproscan_pulls_apptainer_images_where_nextflow_looks(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if command[:2] == ["apptainer", "pull"]:
            Path(command[3]).touch()
            host.commands.append(list(command))
            return subprocess.CompletedProcess(command, 0, "", "")
        return host(command, **kwargs)

    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="apptainer"),
        patch("funsuite_bgc_np.interproscan.subprocess.run", side_effect=run),
    ):
        bootstrap_interproscan()
    pulls = [c for c in host.commands if c[:2] == ["apptainer", "pull"]]
    # the file Nextflow looks up by tag, built from the pinned digest
    assert pulls[0] == [
        "apptainer", "pull", "--force", str(install / "containers" / "interpro-hmmer-3.3.img"),
        f"docker://interpro/hmmer@{INTERPROSCAN_IMAGE_DIGESTS['interpro/hmmer:3.3']}",
    ]
    assert len(pulls) == len(interproscan_images())
    assert interproscan_install_record(install)["container_engine"] == "apptainer"


# --- a container engine that is missing, down or fine: each message names the engine, its own reason
# and the remedy of the platform (T144). The engines are shell scripts on a PATH of their own, the
# platform is patched, and an install action (download, clone, pull) is made impossible. ---

DOCKER_DOWN = (
    "echo 'Cannot connect to the Docker daemon at unix:///var/run/docker.sock. "
    "Is the docker daemon running?' >&2\nexit 1\n"
)
DOCKER_DOWN_REASON = (
    "'docker info' failed: Cannot connect to the Docker daemon at unix:///var/run/docker.sock. "
    "Is the docker daemon running?"
)


@pytest.fixture
def engine_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """An empty ``PATH`` directory (no engine anywhere), macOS, and no ``DOCKER_HOST``; returns it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    return bin_dir


def _no_install_actions(stack: ExitStack) -> None:
    """Anything that would download, clone or pull fails the test: the engine probes (``docker
    info``) are the only commands these scenarios may run."""
    forbidden = AssertionError("an install action ran without a usable container engine")
    stack.enter_context(patch("funsuite_bgc_np.interproscan.run_installation", side_effect=forbidden))
    stack.enter_context(patch("funsuite_bgc_np.interproscan.urllib.request.urlopen", side_effect=forbidden))


def test_container_engine_problems_name_each_engine_with_its_own_reason(engine_host: Path) -> None:
    # nothing installed: every engine is "not found", never "not running"
    assert container_engine_problems() == {
        engine: f"'{engine}' not found on PATH" for engine in INTERPROSCAN_CONTAINER_ENGINES
    }
    hint = interproscan_no_engine_hint()
    assert (
        "none is usable here (docker: 'docker' not found on PATH; podman: 'podman' not found on PATH; "
        "apptainer: 'apptainer' not found on PATH; singularity: 'singularity' not found on PATH)"
    ) in hint
    assert "not on PATH or not running" not in hint
    assert "Nothing was downloaded. To fix it, install Docker (Docker Desktop on macOS), Podman" in hint
    assert hint.endswith("(smips.interproscan_tsv / --interproscan-tsv).")

    # docker installed and its daemon down, apptainer installed and broken, podman and singularity absent
    executable(engine_host / "docker", DOCKER_DOWN)
    executable(engine_host / "apptainer", "echo 'apptainer: bad ELF' >&2\nexit 126\n")
    problems = container_engine_problems()
    assert problems == {
        "docker": DOCKER_DOWN_REASON,
        "podman": "'podman' not found on PATH",
        "apptainer": "'apptainer --version' failed: apptainer: bad ELF",
        "singularity": "'singularity' not found on PATH",
    }
    hint = interproscan_no_engine_hint()
    assert f"docker: {DOCKER_DOWN_REASON}; podman: 'podman' not found on PATH; apptainer: " in hint
    # the engines that are installed and do not answer get a remedy each; the absent ones do not
    assert (
        "To fix it, start Docker Desktop (`open -a Docker`) and wait until `docker info` answers; "
        "or fix apptainer: `apptainer --version` must run, then rerun 'funsuite setup'"
    ) in hint
    assert "Install" not in hint and "install Docker" not in hint

    # one usable engine is the answer of detect_container_engine, and is shown as such
    executable(engine_host / "podman", '[ "$1" = info ] && echo "host: {}"\n')
    assert container_engine_problems()["podman"] is None
    assert detect_container_engine() == "podman"


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", "start Docker Desktop (`open -a Docker`) and wait until `docker info` answers"),
        ("linux", "start the Docker daemon (`sudo systemctl start docker`) and wait until `docker info` answers"),
        ("freebsd14", "start the Docker daemon and wait until `docker info` answers"),
    ],
)
def test_container_engine_remedy_of_a_docker_daemon_that_is_down(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path, platform: str, expected: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    # not installed: the remedy is to install it, on any platform
    assert container_engine_remedy("docker") == "install docker or put it on the PATH of this shell"
    executable(engine_host / "docker", DOCKER_DOWN)
    assert container_engine_remedy("docker") == expected
    assert ("open -a Docker" in expected) is (platform == "darwin")
    # a DOCKER_HOST that names another daemon is said, because starting Docker would not help
    monkeypatch.setenv("DOCKER_HOST", "unix:///elsewhere.sock")
    assert container_engine_remedy("docker") == (
        f"{expected} (this shell sets DOCKER_HOST=unix:///elsewhere.sock: unset it if that is not the "
        "daemon to use)"
    )


def test_container_engine_remedy_of_podman_apptainer_and_singularity(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path
) -> None:
    for engine in ("podman", "apptainer", "singularity"):
        assert container_engine_remedy(engine) == f"install {engine} or put it on the PATH of this shell"
        executable(engine_host / engine, "exit 1\n")
    assert container_engine_remedy("podman") == (
        "start the Podman machine (`podman machine start`) and wait until `podman info` answers"
    )
    monkeypatch.setattr(sys, "platform", "linux")
    assert "`systemctl --user start podman.socket`" in container_engine_remedy("podman")
    assert "podman machine" not in container_engine_remedy("podman")
    for engine in ("apptainer", "singularity"):
        assert container_engine_remedy(engine) == f"fix {engine}: `{engine} --version` must run"


@pytest.mark.parametrize(
    ("platform", "remedy"),
    [
        ("darwin", "Start Docker Desktop (`open -a Docker`) and wait until `docker info` answers"),
        ("linux", "Start the Docker daemon (`sudo systemctl start docker`) and wait until `docker info` answers"),
    ],
)
def test_preflight_message_of_a_recorded_engine_that_is_down_names_the_remedy(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path, tmp_path: Path, platform: str, remedy: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    install = fake_interproscan_install(tmp_path, engine="docker")

    # recorded, installed, and the daemon does not answer
    executable(engine_host / "docker", DOCKER_DOWN)
    [problem] = interproscan_container_problems(install)
    assert problem == (
        "InterProScan runs its member tools in docker containers ('funsuite setup' pulled them with "
        f"docker), but {DOCKER_DOWN_REASON}. {remedy}, or rerun 'funsuite setup' with another engine "
        "available."
    )

    # recorded, and no longer on this shell's PATH: told apart from a daemon that is down
    (engine_host / "docker").unlink()
    [problem] = interproscan_container_problems(install)
    assert problem == (
        "InterProScan runs its member tools in docker containers ('funsuite setup' pulled them with "
        "docker), but 'docker' not found on PATH. Install docker or put it on the PATH of this shell, "
        "or rerun 'funsuite setup' with another engine available."
    )


def test_bootstrap_interproscan_names_the_recorded_engine_that_is_down_and_the_intact_install(
    monkeypatch: pytest.MonkeyPatch,
    engine_host: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install = fake_interproscan_install(tmp_path / "third_party", engine="docker")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    executable(engine_host / "docker", DOCKER_DOWN)
    before = sorted(install.rglob("*"))
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    assert sorted(install.rglob("*")) == before  # nothing was written
    out = capsys.readouterr().out
    assert (
        f"none is usable here (docker: {DOCKER_DOWN_REASON}; podman: 'podman' not found on PATH; "
        "apptainer: 'apptainer' not found on PATH; singularity: 'singularity' not found on PATH)"
    ) in out
    assert (
        f"InterProScan {INTERPROSCAN_VERSION} is installed in {install} (its pipeline and data are "
        "intact; 'funsuite setup' pulled its images with docker): only a working container engine is "
        "missing"
    ) in out
    assert (
        "Nothing was downloaded. To fix it, start Docker Desktop (`open -a Docker`) and wait until "
        "`docker info` answers, then rerun 'funsuite setup'; or run SMIPS on an InterProScan TSV"
    ) in out
    assert "not on PATH or not running" not in out
    # the engine is the only thing the install check still reports
    assert interproscan_data_problems(install) == []
    [problem] = interproscan_install_problems(install)
    assert "docker containers" in problem and DOCKER_DOWN_REASON in problem

    # the recorded engine is gone from the PATH and another one is installed but down: both remedies,
    # the recorded engine's first
    (engine_host / "docker").unlink()
    executable(engine_host / "podman", "echo 'Cannot connect to Podman' >&2\nexit 125\n")
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    out = capsys.readouterr().out
    assert "podman: 'podman info' failed: Cannot connect to Podman;" in out
    assert (
        "To fix it, install docker or put it on the PATH of this shell; or start the Podman machine "
        "(`podman machine start`) and wait until `podman info` answers, then rerun"
    ) in out


def test_bootstrap_interproscan_says_when_the_install_is_incomplete_or_absent_and_no_engine_answers(
    monkeypatch: pytest.MonkeyPatch,
    engine_host: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    executable(engine_host / "docker", DOCKER_DOWN)
    # the pipeline clone is there but a data directory is gone: not called intact
    install = fake_interproscan_install(tmp_path / "partial", engine="docker")
    (install / "data" / "pfam" / "38.2").rmdir()
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    out = capsys.readouterr().out
    assert f"The InterProScan install in {install} is also incomplete: " in out and "Pfam: " in out
    assert "are intact" not in out and "To fix it, start Docker Desktop" in out

    # nothing installed yet (no clone): the install is not described at all
    empty = tmp_path / "nothing"
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(empty))
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() is None
    out = capsys.readouterr().out
    assert "installed in" not in out and "incomplete" not in out and "intact" not in out
    assert "none is usable here (docker: 'docker info' failed" in out
    assert "To fix it, start Docker Desktop (`open -a Docker`)" in out
    assert not empty.exists()


def test_a_working_engine_is_never_reported_as_a_problem(
    monkeypatch: pytest.MonkeyPatch,
    engine_host: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install = fake_interproscan_install(tmp_path / "third_party", engine="docker")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    fake_docker(engine_host, interproscan_images())
    assert container_engine_problems()["docker"] is None
    assert detect_container_engine() == "docker"
    assert interproscan_container_problems(install) == []
    assert interproscan_install_problems(install) == []
    with ExitStack() as stack:
        _no_install_actions(stack)
        assert bootstrap_interproscan() == install
    out = capsys.readouterr().out
    assert f"InterProScan {INTERPROSCAN_VERSION} already installed in {install} (19 members)" in out
    assert "none is usable" not in out and "To fix it" not in out


def test_an_install_set_up_before_t329_passes_the_pre_flight_and_setup_rewrites_its_record(
    monkeypatch: pytest.MonkeyPatch, engine_host: Path, tmp_path: Path
) -> None:
    # Card T329: an install set up while TMbed was a member records it among its applications and holds its image.
    # A run never asks for TMbed, so the pre-flight of a run has nothing to say; the record no longer matches the set
    # setup installs, so the next 'funsuite setup --tools interproscan' writes it again (nothing deletes the image).
    old_tmbed = ("interpro/tmbed:1.0.2", "sha256:1031a299e650a8d32e3e2a3e4417d63d7e1ae5f752100688dde58283902f32b4")
    install = fake_interproscan_install(tmp_path / "third_party", engine="docker")
    record = json.loads((install / "funsuite_install.json").read_text(encoding="utf-8"))
    record["applications"].append("TMbed")
    record["images"].append({"image": old_tmbed[0], "digest": old_tmbed[1]})
    (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
    fake_docker(engine_host, [*interproscan_images(), old_tmbed[0]], digests={old_tmbed[0]: old_tmbed[1]})
    assert expected_applications({}) == list(DEFAULT_APPLICATIONS) and "TMbed" not in expected_applications({})
    assert interproscan_data_problems(install) == []
    assert interproscan_container_problems(install) == []
    [stale] = interproscan_install_problems(install, {})
    assert stale.startswith("funsuite_install.json records the applications") and "'TMbed'" in stale



# ------------------------------------------------------------------------------
# funsuite setup: the `interproscan` step
# ------------------------------------------------------------------------------


def test_interproscan_is_a_setup_step_that_smips_requires(capsys: pytest.CaptureFixture[str]) -> None:
    from funsuite_bgc_np.setup_tools import (
        KNOWN_TOOLS,
        SETUP_STEP_BY_TOOL,
        _print_health,
        check_tool_health,
        setup_plan,
    )

    step = SETUP_STEP_BY_TOOL["interproscan"]
    assert "interproscan" in KNOWN_TOOLS
    # Nextflow comes from funsuite-smips; SignalP 6 is installed first when both are selected; no Snakemake rule env since
    # decision 41 (T316): the bgc_annotate rule runs InterProScan from the root env
    # and, only for a native install (T656: no containers, Linux x86_64), the member-tool environment
    assert step.helpers == ("smips", "interproscan_native", "interproscan_deeptmhmm2") and step.rule_envs == () and step.after == ("signalp6", "phobius")
    assert SETUP_STEP_BY_TOOL["signalp6"].helpers == ("interproscan_signalp",)
    assert SETUP_STEP_BY_TOOL["phobius"].helpers == () and SETUP_STEP_BY_TOOL["phobius"].env is None  # T306: no env of its own
    assert not step.licensed and step.env is None
    assert SETUP_STEP_BY_TOOL["smips"].requires == ("interproscan",)
    assert [s.tool for s in setup_plan(["smips"])] == ["interproscan", "smips"]
    assert [s.tool for s in setup_plan(["interproscan", "signalp6"])] == ["signalp6", "interproscan"]
    assert [s.tool for s in setup_plan(["interproscan", "phobius", "signalp6"])] == ["signalp6", "phobius", "interproscan"]
    plan = [s.tool for s in setup_plan()]
    assert plan.index("signalp6") < plan.index("interproscan") < plan.index("smips")
    assert plan.index("phobius") < plan.index("interproscan")

    health = {"name": "interproscan", "ready": True, "errors": [], "notes": ["Phobius: not installed (...)"]}
    with patch("funsuite_bgc_np.setup_tools.check_interproscan_health", return_value=health) as probe:
        assert check_tool_health("interproscan") is health
    probe.assert_called_once_with()
    _print_health(step, health)
    out = capsys.readouterr().out
    assert "✓ interproscan: ready" in out and "    - Phobius: not installed (...)" in out


# ------------------------------------------------------------------------------
# The genome-wide run of funsuite interproscan (T256; BGC Mining's until decision 41, T316)
# ------------------------------------------------------------------------------


def _genome(root: Path, name: str = "S1") -> Path:
    """A one-contig GenBank genome with three CDS (two with a /translation, one translated from the sequence)."""
    from Bio import SeqIO
    from Bio.Seq import Seq
    from Bio.SeqFeature import FeatureLocation, SeqFeature
    from Bio.SeqRecord import SeqRecord

    orf = "ATG" + "GCT" * 20 + "TAA"
    seq = "C" * 100 + orf + "C" * 300
    record = SeqRecord(Seq(seq), id="c1", name="c1", description="", annotations={"molecule_type": "DNA"})
    record.features = [
        SeqFeature(FeatureLocation(10, 40, strand=1), type="CDS", qualifiers={"locus_tag": ["G1"], "translation": ["MKSAVLTGGA"]}),
        SeqFeature(FeatureLocation(100, 100 + len(orf), strand=1), type="CDS", qualifiers={"locus_tag": ["G2"]}),
        SeqFeature(FeatureLocation(300, 360, strand=-1), type="CDS", qualifiers={"locus_tag": ["G3"], "translation": ["MWWWWW*"]}),
    ]
    folder = root / name
    folder.mkdir(parents=True)
    SeqIO.write([record], str(folder / f"{name}.gbk"), "genbank")
    return folder


#: The rows the fake pipeline writes: three members of SMIPS's set, two that are not, and a protein of no genome.
RUN_ROWS = (
    "G1\tmd5\t10\tPfam\tPF00109\tKS\t1\t9\t1.0E-9\tPfam\t20-10-2026\tIPR014030\tKS\tGO:0003824(InterPro)\t-\n"
    "G1\tmd5\t10\tCDD\tcd00833\tPKS\t1\t9\t1.0E-9\tCDD\t20-10-2026\t-\t-\t-\t-\n"
    "G2\tmd5\t21\tSUPERFAMILY\tSSF53901\tThiolase\t2\t20\t1.0E-9\tSUPERFAMILY\t20-10-2026\tIPR016039\tThiolase\t-\t-\n"
    "G2\tmd5\t21\tPROSITE patterns\tPS00606\tKS\t3\t19\t-\tPROSITE patterns\t20-10-2026\tIPR018201\tKS AS\t-\tReactome: R-1\n"
    "G3\tmd5\t6\tDeepTMHMM2\tTM\tTM\t1\t6\t-\tDeepTMHMM2\t20-10-2026\t-\t-\t-\t-\n"
    "ELSEWHERE\tmd5\t9\tPfam\tPF00109\tKS\t1\t9\t1.0E-9\tPfam\t20-10-2026\tIPR014030\tKS\t-\t-\n"
)


def _fake_run_nextflow(
    tmp_path: Path,
    returncode: int = 0,
    json_source: Path | None = None,
    deeptmhmm2_source: Path | None = None,
    underflow_first: int = 0,
) -> Path:
    """A nextflow that records its argv and, as the pipeline does, writes <outdir>/<outprefix>.tsv and .json (a copy of
    ``json_source``, else no result), the trace the run config names (raw: realtime in ms, peak_rss in bytes) and a task
    directory in -work-dir. ``deeptmhmm2_source``: a file it leaves as ``deeptmhmm2.json`` in the task directory of
    ``RUN_DEEPTMHMM2_CPU`` (a copy of DeepTMHMM2's ``predictions.json``), and an object in that of ``PARSE_DEEPTMHMM2``.
    ``underflow_first``: its first N calls die as Nextflow does of the ``splitFasta`` cache race (card T726): the lines of a real log
    on the output, the ``-log`` file written, exit status 1."""
    trace = (
        "task_id\tname\tstatus\texit\trealtime\t%cpu\tpeak_rss\n"
        "1\tINTERPROSCAN:SCAN_SEQUENCES:PFAM:SEARCH_PFAM (1)\tCOMPLETED\t0\t1500\t99.0\t1048576\n"
        "2\tINTERPROSCAN:SCAN_SEQUENCES:DEEPTMHMM2:RUN_DEEPTMHMM2_CPU (1)\tCOMPLETED\t0\t60000\t380.0\t6442450944\n"
        "3\tINTERPROSCAN:SCAN_SEQUENCES:DEEPTMHMM2:RUN_DEEPTMHMM2_CPU (2)\tCOMPLETED\t0\t30000\t380.0\t7000000000\n"
        "4\tINTERPROSCAN:INIT_SEQUENCES:LOAD_SEQUENCES (1)\tCOMPLETED\t0\t100\t50.0\t-\n"
    )
    return executable(
        tmp_path / "bin" / "nextflow",
        'if [ "$1" = -version ]; then echo "      version 26.04.3 build 12259"; exit 0; fi\n'
        'echo "NXF_OFFLINE=$NXF_OFFLINE $@" >> "$(dirname "$0")/nextflow_calls.txt"\n'
        'out=""; prefix=""; work=""; nflog=/dev/null\n'
        'while [ $# -gt 0 ]; do case "$1" in --outdir) out="$2";; --outprefix) prefix="$2";; -work-dir) work="$2";; -log) nflog="$2";; esac; shift; done\n'
        'mkdir -p "$work/ab/cdef12"; echo task > "$work/ab/cdef12/.command.sh"\n'
        f'n=$(wc -l < "$(dirname "$0")/nextflow_calls.txt" | tr -d "[:space:]"); if [ "$n" -le {underflow_first} ]; then\n'
        '  echo "WARN: Killing running tasks (1)"; echo "ERROR ~ Buffer underflow."; echo\n'
        "  echo \" -- Check script '/ips/pipeline/subworkflows/prints/main.nf' at line: 11 or see the log file for more details\"\n"
        '  echo "log of call $n" > "$nflog"; exit 1\n'
        'fi\n'
        + (
            f"cp '{deeptmhmm2_source}' \"$work/ab/cdef12/deeptmhmm2.json\"\n"
            'mkdir -p "$work/cd/ef0123"; printf \'{}\' > "$work/cd/ef0123/deeptmhmm2.json"\n'
            if deeptmhmm2_source is not None
            else ""
        )
        + f"printf '{trace}' > \"$out/interproscan_trace.txt\"\n"
        f"if [ {returncode} -ne 0 ]; then echo \"ERROR ~ Error executing process > 'RUN_DEEPTMHMM2_CPU'\" >&2; exit {returncode}; fi\n"
        f"printf '{RUN_ROWS}' > \"$out/$prefix.tsv\"\n"
        + (
            f"cp '{json_source}' \"$out/$prefix.json\"\n"
            if json_source is not None
            else "printf '{\"results\": []}' > \"$out/$prefix.json\"\n"
        ),
    )


@pytest.fixture
def run_host(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict:
    """An install with every free member, a fake nextflow on FUNSUITE_SMIPS_ENV, images and engine taken as present."""
    install = fake_interproscan_install(tmp_path / "ipr")
    nextflow = _fake_run_nextflow(tmp_path / "env")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setenv("FUNSUITE_SMIPS_ENV", str(nextflow.parent.parent))
    monkeypatch.setattr("funsuite_bgc_np.interproscan.interproscan_container_problems", lambda *a, **k: [])
    # an engine above the floor of a run with DeepTMHMM2 (T760: 15,360 MiB), so the pre-flight lets the default members run
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: 16 * 1024**3)
    return {"install": install.resolve(), "nextflow": nextflow, "genome": _genome(tmp_path / "data"), "tmp": tmp_path}


def test_the_members_of_a_run_and_the_ones_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    assert interproscan.deep_learning_members() == ["DeepTMHMM2", "SignalP-Euk"]
    assert interproscan.run_applications(None, licensed={}) == list(DEFAULT_APPLICATIONS)
    assert interproscan.run_applications(None, licensed=SIGNALP) == [*DEFAULT_APPLICATIONS, "SignalP-Euk"]
    free_of_ml = interproscan.run_applications(None, skip_deep_learning=True, licensed=SIGNALP)
    assert free_of_ml == [app for app in DEFAULT_APPLICATIONS if app != "DeepTMHMM2"]
    assert interproscan.run_applications("pfam,deeptmhmm2", skip_deep_learning=True) == ["Pfam"]
    with pytest.raises(ValueError, match="leaves no InterProScan member"):
        interproscan.run_applications("DeepTMHMM2", skip_deep_learning=True)

    left = interproscan.members_not_run(free_of_ml, skip_deep_learning=True, licensed={})
    assert left["DeepTMHMM2"].startswith("deep-learning member left out")
    # TMbed is never run, whatever the run asks (card T329): the record says why
    assert left["TMbed"].startswith("not run by FunSuite: TMbed 1.0.2 predicts the same kinds of segments as DeepTMHMM2")
    assert interproscan.members_not_run(list(DEFAULT_APPLICATIONS), licensed={})["TMbed"] == left["TMbed"]
    assert "SignalP-Euk" in left and left["Phobius"].startswith("Phobius: not chosen at setup: ")  # copies not chosen, with why
    assert set(NOT_OFFERED) <= set(left) and all(left[name].startswith("not run by FunSuite") for name in NOT_OFFERED)
    only_pfam = interproscan.members_not_run(["Pfam"], licensed={})
    assert only_pfam["CDD"].startswith("not in the applications asked for") and "Pfam" not in only_pfam


def test_deeptmhmm2s_task_is_given_the_floor_never_more_than_the_executor(tmp_path: Path) -> None:
    """T762: upstream's ``8.GB * task.attempt`` is the container's limit, too small for a protein set that needs more than 8 GiB."""
    apps = ["Pfam", "DeepTMHMM2"]
    assert interproscan.deeptmhmm2_task_memory_mb(apps, 16384) == 15360 == interproscan.deeptmhmm2_min_engine_memory_mb()
    assert interproscan.deeptmhmm2_task_memory_mb(apps, 65536) == 15360  # a bigger engine runs other members beside it
    assert interproscan.deeptmhmm2_task_memory_mb(apps, 8192) == 8192  # never more than the executor can start
    assert interproscan.deeptmhmm2_task_memory_mb(apps, None) is None  # memory not known: upstream's label stands
    assert interproscan.deeptmhmm2_task_memory_mb(["Pfam"], 16384) is None
    text = interproscan.run_config_text("docker", "t", 16384, {"RUN_DEEPTMHMM2_CPU": 2}, deeptmhmm2_memory=15360)
    assert text.count("process {") == 1 and "withName: 'RUN_DEEPTMHMM2_CPU' { cpus = 2 }" in text
    assert "withName: 'RUN_DEEPTMHMM2_.*' { memory = '15360 MB' }" in text
    assert "memory = '15360 MB'" not in interproscan.run_config_text("docker", "t", 16384)


def test_the_run_config_sizes_the_executor_and_cuts_the_network(tmp_path: Path) -> None:
    # Docker Desktop's VM of the author's host is 8.3 GB: never less than the 8 GB a DeepTMHMM2 task asks
    assert interproscan.executor_memory_mb(8_319_504_384) == 8192
    assert interproscan.executor_memory_mb(64 * 1024**3) == 65536
    assert interproscan.executor_memory_mb(None) is None
    text = interproscan.run_config_text("docker", tmp_path / "it's" / "trace.txt", 8192)
    assert "docker.runOptions = '--network none'" in text and "memory = '8192 MB'" in text
    assert "raw = true" in text and "overwrite = true" in text and "fields = 'task_id,name,status,exit,realtime,%cpu,peak_rss'" in text
    assert f"file = '{tmp_path}/it\\'s/trace.txt'" in text  # a Groovy string, quotes escaped
    assert "podman.runOptions = '--network none'" in interproscan.run_config_text("podman", "t", None)
    apptainer = interproscan.run_config_text("apptainer", "t", None)
    assert "runOptions" not in apptainer and "executor" not in apptainer


def test_scheduling_gives_every_task_one_thread_and_the_run_its_cpus() -> None:
    # T591: InterProScan 6's --cpus is the threads of ONE task and --max-workers the parallel tasks; --cpus = --max-workers made every
    # HMMER member take the whole executor (one hmmsearch thread used), so the members ran one after the other
    plan = interproscan.scheduling_settings(10)
    assert plan["workers"] == 10 and plan["task_cpus"] == 1
    assert plan["threaded_processes"] == {"RUN_DEEPTMHMM2_CPU": 5, "RUN_MOBIDBLITE": 2}  # half the CPUs, and two
    # never more threads than the run has CPUs, never fewer than one
    small = interproscan.scheduling_settings(1)
    assert small["task_cpus"] == 1 and set(small["threaded_processes"].values()) == {1}
    assert interproscan.scheduling_settings(0)["workers"] == 1
    # a measurement overrides the defaults
    assert interproscan.scheduling_settings(8, {"task_cpus": 2, "sub_batch_size": 20, "threaded_processes": {"X": 99, "Y": 0.25}}) == {
        "workers": 8, "task_cpus": 2, "threaded_processes": {"X": 8, "Y": 2}, "sub_batch_size": 20}
    cmd = build_interproscan_command(
        "/opt/ips", "p.faa", ".", engine="docker", cpus=plan["task_cpus"], max_workers=plan["workers"], sub_batch_size=40
    )
    assert cmd[cmd.index("--cpus") + 1] == "1" and cmd[cmd.index("--max-workers") + 1] == "10"
    assert cmd[cmd.index("--subBatchSize") + 1] == "40"
    assert "--subBatchSize" not in build_interproscan_command("/opt/ips", "p.faa", ".", engine="docker", cpus=1)
    text = interproscan.run_config_text("docker", "t", 8192, plan["threaded_processes"])
    for name, count in plan["threaded_processes"].items():
        assert f"withName: '{name}' {{ cpus = {count} }}" in text
    assert "process {" not in interproscan.run_config_text("docker", "t", 8192)


def test_scheduling_is_no_part_of_a_runs_identity() -> None:
    # speed only: a run made with other task threads or another sub-batch is reused, and no cache key holds any of it
    assert interproscan._same_run_parameters(
        interproscan.run_parameters(["Pfam"], cpus=4), {**interproscan.run_parameters(["Pfam"], cpus=10)}
    )


def test_trace_and_tsv_summaries(tmp_path: Path) -> None:
    trace = tmp_path / "trace.txt"
    trace.write_text(
        "task_id\tname\tstatus\texit\trealtime\t%cpu\tpeak_rss\n"
        "1\tINTERPROSCAN:SCAN_SEQUENCES:CATH:SEARCH_GENE3D (1)\tCOMPLETED\t0\t599000\t390.0\t98238464\n"
        "2\tINTERPROSCAN:SCAN_SEQUENCES:CATH:SEARCH_FUNFAM (1)\tFAILED\t137\t1000\t10.0\t-\n"
        "3\tINTERPROSCAN:INIT_SEQUENCES:SPLIT_FASTA (1)\tCOMPLETED\t0\t181\t-\t-\n",
        encoding="utf-8",
    )
    assert interproscan.trace_summary(trace) == {
        "CATH": {"tasks": 2, "completed": 1, "realtime_s": 600.0, "peak_rss_bytes": 98238464},
        "INIT_SEQUENCES": {"tasks": 1, "completed": 1, "realtime_s": 0.181, "peak_rss_bytes": None},
    }
    assert interproscan.trace_summary(tmp_path / "none.txt") == {}
    tsv = tmp_path / "run.tsv"
    tsv.write_text(RUN_ROWS, encoding="utf-8")
    assert interproscan.tsv_summary(tsv) == {
        "rows": 6,
        "proteins_with_matches": 4,
        "rows_by_analysis": {"CDD": 1, "DeepTMHMM2": 1, "PROSITE patterns": 1, "Pfam": 2, "SUPERFAMILY": 1},
        "rows_with_go_terms": 1,
        "rows_with_pathways": 1,
    }


def test_run_interproscan_runs_every_installed_member_once_and_records_it(run_host: dict) -> None:
    from funsuite_bgc_np.cassis import read_smips_proteins

    out = interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", cpus=3)
    assert out == (run_host["tmp"] / "results" / "S1" / "interproscan").resolve()
    calls = (run_host["nextflow"].parent / "nextflow_calls.txt").read_text(encoding="utf-8").splitlines()
    assert len(calls) == 1 and calls[0].startswith("NXF_OFFLINE=true -log ")  # nothing may reach GitHub
    argv = calls[0].split()[1:]
    assert argv[argv.index("--applications") + 1] == ",".join(DEFAULT_APPLICATIONS)
    assert argv[argv.index("--formats") + 1] == "json,tsv" and argv[argv.index("--outprefix") + 1] == "interproscan"
    assert "--goterms" in argv and "--pathways" in argv and "--no-matches-api" in argv
    assert (argv[argv.index("--cpus") + 1], argv[argv.index("--max-workers") + 1]) == ("1", "3")  # T591: one thread a task, three tasks at once
    assert argv[argv.index("-c") + 1] == str(out / "funsuite_run.config")  # no licensed copy: no licensed.conf
    config = (out / "funsuite_run.config").read_text(encoding="utf-8")
    assert "docker.runOptions = '--network none'" in config and "memory = '16384 MB'" in config
    # T762: each DeepTMHMM2 task is given the floor for every attempt, which Nextflow passes to Docker as the container's limit
    assert "withName: 'RUN_DEEPTMHMM2_.*' { memory = '15360 MB' }" in config
    assert not (out / "interproscan_work").exists() and (out / "interproscan.tsv").is_file()

    manifest = interproscan.load_interproscan_run(out)
    assert manifest["tool"] == "interproscan" and manifest["method"] == f"upstream:interproscan@{INTERPROSCAN_VERSION}"
    assert manifest["tool_version"]["interproscan"] == INTERPROSCAN_VERSION
    assert manifest["tool_version"]["nextflow"] == "26.04.3" and manifest["tool_version"]["container_engine"] == "docker"
    assert manifest["tool_version"]["images"]["interpro/deeptmhmm2:0.1.0-ffccb76"] == INTERPROSCAN_IMAGE_DIGESTS[
        "interpro/deeptmhmm2:0.1.0-ffccb76"
    ]
    proteome = read_smips_proteins(run_host["genome"])
    assert manifest["proteome"]["proteins"] == 3 and manifest["proteome"]["contigs"] == 1
    assert manifest["proteome"]["sha256"] == interproscan.proteome_sha256(proteome.proteins)
    assert [line[1:] for line in (out / "proteins.fasta").read_text().splitlines() if line.startswith(">")] == ["G1", "G2", "G3"]
    assert manifest["members"]["run"] == list(DEFAULT_APPLICATIONS)
    assert manifest["members"]["deep_learning"] == ["DeepTMHMM2"]
    assert "SignalP-Euk" in manifest["members"]["not_run"] and "Phobius" in manifest["members"]["not_run"]
    assert manifest["members"]["not_run"]["TMbed"].startswith("not run by FunSuite")  # card T329
    # An engine of 16 GiB holds a run with DeepTMHMM2 (T760's floor, 15,360 MiB): the executor is given the engine's memory,
    # not raised (card T482); the engine's architecture and the images' platforms are not reported here
    # (the tests do not read the host's engine), so whether they ran emulated is not determined.
    assert manifest["scheduling"] == {
        "engine_memory_bytes": 16 * 1024**3,
        "executor_memory_mb": 16384,
        "executor_memory_floored": False,
        "engine_memory_required_mb": 15360,
        "deeptmhmm2_task_memory_mb": 15360,
        "container_network": "none",
        "config": "funsuite_run.config",
        # T591: the parallel tasks, the threads of a task and of the processes that use them, the sub-batch
        **interproscan.scheduling_settings(3),
        "engine_architecture": None,
        "image_platforms": {image: None for image in interproscan.interproscan_images(list(DEFAULT_APPLICATIONS))},
        "emulated": None,
        "emulated_images": [],
    }
    run = manifest["runs"][0]
    assert run["returncode"] == 0 and run["log"] == "interproscan.log" and run["trace"] == "interproscan_trace.txt"
    results = manifest["results"]
    assert (results["rows"], results["proteins_with_matches"], results["rows_with_go_terms"]) == (6, 4, 1)
    assert results["tasks_by_label"]["DEEPTMHMM2"] == {
        "tasks": 2, "completed": 2, "realtime_s": 90.0, "peak_rss_bytes": 7000000000
    }
    assert results["tsv_sha256"] == hashlib.sha256((out / "interproscan.tsv").read_bytes()).hexdigest()
    # what TreeGrafter gave the PANTHER matches (card T326): the fake JSON holds none; the script the run used is
    # upstream's fix (card T343: the fake install's stand-in), named by its commit
    assert results["panther"]["ran"] is True and results["panther"]["status"] == "no_match"
    assert manifest["tool_version"]["treegrafter_script_sha256"] == STAND_IN_FIXED_SHA256
    assert manifest["tool_version"]["treegrafter_script_commit"] == interproscan.TREEGRAFTER_FIX_COMMIT

    # The same members on the same proteome: reused, whatever the CPU count; other members: run again.
    interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", cpus=8)
    assert len((run_host["nextflow"].parent / "nextflow_calls.txt").read_text().splitlines()) == 1
    interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", skip_deep_learning=True)
    calls = (run_host["nextflow"].parent / "nextflow_calls.txt").read_text().splitlines()
    assert len(calls) == 2 and "DeepTMHMM2" not in calls[1] and "TMbed" not in calls[0] + calls[1]
    manifest = interproscan.load_interproscan_run(out)
    assert manifest["parameters"]["skip_deep_learning"] is True
    assert manifest["members"]["not_run"]["DeepTMHMM2"].startswith("deep-learning member left out")


def test_run_interproscan_fails_loudly_and_keeps_the_task_directories(run_host: dict) -> None:
    _fake_run_nextflow(run_host["tmp"] / "env", returncode=1)
    with pytest.raises(RuntimeError, match=r"InterProScan failed \(exit code 1; interproscan.tsv missing") as failure:
        interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", cpus=1)
    assert "RUN_DEEPTMHMM2_CPU" in str(failure.value)  # the log tail
    out = run_host["tmp"] / "results" / "S1" / "interproscan"
    assert (out / "interproscan_work" / "ab" / "cdef12").is_dir()
    manifest = interproscan.load_interproscan_run(out)
    assert manifest["runs"][0]["returncode"] == 1 and manifest["results"]["tasks_by_label"]["PFAM"]["tasks"] == 1
    assert interproscan.interproscan_run_problems(out) == [
        f"The InterProScan run in {out} did not finish (see interproscan.log there).",
        f"{out / 'interproscan.tsv'} is missing: the run in {out} is incomplete.",
        f"{out / 'interproscan.json'} is missing: the run in {out} is incomplete.",
    ]


# ------------------------------------------------------------------------------
# A run Nextflow's splitFasta cache race killed (card T726)
# ------------------------------------------------------------------------------

#: The lines of the log of SSB000288.1, the curated-batch Starship whose first run died of it (the error 20 s after the start).
_REAL_UNDERFLOW_LOG = (
    "[FIND_DATABASES] sfld: READY -> /ips/data/sfld/4\n"
    "WARN: [FIND_DATABASES] Application 'coils' has no entry in appl_dirs, skipping.\n"
    "WARN: Killing running tasks (1)\n"
    "ERROR ~ Buffer underflow.\n"
    "\n"
    " -- Check script '/ips/pipeline/subworkflows/cath/main.nf' at line: 18 or see '/chunk/interproscan_nextflow.log' file for more details\n"
    "Join mismatch for the following entries: \n"
    "  key=0 values=\n"
)


def test_the_signature_is_nextflows_buffer_underflow_error_and_nothing_else(tmp_path: Path) -> None:
    log = tmp_path / "interproscan.log"
    log.write_text(_REAL_UNDERFLOW_LOG, encoding="utf-8")
    found = interproscan.nextflow_buffer_underflow(log)
    assert found is not None and found["signature"] == "ERROR ~ Buffer underflow."
    assert found["check_script"].startswith("-- Check script '/ips/pipeline/subworkflows/cath/main.nf' at line: 18")
    assert found["join_mismatch"] is True and found["log_tail"][-1] == "  key=0 values=" and len(found["log_tail"]) == 8
    # the 'Join mismatch' line is a consequence and is not required; the member that read the marker first is whichever it was
    log.write_text("WARN: Killing running tasks (1)\nERROR ~ Buffer underflow.\n", encoding="utf-8")
    found = interproscan.nextflow_buffer_underflow(log)
    assert found is not None and found["check_script"] is None and found["join_mismatch"] is False
    # another Nextflow failure, a mention of the words that is no error line, and no log at all
    for text in (
        "ERROR ~ Error executing process > 'INTERPROSCAN:SCAN_SEQUENCES:PFAM:SEARCH_PFAM (1)'\n",
        "ERROR ~ Buffer underflow in something else\n",
        "WARN: a Buffer underflow was seen\nbuffer underflow\n",
        "Join mismatch for the following entries:\n",
        "",
    ):
        log.write_text(text, encoding="utf-8")
        assert interproscan.nextflow_buffer_underflow(log) is None, text
    assert interproscan.nextflow_buffer_underflow(tmp_path / "missing.log") is None
    # only the current attempt's part of the log counts
    log.write_text(_REAL_UNDERFLOW_LOG + "$ nextflow run again\nERROR ~ Error executing process > 'X'\n", encoding="utf-8")
    assert interproscan.nextflow_buffer_underflow(log) is not None
    assert interproscan.nextflow_buffer_underflow(log, len(_REAL_UNDERFLOW_LOG.encode())) is None


def _retry_files(root: Path) -> dict[str, Path]:
    """What a failed Nextflow session leaves in a run directory."""
    work = root / "interproscan_work"
    (work / "ab").mkdir(parents=True)
    (work / "ab" / "task").write_text("x", encoding="utf-8")
    (root / ".nextflow").mkdir()
    (root / ".nextflow" / "history").write_text("x", encoding="utf-8")
    stale = root / "interproscan.tsv"
    stale.write_text("old\n", encoding="utf-8")
    nextflow_log = root / "interproscan_nextflow.log"
    nextflow_log.write_text("nextflow log\n", encoding="utf-8")
    return {"work": work, "stale": stale, "nextflow_log": nextflow_log, "log": root / "interproscan.log"}


def _scripted(log: Path, texts: list[str], codes: list[int]):
    """An ``attempt`` that appends the next text to ``log`` and answers the next exit status."""
    calls: list[int] = []

    def attempt() -> tuple[int, str, str]:
        calls.append(len(calls) + 1)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(f"$ attempt {len(calls)}\n{texts[len(calls) - 1]}")
        return codes[len(calls) - 1], f"2026-11-07T10:00:0{len(calls)}+00:00", f"2026-11-07T10:00:{len(calls) * 10:02d}+00:00"

    return attempt, calls


def test_the_retry_helper_starts_a_new_session_and_records_the_failed_one(tmp_path: Path) -> None:
    files = _retry_files(tmp_path)
    attempt, calls = _scripted(files["log"], [_REAL_UNDERFLOW_LOG, "fine\n"], [1, 0])
    said: list[str] = []
    recorded: list[list[dict]] = []
    outcome = interproscan.run_with_buffer_underflow_retry(
        attempt, log=files["log"], out_dir=tmp_path, work_dir=files["work"], nextflow_log=files["nextflow_log"],
        stale=[files["stale"]], progress=said.append, on_retry=lambda records: recorded.append([dict(r) for r in records]),
    )
    assert calls == [1, 2] and outcome.returncode == 0 and outcome.signature is None
    [retry] = outcome.retries
    assert recorded == [outcome.retries] and retry["attempt"] == 1 and retry["reason"] == "nextflow_buffer_underflow"
    assert (retry["returncode"], retry["seconds"], retry["log"]) == (1, 9.0, "interproscan.log")
    assert retry["nextflow_log"] == "interproscan_nextflow.attempt1.log" and "ERROR ~ Buffer underflow." in retry["log_tail"]
    # nothing of the failed session is left to be reused; its Nextflow log is kept; the run log holds both attempts in order
    assert not files["work"].exists() and not (tmp_path / ".nextflow").exists() and not files["stale"].exists()
    assert not files["nextflow_log"].exists() and (tmp_path / "interproscan_nextflow.attempt1.log").read_text() == "nextflow log\n"
    text = files["log"].read_text(encoding="utf-8")
    assert text.index("$ attempt 1") < text.index("ERROR ~ Buffer underflow.") < text.index("# FunSuite: attempt 1 died") < text.index("$ attempt 2")
    [message] = said
    assert "Nextflow's Buffer underflow" in message and "attempt 2 of 2" in message and "new Nextflow session" in message
    assert interproscan.underflow_retry_words(outcome.retries) == "retried once after Nextflow's Buffer underflow"


def test_the_retry_helper_runs_again_only_for_that_error_and_only_once(tmp_path: Path) -> None:
    # another failure, a success and a failure with no message are returned as they are, after one attempt
    for text, code in (("ERROR ~ Error executing process > 'X'\n", 1), ("", 1), (_REAL_UNDERFLOW_LOG, 0)):
        root = tmp_path / f"case{len(list(tmp_path.iterdir()))}"
        root.mkdir()
        files = _retry_files(root)
        attempt, calls = _scripted(files["log"], [text], [code])
        outcome = interproscan.run_with_buffer_underflow_retry(
            attempt, log=files["log"], out_dir=root, work_dir=files["work"], nextflow_log=files["nextflow_log"], stale=[files["stale"]]
        )
        assert calls == [1] and outcome.returncode == code and outcome.retries == [] and outcome.signature is None
        assert files["work"].is_dir() and files["stale"].is_file() and files["nextflow_log"].is_file()  # untouched
    # the error twice: one more attempt, then the failure is returned, with the signature of the LAST attempt
    root = tmp_path / "twice"
    root.mkdir()
    files = _retry_files(root)
    attempt, calls = _scripted(files["log"], [_REAL_UNDERFLOW_LOG, _REAL_UNDERFLOW_LOG, "never"], [1, 1, 0])
    outcome = interproscan.run_with_buffer_underflow_retry(
        attempt, log=files["log"], out_dir=root, work_dir=files["work"], nextflow_log=files["nextflow_log"]
    )
    assert calls == [1, 2] and outcome.returncode == 1 and len(outcome.retries) == 1 and outcome.signature is not None
    # the number of retries is the caller's or the constant's
    root = tmp_path / "off"
    root.mkdir()
    files = _retry_files(root)
    attempt, calls = _scripted(files["log"], [_REAL_UNDERFLOW_LOG], [1])
    outcome = interproscan.run_with_buffer_underflow_retry(
        attempt, log=files["log"], out_dir=root, work_dir=files["work"], nextflow_log=files["nextflow_log"], retries=0
    )
    assert calls == [1] and outcome.retries == [] and outcome.signature is not None
    assert interproscan.buffer_underflow_retries() == 1  # TOOL_DEFAULTS["interproscan_schedule"]["buffer_underflow_retries"]


def test_a_time_limit_or_a_cancel_is_never_retried(tmp_path: Path) -> None:
    from funsuite_bgc_np.reporting import CommandStopped, TimeLimit, ToolTimeoutError

    for error in (ToolTimeoutError(TimeLimit.start("bgc_annotate", None), ["nextflow"]), CommandStopped("another branch failed", ["nextflow"])):
        root = tmp_path / type(error).__name__
        root.mkdir()
        files = _retry_files(root)
        calls: list[int] = []

        def attempt(error=error, calls=calls, log=files["log"]) -> tuple[int, str, str]:
            calls.append(1)
            with open(log, "a", encoding="utf-8") as handle:
                handle.write(_REAL_UNDERFLOW_LOG)  # even with the error in the log, a stop is a stop
            raise error

        with pytest.raises(type(error)):
            interproscan.run_with_buffer_underflow_retry(
                attempt, log=files["log"], out_dir=root, work_dir=files["work"], nextflow_log=files["nextflow_log"]
            )
        assert calls == [1] and files["work"].is_dir()


def test_a_run_that_dies_of_the_buffer_underflow_is_run_again_in_a_new_session_and_recorded(run_host: dict) -> None:
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    _fake_run_nextflow(run_host["tmp"] / "env", underflow_first=1)
    apps = interproscan.prepare_interproscan(None)
    proteins = [SmipsProtein("TAG_1", "MKSA"), SmipsProtein("TAG_2", "MQQQ")]

    def run(name: str, lines: list[str]) -> dict:
        return interproscan.run_interproscan_on_proteins(
            proteins, run_host["tmp"] / name, sample="S1", parameters=interproscan.run_parameters(apps, cpus=2),
            limit=TimeLimit.start("bgc_annotate", None), input_label="2 proteins", progress=lines.append,
        )

    lines: list[str] = []
    record = run("retried", lines)
    out = run_host["tmp"] / "retried"
    calls = (run_host["nextflow"].parent / "nextflow_calls.txt").read_text(encoding="utf-8").splitlines()
    assert len(calls) == 2 and calls[0] == calls[1]  # the same command, started again
    [retry] = record["retries"]
    assert (retry["attempt"], retry["reason"], retry["returncode"]) == (1, "nextflow_buffer_underflow", 1)
    assert retry["signature"] == "ERROR ~ Buffer underflow." and "subworkflows/prints/main.nf' at line: 11" in retry["check_script"]
    assert retry["join_mismatch"] is False and "ERROR ~ Buffer underflow." in retry["log_tail"]
    assert (out / retry["nextflow_log"]).read_text() == "log of call 1\n"
    [final] = record["runs"]
    assert (final["returncode"], final["attempt"]) == (0, 2) and "reason" not in final
    assert record == interproscan.load_interproscan_run(out) and interproscan.interproscan_run_problems(out) == []
    assert any("Nextflow's Buffer underflow" in line and "attempt 2 of 2" in line for line in lines)
    assert any("InterProScan wrote 6 matches" in line for line in lines)
    assert not (out / "interproscan_work").exists() and not (out / ".nextflow").exists()
    assert sum(line.startswith("$ ") for line in (out / "interproscan.log").read_text().splitlines()) == 2
    # a run with no retry has none of it, and its rows are the retried run's
    clean = run("clean", [])
    assert "retries" not in clean and [r.get("attempt") for r in clean["runs"]] == [None]
    assert clean["results"]["tsv_sha256"] == record["results"]["tsv_sha256"]
    assert (out / "interproscan.tsv").read_bytes() == (run_host["tmp"] / "clean" / "interproscan.tsv").read_bytes()


def test_two_failures_of_the_buffer_underflow_fail_and_the_record_holds_both(run_host: dict) -> None:
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    _fake_run_nextflow(run_host["tmp"] / "env", underflow_first=2)
    apps = interproscan.prepare_interproscan(None)
    out = run_host["tmp"] / "chunk"
    with pytest.raises(RuntimeError, match=r"InterProScan failed \(exit code 1") as failure:
        interproscan.run_interproscan_on_proteins(
            [SmipsProtein("TAG_1", "MKSA")], out, sample="S1", parameters=interproscan.run_parameters(apps, cpus=1),
            limit=TimeLimit.start("bgc_annotate", None), input_label="1 protein",
        )
    message = str(failure.value)
    assert "This was attempt 2" in message and "started again once after Nextflow's Buffer underflow" in message
    assert "this attempt died of Nextflow's Buffer underflow as well" in message
    assert len((run_host["nextflow"].parent / "nextflow_calls.txt").read_text().splitlines()) == 2  # one retry, not more
    manifest = interproscan.load_interproscan_run(out)
    [retry] = manifest["retries"]
    [final] = manifest["runs"]
    assert retry["attempt"] == 1 and (final["returncode"], final["attempt"], final["reason"]) == (1, 2, "nextflow_buffer_underflow")
    assert (out / "interproscan_work" / "ab" / "cdef12").is_dir()  # the last session's task directories are kept, as for any failure
    assert interproscan.interproscan_run_problems(out)  # and the directory is not a readable run


def test_another_failure_of_a_run_is_not_run_again(run_host: dict) -> None:
    _fake_run_nextflow(run_host["tmp"] / "env", returncode=1)
    with pytest.raises(RuntimeError, match=r"InterProScan failed \(exit code 1") as failure:
        interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", cpus=1)
    assert "started again" not in str(failure.value) and "attempt" not in str(failure.value)
    assert len((run_host["nextflow"].parent / "nextflow_calls.txt").read_text().splitlines()) == 1
    assert "retries" not in interproscan.load_interproscan_run(run_host["tmp"] / "results" / "S1" / "interproscan")


def test_the_standalone_command_runs_a_genome_again_after_the_buffer_underflow(run_host: dict) -> None:
    _fake_run_nextflow(run_host["tmp"] / "env", underflow_first=1)
    out = interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", cpus=2)
    assert len((run_host["nextflow"].parent / "nextflow_calls.txt").read_text().splitlines()) == 2
    manifest = interproscan.load_interproscan_run(out)
    assert [retry["attempt"] for retry in manifest["retries"]] == [1] and [run["attempt"] for run in manifest["runs"]] == [2]
    assert interproscan.interproscan_run_problems(out) == [] and manifest["results"]["rows"] == 6
    # the finished run is reused as any other: the retry is in no reuse test
    interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results", cpus=8)
    assert len((run_host["nextflow"].parent / "nextflow_calls.txt").read_text().splitlines()) == 2


def test_run_interproscan_preflight_names_the_engine_and_downloads_nothing(run_host: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "funsuite_bgc_np.interproscan.interproscan_container_problems",
        lambda *a, **k: ["InterProScan runs its member tools in docker containers ..., but 'docker info' failed: down."],
    )
    with pytest.raises(RuntimeError, match="'docker info' failed") as failure:
        interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results")
    assert "funsuite setup --tools interproscan" in str(failure.value)
    assert not (run_host["nextflow"].parent / "nextflow_calls.txt").exists()
    with pytest.raises(RuntimeError, match="not an application of InterProScan"):
        interproscan.prepare_interproscan(None, "Pfam,NotAMember")


def test_the_run_problems_smips_checks_and_the_rows_it_copies(run_host: dict) -> None:
    from funsuite_bgc_np.cassis import read_smips_proteins

    out = interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "results")
    digest = interproscan.proteome_sha256(read_smips_proteins(run_host["genome"]).proteins)
    assert interproscan.interproscan_run_problems(out, applications=["Pfam", "PROSITE-patterns"], proteome_digest=digest) == []
    [other] = interproscan.interproscan_run_problems(out, proteome_digest="0" * 64)
    assert "was made on another proteome" in other
    [missing] = interproscan.interproscan_run_problems(out, applications=["SignalP-Euk"])
    assert "did not run SignalP-Euk" in missing
    [none] = interproscan.interproscan_run_problems(run_host["tmp"] / "nowhere")
    assert "No InterProScan run in" in none and "'funsuite interproscan'" in none and "interproscan_ingest" in none

    target = run_host["tmp"] / "smips.tsv"
    counts = interproscan.copy_run_rows(out / "interproscan.tsv", target, {"G1", "G2", "G3"}, cassis.SMIPS_APPLICATIONS)
    assert counts == {"rows": 3, "rows_other_members": 2, "rows_other_proteins": 1, "proteins": 2}
    assert [line.split("\t")[3] for line in target.read_text().splitlines()] == ["Pfam", "SUPERFAMILY", "PROSITE patterns"]


def test_interproscan_is_no_bgc_mining_tool_and_runs_on_a_list_of_proteins(run_host: dict) -> None:
    """Decision 41 (T316): InterProScan left BGC Mining's registry; ``run_interproscan_on_proteins`` is the one run of the
    standalone command and of BGC Annotate's chunks (the proteins of the consolidated BGCs, one record per locus tag)."""
    from funsuite_bgc_np.base import registry
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    with pytest.raises(KeyError, match="is not registered"):
        registry.get("interproscan")
    apps = interproscan.prepare_interproscan(None)
    out = run_host["tmp"] / "chunk"
    lines: list[str] = []
    proteins = [SmipsProtein("TAG_1", "MKSA"), SmipsProtein("TAG_2", "MKSA"), SmipsProtein("TAG_3", "MQQQ")]
    record = interproscan.run_interproscan_on_proteins(
        proteins,
        out,
        sample="S1",
        parameters=interproscan.run_parameters(apps, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="3 protein(s) of the consolidated BGCs of S1",
        identifiers="the locus tags of the BGC genes",
        scope={"proteins": "the proteins of the consolidated BGCs"},
        progress=lines.append,
    )
    calls = (run_host["nextflow"].parent / "nextflow_calls.txt").read_text(encoding="utf-8").splitlines()
    argv = calls[-1].split()[1:]
    assert argv[argv.index("--applications") + 1] == ",".join(DEFAULT_APPLICATIONS)  # every member, deep learning included
    assert (argv[argv.index("--cpus") + 1], argv[argv.index("--max-workers") + 1]) == ("1", "2")  # T591: one thread a task, two tasks at once
    assert record == interproscan.load_interproscan_run(out)
    assert record["scope"] == {"proteins": "the proteins of the consolidated BGCs"}
    assert record["proteome"]["proteins"] == 3 and record["proteome"]["contigs"] is None
    assert record["proteome"]["identifiers"] == "the locus tags of the BGC genes"
    assert record["proteome"]["sha256"] == interproscan.proteome_sha256(proteins)
    assert record["members"]["deep_learning"] == ["DeepTMHMM2"]
    assert interproscan.interproscan_run_problems(out) == []
    assert not (out / "interproscan_work").exists() and any("InterProScan wrote 6 matches" in line for line in lines)
    # a record that sent no protein (an empty scope) needs no run to be readable
    empty = run_host["tmp"] / "empty"
    empty.mkdir()
    (empty / "interproscan.tsv").write_text("", encoding="utf-8")
    (empty / "interproscan.json").write_text('{"results": []}', encoding="utf-8")
    (empty / "S1_interproscan_run.json").write_text(
        json.dumps({"tool": "interproscan", "proteome": {"proteins": 0}, "runs": []}), encoding="utf-8"
    )
    assert interproscan.interproscan_run_problems(empty) == []


# ------------------------------------------------------------------------------
# PANTHER subfamilies: what TreeGrafter assigned (card T326)
# ------------------------------------------------------------------------------


def _panther_match(family: str = "PTHR11014", model: str | None = None, node: str | None = None, library: str = "PANTHER") -> dict:
    """A match as InterProScan 6's JSON writes it (``ProcessOutputJSON.writePANTHER``): ``model-ac`` is the subfamily
    TreeGrafter gave, else the family; ``ancestralNode`` the node it grafted the sequence to, else null."""
    return {
        "signature": {"accession": family, "signatureLibraryRelease": {"library": library, "version": "19.0"}},
        "model-ac": model or family,
        "ancestralNode": node,
        "locations": [{"start": 1, "end": 9}],
    }


def test_the_unreleased_treegrafter_patch_is_named_from_the_run_s_own_record() -> None:
    """Card T488 (comparison row A01): the report names upstream's commit 3c7942b as an unreleased patch on InterProScan
    6.0.3.0 when, and only when, the run's record says its TreeGrafter script is that commit's file."""
    patch = interproscan.treegrafter_patch({"treegrafter_script_sha256": interproscan.TREEGRAFTER_FIX_SHA256})
    assert patch is not None
    assert patch["base_release"] == interproscan.INTERPROSCAN_VERSION == "6.0.3.0"
    assert patch["commit"] == interproscan.TREEGRAFTER_FIX_COMMIT and patch["commit"].startswith("3c7942b")
    assert patch["sha256"] == interproscan.TREEGRAFTER_FIX_SHA256 and patch["replaces_sha256"] == interproscan.TREEGRAFTER_DEFECT_SHA256
    assert patch["status"] == "unreleased upstream patch" and patch["file"] == interproscan.TREEGRAFTER_SCRIPT
    assert patch["statement"] == interproscan.TREEGRAFTER_PATCH_STATEMENT
    assert "pull request #360" in patch["statement"] and "in no tagged release" in patch["statement"]
    # the release's own script, an unknown one, a record that names none and no record: nothing is patched
    for record in ({"treegrafter_script_sha256": interproscan.TREEGRAFTER_DEFECT_SHA256}, {"treegrafter_script_sha256": "0" * 64}, {}, None):
        assert interproscan.treegrafter_patch(record) is None


def test_panther_subfamilies_count_what_treegrafter_gave() -> None:
    from funsuite_bgc_np.interproscan import TREEGRAFTER_DEFECT, TREEGRAFTER_DEFECT_SHA256, PantherSubfamilies

    none = PantherSubfamilies()
    none.add({"matches": [_panther_match(), _panther_match("PF00067", library="Pfam")]})
    none.add({"matches": [_panther_match("PTHR24305"), _panther_match("PTHR24305")]})  # two matches, one sequence
    none.add({"matches": []})
    expected = {
        "ran": True,
        "matches": 3,
        "sequences": 2,
        "placed_by_treegrafter": 0,
        "with_subfamily": 0,
        "distinct_subfamilies": 0,
        "status": "none_placed",
        "statement": "TreeGrafter placed none of the 3 PANTHER match(es) (2 sequence(s)) and assigned no subfamily: every "
        "PANTHER match carries its family only.",
        "known_cause": None,
    }
    assert none.record(ran=True, treegrafter_sha256=None) == expected
    assert none.record(ran=True, treegrafter_sha256="0" * 64) == expected  # another script: no cause is claimed
    # the release's script: the cause is named
    assert none.record(ran=True, treegrafter_sha256=TREEGRAFTER_DEFECT_SHA256)["known_cause"] == TREEGRAFTER_DEFECT

    placed = PantherSubfamilies()
    placed.add({"matches": [_panther_match(node="PTN000123456")]})
    placed.add({"matches": [_panther_match(model="PTHR11014-SF63")]})  # not a subfamily accession: no subfamily
    record = placed.record(ran=True, treegrafter_sha256=TREEGRAFTER_DEFECT_SHA256)
    assert (record["status"], record["placed_by_treegrafter"], record["with_subfamily"], record["known_cause"]) == ("no_subfamily", 1, 0, None)
    assert record["statement"].startswith("TreeGrafter placed 1 of the 2 PANTHER match(es), none at a node PANTHER annotates")

    assigned = PantherSubfamilies()
    assigned.add({"matches": [_panther_match(model="PTHR11014:SF63", node="PTN000123456")]})
    assigned.add({"matches": [_panther_match(model="PTHR11014:SF63", node="PTN000123456")]})
    assigned.add({"matches": [_panther_match("PTHR24305", model="PTHR24305:SF1", node="PTN000999")]})
    assigned.add({"matches": [_panther_match("PTHR46206")]})  # one TreeGrafter could not place
    record = assigned.record(ran=True, treegrafter_sha256=TREEGRAFTER_DEFECT_SHA256)
    assert (record["status"], record["with_subfamily"], record["distinct_subfamilies"], record["placed_by_treegrafter"]) == ("assigned", 3, 2, 3)
    assert record["statement"] == "TreeGrafter assigned a subfamily to 3 of the 4 PANTHER match(es) (2 distinct subfamily(ies); 3 placed)."
    assert record["known_cause"] is None

    assert PantherSubfamilies().record(ran=True, treegrafter_sha256=None)["status"] == "no_match"
    assert none.record(ran=False, treegrafter_sha256=None)["status"] == "not_run"
    assert interproscan.panther_ran(["Pfam", "PANTHER"]) and not interproscan.panther_ran(["Pfam"])


def test_the_treegrafter_defect_is_the_releases_script_and_its_diagnosis() -> None:
    from funsuite_bgc_np.interproscan import TREEGRAFTER_DEFECT, TREEGRAFTER_SCRIPT

    assert re.fullmatch(r"[0-9a-f]{64}", PINNED_TREEGRAFTER["TREEGRAFTER_DEFECT_SHA256"]) and TREEGRAFTER_SCRIPT == "bin/treegrafter.py"
    assert PINNED_TREEGRAFTER["TREEGRAFTER_DEFECT_SHA256"] == "bf30c68aa8782d427a827b73838452f896905136b0dd3f5db61e5bc988dbefe6"
    for words in (INTERPROSCAN_VERSION, "Tree_MSF/<family>.AN.fasta", "summed length", "alignment width", "exit status 0", "#360"):
        assert words in TREEGRAFTER_DEFECT, words
    # since card T343 setup installs the fix, which the diagnosis names (and names no card: a reader of the summary has none)
    assert "'funsuite setup --tools interproscan' installs it in place of the release's script." in TREEGRAFTER_DEFECT
    assert "T326" not in TREEGRAFTER_DEFECT and "T343" not in TREEGRAFTER_DEFECT


def test_upstreams_fixed_treegrafter_script_is_pinned_as_decided() -> None:
    """Card T343, board decision 42: the file of commit 3c7942b of ebi-pf-team/interproscan6 (pull request #360), by
    its sha256, its size and its raw URL at that commit; Apache-2.0 like the pipeline. The values were read from GitHub on
    2026-10-21 (the commit's one file, the pull request's head carrying the same bytes)."""
    assert interproscan.TREEGRAFTER_FIX_COMMIT == "3c7942bd927886987d52f1dec06bf46a03521366"
    assert PINNED_TREEGRAFTER["TREEGRAFTER_FIX_SHA256"] == "660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a"
    assert PINNED_TREEGRAFTER["TREEGRAFTER_FIX_BYTES"] == 4815
    assert interproscan.TREEGRAFTER_FIX_URL == (
        "https://raw.githubusercontent.com/ebi-pf-team/interproscan6/3c7942bd927886987d52f1dec06bf46a03521366/bin/treegrafter.py"
    )
    assert interproscan.TREEGRAFTER_FIX_PULL_REQUEST == "https://github.com/ebi-pf-team/interproscan6/pull/360"
    assert interproscan.TREEGRAFTER_FIX_LICENSE == "Apache-2.0"
    assert interproscan.INTERPROSCAN_REPO_URL.removesuffix(".git") in interproscan.TREEGRAFTER_FIX_PULL_REQUEST
    # the script a run used is named by its commit: the fix, the release's own, or none for any other
    assert interproscan.treegrafter_script_commit(STAND_IN_FIXED_SHA256) == interproscan.TREEGRAFTER_FIX_COMMIT
    assert interproscan.treegrafter_script_commit(STAND_IN_RELEASE_SHA256) == INTERPROSCAN_COMMIT
    assert interproscan.treegrafter_script_commit("0" * 64) is None and interproscan.treegrafter_script_commit(None) is None


def test_the_pre_flight_of_panther_refuses_any_treegrafter_script_but_upstreams_fix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from funsuite_bgc_np.interproscan import treegrafter_script_problem, treegrafter_script_sha256

    install = fake_interproscan_install(tmp_path)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr("funsuite_bgc_np.interproscan.nextflow_problem", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.interproscan.interproscan_container_problems", lambda *_: [])
    script = install / "pipeline" / "bin" / "treegrafter.py"
    # the fix (the fake install's stand-in): ready, nothing said
    assert treegrafter_script_sha256(install) == STAND_IN_FIXED_SHA256 and treegrafter_script_problem(install) is None
    assert check_interproscan()["interproscan_pipeline"] == [] and check_interproscan_health()["ready"] is True
    assert not any("TreeGrafter" in note for note in check_interproscan_health()["notes"])

    cases = {
        STAND_IN_RELEASE_TREEGRAFTER: f"is still the release's own (sha256 {STAND_IN_RELEASE_SHA256}), with which "
        "TreeGrafter assigns no PANTHER subfamily",
        b"# edited by hand\n": f"has sha256 {hashlib.sha256(b'# edited by hand' + bytes([10])).hexdigest()}: it is "
        "neither upstream's fix nor the release's script, so it was changed by hand",
        None: "is missing or unreadable",
    }
    for content, found in cases.items():
        write_treegrafter(install, content)
        problem = treegrafter_script_problem(install)
        assert problem == (
            f"PANTHER's TreeGrafter script {script} {found}. FunSuite runs PANTHER only with upstream's fix of it (commit "
            f"3c7942b of ebi-pf-team/interproscan6, pull request #360, sha256 {STAND_IN_FIXED_SHA256}), which 'funsuite "
            "setup --tools interproscan' installs in its place; nothing is downloaded at run time. Run "
            "'funsuite setup --tools interproscan'."
        )
        # a run with PANTHER (the full set, or PANTHER named) is refused, naming the setup step
        assert check_interproscan()["interproscan_pipeline"] == [problem]
        assert check_interproscan(applications=["PANTHER"])["interproscan_pipeline"] == [problem]
        health = check_interproscan_health()
        assert health["ready"] is False and problem in health["errors"] and health["assets"]["interproscan_pipeline"] is False
        with pytest.raises(RuntimeError, match=r"TreeGrafter script .* Run 'funsuite setup --tools interproscan'"):
            interproscan.prepare_interproscan(None)
        # a run without PANTHER does not need it (SMIPS's five members, for one)
        assert check_interproscan(applications=["Pfam", "SMART"])["interproscan_pipeline"] == []
        # setup sees the install as incomplete, so 'funsuite setup --tools interproscan' puts the fix in place
        assert problem in interproscan_install_problems(install)


def test_setup_puts_upstreams_fixed_treegrafter_script_in_an_install_made_before_t343(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An install complete but for the script (and its record entry), as T255's setup left it: setup downloads that one
    file and nothing else, keeps every archive and image, and records it. A second setup leaves it alone."""
    archives = _fake_data_archives()
    ebi, host = _FakeEbi(archives), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"
    with _bootstrap_context(tmp_path, ebi, host, archives), patch(
        "funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"
    ):
        assert bootstrap_interproscan() == install
        record = interproscan_install_record(install)
        # as before card T343: the release's script, no record entry
        write_treegrafter(install, STAND_IN_RELEASE_TREEGRAFTER)
        del record["treegrafter_script"]
        (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
        problems = interproscan_install_problems(install)
        assert len(problems) == 2 and "is still the release's own" in problems[0] and "does not record upstream's" in problems[1]
        ebi.calls.clear()
        host.commands.clear()
        capsys.readouterr()
        assert bootstrap_interproscan() == install
        assert ebi.calls == [interproscan.TREEGRAFTER_FIX_URL, f"{INTERPROSCAN_DATA_URL}/versions.json"]
        assert not [c for c in host.commands if c[:2] in (["git", "clone"], ["docker", "pull"]) or c[0] == "tar"]
        assert (install / "pipeline" / "bin" / "treegrafter.py").read_bytes() == STAND_IN_FIXED_TREEGRAFTER
        after = interproscan_install_record(install)
        assert after["data_archives"] == record["data_archives"] and after["images"] == record["images"]
        assert after["treegrafter_script"]["sha256"] == STAND_IN_FIXED_SHA256 and after["treegrafter_script"]["installed"]
        assert interproscan_install_problems(install) == []

        # a setup that goes through an install whose script is already the fix keeps the file, downloads nothing for
        # it and keeps the time it was put there
        kept = after["treegrafter_script"]["installed"]
        record = {**after, "applications": []}  # any other problem sends setup through the install again
        (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
        ebi.calls.clear()
        assert bootstrap_interproscan() == install
        assert interproscan.TREEGRAFTER_FIX_URL not in ebi.calls
        assert interproscan_install_record(install)["treegrafter_script"]["installed"] == kept
        assert "Keeping upstream's fixed TreeGrafter script" in capsys.readouterr().out


def test_setup_refuses_a_treegrafter_download_or_a_script_that_is_not_pinned(tmp_path: Path) -> None:
    archives = _fake_data_archives()
    # GitHub answers another file: refused, the release's script kept, nothing else downloaded
    ebi, host = _FakeEbi(archives, treegrafter=STAND_IN_FIXED_TREEGRAFTER + b"# moved\n"), _FakeHost()
    install = tmp_path / "third_party" / f"interproscan-{INTERPROSCAN_VERSION}"
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match=r"answered \d+\+ bytes with sha256 [0-9a-f]{64}, not the pinned \d+ bytes"),
    ):
        bootstrap_interproscan()
    script = install / "pipeline" / "bin" / "treegrafter.py"
    assert script.read_bytes() == STAND_IN_RELEASE_TREEGRAFTER and not list(script.parent.glob(".*.part"))
    assert ebi.calls == [interproscan.TREEGRAFTER_FIX_URL] and not (install / "data").exists()

    # the same size, other bytes: refused by the sha256
    same_size = bytes(len(STAND_IN_FIXED_TREEGRAFTER))
    ebi = _FakeEbi(archives, treegrafter=same_size)
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match=f"answered {len(same_size)} bytes with sha256 {hashlib.sha256(same_size).hexdigest()}"),
    ):
        bootstrap_interproscan()
    assert script.read_bytes() == STAND_IN_RELEASE_TREEGRAFTER

    # a script changed by hand: nothing is replaced, nothing downloaded
    write_treegrafter(install, b"# edited by hand\n")
    ebi = _FakeEbi(archives)
    with (
        _bootstrap_context(tmp_path, ebi, host, archives),
        patch("funsuite_bgc_np.interproscan.detect_container_engine", return_value="docker"),
        pytest.raises(RuntimeError, match=r"neither the release's TreeGrafter script .* so the clone was changed\. Nothing was replaced"),
    ):
        bootstrap_interproscan()
    assert script.read_bytes() == b"# edited by hand\n" and ebi.calls == []


def test_a_run_records_the_panther_subfamilies_and_says_when_treegrafter_placed_none(
    run_host: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.interproscan import TREEGRAFTER_DEFECT
    from funsuite_bgc_np.reporting import TimeLimit

    source = run_host["tmp"] / "run.json"
    source.write_text(
        json.dumps(
            {
                "interproscan-version": INTERPROSCAN_VERSION,
                "interpro-version": INTERPRO_DATA_VERSION,
                "results": [
                    {"sequence": "MKSA", "md5": "x", "matches": [_panther_match()], "xref": [{"id": "TAG_1", "name": "TAG_1"}]},
                    {"sequence": "MQQQ", "md5": "y", "matches": [], "xref": [{"id": "TAG_2", "name": "TAG_2"}]},
                ],
            }
        ),
        encoding="utf-8",
    )
    _fake_run_nextflow(run_host["tmp"] / "env", json_source=source)
    apps = interproscan.prepare_interproscan(None)
    proteins = [SmipsProtein("TAG_1", "MKSA"), SmipsProtein("TAG_2", "MQQQ")]

    def run(out: Path, lines: list[str]) -> dict:
        return interproscan.run_interproscan_on_proteins(
            proteins,
            out,
            sample="S1",
            parameters=interproscan.run_parameters(apps, cpus=2),
            limit=TimeLimit.start("bgc_annotate", None),
            input_label="2 protein(s)",
            progress=lines.append,
        )

    # with upstream's fix (card T343) a run that placed nothing says so, and names no known cause
    lines: list[str] = []
    record = run(run_host["tmp"] / "fixed", lines)
    assert record["tool_version"]["treegrafter_script_sha256"] == STAND_IN_FIXED_SHA256
    assert record["tool_version"]["treegrafter_script_commit"] == interproscan.TREEGRAFTER_FIX_COMMIT
    panther = record["results"]["panther"]
    assert (panther["status"], panther["matches"], panther["placed_by_treegrafter"], panther["known_cause"]) == ("none_placed", 1, 0, None)
    assert [line for line in lines if line.startswith("PANTHER: ")] == [f"PANTHER: {panther['statement']}"]

    # a run made with the release's script (before card T343; the pre-flight refuses it now) names the cause
    write_treegrafter(run_host["install"], STAND_IN_RELEASE_TREEGRAFTER)
    lines = []
    out = run_host["tmp"] / "chunk"
    record = run(out, lines)
    assert record["tool_version"]["treegrafter_script_sha256"] == STAND_IN_RELEASE_SHA256
    assert record["tool_version"]["treegrafter_script_commit"] == INTERPROSCAN_COMMIT
    panther = record["results"]["panther"]
    assert (panther["status"], panther["matches"], panther["placed_by_treegrafter"]) == ("none_placed", 1, 0)
    assert panther["known_cause"] == TREEGRAFTER_DEFECT and record == interproscan.load_interproscan_run(out)
    (said,) = [line for line in lines if line.startswith("PANTHER: ")]
    assert said == f"PANTHER: {panther['statement']} {TREEGRAFTER_DEFECT}"

    # a JSON InterProScan cannot have written after exit status 0 fails the run loudly, the task directories kept
    source.write_text('{"results": [', encoding="utf-8")
    with pytest.raises(RuntimeError, match="ended with exit code 0 but its interproscan.json cannot be read"):
        interproscan.run_interproscan_on_proteins(
            [SmipsProtein("TAG_1", "MKSA")],
            run_host["tmp"] / "broken",
            sample="S1",
            parameters=interproscan.run_parameters(apps, cpus=2),
            limit=TimeLimit.start("bgc_annotate", None),
            input_label="1 protein",
        )
    assert (run_host["tmp"] / "broken" / "interproscan_work").is_dir()


def test_a_genome_run_made_with_another_treegrafter_script_is_not_reused(run_host: dict) -> None:
    """``funsuite interproscan`` reuses a finished run only when PANTHER ran with the install's script (card T343): a run
    made before setup put upstream's fix in place holds no subfamily, so it runs again; a run without PANTHER is reused."""
    calls = run_host["nextflow"].parent / "nextflow_calls.txt"
    results = run_host["tmp"] / "results"
    out = interproscan.run_interproscan(run_host["genome"], output_dir=results)
    manifest = interproscan.load_interproscan_run(out)
    parameters = manifest["parameters"]
    assert interproscan.is_interproscan_run_complete(out, parameters)
    # as a run of the release's script recorded it
    manifest["tool_version"]["treegrafter_script_sha256"] = STAND_IN_RELEASE_SHA256
    interproscan.interproscan_run_manifest_path(out, "S1").write_text(json.dumps(manifest), encoding="utf-8")
    assert not interproscan.is_interproscan_run_complete(out, parameters)
    assert interproscan.is_interproscan_run_complete(out, None)  # SMIPS's reading of it does not depend on PANTHER
    assert interproscan.is_interproscan_run_complete(out, {**parameters, "applications": []}) is False  # other members
    interproscan.run_interproscan(run_host["genome"], output_dir=results)
    assert len(calls.read_text().splitlines()) == 2
    assert interproscan.load_interproscan_run(out)["tool_version"]["treegrafter_script_sha256"] == STAND_IN_FIXED_SHA256
    interproscan.run_interproscan(run_host["genome"], output_dir=results)
    assert len(calls.read_text().splitlines()) == 2  # now reused

    # a run without PANTHER never compares the script
    pfam = interproscan.run_interproscan(run_host["genome"], output_dir=run_host["tmp"] / "pfam", applications="Pfam")
    pfam_manifest = interproscan.load_interproscan_run(pfam)
    pfam_manifest["tool_version"]["treegrafter_script_sha256"] = STAND_IN_RELEASE_SHA256
    interproscan.interproscan_run_manifest_path(pfam, "S1").write_text(json.dumps(pfam_manifest), encoding="utf-8")
    assert interproscan.is_interproscan_run_complete(pfam, pfam_manifest["parameters"])


@pytest.mark.integration
def test_the_install_runs_upstreams_fixed_treegrafter_script() -> None:
    """The install's TreeGrafter script is upstream's fix that ``funsuite setup`` puts in place (card T343), the file the
    pinned sha256 names; skipped without an install. An install set up before T343 still has the release's own script:
    the pre-flight refuses it, and so does this test, naming the setup step."""
    install = interproscan.find_interproscan()
    if install is None:
        pytest.skip("InterProScan is not installed (funsuite setup --tools interproscan)")
    script = Path(install) / "pipeline" / interproscan.TREEGRAFTER_SCRIPT
    digest = interproscan.treegrafter_script_sha256(install)
    assert digest == PINNED_TREEGRAFTER["TREEGRAFTER_FIX_SHA256"], (
        f"{script} has sha256 {digest}"
        + (" (the release's own)" if digest == PINNED_TREEGRAFTER["TREEGRAFTER_DEFECT_SHA256"] else "")
        + ": run 'funsuite setup --tools interproscan'"
    )
    text = script.read_text(encoding="utf-8")
    # the fix itself: the expected length is the width of the alignment's first sequence, not a sum over every line
    assert "length = get_alignment_width(fasta_path)" in text and "def get_alignment_width(fasta_path: Path) -> int:" in text
    assert 'if line[0] != ">":\n                    length += len(line)' not in text
    assert os.access(script, os.X_OK)  # Nextflow runs it by name from the pipeline's bin/
    assert interproscan.check_interproscan(applications=["PANTHER"])["interproscan_pipeline"] == []


# ------------------------------------------------------------------------------
# Card T482: the engine's memory pre-flight, the emulation record, the full-length check
# ------------------------------------------------------------------------------

GIB = 1024**3
DOCKER_DESKTOP_8GB = 8_319_504_384  # MemTotal of the author's Docker Desktop VM ("8 GB" setting): 7934 MiB


def _preflight_install(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A complete fake install whose images, Nextflow and licensed copies are taken as in order, so that the engine's memory
    is the one thing the pre-flight can still refuse."""
    install = fake_interproscan_install(tmp_path / "ipr")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr("funsuite_bgc_np.interproscan.nextflow_problem", lambda: None)
    monkeypatch.setattr("funsuite_bgc_np.interproscan.interproscan_container_problems", lambda *a, **k: [])
    return install


def test_an_engine_below_deeptmhmm2s_memory_is_refused_naming_the_requirement(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _preflight_install(monkeypatch, tmp_path)
    need = interproscan.deeptmhmm2_min_engine_memory_mb()
    # T482's 7,680 MiB (Af293's measured peak + the engine's own processes), doubled by T760 (the user's decision of 2026-11-08):
    # above the 8 GiB DeepTMHMM2's task asks
    assert need == 15360 == 2 * 7680 and need > interproscan.LARGEST_TASK_MEMORY_MB

    # a fake engine with a 6 GB VM is refused, by every route to the pre-flight, with the memory it needs named
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: 6 * GIB)
    [problem] = check_interproscan()["interproscan_engine_memory"]
    assert "docker reports 6144 MiB (6.00 GiB)" in problem and "below the 15360 MiB (15.00 GiB) a run with DeepTMHMM2 needs" in problem
    assert "8192 MiB (label mem_high)" in problem and "peaked at 7.4 GB" in problem and "Docker Desktop: Settings > Resources > Memory" in problem
    assert "passed 8.3 GiB" in problem and "Rickiella edulis" in problem and "until it reports at least 15360 MiB" in problem
    assert interproscan.DEEPTMHMM2_MEASURED_MEMORY in problem
    assert "bgc_annotate.deeptmhmm2_min_engine_memory_mb" in problem and "--skip-deep-learning" in problem
    health = check_interproscan_health()
    assert health["ready"] is False and health["assets"]["interproscan_engine_memory"] is False and problem in health["errors"]
    with pytest.raises(RuntimeError, match="InterProScan failed pre-flight verification") as refused:
        interproscan.prepare_interproscan(None)
    assert "15360 MiB" in str(refused.value) and "6144 MiB" in str(refused.value)
    # a run without DeepTMHMM2 is not concerned (it asks Nextflow for no more than 4 GiB of any other member)
    assert check_interproscan(applications=["Pfam", "SMART"])["interproscan_engine_memory"] == []
    assert interproscan.prepare_interproscan(None, "Pfam,SMART") == ["Pfam", "SMART"]
    with pytest.raises(RuntimeError, match="15360 MiB"):
        interproscan.prepare_interproscan(None, "Pfam,DeepTMHMM2")
    assert interproscan.prepare_interproscan(None, "Pfam,DeepTMHMM2", skip_deep_learning=True) == ["Pfam"]


def test_the_memory_boundaries_and_an_engine_that_reports_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _preflight_install(monkeypatch, tmp_path)
    mib = 1024 * 1024
    # Docker Desktop's "8 GB" setting (the VM in which DeepTMHMM2 was killed on Rickiella edulis, T760) is refused, and so is
    # T482's old floor; the floor itself and a 16 GiB engine pass
    boundaries = (
        (DOCKER_DESKTOP_8GB, True),
        (7 * GIB, True),
        (7680 * mib, True),
        (15360 * mib - 1, True),
        (15360 * mib, False),
        (16 * GIB, False),
        (64 * GIB, False),
    )
    for memory, refused in boundaries:
        monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine, memory=memory: memory)
        assert bool(check_interproscan()["interproscan_engine_memory"]) is refused, memory
    # an engine that reports no memory (Apptainer and Singularity run on the host; an unreadable value) is not judged:
    # the run's record says null, and nothing is invented
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: None)
    assert check_interproscan()["interproscan_engine_memory"] == []
    assert interproscan.engine_memory_problem("apptainer", ["DeepTMHMM2"]) is None
    assert interproscan.engine_memory_problem("docker", ["DeepTMHMM2"], engine_memory=6 * GIB).startswith("docker reports 6144 MiB")
    assert "podman machine set --memory" in interproscan.engine_memory_problem("podman", ["deeptmhmm2"], engine_memory=4 * GIB)
    # the executor's floor is a scheduling budget, no longer silent: the engine of the author's host is below it
    assert interproscan.executor_memory_floored(DOCKER_DESKTOP_8GB) is True
    assert interproscan.executor_memory_floored(16 * GIB) is False and interproscan.executor_memory_floored(None) is None
    # the number is the constant of TOOL_DEFAULTS, not a copy
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "deeptmhmm2_min_engine_memory_mb", 9000)
    assert "9000 MiB" in interproscan.engine_memory_problem("docker", ["DeepTMHMM2"], engine_memory=DOCKER_DESKTOP_8GB)


def test_the_engine_is_read_from_the_engine_itself(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``docker info`` and ``podman info`` give the memory and architecture, ``image inspect`` the image's platform: read
    through the engine on PATH, never from the host (a remote engine is not the host)."""
    bin_dir = tmp_path / "bin"
    executable(
        bin_dir / "docker",
        'case "$1 $2 $3" in\n'
        '  "info --format {{.MemTotal}}") echo 8319504384;;\n'
        '  "info --format {{.Architecture}}") echo aarch64;;\n'
        '  "image inspect --format") case "$5" in *deeptmhmm2*|*signalp*) echo linux/amd64;; *hmmer*) echo linux/arm64;; *) exit 1;; esac;;\n'
        "  *) exit 1;;\n"
        "esac\n",
    )
    executable(
        bin_dir / "podman",
        'case "$1 $2 $3" in\n'
        '  "info --format {{.Host.MemTotal}}") echo 4294967296;;\n'
        '  "info --format {{.Host.Arch}}") echo amd64;;\n'
        '  "image inspect --format") echo "linux/amd64";;\n'
        "esac\n",
    )
    monkeypatch.setenv("PATH", str(bin_dir))
    assert _ENGINE_MEMORY_BYTES("docker") == DOCKER_DESKTOP_8GB and _ENGINE_MEMORY_BYTES("podman") == 4 * GIB
    assert _ENGINE_ARCHITECTURE("docker") == "arm64" and _ENGINE_ARCHITECTURE("podman") == "amd64"
    assert _IMAGE_PLATFORM("docker", "interpro/deeptmhmm2:0.1.0-ffccb76") == "linux/amd64"
    assert _IMAGE_PLATFORM("docker", "interpro/hmmer:3.3") == "linux/arm64"
    assert _IMAGE_PLATFORM("docker", "interpro/unknown:1") is None  # the engine does not hold it
    assert _IMAGE_PLATFORM("podman", "interpro/hmmer:3.3") == "linux/amd64"
    # Apptainer and Singularity: no engine VM, and an image file states no platform
    for engine in ("apptainer", "singularity"):
        assert _ENGINE_MEMORY_BYTES(engine) is None and _ENGINE_ARCHITECTURE(engine) is None
        assert _IMAGE_PLATFORM(engine, "interpro/hmmer:3.3") is None
    # an engine that is not there, or answers nothing, is "not reported" and never an exception
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    assert _ENGINE_MEMORY_BYTES("docker") is None and _ENGINE_ARCHITECTURE("docker") is None and _IMAGE_PLATFORM("docker", "x:1") is None
    assert [interproscan.normalise_architecture(name) for name in ("x86_64", "AMD64", "aarch64", "arm64", "riscv64", "", None)] == [
        "amd64", "amd64", "arm64", "arm64", "riscv64", None, None
    ]  # fmt: skip


def test_the_emulation_record_compares_the_images_with_the_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    amd64, arm64 = "linux/amd64", "linux/arm64"
    monkeypatch.setattr("funsuite_bgc_np.interproscan.image_platform", lambda engine, image: arm64 if image == "b:1" else amd64)
    # Apple silicon: an arm64 VM runs the amd64 member images emulated
    record = interproscan.emulation_record("docker", ["a:1", "c:1"], architecture="arm64")
    assert record == {
        "engine_architecture": "arm64",
        "image_platforms": {"a:1": amd64, "c:1": amd64},
        "emulated": True,
        "emulated_images": ["a:1", "c:1"],
    }
    # a Linux x86-64 engine runs them natively
    native = interproscan.emulation_record("docker", ["a:1", "c:1"], architecture="amd64")
    assert native["emulated"] is False and native["emulated_images"] == []
    # one emulated image makes the run emulated; an image of the engine's own architecture is not listed
    mixed = interproscan.emulation_record("docker", ["a:1", "b:1"], architecture="arm64")
    assert mixed["emulated"] is True and mixed["emulated_images"] == ["a:1"]
    # unknown is unknown: no engine architecture, or an image whose platform is not reported, with nothing that mismatches
    assert interproscan.emulation_record("docker", ["a:1"], architecture=None)["emulated"] is None
    monkeypatch.setattr("funsuite_bgc_np.interproscan.image_platform", lambda engine, image: None)
    assert interproscan.emulation_record("docker", ["a:1"], architecture="arm64")["emulated"] is None
    assert interproscan.emulation_record("docker", [], architecture="arm64")["emulated"] is None


def test_a_run_with_deeptmhmm2_is_refused_when_the_engine_shrank_after_the_preflight(
    run_host: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T760: the pre-flight passed on a 16 GiB engine, and when the run starts the engine reports Docker Desktop's "8 GB" VM (resized or
    restarted in between): the run is refused before Nextflow starts, naming the floor, instead of running on a raised executor."""
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    apps = interproscan.prepare_interproscan(None)
    assert interproscan.includes_deeptmhmm2(apps)
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: DOCKER_DESKTOP_8GB)
    with pytest.raises(RuntimeError, match=r"^InterProScan was not started: docker reports 7934 MiB") as refused:
        interproscan.run_interproscan_on_proteins(
            [SmipsProtein("TAG_1", "MKSA")],
            run_host["tmp"] / "chunk",
            sample="S1",
            parameters=interproscan.run_parameters(apps, cpus=2),
            limit=TimeLimit.start("bgc_annotate", None),
            input_label="1 protein",
        )
    assert "below the 15360 MiB" in str(refused.value) and "--no-deeptmhmm2" in str(refused.value)
    assert not (run_host["nextflow"].parent / "nextflow_calls.txt").exists()  # Nextflow never started
    # the same engine is not judged for a run without DeepTMHMM2
    pfam = interproscan.prepare_interproscan(None, "Pfam")
    interproscan.run_interproscan_on_proteins(
        [SmipsProtein("TAG_1", "MKSA")],
        run_host["tmp"] / "chunk_pfam",
        sample="S1",
        parameters=interproscan.run_parameters(pfam, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
    )
    assert (run_host["nextflow"].parent / "nextflow_calls.txt").is_file()


def test_a_run_records_that_its_images_ran_emulated_and_what_the_engine_gave(
    run_host: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Apple silicon (card T482 acceptance): an arm64 engine and linux/amd64 images give ``emulated: true`` in the run's
    record, with the engine's memory, the executor's budget (raised only for a run without DeepTMHMM2 on an engine below 8 GiB,
    T760) and the memory the pre-flight required."""
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_architecture", lambda engine: "arm64")
    monkeypatch.setattr("funsuite_bgc_np.interproscan.image_platform", lambda engine, image: "linux/amd64")
    lines: list[str] = []
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    apps = interproscan.prepare_interproscan(None)
    record = interproscan.run_interproscan_on_proteins(
        [SmipsProtein("TAG_1", "MKSA")],
        run_host["tmp"] / "chunk",
        sample="S1",
        parameters=interproscan.run_parameters(apps, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
        progress=lines.append,
    )
    scheduling = record["scheduling"]
    assert scheduling["emulated"] is True and scheduling["engine_architecture"] == "arm64"
    assert set(scheduling["image_platforms"].values()) == {"linux/amd64"}
    assert set(scheduling["emulated_images"]) == set(scheduling["image_platforms"]) == set(interproscan.interproscan_images(apps))
    # an engine above T760's floor: the executor is given the engine's memory, not raised
    assert (scheduling["engine_memory_bytes"], scheduling["executor_memory_mb"]) == (16 * GIB, 16384)
    assert (scheduling["executor_memory_floored"], scheduling["engine_memory_required_mb"]) == (False, 15360)
    saved = interproscan.load_interproscan_run(run_host["tmp"] / "chunk")
    assert saved["scheduling"] == scheduling  # the record on disk says the same
    said = "\n".join(lines)
    assert "container engine docker: 16384 MiB of memory, arm64; member images run EMULATED" in said
    assert "executor_memory_floored" not in said

    # Below the floor only a run without DeepTMHMM2 gets this far: on Docker Desktop's "8 GB" VM its executor is still raised
    # to the 8 GiB the largest task of the members can ask, and the record and the progress say so
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: DOCKER_DESKTOP_8GB)
    pfam = interproscan.prepare_interproscan(None, "Pfam")
    lines.clear()
    small = interproscan.run_interproscan_on_proteins(
        [SmipsProtein("TAG_1", "MKSA")],
        run_host["tmp"] / "chunk_pfam",
        sample="S1",
        parameters=interproscan.run_parameters(pfam, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
        progress=lines.append,
    )["scheduling"]
    assert (small["engine_memory_bytes"], small["executor_memory_mb"]) == (DOCKER_DESKTOP_8GB, 8192)
    assert (small["executor_memory_floored"], small["engine_memory_required_mb"]) == (True, None)
    said = "\n".join(lines)
    assert "container engine docker: 7934 MiB of memory, arm64; member images run EMULATED" in said
    assert "the engine's 7934 MiB are below the 8192 MiB the largest task of the members can ask" in said
    assert "scheduling.executor_memory_floored" in said
    # a native engine says so, and an engine with room raises nothing
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_architecture", lambda engine: "amd64")
    monkeypatch.setattr("funsuite_bgc_np.interproscan.engine_memory_bytes", lambda engine: 32 * GIB)
    native = interproscan.run_interproscan_on_proteins(
        [SmipsProtein("TAG_1", "MKSA")],
        run_host["tmp"] / "native",
        sample="S1",
        parameters=interproscan.run_parameters(apps, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
        progress=lines.append,
    )["scheduling"]
    assert native["emulated"] is False and native["emulated_images"] == [] and native["executor_memory_floored"] is False


def test_a_signalp_mode_the_copy_cannot_run_is_refused_by_the_pre_flight(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``slow-sequential`` on a copy that holds the distilled model only refuses the run (card T482): SignalP-Euk is neither
    left out as "not installed" nor run in ``fast`` while the record and the cache key say otherwise."""
    from funsuite_bgc_np.defaults import TOOL_DEFAULTS

    install = _preflight_install(monkeypatch, tmp_path)
    copy = tmp_path / "signalp6"
    (copy / "signalp-6-package" / "models").mkdir(parents=True)
    monkeypatch.setenv("FUNSUITE_SIGNALP6_DIR", str(copy))
    monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "signalp6_mode", "slow-sequential")
    settings = {"SignalP-Euk": {**SIGNALP["SignalP-Euk"], "dir": str(copy), "mode": "slow-sequential"}}
    monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: settings)
    (install / LICENSED_CONFIG).write_text(licensed_config_text(settings), encoding="utf-8")
    record = json.loads((install / "funsuite_install.json").read_text(encoding="utf-8"))
    (install / "funsuite_install.json").write_text(json.dumps({**record, "licensed": settings}), encoding="utf-8")
    problems = check_interproscan()["interproscan_licensed"]
    assert len(problems) == 1 and "'slow-sequential'" in problems[0] and "ensemble_model_signalp6.pt" in problems[0]
    with pytest.raises(RuntimeError, match="ensemble_model_signalp6.pt"):
        interproscan.prepare_interproscan(None)
    (copy / "signalp-6-package" / "models" / "ensemble_model_signalp6.pt").write_bytes(b"full model")
    assert check_interproscan()["interproscan_licensed"] == []


def _protein_set() -> tuple[list[SimpleNamespace], dict[str, str]]:
    """Three proteins (G1 and G1B carry one sequence) and the MD5s InterProScan names them by."""
    sequences = {"G1": "MKSAVLTGGA", "G1B": "mksavltgga", "G2": "M" + "A" * 20, "G3": "MWWWWW"}
    proteins = [SimpleNamespace(gene_id=gene, sequence=sequence.upper()) for gene, sequence in sequences.items()]
    return proteins, {gene: interproscan.sequence_md5(sequence) for gene, sequence in sequences.items()}


def _prediction(md5: str, length: int, *, stop: int | None = None, topology: bool = True) -> dict:
    """A record of DeepTMHMM2's ``predictions.json`` (``--simplify-io``) whose segments reach residue ``stop`` of ``length``."""
    end = stop if stop is not None else length
    record: dict = {"id": md5, "type": "Globular", "membrane_types": [], "segments": [["inside", 1, end]]}
    if topology:
        record["topology_string"] = "I" * end
    return record


def test_the_md5_is_interproscans_and_a_prediction_is_checked_residue_by_residue() -> None:
    # the id of a protein in DeepTMHMM2's input and output is the upper-case MD5 of its upper-cased sequence (SeqDB.groovy)
    assert interproscan.sequence_md5("mkSA") == interproscan.sequence_md5("MKSA")
    assert interproscan.sequence_md5("A") == "7FC56270E7A70FA81A5935B72EACBE29"
    problem = interproscan.deeptmhmm2_prediction_problem
    assert problem(_prediction("X", 40), 40) is None
    assert problem(_prediction("X", 40, topology=False), 40) is None
    two = {"id": "X", "segments": [["signal", 1, 15], ["TMhelix", 16, 38], ["outside", 39, 40]], "topology_string": "S" * 40}
    assert problem(two, 40) is None
    assert problem(None, 40) == "DeepTMHMM2 wrote no prediction for it"
    assert problem(_prediction("X", 40, stop=20), 40) == "its topology string has 20 residues, the protein 40"
    assert problem(_prediction("X", 40, stop=20, topology=False), 40) == "its segments cover 20 of 40 residues"
    gap = {"id": "X", "segments": [["signal", 1, 15], ["outside", 17, 40]]}
    assert problem(gap, 40) == "its segments leave a gap or overlap at residue 16"
    overlap = {"id": "X", "segments": [["signal", 1, 15], ["outside", 15, 40]]}
    assert problem(overlap, 40) == "its segments leave a gap or overlap at residue 16"
    late = {"id": "X", "segments": [["outside", 2, 40]]}
    assert problem(late, 40) == "its segments leave a gap or overlap at residue 1"
    assert problem({"id": "X", "segments": []}, 40) == "its prediction has no segments"
    assert problem({"id": "X", "segments": [["inside", "a", 40]]}, 40) == "a segment of its prediction is not [name, start, end]"
    assert problem({"id": "X", "segments": [["inside", 1]]}, 40) == "a segment of its prediction is not [name, start, end]"


def test_a_missing_or_truncated_topology_is_named_and_the_longest_protein_is_judged() -> None:
    """The case that matters (comparison row C21): a PKS or NRPS of 8,515 residues. DeepTMHMM2 embeds a sequence over 1,022
    residues in chunks and predicts it whole; the run's check does not rely on that."""
    long_md5, short_md5, gone_md5 = "L" * 32, "S" * 32, "G" * 32
    expected = {long_md5: (8515, ["PKS_1"]), short_md5: (300, ["G1", "G1B"]), gone_md5: (500, ["G9"])}
    whole = {long_md5: _prediction(long_md5, 8515), short_md5: _prediction(short_md5, 300), gone_md5: _prediction(gone_md5, 500)}
    ok = interproscan.check_deeptmhmm2_topologies(expected, whole)
    assert (ok["sequences"], ok["predicted"], ok["full_length"], ok["not_full_length_total"]) == (3, 3, 3, 0)
    assert ok["longest"] == {"md5": long_md5, "length": 8515, "genes": ["PKS_1"], "problem": None, "full_length": True}
    # the longest is cut at 1,022 residues and one protein has no record at all
    broken = {long_md5: _prediction(long_md5, 8515, stop=1022), short_md5: whole[short_md5], "ELSEWHERE": _prediction("E", 9)}
    bad = interproscan.check_deeptmhmm2_topologies(expected, broken)
    assert (bad["predicted"], bad["full_length"], bad["not_full_length_total"], bad["unexpected_predictions"]) == (2, 1, 2, 1)
    assert [(item["length"], item["genes"], item["problem"]) for item in bad["not_full_length"]] == [
        (8515, ["PKS_1"], "its topology string has 1022 residues, the protein 8515"),
        (500, ["G9"], "DeepTMHMM2 wrote no prediction for it"),
    ]
    assert bad["longest"]["full_length"] is False and bad["longest"]["genes"] == ["PKS_1"]
    assert interproscan.check_deeptmhmm2_topologies({}, {})["longest"] is None


def test_the_check_lists_every_failing_protein_when_asked_and_a_run_record_lists_200_at_most() -> None:
    """T501: the record of one run lists at most 200 proteins, the run of the scope asks for all of them (``listed=None``)."""
    expected = {f"{index:032X}": (100 + index, [f"G{index}"]) for index in range(250)}
    gone = interproscan.check_deeptmhmm2_topologies(expected, {})
    assert gone["not_full_length_total"] == 250 and len(gone["not_full_length"]) == 200
    assert gone["not_full_length"][0]["length"] == 349  # longest first
    everything = interproscan.check_deeptmhmm2_topologies(expected, {}, listed=None)
    assert everything["not_full_length_total"] == 250 and len(everything["not_full_length"]) == 250
    assert everything["not_full_length"][:200] == gone["not_full_length"]
    assert len(interproscan.check_deeptmhmm2_topologies(expected, {}, listed=3)["not_full_length"]) == 3


def test_the_raw_predictions_are_read_from_the_work_directory(tmp_path: Path) -> None:
    work = tmp_path / "work"
    for task, content in (
        ("aa/0001", [_prediction("A" * 32, 10), _prediction("B" * 32, 20), {"metadata": {"num_sequences": 2}}]),
        ("bb/0002", [_prediction("C" * 32, 30), _prediction("A" * 32, 10), {"metadata": {"num_sequences": 2}}]),  # a retried id
        ("cc/0003", {"PARSE": "the parsed hits of PARSE_DEEPTMHMM2 are an object"}),
    ):
        (work / task).mkdir(parents=True)
        (work / task / "deeptmhmm2.json").write_text(json.dumps(content), encoding="utf-8")
    (work / "dd" / "0004").mkdir(parents=True)
    (work / "dd" / "0004" / "deeptmhmm2.json").write_text("{not json", encoding="utf-8")
    (work / "ee" / "0005").mkdir(parents=True)
    (work / "ee" / "0005" / "other.json").write_text("[]", encoding="utf-8")
    read = interproscan.read_deeptmhmm2_predictions(work)
    assert sorted(read["predictions"]) == ["A" * 32, "B" * 32, "C" * 32]
    assert (read["files"], read["sequences_reported"], read["duplicates"]) == (2, 4, 1)
    assert read["unreadable"] == ["dd/0004/deeptmhmm2.json"]
    assert interproscan.read_deeptmhmm2_predictions(tmp_path / "none")["predictions"] == {}


def _run_with_topology(
    run_host: dict, monkeypatch: pytest.MonkeyPatch, predictions: list[dict] | None, name: str = "topology"
) -> dict:
    """``run_interproscan_on_proteins`` over the proteins of :func:`_protein_set` with a Nextflow that leaves
    ``predictions`` (or nothing) in DeepTMHMM2's task directory; the record it writes."""
    from funsuite_bgc_np.reporting import TimeLimit

    tmp = run_host["tmp"]
    source = None
    if predictions is not None:
        source = tmp / f"{name}.predictions.json"
        source.write_text(json.dumps(predictions), encoding="utf-8")
    nextflow = _fake_run_nextflow(tmp / f"env-{name}", deeptmhmm2_source=source)
    monkeypatch.setenv("FUNSUITE_SMIPS_ENV", str(nextflow.parent.parent))
    apps = interproscan.prepare_interproscan(None)
    proteins, _ = _protein_set()
    return interproscan.run_interproscan_on_proteins(
        proteins,
        tmp / f"out-{name}",
        sample="S1",
        parameters=interproscan.run_parameters(apps, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="4 proteins",
        progress=lambda message: None,
    )


def test_a_run_keeps_deeptmhmm2s_predictions_and_checks_every_protein_before_the_work_directory_goes(
    run_host: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    proteins, md5 = _protein_set()
    # G1 and G1B carry one sequence: DeepTMHMM2 got it once, under one MD5
    whole = [_prediction(md5["G1"], 10), _prediction(md5["G2"], 21), _prediction(md5["G3"], 6), {"metadata": {"num_sequences": 3}}]
    record = _run_with_topology(run_host, monkeypatch, whole, "whole")
    out = run_host["tmp"] / "out-whole"
    check = record["results"]["deeptmhmm2"]
    assert (check["ran"], check["checked"], check["tasks"], check["sequences_reported"]) == (True, True, 1, 3)
    assert (check["sequences"], check["predicted"], check["full_length"], check["not_full_length_total"]) == (3, 3, 3, 0)
    assert check["longest"]["length"] == 21 and check["longest"]["genes"] == ["G2"] and check["longest"]["full_length"] is True
    assert check["predictions"] == "deeptmhmm2_predictions.json"
    kept = json.loads((out / "deeptmhmm2_predictions.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in kept] == [md5["G1"], md5["G2"], md5["G3"]]  # DeepTMHMM2's records, metadata left out
    assert not (out / "interproscan_work").exists()  # the work directory is gone; the predictions are kept
    assert interproscan.load_interproscan_run(out)["results"]["deeptmhmm2"] == check

    # an id missing from predictions.json and a truncated one: named in the record, with the reason and the genes
    broken = [_prediction(md5["G1"], 10, stop=4), _prediction(md5["G3"], 6), {"metadata": {"num_sequences": 2}}]
    record = _run_with_topology(run_host, monkeypatch, broken, "broken")
    check = record["results"]["deeptmhmm2"]
    assert (check["predicted"], check["full_length"], check["not_full_length_total"]) == (2, 1, 2)
    assert [(item["genes"], item["problem"]) for item in check["not_full_length"]] == [
        (["G2"], "DeepTMHMM2 wrote no prediction for it"),
        (["G1", "G1B"], "its topology string has 4 residues, the protein 10"),
    ]


def test_a_run_whose_tasks_left_no_predictions_is_not_checked_and_says_so(
    run_host: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    check = _run_with_topology(run_host, monkeypatch, None, "none")["results"]["deeptmhmm2"]
    assert check == {
        "ran": True,
        "checked": False,
        "reason": "no readable deeptmhmm2.json list in the Nextflow work directory of the run",
    }
    assert not (run_host["tmp"] / "out-none" / "deeptmhmm2_predictions.json").exists()
    # a run that did not include DeepTMHMM2 has nothing to check
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    record = interproscan.run_interproscan_on_proteins(
        [SmipsProtein("TAG_1", "MKSA")],
        run_host["tmp"] / "pfam",
        sample="S1",
        parameters=interproscan.run_parameters(["Pfam"], cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
    )
    assert record["results"]["deeptmhmm2"] == {"ran": False, "checked": False, "reason": "DeepTMHMM2 was not part of this run"}
    assert record["scheduling"]["engine_memory_required_mb"] is None  # the pre-flight asked nothing of the engine for Pfam
