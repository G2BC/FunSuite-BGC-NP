"""T706 (board decision 80): TargetP 2.0 on a Linux host natively and on macOS through a pinned linux/amd64 container, its licence file recorded,
and a pre-flight that refuses a program that cannot load.

No licensed file is in any test: the program is the stand-in of ``test_targetp.py`` (a few lines of Python in a synthetic ``targetp-2.0/``) and the
container engine is a stand-in too (a ``docker`` / ``podman`` script that logs its command line, answers ``info`` and ``image inspect`` from a state
directory, ``pull``s by writing the digest there and ``run``s the stand-in program with the mounts translated to host paths). They check what FunSuite
asks the engine for, not what a real engine does; the real engine and the real Linux build are the card's live check (``docs/bgc_annotate.md`` §14.12 item 12).
"""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_annotation_localization import _proteins, _rows, _run, _runs, _summary, _tree  # noqa: E402
from test_targetp import MTP_GENE, PROTEINS, SP_GENE, fresh_limit, invocations, make_targetp, set_calls  # noqa: E402

from funsuite_bgc_np import interproscan, licensed_tools, step_reports, targetp
from funsuite_bgc_np.bgc_annotate import localization
from funsuite_bgc_np.bgc_annotate.localization import TargetPSetup
from funsuite_bgc_np.licensed_tools import TARGETP_DARWIN_BUILD_WHY
from funsuite_bgc_np.reporting import TimeLimit

ENGINE_CPUS = interproscan.engine_cpus  # the real helper, captured before the autouse fixture stands it in
DIGEST = targetp.TARGETP_IMAGE_DIGEST

ENGINE = r'''#!{python}
import json, os, subprocess, sys, time
from pathlib import Path

engine = Path(sys.argv[0]).name
state = Path(os.environ["T706_ENGINE_STATE"])
args = sys.argv[1:]
with open(state / (engine + ".log"), "a") as handle:
    handle.write(json.dumps(args) + "\n")
mode = os.environ.get("T706_ENGINE_MODE", "ok")
images = state / (engine + ".images")
held = images.read_text().split() if images.exists() else []


def answer(text, code=0):
    print(text)
    sys.exit(code)


if args[:1] == ["info"]:
    if mode == "down":
        print("Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?", file=sys.stderr)
        sys.exit(1)
    template = args[args.index("--format") + 1] if "--format" in args else ""
    if "NCPU" in template or "CPUs" in template:
        answer(os.environ.get("T706_ENGINE_CPUS", "4"))
    if "Arch" in template:
        answer(os.environ.get("T706_ENGINE_ARCH", "aarch64"))
    answer("")
if args[:2] == ["image", "inspect"]:
    reference = args[-1]
    digest = reference.rsplit("@", 1)[-1]
    if "@" in reference and digest in held:
        answer(json.dumps(["ubuntu@" + digest]))
    sys.exit(1)
if args[:1] == ["pull"]:
    if mode == "pullfail":
        print("Error response from daemon: pull access denied", file=sys.stderr)
        sys.exit(1)
    digest = args[-1].rsplit("@", 1)[-1]
    images.write_text(" ".join(held + ["sha256:" + "0" * 64 if mode == "wrongdigest" else digest]))
    sys.exit(0)
if args[:1] == ["rm"]:
    sys.exit(0)
if args[:1] == ["run"]:
    mounts, environment, rest, i = [], dict(os.environ), args[1:], 0
    with_value = {"--name", "--platform", "--network", "--cpus", "--tmpfs", "--cap-drop", "--security-opt", "--user"}
    while i < len(rest):
        token = rest[i]
        if token == "-v":
            host, container = rest[i + 1].split(":")[:2]
            mounts.append((container, host))
            i += 2
        elif token == "-e":
            key, _, value = rest[i + 1].partition("=")
            environment[key] = value
            i += 2
        elif token in with_value:
            i += 2
        elif token.startswith("--"):
            i += 1
        else:
            break
    image, command = rest[i], rest[i + 1:]

    def translate(text):
        for container, host in sorted(mounts, key=lambda pair: -len(pair[0])):
            if text == container or text.startswith(container + "/"):
                return host + text[len(container):]
        return text

    if mode == "sleep":
        time.sleep(60)
    done = subprocess.run([translate(part) for part in command], env=environment, capture_output=True, text=True)
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    sys.exit(done.returncode)
sys.exit(125)
'''


