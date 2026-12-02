"""Locked environments: the pins beside the specs of ``workflow/envs/``, how ``funsuite setup`` uses them and the script that exports them.

A pin is ``<spec stem>.<platform>.pin.txt``, the ``conda list --explicit --md5`` of an environment that passed ``funsuite setup --check-only`` (Snakemake 9.27 looks
for exactly that name beside the spec, ``snakemake/deployment/conda.py``). An explicit list carries conda packages only and Snakemake builds an environment from the pin
alone, so no spec has a ``pip:`` section: the PyPI packages and the funsuite package are installed, pinned and hash-checked, by ``<spec stem>.post-deploy.sh``
(``tests/test_pip_pins.py``). Every spec is pinned on some platform or is listed here with the reason it is not. Nothing here needs conda, a network or an
installed environment: the setup paths run on specs written in ``tmp_path`` with the subprocess boundary patched, and the exporter runs against a stand-in ``conda``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from packaging.version import InvalidVersion, Version

from funsuite_bgc_np import setup_envs
from funsuite_bgc_np.setup_envs import REPO_ROOT, TOOL_ENV_SPECS, CondaEnvSpec, for_host

ENVS = REPO_ROOT / "workflow" / "envs"
SCRIPT = REPO_ROOT / "scripts" / "linux_host" / "export_env_pins.sh"
PLATFORMS = ("linux-64", "linux-aarch64", "osx-64", "osx-arm64")
PIN_NAME = re.compile(r"^(?P<stem>[a-z0-9_]+)\.(?P<platform>linux-64|linux-aarch64|osx-64|osx-arm64)\.pin\.txt$")
#: A package of a channel (``conda.anaconda.org/<channel>``) or of Anaconda's ``defaults`` channel (``repo.anaconda.com/pkgs/<main|r>``, where a spec lists ``defaults``).
PACKAGE_LINE = re.compile(
    r"^https://(?:conda\.anaconda\.org/(?P<channel>[\w.-]+)|repo\.anaconda\.com/pkgs/(?P<anaconda>[\w.-]+))/(?P<subdir>[\w-]+)/(?P<file>[^/#]+)#(?P<md5>[0-9a-f]{32})$"
)


def has_pip_section(spec: Path) -> bool:
    data = yaml.safe_load(spec.read_text(encoding="utf-8"))
    return any(isinstance(item, dict) and "pip" in item for item in data.get("dependencies", []))


def package_of(filename: str) -> tuple[str, str]:
    """``(name, version)`` of a conda package file (``name-version-build.conda`` or ``.tar.bz2``)."""
    base = re.sub(r"\.(conda|tar\.bz2)$", "", filename)
    name, version, _build = base.rsplit("-", 2)
    return name, version


def constraint_problems(constraint: str, packages: dict[str, str]) -> list[str]:
    """What is wrong with the pin ``packages`` (name -> version) for one conda dependency string of a spec, or ``[]``: the package is in the pin and
    an ``=`` / ``==`` version (``=3.12.15``, ``=2.2.*``, ``==2.2.8``) or a ``>=`` / ``<`` ... bound is met. A constraint this reader cannot parse is not judged."""
    text = constraint.split("::", 1)[-1].strip()
    match = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", text)
    if not match:
        return []
    name, rest = match.group(1).lower(), match.group(2).strip()
    if name not in packages:
        return [f"{name} is in the spec and not in the pin"]
    if not rest:
        return []
    version = packages[name]
    for clause in (c.strip() for c in rest.split(",") if c.strip()):
        if clause.startswith("=="):
            wanted = clause[2:].split("=")[0]
            if version != wanted:
                return [f"{name}{clause} but the pin has {version}"]
        elif clause.startswith("="):
            wanted = clause[1:].split("=")[0]  # `=3.12.15=build` keeps the version part; `=2.2.*` is a prefix
            if wanted.endswith("*"):
                if not version.startswith(wanted.rstrip("*").rstrip(".")):
                    return [f"{name}{clause} but the pin has {version}"]
            elif version != wanted and not version.startswith(wanted + "."):
                return [f"{name}{clause} but the pin has {version}"]
        else:
            bound = re.match(r"^(>=|<=|>|<|!=)\s*([0-9][^\s*]*)$", clause)
            if not bound:
                continue
            try:
                have, want = Version(version), Version(bound.group(2))
            except InvalidVersion:
                continue
            ok = {">=": have >= want, "<=": have <= want, ">": have > want, "<": have < want, "!=": have != want}[bound.group(1)]
            if not ok:
                return [f"{name}{clause} but the pin has {version}"]
    return []


def pin_problems(pin: Path, spec: Path) -> list[str]:
    """Everything the checks of this module find wrong with ``pin`` as the explicit list of ``spec`` (``[]``: nothing)."""
    problems: list[str] = []
    named = PIN_NAME.match(pin.name)
    if named is None:
        return [f"{pin.name} is not <spec stem>.<platform>.pin.txt (platforms {', '.join(PLATFORMS)})"]
    if spec.stem != named.group("stem") or not spec.is_file():
        return [f"{pin.name} has no spec {named.group('stem')}.yaml beside it"]
    platform = named.group("platform")
    if has_pip_section(spec):
        problems.append(f"{spec.name} has a pip: section: an explicit list cannot carry it, and Snakemake would install none of its PyPI packages (or -e ../..)")
    lines = [line.strip() for line in pin.read_text(encoding="utf-8").splitlines() if line.strip()]
    body = [line for line in lines if not line.startswith("#")]
    if not body or body[0] != "@EXPLICIT":
        return [*problems, f"{pin.name}: the first line that is not a comment must be @EXPLICIT"]
    declared = [line for line in lines if line.startswith("# platform:")]
    if declared and declared[0].split(":", 1)[1].strip() != platform:
        problems.append(f"{pin.name}: its header says {declared[0]}, its name says {platform}")
    packages: dict[str, str] = {}
    for line in body[1:]:
        match = PACKAGE_LINE.match(line)
        if match is None:
            problems.append(f"{pin.name}: {line!r} is not an https://<channel>/<subdir>/<file>#<md5> line")
            continue
        if match.group("subdir") not in (platform, "noarch"):
            problems.append(f"{pin.name}: {match.group('file')} is built for {match.group('subdir')}, not {platform}")
        name, version = package_of(match.group("file"))
        if name in packages:
            problems.append(f"{pin.name}: {name} is listed twice")
        packages[name] = version
    if not packages:
        problems.append(f"{pin.name} lists no package")
    data = yaml.safe_load(spec.read_text(encoding="utf-8"))
    for dependency in data.get("dependencies", []):
        if isinstance(dependency, str):
            problems.extend(f"{pin.name}: {problem}" for problem in constraint_problems(dependency, packages))
    return problems


REAL_PINS = sorted(ENVS.glob("*.pin.txt"))

#: A spec of ``workflow/envs/`` a Snakemake rule builds its environment from: ``conda: "../envs/<spec>.yaml"`` or ``conda: rule_env_file("../envs/<spec>.yaml")``.
RULE_CONDA = re.compile(r'^\s+conda:\s*\n\s+(?:rule_env_file\()?"[^"]*envs/([a-z0-9_]+)\.yaml"', re.MULTILINE)
#: Specs a host may build an environment from by hand but that no rule and no setup step builds.
NEVER_BUILT = {"classyfire.yaml"}
LINUX_HOST = "built on Linux hosts only: its pin is exported on the Linux host (docs/linux_host.md section 4.11)"
#: The specs with no pin on any platform, and why. A spec that is not listed has a pin. A spec only a Linux host builds may get its pin (exported on that host) and stay
#: listed; any other listed spec that gets a pin must leave the list.
NOT_PINNED = {
    "classyfire": "no rule and no setup step builds it, so no environment of it exists on any host to read a pin from",
    "cassis_linux": f"the Linux twin of cassis, {LINUX_HOST}",
    "icsbgc_linux": f"the Linux twin of icsbgc, {LINUX_HOST}",
    "helixer_linux": f"the Linux spec of helixer, {LINUX_HOST}",
    "hitec": f"the Linux spec of hitec_macos, {LINUX_HOST}",
    "starfish_toolkit": f"the Linux spec of starfish_toolkit_macos, {LINUX_HOST}",
    "interproscan_native": f"a native InterProScan install, {LINUX_HOST}",
    "interproscan_signalp": f"a native InterProScan install, {LINUX_HOST}",
    "interproscan_deeptmhmm2": f"a native InterProScan install, {LINUX_HOST}",
}


def rule_specs(system: str) -> set[str]:
    """The spec files the rules of ``workflow/rules/`` build their environments from on ``system`` (the Linux twins on Linux)."""
    used: set[str] = set()
    for smk in (REPO_ROOT / "workflow" / "rules").glob("*.smk"):
        used.update(f"{stem}.yaml" for stem in RULE_CONDA.findall(smk.read_text(encoding="utf-8")))
    return {setup_envs.rule_env_file(name, system) for name in used}


# --------------------------------------------------------------------------------------------------------------------
# The pins in the repository

class TestThePinsOfTheRepository:
    def test_there_are_pins_for_this_mac(self) -> None:
        # the Mac's pins of T450 (the Linux ones are made on the Linux host by scripts/linux_host/export_env_pins.sh and added later)
        platforms = {PIN_NAME.match(p.name).group("platform") for p in REAL_PINS}
        assert {"osx-arm64", "osx-64"} <= platforms

    @pytest.mark.parametrize("pin", REAL_PINS, ids=[p.name for p in REAL_PINS])
    def test_a_pin_is_the_explicit_list_of_its_spec(self, pin: Path) -> None:
        stem = PIN_NAME.match(pin.name).group("stem")
        assert pin_problems(pin, ENVS / f"{stem}.yaml") == []

    def test_no_spec_has_a_pip_section(self) -> None:
        """The pip step is the post-deploy script's: an explicit package list cannot carry it, and Snakemake builds from the pin alone."""
        assert [spec.name for spec in sorted(ENVS.glob("*.yaml")) if has_pip_section(spec)] == []

    def test_every_spec_is_pinned_or_listed_with_the_reason_it_is_not(self) -> None:
        stems = {spec.stem for spec in ENVS.glob("*.yaml")}
        pinned = {PIN_NAME.match(pin.name).group("stem") for pin in REAL_PINS}
        assert pinned <= stems
        linux_only = {stem for stem, reason in NOT_PINNED.items() if LINUX_HOST in reason}
        assert stems - pinned <= set(NOT_PINNED), f"unpinned and not listed: {sorted(stems - pinned - set(NOT_PINNED))}"
        assert set(NOT_PINNED) <= stems and (set(NOT_PINNED) & pinned) <= linux_only, f"listed and pinned (remove them from NOT_PINNED): {sorted((set(NOT_PINNED) & pinned) - linux_only)}"
        assert all(len(reason) > 20 for reason in NOT_PINNED.values())

    @pytest.mark.parametrize(("system", "platforms"), [("darwin", {"osx-arm64", "osx-64"}), ("linux", {"linux-64"})])
    def test_every_rule_environment_is_pinned_on_a_platform_that_has_pins(self, system: str, platforms: set[str]) -> None:
        """Snakemake builds each rule environment from the pin of its platform; one with no pin there is solved from its yaml, unlocked. So where the repository
        has pins for a platform (macOS: the Mac's; Linux: none until the Linux host exports them, docs/linux_host.md section 4.11) every rule environment has one,
        and a Linux export that leaves one out fails here."""
        pinned = {(PIN_NAME.match(pin.name).group("stem"), PIN_NAME.match(pin.name).group("platform")) for pin in REAL_PINS}
        if not any(platform in platforms for _, platform in pinned):
            assert system == "linux", "the Mac's pins are in the repository"
            return
        missing = [spec for spec in sorted(rule_specs(system)) if not any((Path(spec).stem, platform) in pinned for platform in platforms)]
        assert missing == [], f"built by a rule on {system} and not pinned there: {missing}"

    def test_the_stems_of_the_pins_are_the_specs_a_host_builds_named_environments_from(self) -> None:
        """A pin is read for ``for_host(spec).file`` (the macOS twin on macOS): ``hitec_macos.osx-arm64.pin.txt`` and never ``hitec.osx-arm64.pin.txt``; and for the spec
        a rule builds (a rule environment no named environment shares, ``starfish``, and the Linux twins of ``cassis`` and ``icsbgc``)."""
        for system, platforms in (("darwin", {"osx-arm64", "osx-64"}), ("linux", {"linux-64", "linux-aarch64"})):
            used = {Path(for_host(spec, system).file).stem for spec in TOOL_ENV_SPECS} | {Path(spec).stem for spec in rule_specs(system)}
            for pin in REAL_PINS:
                named = PIN_NAME.match(pin.name)
                if named.group("platform") in platforms:
                    assert named.group("stem") in used, f"{pin.name} is not a spec a {system} host builds an environment from"

    @pytest.mark.parametrize(
        ("mutation", "expected"),
        [
            (lambda t: t.replace("@EXPLICIT", "# lost"), "@EXPLICIT"),
            (lambda t: t.replace("osx-arm64/", "linux-64/", 1), "built for linux-64"),
            (lambda t: re.sub(r"#[0-9a-f]{32}", "#xyz", t, count=1), "is not an https"),
            (lambda t: t + t.splitlines()[-1] + "\n", "listed twice"),
            (lambda t: re.sub(r"^# platform: .*$", "# platform: linux-64", t, flags=re.M), "its header says"),
        ],
        ids=["no @EXPLICIT", "a package of another platform", "a bad md5", "a package twice", "a header that disagrees"],
    )
    def test_the_checks_find_a_damaged_pin(self, tmp_path: Path, mutation, expected: str) -> None:
        spec = tmp_path / "mmseqs2.yaml"
        spec.write_text((ENVS / "mmseqs2.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        pin = tmp_path / "mmseqs2.osx-arm64.pin.txt"
        pin.write_text(mutation((ENVS / "mmseqs2.osx-arm64.pin.txt").read_text(encoding="utf-8")), encoding="utf-8")
        assert any(expected in problem for problem in pin_problems(pin, spec))

    def test_a_pin_beside_a_spec_with_a_pip_section_is_found(self, tmp_path: Path) -> None:
        spec = tmp_path / "mmseqs2.yaml"
        spec.write_text((ENVS / "mmseqs2.yaml").read_text(encoding="utf-8") + "  - pip:\n      - six==1.17.0\n", encoding="utf-8")
        pin = tmp_path / "mmseqs2.osx-arm64.pin.txt"
        pin.write_text((ENVS / "mmseqs2.osx-arm64.pin.txt").read_text(encoding="utf-8"), encoding="utf-8")
        assert any("pip: section" in problem for problem in pin_problems(pin, spec))
        assert has_pip_section(spec) and not has_pip_section(ENVS / "mmseqs2.yaml")

    def test_a_pin_that_does_not_satisfy_its_spec_is_found(self, tmp_path: Path) -> None:
        spec = tmp_path / "mmseqs2.yaml"
        spec.write_text("name: x\ndependencies:\n  - mmseqs2=17.1\n  - zlib\n  - notinthepin==1.0\n", encoding="utf-8")
        pin = tmp_path / "mmseqs2.osx-arm64.pin.txt"
        pin.write_text((ENVS / "mmseqs2.osx-arm64.pin.txt").read_text(encoding="utf-8"), encoding="utf-8")
        problems = pin_problems(pin, spec)
        assert any("mmseqs2=17.1 but the pin has 18.8cc5c" in p for p in problems) and any("notinthepin is in the spec and not in the pin" in p for p in problems)

    def test_snakemake_looks_for_exactly_this_file_name(self) -> None:
        """If Snakemake changed its convention the pins would silently stop being read."""
        source = Path(importlib.util.find_spec("snakemake").origin).parent / "deployment" / "conda.py"
        text = source.read_text(encoding="utf-8")
        assert 'f".{self.conda.platform}.pin.txt"' in text and 'create_env(pin_file, filetype="pin.txt")' in text
        assert setup_envs.PIN_SUFFIX == "pin.txt"


# --------------------------------------------------------------------------------------------------------------------
# How funsuite setup finds and uses a pin

def tmp_spec(tmp_path: Path, stem: str = "tool", *, deps: str = "  - mmseqs2=18.8cc5c\n", rosetta: bool = False, script: bool = False) -> CondaEnvSpec:
    (tmp_path / f"{stem}.yaml").write_text(f"name: funsuite-{stem}\nchannels:\n  - conda-forge\ndependencies:\n{deps}", encoding="utf-8")
    if script:
        (tmp_path / f"{stem}.post-deploy.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")
    return CondaEnvSpec(stem, str(tmp_path / f"{stem}.yaml"), f"funsuite-{stem}", variable=None, rosetta=rosetta)


def write_pin(spec: CondaEnvSpec, platform: str, packages: tuple[str, ...] = ("a-1-0.conda", "b-2-0.conda")) -> Path:
    pin = spec.path.with_name(f"{spec.path.stem}.{platform}.pin.txt")
    lines = [f"https://conda.anaconda.org/conda-forge/{platform}/{name}#{hashlib.md5(name.encode(), usedforsecurity=False).hexdigest()}" for name in packages]
    pin.write_text(f"# platform: {platform}\n@EXPLICIT\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return pin


def meta(prefix: Path, packages: tuple[str, ...] = ("a-1-0.conda", "b-2-0.conda"), platform: str = "osx-arm64") -> None:
    """The ``conda-meta`` records of an environment with these packages (and a pip-installed one that has none)."""
    folder = prefix / "conda-meta"
    folder.mkdir(parents=True, exist_ok=True)
    for package in packages:
        record = {"name": package.split("-")[0], "url": f"https://conda.anaconda.org/conda-forge/{platform}/{package}", "md5": hashlib.md5(package.encode(), usedforsecurity=False).hexdigest()}
        (folder / f"{package}.json").write_text(json.dumps(record), encoding="utf-8")


class TestFindingAPin:
    @pytest.mark.parametrize(
        ("system", "machine", "apple_silicon", "expected"),
        [
            ("darwin", "arm64", True, "osx-arm64"),
            ("darwin", "x86_64", True, "osx-arm64"),  # an x86-64 interpreter under Rosetta 2 on an Apple silicon Mac: conda's platform is the Mac's
            ("darwin", "x86_64", False, "osx-64"),
            ("linux", "x86_64", False, "linux-64"),
            ("linux", "aarch64", False, "linux-aarch64"),
        ],
    )
    def test_the_native_platform_is_the_one_conda_reports(self, monkeypatch, system, machine, apple_silicon, expected) -> None:
        monkeypatch.delenv("CONDA_SUBDIR", raising=False)
        with patch.object(setup_envs, "apple_silicon", return_value=apple_silicon):
            assert setup_envs.native_subdir(system, machine) == expected

    def test_conda_subdir_wins_as_it_does_for_conda(self, monkeypatch) -> None:
        monkeypatch.setenv("CONDA_SUBDIR", "osx-64")
        assert setup_envs.native_subdir("darwin", "arm64") == "osx-64"

    def test_the_pin_is_the_file_of_the_spec_stem_and_the_platform_it_is_built_for(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path)
        assert setup_envs.pin_file(spec) is None
        with patch.object(setup_envs, "native_subdir", return_value="linux-64"), patch.object(setup_envs, "build_platform", return_value=None):
            pin = write_pin(spec, "linux-64")
            assert setup_envs.pin_file(spec) == pin == tmp_path / "tool.linux-64.pin.txt"
            write_pin(tmp_spec(tmp_path, "other"), "osx-64")
            assert setup_envs.pin_file(spec) == pin
        with patch.object(setup_envs, "native_subdir", return_value="osx-arm64"), patch.object(setup_envs, "build_platform", return_value=None):
            assert setup_envs.pin_file(spec) is None  # a pin of another platform is not used

    def test_a_rosetta_environment_takes_the_osx_64_pin_on_apple_silicon(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path, "meme", rosetta=True)
        osx64, arm = write_pin(spec, "osx-64"), write_pin(spec, "osx-arm64")
        with patch.object(setup_envs, "apple_silicon", return_value=True), patch.object(setup_envs, "native_subdir", return_value="osx-arm64"):
            assert setup_envs.pin_file(spec) == osx64
        with patch.object(setup_envs, "apple_silicon", return_value=False), patch.object(setup_envs, "native_subdir", return_value="osx-64"):
            assert setup_envs.pin_file(spec) == osx64
        with patch.object(setup_envs, "apple_silicon", return_value=False), patch.object(setup_envs, "native_subdir", return_value="osx-arm64"):
            assert setup_envs.pin_file(spec) == arm

    def test_the_macos_twin_has_its_own_pin(self) -> None:
        mac = for_host(next(s for s in TOOL_ENV_SPECS if s.key == "hitec"), "darwin")
        linux = for_host(next(s for s in TOOL_ENV_SPECS if s.key == "hitec"), "linux")
        assert Path(mac.file).stem == "hitec_macos" and Path(linux.file).stem == "hitec"

    def test_pin_packages_and_installed_packages_read_the_same_lines(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path)
        pin = write_pin(spec, "osx-arm64")
        meta(tmp_path / "env")
        assert setup_envs.pin_packages(pin) == setup_envs.installed_packages(tmp_path / "env") and len(setup_envs.pin_packages(pin)) == 2
        (tmp_path / "env" / "conda-meta" / "broken.json").write_text("{", encoding="utf-8")
        (tmp_path / "env" / "conda-meta" / "local.json").write_text(json.dumps({"name": "l", "url": "", "md5": ""}), encoding="utf-8")
        assert setup_envs.installed_packages(tmp_path / "env") == setup_envs.pin_packages(pin)  # unreadable or url-less records are not packages

    def test_the_real_mac_pins_match_conda_meta_lines_in_form(self) -> None:
        """A line of a real pin has the shape ``installed_packages`` builds from conda-meta (url, ``#``, md5)."""
        for line in setup_envs.pin_packages(ENVS / "mmseqs2.osx-arm64.pin.txt"):
            assert PACKAGE_LINE.match(line)


class TestTheFingerprint:
    def test_a_spec_with_no_pin_has_the_fingerprint_it_always_had(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path, script=True)
        with patch.object(setup_envs, "native_subdir", return_value="osx-arm64"), patch.object(setup_envs, "build_platform", return_value=None):
            bare = setup_envs.spec_fingerprint(spec)
            assert bare == setup_envs.spec_fingerprint(spec, with_pin=False)
            pin = write_pin(spec, "osx-arm64")
            pinned = setup_envs.spec_fingerprint(spec)
            assert pinned != bare and setup_envs.spec_fingerprint(spec, with_pin=False) == bare
            # the pin counts byte for byte, as in Snakemake's environment hash (a comment line renames it too)
            pin.write_text(pin.read_text(encoding="utf-8") + "# note\n", encoding="utf-8")
            assert setup_envs.spec_fingerprint(spec) not in (bare, pinned)

    def test_a_pin_of_another_platform_does_not_change_it(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path)
        with patch.object(setup_envs, "native_subdir", return_value="osx-arm64"), patch.object(setup_envs, "build_platform", return_value=None):
            bare = setup_envs.spec_fingerprint(spec)
            write_pin(spec, "linux-64")
            assert setup_envs.spec_fingerprint(spec) == bare


class TestCreatingFromAPin:
    def ensure(self, spec: CondaEnvSpec, prefix: Path, *, existing: bool, run) -> None:
        with (
            patch.object(setup_envs, "native_subdir", return_value="osx-arm64"),
            patch.object(setup_envs, "build_platform", return_value=None),
            patch.object(setup_envs, "find_env_prefix", side_effect=[prefix, prefix] if existing else [None, prefix]),
            patch.object(setup_envs, "env_creator", return_value="mamba"),
            patch.object(setup_envs, "conda_executable", return_value="conda"),
            patch.object(setup_envs, "run_logged", side_effect=run),
            patch.object(setup_envs, "run_installation") as removal,
        ):
            self.removed = removal
            setup_envs.ensure_tool_env(spec)

    def test_a_new_environment_is_created_from_the_pin_with_conda_create_file(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path, script=True)
        pin = write_pin(spec, "osx-arm64")
        prefix = tmp_path / "env"
        meta(prefix)
        calls: list[list[str]] = []
        self.ensure(spec, prefix, existing=False, run=lambda cmd, **kw: calls.append(cmd))
        create, post_deploy = calls
        assert create == ["conda", "create", "--yes", "--name", "funsuite-tool", "--file", str(pin)]  # Snakemake's `conda create --file <pin>`, no solver
        assert "tool.post-deploy.sh" in post_deploy[-1]  # the post-deploy script follows, unchanged
        self.removed.assert_not_called()

    def test_the_fingerprint_recorded_after_a_pinned_creation_includes_the_pin(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path)
        write_pin(spec, "osx-arm64")
        prefix = tmp_path / "env"
        meta(prefix)
        with patch.object(setup_envs, "native_subdir", return_value="osx-arm64"), patch.object(setup_envs, "build_platform", return_value=None):
            self.ensure(spec, prefix, existing=False, run=lambda cmd, **kw: None)
            recorded = setup_envs.fingerprint_file(prefix).read_text().split()[0]
            assert recorded == setup_envs.spec_fingerprint(spec) and recorded != setup_envs.spec_fingerprint(spec, with_pin=False)

    def test_a_spec_with_no_pin_is_created_with_env_create_as_before(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path)
        prefix = tmp_path / "env"
        meta(prefix)
        calls: list[list[str]] = []
        self.ensure(spec, prefix, existing=False, run=lambda cmd, **kw: calls.append(cmd))
        assert calls == [["mamba", "env", "create", "--yes", "--name", "funsuite-tool", "--file", str(spec.path)]]

    def test_a_pin_that_cannot_be_installed_stops_setup_and_never_solves_the_spec(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path)
        write_pin(spec, "osx-arm64")
        prefix = tmp_path / "env"
        meta(prefix)
        calls: list[list[str]] = []

        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[:2] == ["conda", "create"]:
                raise RuntimeError("'conda create --yes ...' exited with 1:\nPackagesNotFoundError: a-1-0.conda")

        with pytest.raises(RuntimeError) as raised:
            self.ensure(spec, prefix, existing=False, run=run)
        assert [c[:3] for c in calls] == [["conda", "create", "--yes"]]  # no `env create` from the yaml
        self.removed.assert_called_once()  # the partly installed environment is removed
        assert self.removed.call_args.args[0][:3] == ["conda", "env", "remove"]
        message = str(raised.value)
        assert "could not be created from its pin" in message and "tool.osx-arm64.pin.txt" in message
        assert "PackagesNotFoundError" in message and "does not solve it from" in message and "new pin" in message

    def test_a_rosetta_environment_is_created_from_its_osx_64_pin_under_conda_subdir(self, tmp_path: Path) -> None:
        spec = tmp_spec(tmp_path, "meme", rosetta=True)
        pin = write_pin(spec, "osx-64")
        prefix = tmp_path / "env"
        meta(prefix, platform="osx-64")
        seen: list[tuple[list[str], dict | None]] = []
        with (
            patch.object(setup_envs, "build_platform", return_value="osx-64"),
            patch.object(setup_envs, "rosetta_problem", return_value=None),
            patch.object(setup_envs, "find_env_prefix", side_effect=[None, prefix]),
            patch.object(setup_envs, "env_creator", return_value="mamba"),
            patch.object(setup_envs, "conda_executable", return_value="conda"),
            patch.object(setup_envs, "run_logged", side_effect=lambda cmd, **kw: seen.append((cmd, kw.get("env")))),
        ):
            setup_envs.ensure_tool_env(spec)
        ((create, env),) = seen
        assert create == ["conda", "create", "--yes", "--name", "funsuite-meme", "--file", str(pin)] and env["CONDA_SUBDIR"] == "osx-64"
        assert (prefix / ".condarc").read_text() == "subdir: osx-64\n"


class TestAnEnvironmentThatAlreadyIsThePin:
    """The first ``funsuite setup`` after the pins arrive must not rebuild an environment that already holds exactly the pinned packages (T450)."""

    def setup_env(self, tmp_path: Path, *, extra: str | None = None, fingerprint: str = "unpinned") -> tuple[CondaEnvSpec, Path]:
        spec = tmp_spec(tmp_path, script=True)
        write_pin(spec, "osx-arm64")
        prefix = tmp_path / "env"
        meta(prefix, ("a-1-0.conda", "b-2-0.conda") + ((extra,) if extra else ()))
        with patch.object(setup_envs, "native_subdir", return_value="osx-arm64"), patch.object(setup_envs, "build_platform", return_value=None):
            recorded = {"unpinned": setup_envs.spec_fingerprint(spec, with_pin=False), "pinned": setup_envs.spec_fingerprint(spec), "old": "0" * 64}[fingerprint]
        setup_envs.fingerprint_file(prefix).parent.mkdir(parents=True, exist_ok=True)
        setup_envs.fingerprint_file(prefix).write_text(f"{recorded}  tool.yaml\n", encoding="utf-8")
        return spec, prefix

    def reason(self, spec: CondaEnvSpec, prefix: Path) -> str | None:
        with patch.object(setup_envs, "native_subdir", return_value="osx-arm64"), patch.object(setup_envs, "build_platform", return_value=None):
            return setup_envs._rebuild_reason(spec, prefix, None)

    def test_built_before_its_pin_and_holding_the_pinned_packages_it_is_kept(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path)
        assert self.reason(spec, prefix) is None

    def test_after_it_was_kept_the_new_fingerprint_is_recorded_and_nothing_is_rebuilt(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path)
        calls: list[list[str]] = []
        with (
            patch.object(setup_envs, "native_subdir", return_value="osx-arm64"),
            patch.object(setup_envs, "build_platform", return_value=None),
            patch.object(setup_envs, "find_env_prefix", return_value=prefix),
            patch.object(setup_envs, "conda_executable", return_value="conda"),
            patch.object(setup_envs, "run_logged", side_effect=lambda cmd, **kw: calls.append(cmd)),
            patch.object(setup_envs, "run_installation") as removal,
        ):
            setup_envs.ensure_tool_env(spec)
            removal.assert_not_called()
            assert len(calls) == 1 and "tool.post-deploy.sh" in calls[0][-1]  # only its post-deploy script runs again
            assert setup_envs.fingerprint_file(prefix).read_text().split()[0] == setup_envs.spec_fingerprint(spec)
            assert self.reason(spec, prefix) is None  # and from now on it is simply the pinned environment

    def test_an_environment_with_another_package_than_the_pin_is_rebuilt(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path, extra="c-3-0.conda")
        assert "earlier version" in (self.reason(spec, prefix) or "")

    def test_an_environment_missing_a_pinned_package_is_rebuilt(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path)
        (prefix / "conda-meta" / "b-2-0.conda.json").unlink()
        assert "earlier version" in (self.reason(spec, prefix) or "")

    def test_an_environment_built_from_another_version_of_the_spec_is_rebuilt_even_if_its_packages_are_the_pin(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path, fingerprint="old")
        assert "earlier version" in (self.reason(spec, prefix) or "")

    def test_an_environment_whose_recorded_fingerprint_already_includes_the_pin_is_kept(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path, fingerprint="pinned")
        assert self.reason(spec, prefix) is None

    def test_the_pin_changing_later_rebuilds_an_environment_that_no_longer_matches_it(self, tmp_path: Path) -> None:
        spec, prefix = self.setup_env(tmp_path, fingerprint="pinned")
        write_pin(spec, "osx-arm64", ("a-1-0.conda", "b-3-0.conda"))  # a new pin: the recorded fingerprint is of the old one
        assert "earlier version" in (self.reason(spec, prefix) or "")


# --------------------------------------------------------------------------------------------------------------------
# scripts/linux_host/export_env_pins.sh

STAND_IN_CONDA = """#!/usr/bin/env bash
# a stand-in conda: answers `--version`, `list -n NAME --explicit --md5` from $STANDIN_ENVS/NAME.txt and `list -p PREFIX --explicit --md5` from
# $STANDIN_ENVS/prefix-<last directory of PREFIX>.txt, logs every call, refuses anything else
echo "$*" >> "$STANDIN_LOG"
case "$1" in
    --version) echo "conda 99.0.0" ;;
    list)
        { [ "$2" = "-n" ] || [ "$2" = "-p" ]; } && [ "$4" = "--explicit" ] && [ "$5" = "--md5" ] || { echo "unexpected: $*" >&2; exit 99; }
        file="$STANDIN_ENVS/$3.txt"
        [ "$2" = "-p" ] && file="$STANDIN_ENVS/prefix-$(basename "$3").txt"
        [ -f "$file" ] || { echo "EnvironmentLocationNotFound: $3" >&2; exit 1; }
        cat "$file" ;;
    *) echo "unexpected: $*" >&2; exit 99 ;;
esac
"""


def explicit(platform: str, *extra_noarch: str, header_platform: str | None = None) -> str:
    lines = [f"https://conda.anaconda.org/conda-forge/{platform}/tool-1.0-h0_0.conda#{'a' * 32}", *(f"https://conda.anaconda.org/conda-forge/noarch/{n}#{'b' * 32}" for n in extra_noarch)]
    return f"# This file may be used to create an environment using:\n# $ conda create --name <env> --file <this file>\n# platform: {header_platform or platform}\n@EXPLICIT\n" + "\n".join(lines) + "\n"


@pytest.fixture
def exporter(tmp_path: Path):
    """``run(*args)``: the script with a stand-in conda, the stand-in's environments in ``tmp_path/envs``, its call log, and the output directory."""
    envs, log = tmp_path / "envs", tmp_path / "conda.log"
    envs.mkdir()
    conda = tmp_path / "conda"
    conda.write_text(STAND_IN_CONDA, encoding="utf-8")
    conda.chmod(0o755)

    class Runner:
        out = tmp_path / "pins-out"
        environments = envs
        calls = log

        def run(self, *args: str, specs: Path = ENVS, env: dict | None = None) -> subprocess.CompletedProcess:
            return subprocess.run(
                ["bash", str(SCRIPT), "--specs", str(specs), "--out", str(self.out), "--snakemake-conda", str(tmp_path / "no-snakemake"), *args],
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
                env={"PATH": "/usr/bin:/bin", "CONDA_EXE": str(conda), "STANDIN_ENVS": str(envs), "STANDIN_LOG": str(log), "TMPDIR": str(tmp_path), **(env or {})},
            )

        def manifest(self) -> list[dict[str, str]]:
            rows = [line for line in (self.out / "manifest.tsv").read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
            header = rows[0].split("\t")
            return [dict(zip(header, row.split("\t"), strict=True)) for row in rows[1:]]

    return Runner()


def write_specs(directory: Path, specs: dict[str, str]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name, body in specs.items():
        (directory / name).write_text(body, encoding="utf-8")
    return directory


PIP_FREE = "name: funsuite-{n}\nchannels:\n  - conda-forge\ndependencies:\n  - python\n  - pip\n"
WITH_PIP = PIP_FREE + "  - pip:\n      - \"-e ../..\"\n"


class TestTheExporter:
    def test_it_exports_a_found_environment_as_conda_wrote_it_and_says_why_it_skips_the_others(self, tmp_path: Path, exporter) -> None:
        specs = write_specs(
            tmp_path / "specs",
            {
                "alpha.yaml": PIP_FREE.format(n="alpha"),
                "beta.yaml": WITH_PIP.format(n="beta"),
                "gamma.yaml": PIP_FREE.format(n="gamma"),
                "helixer.yaml": PIP_FREE.format(n="helixer"),
                "helixer_linux.yaml": PIP_FREE.format(n="helixer"),
                "noarch.yaml": PIP_FREE.format(n="noarch"),
                "mixed.yaml": PIP_FREE.format(n="mixed"),
            },
        )
        (exporter.environments / "funsuite-alpha.txt").write_text(explicit("linux-64", "tzdata-1-0.conda"), encoding="utf-8")
        (exporter.environments / "funsuite-beta.txt").write_text(explicit("linux-64"), encoding="utf-8")
        (exporter.environments / "funsuite-helixer.txt").write_text(explicit("linux-64"), encoding="utf-8")
        (exporter.environments / "funsuite-noarch.txt").write_text("# platform: linux-64\n@EXPLICIT\nhttps://conda.anaconda.org/conda-forge/noarch/only-1-0.conda#" + "c" * 32 + "\n", encoding="utf-8")
        (exporter.environments / "funsuite-mixed.txt").write_text(explicit("linux-64") + explicit("osx-64").split("@EXPLICIT\n")[1], encoding="utf-8")
        result = exporter.run("--system", "linux", specs=specs)
        assert result.returncode == 0, result.stderr
        rows = {row["spec"]: row for row in exporter.manifest()}
        # exported: byte for byte the answer of conda, named by the spec stem and the platform of its packages
        assert rows["alpha.yaml"]["status"] == "exported" and rows["alpha.yaml"]["pin_file"] == "alpha.linux-64.pin.txt"
        pin = exporter.out / "alpha.linux-64.pin.txt"
        assert pin.read_text(encoding="utf-8") == (exporter.environments / "funsuite-alpha.txt").read_text(encoding="utf-8")
        assert rows["alpha.yaml"]["packages"] == "2" and rows["alpha.yaml"]["sha256"] == hashlib.sha256(pin.read_bytes()).hexdigest()
        # a Linux host uses helixer_linux.yaml: the pin is of that spec, and the superseded one is not written
        assert rows["helixer_linux.yaml"]["status"] == "exported" and (exporter.out / "helixer_linux.linux-64.pin.txt").is_file()
        assert rows["helixer.yaml"]["status"] == "skipped" and "superseded on Linux by helixer_linux.yaml" in rows["helixer.yaml"]["reason"]
        assert not (exporter.out / "helixer.linux-64.pin.txt").exists()
        # skipped with a reason
        assert rows["beta.yaml"]["status"] == "skipped" and "pip: section" in rows["beta.yaml"]["reason"] and not (exporter.out / "beta.linux-64.pin.txt").exists()
        assert rows["gamma.yaml"]["status"] == "skipped" and "no environment named funsuite-gamma" in rows["gamma.yaml"]["reason"]
        assert rows["noarch.yaml"]["status"] == "exported" and rows["noarch.yaml"]["platform"] == "linux-64"  # noarch only: this host's platform
        assert rows["mixed.yaml"]["status"] == "skipped" and "more than one platform" in rows["mixed.yaml"]["reason"]
        assert sorted(p.name for p in exporter.out.iterdir()) == ["alpha.linux-64.pin.txt", "helixer_linux.linux-64.pin.txt", "manifest.tsv", "noarch.linux-64.pin.txt"]

    def test_it_only_reads_the_environments(self, tmp_path: Path, exporter) -> None:
        specs = write_specs(tmp_path / "specs", {"alpha.yaml": PIP_FREE.format(n="alpha"), "gamma.yaml": PIP_FREE.format(n="gamma")})
        (exporter.environments / "funsuite-alpha.txt").write_text(explicit("osx-64"), encoding="utf-8")
        before = sorted(p.name for p in tmp_path.iterdir())
        result = exporter.run("--system", "darwin", specs=specs)
        assert result.returncode == 0
        calls = exporter.calls.read_text(encoding="utf-8").splitlines()
        # the only conda commands are `--version` and `list -n <name> --explicit --md5`: no activate, create, install, update, remove or config
        assert sorted(set(calls)) == ["--version", "list -n funsuite-alpha --explicit --md5", "list -n funsuite-gamma --explicit --md5"]
        # and the only things written are in the output directory (and the stand-in's own log)
        assert sorted(p.name for p in tmp_path.iterdir()) == sorted({*before, "pins-out", "conda.log"})

    def test_only_and_list_and_the_usage_errors(self, tmp_path: Path, exporter) -> None:
        specs = write_specs(tmp_path / "specs", {"alpha.yaml": PIP_FREE.format(n="alpha"), "beta.yaml": WITH_PIP.format(n="beta")})
        (exporter.environments / "funsuite-alpha.txt").write_text(explicit("linux-64"), encoding="utf-8")
        listing = exporter.run("--list", "--system", "linux", specs=specs, env={"CONDA_EXE": "/nonexistent/conda"})  # --list needs no conda
        assert listing.returncode == 0
        assert [line.split("\t")[:3] for line in listing.stdout.splitlines()] == [["alpha.yaml", "funsuite-alpha", "candidate"], ["beta.yaml", "funsuite-beta", "pip"]]
        assert exporter.run("--system", "linux", "--only", "alpha", specs=specs).returncode == 0
        assert [row["spec"] for row in exporter.manifest()] == ["alpha.yaml"]
        assert exporter.run("--bogus", specs=specs).returncode == 2
        assert exporter.run("--system", "windows", specs=specs).returncode == 2
        missing = exporter.run("--system", "linux", specs=specs, env={"CONDA_EXE": "/nonexistent/conda"})
        assert missing.returncode == 2 and "conda not found" in missing.stderr

    @pytest.mark.parametrize("system", ["linux", "darwin"])
    def test_on_the_real_specs_it_decides_as_setup_does(self, tmp_path: Path, exporter, system: str) -> None:
        """The candidates of the script (specs without a pip section that this system does not supersede) are exactly the specs a host of that system builds an
        environment from: the named environments (``setup_envs.for_host`` over ``TOOL_ENV_SPECS``), the environments the rules build (the Linux twins of cassis
        and icsbgc on Linux) and ``classyfire.yaml``, which nothing builds; so a rename of a twin or a new spec cannot leave the two apart."""
        listing = exporter.run("--list", "--system", system, env={"CONDA_EXE": "/nonexistent/conda"})
        assert listing.returncode == 0, listing.stderr
        decided = {line.split("\t")[0]: line.split("\t")[2] for line in listing.stdout.splitlines()}
        assert set(decided) == {p.name for p in ENVS.glob("*.yaml")}
        candidates = {name for name, status in decided.items() if status == "candidate"}
        built = {Path(for_host(spec, system).file).name for spec in TOOL_ENV_SPECS} | rule_specs(system) | NEVER_BUILT
        assert candidates == {name for name in built if not has_pip_section(ENVS / name)}
        # a spec a twin supersedes is never one the host builds from; every other spec with a pip section is reported as such
        superseded = {name for name, status in decided.items() if status == "superseded"}
        assert superseded.isdisjoint(built)
        assert {name for name, status in decided.items() if status == "pip"} == {name for name in set(decided) - superseded if has_pip_section(ENVS / name)}

    @pytest.mark.parametrize("system", ["linux", "darwin"])
    def test_run_against_the_real_specs_with_every_environment_present_it_pins_what_setup_would_read(self, exporter, system: str) -> None:
        subdir = {"linux": "linux-64", "darwin": "osx-arm64"}[system]
        for spec in ENVS.glob("*.yaml"):
            name = yaml.safe_load(spec.read_text(encoding="utf-8"))["name"]
            (exporter.environments / f"{name}.txt").write_text(explicit(subdir), encoding="utf-8")
        result = exporter.run("--system", system)
        assert result.returncode == 0, result.stderr
        exported = {row["spec"] for row in exporter.manifest() if row["status"] == "exported"}
        expected = {Path(for_host(spec, system).file).name for spec in TOOL_ENV_SPECS} | rule_specs(system) | NEVER_BUILT
        assert exported == {name for name in expected if not has_pip_section(ENVS / name)}
        for row in exporter.manifest():
            if row["status"] == "exported":
                assert PIN_NAME.match(row["pin_file"]) and row["pin_file"] == f"{Path(row['spec']).stem}.{subdir}.pin.txt"

    def test_the_linux_twins_are_pinned_on_linux_from_the_named_environment_and_skipped_on_macos(self, tmp_path: Path, exporter) -> None:
        """Snakemake builds the rule environment of cassis and icsbgc from ``cassis_linux.yaml`` on Linux and looks for ``cassis_linux.linux-64.pin.txt``: it is
        the same environment as the named ``funsuite-cassis`` (the twin differs only in its script), so the pin is that environment's list under the twin's name."""
        specs = write_specs(tmp_path / "specs", {"cassis.yaml": PIP_FREE.format(n="cassis"), "cassis_linux.yaml": PIP_FREE.format(n="cassis")})
        (exporter.environments / "funsuite-cassis.txt").write_text(explicit("linux-64", "tzdata-1-0.conda"), encoding="utf-8")
        assert exporter.run("--system", "linux", specs=specs).returncode == 0
        rows = {row["spec"]: row for row in exporter.manifest()}
        assert rows["cassis.yaml"]["status"] == rows["cassis_linux.yaml"]["status"] == "exported"
        assert (exporter.out / "cassis_linux.linux-64.pin.txt").read_text(encoding="utf-8") == (exporter.out / "cassis.linux-64.pin.txt").read_text(encoding="utf-8")
        assert exporter.run("--system", "darwin", specs=specs).returncode == 0
        rows = {row["spec"]: row for row in exporter.manifest()}
        assert rows["cassis_linux.yaml"]["status"] == "skipped" and "Linux twin" in rows["cassis_linux.yaml"]["reason"]

    def test_a_spec_with_no_named_environment_is_read_from_snakemakes_copy_of_it(self, tmp_path: Path, exporter) -> None:
        """A rule environment only Snakemake builds (starfish.yaml) has no named environment: the pin is the list of the directory Snakemake built it in, found by
        the copy of the spec it keeps beside it (``<hash>_.yaml``, when it solved the spec) or of the pin (``<hash>_.pin.txt``, when it built from one), and by its
        copy of the post-deploy script. A copy of another version of the spec, of the pin or of the script is not that environment."""
        spec_text, script_text = PIP_FREE.format(n="solo"), "#!/bin/sh\nset -eu\ntrue\n"
        specs = write_specs(tmp_path / "specs", {"solo.yaml": spec_text, "solo.post-deploy.sh": script_text, "lost.yaml": PIP_FREE.format(n="lost")})
        smk = tmp_path / "smk"
        copies = {  # directory: (the copy of the spec, the copy of the pin, the copy of the script)
            "aaa_": (spec_text, None, script_text),
            "bbb_": (spec_text + "# another version\n", None, script_text),
            "ccc_": (spec_text, None, script_text + "# another script\n"),
            "ddd_": (None, explicit("osx-arm64"), script_text),
            "eee_": (None, explicit("osx-64"), script_text),
        }
        for name, (yaml_copy, pin_copy, script_copy) in copies.items():
            (smk / name / "conda-meta").mkdir(parents=True)
            (smk / f"{name}.post-deploy.sh").write_text(script_copy, encoding="utf-8")
            if yaml_copy is not None:
                (smk / f"{name}.yaml").write_text(yaml_copy, encoding="utf-8")
            if pin_copy is not None:
                (smk / f"{name}.pin.txt").write_text(pin_copy, encoding="utf-8")
            (exporter.environments / f"prefix-{name}.txt").write_text(explicit("osx-arm64" if name != "bbb_" else "osx-64"), encoding="utf-8")
        result = exporter.run("--system", "darwin", "--snakemake-conda", str(smk), specs=specs)
        assert result.returncode == 0, result.stderr
        rows = {row["spec"]: row for row in exporter.manifest()}
        assert rows["solo.yaml"]["status"] == "exported" and rows["solo.yaml"]["environment"] == "aaa_" and rows["solo.yaml"]["platform"] == "osx-arm64"
        assert (exporter.out / "solo.osx-arm64.pin.txt").read_text(encoding="utf-8") == (exporter.environments / "prefix-aaa_.txt").read_text(encoding="utf-8")
        assert rows["lost.yaml"]["status"] == "skipped" and "none Snakemake built from this spec" in rows["lost.yaml"]["reason"]
        # an environment Snakemake built from a pin keeps no copy of the spec: it is found by the pin the spec has beside it
        (specs / "solo.osx-arm64.pin.txt").write_text(explicit("osx-arm64"), encoding="utf-8")
        shutil.rmtree(smk / "aaa_")
        (smk / "aaa_.yaml").unlink()
        result = exporter.run("--system", "darwin", "--snakemake-conda", str(smk), specs=specs)
        assert result.returncode == 0, result.stderr
        assert {row["spec"]: row for row in exporter.manifest()}["solo.yaml"]["environment"] == "ddd_"
