"""MASPR wrapper: the upstream A-domain substrate predictor, run in a local batch driver (T37, T190).

MASPR (Adduri et al. 2025, *bioRxiv*, https://doi.org/10.1101/2025.01.13.632878) predicts the
substrate of NRPS adenylation (A) domains from ESM-2 650M embeddings of the ten Stachelhaus
residues. The upstream repository (https://github.com/abhinadduri/MASPR, no releases) is
cloned at the pinned commit :data:`MASPR_PINNED_SHA` into ``third_party/maspr`` and nothing
of it is modified or re-implemented here:

* ``maspr_server.py`` (FastAPI) is the inference entry point. Importing it loads ESM-2 650M
  through ``esm.pretrained.esm2_t33_650M_UR50D()`` (read from the torch hub cache) and
  ``maspr_model.pt`` (6,176,124 bytes, shipped in the tree) into ``maspr_model = MASPR()`` (line
  152) and defines one route, ``predict(request: PredictionRequest)`` (line 163): its body calls
  ``maspr_model.predict(sequence, k)`` (lines 143-149) and answers
  ``{"predictions": [[label, ...], ...]}``, one inner list per A-domain that the bundled
  ``aden_predict`` binary (``osx_aden_predict`` on macOS) extracts from the sequence, holding
  the ``k`` best substrate labels ranked by cosine distance in fingerprint space, or raises
  ``HTTPException(500, detail=str(e))`` (``No A-domains found in the input sequence.``...).
  **No probability is returned**, so every FunSuite record carries ``confidence = null``.
* ``substrate_smiles.py`` holds ``sub_to_smiles``, the label -> SMILES table the model was
  trained on; labels are mapped to SMILES by importing that file from the clone.
* ``aden_predict`` / ``osx_aden_predict`` are x86-64 binaries (ELF x86-64 and Mach-O x86_64):
  on Apple silicon they run under Rosetta 2, on linux-aarch64 there is no binary at all.

**No server runs (T190).** The module imports without serving anything (``app = FastAPI()`` is an
object nobody serves) and its route is a plain function, so :class:`MasprDriver` runs
:mod:`funsuite_bgc_np.maspr_driver` in the interpreter of the helper environment
(``workflow/envs/maspr.yaml``, conda env ``funsuite-maspr``, reached through
``FUNSUITE_MASPR_ENV`` exactly as BGC-MAC/BGC-MAP, FunBGCeX and CoreFinder reach theirs; its pins
``numpy==1.24.3`` / ``pandas==1.4.2`` / ``scikit-learn==1.0.2`` cannot share an environment with
the funsuite package, so the driver is a file run by path that imports nothing of the package):
JSON in, JSON out, the model loaded once per process, every query answered by calling upstream's
route function in that process. There is no HTTP port, no ``uvicorn``, no thread. A sample takes
**one** such process (T194): a query carries the follow-up queries that the driver asks only when
its own answer does not match what Chemical Structure expects (:class:`MasprQuery`).

What FunSuite adds is plumbing only: launching that process, choosing which slice of a protein
to send, and aligning the answers to Chemical Structure's domain records
(``chemical_structure.MasprRunner``). Nothing is downloaded at run time:
:func:`bootstrap_maspr` (``funsuite setup`` / ``funsuite bootstrap-maspr``) clones the
repository, checks out the pinned commit and prefetches the ESM-2 files into the torch hub
cache; :func:`check_maspr_health` is the pre-flight that every execution path runs first.

Verified on this host (darwin/arm64, CPU, 2026-09-23, with the server this module ran then): the
helper environment builds, upstream's module loads ESM-2 650M and ``maspr_model.pt`` and answers,
and ``funsuite maspr`` called 19 of the 28 distinct Tier A A-domains of *Penicillium* cf.
*maximae* GCA_014839625.1 (14 from whole-gene queries, 5 from domain windows). The x86-64
``osx_aden_predict`` ran under Rosetta 2. The 9 uncalled domains carry upstream's own messages
("No A-domains found in the input sequence.", "no alignment to a domain found"): ``aden_predict``
recognises only a complete adenylation domain and is lossy on long multi-modular fungal NRPS
proteins. T190 (2026-10-06) then checked that the driver answers every query exactly as that
server did (``docs/chemical_structure.md`` §4.3). Untested anywhere: linux-x86-64
(where ``aden_predict`` is the ELF build) and CUDA.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .bgc_mac_map import (
    ASSET_FILES,
    ESM_ASSETS,
    _download,
    _size_ok,
)
from .bgc_mac_map import torch_hub_checkpoints_dir as _bgc_torch_hub_checkpoints_dir
from .defaults import resolve_cpus, thread_environment
from .maspr_driver import (
    PROTOCOL_VERSION,
    UPSTREAM_MODEL_OBJECT,
    UPSTREAM_MODULE,
    UPSTREAM_REQUEST_MODEL,
    UPSTREAM_ROUTE,
)
from .reporting import TimeLimit, guard_process, run_installation
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import module_status, tool_subprocess_env, unset_variable_note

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

#: Upstream files the driver's import of ``maspr_server.py`` reads (plus the requirements file the env is built from).
MASPR_SOURCE_FILES: tuple[str, ...] = (
    "maspr_server.py",
    "substrate_smiles.py",
    "optimal_fingerprint.py",
    "metrics.py",
    "train_maspr.py",
    "requirements.txt",
)

#: Import names probed inside the helper environment -> pip names: what the driver's import of
#: upstream's ``maspr_server.py`` needs (its ``requirements.txt``, less ``uvicorn``: the env spec
#: still lists it because it mirrors that file, but nothing imports it and only a server would use
#: it, so it is not probed). ``fastapi`` and ``pydantic`` stay because the module imports them to
#: define its route and request model, which the driver calls.
MASPR_PACKAGES: dict[str, str] = {
    "esm": "fair-esm",
    "torch": "torch",
    "fastapi": "fastapi",
    "pydantic": "pydantic",
    "rdkit": "rdkit",
    "sklearn": "scikit-learn",
    "pandas": "pandas",
    "numpy": "numpy",
}

#: The file run by path in the helper environment (it imports nothing of this package).
MASPR_DRIVER_SCRIPT = Path(__file__).with_name("maspr_driver.py")
MASPR_DRIVER_NAME = "maspr_driver.py"

MASPR_HELPER_ENV_HINT = (
    "'funsuite setup' creates workflow/envs/maspr.yaml (conda env 'funsuite-maspr') and stores "
    f"{MASPR_ENV_VAR} in the funsuite environments; otherwise point {MASPR_ENV_VAR} (or "
    "--maspr-env / chemical_structure.maspr_env) at that environment's prefix or bin/ directory; nothing is "
    "installed at run time"
)

#: Why ``--maspr-startup-timeout`` / ``chemical_structure.maspr_startup_timeout`` / the adapter's
#: ``startup_timeout`` are refused (T190): refused, never read as an alias or ignored.
RETIRED_STARTUP_TIMEOUT_MESSAGE = (
    "--maspr-startup-timeout (chemical_structure.maspr_startup_timeout) was removed in T190: MASPR no longer "
    "runs a server, so there is no start-up to wait for; upstream's predictor is called by a "
    "batch driver process in the funsuite-maspr environment. Drop it: the driver run is bounded "
    "by --timeout-min (timeouts.maspr in config/config.yaml for `funsuite maspr`, timeouts.chemical_structure "
    "for `funsuite chemical-structure --engine maspr`)."
)


class MasprDriverError(RuntimeError):
    """The MASPR driver process failed as a whole: no interpreter, a crash, or no answer written."""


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

    An explicit value (``--maspr-env`` / ``chemical_structure.maspr_env``) beats ``FUNSUITE_MASPR_ENV``.
    Both may name the environment prefix or its ``bin/`` directory. Without either, the
    current interpreter is used only when it can already import ``fastapi``, ``esm`` and
    ``torch`` (a single environment that carries everything).
    """
    raw = explicit or os.environ.get(MASPR_ENV_VAR)
    if raw:
        base = Path(raw).expanduser().resolve()
        for candidate in (base / "python", base / "bin" / "python"):
            if candidate.is_file():
                return candidate
        return base / "bin" / "python"  # reported as missing by the health check
    if all(importlib.util.find_spec(m) is not None for m in ("fastapi", "esm", "torch")):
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


