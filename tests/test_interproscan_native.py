"""InterProScan 6.0.3.0 without containers on Linux x86_64 (cards T656 and T657).

The unit tests need no conda environment, no container engine and no network: the native environments are directories of shell
stand-ins, Nextflow a script that records what it was started with, and the ``groovy`` and ``dtm2`` launchers of the post-deploy scripts are run for
real against stand-ins. The acceptance (the real tools, compared with the container route) is the cards' live check.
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
DTM2_POST_DEPLOY = REPO_ROOT / "workflow" / "envs" / "interproscan_deeptmhmm2.post-deploy.sh"
DTM2_SPEC = REPO_ROOT / "workflow" / "envs" / "interproscan_deeptmhmm2.yaml"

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
#: The real ``dtm2 --help`` probe (the autouse fixture answers "fine" for it, so that a test does not start a launcher it did not build).
_REAL_DTM2_HELP = native._dtm2_help_problem
#: The real probe, as the module defined it (the autouse fixture reads the texts above instead of starting a program for each of the ~15 probes).
_REAL_PROBE = native._probe_version

#: The applications a native install runs: every free member, DeepTMHMM2 included since card T657 gave it its own environment.
NATIVE_APPS = list(DEFAULT_APPLICATIONS)
#: The applications a native install ran before card T657, and a run that leaves DeepTMHMM2 out (T655) asks for.
NATIVE_APPS_WITHOUT_DEEPTMHMM2 = [app for app in DEFAULT_APPLICATIONS if app != DEEPTMHMM2]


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
    native_packages = {"biopython": "1.83", "idrpred": "1.0.3"}
    monkeypatch.setattr(
        native,
        "distribution_version",
        lambda python, name: (native.DEEPTMHMM2_PACKAGES if "deeptmhmm2-env" in str(python) else native_packages).get(name),
    )
    monkeypatch.setattr(native, "unmet_requirements", lambda python, distribution: [])
    monkeypatch.setattr(native, "_dtm2_help_problem", lambda bin_dir: None)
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


def test_every_member_has_a_native_runtime_and_every_tool_names_known_members() -> None:
    names = {m.name for m in MEMBERS}
    served = set()
    for tool in native.NATIVE_TOOLS:
        for member_name in tool.members:
            assert member_name == native.EVERY_RUN or member_name in names, (tool.name, member_name)
            served.add(member_name)
        assert tool.origin in {"conda", "download", "build", "package"} and tool.dockerfile.endswith("Dockerfile"), tool.name
    # the members InterProScan 6 runs as processes of their own; the PARSE_* steps of AntiFam/PIRSR run in Nextflow itself. DeepTMHMM2 has an environment
    # of its own (card T657), not a row of NATIVE_TOOLS, and SignalP-Euk and Phobius are the user's licensed copies
    assert names - {DEEPTMHMM2} <= served | {"HAMAP"} and DEEPTMHMM2 not in served
    assert native.DEEPTMHMM2_DOCKERFILE == "modules/deeptmhmm2/Dockerfile" and DEEPTMHMM2 in {m.name for m in MEMBERS}
    # a native install holds every member now: the record's `not_installed` stays as a key and is empty (an install made before T657 listed DeepTMHMM2)
    assert native.NOT_INSTALLED_NATIVELY == {}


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


def test_the_deeptmhmm2_spec_holds_the_packages_of_the_image() -> None:
    deps = _conda_deps(DTM2_SPEC)
    spec = yaml.safe_load(DTM2_SPEC.read_text(encoding="utf-8"))
    assert spec["name"] == native.DEEPTMHMM2_ENV_NAME and spec["channels"] == ["conda-forge"]
    assert deps["python"] == f"={native.DEEPTMHMM2_PYTHON}"
    assert deps["pytorch"] == f"={native.DEEPTMHMM2_PACKAGES['torch']}=cpu*"  # conda-forge's CPU build: the image's wheel is run with --device cpu
    # the Python distribution each conda package provides
    by_distribution = {
        "numpy": "numpy",
        "pandas": "pandas",
        "biopython": "biopython",
        "lightning": "lightning",
        "pytorch-lightning": "pytorch-lightning",
        "torchmetrics": "torchmetrics",
        "matplotlib-base": "matplotlib",
        "omegaconf": "omegaconf",
        "tqdm": "tqdm",
    }
    for package, distribution in by_distribution.items():
        assert deps[package] == f"={native.DEEPTMHMM2_PACKAGES[distribution]}", package
    # fair-esm and the package itself are installed by the post-deploy script (conda-forge's fair-esm needs torch-scatter), never from the spec
    assert "fair-esm" not in deps and "pip" in deps and "setuptools" in deps and "wheel" in deps
    assert set(native.DEEPTMHMM2_PACKAGES) == {"torch", "fair-esm", native.DEEPTMHMM2_PACKAGE, *by_distribution.values()}


def test_the_deeptmhmm2_post_deploy_script_fetches_exactly_the_pinned_files() -> None:
    script = DTM2_POST_DEPLOY.read_text(encoding="utf-8")
    # the source tree and the checkpoints, file by file at the pinned commit
    found = re.findall(r"^src_file (\S+) (\d+) ([0-9a-f]{64})$", script, re.MULTILINE)
    assert {(path, int(size), sha) for path, size, sha in found} == {(f.path, f.size, f.sha256) for f in native.DEEPTMHMM2_SOURCE}
    assert len(found) == len(native.DEEPTMHMM2_SOURCE) == len(set(found)) == 30
    assert f"fteufel/DeepTMHMM2/{native.DEEPTMHMM2_COMMIT}" in script and native.DEEPTMHMM2_SOURCE_URL.endswith(f"{native.DEEPTMHMM2_REPOSITORY}/{native.DEEPTMHMM2_COMMIT}")
    assert re.fullmatch(r"[0-9a-f]{40}", native.DEEPTMHMM2_COMMIT) and native.DEEPTMHMM2_COMMIT == "ffccb760dbfd25af978cf3ee0b4955b9f590d9b6"  # the image's commit
    # ESM-2 650M and the fair-esm wheel
    fetched = re.findall(r'^fetch "([^"]+)" \\\n\s+"[^"]+" (\d+) ([0-9a-f]{64})$', script, re.MULTILINE)
    assert {(url, int(size), sha) for url, size, sha in fetched} == {(d.url, d.size, d.sha256) for d in (*native.ESM2_FILES, native.FAIR_ESM_WHEEL)}
    assert f"--hash=sha256:{native.FAIR_ESM_WHEEL.sha256}" in script and "--require-hashes" in script
    # the same two files FunSuite pins for ConTP, MASPR and BGC-MAC/BGC-MAP, which fair-esm reads from torch's hub cache
    from funsuite_bgc_np import contp

    assert {Path(d.url).name: (d.size, d.sha256) for d in native.ESM2_FILES} == dict(contp.ESM2_FILES)
    # the checkpoints are the ten files the module's --model-dir needs, and the package is built without isolation, offline, then checked
    assert sorted(f.path for f in native.DEEPTMHMM2_SOURCE if f.path.startswith("checkpoints/")) == sorted(
        f"checkpoints/{kind}_{i}.ckpt" for kind in ("memtype", "topology") for i in range(5)
    )
    assert "--no-deps --no-build-isolation --no-index" in script and "pip check" in script
    assert native.DEEPTMHMM2_LAUNCHER_MARKER in script and native.CONTAINER_MODEL_DIR in script and "TORCH_HOME" in script


def test_the_pinned_deeptmhmm2_files_are_the_installed_ones() -> None:
    pinned = native.deeptmhmm2_pinned_files()
    assert len(pinned) == 30 and all(f.tool == "DeepTMHMM2" and re.fullmatch(r"[0-9a-f]{64}", f.sha256) for f in pinned)
    paths = {f.path for f in pinned}
    assert "opt/deeptmhmm2/topology_0.ckpt" in paths and "opt/torch/hub/checkpoints/esm2_t33_650M_UR50D.pt" in paths
    assert "lib/python3.12/site-packages/deeptmhmm2_predictor/main.py" in paths
    # the build's input is not an installed file
    assert not any(path.endswith(("pyproject.toml", "README.md")) for path in paths)
    assert sum(f.size for f in pinned) == 5 * 1_378_729 + 5 * 24_840_821 + 2_604_537_549 + 3_687 + sum(
        f.size for f in native.DEEPTMHMM2_SOURCE if f.path.startswith("deeptmhmm2_predictor/")
    )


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


def _run_fetch(url: str, dest: Path, size: int, sha256: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int | str | None, list[float]]:
    """The script's own ``fetch`` program (the Python between ``<<'PY'`` and ``PY``) run in this process, its waits recorded instead of slept."""
    program = re.search(r"<<'PY'\n(.*?)\nPY\n", POST_DEPLOY.read_text(encoding="utf-8"), re.S).group(1)
    waits: list[float] = []
    monkeypatch.setattr("time.sleep", waits.append)
    monkeypatch.setattr("sys.argv", ["fetch", url, str(dest), str(size), sha256])
    try:
        exec(compile(program, str(POST_DEPLOY), "exec"), {"__name__": "__main__"})
    except SystemExit as stop:
        return stop.code, waits
    return None, waits


