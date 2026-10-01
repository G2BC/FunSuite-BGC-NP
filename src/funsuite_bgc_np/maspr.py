"""MASPR wrapper: the upstream A-domain substrate predictor, run through its own server (T37).

MASPR (Adduri et al. 2025, *bioRxiv*, https://doi.org/10.1101/2025.01.13.632878) predicts the
substrate of NRPS adenylation (A) domains from ESM-2 650M embeddings of the ten Stachelhaus
residues. The upstream repository (https://github.com/abhinadduri/MASPR, no releases) is
cloned at the pinned commit :data:`MASPR_PINNED_SHA` into ``third_party/maspr`` and nothing
of it is modified or re-implemented here:

* ``maspr_server.py`` (FastAPI) is the inference entry point. At import it loads ESM-2 650M
  through ``esm.pretrained.esm2_t33_650M_UR50D()`` (read from the torch hub cache) and
  ``maspr_model.pt`` (6,176,124 bytes, shipped in the tree), then serves ``POST /predict``
  with body ``{"sequence": <protein>, "k": <int>}`` and answers
  ``{"predictions": [[label, ...], ...]}``: one inner list per A-domain that the bundled
  ``aden_predict`` binary (``osx_aden_predict`` on macOS) extracts from the sequence, holding
  the ``k`` best substrate labels ranked by cosine distance in fingerprint space
  (``maspr_server.py`` lines 143-149 and 155-167). **No probability is returned**, so every
  FunSuite record carries ``confidence = null``.
* ``substrate_smiles.py`` holds ``sub_to_smiles``, the label -> SMILES table the model was
  trained on; labels are mapped to SMILES by importing that file from the clone.
* ``aden_predict`` / ``osx_aden_predict`` are x86-64 binaries (ELF x86-64 and Mach-O x86_64):
  on Apple silicon they run under Rosetta 2, on linux-aarch64 there is no binary at all.

What FunSuite adds is plumbing only: launching ``uvicorn maspr_server:app`` in the helper
environment (``workflow/envs/maspr.yaml``, conda env ``funsuite-maspr``, reached through
``FUNSUITE_MASPR_ENV`` exactly as the MEME Suite is reached through ``FUNSUITE_MEME_DIR``;
its pins ``numpy==1.24.3`` / ``pandas==1.4.2`` / ``scikit-learn==1.0.2`` cannot share an
environment with the funsuite package), waiting for the port, choosing which slice of a protein
to send, and aligning the answers to Step 2's domain records
(``step2_structure_predictor.MasprRunner``). Nothing is downloaded at run time:
:func:`bootstrap_maspr` (``funsuite setup`` / ``funsuite bootstrap-maspr``) clones the
repository, checks out the pinned commit and prefetches the ESM-2 files into the torch hub
cache; :func:`check_maspr_health` is the pre-flight that every execution path runs first.

Verified on this host (darwin/arm64, CPU, 2026-09-23): the helper environment builds, the server
loads ESM-2 650M and ``maspr_model.pt`` and serves ``/predict``, and ``funsuite maspr`` called 19
of the 28 distinct Tier A A-domains of *Penicillium* cf. *maximae* GCA_014839625.1 (14 from
whole-gene queries, 5 from domain windows). The x86-64 ``osx_aden_predict`` ran under Rosetta 2.
The 9 uncalled domains carry upstream's own messages ("No A-domains found in the input sequence.",
"no alignment to a domain found"): ``aden_predict`` recognises only a complete adenylation domain
and is lossy on long multi-modular fungal NRPS proteins. Untested anywhere: linux-x86-64 (where
``aden_predict`` is the ELF build) and CUDA.
"""

from __future__ import annotations

import hashlib
import http.client
import importlib.util
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .bgc_mac_map import (
    ASSET_FILES,
    ESM_ASSETS,
    _download,
    _size_ok,
)
from .bgc_mac_map import torch_hub_checkpoints_dir as _bgc_torch_hub_checkpoints_dir
from .defaults import thread_environment
from .reporting import run_installation
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import module_status

logger = logging.getLogger("funsuite.maspr")

# ---------------------------------------------------------------------------------------------
# Upstream pin (verified against the clone on 2026-09-23)
# ---------------------------------------------------------------------------------------------

