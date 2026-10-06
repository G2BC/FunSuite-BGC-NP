"""Tests for the MASPR wrapper module (T37, T190): assets, bootstrap and the batch driver.

Upstream is never run here (no ESM-2, no ``aden_predict``): the pre-flight and the launcher run
against a fake clone whose ``maspr_server.py`` is a small stand-in that defines what the driver
calls (a route function, its request model, the model object, an ``HTTPException``), and the
driver script itself runs in a subprocess of the test interpreter. The real run, with the model,
is ``tests/test_maspr_real.py`` (integration).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from funsuite_bgc_np import maspr, maspr_driver
from funsuite_bgc_np.maspr import (
    MASPR_PACKAGES,
    MasprDriver,
    MasprDriverError,
    bootstrap_maspr,
    check_maspr_health,
    load_upstream_substrate_smiles,
    maspr_asset_problems,
    maspr_env_python,
    missing_maspr_assets,
    probe_packages,
    torch_hub_checkpoints_dir,
    upstream_entry_problem,
)
from funsuite_bgc_np.reporting import TimeLimit, ToolTimeoutError

FAKE_SMILES = {"Val": "CC(C)C(C(=O)O)N", "Leu": "CC(C)CC(C(=O)O)N", "Orn": "C(CC(C(=O)O)N)CN"}

#: Stand-in for upstream's ``maspr_server.py`` (pinned commit: line 152 builds the model at import,
#: line 163 defines the route): the names the driver calls, answering like upstream does, an
#: ``HTTPException`` whose ``detail`` is the message for a sequence it refuses. At import it
#: writes a probe of the process it was imported in to ``$T190_PROBE``.
FAKE_UPSTREAM = """\
import json, os, sys