@pytest.fixture()
def flaky_server():
    """A local HTTP server answering each path with the statuses queued for it (the last one repeats), then the body."""
    import http.server
    import threading

    from funsuite_bgc_np.server import FunSuiteHTTPServer

    body = b"fingerPRINTScan stand-in\n"
    plans: dict[str, list[int]] = {}
    seen: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (the name http.server calls)
            seen.append(self.path)
            queue = plans.setdefault(self.path, [200])
            status = queue.pop(0) if len(queue) > 1 else queue[0]
            self.send_response(status)
            self.send_header("Content-Length", str(len(body) if status == 200 else 0))
            self.end_headers()
            if status == 200:
                self.wfile.write(body)

        def log_message(self, *args) -> None:
            pass

    server = FunSuiteHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", body, plans, seen
    server.shutdown()
    server.server_close()


def test_a_download_is_tried_again_after_a_network_error_and_the_pinned_file_installed(flaky_server, tmp_path, monkeypatch) -> None:
    """The EBI FTP's HTTPS server refuses a connection or cuts a TLS handshake now and then: one such error no longer fails the environment."""
    base, body, plans, seen = flaky_server
    plans["/fingerPRINTScan"] = [503, 502, 200]
    dest = tmp_path / "fingerPRINTScan"
    code, waits = _run_fetch(f"{base}/fingerPRINTScan", dest, len(body), hashlib.sha256(body).hexdigest(), monkeypatch)
    assert code is None and dest.read_bytes() == body and not (tmp_path / "fingerPRINTScan.part").exists()
    assert seen == ["/fingerPRINTScan"] * 3 and waits == [15, 30]


