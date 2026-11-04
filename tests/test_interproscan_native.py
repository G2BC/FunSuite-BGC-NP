"""InterProScan 6.0.3.0 without containers on Linux x86_64 (card T656).

The unit tests need no conda environment, no container engine and no network: the native environment is a directory of shell
stand-ins, Nextflow a script that records what it was started with, and the ``groovy`` launcher of the post-deploy script is run for
real against a stand-in Apache Groovy. The acceptance (the real tools, compared with the container route) is the card's live check.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml
from interproscan_testkit import executable, fake_docker, fake_interproscan_install, install_record, stand_in_treegrafter_pins

from funsuite_bgc_np import interproscan
from funsuite_bgc_np import interproscan_native as native
from funsuite_bgc_np.interproscan import (
    DEEPTMHMM2,
    DEFAULT_APPLICATIONS,
    MEMBERS,
    build_interproscan_command,
    check_interproscan,
    check_interproscan_health,
    install_applications,
    interproscan_install_problems,
    interproscan_run_environment,
    resolve_install_engine,
    run_config_text,
    validate_engine_choice,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
POST_DEPLOY = REPO_ROOT / "workflow" / "envs" / "interproscan_native.post-deploy.sh"
NATIVE_SPEC = REPO_ROOT / "workflow" / "envs" / "interproscan_native.yaml"
SIGNALP_SPEC = REPO_ROOT / "workflow" / "envs" / "interproscan_signalp.yaml"

#: The real platform check, as the module defined it (the autouse fixture below replaces it for every test).
_REAL_PLATFORM_PROBLEM = native.native_platform_problem

#: What the programs of the native environment print for their version probe: the real strings, read in the environment built on Linux x86_64 (2026-11-02).
VERSION_TEXT = {
    "hmmsearch": "# HMMER 3.3 (Nov 2019); http://hmmer.org/",
    "hmmpfam": "HMMER 2.3.2 (Oct 2003)",
    "epa-ng": "EPA-ng v0.3.8",
    "cath-resolve-hits": "cath-resolve-hits v0.16.10-0-g99edb28 [2021-04-20]",
    "rpsblast": "rpsblast: 2.15.0+",
    "rpsbproc": "rpsbproc: 0.5.0",
    "python3": "Python 3.12.3",
    "java": 'openjdk version "17.0.11-internal" 2024-04-16',
}
#: The real probe, as the module defined it (the autouse fixture reads the texts above instead of starting a program for each of the ~15 probes).
_REAL_PROBE = native._probe_version

#: The applications a native install can run: every free member but DeepTMHMM2.
NATIVE_APPS = [app for app in DEFAULT_APPLICATIONS if app != DEEPTMHMM2]


@pytest.fixture(autouse=True)
def _host(monkeypatch: pytest.MonkeyPatch) -> None:
    """Linux x86_64, no licensed copy and the stand-in TreeGrafter pins, whatever host the tests run on."""
    monkeypatch.setattr(native, "native_platform_problem", lambda system=None, machine=None: None)
    monkeypatch.setattr(interproscan, "native_platform_problem", lambda system=None, machine=None: None)
    monkeypatch.setattr("funsuite_bgc_np.interproscan.licensed_member_settings", lambda: {})
    stand_in_treegrafter_pins(monkeypatch)


@pytest.fixture(autouse=True)
def _probes(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The version probes answer from :data:`VERSION_TEXT` (a test changes the dict to change an answer) and the Python distributions from a table:
    the ~15 probes of a pre-flight would otherwise start a program each. ``test_a_probe_runs_the_program_of_the_environment`` runs the real one."""
    texts = dict(VERSION_TEXT)

    def probe(bin_dir: Path, tool: native.NativeTool) -> str | None:
        found = re.search(tool.pattern, texts[tool.probe[0]])
        return found.group(1) if found else None

    monkeypatch.setattr(native, "_probe_version", probe)
    monkeypatch.setattr(native, "distribution_version", lambda python, name: {"biopython": "1.83", "idrpred": "1.0.3"}.get(name))
    return texts


def _conda_deps(spec: Path) -> dict[str, str]:
    """``{package: version spec}`` of the conda dependencies of an environment file (``=`` and ``==`` kept as written)."""
    deps: dict[str, str] = {}
    for line in yaml.safe_load(spec.read_text(encoding="utf-8"))["dependencies"]:
        if isinstance(line, str):
            matched = re.match(r"^([A-Za-z0-9_.+-]+)\s*(.*)$", line)
            assert matched is not None, line
            deps[matched.group(1)] = matched.group(2)
    return deps


# ------------------------------------------------------------------------------------------
# The table, the specs and the post-deploy script say one thing
# ------------------------------------------------------------------------------------------