class HTTPException(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


class PredictionRequest:
    def __init__(self, sequence, k):
        self.sequence, self.k = sequence, k


class _Response:
    def __init__(self, predictions):
        self.predictions = predictions


class _Model:
    device = type("Device", (), {"type": "cpu"})()


maspr_model = _Model()
if os.environ.get("T190_PROBE"):
    with open(os.environ["T190_PROBE"], "w") as handle:
        json.dump({"cwd": os.getcwd(), "path0": sys.path[0], "isolated": sys.flags.isolated,
                   "torch_home": os.environ.get("TORCH_HOME"), "pid": os.getpid()}, handle)
if os.environ.get("T190_CRASH"):
    raise RuntimeError(os.environ["T190_CRASH"])
if os.environ.get("T190_HANG"):
    import time
    time.sleep(300)


def predict(request):
    if request.sequence == "NONE":
        raise HTTPException(500, "No A-domains found in the input sequence.")
    return _Response([["Val", "Leu", "Orn", "Ala", "Gly"][: request.k]] * request.sequence.count("A"))
"""

#: Stand-in for ``torch``, which the driver imports to set the job's thread count.
FAKE_TORCH = """\
import os


def set_num_threads(count):
    with open(os.environ["T190_THREADS"], "w") as handle:
        handle.write(str(count))
"""


def _git(git: str, root: Path, *args: str) -> str:
    res = subprocess.run([git, *args], cwd=root, capture_output=True, text=True, check=True)
    return res.stdout.strip()


@pytest.fixture
def fake_clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """A git checkout shaped like the pinned MASPR tree, with every size/sha pin pointed at it."""
    git = shutil.which("git")
    if git is None:
        pytest.skip("git not on PATH")
    root = tmp_path / "third_party" / "maspr"
    root.mkdir(parents=True)
    for name in maspr.MASPR_SOURCE_FILES:
        (root / name).write_text(f"# fake {name}\n", encoding="utf-8")
    (root / "substrate_smiles.py").write_text(
        "sub_to_smiles = " + json.dumps(FAKE_SMILES) + "\n", encoding="utf-8"
    )
    (root / "maspr_server.py").write_text(FAKE_UPSTREAM, encoding="utf-8")
    (root / "torch.py").write_text(FAKE_TORCH, encoding="utf-8")
    model = b"m" * 2048
    (root / maspr.MASPR_MODEL_FILE).write_bytes(model)
    binary = root / "osx_aden_predict"
    binary.write_text("#!/bin/sh\n[ \"$1\" = --version ] && echo 'aden_predict 0.1.0'\nexit 0\n", encoding="utf-8")
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    _git(git, root, "init", "-q")
    _git(git, root, "config", "user.email", "t@example.org")
    _git(git, root, "config", "user.name", "t")
    _git(git, root, "add", "-A")
    _git(git, root, "commit", "-q", "-m", "pinned")
    head = _git(git, root, "rev-parse", "HEAD")

    hub = tmp_path / "torch" / "hub" / "checkpoints"
    hub.mkdir(parents=True)
    esm_bytes = b"e" * 64
    assets = {}
    for name in maspr.ESM_ASSETS:
        (hub / name).write_bytes(esm_bytes)
        assets[name] = {**maspr.ASSET_FILES[name], "size": 64, "md5": hashlib.md5(esm_bytes).hexdigest()}

    monkeypatch.setenv("FUNSUITE_MASPR_DIR", str(root))
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch"))
    monkeypatch.delenv("FUNSUITE_MASPR_ENV", raising=False)
    monkeypatch.setattr(maspr, "MASPR_PINNED_SHA", head)
    monkeypatch.setattr(maspr, "MASPR_MODEL_SIZE", len(model))
    monkeypatch.setattr(maspr, "MASPR_MODEL_SHA256", hashlib.sha256(model).hexdigest())
    monkeypatch.setattr(
        maspr,
        "MASPR_BINARIES",
        {"Darwin": ("osx_aden_predict", binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest())},
    )
    monkeypatch.setattr(maspr, "ASSET_FILES", assets)
    monkeypatch.setattr(maspr.platform, "system", lambda: "Darwin")
    maspr._SMILES_CACHE.clear()
    return SimpleNamespace(root=root, hub=hub, head=head, git=git, esm_bytes=esm_bytes)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def test_torch_hub_dir_follows_torch_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "th"))
    assert torch_hub_checkpoints_dir() == tmp_path / "th" / "hub" / "checkpoints"
    monkeypatch.delenv("TORCH_HOME")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    assert torch_hub_checkpoints_dir() == tmp_path / "xdg" / "torch" / "hub" / "checkpoints"
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert torch_hub_checkpoints_dir() == Path.home() / ".cache" / "torch" / "hub" / "checkpoints"


def test_maspr_env_python_accepts_prefix_or_bin_and_prefers_the_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prefix = tmp_path / "env"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python").write_text("", encoding="utf-8")
    monkeypatch.delenv("FUNSUITE_MASPR_ENV", raising=False)
    assert maspr_env_python(prefix) == prefix / "bin" / "python"
    assert maspr_env_python(prefix / "bin") == prefix / "bin" / "python"
    monkeypatch.setenv("FUNSUITE_MASPR_ENV", str(prefix))
    assert maspr_env_python() == prefix / "bin" / "python"
    other = tmp_path / "other"
    assert maspr_env_python(other) == other / "bin" / "python"  # explicit wins, reported missing
    monkeypatch.delenv("FUNSUITE_MASPR_ENV")
    with patch("funsuite_bgc_np.maspr.importlib.util.find_spec", return_value=None):
        assert maspr_env_python() is None


def test_probe_packages_runs_inside_the_given_interpreter() -> None:
    found = probe_packages(Path(sys.executable), {"json": "json", "no_such_module_xyz": "nsm"})
    assert found == {"json": True, "nsm": False}
    assert probe_packages(Path("/no/such/python"), {"json": "json"}) == {"json": False}


# ---------------------------------------------------------------------------------------------
# Pre-flight
# ---------------------------------------------------------------------------------------------


def test_assets_ready_then_every_single_failure_is_named(
    fake_clone: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert missing_maspr_assets() == []
    problems = maspr_asset_problems()
    assert set(problems) == set(maspr.MASPR_ASSET_KEYS)

    (fake_clone.root / "metrics.py").unlink()
    (msg,) = maspr_asset_problems()["upstream_clone"]
    assert "metrics.py" in msg and "funsuite setup" in msg
    (fake_clone.root / "metrics.py").write_text("# back\n", encoding="utf-8")

    monkeypatch.setattr(maspr, "MASPR_PINNED_SHA", "0" * 40)
    (msg,) = maspr_asset_problems()["upstream_clone"]
    assert fake_clone.head in msg and "not the pinned" in msg
    monkeypatch.setattr(maspr, "MASPR_PINNED_SHA", fake_clone.head)

    # the file the driver imports must define what it calls (read as text, never imported)
    server = fake_clone.root / "maspr_server.py"
    server.write_text("maspr_model = None\ndef other(): pass\n", encoding="utf-8")
    (msg,) = maspr_asset_problems()["upstream_clone"]
    assert "predict, PredictionRequest" in msg and "batch driver" in msg
    server.write_text(FAKE_UPSTREAM, encoding="utf-8")
    assert maspr_asset_problems()["upstream_clone"] == []

    monkeypatch.setattr(maspr, "MASPR_MODEL_SHA256", "f" * 64)
    (msg,) = maspr_asset_problems()["maspr_model"]
    assert "sha256" in msg
    monkeypatch.setattr(maspr, "MASPR_MODEL_SIZE", 7)
    (msg,) = maspr_asset_problems()["maspr_model"]
    assert "truncated" in msg and "expected 7 bytes" in msg

    binary = fake_clone.root / "osx_aden_predict"
    binary.chmod(0o644)
    (msg,) = maspr_asset_problems()["aden_predict"]
    assert "not executable" in msg
    (msg,) = maspr_asset_problems(system="FreeBSD")["aden_predict"]
    assert "no aden_predict binary" in msg and "FreeBSD" in msg

    esm = fake_clone.hub / maspr.ESM_ASSETS[0]
    esm.write_bytes(b"short")
    (msg,) = maspr_asset_problems()["esm2_650M"]
    assert "torch hub cache" in msg and "never downloads" in msg


def test_check_maspr_health_reports_env_packages_and_assets(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    health = check_maspr_health()
    assert health["ready"] is False
    assert health["assets"] == {key: True for key in maspr.MASPR_ASSET_KEYS}
    assert health["binaries"] == {"maspr_env_python": False}
    assert set(health["packages"]) == set(MASPR_PACKAGES.values())
    assert "uvicorn" not in health["packages"]  # nothing serves HTTP any more (T190)
    assert not any(health["packages"].values())
    assert "FUNSUITE_MASPR_ENV" in health["errors"][0] and "maspr.yaml" in health["errors"][0]
    # T190 / CLAUDE.md: an unset variable names the cause and the remedy (setup, then a fresh activation)
    assert "is not set here" in health["errors"][0] and "funsuite setup" in health["errors"][0]

    env = tmp_path / "env"
    (env / "bin").mkdir(parents=True)
    (env / "bin" / "python").write_text("", encoding="utf-8")
    all_ok = {pip: True for pip in MASPR_PACKAGES.values()}
    with patch("funsuite_bgc_np.maspr.probe_packages", return_value=all_ok) as probe:
        health = check_maspr_health(env)
    probe.assert_called_once_with(env / "bin" / "python")
    assert health["ready"] is True
    assert health["binaries"] == {"maspr_env_python": True}
    assert health["errors"] == []

    with patch("funsuite_bgc_np.maspr.probe_packages", return_value={**all_ok, "torch": False, "pydantic": False}):
        health = check_maspr_health(env)
    assert health["ready"] is False
    assert "torch, pydantic" in health["errors"][0] and "maspr.yaml" in health["errors"][0]

    monkeypatch.setattr(maspr, "MASPR_MODEL_SIZE", 1)
    with patch("funsuite_bgc_np.maspr.probe_packages", return_value=all_ok):
        health = check_maspr_health(env)
    assert health["ready"] is False and health["assets"]["maspr_model"] is False


def test_setup_tools_route_the_maspr_id_to_the_module_check() -> None:
    from funsuite_bgc_np.setup_tools import check_tool_health

    fake = {"name": "maspr", "ready": False, "binaries": {}, "packages": {}, "assets": {}, "errors": ["x"]}
    with patch("funsuite_bgc_np.setup_tools.check_maspr_health", return_value=fake) as check:
        assert check_tool_health("maspr") is fake
    check.assert_called_once_with()


# ---------------------------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------------------------


def test_bootstrap_is_idempotent_and_downloads_nothing_when_ready(fake_clone: SimpleNamespace) -> None:
    with (
        patch("funsuite_bgc_np.maspr._download", side_effect=AssertionError("no download expected")),
        patch("funsuite_bgc_np.maspr._git", side_effect=AssertionError("no git call expected")),
    ):
        assert bootstrap_maspr() == fake_clone.root
    assert missing_maspr_assets() == []


def test_bootstrap_checks_out_the_pinned_commit(fake_clone: SimpleNamespace) -> None:
    (fake_clone.root / "README.md").write_text("later\n", encoding="utf-8")
    _git(fake_clone.git, fake_clone.root, "add", "-A")
    _git(fake_clone.git, fake_clone.root, "commit", "-q", "-m", "later")
    assert maspr.clone_commit(fake_clone.root) != fake_clone.head
    assert any("not the pinned" in p for p in missing_maspr_assets())

    with patch("funsuite_bgc_np.maspr._download", side_effect=AssertionError("no download expected")):
        bootstrap_maspr()
    assert maspr.clone_commit(fake_clone.root) == fake_clone.head
    assert missing_maspr_assets() == []


def test_bootstrap_fetches_a_missing_esm_file_and_rejects_a_corrupt_one(
    fake_clone: SimpleNamespace,
) -> None:
    name = maspr.ESM_ASSETS[1]
    (fake_clone.hub / name).unlink()

    def fake_download(url: str, dest: Path, reporter=None) -> None:
        assert url == maspr.ASSET_FILES[name]["url"]
        dest.write_bytes(fake_clone.esm_bytes)

    with patch("funsuite_bgc_np.maspr._download", side_effect=fake_download) as download:
        bootstrap_maspr()
    download.assert_called_once()
    assert (fake_clone.hub / name).read_bytes() == fake_clone.esm_bytes

    (fake_clone.hub / name).unlink()
    with (
        patch("funsuite_bgc_np.maspr._download", side_effect=lambda u, d, r=None: d.write_bytes(b"x" * 64)),
        pytest.raises(RuntimeError, match="does not match the published md5"),
    ):
        bootstrap_maspr()
    assert not (fake_clone.hub / name).exists()


def test_bootstrap_clones_when_the_tree_is_absent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "absent" / "maspr"
    monkeypatch.setenv("FUNSUITE_MASPR_DIR", str(root))
    calls: list[list[str]] = []

    def fake_git(args: list[str], cwd: Path | None = None):
        calls.append(args)
        return SimpleNamespace(returncode=1, stderr="offline")

    with patch("funsuite_bgc_np.maspr._git", side_effect=fake_git), pytest.raises(RuntimeError, match="Failed to clone"):
        bootstrap_maspr()
    assert calls[0][:2] == ["clone", maspr.MASPR_REPO_URL]


def test_upstream_smiles_table_is_imported_from_the_clone(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert load_upstream_substrate_smiles() == FAKE_SMILES
    monkeypatch.setenv("FUNSUITE_MASPR_DIR", str(tmp_path / "nowhere"))
    with pytest.raises(FileNotFoundError, match="substrate_smiles.py"):
        load_upstream_substrate_smiles()


# ---------------------------------------------------------------------------------------------
# The batch driver (T190): upstream's route called in-process, no server, no port
# ---------------------------------------------------------------------------------------------


def _driver(fake_clone: SimpleNamespace, **kwargs) -> MasprDriver:
    """A driver whose "helper environment" is the test interpreter and whose clone is the fake one."""
    return MasprDriver(root=fake_clone.root, python=Path(sys.executable), **kwargs)


@pytest.fixture
def probes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Where the stand-ins of upstream's module and ``torch`` record what they saw."""
    probe, threads = tmp_path / "probe.json", tmp_path / "threads.txt"
    monkeypatch.setenv("T190_PROBE", str(probe))
    monkeypatch.setenv("T190_THREADS", str(threads))
    return SimpleNamespace(probe=probe, threads=threads)


def test_the_driver_answers_a_batch_in_one_process_by_calling_upstreams_route(
    fake_clone: SimpleNamespace, probes: SimpleNamespace, tmp_path: Path
) -> None:
    lines: list[str] = []
    driver = _driver(fake_clone, threads=3, on_line=lines.append)
    answers = driver.predict_many(["AA", "NONE", "A"], k=3)
    assert answers == [
        [["Val", "Leu", "Orn"], ["Val", "Leu", "Orn"]],
        "No A-domains found in the input sequence.",  # upstream's own detail, verbatim
        [["Val", "Leu", "Orn"]],
    ]
    assert driver.runs == 1  # one process: the model loads once for the whole batch
    assert [line.split(":")[0] for line in lines] == ["MASPR 1/3 (2 aa)", "MASPR 2/3 (4 aa)", "MASPR 3/3 (1 aa)"]
    assert "No A-domains found" in lines[1]
    # what the process looked like: upstream imported from the clone (its relative paths resolve
    # there), in isolated mode, with the torch cache the pre-flight verified and the job's threads
    probe = json.loads(probes.probe.read_text(encoding="utf-8"))
    assert Path(probe["cwd"]).resolve() == fake_clone.root.resolve()
    assert Path(probe["path0"]).resolve() == fake_clone.root.resolve()
    assert probe["isolated"] == 1
    assert probe["torch_home"] == str(tmp_path / "torch")
    assert probes.threads.read_text(encoding="utf-8") == "3"
    assert probe["pid"] != os.getpid()
    assert driver.predict_many([], k=3) == []  # nothing to ask, no process
    assert driver.runs == 1


def test_the_driver_command_runs_a_file_by_path_and_has_no_server_in_it(
    fake_clone: SimpleNamespace, probes: SimpleNamespace
) -> None:
    started: list[dict] = []
    real_popen = subprocess.Popen

    def recording(cmd, **kwargs):
        started.append({"cmd": list(cmd), **kwargs})
        return real_popen(cmd, **kwargs)

    with patch("funsuite_bgc_np.maspr.subprocess.Popen", side_effect=recording):
        _driver(fake_clone).predict_many(["A"], k=1)
    # the pre-flight probes (`aden_predict --version`, git) go through Popen too: take the driver's
    (call,) = [c for c in started if str(maspr.MASPR_DRIVER_SCRIPT) in c["cmd"]]
    cmd = call["cmd"]
    assert cmd[:3] == [sys.executable, "-I", str(maspr.MASPR_DRIVER_SCRIPT)]
    assert Path(cmd[3]).name == "request.json" and Path(cmd[4]).name == "response.json"
    assert not any("uvicorn" in part or "--port" in part or part.startswith("http") for part in cmd)
    assert Path(call["cwd"]) == fake_clone.root
    assert call["stdin"] == subprocess.DEVNULL  # a driver reads its request from a file (T117)
    assert call["start_new_session"] is True  # the time limit kills the whole group
    assert call["env"]["PATH"].split(os.pathsep)[0] == str(Path(sys.executable).parent)
    assert "PYTHONPATH" not in call["env"]


def test_the_driver_file_imports_nothing_of_the_package() -> None:
    """funsuite-maspr carries no funsuite package: the driver is a file run by path (stdlib, torch,
    upstream's module)."""
    tree = ast.parse(Path(maspr_driver.__file__).read_text(encoding="utf-8"))
    top_level = {
        alias.name.split(".")[0]
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {node.module.split(".")[0] for node in tree.body if isinstance(node, ast.ImportFrom) and node.module}
    assert top_level <= set(sys.stdlib_module_names)
    assert not any(isinstance(node, ast.ImportFrom) and node.level for node in ast.walk(tree))
    deferred = {
        alias.name
        for func in ast.walk(tree)
        if isinstance(func, ast.FunctionDef)
        for node in ast.walk(func)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert deferred == {"torch", "maspr_server"}


def test_a_driver_that_fails_fails_the_batch_loudly_never_as_no_a_domain(
    fake_clone: SimpleNamespace, probes: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("T190_CRASH", "ESM-2 weights cannot be loaded")
    with pytest.raises(MasprDriverError, match="exited with 1 before answering") as info:
        _driver(fake_clone).predict_many(["A"], k=1)
    assert "ESM-2 weights cannot be loaded" in str(info.value)  # upstream's traceback comes back


def test_a_driver_past_its_time_limit_is_killed(
    fake_clone: SimpleNamespace, probes: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("T190_HANG", "1")
    limit = TimeLimit.fixed("the MASPR driver", 2, "--timeout-min, or timeouts.maspr in config/config.yaml")
    with pytest.raises(ToolTimeoutError, match="timeouts.maspr"):
        _driver(fake_clone, time_limit=limit).predict_many(["A"], k=1)
    probe = json.loads(probes.probe.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(probe["pid"], 0)  # the process (group) is gone


def test_the_driver_refuses_to_start_without_env_or_assets(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(MasprDriverError, match="FUNSUITE_MASPR_ENV"):
        MasprDriver(root=fake_clone.root, python=tmp_path / "nope").predict_many(["A"])
    monkeypatch.setattr(maspr, "MASPR_MODEL_SIZE", 1)
    with pytest.raises(MasprDriverError, match="model weights"):
        _driver(fake_clone).predict_many(["A"])


def test_an_answer_that_breaks_the_contract_is_a_driver_error_not_a_refusal() -> None:
    answers = MasprDriver._answers
    good = {"answers": [{"key": "0", "predictions": [["Val"]]}, {"key": "1", "error": "No A-domains found."}]}
    assert answers(["x", "y"], good) == [[["Val"]], "No A-domains found."]
    for bad in (
        None,
        {"answers": "nope"},
        {"answers": [{"key": "0", "predictions": [["Val"]]}]},  # one answer short
        {"answers": [{"key": "1", "predictions": [["Val"]]}, {"key": "0", "error": "x"}]},  # out of order
        {"answers": [{"key": "0", "predictions": [[1]]}, {"key": "1", "error": "x"}]},  # not labels
        {"answers": [{"key": "0"}, {"key": "1", "error": "x"}]},
    ):
        with pytest.raises(MasprDriverError):
            answers(["x", "y"], bad)


def test_the_driver_script_calls_upstream_and_returns_its_detail_verbatim(tmp_path: Path) -> None:
    """``run_batch`` / ``main`` on a stand-in module: upstream's refusal is data, anything else ends the batch."""
    upstream = SimpleNamespace()

    class HTTPException(Exception):
        def __init__(self, detail: str) -> None:
            super().__init__(detail)
            self.detail = detail

    def route(request):
        if request.sequence == "NONE":
            raise HTTPException("No A-domains found in the input sequence.")
        if request.sequence == "BOOM":
            raise ZeroDivisionError("a bug upstream did not turn into an HTTP 500")
        return SimpleNamespace(predictions=[["Val", "Leu"][: request.k]])

    upstream.predict = route
    upstream.PredictionRequest = lambda sequence, k: SimpleNamespace(sequence=sequence, k=k)
    upstream.HTTPException = HTTPException
    upstream.maspr_model = SimpleNamespace(device=SimpleNamespace(type="cpu"))

    request = {"queries": [{"key": "a", "sequence": "S", "k": 2}, {"key": "b", "sequence": "NONE", "k": 2}]}
    answer = maspr_driver.run_batch(request, upstream=upstream)
    assert answer["answers"] == [
        {"key": "a", "predictions": [["Val", "Leu"]]},
        {"key": "b", "error": "No A-domains found in the input sequence."},
    ]
    assert answer["device"] == "cpu"

    req, resp = tmp_path / "req.json", tmp_path / "resp.json"
    req.write_text(json.dumps(request), encoding="utf-8")
    assert maspr_driver.main([str(req), str(resp)], upstream=upstream) == 0
    assert json.loads(resp.read_text(encoding="utf-8"))["answers"][1]["key"] == "b"
    assert not (tmp_path / "resp.json.partial").exists()

    resp.unlink()
    req.write_text(json.dumps({"queries": [{"key": "c", "sequence": "BOOM", "k": 1}]}), encoding="utf-8")
    assert maspr_driver.main([str(req), str(resp)], upstream=upstream) == 1  # the batch fails: no answer
    assert not resp.exists()
    assert maspr_driver.main([str(req)], upstream=upstream) == 2
    assert maspr_driver.main([str(tmp_path / "missing.json"), str(resp)], upstream=upstream) == 2


def test_the_retired_startup_timeout_names_what_replaced_it() -> None:
    message = maspr.RETIRED_STARTUP_TIMEOUT_MESSAGE
    assert "--timeout-min" in message and "timeouts.maspr" in message and "timeouts.step2" in message
    assert "no longer runs a server" in message


def test_upstream_entry_problem_reads_the_file_without_importing_it(tmp_path: Path) -> None:
    ok = tmp_path / "ok.py"
    ok.write_text(FAKE_UPSTREAM, encoding="utf-8")
    assert upstream_entry_problem(ok) is None
    bad = tmp_path / "bad.py"
    bad.write_text("raise SystemExit('would run if imported')\n", encoding="utf-8")
    assert "does not define predict, PredictionRequest, maspr_model" in upstream_entry_problem(bad)
    broken = tmp_path / "broken.py"
    broken.write_text("def (:\n", encoding="utf-8")
    assert "cannot be read as Python" in upstream_entry_problem(broken)
    assert "cannot be read as Python" in upstream_entry_problem(tmp_path / "absent.py")


# ---------------------------------------------------------------------------------------------
# Host-capability checks that keep an unusable install from looking healthy
# ---------------------------------------------------------------------------------------------


def test_a_binary_that_cannot_run_here_is_an_installation_failure(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Upstream ships x86-64 builds only; a host that cannot execute them must fail the pre-flight.

    Without this the server answers HTTP 500 per sequence and the whole sample comes back
    `not_computed`, which is a silent degradation rather than the loud failure the rules require.
    """
    assert missing_maspr_assets() == []

    binary = fake_clone.root / "osx_aden_predict"
    binary.write_text("#!/bin/sh\nexit 86\n", encoding="utf-8")
    binary.chmod(0o755)
    monkeypatch.setattr(
        maspr,
        "MASPR_BINARIES",
        {"Darwin": ("osx_aden_predict", binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest())},
    )
    (msg,) = maspr_asset_problems()["aden_predict"]
    assert "exited 86" in msg and "Rosetta 2" in msg
    assert check_maspr_health()["assets"]["aden_predict"] is False


def test_a_tampered_binary_is_rejected_by_its_pinned_sha256(fake_clone: SimpleNamespace) -> None:
    binary = fake_clone.root / "osx_aden_predict"
    data = bytearray(binary.read_bytes())
    data[0:1] = b"#" if data[0:1] != b"#" else b"!"
    binary.write_bytes(bytes(data))  # same length, different content
    (msg,) = maspr_asset_problems()["aden_predict"]
    assert "pinned sha256" in msg


# ---------------------------------------------------------------------------------------------
# Failure paths that a silent regression would otherwise walk through
# ---------------------------------------------------------------------------------------------


def test_a_missing_or_truncated_binary_is_named(fake_clone: SimpleNamespace) -> None:
    binary = fake_clone.root / "osx_aden_predict"
    binary.write_bytes(b"x")  # same name, wrong size
    (msg,) = maspr_asset_problems()["aden_predict"]
    assert "missing or truncated" in msg and "expected" in msg
    binary.unlink()
    (msg,) = maspr_asset_problems()["aden_predict"]
    assert "missing or truncated" in msg


def test_a_clone_without_git_metadata_cannot_be_pinned(fake_clone: SimpleNamespace) -> None:
    shutil.rmtree(fake_clone.root / ".git")
    (msg,) = maspr_asset_problems()["upstream_clone"]
    assert "not a git checkout" in msg and maspr.MASPR_PINNED_SHA in msg


def test_bootstrap_fails_when_an_asset_is_still_missing_afterwards(
    fake_clone: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The final gate is what makes `funsuite setup` fail instead of reporting a broken install."""
    monkeypatch.setattr(maspr, "MASPR_MODEL_SIZE", 999_999)
    with (
        patch("funsuite_bgc_np.maspr._download", side_effect=AssertionError("no download expected")),
        pytest.raises(RuntimeError, match="MASPR bootstrap incomplete"),
    ):
        bootstrap_maspr()


def test_current_interpreter_is_used_only_when_it_carries_the_whole_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FUNSUITE_MASPR_ENV", raising=False)
    with patch("funsuite_bgc_np.maspr.importlib.util.find_spec", return_value=object()):
        assert maspr_env_python() == Path(sys.executable)
    # one missing module is enough to disqualify it: a partial environment is not the helper env
    for missing in ("fastapi", "esm", "torch"):
        with patch(
            "funsuite_bgc_np.maspr.importlib.util.find_spec",
            side_effect=lambda name, _m=missing: None if name == _m else object(),
        ):
            assert maspr_env_python() is None, missing


