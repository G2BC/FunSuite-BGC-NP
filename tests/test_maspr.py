"""Tests for the MASPR wrapper module (T37): assets, bootstrap, HTTP client and server launcher.

The upstream server is never run here: the HTTP layer is exercised against a stdlib stub that
answers exactly like ``maspr_server.py`` (``{"predictions": [[label, ...], ...]}`` and HTTP 500
with a ``detail``), and the launcher against a fake interpreter script.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import stat
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from funsuite_bgc_np import maspr
from funsuite_bgc_np.maspr import (
    MASPR_PACKAGES,
    MasprClient,
    MasprPredictionError,
    MasprServer,
    MasprServerError,
    bootstrap_maspr,
    check_maspr_health,
    load_upstream_substrate_smiles,
    maspr_asset_problems,
    maspr_env_python,
    missing_maspr_assets,
    probe_packages,
    torch_hub_checkpoints_dir,
)

FAKE_SMILES = {"Val": "CC(C)C(C(=O)O)N", "Leu": "CC(C)CC(C(=O)O)N", "Orn": "C(CC(C(=O)O)N)CN"}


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
    assert not any(health["packages"].values())
    assert "FUNSUITE_MASPR_ENV" in health["errors"][0] and "maspr.yaml" in health["errors"][0]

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

    with patch("funsuite_bgc_np.maspr.probe_packages", return_value={**all_ok, "torch": False, "uvicorn": False}):
        health = check_maspr_health(env)
    assert health["ready"] is False
    assert "torch, uvicorn" in health["errors"][0] and "maspr.yaml" in health["errors"][0]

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
# HTTP client against a stub that answers like maspr_server.py
# ---------------------------------------------------------------------------------------------


class _StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:  # silence
        pass

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/openapi.json":
            self._send(200, {"openapi": "3.1.0"})
        else:
            self._send(404, {"detail": "Not Found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(length).decode("utf-8"))
        self.server.requests.append(req)  # type: ignore[attr-defined]
        seq = req["sequence"]
        if seq == "NONE":
            self._send(500, {"detail": "No A-domains found in the input sequence."})
        elif seq == "BAD":
            self._send(200, {"foo": 1})
        elif seq == "HTML":
            body = b"<html>proxy interception page</html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            k = req["k"]
            self._send(200, {"predictions": [["Val", "Leu", "Orn", "Ala", "Gly"][:k]] * seq.count("A")})


@pytest.fixture
def stub_server():
    server = HTTPServer(("127.0.0.1", 0), _StubHandler)
    server.requests = []  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def test_client_parses_predictions_and_surfaces_server_errors(stub_server: HTTPServer) -> None:
    client = MasprClient(f"http://127.0.0.1:{stub_server.server_port}")
    assert client.is_ready() is True
    assert client.predict("AA", k=3) == [["Val", "Leu", "Orn"], ["Val", "Leu", "Orn"]]
    assert stub_server.requests[-1] == {"sequence": "AA", "k": 3}
    with pytest.raises(MasprPredictionError, match="HTTP 500: No A-domains found"):
        client.predict("NONE")
    with pytest.raises(MasprServerError, match="unexpected payload"):
        client.predict("BAD")


def test_client_reports_an_unreachable_server() -> None:
    with HTTPServer(("127.0.0.1", 0), _StubHandler) as probe:
        port = probe.server_port
    client = MasprClient(f"http://127.0.0.1:{port}")
    assert client.is_ready() is False
    with pytest.raises(MasprServerError, match="unreachable"):
        client.predict("AA")


# ---------------------------------------------------------------------------------------------
# Server launcher with fake interpreters
# ---------------------------------------------------------------------------------------------


def _fake_python(tmp_path: Path, body: str) -> Path:
    """A fake helper-env interpreter: a shell script that ignores uvicorn's argv and runs ``body``."""
    script = tmp_path / "env" / "bin" / "python"
    script.parent.mkdir(parents=True, exist_ok=True)
    server_py = tmp_path / "serve.py"
    server_py.write_text(body, encoding="utf-8")
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{server_py}" "$@"\n', encoding="utf-8")
    script.chmod(0o755)
    return script