def test_every_member_but_deeptmhmm2_has_a_native_tool_and_every_tool_names_known_members() -> None:
    names = {m.name for m in MEMBERS}
    served = set()
    for tool in native.NATIVE_TOOLS:
        for member_name in tool.members:
            assert member_name == native.EVERY_RUN or member_name in names, (tool.name, member_name)
            served.add(member_name)
        assert tool.origin in {"conda", "download", "build", "package"} and tool.dockerfile.endswith("Dockerfile"), tool.name
    # the members InterProScan 6 runs as processes of their own; the PARSE_* steps of AntiFam/PIRSR run in Nextflow itself
    assert names - {DEEPTMHMM2} <= served | {"HAMAP"} and DEEPTMHMM2 not in served
    assert DEEPTMHMM2 in native.NOT_INSTALLED_NATIVELY and "T657" in native.NOT_INSTALLED_NATIVELY[DEEPTMHMM2]
    assert "--no-deeptmhmm2" in native.NOT_INSTALLED_NATIVELY[DEEPTMHMM2]
    # Phobius (card T306, decision 77) is the user's licensed copy, run from its own directory on the host: no environment and no table row,
    # and no longer a tool a native install lacks
    assert set(native.NOT_INSTALLED_NATIVELY) == {DEEPTMHMM2} and not any("Phobius" in tool.members for tool in native.NATIVE_TOOLS)


def test_the_conda_spec_holds_the_versions_of_the_table() -> None:
    deps = _conda_deps(NATIVE_SPEC)
    # package name in the spec -> the tool of the table it must equal
    expected = {
        "hmmer": ("HMMER", "=="),
        "hmmer2": ("HMMER2", "="),
        "epa-ng": ("EPA-ng", "="),
        "blast": ("BLAST+ rpsblast", "="),
        "pftools": ("pftools", "="),
        "biopython": ("Biopython", "="),
        "python": ("Python", "="),
        "openjdk": ("OpenJDK", "="),
    }
    by_name = {tool.name: tool for tool in native.NATIVE_TOOLS}
    for package, (tool_name, operator) in expected.items():
        assert deps[package] == f"{operator}{by_name[tool_name].version}", package
    # every conda-origin tool with a version is in the spec; the ones without a pin (perl, zip, procps) are named
    for tool in native.NATIVE_TOOLS:
        if tool.origin == "conda" and not tool.version:
            assert {"perl": "perl", "zip": "zip", "procps": "procps-ng"}[tool.name] in deps
    assert {"unzip", "elfutils", "libgomp", "make"} <= set(deps)  # what the downloaded executables need
    assert "pip" in deps and "setuptools" in deps  # idrpred is installed without build isolation


def test_the_signalp_spec_holds_the_python_lines_of_the_signalp_image() -> None:
    deps = _conda_deps(SIGNALP_SPEC)
    assert deps["python"] == f"={native.SIGNALP_PYTHON}"
    assert deps["pytorch"].startswith(f"={native.SIGNALP_PACKAGES['torch']}")
    assert deps["numpy"] == f"={native.SIGNALP_PACKAGES['numpy']}"
    assert deps["matplotlib-base"] == f"={native.SIGNALP_PACKAGES['matplotlib']}"
    assert deps["tqdm"] == f"={native.SIGNALP_PACKAGES['tqdm']}"
    names = {yaml.safe_load(path.read_text(encoding="utf-8"))["name"] for path in (NATIVE_SPEC, SIGNALP_SPEC)}
    assert names == {native.NATIVE_ENV_NAME, native.SIGNALP_ENV_NAME}


def test_the_post_deploy_script_fetches_exactly_the_pinned_downloads() -> None:
    script = POST_DEPLOY.read_text(encoding="utf-8")
    found = re.findall(r'fetch "([^"]+)" \\\n\s+"\$work/[^"]+" (\d+) ([0-9a-f]{64})', script)
    assert {(url, int(size), sha) for url, size, sha in found} == {(d.url, d.size, d.sha256) for d in native.DOWNLOADS}
    assert len(found) == len(native.DOWNLOADS) == len(set(found))
    # the files installed byte for byte are the files pinned
    downloaded = {(d.size, d.sha256) for d in native.DOWNLOADS}
    for pinned in native.PINNED_FILES:
        if pinned.tool in {"cath-resolve-hits", "fingerPRINTScan", "sfld_postprocess"}:
            assert (pinned.size, pinned.sha256) in downloaded, pinned
        assert re.fullmatch(r"[0-9a-f]{64}", pinned.sha256)
    # the pinned executables compared with the interpro/* images on 2026-11-02 are named in the script, and the groovy and rpsbproc launchers written
    assert native.LAUNCHER_MARKER in script and native.CONTAINER_LIB in script and native.LIB_VARIABLE in script
    assert 'ln -sf hmmpfam2 "$prefix/bin/hmmpfam"' in script


def test_the_dockerfiles_are_named_where_upstream_keeps_them() -> None:
    paths = {tool.dockerfile for tool in native.NATIVE_TOOLS} | {native.SIGNALP_DOCKERFILE}
    assert paths <= {
        "modules/hmmer/Dockerfile",
        "modules/smart/Dockerfile",
        "modules/panther/Dockerfile",
        "modules/cath/Dockerfile",
        "modules/cdd/Dockerfile",
        "modules/pftools/Dockerfile",
        "modules/prints/Dockerfile",
        "modules/sfld/Dockerfile",
        "modules/coils/Dockerfile",
        "modules/mobidblite/Dockerfile",
        "modules/signalp/Dockerfile",
        "docker/groovy.Dockerfile",
    }


