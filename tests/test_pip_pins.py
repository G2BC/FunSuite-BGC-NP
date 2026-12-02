"""The pinned PyPI packages of the post-deploy scripts, and ``scripts/pip_pins.py``, which writes and checks them.

An environment of ``workflow/envs/`` is built from its conda pin and then ``<spec stem>.post-deploy.sh`` installs the PyPI packages (``name==version`` and the sha256 of
every file PyPI lists for the version, ``--no-deps --require-hashes``) and the funsuite package itself, editable, from the repository root. Nothing here needs conda, a
network or an installed environment: PyPI's answers are written in the tests, the scripts run against a stand-in ``python`` and the environments are stand-in interpreters.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from env_spec_testkit import ENVS, pip_pins

SCRIPTS = sorted(path for path in ENVS.glob("*.post-deploy.sh") if "-r /dev/stdin" in path.read_text(encoding="utf-8"))
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def entry(filename: str, kind: str = "bdist_wheel", digest: str | None = None, **extra) -> dict:
    return {"filename": filename, "packagetype": kind, "digests": {"sha256": digest or hashlib.sha256(filename.encode()).hexdigest()}, **extra}


# A release as PyPI lists it: wheels for macOS (two architectures), Linux (glibc and musl), Windows, another python and every python, plus the sdist.
RELEASE = [
    entry("pkg-1.0-cp312-cp312-macosx_11_0_arm64.whl"),
    entry("pkg-1.0-cp312-cp312-macosx_10_13_x86_64.whl"),
    entry("pkg-1.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"),
    entry("pkg-1.0-cp312-cp312-manylinux_2_17_aarch64.manylinux2014_aarch64.whl"),
    entry("pkg-1.0-cp312-cp312-musllinux_1_2_x86_64.whl"),
    entry("pkg-1.0-cp312-cp312-win_amd64.whl"),
    entry("pkg-1.0-cp311-cp311-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"),
    entry("pkg-1.0.tar.gz", "sdist"),
]


def names(files: list[dict], selection: "pip_pins.Selection") -> set[str]:
    by_digest = {item["digests"]["sha256"]: item["filename"] for item in files}
    return {by_digest[digest] for digest in selection.hashes}


class TestWhichFilesAHostCanUse:
    def test_a_host_gets_the_wheels_of_its_python_and_platform_and_the_sdist(self) -> None:
        selection = pip_pins.select_files(RELEASE, (3, 12), ["macos-arm64", "linux-x86_64"])
        assert names(RELEASE, selection) == {
            "pkg-1.0-cp312-cp312-macosx_11_0_arm64.whl",
            "pkg-1.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
            "pkg-1.0.tar.gz",
        }
        assert selection.built_from_source == [] and selection.uncovered == []

    def test_the_rosetta_environments_take_the_intel_wheel(self) -> None:
        selection = pip_pins.select_files(RELEASE, (3, 12), ["macos-x86_64", "linux-x86_64"])
        assert "pkg-1.0-cp312-cp312-macosx_10_13_x86_64.whl" in names(RELEASE, selection)
        assert "pkg-1.0-cp312-cp312-macosx_11_0_arm64.whl" not in names(RELEASE, selection)

    def test_another_python_gets_its_own_wheel(self) -> None:
        selection = pip_pins.select_files(RELEASE, (3, 11), ["linux-x86_64"])
        assert "pkg-1.0-cp311-cp311-manylinux_2_17_x86_64.manylinux2014_x86_64.whl" in names(RELEASE, selection)
        assert "pkg-1.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl" not in names(RELEASE, selection)

    @pytest.mark.parametrize(
        ("wheel", "covers"),
        [
            ("pkg-1.0-py3-none-any.whl", ["macos-arm64", "linux-x86_64"]),
            ("pkg-1.0-py2.py3-none-any.whl", ["macos-arm64", "linux-x86_64"]),
            ("pkg-1.0-cp39-abi3-macosx_11_0_arm64.whl", ["macos-arm64"]),
            ("pkg-1.0-cp312-abi3-manylinux_2_28_x86_64.whl", ["linux-x86_64"]),
        ],
    )
    def test_platform_independent_and_abi3_wheels_count_for_a_newer_python(self, wheel: str, covers: list[str]) -> None:
        files = [entry(wheel), entry("pkg-1.0.tar.gz", "sdist")]
        selection = pip_pins.select_files(files, (3, 12), ["macos-arm64", "linux-x86_64"])
        assert wheel in names(files, selection)
        assert selection.built_from_source == [target for target in ("macos-arm64", "linux-x86_64") if target not in covers]

    def test_a_target_with_no_wheel_builds_the_sdist_and_is_said(self) -> None:
        files = [entry("pkg-1.0-cp312-cp312-macosx_11_0_arm64.whl"), entry("pkg-1.0.tar.gz", "sdist")]
        selection = pip_pins.select_files(files, (3, 12), ["macos-arm64", "linux-x86_64"])
        assert selection.built_from_source == ["linux-x86_64"] and selection.uncovered == []

    def test_no_wheel_and_no_sdist_is_uncovered(self) -> None:
        selection = pip_pins.select_files([entry("pkg-1.0-cp312-cp312-win_amd64.whl")], (3, 12), ["macos-arm64"])
        assert selection.uncovered == ["macos-arm64"]

    def test_a_yanked_file_is_said(self) -> None:
        assert pip_pins.select_files([entry("pkg-1.0-py3-none-any.whl", yanked=True)], (3, 12), ["linux-x86_64"]).yanked

    def test_an_unknown_target_is_an_error(self) -> None:
        with pytest.raises(SystemExit):
            pip_pins.select_files(RELEASE, (3, 12), ["windows-x86_64"])


REQUIREMENTS = """\
alpha==1.0 \\
    --hash=sha256:{a} \\
    --hash=sha256:{b}