@pytest.fixture
def engines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand-in ``docker`` and ``podman`` on a PATH of their own; returns their state directory (``<engine>.log``, ``<engine>.images``). The host is a
    container host; nothing is pulled yet."""
    bin_dir, state = tmp_path / "engine-bin", tmp_path / "engine-state"
    bin_dir.mkdir()
    state.mkdir()
    for engine in ("docker", "podman"):
        path = bin_dir / engine
        path.write_text(ENGINE.replace("{python}", sys.executable))
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.setenv("T706_ENGINE_STATE", str(state))
    monkeypatch.delenv("T706_ENGINE_MODE", raising=False)
    monkeypatch.setattr(targetp, "host_route", lambda: targetp.ROUTE_CONTAINER)
    monkeypatch.setattr(interproscan, "engine_architecture", lambda engine: "arm64")
    monkeypatch.setattr(interproscan, "engine_cpus", lambda engine: 4)
    return state


def pull(state: Path, engine: str = "docker") -> None:
    (state / f"{engine}.images").write_text(DIGEST)


def engine_log(state: Path, engine: str = "docker") -> list[list[str]]:
    path = state / f"{engine}.log"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def runs_of(state: Path, engine: str = "docker") -> list[list[str]]:
    return [args for args in engine_log(state, engine) if args[0] == "run"]


@pytest.fixture
def program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The stand-in program of a synthetic package (``test_targetp.py``'s fixture), with its log in the test's own directory."""
    path = make_targetp(tmp_path / "pkg") / "targetp-2.0" / "bin" / "targetp"
    monkeypatch.setenv("T681_LOG", str(tmp_path / "targetp.log"))
    for variable in ("T681_MODE", "T681_DIALECT", "T681_CALLS"):
        monkeypatch.delenv(variable, raising=False)
    return path