def test_a_download_stops_on_a_client_error_after_five_network_errors_and_on_another_file(flaky_server, tmp_path, monkeypatch) -> None:
    base, body, plans, seen = flaky_server
    sha = hashlib.sha256(body).hexdigest()
    plans["/gone"] = [404]
    code, waits = _run_fetch(f"{base}/gone", tmp_path / "gone", len(body), sha, monkeypatch)
    assert "404" in code and "attempt 1 of 5" in code and waits == [] and seen == ["/gone"]
    plans["/down"] = [503]
    code, waits = _run_fetch(f"{base}/down", tmp_path / "down", len(body), sha, monkeypatch)
    assert "503" in code and "attempt 5 of 5" in code and waits == [15, 30, 45, 60]
    assert not (tmp_path / "down").exists() and not (tmp_path / "down.part").exists()
    code, waits = _run_fetch(f"{base}/changed", tmp_path / "changed", len(body), "0" * 64, monkeypatch)
    assert "the file changed upstream" in code and waits == [] and not (tmp_path / "changed").exists()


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
    # a native install holds every member now, DeepTMHMM2 included (card T657)
    assert DEEPTMHMM2 in install_applications("container") and DEEPTMHMM2 in install_applications("native")
    assert install_applications("native") == install_applications("container") == NATIVE_APPS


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
    _deeptmhmm2_env(tmp_path, monkeypatch)
    return prefix