def test_server_refuses_to_start_without_env_or_assets(
    fake_clone: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(MasprServerError, match="FUNSUITE_MASPR_ENV"):
        MasprServer(python=tmp_path / "nope").start()
    python = _fake_python(tmp_path, "raise SystemExit(0)\n")
    monkeypatch.setattr(maspr, "MASPR_MODEL_SIZE", 1)
    with pytest.raises(MasprServerError, match="model weights"):
        MasprServer(python=python).start()


def test_server_reports_an_interpreter_that_exits_before_serving(
    fake_clone: SimpleNamespace, tmp_path: Path
) -> None:
    python = _fake_python(tmp_path, "import sys\nprint('boom: no module named esm')\nsys.exit(3)\n")
    server = MasprServer(python=python, startup_timeout=30, log_file=tmp_path / "srv.log")
    with pytest.raises(MasprServerError, match="exited with code 3") as info:
        server.start()
    assert "boom" in str(info.value)
    # the failed start cleans up after itself: no live process, no open log handle
    assert server.process is None
    assert server._log_handle is None


def test_server_start_waits_for_the_port_then_stop_terminates(
    fake_clone: SimpleNamespace, tmp_path: Path
) -> None:
    body = (
        "import json, sys\n"
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
        "port = int(sys.argv[sys.argv.index('--port') + 1])\n"
        "assert sys.argv[1:4] == ['-m', 'uvicorn', 'maspr_server:app'], sys.argv\n"
        "assert port == 0, 'the port must be left to the kernel'\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def log_message(self, *a): pass\n"
        "    def _send(self, payload):\n"
        "        b = json.dumps(payload).encode(); self.send_response(200)\n"
        "        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)\n"
        "    def do_GET(self): self._send({'openapi': '3.1.0'})\n"
        "    def do_POST(self):\n"
        "        self.rfile.read(int(self.headers.get('Content-Length', '0')))\n"
        "        self._send({'predictions': [['Orn', 'Val']]})\n"
        "import os, pathlib\n"
        # record what the child actually inherited, so the test asserts on the child's env
        f"pathlib.Path({str(tmp_path / 'child_torch_home.txt')!r}).write_text(os.environ.get('TORCH_HOME', ''), encoding='utf-8')\n"
        "srv = HTTPServer(('127.0.0.1', port), H)\n"
        # uvicorn's banner is how the wrapper learns the port that was actually bound
        "print('INFO:     Uvicorn running on http://127.0.0.1:%d (Press CTRL+C to quit)' % srv.server_address[1], flush=True)\n"
        "srv.serve_forever()\n"
    )
    python = _fake_python(tmp_path, body)
    torch_home_seen = tmp_path / "child_torch_home.txt"
    server = MasprServer(python=python, startup_timeout=60, log_file=tmp_path / "srv.log")
    client = server.start()
    try:
        assert server.process is not None and server.process.poll() is None
        assert server.port and server.port > 0  # read back from uvicorn's banner, not pre-chosen
        assert client.predict("SEQ", k=2) == [["Orn", "Val"]]
        # the SERVER process must read the ESM-2 files the pre-flight verified
        assert torch_home_seen.read_text(encoding="utf-8") == str(tmp_path / "torch")
    finally:
        server.stop()
    assert server.process is None
    assert client.is_ready() is False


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


def test_loopback_requests_ignore_a_configured_proxy(
    stub_server: HTTPServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A site-wide http_proxy must not swallow requests to the server on localhost."""
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("all_proxy", "http://127.0.0.1:9")
    client = MasprClient(f"http://127.0.0.1:{stub_server.server_port}")
    assert client.is_ready() is True
    assert client.predict("A", k=1) == [["Val"]]


def test_a_200_that_is_not_the_documented_payload_is_a_server_error(stub_server: HTTPServer) -> None:
    """Another listener on the port answers 200 text/html: that is never a per-sequence answer."""
    client = MasprClient(f"http://127.0.0.1:{stub_server.server_port}")
    with pytest.raises(MasprServerError, match="not the documented"):
        client.predict("HTML")          # body is not JSON at all
    with pytest.raises(MasprServerError, match="unexpected payload"):
        client.predict("BAD")           # JSON, but not {"predictions": [[...]]}
    # Neither is a MasprPredictionError, so neither can be recorded as "this domain has no A-domain"
    for seq in ("HTML", "BAD"):
        try:
            client.predict(seq)
        except MasprServerError:
            pass
        except MasprPredictionError:  # pragma: no cover - would be the bug
            raise AssertionError(f"{seq} was misclassified as a per-sequence answer") from None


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
    for missing in ("uvicorn", "fastapi", "esm"):
        with patch(
            "funsuite_bgc_np.maspr.importlib.util.find_spec",
            side_effect=lambda name, _m=missing: None if name == _m else object(),
        ):
            assert maspr_env_python() is None, missing


def test_a_500_whose_body_is_not_json_still_raises_a_prediction_error(tmp_path: Path) -> None:
    """Upstream always sends {"detail": ...}; a proxy's HTML 500 must not crash the run."""

    class _Html500(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            body = b"<html>gateway error</html>"
            self.send_response(500)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), _Html500)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = MasprClient(f"http://127.0.0.1:{server.server_port}")
        with pytest.raises(MasprPredictionError, match="HTTP 500"):
            client.predict("SEQ")
    finally:
        server.shutdown()
        server.server_close()


def test_a_server_that_never_serves_times_out_and_is_stopped(
    fake_clone: SimpleNamespace, tmp_path: Path
) -> None:
    python = _fake_python(tmp_path, "import time\ntime.sleep(300)\n")
    server = MasprServer(python=python, startup_timeout=3, log_file=tmp_path / "srv.log")
    with pytest.raises(MasprServerError, match="did not become ready within"):
        server.start()
    assert server.process is None and server._log_handle is None


def test_without_a_log_file_the_server_still_reports_why_it_failed(
    fake_clone: SimpleNamespace, tmp_path: Path
) -> None:
    """The default temp log is what carries upstream's traceback back to the user."""
    python = _fake_python(tmp_path, "import sys\nprint('ModuleNotFoundError: esm')\nsys.exit(1)\n")
    server = MasprServer(python=python, startup_timeout=30)
    assert server.log_file is None
    with pytest.raises(MasprServerError, match="ModuleNotFoundError"):
        server.start()
    assert server.log_file is not None and Path(server.log_file).is_file()