beta==2.5.post1 ; sys_platform == "linux" and platform_machine == "x86_64" \\
    --hash=sha256:{c}
"""
A, B, C = ("a" * 64, "b" * 64, "c" * 64)


class TestReadingAScriptBack:
    def script(self, body: str = REQUIREMENTS.format(a=A, b=B, c=C)) -> str:
        return "#!/bin/sh\nset -eu\npython -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'\n" + body + "REQ\npython -m pip check\n"

    def test_the_block_round_trips(self) -> None:
        reqs = pip_pins.script_requirements(self.script())
        assert [(r.name, r.version, r.marker, r.hashes) for r in reqs] == [
            ("alpha", "1.0", None, [A, B]),
            ("beta", "2.5.post1", pip_pins.LINUX_ONLY_MARKER, [C]),
        ]
        assert "\n".join(pip_pins.format_requirement(r) for r in reqs) + "\n" == REQUIREMENTS.format(a=A, b=B, c=C)

    def test_only_the_stdin_blocks_of_pip_are_read(self) -> None:
        text = "cat > \"$r\" <<'REQ'\neggnog-mapper @ https://example.org/x.tar.gz\nREQ\n" + self.script()
        assert [r.name for r in pip_pins.script_requirements(text)] == ["alpha", "beta"]

    def test_a_line_that_is_not_a_pin_is_refused(self) -> None:
        with pytest.raises(ValueError, match="not a pinned requirement"):
            pip_pins.script_requirements(self.script("alpha>=1.0 \\\n    --hash=sha256:" + A + "\n"))

    def test_a_marker_that_does_not_hold_leaves_the_requirement_out(self) -> None:
        reqs = pip_pins.script_requirements(self.script())
        macos = {"sys_platform": "darwin", "platform_machine": "arm64"}
        linux = {"sys_platform": "linux", "platform_machine": "x86_64"}
        assert [r.name for r in reqs if pip_pins.applies(r, macos)] == ["alpha"]
        assert [r.name for r in reqs if pip_pins.applies(r, linux)] == ["alpha", "beta"]

    def test_the_comparison_names_what_is_missing_extra_or_another_version(self) -> None:
        reqs = pip_pins.script_requirements(self.script())
        macos = {"sys_platform": "darwin", "platform_machine": "arm64"}
        installed = [pip_pins.Installed("Alpha", "1.0"), pip_pins.Installed("funsuite-bgc-np", "0.3", {"dir_info": {"editable": True}})]
        assert pip_pins.compare(installed, reqs, macos) == []
        assert pip_pins.compare([pip_pins.Installed("alpha", "1.1")], reqs, macos) == ["version: alpha is 1.1, the script pins 1.0"]
        problems = pip_pins.compare([pip_pins.Installed("gamma", "3")], reqs, macos)
        assert problems == ["missing: alpha==1.0", "extra (installed by pip, not in the script): gamma==3"]
        assert pip_pins.compare([pip_pins.Installed("alpha", "1.0")], reqs, {"sys_platform": "linux", "platform_machine": "x86_64"}) == ["missing: beta==2.5.post1"]


def stand_in_environment(tmp_path: Path, dists: list[dict], python: tuple[int, int] = (3, 12), name: str = "env") -> Path:
    """A prefix ``tmp_path/name`` whose ``bin/python`` answers the probe of ``read_environment`` with ``dists``."""
    prefix = tmp_path / name
    (prefix / "bin").mkdir(parents=True)
    answer = json.dumps({"python": list(python), "dists": dists})
    interpreter = prefix / "bin" / "python"
    interpreter.write_text(f"#!/bin/sh\ncat <<'JSON'\n{answer}\nJSON\n", encoding="utf-8")
    interpreter.chmod(interpreter.stat().st_mode | stat.S_IXUSR)
    return prefix


def dist(name: str, version: str, installer: str = "pip", direct_url: dict | None = None) -> dict:
    return {"name": name, "version": version, "installer": installer, "direct_url": direct_url}


class TestBlockAndCheck:
    def test_pip_installed_packages_are_pinned_and_conda_ones_and_the_editable_are_not(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        prefix = stand_in_environment(
            tmp_path,
            [
                dist("Zeta_pkg", "2.0"),
                dist("alpha", "1.0"),
                dist("numpy", "2.1", installer="conda"),
                dist("funsuite-bgc-np", "0.3.0.dev0", direct_url={"dir_info": {"editable": True}, "url": "file:///repo"}),
            ],
        )
        asked: list[tuple[str, str]] = []

        def fake_release(name: str, version: str, cache: Path | None) -> list[dict]:
            asked.append((name, version))
            return [entry(f"{name}-{version}-py3-none-any.whl")]

        monkeypatch.setattr(pip_pins, "release_files", fake_release)
        text, notes = pip_pins.build_block(prefix, ["macos-arm64", "linux-x86_64"], None)
        assert [r.name for r in pip_pins.parse_requirements(text)] == ["alpha", "zeta-pkg"]  # sorted, canonical, one entry per package
        assert sorted(asked) == [("Zeta_pkg", "2.0"), ("alpha", "1.0")] and notes == []
        assert all(SHA256.match(digest) for r in pip_pins.parse_requirements(text) for digest in r.hashes)

    def test_linux_only_packages_carry_their_marker_and_only_linux_hashes(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        prefix = stand_in_environment(tmp_path, [dist("alpha", "1.0")])
        monkeypatch.setattr(pip_pins, "release_files", lambda name, version, cache: RELEASE if name == "triton" else [entry(f"{name}-{version}-py3-none-any.whl")])
        text, _ = pip_pins.build_block(prefix, ["macos-arm64"], None, ["triton==2.2.0"])
        by_name = {r.name: r for r in pip_pins.parse_requirements(text)}
        assert by_name["triton"].marker == pip_pins.LINUX_ONLY_MARKER and by_name["alpha"].marker is None
        assert len(by_name["triton"].hashes) == 2  # the manylinux x86-64 wheel and the sdist: not the macOS ones

    def test_a_package_that_did_not_come_from_pypi_cannot_be_pinned_by_hash(self, tmp_path: Path) -> None:
        prefix = stand_in_environment(tmp_path, [dist("local", "1", direct_url={"url": "file:///x/local-1.tar.gz"})])
        with pytest.raises(SystemExit, match="not installed from PyPI"):
            pip_pins.build_block(prefix, ["linux-x86_64"], None)

    def test_check_reports_the_difference_with_a_script_and_exits_one(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        prefix = stand_in_environment(tmp_path, [dist("alpha", "1.1"), dist("gamma", "3")])
        script = tmp_path / "x.post-deploy.sh"
        script.write_text(TestReadingAScriptBack().script(REQUIREMENTS.format(a=A, b=B, c=C)), encoding="utf-8")
        assert pip_pins.main(["check", "--prefix", str(prefix), "--script", str(script)]) == 1
        out = capsys.readouterr().out
        assert "version: alpha is 1.1" in out and "extra (installed by pip, not in the script): gamma==3" in out

    def test_check_passes_for_the_packages_of_the_script(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        prefix = stand_in_environment(tmp_path, [dist("alpha", "1.0"), dist("numpy", "2.1", installer="conda")])
        script = tmp_path / "x.post-deploy.sh"
        script.write_text(TestReadingAScriptBack().script("alpha==1.0 \\\n    --hash=sha256:" + A + "\n"), encoding="utf-8")
        assert pip_pins.main(["check", "--prefix", str(prefix), "--script", str(script)]) == 0
        assert "the 1 package pip installed into env is the script's" in capsys.readouterr().out


class TestCheckingEveryEnvironmentOfAHost:
    SPEC = "name: funsuite-demo\nchannels:\n  - conda-forge\ndependencies:\n  - python\n  - pip\n"

    def host(self, tmp_path: Path, named: list[dict] | None, copies: dict[str, list[dict]]) -> tuple[list[str], Path, Path]:
        """A specs directory with one pinned script, a stand-in conda that knows the named environment, and Snakemake's directory with its copies of the spec."""
        specs = tmp_path / "specs"
        specs.mkdir(parents=True)
        (specs / "demo.yaml").write_text(self.SPEC, encoding="utf-8")
        (specs / "demo.post-deploy.sh").write_text(TestReadingAScriptBack().script("alpha==1.0 \\\n    --hash=sha256:" + A + "\n"), encoding="utf-8")
        (specs / "plain.post-deploy.sh").write_text("#!/bin/sh\nset -eu\ntrue\n", encoding="utf-8")  # pins nothing: not checked
        envs = []
        if named is not None:
            prefix = stand_in_environment(tmp_path / "named", named, name="funsuite-demo")
            envs.append(str(prefix))
        conda = tmp_path / "conda"
        conda.write_text("#!/bin/sh\ncat <<'JSON'\n" + json.dumps({"envs": envs}) + "\nJSON\n", encoding="utf-8")
        conda.chmod(0o755)
        smk = tmp_path / "smk"
        smk.mkdir()
        for name, dists in copies.items():
            stand_in_environment(smk, dists, name=name)
            (smk / name / "conda-meta").mkdir()
            (smk / f"{name}.post-deploy.sh").write_text((specs / "demo.post-deploy.sh").read_text(encoding="utf-8"), encoding="utf-8")
            if name.startswith("pin"):  # built from a pin: Snakemake keeps the pin and not the spec
                (specs / "demo.osx-arm64.pin.txt").write_text("@EXPLICIT\n", encoding="utf-8")
                (smk / f"{name}.pin.txt").write_text("@EXPLICIT\n", encoding="utf-8")
            else:
                (smk / f"{name}.yaml").write_text(self.SPEC if not name.startswith("old") else self.SPEC + "# an earlier version\n", encoding="utf-8")
        return [str(conda)], specs, smk

    def test_the_named_environment_and_snakemakes_copy_are_both_checked_and_an_old_copy_is_not(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        conda, specs, smk = self.host(tmp_path, [dist("alpha", "1.0")], {"aaa_": [dist("alpha", "1.0")], "old_": [dist("alpha", "0.9")], "pin_": [dist("alpha", "1.0")]})
        assert pip_pins.check_all(specs, smk, conda[0]) == 0
        out = capsys.readouterr().out.splitlines()
        assert out == [  # the copy of an earlier version of the spec is not checked; an environment built from a pin is found by its copy of the pin
            "demo.post-deploy.sh: environment funsuite-demo: the packages pip installed are the script's",
            "demo.post-deploy.sh: Snakemake's aaa_: the packages pip installed are the script's",
            "demo.post-deploy.sh: Snakemake's pin_: the packages pip installed are the script's",
        ]

    def test_a_copy_that_differs_fails_and_a_spec_nothing_built_is_said_not_failed(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        conda, specs, smk = self.host(tmp_path, [dist("alpha", "1.0")], {"aaa_": [dist("alpha", "1.1"), dist("gamma", "3")]})
        assert pip_pins.check_all(specs, smk, conda[0]) == 1
        assert "Snakemake's aaa_: extra (installed by pip, not in the script): gamma==3; version: alpha is 1.1, the script pins 1.0" in capsys.readouterr().out
        conda, specs, smk = self.host(tmp_path / "again", None, {})
        assert pip_pins.check_all(specs, smk, conda[0]) == 0
        assert "no environment of funsuite-demo and none Snakemake built from demo.yaml on this host" in capsys.readouterr().out

    def test_the_command_line_takes_all(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        conda, specs, smk = self.host(tmp_path, [dist("alpha", "1.0")], {})
        assert pip_pins.main(["check", "--all", "--specs", str(specs), "--snakemake-conda", str(smk), "--conda", conda[0]]) == 0
        with pytest.raises(SystemExit):
            pip_pins.main(["check"])


# --------------------------------------------------------------------------------------------------------------------
# The scripts of the repository

SYNTHETIC_PATH_TOOLS = ("cpanm", "perl")


class TestTheScriptsOfTheRepository:
    def test_there_are_scripts(self) -> None:
        stems = {path.name.split(".")[0] for path in SCRIPTS}
        assert {"antismash", "fbgm", "funbgcex", "corefinder", "raichu", "icsbgc", "cassis", "starfish", "admet_ai", "bgc_mac_map", "bigscape", "mibig_blast", "smips"} <= stems

    @pytest.mark.parametrize("script", SCRIPTS, ids=[path.name for path in SCRIPTS])
    def test_every_requirement_is_pinned_with_sha256_hashes_and_installed_without_resolution(self, script: Path) -> None:
        text = script.read_text(encoding="utf-8")
        code = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        assert text.startswith("#!/bin/sh\n") and "set -eu" in code
        assert "python -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'" in code
        requirements = pip_pins.script_requirements(text)
        assert requirements, f"{script.name} pins nothing"
        keys = [r.key for r in requirements]
        assert keys == sorted(keys), "one entry per package, in order"
        assert len(set(keys)) == len(keys) or all(r.marker for r in requirements if keys.count(r.key) > 1)
        for r in requirements:
            assert r.hashes and all(SHA256.match(digest) for digest in r.hashes) and len(set(r.hashes)) == len(r.hashes), f"{script.name}: {r.name}"
            assert r.marker in (None, pip_pins.LINUX_ONLY_MARKER), f"{script.name}: {r.name} has an unexpected marker {r.marker!r}"
        # no other pip install than the pinned list and the editable funsuite package
        installs = [line for line in code if re.search(r"pip install", line)]
        assert all("--no-deps" in line for line in installs), installs
        assert set(installs) <= {
            "python -m pip install --no-deps --require-hashes -r /dev/stdin <<'REQ'",
            *(line for line in installs if re.fullmatch(r'python -m pip install --no-deps -e "\$repo(\[[a-z,]+\])?"', line)),
        }, installs

    @pytest.mark.parametrize("script", sorted(ENVS.glob("*.post-deploy.sh")), ids=lambda path: path.name)
    def test_a_script_is_valid_sh(self, script: Path) -> None:
        assert subprocess.run(["/bin/sh", "-n", str(script)], capture_output=True, text=True, check=False).returncode == 0

    @pytest.mark.parametrize("script", [path for path in SCRIPTS if '-e "$repo' in path.read_text(encoding="utf-8")], ids=lambda path: path.name)
    @pytest.mark.parametrize("where", ["workflow/envs", ".snakemake/conda"])
    def test_the_editable_install_resolves_to_the_repository_from_both_places_it_is_built(self, tmp_path: Path, script: Path, where: str) -> None:
        """`funsuite setup` runs the script in workflow/envs/ of the repository, Snakemake runs its copy as <workdir>/.snakemake/conda/<hash>_.post-deploy.sh: two
        directories above the script is the repository (the workdir) in both. The hash-checked requirements reach pip on stdin, whole."""
        repo = tmp_path / "repo"
        folder = repo / where
        folder.mkdir(parents=True)
        copy = folder / (script.name if where == "workflow/envs" else "0123abcd_.post-deploy.sh")
        shutil.copy(script, copy)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        record = tmp_path / "pip.record"
        stdin_copy = tmp_path / "stdin.copy"
        (bin_dir / "python").write_text(
            f'#!/bin/sh\necho "$*" >> "{record}"\ncase "$*" in *"-r /dev/stdin"*) cat > "{stdin_copy}" ;; esac\n', encoding="utf-8"
        )
        for tool in SYNTHETIC_PATH_TOOLS:
            (bin_dir / tool).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        for stand_in in bin_dir.iterdir():
            stand_in.chmod(0o755)
        env = {"PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin", "TMPDIR": str(tmp_path), "CONDA_PREFIX": "/envs/funsuite-demo"}
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        proc = subprocess.run(["sh", str(copy)], env=env, cwd=elsewhere, capture_output=True, text=True, timeout=30, check=False)
        assert proc.returncode == 0, proc.stderr
        lines = record.read_text(encoding="utf-8").splitlines()
        editable = [line for line in lines if " -e " in line]
        assert len(editable) == 1
        wanted = str(repo.resolve())
        assert editable[0].startswith("-m pip install --no-deps -e ") and editable[0].split(" -e ", 1)[1].split("[", 1)[0] == wanted
        assert lines[0] == "-m pip install --no-deps --require-hashes -r /dev/stdin"
        assert [r.key for r in pip_pins.script_requirements(script.read_text(encoding="utf-8"))] == [
            r.key for r in pip_pins.script_requirements("python -m pip install -r /dev/stdin <<'REQ'\n" + stdin_copy.read_text(encoding="utf-8") + "REQ\n")
        ]