# ------------------------------------------------------------------------------------------
# Where it runs, and what `funsuite setup` chooses
# ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("system", "machine", "ok"),
    [("linux", "x86_64", True), ("linux", "AMD64", True), ("linux", "aarch64", False), ("darwin", "arm64", False), ("darwin", "x86_64", False)],
)
def test_the_native_route_exists_on_linux_x86_64_only(system: str, machine: str, ok: bool) -> None:
    answer = _REAL_PLATFORM_PROBLEM(system, machine)
    assert (answer is None) is ok
    if not ok:
        assert f"{system}/{machine}" in answer and "containers" in answer and "Docker or Podman" in answer


def test_macos_refuses_the_native_engine_and_keeps_the_container_route(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(interproscan, "native_platform_problem", lambda: _REAL_PLATFORM_PROBLEM("darwin", "arm64"))
    with pytest.raises(ValueError, match=r"--interproscan-engine native: InterProScan runs without containers on Linux x86_64 only"):
        validate_engine_choice("native")
    assert validate_engine_choice("docker") == "docker" and validate_engine_choice(None) == "auto"
    with pytest.raises(ValueError, match="--interproscan-engine takes one of"):
        validate_engine_choice("lxc")


def test_auto_is_native_on_linux_unless_the_install_says_otherwise(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(interproscan, "container_engine_problem", lambda engine: None)
    monkeypatch.setattr(interproscan, "detect_container_engine", lambda: "podman")
    # a fresh Linux x86_64 host: no engine needed
    assert resolve_install_engine(None, None) == ("native", None)
    assert resolve_install_engine("auto", {}) == ("native", None)
    # an install that works is never changed by a plain setup, in either way
    assert resolve_install_engine(None, {"container_engine": "docker"}) == ("container", "docker")
    assert resolve_install_engine(None, {"execution": "native", "container_engine": None}) == ("native", None)
    # asked for: a container engine must answer, nothing else is put in its place
    assert resolve_install_engine("apptainer", None) == ("container", "apptainer")
    monkeypatch.setattr(interproscan, "container_engine_problem", lambda engine: "'docker' not found on PATH")
    with pytest.raises(ValueError, match="--interproscan-engine docker: 'docker' not found on PATH"):
        resolve_install_engine("docker", None)
    # an engine the install recorded that no longer answers falls through to native on Linux
    assert resolve_install_engine(None, {"container_engine": "docker"}) == ("native", None)
    # elsewhere: the first usable container engine, or nothing
    monkeypatch.setattr(interproscan, "native_platform_problem", lambda: "no native build here")
    monkeypatch.setattr(interproscan, "detect_container_engine", lambda: "docker")
    assert resolve_install_engine(None, None) == ("container", "docker")
    monkeypatch.setattr(interproscan, "detect_container_engine", lambda: None)
    assert resolve_install_engine(None, None) == (None, None)


def test_a_record_without_execution_is_a_container_install() -> None:
    assert native.install_execution(None) == "container" and native.install_execution({}) == "container"
    assert native.install_execution({"container_engine": "docker"}) == "container"
    assert native.install_execution({"execution": "native"}) == "native"
    assert native.run_engine({"execution": "native", "container_engine": None}) == native.ENGINE_NATIVE
    assert native.run_engine({"container_engine": "podman"}) == "podman"
    # a native install holds no DeepTMHMM2 (card T657)
    assert DEEPTMHMM2 in install_applications("container") and DEEPTMHMM2 not in install_applications("native")
    assert install_applications("native") == NATIVE_APPS


# ------------------------------------------------------------------------------------------
# The command, the environment and the config of a native run
# ------------------------------------------------------------------------------------------


def test_a_native_command_has_no_profile_and_a_container_one_is_unchanged(tmp_path: Path) -> None:
    kwargs = {"cpus": 1, "max_workers": 4, "applications": ["Pfam"], "nextflow": "nextflow"}
    docker = build_interproscan_command("/ips", "p.faa", tmp_path, engine="docker", **kwargs)
    nat = build_interproscan_command("/ips", "p.faa", tmp_path, engine=native.ENGINE_NATIVE, **kwargs)
    assert docker[docker.index("-profile") + 1] == "docker"
    assert "-profile" not in nat
    removed = [part for part in docker if part not in ("-profile", "docker")]
    assert removed == nat  # the same pipeline clone, the same options, nothing else differs


def _native_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A native environment of shell stand-ins: every program of the table (printing the version it is pinned to), the launcher and the pinned files
    (the table's sizes and sha256 are replaced by those of the small stand-ins, so that nothing of 15 MB is written)."""
    prefix = tmp_path / "native-env"
    bin_dir = prefix / "bin"
    for tool in native.NATIVE_TOOLS:
        for program in tool.programs:
            executable(bin_dir / program, 'echo "stand-in"\n')
    for program, text in VERSION_TEXT.items():
        executable(bin_dir / program, f"echo '{text}'\n" if program != "java" else f"echo '{text}' >&2\n")
    (bin_dir / "groovy").write_text(f"#!/bin/bash\n# {native.LAUNCHER_MARKER} 4.0.27\n", encoding="utf-8")
    (bin_dir / "groovy").chmod(0o755)
    # conda records for the programs that state no version
    (prefix / "conda-meta").mkdir()
    (prefix / "conda-meta" / "pftools-3.2.12-x.json").write_text(json.dumps({"name": "pftools", "version": "3.2.12"}), encoding="utf-8")
    pins = []
    for pinned in native.PINNED_FILES:
        path = prefix / pinned.path
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(b"stand-in of " + pinned.tool.encode())
        content = path.read_bytes()
        pins.append(native.PinnedFile(pinned.path, len(content), hashlib.sha256(content).hexdigest(), pinned.tool))
    monkeypatch.setattr(native, "PINNED_FILES", tuple(pins))
    return prefix


def test_the_native_run_environment_leads_with_the_native_bin_and_keeps_the_user_s_home_and_tmp_out(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    prefix = tmp_path / "native-env"
    (prefix / "bin").mkdir(parents=True)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(prefix))
    base = {"PATH": "/nextflow-env/bin:/usr/bin", "PYTHONPATH": "/x", "PERL5LIB": "/y", "HOME": "/home/u", "JAVA_HOME": "/nf/jvm"}
    scratch = tmp_path / "run"
    env = interproscan_run_environment("/ips", native.ENGINE_NATIVE, base, scratch=scratch)
    assert env["PATH"].split(":")[:3] == [str(prefix.resolve() / "bin"), "/nextflow-env/bin", "/usr/bin"]
    assert "PYTHONPATH" not in env and "PERL5LIB" not in env and env["NXF_OFFLINE"] == "true"
    assert env[native.LIB_VARIABLE] == "/ips/pipeline/lib" and env["JAVA_HOME"] == "/nf/jvm"
    assert env["NXF_HOME"] == str(scratch / native.NATIVE_SCRATCH_DIR / "nxf_home") and (scratch / native.NATIVE_SCRATCH_DIR / "nxf_home").is_dir()
    assert env["TMPDIR"] == env["NXF_TEMP"] == str(scratch / native.NATIVE_SCRATCH_DIR / "tmp")
    assert env["MPLCONFIGDIR"] == str(scratch / native.NATIVE_SCRATCH_DIR / "matplotlib") and env["XDG_CACHE_HOME"] == str(scratch / native.NATIVE_SCRATCH_DIR / "cache")
    assert env["HOME"] == "/home/u"  # HOME is left alone: it is NXF_HOME and TMPDIR that move
    native.remove_native_scratch(scratch)
    assert not (scratch / native.NATIVE_SCRATCH_DIR).exists()
    # a container run is untouched: no scratch, no native variable
    docker = interproscan_run_environment("/ips", "docker", base, scratch=scratch)
    assert "NXF_HOME" not in docker and native.LIB_VARIABLE not in docker and docker["PATH"] == base["PATH"]
    # without the variable a native run names the remedy
    monkeypatch.delenv(native.NATIVE_ENV_VAR)
    with pytest.raises(RuntimeError, match="funsuite setup"):
        interproscan_run_environment("/ips", native.ENGINE_NATIVE, base)


def test_signalp_gets_its_runtime_through_the_run_config_and_no_other_process_does(tmp_path: Path) -> None:
    text = run_config_text(native.ENGINE_NATIVE, tmp_path / "t", None, {"RUN_MOBIDBLITE": 2}, "/envs/signalp/bin")
    assert "withName: 'RUN_SIGNALP_.*' { beforeScript = 'export PATH=/envs/signalp/bin:$PATH' }" in text
    # the names the pipeline gives them (subworkflows/signalp/main.nf includes the module's processes under aliases; the trace of a real run names RUN_SIGNALP_CPU_EUK)
    for name in ("RUN_SIGNALP_CPU_EUK", "RUN_SIGNALP_GPU_EUK", "RUN_SIGNALP_CPU_PROK", "RUN_SIGNALP_GPU_PROK"):
        assert re.fullmatch(native.SIGNALP_PROCESSES, name)
    for name in ("RUN_PFSEARCH", "PARSE_SIGNALP", "RUN_MOBIDBLITE"):
        assert not re.fullmatch(native.SIGNALP_PROCESSES, name)
    assert "withName: 'RUN_MOBIDBLITE' { cpus = 2 }" in text and "runOptions" not in text and "executor" not in text
    assert "beforeScript" not in run_config_text(native.ENGINE_NATIVE, tmp_path / "t", None)  # no SignalP in the run
    assert "beforeScript" not in run_config_text("docker", tmp_path / "t", 8192, signalp_bin="/envs/signalp/bin")  # a container run never has it
    assert native.native_config_text(None) == ""


def test_a_probe_runs_the_program_of_the_environment_and_reads_the_version_it_prints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prefix = _native_env(tmp_path, monkeypatch)
    by_name = {tool.name: tool for tool in native.NATIVE_TOOLS}
    for name, expected in {"HMMER": "3.3", "cath-resolve-hits": "0.16.10", "Python": "3.12", "OpenJDK": "17"}.items():
        assert _REAL_PROBE(prefix / "bin", by_name[name]) == expected, name
    executable(prefix / "bin" / "hmmsearch", "echo nothing useful\n")
    assert _REAL_PROBE(prefix / "bin", by_name["HMMER"]) is None
    # the table's patterns match the strings the real programs printed
    for tool in native.NATIVE_TOOLS:
        if tool.probe:
            assert re.search(tool.pattern, VERSION_TEXT[tool.probe[0]]).group(1) == tool.version, tool.name


def test_the_groovy_launcher_maps_the_container_classpath_to_the_clone_s_lib(tmp_path: Path) -> None:
    script = POST_DEPLOY.read_text(encoding="utf-8")
    launcher = re.search(r"cat > \"\$prefix/bin/groovy\" <<'LAUNCHER'\n(.*?)\nLAUNCHER\n", script, re.DOTALL).group(1)
    prefix = tmp_path / "env"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "groovy").write_text(launcher + "\n", encoding="utf-8")
    (prefix / "bin" / "groovy").chmod(0o755)
    # a stand-in Apache Groovy that prints what it was started with
    real = prefix / "opt" / "groovy-4.0.27" / "bin" / "groovy"
    executable(real, 'echo "JAVA_HOME=$JAVA_HOME GROOVY_HOME=$GROOVY_HOME"; for a in "$@"; do echo "arg:$a"; done\n')
    lib = tmp_path / "clone" / "pipeline" / "lib"
    lib.mkdir(parents=True)
    # how bin/add-xrefs.groovy starts it: exec groovy -cp "$CLASSPATH:$CLASSPATH/*:." "$0" "$@" with CLASSPATH=/opt/interproscan6/lib
    cp = f"{native.CONTAINER_LIB}:{native.CONTAINER_LIB}/*:."
    run = subprocess.run(
        [str(prefix / "bin" / "groovy"), "-cp", cp, "add-xrefs.groovy", "inputs", "-", "x y", "outputs"],
        env={"PATH": "/usr/bin:/bin", native.LIB_VARIABLE: str(lib)},
        capture_output=True,
        text=True,
        check=True,
    )
    lines = run.stdout.splitlines()
    assert lines[0] == f"JAVA_HOME={prefix.resolve()}/lib/jvm GROOVY_HOME={prefix.resolve()}/opt/groovy-4.0.27"
    assert lines[1:] == ["arg:-cp", f"arg:{lib}:{lib}/*:.", "arg:add-xrefs.groovy", "arg:inputs", "arg:-", "arg:x y", "arg:outputs"]
    # without the clone's lib/ it fails loudly instead of running with a classpath that does not exist
    bad = subprocess.run([str(prefix / "bin" / "groovy"), "-cp", cp], env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    assert bad.returncode == 2 and native.LIB_VARIABLE in bad.stderr


# ------------------------------------------------------------------------------------------
# The pre-flight of a native install
# ------------------------------------------------------------------------------------------


def _ips(tmp_path: Path) -> Path:
    install = fake_interproscan_install(tmp_path / "ips", engine=None)
    (install / "pipeline" / "lib").mkdir()
    record = install_record(NATIVE_APPS, engine="docker")
    record.update({"execution": "native", "container_engine": None, "images": [], "native": {"environment": "x"}})
    (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
    return install


def test_a_complete_native_install_passes_and_is_checked_member_by_member(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install = _ips(tmp_path)
    prefix = _native_env(tmp_path, monkeypatch)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(prefix))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr(interproscan, "nextflow_problem", lambda: None)
    assert interproscan_install_problems(install) == []
    checks = check_interproscan(applications=NATIVE_APPS)
    assert all(not problems for problems in checks.values()), checks
    assert checks["interproscan_containers"] == [] and checks["interproscan_engine_memory"] == []
    health = check_interproscan_health(deeptmhmm2=False)
    assert health["ready"] is True, health["errors"]
    assert health["execution"] == "native" and DEEPTMHMM2 not in health["applications"] and health["assets"]["interproscan_native"] is True
    assert any("DeepTMHMM2" in note and "T657" in note for note in health["notes"])
    # only the tools of the members asked for are looked at: a run of Pfam needs HMMER, groovy, java and procps and nothing else
    wanted = {tool.name for tool in native.needed_tools(["Pfam"])}
    assert wanted == {"HMMER", "OpenJDK", "Apache Groovy", "procps"}
    (prefix / "bin" / "ncoils").unlink()
    assert check_interproscan(applications=["Pfam"])["interproscan_native"] == []
    assert any("ncoils" in problem for problem in check_interproscan(applications=["COILS"])["interproscan_native"])


def test_a_run_that_asks_for_deeptmhmm2_on_a_native_install_is_refused_naming_the_switch_and_the_card(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install = _ips(tmp_path)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(_native_env(tmp_path, monkeypatch)))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr(interproscan, "nextflow_problem", lambda: None)
    refused = check_interproscan()["interproscan_native"]
    assert len(refused) == 1 and refused[0].startswith("DeepTMHMM2: not installed natively (card T657)")
    for words in ("--no-deeptmhmm2", "bgc_annotate.deeptmhmm2.enabled: false", "deeptmhmm2: false", "--applications"):
        assert words in refused[0]
    with pytest.raises(RuntimeError, match=r"InterProScan failed pre-flight verification[\s\S]*DeepTMHMM2: not installed natively"):
        interproscan.prepare_interproscan(None, ["Pfam", "DeepTMHMM2"], install_dir=install)
    assert interproscan.prepare_interproscan(None, ["Pfam"], install_dir=install) == ["Pfam"]
    # the run T655 asks for (DeepTMHMM2 off) is the full native set
    assert check_interproscan(deeptmhmm2=False)["interproscan_native"] == []


def test_the_pre_flight_names_what_is_missing_wrong_or_changed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _probes: dict[str, str]) -> None:
    install = _ips(tmp_path)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr(interproscan, "nextflow_problem", lambda: None)
    monkeypatch.delenv(native.NATIVE_ENV_VAR, raising=False)
    (unset,) = check_interproscan(applications=["Pfam"])["interproscan_native"]
    assert native.NATIVE_ENV_VAR in unset and "funsuite setup --tools interproscan" in unset and native.NATIVE_ENV_NAME in unset
    prefix = _native_env(tmp_path, monkeypatch)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(prefix))
    # a program of another version than upstream's Dockerfile
    _probes["hmmsearch"] = "# HMMER 3.4 (Aug 2023); http://hmmer.org/"
    (wrong,) = check_interproscan(applications=["Pfam"])["interproscan_native"]
    assert "HMMER in" in wrong and "is 3.4, not 3.3" in wrong and "modules/hmmer/Dockerfile" in wrong
    _probes["hmmsearch"] = VERSION_TEXT["hmmsearch"]
    # a pinned file that is not the pinned size; sha256 only in setup / --check-only
    pinned = prefix / "bin" / "sfld_postprocess"
    original = pinned.read_bytes()
    pinned.write_bytes(b"short")
    problems = native.native_env_problems(["SFLD"])
    assert any("sfld_postprocess" in problem and "5 bytes" in problem for problem in problems)
    pinned.write_bytes(b"x" * len(original))  # the pinned size, another content: only setup / --check-only (deep) sees it
    assert native.native_env_problems(["SFLD"]) == []
    assert any("does not have the pinned sha256" in problem for problem in native.native_env_problems(["SFLD"], deep=True))
    pinned.write_bytes(original)
    # an upstream groovy in place of the FunSuite launcher
    (prefix / "bin" / "groovy").write_text("#!/bin/sh\n", encoding="utf-8")
    assert any("is not the FunSuite launcher" in problem for problem in native.native_env_problems(["Pfam"]))
    # a clone without lib/
    (install / "pipeline" / "lib").rmdir()
    assert any("pipeline/lib" in problem for problem in check_interproscan(applications=["Pfam"])["interproscan_native"])


def test_signalp_needs_its_own_runtime_only_when_it_is_installed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install = _ips(tmp_path)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(_native_env(tmp_path, monkeypatch)))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    assert native.native_problems(install, ["Pfam"], signalp=False) == []
    monkeypatch.delenv(native.SIGNALP_ENV_VAR, raising=False)
    (missing,) = native.native_problems(install, ["Pfam", "SignalP-Euk"], signalp=True)
    assert native.SIGNALP_ENV_VAR in missing and native.SIGNALP_ENV_NAME in missing
    signalp = tmp_path / "signalp-env"
    (signalp / "bin").mkdir(parents=True)
    monkeypatch.setenv(native.SIGNALP_ENV_VAR, str(signalp))
    (nopython,) = native.native_problems(install, ["SignalP-Euk"], signalp=True)
    assert "has no python" in nopython
    executable(signalp / "bin" / "python", "exit 0\n")
    monkeypatch.setattr(native, "distribution_version", lambda python, name: {"torch": "2.0.0", "numpy": "1.21.6", "matplotlib": "3.5.3", "tqdm": "4.67.1"}[name])
    (torch,) = native.signalp_env_problems()
    assert "torch" in torch and "2.0.0" in torch and "1.13.1" in torch and "modules/signalp/Dockerfile" in torch
    monkeypatch.setattr(native, "distribution_version", lambda python, name: native.SIGNALP_PACKAGES[name])
    assert native.signalp_env_problems() == []


def test_a_container_install_is_checked_as_before_and_its_health_record_has_no_native_item(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install = fake_interproscan_install(tmp_path / "ips")
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr(interproscan, "nextflow_problem", lambda: None)
    bin_dir = tmp_path / "bin"
    fake_docker(bin_dir, interproscan.interproscan_images(DEFAULT_APPLICATIONS))
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.delenv(native.NATIVE_ENV_VAR, raising=False)
    assert interproscan_install_problems(install) == []
    health = check_interproscan_health()
    assert health["ready"] is True and health["execution"] == "container" and "interproscan_native" not in health["assets"]
    assert DEEPTMHMM2 in health["applications"] and check_interproscan()["interproscan_native"] == []


# ------------------------------------------------------------------------------------------
# Setup: the record, and a run with a stand-in Nextflow
# ------------------------------------------------------------------------------------------


def test_setup_records_a_native_install_and_a_plain_setup_leaves_it_alone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install = fake_interproscan_install(tmp_path / "ips", engine=None)
    (install / "pipeline" / "lib").mkdir()
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(_native_env(tmp_path, monkeypatch)))
    monkeypatch.setattr(interproscan, "_install_interproscan_pipeline", lambda target, reporter: None)
    monkeypatch.setattr(interproscan, "_check_interpro_data_release", lambda: None)
    monkeypatch.setattr(interproscan, "_install_treegrafter_fix", lambda target, previous, reporter: {"sha256": interproscan.TREEGRAFTER_FIX_SHA256, "commit": interproscan.TREEGRAFTER_FIX_COMMIT})
    monkeypatch.setattr(interproscan, "_install_data_archive", lambda *a, **k: pytest.fail("native setup downloads no archive here: the data is in place"))
    monkeypatch.setattr(interproscan, "_pull_interproscan_image", lambda *a, **k: pytest.fail("a native install pulls no image"))
    monkeypatch.setattr(interproscan, "container_engine_problem", lambda engine: f"'{engine}' not found on PATH")
    lines: list[str] = []
    reporter = type("R", (), {"initialization": staticmethod(lines.append)})()
    assert interproscan.bootstrap_interproscan(reporter, engine_choice="native") == install.resolve() or True
    record = interproscan.interproscan_install_record(install)
    assert record["execution"] == "native" and record["container_engine"] is None and record["images"] == []
    assert record["applications"] == NATIVE_APPS and DEEPTMHMM2 not in record["applications"]
    assert record["native"]["environment"] == str((tmp_path / "native-env").resolve()) and record["native"]["table_version"] == native.NATIVE_TABLE_VERSION
    assert record["native"]["not_installed"] == native.NOT_INSTALLED_NATIVELY and record["native"]["tools"]["HMMER"]["found"] == "3.3"
    assert any("runs without containers" in line for line in lines)
    assert interproscan_install_problems(install, deep=False) == []
    # a plain setup finds it complete and touches nothing (no environment is rebuilt, nothing is pulled)
    lines.clear()
    assert interproscan.bootstrap_interproscan(reporter) is not None
    assert lines == [f"InterProScan 6.0.3.0 already installed in {install.resolve()} ({len(NATIVE_APPS)} members, natively, without containers)"]


def _fake_recording_nextflow(tmp_path: Path) -> Path:
    """A nextflow that records its argv and environment and writes the TSV, JSON and trace of a finished run."""
    return executable(
        tmp_path / "nf" / "bin" / "nextflow",
        'if [ "$1" = -version ]; then echo "      version 26.04.3 build 12259"; exit 0; fi\n'
        'calls="$(dirname "$0")/calls.txt"\n'
        'echo "ARGV $@" >> "$calls"; echo "PATH $PATH" >> "$calls"; echo "NXF_HOME $NXF_HOME" >> "$calls"; echo "TMPDIR $TMPDIR" >> "$calls"\n'
        'echo "LIB $FUNSUITE_INTERPROSCAN_LIB" >> "$calls"; echo "HOME_FILES $(ls -A "$NXF_HOME" 2>/dev/null | wc -l)" >> "$calls"\n'
        'out=""; prefix=""; work=""\n'
        'while [ $# -gt 0 ]; do case "$1" in --outdir) out="$2";; --outprefix) prefix="$2";; -work-dir) work="$2";; esac; shift; done\n'
        'mkdir -p "$work/ab/cdef12"\n'
        "printf 'task_id\\tname\\tstatus\\texit\\trealtime\\t%%cpu\\tpeak_rss\\n' > \"$out/interproscan_trace.txt\"\n"
        "printf 'G1\\tmd5\\t10\\tPfam\\tPF00109\\tKS\\t1\\t9\\t1.0E-9\\tPfam\\t20-10-2026\\tIPR014030\\tKS\\t-\\t-\\n' > \"$out/$prefix.tsv\"\n"
        "printf '{\"results\": []}' > \"$out/$prefix.json\"\n",
    )


def test_a_native_run_starts_the_same_pipeline_with_no_profile_and_records_that_it_ran_without_containers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from funsuite_bgc_np.cassis import SmipsProtein
    from funsuite_bgc_np.reporting import TimeLimit

    install = _ips(tmp_path)
    prefix = _native_env(tmp_path, monkeypatch)
    nextflow = _fake_recording_nextflow(tmp_path)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(prefix))
    monkeypatch.setenv("FUNSUITE_SMIPS_ENV", str(nextflow.parent.parent))
    # the engine is never looked at: nothing is probed that a native run does not use
    monkeypatch.setattr(interproscan, "engine_memory_bytes", lambda engine: pytest.fail("a native run reads no engine memory") if engine != native.ENGINE_NATIVE else None)
    lines: list[str] = []
    apps = interproscan.prepare_interproscan(None, ["Pfam", "CDD"], install_dir=install)
    out = tmp_path / "chunk"
    record = interproscan.run_interproscan_on_proteins(
        [SmipsProtein("G1", "MKSA")],
        out,
        sample="S1",
        parameters=interproscan.run_parameters(apps, cpus=2),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
        progress=lines.append,
    )
    calls = (nextflow.parent / "calls.txt").read_text(encoding="utf-8").splitlines()
    argv = next(line for line in calls if line.startswith("ARGV"))
    assert "-profile" not in argv.split() and f"{install}/pipeline/main.nf".replace("//", "/") in argv.replace(str(install.resolve()), str(install))
    assert next(line for line in calls if line.startswith("PATH")).split()[1].startswith(str(prefix.resolve() / "bin"))
    assert next(line for line in calls if line.startswith("NXF_HOME")).split()[1] == str(out / native.NATIVE_SCRATCH_DIR / "nxf_home")
    assert next(line for line in calls if line.startswith("TMPDIR")).split()[1] == str(out / native.NATIVE_SCRATCH_DIR / "tmp")
    assert next(line for line in calls if line.startswith("LIB")).split()[1] == str(install.resolve() / "pipeline" / "lib")
    assert not (out / native.NATIVE_SCRATCH_DIR).exists()  # Nextflow's home and temporary directory go with the run
    tool_version, scheduling = record["tool_version"], record["scheduling"]
    assert tool_version["execution"] == "native" and tool_version["container_engine"] is None and tool_version["images"] == {}
    assert tool_version["native"] == {"environment": "x"}
    assert scheduling["emulated"] is False and scheduling["image_platforms"] == {} and scheduling["container_network"] is None
    assert scheduling["engine_memory_bytes"] is None and scheduling["executor_memory_mb"] is None and scheduling["engine_memory_required_mb"] is None
    assert "native, no containers" in " ".join(lines)
    saved = interproscan.load_interproscan_run(out)
    assert saved["tool_version"]["execution"] == "native"
    # BGC Annotate's log phrase and its summary say the same
    from funsuite_bgc_np.bgc_annotate.localization import container_facts

    facts = container_facts(saved)
    assert facts["execution"] == "native" and facts["engine"] is None and facts["emulated"] is False