@pytest.fixture
def installed(program: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The stand-in package installed by ``install_package`` as the user's chosen copy; returns the installed ``bin/targetp``."""
    root = tmp_path / "installed"
    monkeypatch.setenv("FUNSUITE_TARGETP_DIR", str(root))
    licensed_tools.install_package("targetp", program.parents[2], say=lambda _m: None)
    licensed_tools.record_choice("targetp", True, decided_by="test")
    return targetp.targetp_program()


# --------------------------------------------------------------------------------------------------
# The licence file of an only-inner package, and the build FunSuite does not run
# --------------------------------------------------------------------------------------------------


class TestTheLicenceFile:
    def test_a_licence_beside_the_inner_directory_is_copied_and_recorded_and_other_tools_licences_are_not(self, tmp_path):
        downloads = make_targetp(tmp_path / "dl", shared=True)
        (downloads / "targetp-2.0_license.txt").write_text("a stand-in licence, not DTU's\n")
        (downloads / "targetp-2.0_license_darwin.txt").write_text("a stand-in licence, not DTU's\n")
        (downloads / "signalp-6.0_license.txt").write_text("another tool's licence\n")
        (downloads / "LICENSE-of-something.md").write_text("nothing to do with TargetP\n")
        root = tmp_path / "installed"
        manifest = licensed_tools.install_package("targetp", downloads, root=root, say=lambda _m: None)
        names = [record["path"] for record in manifest["licence_files"]]
        assert names == ["targetp-2.0_license.txt", "targetp-2.0_license_darwin.txt"]
        assert manifest["licence_files"][0]["sha256"] == licensed_tools.sha256_of(root / "targetp-2.0_license.txt")
        assert manifest["licence_statement"]["licence_files_in_package"] == names
        recorded = {record["path"] for record in manifest["files"]}
        assert set(names) <= recorded and not {"signalp-6.0_license.txt", "LICENSE-of-something.md", "unrelated-download.bin"} & recorded
        assert not (root / "signalp-6.0_license.txt").exists()
        assert licensed_tools.installed_problems("targetp", root) == []
        (root / "targetp-2.0_license.txt").write_text("a stand-in licence, not DTU's!\n")  # another size: the copy differs from what setup installed
        assert any("targetp-2.0_license.txt" in problem for problem in licensed_tools.installed_problems("targetp", root))

    def test_the_inner_directory_may_be_given_and_the_licence_is_still_found_beside_it(self, tmp_path):
        downloads = make_targetp(tmp_path / "dl")
        (downloads / "targetp-2.0_license.txt").write_text("a stand-in licence\n")
        manifest = licensed_tools.install_package("targetp", downloads / "targetp-2.0", root=tmp_path / "installed", say=lambda _m: None)
        assert [record["path"] for record in manifest["licence_files"]] == ["targetp-2.0_license.txt"]

    def test_with_no_licence_beside_it_the_manifest_says_none_and_setup_says_where_to_put_it(self, tmp_path):
        said: list[str] = []
        manifest = licensed_tools.install_package("targetp", make_targetp(tmp_path / "dl"), root=tmp_path / "installed", say=said.append)
        assert manifest["licence_files"] == []
        assert any("put that file beside targetp-2.0/" in line and "'licen' and 'targetp'" in line for line in said)

    def test_adding_the_licence_later_replaces_the_copy_and_an_identical_run_copies_nothing(self, tmp_path):
        downloads = make_targetp(tmp_path / "dl")
        root = tmp_path / "installed"
        licensed_tools.install_package("targetp", downloads, root=root, say=lambda _m: None)
        said: list[str] = []
        licensed_tools.install_package("targetp", downloads, root=root, say=said.append)
        assert any("nothing copied" in line for line in said)
        (downloads / "targetp-2.0_license.txt").write_text("a stand-in licence\n")
        manifest = licensed_tools.install_package("targetp", downloads, root=root, say=lambda _m: None)
        assert [record["path"] for record in manifest["licence_files"]] == ["targetp-2.0_license.txt"] and (root / "targetp-2.0_license.txt").is_file()

    def test_the_package_the_installed_copy_is_can_be_a_source_again(self, tmp_path):
        downloads = make_targetp(tmp_path / "dl")
        (downloads / "targetp-2.0_license.txt").write_text("a stand-in licence\n")
        first = licensed_tools.install_package("targetp", downloads, root=tmp_path / "one", say=lambda _m: None)
        second = licensed_tools.install_package("targetp", tmp_path / "one", root=tmp_path / "two", say=lambda _m: None)
        assert [r["path"] for r in second["licence_files"]] == [r["path"] for r in first["licence_files"]]


class TestTheBuildFunSuiteDoesNotRun:
    def test_the_first_bytes_tell_the_kind_of_executable(self, tmp_path):
        kinds = {
            "elf": b"\x7fELF\x02\x01",
            "mach-o": bytes.fromhex("cffaedfe") + b"\x07\x00",
            "script": b"#!/bin/sh\n",
        }
        for kind, head in kinds.items():
            (tmp_path / kind).write_bytes(head)
            assert licensed_tools.executable_format(tmp_path / kind) == kind
        (tmp_path / "fat").write_bytes(bytes.fromhex("cafebabe") + b"\0\0")
        assert licensed_tools.executable_format(tmp_path / "fat") == "mach-o"
        (tmp_path / "text").write_text("hello")
        assert licensed_tools.executable_format(tmp_path / "text") is None
        assert licensed_tools.executable_format(tmp_path / "missing") is None

    def _darwin(self, parent: Path) -> Path:
        package = make_targetp(parent)
        program = package / "targetp-2.0" / "bin" / "targetp"
        program.write_bytes(bytes.fromhex("cffaedfe") + b"\x07\x00\x00\x01" + b"\0" * 64)  # a Mach-O header, not a program
        program.chmod(0o755)
        return package

    def test_setup_refuses_the_macos_build_and_says_why_and_which_one_to_get(self, tmp_path):
        with pytest.raises(licensed_tools.LicensedPackageError) as caught:
            licensed_tools.install_package("targetp", self._darwin(tmp_path / "darwin"), root=tmp_path / "installed", say=lambda _m: None)
        text = str(caught.value)
        assert "targetp-2.0/bin/targetp is not the build FunSuite runs" in text and "macOS (Mach-O) build" in text
        assert "segment '__DWARF' filesize exceeds vmsize" in text and "exit 134" in text and "targetp-2.0.Linux.tar.gz" in text and "container" in text
        assert TARGETP_DARWIN_BUILD_WHY in text and not (tmp_path / "installed").exists()

    def test_an_installed_macos_build_makes_the_pre_flight_fail_naming_it(self, tmp_path, monkeypatch):
        root = tmp_path / "installed"
        monkeypatch.setenv("FUNSUITE_TARGETP_DIR", str(root))
        licensed_tools.install_package("targetp", make_targetp(tmp_path / "linux"), say=lambda _m: None)
        licensed_tools.record_choice("targetp", True, decided_by="test")
        installed_program = root / "targetp-2.0" / "bin" / "targetp"
        size = installed_program.stat().st_size  # same size: an installation made before T706 passes the size check
        installed_program.write_bytes((bytes.fromhex("cffaedfe") + b"\0" * size)[:size])
        health = targetp.check_targetp_health()
        assert health["ready"] is False and "load_check" not in health  # nothing is run: the header decides
        assert any("macOS (Mach-O) build" in error and "Linux x86-64 build" in error for error in health["errors"])


# --------------------------------------------------------------------------------------------------
# The pre-flight loads the program
# --------------------------------------------------------------------------------------------------


def write_program(path: Path, body: str) -> Path:
    path.write_text(f"#!{sys.executable}\nimport os, sys\n{body}")
    path.chmod(0o755)
    return path


class TestThePreFlightLoadsTheProgram:
    def test_a_program_that_prints_its_version_and_exits_1_or_0_loads(self, tmp_path):
        for status in (1, 0):
            program = write_program(tmp_path / f"targetp{status}", f"print('TargetP version 2.0 Linux x86_64')\nsys.exit({status})\n")
            check = targetp.load_check(program, limit=fresh_limit())
            assert check["ok"] is True and check["problem"] is None and check["returncode"] == status
            assert check["text"] == "TargetP version 2.0 Linux x86_64" and check["route"]["kind"] == "native"

    @pytest.mark.parametrize(
        "body, expected",
        [
            ("print('error while loading shared libraries: libtensorflow_framework.so.2: cannot open shared object file', file=sys.stderr)\nsys.exit(127)\n",
             r"exited with 127 and printed:\nerror while loading shared libraries: libtensorflow_framework\.so\.2"),
            ("print(\"dyld: segment '__DWARF' filesize exceeds vmsize\", file=sys.stderr)\nsys.exit(134)\n",
             r"exited with 134 \(signal 6, SIGABRT\) and printed:\ndyld: segment '__DWARF' filesize exceeds vmsize"),
            ("import signal\nos.kill(os.getpid(), signal.SIGKILL)\n", r"exited with -9 \(signal 9, SIGKILL\) and printed nothing"),
            ("sys.exit(137)\n", r"exited with 137 \(signal 9, SIGKILL\)"),
            ("print('TargetP version 2.0 Linux x86_64')\nsys.exit(2)\n", r"exited with 2 and printed:\nTargetP version 2.0 Linux x86_64"),
            ("sys.exit(0)\n", r"printed no 'TargetP version 2.0' text \(exit status 0\) \(it printed nothing\)"),
            ("print('usage: targetp -fasta <file>')\nsys.exit(1)\n", r"printed no 'TargetP version 2.0' text \(exit status 1\): usage: targetp -fasta"),
            ("print('TargetP version 1.1')\nsys.exit(1)\n", r"printed no 'TargetP version 2.0' text"),
        ],
    )
    def test_a_loader_error_a_signal_or_the_wrong_text_fails_the_check_naming_the_cause(self, tmp_path, body, expected):
        check = targetp.load_check(write_program(tmp_path / "targetp", body), limit=fresh_limit())
        assert check["ok"] is False and check["route"]["kind"] == "native"
        assert "natively" in check["problem"] and __import__("re").search(expected, check["problem"]), check["problem"]

    def test_a_program_that_cannot_start_and_one_past_its_limit_are_failures_not_exceptions(self, tmp_path):
        broken = tmp_path / "targetp"
        broken.write_text("#!/nonexistent/interpreter\n")
        broken.chmod(0o755)
        check = targetp.load_check(broken, limit=fresh_limit())
        assert check["ok"] is False and "could not be run natively" in check["problem"]
        slow = write_program(tmp_path / "slow", "import time\ntime.sleep(30)\n")
        check = targetp.load_check(slow, limit=TimeLimit.probe("a slow stand-in", 0.5))
        assert check["ok"] is False and "ToolTimeoutError" in check["problem"]

    def test_the_exit_causes_are_named_beyond_their_number(self):
        container = targetp.container_route("docker")
        assert targetp.exit_cause(-11) == " (signal 11, SIGSEGV)" and targetp.exit_cause(139) == " (signal 11, SIGSEGV)"
        assert targetp.exit_cause(1) == "" and targetp.exit_cause(None) == "" and targetp.exit_cause(127) == ""
        assert "the command was not found" in targetp.exit_cause(127, container) and "the engine failed" in targetp.exit_cause(125, container)

    def test_the_health_record_carries_the_check_and_a_program_that_does_not_load_makes_it_not_ready(self, installed, tmp_path, monkeypatch):
        health = targetp.check_targetp_health()
        assert health["ready"] is True and health["route"]["kind"] == "native" and health["load_check"]["ok"] is True
        assert [args for args in invocations(tmp_path) if args == ["-version"]] == [["-version"]]  # once per pre-flight
        assert "load_check" not in targetp.check_targetp_health(load=False)  # the callers that only need the copy skip the probe
        write_program(installed, "print('error while loading shared libraries: libtensorflow.so', file=sys.stderr)\nsys.exit(127)\n")
        size_before = len(installed.read_bytes())
        manifest = json.loads((installed.parents[2] / licensed_tools.MANIFEST_NAME).read_text())
        for record in manifest["files"]:
            if record["path"] == "targetp-2.0/bin/targetp":
                record["size"], record["sha256"] = size_before, licensed_tools.sha256_of(installed)
        (installed.parents[2] / licensed_tools.MANIFEST_NAME).write_text(json.dumps(manifest))
        health = targetp.check_targetp_health()
        assert health["ready"] is False and health["load_check"]["ok"] is False
        assert any("cannot run on this host" in e and "exited with 127" in e and "funsuite setup --tools targetp" in e for e in health["errors"])

    def test_the_check_runs_the_version_once_per_pre_flight_and_a_run_of_many_chunks_adds_none(self, installed, tmp_path, monkeypatch):
        proteins = _proteins()
        set_calls(tmp_path, monkeypatch, {proteins[SP_GENE]: "SP"})
        report = _run(_tree(tmp_path / "tree"), cpus=2)
        assert _runs(report)["TargetP"].status == "done"
        args = invocations(tmp_path)
        assert [a for a in args if a == ["-version"]] == [["-version"]]  # the annotator's describe: one load check
        assert sum(1 for a in args if a[0] == "-fasta") >= 1

    def test_a_tool_not_chosen_runs_nothing_at_all(self, tmp_path, program):
        assert targetp.check_targetp_health()["optional"] is True
        assert invocations(tmp_path) == []


# --------------------------------------------------------------------------------------------------
# The container route
# --------------------------------------------------------------------------------------------------


class TestTheRoute:
    def test_a_linux_x86_64_host_is_native_and_any_other_is_a_container_host(self, monkeypatch):
        from funsuite_bgc_np.interproscan_native import native_platform_problem

        monkeypatch.undo()  # the autouse stand-in of the route is not what is tested here
        monkeypatch.setattr("funsuite_bgc_np.targetp.native_platform_problem", lambda: None)
        assert targetp.host_route() == "native"
        monkeypatch.setattr("funsuite_bgc_np.targetp.native_platform_problem", lambda: native_platform_problem("darwin", "arm64"))
        assert targetp.host_route() == "container"
        monkeypatch.setattr("funsuite_bgc_np.targetp.native_platform_problem", lambda: native_platform_problem("linux", "aarch64"))
        assert targetp.host_route() == "container"

    def test_the_image_is_a_public_base_image_pinned_by_the_digest_of_its_index(self):
        assert targetp.TARGETP_IMAGE == "ubuntu:22.04" and targetp.TARGETP_IMAGE_DIGEST.startswith("sha256:") and len(targetp.TARGETP_IMAGE_DIGEST) == 71
        assert targetp.TARGETP_IMAGE_REFERENCE == f"ubuntu@{targetp.TARGETP_IMAGE_DIGEST}" and targetp.TARGETP_IMAGE_PLATFORM == "linux/amd64"
        assert targetp.TARGETP_CONTAINER_ENGINES == ("docker", "podman")  # Apptainer and SingularityCE need the image as a file: not used

    def test_no_engine_on_the_path_is_one_error_naming_both_the_cause_and_the_remedy(self, engines, monkeypatch, tmp_path):
        monkeypatch.setenv("PATH", str(tmp_path / "empty"))
        with pytest.raises(targetp.TargetPError) as caught:
            targetp.resolve_route()
        text = str(caught.value)
        assert "docker: 'docker' not found on PATH" in text and "podman: 'podman' not found on PATH" in text
        assert "install docker or put it on the PATH" in text and "funsuite setup --tools targetp" in text

    def test_an_engine_that_does_not_answer_and_one_without_the_image_are_told_apart(self, engines, monkeypatch):
        monkeypatch.setenv("T706_ENGINE_MODE", "down")
        with pytest.raises(targetp.TargetPError, match=r"docker: 'docker info' failed: Cannot connect to the Docker daemon"):
            targetp.resolve_route()
        monkeypatch.delenv("T706_ENGINE_MODE")
        with pytest.raises(targetp.TargetPError, match=r"docker: it does not hold the pinned image ubuntu@sha256:.*funsuite setup --tools targetp.*a run never pulls"):
            targetp.resolve_route()
        assert not [args for args in engine_log(engines) if args[0] in ("pull", "run")]  # a run never pulls

    def test_the_first_engine_that_holds_the_image_is_the_route_and_its_facts_are_the_engines_own(self, engines):
        pull(engines)
        route = targetp.resolve_route()
        assert route.kind == "container" and route.engine == "docker" and route.image == targetp.TARGETP_IMAGE_REFERENCE
        assert (route.image_digest, route.platform, route.engine_architecture, route.emulated, route.engine_cpus) == (DIGEST, "linux/amd64", "arm64", True, 4)
        assert targetp.TargetPRoute.from_record(route.record()) == route
        assert targetp.TargetPRoute.from_record(None).kind == "native"
        pull(engines, "podman")
        (engines / "docker.images").unlink()
        assert targetp.resolve_route().engine == "podman"  # docker answers without the image: the next engine

    def test_an_engine_on_an_amd64_machine_is_not_emulated_and_one_that_reports_nothing_says_so(self, engines, monkeypatch):
        pull(engines)
        monkeypatch.setattr(interproscan, "engine_architecture", lambda engine: "amd64")
        assert targetp.resolve_route().emulated is False
        monkeypatch.setattr(interproscan, "engine_architecture", lambda engine: None)
        assert targetp.resolve_route().emulated is None

    def test_the_engine_cpu_helper_reads_each_engines_own_template(self, engines, monkeypatch):
        monkeypatch.setattr(interproscan, "engine_cpus", ENGINE_CPUS)
        monkeypatch.setenv("T706_ENGINE_CPUS", "6")
        assert interproscan.engine_cpus("docker") == 6 and interproscan.engine_cpus("podman") == 6 and interproscan.engine_cpus("apptainer") is None
        info = [args for args in engine_log(engines, "docker") + engine_log(engines, "podman") if args[:1] == ["info"]]
        assert ["info", "--format", "{{.NCPU}}"] in info and ["info", "--format", "{{.Host.CPUs}}"] in info
        monkeypatch.setenv("T706_ENGINE_MODE", "down")
        assert interproscan.engine_cpus("docker") is None


class TestTheContainerCommand:
    def route(self, engine: str = "docker", cpus: int | None = 4) -> targetp.TargetPRoute:
        return targetp.TargetPRoute("container", engine, targetp.TARGETP_IMAGE_REFERENCE, DIGEST, "linux/amd64", "arm64", True, cpus)

    def test_it_is_isolated_pinned_limited_and_mounts_the_package_read_only(self, tmp_path):
        command = targetp.container_command(
            self.route(), package_dir=tmp_path / "targetp-2.0", work_dir=tmp_path / "scratch", name="n1", cpus=3, arguments=["-version"]
        )
        assert command[:2] == ["docker", "run"] and "--rm" in command and "--init" in command
        flags = dict(zip(command, command[1:], strict=False))
        assert flags["--network"] == "none" and flags["--platform"] == "linux/amd64" and flags["--cpus"] == "3" and flags["--name"] == "n1"
        assert flags["--tmpfs"] == "/tmp" and flags["--cap-drop"] == "ALL" and flags["--security-opt"] == "no-new-privileges" and "--read-only" in command
        if hasattr(os, "getuid"):
            assert flags["--user"] == f"{os.getuid()}:{os.getgid()}"
        assert f"{tmp_path / 'targetp-2.0'}:/pkg/targetp-2.0:ro" in command and f"{tmp_path / 'scratch'}:/work" in command
        for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
            assert f"{variable}=3" in command
        assert command[-3:] == [targetp.TARGETP_IMAGE_REFERENCE, "/pkg/targetp-2.0/bin/targetp", "-version"]
        assert not any("licen" in part for part in command)  # the licence file and the manifest beside targetp-2.0/ are not mounted

    def test_the_cpu_limit_is_clamped_to_the_engines_and_a_version_probe_mounts_no_scratch(self, tmp_path):
        command = targetp.container_command(self.route(cpus=2), package_dir=tmp_path, work_dir=None, name="n", cpus=8, arguments=["-version"])
        assert command[command.index("--cpus") + 1] == "2" and not any(part.endswith(":/work") for part in command)
        unknown = targetp.container_command(self.route(cpus=None), package_dir=tmp_path, work_dir=None, name="n", cpus=8, arguments=[])
        assert unknown[unknown.index("--cpus") + 1] == "8"

    def test_podman_gets_the_registry_prefix_and_no_user_flag(self, tmp_path):
        command = targetp.container_command(self.route("podman"), package_dir=tmp_path, work_dir=None, name="n", cpus=1, arguments=[])
        assert f"docker.io/{targetp.TARGETP_IMAGE_REFERENCE}" in command and "--user" not in command

    def test_the_tool_run_records_the_command_with_placeholders(self):
        words = targetp.command_words(self.route())
        assert words[:2] == ("docker", "run") and "<scratch>:/work" in words and "<cpus>" in words[words.index("--cpus") + 1]
        assert words[-9:] == ("/pkg/targetp-2.0/bin/targetp", "-fasta", "<chunk>", "-org", "non-pl", "-format", "short", "-tmp", "<tmp>", "-prefix", "<prefix>")[-9:]
        native = targetp.command_words(targetp.TargetPRoute("native"))
        assert native[0] == "<targetp>/targetp-2.0/bin/targetp" and native[1] == "-fasta"


class TestRunningInTheContainer:
    def test_the_summary_is_the_native_one_and_the_engine_was_asked_for_exactly_what_the_route_says(self, installed, engines, tmp_path, monkeypatch):
        proteins = _proteins()
        set_calls(tmp_path, monkeypatch, {"MKKLLAVVLLAAAGLAAAQ": "SP", "MLRAASRLAKAGGRAYSTA": "mTP"})
        native = targetp.run_targetp(PROTEINS, program=installed, limit=fresh_limit(), cpus=2)
        pull(engines)
        route = targetp.resolve_route()
        run = targetp.run_targetp(PROTEINS, program=installed, limit=fresh_limit(), cpus=2, route=route)
        assert run.summary == native.summary and [c.prediction for c in run.calls] == ["SP", "mTP", "noTP"] and run.route == route
        [launch] = runs_of(engines)
        assert launch[:2] == ["run", "--rm"] and "none" in launch and f"{installed.parents[1]}:/pkg/targetp-2.0:ro" in launch
        assert launch[launch.index("--cpus") + 1] == "2" and "OMP_NUM_THREADS=2" in launch
        tail = launch[launch.index(targetp.TARGETP_IMAGE_REFERENCE):]
        assert tail[1] == "/pkg/targetp-2.0/bin/targetp" and tail[2] == "-fasta" and tail[3] == "/work/proteins.fasta" and "/work/targetp" in tail and "/work/tmp" in tail
        scratch = Path(next(part for part in launch if part.endswith(":/work")).rsplit(":", 1)[0])
        assert not scratch.exists()  # removed with the run
        assert proteins and not any(args[0] == "pull" for args in engine_log(engines))

    def test_a_failing_container_run_is_a_loud_error_with_what_it_printed(self, installed, engines, tmp_path, monkeypatch):
        pull(engines)
        monkeypatch.setenv("T681_MODE", "crash")
        with pytest.raises(targetp.TargetPError, match=r"TargetP in the docker container exited with 2:\na stand-in error"):
            targetp.run_targetp(PROTEINS, program=installed, limit=fresh_limit(), route=targetp.resolve_route())

    def test_the_engines_own_failure_status_is_named(self, installed, engines, monkeypatch):
        pull(engines)
        route = targetp.resolve_route()
        monkeypatch.setattr(targetp, "run_process", lambda *args, **kwargs: type("R", (), {"returncode": 125, "stdout": "", "stderr": "docker: Error response from daemon: mounts denied"})())
        with pytest.raises(targetp.TargetPError, match=r"exited with 125 \(docker reports the engine failed\):\ndocker: Error response from daemon: mounts denied"):
            targetp.run_targetp(PROTEINS, program=installed, limit=fresh_limit(), route=route)

    def test_a_run_past_its_limit_removes_its_container_by_name(self, installed, engines, monkeypatch):
        pull(engines)
        route = targetp.resolve_route()
        monkeypatch.setenv("T706_ENGINE_MODE", "sleep")
        with pytest.raises(Exception, match="time limit|did not finish"):
            targetp.run_targetp(PROTEINS, program=installed, limit=TimeLimit.probe("a slow engine", 1), route=route)
        [launch] = runs_of(engines)
        name = launch[launch.index("--name") + 1]
        assert name.startswith("funsuite-targetp-") and ["rm", "-f", name] in engine_log(engines)

    def test_the_load_check_runs_the_version_in_the_container_and_judges_it_like_a_native_one(self, installed, engines):
        health = targetp.check_targetp_health()
        assert health["ready"] is False and "load_check" in health and health["load_check"]["route"] is None
        assert any("does not hold the pinned image" in e and "funsuite setup --tools targetp" in e for e in health["errors"])
        pull(engines)
        health = targetp.check_targetp_health()
        assert health["ready"] is True and health["route"]["kind"] == "container" and health["route"]["engine"] == "docker"
        [launch] = runs_of(engines)
        assert launch[-2:] == ["/pkg/targetp-2.0/bin/targetp", "-version"] and not any(part.endswith(":/work") for part in launch)
        assert health["load_check"]["text"].lower().startswith("targetp version 2.0") and health["load_check"]["returncode"] == 1

    def test_a_program_the_container_cannot_start_fails_the_pre_flight_with_the_engines_words(self, installed, engines):
        pull(engines)
        write_program(installed, "print('exec /pkg/targetp-2.0/bin/targetp: exec format error', file=sys.stderr)\nsys.exit(126)\n")
        manifest_path = installed.parents[2] / licensed_tools.MANIFEST_NAME
        manifest = json.loads(manifest_path.read_text())
        for record in manifest["files"]:
            if record["path"] == "targetp-2.0/bin/targetp":
                record["size"], record["sha256"] = installed.stat().st_size, licensed_tools.sha256_of(installed)
        manifest_path.write_text(json.dumps(manifest))
        health = targetp.check_targetp_health()
        assert health["ready"] is False
        assert any("in the docker container exited with 126 (docker reports the command cannot be invoked)" in e and "exec format error" in e for e in health["errors"])


class TestSetupPullsTheImageAndARunNever:
    def test_the_container_route_pulls_the_pinned_image_once_and_says_so(self, program, engines, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TARGETP_DIR", str(tmp_path / "installed"))
        said: list[str] = []
        targetp.bootstrap_targetp(program.parents[2], say=said.append)
        pulls = [args for args in engine_log(engines) if args[0] == "pull"]
        assert pulls == [["pull", "--platform", "linux/amd64", targetp.TARGETP_IMAGE_REFERENCE]]
        assert any("pulling the container image it runs in" in line for line in said) and any("runs the Linux build in a linux/amd64 container (docker" in line for line in said)
        said.clear()
        targetp.bootstrap_targetp(program.parents[2], say=said.append)
        assert len([args for args in engine_log(engines) if args[0] == "pull"]) == 1 and any("nothing pulled" in line for line in said)

    def test_a_linux_x86_64_host_installs_the_package_and_touches_no_engine(self, program, engines, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TARGETP_DIR", str(tmp_path / "installed"))
        monkeypatch.setattr(targetp, "host_route", lambda: targetp.ROUTE_NATIVE)
        said: list[str] = []
        targetp.bootstrap_targetp(program.parents[2], say=said.append)
        assert engine_log(engines) == [] and any("runs natively (no container, no image)" in line for line in said)

    def test_the_engine_interproscan_pulled_with_is_preferred_and_a_host_with_none_fails_naming_the_remedy(self, engines, monkeypatch, tmp_path):
        monkeypatch.setattr(interproscan, "interproscan_install_record", lambda _dir: {"container_engine": "podman"})
        assert targetp.setup_engine() == "podman"
        monkeypatch.setattr(interproscan, "interproscan_install_record", lambda _dir: {"container_engine": "apptainer"})
        assert targetp.setup_engine() == "docker"  # Apptainer runs images as files: not a TargetP engine
        monkeypatch.setenv("PATH", str(tmp_path / "empty"))
        with pytest.raises(targetp.TargetPError, match=r"no container engine answers: docker: 'docker' not found on PATH.*install docker or put it on the PATH"):
            targetp.setup_engine()

    def test_a_failed_pull_and_an_image_at_another_digest_are_refused(self, engines, monkeypatch):
        monkeypatch.setenv("T706_ENGINE_MODE", "pullfail")
        with pytest.raises(targetp.TargetPError, match=r"pull --platform linux/amd64 ubuntu@sha256:.* failed \(exit status 1\)"):
            targetp.pull_image("docker", say=lambda _m: None)
        monkeypatch.setenv("T706_ENGINE_MODE", "wrongdigest")
        with pytest.raises(targetp.TargetPError, match=r"does not hold ubuntu@sha256:.* after the pull"):
            targetp.pull_image("docker", say=lambda _m: None)

    def test_setup_wires_the_step_to_this_bootstrap(self):
        import inspect

        from funsuite_bgc_np import setup_tools

        assert "bootstrap_targetp(source_from(name, package)" in inspect.getsource(setup_tools)


# --------------------------------------------------------------------------------------------------
# The annotator on the container route
# --------------------------------------------------------------------------------------------------


@pytest.fixture
def container_setup(program, installed, engines, tmp_path, monkeypatch):
    """TargetP chosen on a container host: the stand-in package installed, the image pulled; the stand-in calls ``SP_GENE`` SP and ``MTP_GENE`` mTP."""
    proteins = _proteins()
    set_calls(tmp_path, monkeypatch, {proteins[SP_GENE]: "SP", proteins[MTP_GENE]: "mTP"})
    pull(engines)
    return engines


class TestTheAnnotatorOnTheContainerRoute:
    def test_the_rows_the_cache_key_and_the_summary_are_the_native_ones_and_the_route_is_recorded(self, container_setup, tmp_path, monkeypatch):
        sample = _tree(tmp_path / "container")
        report = _run(sample)
        rows = [(r["locus_tag"], r["feature_id"], r["score"]) for r in _rows(sample, tool="TargetP")]
        assert rows == [(SP_GENE, "TargetP:SP", "0.97")]
        summary = _summary(report)["targetp"]
        assert summary["route"]["kind"] == "container" and summary["route"]["engine"] == "docker" and summary["route"]["image_digest"] == DIGEST
        assert summary["route"]["emulated"] is True and summary["chunks_by_route"] == {"container": 1}
        assert summary["version_output"]["returncode"] == 1 and summary["calls"] == {"noTP": 5, "SP": 1, "mTP": 1}
        run = _runs(report)["TargetP"]
        assert run.status == "done" and run.command[:2] == ["docker", "run"] and run.command[-1] == "<prefix>"
        [kept] = list((sample / step_reports.BGC_ANNOTATE_RAW_DIR / "localization").glob("*/targetp_run.json"))
        assert json.loads(kept.read_text())["route"]["engine"] == "docker"
        # the same tree annotated natively: the same rows and the same cache key (the route is not in it)
        monkeypatch.setattr(targetp, "host_route", lambda: targetp.ROUTE_NATIVE)
        native_sample = _tree(tmp_path / "native")
        native_report = _run(native_sample)
        assert [(r["locus_tag"], r["feature_id"], r["score"]) for r in _rows(native_sample, tool="TargetP")] == rows
        assert native_report.metadata["cache"]["localization"]["cache_key"] == report.metadata["cache"]["localization"]["cache_key"]
        native_summary = _summary(native_report)["targetp"]
        assert native_summary["route"]["kind"] == "native" and native_summary["chunks_by_route"] == {"native": 1}

    def test_a_rerun_is_served_from_the_cache_and_a_changed_route_runs_nothing_again(self, container_setup, tmp_path, monkeypatch):
        sample = _tree(tmp_path / "tree")
        _run(sample)
        assert len(runs_of(container_setup)) == 2  # the load check of describe, then the one chunk
        monkeypatch.setattr(targetp, "host_route", lambda: targetp.ROUTE_NATIVE)
        report = _run(sample)
        summary = _summary(report)["targetp"]
        assert (summary["proteins_predicted_now"], summary["proteins_from_cache"], summary["process_runs"]) == (0, 7, 0)
        assert summary["route"]["kind"] == "native" and summary["chunks_by_route"] == {"container": 1}  # the cached chunk was made in the container

    def test_a_chunk_cached_before_the_route_was_recorded_is_counted_as_not_recorded(self, container_setup, tmp_path):
        sample = _tree(tmp_path / "tree")
        _run(sample)
        for kept in (sample / step_reports.BGC_ANNOTATE_RAW_DIR / "localization").glob("*/targetp_run.json"):
            kept.unlink()
        assert _summary(_run(sample))["targetp"]["chunks_by_route"] == {"not recorded": 1}

    def test_a_host_whose_engine_is_down_stops_the_annotator_before_any_chunk_and_names_the_cause(self, container_setup, tmp_path, monkeypatch):
        monkeypatch.setenv("T706_ENGINE_MODE", "down")
        with pytest.raises(RuntimeError, match=r"was chosen at setup but is not ready: .*cannot run on this host.*docker: 'docker info' failed"):
            localization.targetp_setup()
        assert not [a for a in engine_log(container_setup) if a[0] == "run"]


def test_the_stand_in_setup_keeps_working_without_a_route(program, tmp_path, monkeypatch):
    """A ``TargetPSetup`` made by hand (no route) runs natively, as every setup did before T706."""
    set_calls(tmp_path, monkeypatch, {_proteins()[SP_GENE]: "SP"})
    setup = TargetPSetup(installed=True, root=tmp_path, program=program, version="2.0", manifest_sha256="b" * 64)
    monkeypatch.setattr(localization, "targetp_setup", lambda limit=None: setup)
    summary = _summary(_run(_tree(tmp_path / "tree")))["targetp"]
    assert summary["route"]["kind"] == "native" and summary["chunks_by_route"] == {"native": 1}