MASPR_REPO_URL = "https://github.com/abhinadduri/MASPR"
#: Commit "added macos support", 2024-10-16: the last upstream commit, which added
#: ``maspr_server.py`` (previous commit) and ``osx_aden_predict``.
MASPR_PINNED_SHA = "bf975f77b379245e0a98dbe17079389da80dbe99"
MASPR_TOOL = "MASPR"
#: Number of ranked labels requested per A-domain: what upstream's own
#: ``process_adomain.py`` prints (``sorted_outputs[:, :5]``).
MASPR_DEFAULT_K = 5
#: Residues appended after an antiSMASH ``AMP-binding`` feature when one domain is retried on
#: its own window of the parent protein. ``aden_predict`` aligns only a *complete* adenylation
#: domain: it reproduces the published Stachelhaus codes of MASPR's own training records, whose
#: ``adomain_sequence`` values run ~550-575 aa, while antiSMASH's feature covers ~300-400 aa and
#: is rejected with "no alignment to a domain found". 250 extra residues bring the window into
#: that range (measured on *Penicillium* cf. *maximae* GCA_014839625.1: windows of 640-690 aa
#: yielded 541-591 aa A-domains, bare features yielded none). Override with ``--maspr-flank``.
MASPR_DEFAULT_FLANK = 250
MASPR_ENV_VAR = "FUNSUITE_MASPR_ENV"
MASPR_DIR_VAR = asset_dir_variable("maspr")

MASPR_MODEL_FILE = "maspr_model.pt"
MASPR_MODEL_SIZE = 6_176_124
MASPR_MODEL_SHA256 = "f922307dde272be47396e8ba2b5c570ba3e6b0bf80a52094ab7b99c72f4e2de9"

#: ``platform.system()`` -> the ``aden_predict`` binary ``maspr_server.py`` calls (lines 82-86),
#: with its byte size and sha256 in the pinned tree. Both are x86-64 builds.
MASPR_BINARIES: dict[str, tuple[str, int, str]] = {
    "Linux": (
        "aden_predict",
        11_652_032,
        "2f15579eca2ff734cfa98521a79eb2e5b7b11f88e95e8468a25ae0cc5bb6aa23",
    ),
    "Darwin": (
        "osx_aden_predict",
        10_108_080,
        "70f869b8cb273af04a869ecab7e5da8bfb6595bcfeab998cbbd84e45803577cd",
    ),
}

#: Upstream modules ``maspr_server.py`` imports (plus the requirements file the env is built from).
MASPR_SOURCE_FILES: tuple[str, ...] = (
    "maspr_server.py",
    "substrate_smiles.py",
    "optimal_fingerprint.py",
    "metrics.py",
    "train_maspr.py",
    "requirements.txt",
)

#: Import names probed inside the helper environment -> pip names (upstream requirements.txt).
MASPR_PACKAGES: dict[str, str] = {
    "esm": "fair-esm",
    "torch": "torch",
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "rdkit": "rdkit",
    "sklearn": "scikit-learn",
    "pandas": "pandas",
    "numpy": "numpy",
}

MASPR_HELPER_ENV_HINT = (
    "'funsuite setup' creates workflow/envs/maspr.yaml (conda env 'funsuite-maspr') and stores "
    f"{MASPR_ENV_VAR} in the funsuite environments; otherwise point {MASPR_ENV_VAR} (or "
    "--maspr-env / step2.maspr_env) at that environment's prefix or bin/ directory; nothing is "
    "installed at run time"
)


class MasprServerError(RuntimeError):
    """The MASPR server could not be started or reached."""