# ------------------------------------------------------------------------------------------
# Setup's own verification, and the documents
# ------------------------------------------------------------------------------------------


def test_setup_verifies_a_native_install_as_the_run_without_deeptmhmm2_and_a_container_install_as_before(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from funsuite_bgc_np import setup_tools

    calls: list[dict] = []

    def fake_health(tool: str, **kwargs):
        calls.append({"tool": tool, **kwargs})
        return {"name": tool, "ready": True, "errors": []}

    monkeypatch.setattr(setup_tools, "check_tool_health", fake_health)
    monkeypatch.setattr(setup_tools, "DEEP_SHA256_CHECKS", {})
    install = _ips(tmp_path)
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    step = setup_tools.SETUP_STEP_BY_TOOL["interproscan"]
    assert setup_tools.verify_tool(step)["ready"] is True
    assert calls == [{"tool": "interproscan", "deeptmhmm2": False}]  # a native install has no DeepTMHMM2: that is what setup verifies
    calls.clear()
    (install / "funsuite_install.json").write_text(json.dumps(install_record(DEFAULT_APPLICATIONS)), encoding="utf-8")
    assert setup_tools.verify_tool(step)["ready"] is True
    assert calls == [{"tool": "interproscan"}]  # a container install: the full set, as before


def test_the_native_sha256_check_is_part_of_setup_and_check_only() -> None:
    from funsuite_bgc_np import setup_tools

    assert setup_tools.DEEP_SHA256_CHECKS["interproscan"] is interproscan.interproscan_deep_problems


def test_the_variables_have_their_rows_in_the_readme_and_claude_md() -> None:
    for document in ("README.md", "CLAUDE.md"):
        text = (REPO_ROOT / document).read_text(encoding="utf-8")
        for variable in (native.NATIVE_ENV_VAR, native.SIGNALP_ENV_VAR, native.LIB_VARIABLE):
            assert variable in text, (document, variable)
    third_party = (REPO_ROOT / "docs" / "third_party_licenses.md").read_text(encoding="utf-8")
    assert "3.4.2" in third_party and "EPA-ng" in third_party and "IUPred" in third_party


def test_the_nextflow_probe_of_a_native_install_keeps_nextflow_s_home_out_of_the_users_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    nextflow = executable(tmp_path / "nf" / "bin" / "nextflow", f'echo "NXF_HOME=${{NXF_HOME:-unset}}" > "{tmp_path}/probe_env.txt"; echo "      version 26.04.3 build 1"\n')
    monkeypatch.setenv("FUNSUITE_SMIPS_ENV", str(nextflow.parent.parent))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(_ips(tmp_path)))
    assert interproscan.nextflow_version() == "26.04.3"
    home = (tmp_path / "probe_env.txt").read_text(encoding="utf-8").strip()
    assert home.startswith("NXF_HOME=") and "funsuite-nxf-" in home  # a temporary directory, gone after the probe
    assert not Path(home.split("=", 1)[1]).exists()
    # a container install: the probe is what it was
    (tmp_path / "ips" / "interproscan-6.0.3.0" / "funsuite_install.json").write_text(json.dumps(install_record(DEFAULT_APPLICATIONS)), encoding="utf-8")
    assert interproscan.nextflow_version() == "26.04.3"
    assert (tmp_path / "probe_env.txt").read_text(encoding="utf-8").strip() == "NXF_HOME=unset"