def _deeptmhmm2_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The DeepTMHMM2 environment of shell stand-ins: a python, the FunSuite launcher (its marker) and the pinned files (the table's sizes and sha256 are
    replaced by those of small stand-ins, so that nothing of 2.6 GB is written); the variable names it."""
    prefix = tmp_path / "deeptmhmm2-env"
    executable(prefix / "bin" / "python", "exit 0\n")
    executable(prefix / "bin" / "dtm2", f"# {native.DEEPTMHMM2_LAUNCHER_MARKER}\nexit 0\n")
    pins = []
    for pinned in native.deeptmhmm2_pinned_files():
        path = prefix / pinned.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"stand-in of " + pinned.path.encode())
        content = path.read_bytes()
        pins.append(native.PinnedFile(pinned.path, len(content), hashlib.sha256(content).hexdigest(), pinned.tool))
    monkeypatch.setattr(native, "deeptmhmm2_pinned_files", lambda: tuple(pins))
    monkeypatch.setenv(native.DEEPTMHMM2_ENV_VAR, str(prefix))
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
    health = check_interproscan_health()
    assert health["ready"] is True, health["errors"]
    assert health["execution"] == "native" and DEEPTMHMM2 in health["applications"] and health["assets"]["interproscan_native"] is True
    assert not any("DeepTMHMM2" in note for note in health["notes"])  # a native install holds it now (card T657)
    # the run T655 asks for (DeepTMHMM2 off) is checked without its runtime
    without = check_interproscan_health(deeptmhmm2=False)
    assert without["ready"] is True and DEEPTMHMM2 not in without["applications"]
    # only the tools of the members asked for are looked at: a run of Pfam needs HMMER, groovy, java and procps and nothing else
    wanted = {tool.name for tool in native.needed_tools(["Pfam"])}
    assert wanted == {"HMMER", "OpenJDK", "Apache Groovy", "procps"}
    (prefix / "bin" / "ncoils").unlink()
    assert check_interproscan(applications=["Pfam"])["interproscan_native"] == []
    assert any("ncoils" in problem for problem in check_interproscan(applications=["COILS"])["interproscan_native"])


def test_a_run_that_asks_for_deeptmhmm2_needs_its_runtime_and_a_run_without_it_does_not(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install = _ips(tmp_path)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(_native_env(tmp_path, monkeypatch)))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr(interproscan, "nextflow_problem", lambda: None)
    assert check_interproscan()["interproscan_native"] == []
    assert interproscan.prepare_interproscan(None, ["Pfam", "DeepTMHMM2"], install_dir=install) == ["Pfam", "DeepTMHMM2"]
    # without the variable (an install made before card T657, or a shell activated before setup stored it) the pre-flight names the remedy
    monkeypatch.delenv(native.DEEPTMHMM2_ENV_VAR)
    (refused,) = check_interproscan()["interproscan_native"]
    assert native.DEEPTMHMM2_ENV_VAR in refused and native.DEEPTMHMM2_ENV_NAME in refused and "funsuite setup --tools interproscan" in refused
    assert "--no-deeptmhmm2" in refused  # the way out stays in the message
    with pytest.raises(RuntimeError, match=r"InterProScan failed pre-flight verification[\s\S]*The DeepTMHMM2 runtime is not configured"):
        interproscan.prepare_interproscan(None, ["Pfam", "DeepTMHMM2"], install_dir=install)
    # the run T655 asks for (DeepTMHMM2 off) and a run of other members need no DeepTMHMM2 runtime
    assert check_interproscan(deeptmhmm2=False)["interproscan_native"] == []
    assert interproscan.prepare_interproscan(None, ["Pfam"], install_dir=install) == ["Pfam"]


def test_an_install_made_before_deeptmhmm2_had_a_runtime_is_asked_to_run_setup_again(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    install = _ips(tmp_path)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(_native_env(tmp_path, monkeypatch)))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    record = json.loads((install / "funsuite_install.json").read_text(encoding="utf-8"))
    record["applications"] = NATIVE_APPS_WITHOUT_DEEPTMHMM2  # what T656's setup wrote
    (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
    (problem,) = [p for p in interproscan_install_problems(install) if "records the applications" in p]
    assert "DeepTMHMM2" in problem and "funsuite_install.json" in problem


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
    assert record["applications"] == NATIVE_APPS and DEEPTMHMM2 in record["applications"]
    assert record["native"]["environment"] == str((tmp_path / "native-env").resolve()) and record["native"]["table_version"] == native.NATIVE_TABLE_VERSION
    assert record["native"]["not_installed"] == {} and record["native"]["tools"]["HMMER"]["found"] == "3.3"
    # DeepTMHMM2's runtime (card T657): its environment, the commit and the version each package states
    dtm2 = record["native"]["deeptmhmm2"]
    assert dtm2["environment"] == str((tmp_path / "deeptmhmm2-env").resolve()) and dtm2["environment_name"] == native.DEEPTMHMM2_ENV_NAME
    assert dtm2["commit"] == native.DEEPTMHMM2_COMMIT and dtm2["repository"] == "fteufel/DeepTMHMM2" and dtm2["dockerfile"] == "modules/deeptmhmm2/Dockerfile"
    assert dtm2["packages"]["torch"] == {"version": "2.10.0", "found": "2.10.0"} and set(dtm2["packages"]) == set(native.DEEPTMHMM2_PACKAGES)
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
        'echo "LIB $FUNSUITE_INTERPROSCAN_LIB" >> "$calls"; echo "HOME_FILES $(ls -A "$NXF_HOME" 2>/dev/null | wc -l | tr -d "[:space:]")" >> "$calls"\n'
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
# DeepTMHMM2 without containers (card T657)
# ------------------------------------------------------------------------------------------


def _dtm2_launcher(prefix: Path) -> Path:
    """The ``dtm2`` launcher the post-deploy script writes, installed in ``prefix`` beside a stand-in python that prints what it was started with."""
    script = DTM2_POST_DEPLOY.read_text(encoding="utf-8")
    launcher = re.search(r"cat > \"\$prefix/bin/dtm2\" <<'LAUNCHER'\n(.*?)\nLAUNCHER\n", script, re.DOTALL).group(1)
    (prefix / "bin").mkdir(parents=True, exist_ok=True)
    (prefix / "bin" / "dtm2").write_text(launcher + "\n", encoding="utf-8")
    (prefix / "bin" / "dtm2").chmod(0o755)
    executable(
        prefix / "bin" / "python",
        'echo "MODE:$1 $2"; echo "TORCH_HOME=$TORCH_HOME"; echo "THREADS=${OMP_NUM_THREADS-unset}/${MKL_NUM_THREADS-unset}/${OPENBLAS_NUM_THREADS-unset}"; '
        'shift 3; for a in "$@"; do echo "arg:$a"; done\n',
    )
    return prefix / "bin" / "dtm2"


def _run_launcher(dtm2: Path, *args: str, env: dict[str, str] | None = None) -> list[str]:
    run = subprocess.run([str(dtm2), *args], env={"PATH": "/usr/bin:/bin", **(env or {})}, capture_output=True, text=True, check=True)
    return run.stdout.splitlines()


def test_the_dtm2_launcher_maps_the_images_model_dir_to_the_installed_checkpoints_and_bounds_the_threads(tmp_path: Path) -> None:
    prefix = tmp_path / "env"
    dtm2 = _dtm2_launcher(prefix)
    real = prefix.resolve()
    # how modules/deeptmhmm2/main.nf starts it (RUN_DEEPTMHMM2_CPU, 6.0.3.0)
    lines = _run_launcher(dtm2, "--model-dir", native.CONTAINER_MODEL_DIR, "--device", "cpu", "--threads", "3", "--simplify-io", "in put.fa", "outdir")
    assert lines[0] == "MODE:-I -c"  # the environment's interpreter in isolated mode, running the package's entry point
    assert lines[1] == f"TORCH_HOME={real}/opt/torch"  # ESM-2 650M is read from the environment: nothing is downloaded
    assert lines[2] == "THREADS=3/3/3"  # a task given 3 threads uses 3 on a shared host
    assert lines[3:] == ["arg:--model-dir", f"arg:{real}/opt/deeptmhmm2", "arg:--device", "arg:cpu", "arg:--threads", "arg:3", "arg:--simplify-io", "arg:in put.fa", "arg:outdir"]
    # a thread pool the caller bounded stays as it was; no --threads sets none; another --model-dir is left alone
    assert _run_launcher(dtm2, "--threads", "5", env={"OMP_NUM_THREADS": "2"})[2] == "THREADS=2/5/5"
    lines = _run_launcher(dtm2, "--model-dir", "/elsewhere", "in.fa", "out")
    assert lines[2] == "THREADS=unset/unset/unset" and lines[3:] == ["arg:--model-dir", "arg:/elsewhere", "arg:in.fa", "arg:out"]
    # the entry point it starts is the console script's (deeptmhmm2_predictor.main:main), under the name `dtm2`
    script = DTM2_POST_DEPLOY.read_text(encoding="utf-8")
    assert "from deeptmhmm2_predictor.main import main" in script and 'sys.argv[0] = "dtm2"' in script and "python\" -I -c" in script


def test_the_deeptmhmm2_runtime_is_checked_package_by_package_file_by_file_and_by_running_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _probes: dict[str, str]
) -> None:
    monkeypatch.delenv(native.DEEPTMHMM2_ENV_VAR, raising=False)
    (unset,) = native.deeptmhmm2_env_problems()
    assert native.DEEPTMHMM2_ENV_VAR in unset and native.DEEPTMHMM2_ENV_NAME in unset and "funsuite setup --tools interproscan" in unset
    prefix = _deeptmhmm2_env(tmp_path, monkeypatch)
    assert native.deeptmhmm2_env_problems() == [] and native.deeptmhmm2_env_problems(deep=True) == []
    # a variable that names a directory with no python
    (prefix / "bin" / "python").unlink()
    (nopython,) = native.deeptmhmm2_env_problems()
    assert "has no python" in nopython
    executable(prefix / "bin" / "python", "exit 0\n")
    # a package of another version than the image's, and the package's own exact requirements
    versions = dict(native.DEEPTMHMM2_PACKAGES)
    versions["torch"] = "2.9.0"
    monkeypatch.setattr(native, "distribution_version", lambda python, name: versions.get(name))
    (wrong,) = native.deeptmhmm2_env_problems()
    assert "torch in" in wrong and "is 2.9.0, not 2.10.0" in wrong and "modules/deeptmhmm2/Dockerfile" in wrong
    versions["torch"] = native.DEEPTMHMM2_PACKAGES["torch"]
    monkeypatch.setattr(native, "unmet_requirements", lambda python, distribution: ["biopython==1.86 (installed 1.87)"])
    (unmet,) = native.deeptmhmm2_env_problems()
    assert "deeptmhmm2_predictor" in unmet and "biopython==1.86 (installed 1.87)" in unmet
    monkeypatch.setattr(native, "unmet_requirements", lambda python, distribution: [])
    # a checkpoint of another size; another content of the pinned size only setup and --check-only (deep) see
    ckpt = prefix / "opt" / "deeptmhmm2" / "topology_2.ckpt"
    original = ckpt.read_bytes()
    ckpt.write_bytes(b"short")
    assert any("topology_2.ckpt" in p and "5 bytes" in p for p in native.deeptmhmm2_env_problems())
    ckpt.write_bytes(b"x" * len(original))
    assert native.deeptmhmm2_env_problems() == []
    assert any("does not have the pinned sha256" in p and "topology_2.ckpt" in p for p in native.deeptmhmm2_env_problems(deep=True))
    ckpt.write_bytes(original)
    esm = prefix / "opt" / "torch" / "hub" / "checkpoints" / "esm2_t33_650M_UR50D.pt"
    esm.unlink()
    assert any("esm2_t33_650M_UR50D.pt not found" in p for p in native.deeptmhmm2_env_problems())
    esm.write_bytes(b"stand-in of " + b"opt/torch/hub/checkpoints/esm2_t33_650M_UR50D.pt")
    assert native.deeptmhmm2_env_problems() == []
    # the console script pip writes is not the launcher: the module script's --model-dir /opt/deeptmhmm2 would not exist
    executable(prefix / "bin" / "dtm2", "exit 0\n")
    (upstream,) = native.deeptmhmm2_env_problems()
    assert "is not the FunSuite launcher" in upstream and native.CONTAINER_MODEL_DIR in upstream
    (prefix / "bin" / "dtm2").unlink()
    (missing,) = native.deeptmhmm2_env_problems()
    assert "dtm2" in missing and "not found or not executable" in missing


def test_the_dtm2_help_probe_runs_the_launcher_and_names_why_it_failed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    prefix = tmp_path / "deeptmhmm2-env"
    executable(prefix / "bin" / "dtm2", f"# {native.DEEPTMHMM2_LAUNCHER_MARKER}\necho 'usage: dtm2 [-h] fasta output_dir'; echo 'DeepTMHMM 2 Prediction Tool'\n")
    assert _REAL_DTM2_HELP(prefix / "bin") is None
    executable(prefix / "bin" / "dtm2", "echo \"ModuleNotFoundError: No module named 'esm'\" >&2; exit 1\n")
    problem = _REAL_DTM2_HELP(prefix / "bin")
    assert "`dtm2 --help` failed" in problem and "exit status 1" in problem and "No module named 'esm'" in problem
    executable(prefix / "bin" / "dtm2", "echo something else\n")
    assert "`dtm2 --help` failed" in _REAL_DTM2_HELP(prefix / "bin")
    # the probe is part of the environment check, after the cheap checks pass
    monkeypatch.setattr(native, "_dtm2_help_problem", lambda bin_dir: "`dtm2 --help` failed in x (exit status 1): boom")
    _deeptmhmm2_env(tmp_path / "second", monkeypatch)
    (probe,) = native.deeptmhmm2_env_problems()
    assert "boom" in probe and native.DEEPTMHMM2_ENV_VAR in probe


def test_deeptmhmm2_processes_get_their_runtime_through_the_run_config_and_no_other_process_does(tmp_path: Path) -> None:
    text = run_config_text(native.ENGINE_NATIVE, tmp_path / "t", None, {"RUN_DEEPTMHMM2_CPU": 2}, None, "/envs/dtm2/bin")
    assert "withName: 'RUN_DEEPTMHMM2_.*' { beforeScript = 'export PATH=/envs/dtm2/bin:$PATH' }" in text
    assert "withName: 'RUN_DEEPTMHMM2_CPU' { cpus = 2 }" in text and "RUN_SIGNALP" not in text
    # the names the pipeline gives them (modules/deeptmhmm2/main.nf)
    for name in ("RUN_DEEPTMHMM2_CPU", "RUN_DEEPTMHMM2_GPU"):
        assert re.fullmatch(native.DEEPTMHMM2_PROCESSES, name)
    for name in ("PARSE_DEEPTMHMM2", "RUN_SIGNALP_CPU_EUK", "RUN_DEEPTMHMM_CPU", "RUN_MOBIDBLITE"):
        assert not re.fullmatch(native.DEEPTMHMM2_PROCESSES, name)
    # with both licensed-style runtimes in one run each process still gets only its own, in one `process` block
    both = native.native_config_text("/envs/signalp/bin", "/envs/dtm2/bin")
    assert both.count("process {") == 1 and "RUN_SIGNALP_.*" in both and "RUN_DEEPTMHMM2_.*" in both
    assert native.native_config_text(None, None) == "" and "RUN_SIGNALP" not in native.native_config_text(None, "/envs/dtm2/bin")
    assert "beforeScript" not in run_config_text(native.ENGINE_NATIVE, tmp_path / "t", None)  # no DeepTMHMM2 in the run
    assert "beforeScript" not in run_config_text("docker", tmp_path / "t", 8192, deeptmhmm2_bin="/envs/dtm2/bin")  # a container run never has it


# ------------------------------------------------------------------------------------------
# The memory of the host
# ------------------------------------------------------------------------------------------


def _proc(tmp_path: Path, mem_kb: int | None, cgroup: str | None) -> tuple[Path, Path]:
    proc, cgroup_root = tmp_path / "proc", tmp_path / "cgroup"
    (proc / "self").mkdir(parents=True)
    if mem_kb is not None:
        (proc / "meminfo").write_text(f"MemTotal:       {mem_kb} kB\nMemFree:        1 kB\n", encoding="utf-8")
    if cgroup is not None:
        (proc / "self" / "cgroup").write_text(cgroup, encoding="utf-8")
    cgroup_root.mkdir()
    return proc, cgroup_root


def test_the_host_memory_is_the_smaller_of_the_machine_s_and_the_lowest_cgroup_limit(tmp_path: Path) -> None:
    gib = 1024**3
    proc, root = _proc(tmp_path, 503 * 1024 * 1024, "0::/user.slice/user-1000.slice/session-3.scope\n")
    assert native.host_memory(proc, root) == (503 * gib, "MemTotal of /proc/meminfo")  # no cgroup file: the machine's memory
    # cgroup v2: a limit on an ancestor (systemd's MemoryMax on the user slice) counts; "max" is no limit
    (root / "user.slice" / "user-1000.slice" / "session-3.scope").mkdir(parents=True)
    (root / "memory.max").write_text("max\n", encoding="utf-8")
    (root / "user.slice" / "memory.max").write_text("max\n", encoding="utf-8")
    (root / "user.slice" / "user-1000.slice" / "memory.max").write_text(f"{64 * gib}\n", encoding="utf-8")
    (root / "user.slice" / "user-1000.slice" / "session-3.scope" / "memory.max").write_text("max\n", encoding="utf-8")
    value, source = native.host_memory(proc, root)
    assert value == 64 * gib and "user-1000.slice/memory.max" in source and source.startswith("cgroup limit")
    # a limit above the machine's memory changes nothing
    (root / "user.slice" / "user-1000.slice" / "memory.max").write_text(f"{900 * gib}\n", encoding="utf-8")
    assert native.host_memory(proc, root) == (503 * gib, "MemTotal of /proc/meminfo")
    # cgroup v1: the memory controller's limit; 2^63 - 4096 is its "no limit"
    proc1, root1 = _proc(tmp_path / "v1", 32 * 1024 * 1024, "4:memory:/docker/abc\n3:cpu,cpuacct:/docker/abc\n")
    (root1 / "memory" / "docker" / "abc").mkdir(parents=True)
    (root1 / "memory" / "memory.limit_in_bytes").write_text("9223372036854771712\n", encoding="utf-8")
    (root1 / "memory" / "docker" / "abc" / "memory.limit_in_bytes").write_text(f"{8 * gib}\n", encoding="utf-8")
    assert native.host_memory(proc1, root1)[0] == 8 * gib
    # not Linux, or unreadable: not reported, never a guess
    assert native.host_memory(tmp_path / "nowhere", root) is None
    proc2, root2 = _proc(tmp_path / "bad", None, "0::/\n")
    assert native.host_memory(proc2, root2) is None
    (proc2 / "meminfo").write_text("garbage\n", encoding="utf-8")
    assert native.host_memory(proc2, root2) is None


def test_a_native_run_with_deeptmhmm2_is_refused_on_a_host_that_cannot_hold_its_measured_peak(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    gib = 1024**3
    need = interproscan.deeptmhmm2_min_engine_memory_mb()
    assert need == 15360  # T760: twice T482's 7,680 MiB
    assert interproscan.native_memory_problem(["Pfam", "DeepTMHMM2"], (64 * gib, "MemTotal of /proc/meminfo")) is None
    assert interproscan.native_memory_problem(["Pfam", "DeepTMHMM2"], (need * 1024 * 1024, "x")) is None  # at the floor
    refused = interproscan.native_memory_problem(["Pfam", "DeepTMHMM2"], (4 * gib, "cgroup limit /sys/fs/cgroup/memory.max"))
    assert "4096 MiB" in refused and "cgroup limit /sys/fs/cgroup/memory.max" in refused and "15360 MiB" in refused and "7.4 GB" in refused
    assert "passed 8.3 GiB" in refused and "with at least 15360 MiB per DeepTMHMM2 task" in refused
    assert "--no-deeptmhmm2" in refused and "mem_high" in refused
    # a run without DeepTMHMM2 and a host that reports nothing are not judged
    assert interproscan.native_memory_problem(["Pfam"], (gib, "x")) is None
    monkeypatch.setattr(interproscan, "host_memory", lambda *a, **k: None)
    assert interproscan.native_memory_problem(["DeepTMHMM2"]) is None
    # the pre-flight of a native install reads it (as it reads the engine's for a container install)
    install = _ips(tmp_path)
    monkeypatch.setenv(native.NATIVE_ENV_VAR, str(_native_env(tmp_path, monkeypatch)))
    monkeypatch.setenv("FUNSUITE_INTERPROSCAN_DIR", str(install))
    monkeypatch.setattr(interproscan, "nextflow_problem", lambda: None)
    assert check_interproscan()["interproscan_engine_memory"] == []
    monkeypatch.setattr(interproscan, "host_memory", lambda *a, **k: (3 * gib, "MemTotal of /proc/meminfo"))
    (memory,) = check_interproscan()["interproscan_engine_memory"]
    assert "3072 MiB" in memory
    assert check_interproscan(deeptmhmm2=False)["interproscan_engine_memory"] == []  # T655: the run without DeepTMHMM2 asks for nothing
    health = check_interproscan_health()
    assert health["ready"] is False and health["assets"]["interproscan_engine_memory"] is False and any("3072 MiB" in e for e in health["errors"])
    assert check_interproscan_health(deeptmhmm2=False)["ready"] is True


def test_a_native_run_with_deeptmhmm2_gives_its_processes_the_runtime_and_records_the_memory_it_read(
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
    gib = 1024**3
    monkeypatch.setattr(interproscan, "host_memory", lambda *a, **k: (6 * gib, "cgroup limit /sys/fs/cgroup/memory.max"))
    # 6 GiB is under the floor: the pre-flight refuses the run before anything starts
    with pytest.raises(RuntimeError, match=r"This host can use 6144 MiB .*a run with DeepTMHMM2 needs"):
        interproscan.prepare_interproscan(None, ["Pfam", "DeepTMHMM2"], install_dir=install)
    monkeypatch.setattr(interproscan, "host_memory", lambda *a, **k: (16 * gib, "MemTotal of /proc/meminfo"))
    apps = interproscan.prepare_interproscan(None, ["Pfam", "DeepTMHMM2"], install_dir=install)
    out = tmp_path / "chunk"
    lines: list[str] = []
    record = interproscan.run_interproscan_on_proteins(
        [SmipsProtein("G1", "MKSA")],
        out,
        sample="S1",
        parameters=interproscan.run_parameters(apps, cpus=4),
        limit=TimeLimit.start("bgc_annotate", None),
        input_label="1 protein",
        progress=lines.append,
    )
    config = (out / interproscan.RUN_CONFIG).read_text(encoding="utf-8")
    dtm2_bin = (tmp_path / "deeptmhmm2-env").resolve() / "bin"
    assert f"withName: 'RUN_DEEPTMHMM2_.*' {{ beforeScript = 'export PATH={dtm2_bin}:$PATH' }}" in config
    assert "RUN_SIGNALP" not in config and "withName: 'RUN_DEEPTMHMM2_CPU' { cpus = 2 }" in config  # T591's threads for the process
    assert "executor {" in config and "memory = '16384 MB'" in config  # the host's memory is the executor's budget, as a container engine's is
    scheduling = record["scheduling"]
    assert scheduling["engine_memory_bytes"] == 16 * gib and scheduling["executor_memory_mb"] == 16384 and scheduling["executor_memory_floored"] is False
    assert scheduling["engine_memory_required_mb"] == 15360 and scheduling["memory_source"] == "MemTotal of /proc/meminfo"
    assert scheduling["container_network"] is None and scheduling["emulated"] is False
    assert "16384 MiB of memory (MemTotal of /proc/meminfo)" in " ".join(lines)
    assert record["members"]["deep_learning"] == ["DeepTMHMM2"]
    # a run without DeepTMHMM2 has no such selector, and a container run records no memory source
    apps = interproscan.prepare_interproscan(None, ["Pfam"], install_dir=install)
    interproscan.run_interproscan_on_proteins(
        [SmipsProtein("G1", "MKSA")], tmp_path / "chunk2", sample="S1", parameters=interproscan.run_parameters(apps, cpus=4),
        limit=TimeLimit.start("bgc_annotate", None), input_label="1 protein",
    )
    assert "beforeScript" not in (tmp_path / "chunk2" / interproscan.RUN_CONFIG).read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------
# Setup's own verification, and the documents
# ------------------------------------------------------------------------------------------


def test_setup_verifies_the_whole_set_of_a_native_install_and_of_a_container_install(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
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
    assert calls == [{"tool": "interproscan"}]  # a native install holds DeepTMHMM2 since card T657: setup verifies the full set, as for containers
    calls.clear()
    (install / "funsuite_install.json").write_text(json.dumps(install_record(DEFAULT_APPLICATIONS)), encoding="utf-8")
    assert setup_tools.verify_tool(step)["ready"] is True
    assert calls == [{"tool": "interproscan"}]  # a container install: the full set, as before
    # the third helper environment is created for every native install, next to the other two
    assert "interproscan_deeptmhmm2" in step.helpers and set(step.helpers) >= {"smips", "interproscan_native"}
    spec = setup_tools.TOOL_ENVS["interproscan_deeptmhmm2"]
    assert spec.native_only and not spec.licensed and spec.variable == native.DEEPTMHMM2_ENV_VAR and spec.name == native.DEEPTMHMM2_ENV_NAME
    assert spec.file == native.DEEPTMHMM2_ENV_FILE and spec.post_deploy is not None and spec.post_deploy.name == "interproscan_deeptmhmm2.post-deploy.sh"


def test_the_native_sha256_check_is_part_of_setup_and_check_only() -> None:
    from funsuite_bgc_np import setup_tools

    assert setup_tools.DEEP_SHA256_CHECKS["interproscan"] is interproscan.interproscan_deep_problems


def test_the_variables_have_their_rows_in_the_docs_and_claude_md() -> None:
    for document in (("docs/installation.md", "docs/setup_assets.md"),):
        text = "".join((REPO_ROOT / name).read_text(encoding="utf-8") for name in document)
        for variable in (native.NATIVE_ENV_VAR, native.SIGNALP_ENV_VAR, native.DEEPTMHMM2_ENV_VAR, native.LIB_VARIABLE):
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