class MasprPredictionError(RuntimeError):
    """The MASPR server answered a request with an error (its ``detail`` is the message)."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def maspr_root() -> Path:
    """Upstream clone: ``FUNSUITE_MASPR_DIR`` or ``third_party/maspr`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("maspr")


def torch_home() -> Path:
    """``TORCH_HOME`` as torch resolves it (``$TORCH_HOME``, else ``$XDG_CACHE_HOME/torch``, else ``~/.cache/torch``).

    Computed without importing torch, which the calling environment may not have.
    """
    raw = os.environ.get("TORCH_HOME")
    if raw:
        return Path(raw).expanduser()
    cache = os.environ.get("XDG_CACHE_HOME")
    base = Path(cache).expanduser() if cache else Path.home() / ".cache"
    return base / "torch"


#: Where ``esm.pretrained.esm2_t33_650M_UR50D()`` reads its two files. Shared with the
#: BGC-MAC/BGC-MAP bootstrapper so both fill one cache (they download the same two files).
torch_hub_checkpoints_dir = _bgc_torch_hub_checkpoints_dir


def platform_aden_binary(system: str | None = None) -> tuple[str, int, str] | None:
    """``(name, size, sha256)`` of the ``aden_predict`` build for this platform, or ``None``."""
    return MASPR_BINARIES.get(system or platform.system())


def maspr_env_python(explicit: str | Path | None = None) -> Path | None:
    """Interpreter of the helper environment, or ``None`` when none is configured.

    An explicit value (``--maspr-env`` / ``step2.maspr_env``) beats ``FUNSUITE_MASPR_ENV``.
    Both may name the environment prefix or its ``bin/`` directory. Without either, the
    current interpreter is used only when it can already import ``uvicorn``, ``fastapi`` and
    ``esm`` (a single environment that carries everything).
    """
    raw = explicit or os.environ.get(MASPR_ENV_VAR)
    if raw:
        base = Path(raw).expanduser().resolve()
        for candidate in (base / "python", base / "bin" / "python"):
            if candidate.is_file():
                return candidate
        return base / "bin" / "python"  # reported as missing by the health check
    if all(importlib.util.find_spec(m) is not None for m in ("uvicorn", "fastapi", "esm")):
        return Path(sys.executable)
    return None


def clone_commit(root: Path | None = None) -> str | None:
    """Full commit of the clone's HEAD, or ``None`` when it is not a git checkout."""
    root = root or maspr_root()
    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return None
    try:
        res = subprocess.run(
            [git, "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def _sha256(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------


MASPR_ASSET_KEYS: tuple[str, ...] = ("upstream_clone", "maspr_model", "aden_predict", "esm2_650M")


def maspr_asset_problems(
    root: Path | None = None,
    hub_dir: Path | None = None,
    system: str | None = None,
) -> dict[str, list[str]]:
    """Problems per asset key (``MASPR_ASSET_KEYS``); every list empty when MASPR is ready.

    Covers the clone (source files present, HEAD at the pinned commit), the model (size and
    sha256), the platform ``aden_predict`` build (size, executable bit) and the two ESM-2
    files in the torch hub cache (size). Nothing is downloaded.
    """
    root = root or maspr_root()
    hub_dir = hub_dir or torch_hub_checkpoints_dir()
    problems: dict[str, list[str]] = {key: [] for key in MASPR_ASSET_KEYS}
    setup_hint = "Run 'funsuite setup' or 'funsuite bootstrap-maspr' during installation."

    missing_sources = [name for name in MASPR_SOURCE_FILES if not (root / name).is_file()]
    if missing_sources:
        problems["upstream_clone"].append(
            f"Upstream MASPR clone missing or incomplete at {root} "
            f"({', '.join(missing_sources)} absent). {setup_hint}{asset_root_hint('maspr')}"
        )
    else:
        head = clone_commit(root)
        if head is None:
            problems["upstream_clone"].append(
                f"MASPR clone at {root} is not a git checkout, so its commit cannot be verified "
                f"against the pinned {MASPR_PINNED_SHA}. {setup_hint}"
            )
        elif head != MASPR_PINNED_SHA:
            problems["upstream_clone"].append(
                f"MASPR clone at {root} is at commit {head}, not the pinned {MASPR_PINNED_SHA}. "
                f"{setup_hint}"
            )

    model = root / MASPR_MODEL_FILE
    if not _size_ok(model, MASPR_MODEL_SIZE):
        problems["maspr_model"].append(
            f"MASPR model weights missing or truncated: {model} (expected {MASPR_MODEL_SIZE} "
            f"bytes). {setup_hint}"
        )
    elif _sha256(model) != MASPR_MODEL_SHA256:
        problems["maspr_model"].append(
            f"MASPR model weights at {model} do not match the pinned sha256 "
            f"{MASPR_MODEL_SHA256[:12]}...; delete the file and {setup_hint}"
        )

    build = platform_aden_binary(system)
    if build is None:
        problems["aden_predict"].append(
            f"MASPR ships no aden_predict binary for platform {system or platform.system()!r} "
            "(x86-64 Linux and macOS builds only)."
        )
    else:
        name, size, digest = build
        binary = root / name
        if not _size_ok(binary, size):
            problems["aden_predict"].append(
                f"MASPR A-domain extractor missing or truncated: {binary} (expected {size} "
                f"bytes). {setup_hint}"
            )
        elif not os.access(binary, os.X_OK):
            problems["aden_predict"].append(
                f"MASPR A-domain extractor is not executable: {binary}. {setup_hint}"
            )
        elif digest and _sha256(binary) != digest:
            problems["aden_predict"].append(
                f"MASPR A-domain extractor at {binary} does not match the pinned sha256 "
                f"{digest[:12]}...; delete the clone and {setup_hint}"
            )
        else:
            # Both builds are x86-64, so the file can be present, intact and executable and still
            # not run (linux-aarch64, or Apple silicon without Rosetta 2). Upstream reports that
            # as an ordinary HTTP 500 per sequence, which would look like "this domain has no
            # A-domain" for every domain in the sample. Proving it runs here keeps that an
            # installation failure instead of a silently empty result (7 ms).
            error = _aden_predict_error(binary)
            if error:
                problems["aden_predict"].append(error)

    for name in ESM_ASSETS:
        spec = ASSET_FILES[name]
        hub_file = hub_dir / name
        if not _size_ok(hub_file, spec["size"]):
            problems["esm2_650M"].append(
                f"ESM-2 650M file missing or truncated in the torch hub cache: {hub_file} "
                f"(expected {spec['size']} bytes). maspr_server.py loads it from there and "
                f"never downloads it at run time. {setup_hint}"
            )
    return problems


def missing_maspr_assets(
    root: Path | None = None,
    hub_dir: Path | None = None,
    system: str | None = None,
) -> list[str]:
    """Flat list of :func:`maspr_asset_problems` messages (empty when MASPR is ready)."""
    return [
        message
        for messages in maspr_asset_problems(root, hub_dir, system).values()
        for message in messages
    ]


def _aden_predict_error(binary: Path) -> str | None:
    """``None`` when ``aden_predict --version`` runs here, else why it cannot.

    Both builds upstream ships are x86-64 (``file``: ELF x86-64 and Mach-O x86_64), so this is
    what detects a host that cannot execute them at all.
    """
    try:
        res = subprocess.run(
            [str(binary), "--version"], capture_output=True, text=True, timeout=60, check=False
        )
    except OSError as exc:
        return (
            f"MASPR A-domain extractor {binary} cannot be executed on this host "
            f"({platform.machine()}): {exc}. Upstream ships x86-64 builds only: on Apple silicon "
            "install Rosetta 2 ('softwareupdate --install-rosetta'); linux-aarch64 cannot run MASPR."
        )
    except subprocess.SubprocessError as exc:
        return f"MASPR A-domain extractor {binary} did not answer '--version': {exc}"
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip()[:200]
        return (
            f"MASPR A-domain extractor {binary} exited {res.returncode} on '--version' "
            f"({platform.machine()}): {detail}. Upstream ships x86-64 builds only: on Apple "
            "silicon install Rosetta 2 ('softwareupdate --install-rosetta')."
        )
    return None


def probe_packages(python: Path, modules: dict[str, str] | None = None) -> dict[str, bool]:
    """``{pip_name: importable}`` for ``modules`` inside the interpreter ``python`` (no import runs)."""
    return module_status(python, modules or MASPR_PACKAGES)


def check_maspr_health(env: str | Path | None = None) -> dict[str, Any]:
    """Health record of the ``maspr`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the pinned clone, the model, the platform ``aden_predict`` and the ESM-2
    files; ``binaries`` the helper environment's interpreter; ``packages`` what that
    interpreter can import. Nothing is downloaded or installed.
    """
    status: dict[str, Any] = {
        "name": "maspr",
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    problems = maspr_asset_problems(maspr_root())
    for key in MASPR_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = maspr_env_python(env)
    status["binaries"]["maspr_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for pip in MASPR_PACKAGES.values():
            status["packages"][pip] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"MASPR helper environment not configured{where}: {MASPR_HELPER_ENV_HINT}."
        )
        return status

    status["packages"].update(probe_packages(python))
    missing = [pip for pip, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the MASPR helper environment {python}: "
            f"{', '.join(missing)}. They are installed when workflow/envs/maspr.yaml is created "
            "(the upstream requirements.txt pins); nothing is installed at run time."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-maspr)
# ---------------------------------------------------------------------------------------------


def _git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is required to clone MASPR during installation and is not on PATH.")
    return run_installation(
        [git, *args], what=f"MASPR installation (git {args[0]})", cwd=cwd, capture_output=True, text=True, check=False
    )


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def bootstrap_maspr(
    reporter: Any = None,
    target_dir: Path | None = None,
    hub_dir: Path | None = None,
) -> Path:
    """Clone MASPR at the pinned commit and prefetch ESM-2 650M (installation only).

    Idempotent: an existing clone is fetched and reset to :data:`MASPR_PINNED_SHA` only when
    its HEAD differs; the ESM-2 files (the same two files BGC-MAC/BGC-MAP use) are downloaded
    into the torch hub cache only when absent or truncated, and md5-verified. The Python
    packages are **not** installed here: they come from ``workflow/envs/maspr.yaml`` when that
    helper environment is created. Raises ``RuntimeError`` when the result does not pass
    :func:`missing_maspr_assets`.
    """
    root = target_dir or maspr_root()
    hub_dir = hub_dir or torch_hub_checkpoints_dir()
    _say(f"Bootstrapping MASPR (upstream clone at {MASPR_PINNED_SHA[:12]}, ESM-2 650M prefetch)...", reporter)

    if not (root / ".git").exists():
        root.parent.mkdir(parents=True, exist_ok=True)
        _say(f"Cloning {MASPR_REPO_URL} into {root}...", reporter)
        res = _git(["clone", MASPR_REPO_URL, str(root)])
        if res.returncode != 0:
            raise RuntimeError(f"Failed to clone MASPR into {root}: {res.stderr.strip()}")
    if clone_commit(root) != MASPR_PINNED_SHA:
        _say(f"Checking out the pinned commit {MASPR_PINNED_SHA}...", reporter)
        fetch = _git(["fetch", "--quiet", "origin"], cwd=root)
        if fetch.returncode != 0:
            logger.warning("git fetch in %s failed: %s", root, fetch.stderr.strip())
        res = _git(["checkout", "--quiet", "--detach", MASPR_PINNED_SHA], cwd=root)
        if res.returncode != 0:
            raise RuntimeError(
                f"Could not check out MASPR commit {MASPR_PINNED_SHA} in {root}: {res.stderr.strip()}"
            )

    for name, _size, _digest in MASPR_BINARIES.values():
        binary = root / name
        if binary.is_file() and not os.access(binary, os.X_OK):
            binary.chmod(binary.stat().st_mode | 0o755)

    hub_dir.mkdir(parents=True, exist_ok=True)
    for name in ESM_ASSETS:
        spec = ASSET_FILES[name]
        hub_file = hub_dir / name
        if _size_ok(hub_file, spec["size"]):
            continue
        if hub_file.exists():
            hub_file.unlink()
        _say(f"Downloading {name} into {hub_dir} ({spec['size']} bytes)...", reporter)
        _download(spec["url"], hub_file, reporter)
        digest = hashlib.md5()  # integrity against the published record, not security
        with open(hub_file, "rb") as handle:
            for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != spec["md5"]:
            hub_file.unlink()
            raise RuntimeError(
                f"{name} downloaded into {hub_dir} does not match the published md5 "
                f"{spec['md5']}; the corrupt file was removed. Rerun 'funsuite setup'."
            )

    problems = missing_maspr_assets(root, hub_dir)
    if problems:
        raise RuntimeError("MASPR bootstrap incomplete:\n  - " + "\n  - ".join(problems))
    _say(
        f"MASPR assets ready: {root} @ {MASPR_PINNED_SHA[:12]}, {MASPR_MODEL_FILE}, "
        f"{platform_aden_binary()[0] if platform_aden_binary() else 'no platform binary'}, "
        f"ESM-2 650M in {hub_dir}. Python packages: {MASPR_HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# Upstream label -> SMILES table
# ---------------------------------------------------------------------------------------------

_SMILES_CACHE: dict[Path, dict[str, str]] = {}


def load_upstream_substrate_smiles(root: Path | None = None) -> dict[str, str]:
    """``sub_to_smiles`` imported from the clone's ``substrate_smiles.py`` (no re-vendored copy)."""
    root = (root or maspr_root()).resolve()
    cached = _SMILES_CACHE.get(root)
    if cached is not None:
        return cached
    source = root / "substrate_smiles.py"
    if not source.is_file():
        raise FileNotFoundError(
            f"Upstream substrate_smiles.py not found at {source}: run 'funsuite setup' or "
            "'funsuite bootstrap-maspr' during installation."
        )
    spec = importlib.util.spec_from_file_location("funsuite_maspr_substrate_smiles", source)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    table = getattr(module, "sub_to_smiles", None)
    if not isinstance(table, dict) or not table:
        raise ValueError(f"{source} defines no 'sub_to_smiles' table")
    result = {str(k): str(v) for k, v in table.items()}
    _SMILES_CACHE[root] = result
    return result