def upstream_entry_problem(source: Path) -> str | None:
    """Why ``maspr_server.py`` lacks what the batch driver calls, or ``None`` when it has it.

    The driver imports the module and calls its route function with its request model, then reads
    the model object's device (:mod:`funsuite_bgc_np.maspr_driver`). The file is read as text and
    parsed, never imported (importing loads ESM-2 650M), so a checkout that was edited or is not
    the pinned one is told from one that is intact.
    """
    try:
        tree = ast.parse(source.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError) as exc:
        return f"{source} cannot be read as Python ({type(exc).__name__}: {exc})"
    defined = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }
    defined |= {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    missing = [
        name
        for name in (UPSTREAM_ROUTE, UPSTREAM_REQUEST_MODEL, UPSTREAM_MODEL_OBJECT)
        if name not in defined
    ]
    if missing:
        return (
            f"{source} does not define {', '.join(missing)}, which the MASPR batch driver calls "
            f"(the pinned commit {MASPR_PINNED_SHA[:12]} does)"
        )
    return None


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
        else:
            entry = upstream_entry_problem(root / f"{UPSTREAM_MODULE}.py")
            if entry:
                problems["upstream_clone"].append(f"{entry}. {setup_hint}")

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
            # as an ordinary per-sequence error (its route's HTTP 500 detail), which would look
            # like "this domain has no A-domain" for every domain in the sample. Proving it runs
            # here keeps that an installation failure instead of a silently empty result (7 ms).
            error = _aden_predict_error(binary)
            if error:
                problems["aden_predict"].append(error)

    for name in ESM_ASSETS:
        spec = ASSET_FILES[name]
        hub_file = hub_dir / name
        if not _size_ok(hub_file, spec["size"]):
            problems["esm2_650M"].append(
                f"ESM-2 650M file missing or truncated in the torch hub cache: {hub_file} "
                f"(expected {spec['size']} bytes). upstream's maspr_server.py loads it from there and "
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

    ``assets`` covers the pinned clone (and that its ``maspr_server.py`` defines what the batch
    driver calls), the model, the platform ``aden_predict`` and the ESM-2 files; ``binaries`` the
    helper environment's interpreter; ``packages`` what that interpreter can import, which is
    what the driver's import of upstream's module needs. Nothing is downloaded or installed and
    no server or model is started.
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
        note = unset_variable_note(MASPR_ENV_VAR) if env is None else ""
        status["errors"].append(
            f"MASPR helper environment not configured{where}: {MASPR_HELPER_ENV_HINT}.{note}"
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
# Batch driver (T190): upstream's predictor in a process of funsuite-maspr, no server, no port
# ---------------------------------------------------------------------------------------------

#: What one query answers: the ranked labels of every A-domain upstream found in the sequence, or
#: upstream's own message when it refused the sequence (``No A-domains found in the input
#: sequence.``, ``Error in 'aden_predict': ...``): data about that sequence, never an error of the run.
QueryAnswer = list[list[str]] | str


@dataclass(frozen=True)
class MasprQuery:
    """One protein for the driver, and the follow-up slices of it to ask only if upstream's answer does not match.

    ``expect`` is the number of A-domains Chemical Structure isolated in the protein. The driver asks the
    ``then`` sequences only when upstream's answer for ``sequence`` is a refusal or ranks a number
    of A-domains other than ``expect`` (:func:`funsuite_bgc_np.maspr_driver.matches`); otherwise they
    are not asked, and a sample whose genes mostly match costs no query it did not need. A query with
    no ``then`` is a plain one (``expect`` unused).
    """

    sequence: str
    expect: int | None = None
    then: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.then and self.expect is None:
            raise ValueError("a MASPR query with follow-up sequences must say how many A-domains it expects")


def query_payload(queries: Sequence[MasprQuery], k: int) -> list[dict[str, Any]]:
    """The ``queries`` of a driver request (``maspr_driver`` docstring, format version 2).

    Keys are the query's index (``"3"``) and, for its follow-ups, the index and their own position
    (``"3.1"``); a query with no follow-up has neither ``expect`` nor ``then``.
    """
    payload: list[dict[str, Any]] = []
    for index, query in enumerate(queries):
        row: dict[str, Any] = {"key": str(index), "sequence": query.sequence, "k": int(k)}
        if query.then:
            row["expect"] = int(query.expect)  # type: ignore[arg-type]  (checked in __post_init__)
            row["then"] = [
                {"key": f"{index}.{number}", "sequence": sequence, "k": int(k)}
                for number, sequence in enumerate(query.then)
            ]
        payload.append(row)
    return payload


def read_answers(queries: Sequence[MasprQuery], answer: Any) -> dict[str, QueryAnswer]:
    """``{sequence: answer}`` of every sequence the driver asked, from its answer file.

    The rows must be exactly what :func:`query_payload` made possible: every query's own row in
    order; right after it, when its row says ``then_asked``, one row per follow-up in order, and
    none otherwise. Anything else is a :class:`MasprDriverError` (the driver broke its own contract:
    never read as "this sequence has no A-domain"). A follow-up the driver did not ask is absent.
    """
    if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
        got = answer.get("version") if isinstance(answer, dict) else None
        raise MasprDriverError(
            f"the MASPR driver answered format version {got!r}, this launcher speaks {PROTOCOL_VERSION}: "
            f"{str(answer)[:200]}"
        )
    rows = answer.get("answers")
    if not isinstance(rows, list):
        raise MasprDriverError(f"the MASPR driver answered no list of answers: {str(answer)[:200]}")
    results: dict[str, QueryAnswer] = {}
    position = 0

    def take(key: str, sequence: str) -> dict[str, Any]:
        nonlocal position
        row = rows[position] if position < len(rows) else None
        position += 1
        predictions = row.get("predictions") if isinstance(row, dict) else None
        if (
            isinstance(row, dict)
            and row.get("key") == key
            and isinstance(predictions, list)
            and all(isinstance(r, list) and all(isinstance(label, str) for label in r) for r in predictions)
        ):
            results[sequence] = [list(r) for r in predictions]
        elif isinstance(row, dict) and row.get("key") == key and isinstance(row.get("error"), str):
            results[sequence] = row["error"]
        else:
            # Not "this sequence has no A-domain": the driver broke its own contract.
            raise MasprDriverError(
                f"the MASPR driver answered an unexpected payload for query {key!r} "
                f"(expected {{\"predictions\": [[label, ...], ...]}} or {{\"error\": text}}, "
                f"in the order of the request): {str(row)[:200]}"
            )
        return row

    for index, query in enumerate(queries):
        row = take(str(index), query.sequence)
        asked = row.get("then_asked")
        if query.then:
            if not isinstance(asked, bool):
                raise MasprDriverError(
                    f"the MASPR driver did not say whether it asked the follow-ups of query {index}: {str(row)[:200]}"
                )
        elif asked is not None:
            raise MasprDriverError(f"the MASPR driver reported follow-ups for query {index}, which has none")
        if asked:
            for number, sequence in enumerate(query.then):
                take(f"{index}.{number}", sequence)
    if position != len(rows):
        raise MasprDriverError(
            f"the MASPR driver answered {len(rows)} row(s) where the request allowed {position}"
        )
    return results


class MasprDriver:
    """Run :mod:`funsuite_bgc_np.maspr_driver` in the helper environment: JSON in, JSON out.

    :meth:`ask` starts one process with the helper environment's interpreter
    (:func:`maspr_env_python`: ``--maspr-env`` / ``FUNSUITE_MASPR_ENV``) in the clone (upstream
    opens ``maspr_model.pt`` and ``./aden_predict`` by relative path), which loads ESM-2 650M and
    the model once and answers every sequence by calling upstream's own route function
    (``maspr_server.predict``). It opens no port: the request and the answer are two files in a
    temporary directory, and the process reads no terminal. ``TORCH_HOME`` is passed explicitly so
    it reads the ESM-2 files the pre-flight verified. ``threads`` is the job's allocation (``None``:
    every available CPU, T100): the process starts with its OpenMP/BLAS pools at that count and
    the driver sets torch's own to it. ``time_limit`` bounds each process (default: a fresh
    ``TOOL_TIMEOUTS_MIN["maspr"]`` budget); past it the process group is killed and
    :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` is raised. The driver's output lines go to
    ``log`` (default: this module's logger) and to ``on_line`` (the caller's run log) as they come.
    """

    def __init__(
        self,
        root: Path | None = None,
        python: str | Path | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        log: logging.Logger | None = None,
        on_line: Callable[[str], None] | None = None,
    ) -> None:
        self.root = (root or maspr_root()).resolve()
        self.python = Path(python) if python else maspr_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: How many driver processes this object started (each loads the model once).
        self.runs = 0

    def environment(self) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of
        this environment's ``PYTHONPATH``, the thread pools at the job's allocation."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["TORCH_HOME"] = str(torch_home())
        env["PYTHONUNBUFFERED"] = "1"
        return thread_environment(self.threads, base=env)

    def predict_many(self, sequences: Sequence[str], k: int = MASPR_DEFAULT_K) -> list[QueryAnswer]:
        """One :data:`QueryAnswer` per sequence, in order, from a single driver process (no follow-ups).

        A sequence given twice is answered by upstream once. Raises :class:`MasprDriverError`
        as :meth:`ask` does.
        """
        sequences = list(sequences)
        answers = self.ask([MasprQuery(sequence) for sequence in sequences], k)
        return [answers[sequence] for sequence in sequences]

    def ask(self, queries: Sequence[MasprQuery], k: int = MASPR_DEFAULT_K) -> dict[str, QueryAnswer]:
        """``{sequence: answer}`` for every sequence the driver asked, from a single driver process.

        Each query is asked; the follow-up sequences of a query are asked only when the answer to
        the query does not match its ``expect`` (:class:`MasprQuery`), so a follow-up whose parent
        matched is absent from the result. Raises :class:`MasprDriverError` when the process cannot
        start, exits non-zero (the model or the weights cannot be loaded, an exception upstream did
        not turn into an error answer) or writes no readable answer: nothing is predicted then, and a
        run never records that as "this domain has no A-domain".
        """
        queries = list(queries)
        if not queries:
            return {}
        if self.python is None or not Path(self.python).is_file():
            raise MasprDriverError(
                f"MASPR helper environment not configured: {MASPR_HELPER_ENV_HINT}."
                f"{unset_variable_note(MASPR_ENV_VAR)}"
            )
        problems = missing_maspr_assets(self.root)
        if problems:
            raise MasprDriverError("MASPR is not ready:\n  - " + "\n  - ".join(problems))
        limit = self.time_limit or TimeLimit.start("maspr", tool="the MASPR driver")
        threads = resolve_cpus(self.threads)
        body = {
            "version": PROTOCOL_VERSION,
            "root": str(self.root),
            "threads": threads,
            "queries": query_payload(queries, k),
        }
        with tempfile.TemporaryDirectory(prefix="funsuite_maspr_") as tmp:
            request = Path(tmp) / "request.json"
            response = Path(tmp) / "response.json"
            request.write_text(json.dumps(body), encoding="utf-8")
            # -I: isolated mode. This package's directory (base.py, reporting.py, ...) must not lead
            # sys.path in an environment that has none of its dependencies, and no PYTHON* variable
            # of the caller may change what upstream imports.
            cmd = [str(self.python), "-I", str(MASPR_DRIVER_SCRIPT), str(request), str(response)]
            follow_ups = sum(len(query.then) for query in queries)
            self.log.info(
                "MASPR driver: %d sequence(s) and %d conditional follow-up(s), k=%d, with %s on %d thread(s) "
                "(model loads once in the process)",
                len(queries), follow_ups, k, self.python, threads,
            )
            tail: deque[str] = deque(maxlen=15)
            self.runs += 1
            try:
                # A driver reads its request from a file, never the terminal (T117).
                proc = subprocess.Popen(
                    cmd,
                    cwd=self.root,
                    env=self.environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                )
            except OSError as exc:
                raise MasprDriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[maspr driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise MasprDriverError(
                    f"{MASPR_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail)
                )
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise MasprDriverError(f"the MASPR driver wrote no readable answer: {exc}") from exc
        return read_answers(queries, answer)