# ---------------------------------------------------------------------------------------------
# Server process and HTTP client
# ---------------------------------------------------------------------------------------------


#: uvicorn's start-up banner, which names the port it actually bound ("Uvicorn running on
#: http://127.0.0.1:54056 (Press CTRL+C to quit)"). Reading the port back from it is what lets
#: the server be started with ``--port 0``: pre-selecting a free port and handing it to a process
#: that only binds minutes later (ESM-2 650M loads first) races with every other job doing the same.
_UVICORN_PORT_RE = re.compile(r"Uvicorn running on https?://[^:]+:(\d+)")


#: Opener that ignores ``http_proxy`` / ``all_proxy``: the MASPR server is on loopback, and a
#: site-wide proxy would otherwise swallow every request to it.
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class MasprClient:
    """HTTP client of a running ``maspr_server.py`` (stdlib only; usable from any environment)."""

    def __init__(self, base_url: str, timeout: float = 900.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def is_ready(self) -> bool:
        """True once FastAPI answers ``GET /openapi.json`` (the app is importable and serving)."""
        try:
            with _NO_PROXY_OPENER.open(f"{self.base_url}/openapi.json", timeout=5) as resp:
                return resp.status == 200
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
            return False

    def predict(self, sequence: str, k: int = MASPR_DEFAULT_K) -> list[list[str]]:
        """``POST /predict`` -> one ranked label list per A-domain found in ``sequence``.

        Raises :class:`MasprPredictionError` with the server's ``detail`` (for example
        ``No A-domains found in the input sequence.``) and :class:`MasprServerError` when
        the server cannot be reached or answers something other than the documented shape.
        """
        body = json.dumps({"sequence": sequence, "k": int(k)}).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/predict",
            data=body,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with _NO_PROXY_OPENER.open(request, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (ValueError, UnicodeDecodeError, http.client.HTTPException) as exc:
            # A 200 that is not the documented JSON (another listener on the port, a truncated
            # body): an environment problem, never a statement about this sequence.
            raise MasprServerError(
                f"MASPR server at {self.base_url} answered something that is not the documented "
                f"JSON payload: {type(exc).__name__}: {exc}"
            ) from exc
        except urllib.error.HTTPError as exc:
            detail = exc.reason
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("detail", detail)
            except (ValueError, OSError):
                pass
            raise MasprPredictionError(f"MASPR server HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise MasprServerError(f"MASPR server unreachable at {self.base_url}: {exc}") from exc
        predictions = payload.get("predictions") if isinstance(payload, dict) else None
        if not isinstance(predictions, list) or not all(
            isinstance(row, list) and all(isinstance(label, str) for label in row)
            for row in predictions
        ):
            raise MasprServerError(
                f"MASPR server answered an unexpected payload (expected "
                f'{{"predictions": [[label, ...], ...]}}): {str(payload)[:200]}'
            )
        return [list(row) for row in predictions]


class MasprServer:
    """``uvicorn maspr_server:app`` in the helper environment, bound to a free loopback port.

    The working directory is the clone, because ``maspr_server.py`` opens ``maspr_model.pt``
    and ``./osx_aden_predict`` / ``./aden_predict`` by relative path. ``TORCH_HOME`` is passed
    explicitly so the server reads the ESM-2 files the pre-flight verified. The process is
    terminated by :meth:`stop` (also on context exit and object deletion).
    """

    def __init__(
        self,
        root: Path | None = None,
        python: str | Path | None = None,
        host: str = "127.0.0.1",
        port: int | None = None,
        startup_timeout: float = 900.0,
        request_timeout: float = 900.0,
        log_file: Path | None = None,
        threads: int | None = None,
    ) -> None:
        self.root = (root or maspr_root()).resolve()
        #: The job's CPU allocation: the server's torch/OpenMP/BLAS pools run with that many
        #: threads (``None``: every available CPU, T100).
        self.threads = threads
        self.python = Path(python) if python else maspr_env_python()
        self.host = host
        #: ``None`` lets uvicorn bind an ephemeral port, which :meth:`start` reads back from its
        #: banner; an explicit value is used as given.
        self.port = port
        self.startup_timeout = startup_timeout
        self.request_timeout = request_timeout
        self.log_file = log_file
        self.process: subprocess.Popen[bytes] | None = None
        self._log_handle: Any = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _port_from_log(self) -> int | None:
        """The port uvicorn reports in its banner, or ``None`` while it has not printed it."""
        if not self.log_file:
            return None
        try:
            text = Path(self.log_file).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        match = _UVICORN_PORT_RE.search(text)
        return int(match.group(1)) if match else None

    def start(self) -> MasprClient:
        """Launch the server and block until it serves, or raise :class:`MasprServerError`."""
        if self.process is not None and self.process.poll() is None:
            return MasprClient(self.url)
        if self.python is None or not Path(self.python).is_file():
            raise MasprServerError(
                f"MASPR helper environment not configured: {MASPR_HELPER_ENV_HINT}."
            )
        problems = missing_maspr_assets(self.root)
        if problems:
            raise MasprServerError("MASPR is not ready:\n  - " + "\n  - ".join(problems))

        requested_port = self.port
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP")}
        env["PATH"] = os.pathsep.join([str(Path(self.python).parent), env.get("PATH", "")])
        env["TORCH_HOME"] = str(torch_home())
        env["PYTHONUNBUFFERED"] = "1"
        env = thread_environment(self.threads, base=env)
        cmd = [
            str(self.python),
            "-m",
            "uvicorn",
            "maspr_server:app",
            "--host",
            self.host,
            "--port",
            # 0 = "any free port": uvicorn binds it itself and names it in its banner, so no
            # other process can take it between the choice and the bind.
            str(requested_port if requested_port is not None else 0),
            "--log-level",
            # info is the level at which uvicorn prints the banner the port is read from.
            "info",
        ]
        if self.log_file is None:
            fd, name = tempfile.mkstemp(prefix="maspr_server_", suffix=".log")
            os.close(fd)
            self.log_file = Path(name)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = open(self.log_file, "ab")  # noqa: SIM115  (closed in stop())
        logger.info("Starting MASPR server: %s (cwd=%s, log=%s)", " ".join(cmd), self.root, self.log_file)
        try:
            # A server that serves HTTP reads no terminal: its input is closed (T117).
            self.process = subprocess.Popen(
                cmd,
                cwd=self.root,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=self._log_handle,
                stderr=subprocess.STDOUT,
            )
        except OSError as exc:
            self._close_log()
            raise MasprServerError(f"Could not start the MASPR server ({' '.join(cmd)}): {exc}") from exc

        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                returncode = self.process.returncode
                tail = self._log_tail()
                self.stop()
                raise MasprServerError(
                    f"MASPR server exited with code {returncode} before serving. "
                    f"Log: {self.log_file}\n{tail}"
                )
            self.port = requested_port if requested_port is not None else self._port_from_log()
            if self.port is not None:
                client = MasprClient(self.url, timeout=self.request_timeout)
                if client.is_ready():
                    logger.info("MASPR server ready at %s", self.url)
                    return client
            time.sleep(1.0)
        tail = self._log_tail()
        self.stop()
        raise MasprServerError(
            f"MASPR server did not become ready within {self.startup_timeout:.0f} s "
            f"(loading ESM-2 650M on CPU can take minutes; raise --maspr-startup-timeout). "
            f"Log: {self.log_file}\n{tail}"
        )

    def _log_tail(self, lines: int = 20) -> str:
        try:
            text = Path(self.log_file).read_text(encoding="utf-8", errors="replace") if self.log_file else ""
        except OSError:
            return ""
        return "\n".join(text.splitlines()[-lines:])

    def _close_log(self) -> None:
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            except OSError:
                pass
            self._log_handle = None

    def stop(self) -> None:
        """Terminate the server (SIGTERM, then SIGKILL after 10 s)."""
        proc = self.process
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        self.process = None
        self._close_log()

    def __enter__(self) -> MasprClient:
        return self.start()

    def __exit__(self, *exc_info: object) -> None:
        self.stop()

    def __del__(self) -> None:  # pragma: no cover - safety net
        try:
            self.stop()
        except Exception as exc:  # noqa: BLE001
            logger.debug("MASPR server cleanup at deletion failed: %s", exc)
