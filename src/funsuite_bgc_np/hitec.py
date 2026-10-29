"""HIT-EC wrapper: the installation, the pre-flight and the driver launcher of BGC Annotate's EC predictor (T471).

HIT-EC (Hierarchical Interpretable Transformer for Enzyme Commission number prediction; Dumontet et al., *Nat. Commun.*
17:1146, 2026, doi:10.1038/s41467-026-68727-3; https://github.com/datax-lab/HIT-EC, code MIT, "Copyright (c) 2025 DataX
Lab@University of Nevada, Las Vegas") predicts the EC numbers of a protein from its sequence alone: a four-level
transformer with one sigmoid output per EC class at each level of the hierarchy, run on a CPU with no embedding model and
no structure. The annotator that uses it is :mod:`funsuite_bgc_np.bgc_annotate.hitec` (``ec_predictor_hitec``); this module
is what it and ``funsuite setup`` share.

Nothing of upstream is modified or re-implemented. The release of tag ``v2.0.0`` (commit :data:`HITEC_COMMIT`) is two
things: the code archive (``model/model.py``, the Keras tokenizer and the label encoder of ``utils/``) and the release asset
``model.ckpt``, the trained weights. ``funsuite setup --tools hitec`` (:func:`bootstrap_hitec`) downloads both into
``third_party/hitec`` (``FUNSUITE_HITEC_DIR``), each pinned by size and sha256, and keeps only the four files of the archive
that a run reads (:data:`HITEC_CODE_FILES`, each pinned too). :class:`HitecDriver` runs :mod:`funsuite_bgc_np.hitec_driver` in
the helper environment ``funsuite-hitec`` (``workflow/envs/hitec.yaml``, ``hitec_macos.yaml`` on macOS: the same pins with
Apple's Accelerate as the BLAS, T497; reached through ``FUNSUITE_HITEC_ENV`` as PARAS,
MASPR and DeepLoc 2.1 reach theirs): JSON in, JSON out, the checkpoint loaded once per process into upstream's own
``model.model.Model``. :func:`check_hitec_health` is the pre-flight every execution path runs first: it verifies and
downloads nothing.

**Licence of what is installed.** The code is MIT (the ``LICENSE`` of the tag, kept in ``code/``; the paper's code-availability
statement says MIT as well). The weights are a release asset of the same repository with no licence of their own: they
come under the repository's MIT licence on the authors' own statement ("This project is licensed under the MIT License"),
and are downloaded at setup, never vendored.

**Leakage.** HIT-EC was trained on UniProt, PDB and KEGG sequences, so its accuracy on a genome that is in those databases
(Af293 is) is in-sample. The hold-out modes of T441 filter reference *databases*, not a model's training data; the
annotator's rows carry the model's own probability and nothing more (as f-BGM's and FunBGCeX's rows do).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from collections import deque
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .hitec_driver import LABEL_ENCODER_FILE, MODEL_SOURCE, PROTOCOL_VERSION, TOKENIZER_FILE
from .reporting import TimeLimit, guard_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import (
    distribution_version,
    module_status,
    tool_subprocess_env,
    unmet_requirements,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.hitec")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-10-28)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "hitec"
HITEC_TOOL = "HIT-EC"
HITEC_METHOD_TOOL = "hit-ec"
HITEC_VERSION = "2.0.0"
HITEC_REPO_URL = "https://github.com/datax-lab/HIT-EC"
HITEC_TAG = "v2.0.0"
#: The commit the tag points at (``GET /repos/datax-lab/HIT-EC/git/ref/tags/v2.0.0`` and the archive's own header).
HITEC_COMMIT = "c4779b6cbd88b90c92f1c4aeaafeee5c16d95645"
HITEC_PAPER_DOI = "10.1038/s41467-026-68727-3"
HITEC_ENV_VAR = "FUNSUITE_HITEC_ENV"
HITEC_DIR_VAR = asset_dir_variable(TOOL)
#: The directory of a sample's results ``funsuite hitec`` writes (``<sample>/hitec/``).
SAMPLE_DIR = "hitec"
HITEC_ENV_FILE = "workflow/envs/hitec.yaml"
#: The spec ``funsuite setup`` creates the environment from on macOS (``CondaEnvSpec.macos_file``, T497, board decision 61): the same
#: pins plus ``libblas=*=*accelerate``, which scores a window 4.7 times faster on osx-arm64 with the same probabilities
#: (``workflow/envs/hitec_macos.yaml`` has the measurement). A test keeps its pins equal to :data:`HITEC_PINNED_VERSIONS` too.
HITEC_MACOS_ENV_FILE = "workflow/envs/hitec_macos.yaml"
#: How the messages name the spec: the one every platform shares, and the macOS one.
HITEC_ENV_FILES_TEXT = f"{HITEC_ENV_FILE} ({HITEC_MACOS_ENV_FILE} on macOS)"
HITEC_ENV_NAME = "funsuite-hitec"

#: The code archive of the tag: URL, size and sha256 of the tarball (stable over two downloads on 2026-10-28).
HITEC_ARCHIVE_URL = f"{HITEC_REPO_URL}/archive/refs/tags/{HITEC_TAG}.tar.gz"
HITEC_ARCHIVE: tuple[int, str] = (4_788_982, "80251e9fabdc21d976bef6d3b33c72f46b774c79b01263e3c15c686710220c8c")
#: The first path component of every member of that archive.
HITEC_ARCHIVE_PREFIX = f"HIT-EC-{HITEC_VERSION}"
#: The release asset with the trained weights: size and sha256 (the GitHub API's ``digest`` of the asset).
HITEC_CHECKPOINT_URL = f"{HITEC_REPO_URL}/releases/download/{HITEC_TAG}/model.ckpt"
HITEC_CHECKPOINT_NAME = "model.ckpt"
HITEC_CHECKPOINT: tuple[int, str] = (445_155_959, "f9e84975d7e06dbd2fd96e218ddad37fdab51c4ff2ee6d10b65b58b8fcbc9da8")
#: The files of the archive a run reads, kept under ``<root>/code/``: size and sha256 of each (the identity of the upstream code,
#: which the archive's own hash does not give if GitHub ever changes how it compresses a tarball).
HITEC_CODE_FILES: dict[str, tuple[int, str]] = {
    "LICENSE": (1_105, "007638aabbbb975222cbd7cf43368b8ef594dba9f0d368c7451329fc24b4b491"),
    MODEL_SOURCE: (9_470, "1e933849381057be5f93bba512d6779181dd118f236d7c627805532947538082"),
    LABEL_ENCODER_FILE: (187_469, "19ffd00ae1f90558a5507a26fb5c4f089c60db5e8d813eda12634cd5b5ae5f83"),
    TOKENIZER_FILE: (1_136, "5d4aa019608d636f98f6889430e7f389b6fd3684f591f2b4bcd55d6f5f49006d"),
}
HITEC_CODE_DIR = "code"
HITEC_MANIFEST = "funsuite_hitec_manifest.json"

#: The packages the helper environment must provide (``{distribution: module}``) and their pinned versions
#: (``workflow/envs/hitec.yaml`` and ``hitec_macos.yaml``; a test keeps the three equal).
HITEC_PACKAGES: dict[str, str] = {
    "torch": "torch",
    "pytorch-lightning": "pytorch_lightning",
    "numpy": "numpy",
    "scikit-learn": "sklearn",
    "keras-preprocessing": "keras_preprocessing",
    "tqdm": "tqdm",
}
#: The versions the environment pins: the current stack, which reproduces the authors' torch 1.13.1 / Python 3.9 stack to
#: 3.9e-6 in every probability (``workflow/envs/hitec.yaml`` has the measurement).
HITEC_PINNED_VERSIONS: dict[str, str] = {
    "torch": "2.14.1",
    "pytorch-lightning": "2.6.6",
    "numpy": "2.5.4",
    "scikit-learn": "1.9.1",
    "keras-preprocessing": "1.1.2",
    "tqdm": "4.70.1",
}

#: The file run by path in the helper environment (it imports nothing of this package).
HITEC_DRIVER_SCRIPT = Path(__file__).with_name("hitec_driver.py")
HITEC_DRIVER_NAME = "hitec_driver.py"

HITEC_HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {HITEC_ENV_FILES_TEXT} (conda env '{HITEC_ENV_NAME}') and stores "
    f"{HITEC_ENV_VAR} in the funsuite environments; otherwise point {HITEC_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)


class HitecError(RuntimeError):
    """Base of this module's errors."""


class HitecDriverError(HitecError):
    """The driver process failed as a whole: no interpreter, a refusal, a crash, or no answer written."""


def hitec_method() -> str:
    """``upstream:hit-ec@2.0.0``: the provenance label of every value the model gave."""
    return upstream_method(HITEC_METHOD_TOOL, HITEC_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def hitec_root() -> Path:
    """The asset root: ``FUNSUITE_HITEC_DIR`` or ``third_party/hitec`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def code_dir(root: Path | None = None) -> Path:
    """The kept files of the upstream code archive (``model/model.py``, ``utils/``, ``LICENSE``)."""
    return (root or hitec_root()) / HITEC_CODE_DIR


def checkpoint_path(root: Path | None = None) -> Path:
    """The release asset ``model.ckpt``."""
    return (root or hitec_root()) / HITEC_CHECKPOINT_NAME


def hitec_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_HITEC_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    raw = os.environ.get(HITEC_ENV_VAR)
    if not raw:
        return None
    base = Path(raw).expanduser().resolve()
    for candidate in (base / "python", base / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return base / "bin" / "python"


def sha256_of(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _size_ok(path: Path, expected: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == expected
    except OSError:
        return False


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

HITEC_ASSET_KEYS: tuple[str, ...] = ("checkpoint", "code")


def hitec_asset_problems(root: Path | None = None) -> dict[str, list[str]]:
    """Problems per asset key (:data:`HITEC_ASSET_KEYS`); every list empty when the assets are ready.

    ``checkpoint``: ``model.ckpt``, its size and its sha256 (445,155,959 bytes). ``code``: each of the four kept files of
    the upstream archive, size and sha256. Nothing is downloaded.
    """
    root = root or hitec_root()
    problems: dict[str, list[str]] = {key: [] for key in HITEC_ASSET_KEYS}
    setup_hint = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation."
    size, digest = HITEC_CHECKPOINT
    path = checkpoint_path(root)
    if not _size_ok(path, size):
        problems["checkpoint"].append(
            f"HIT-EC checkpoint missing or truncated: {path} (expected {size} bytes, the release asset {HITEC_CHECKPOINT_URL}). "
            f"{setup_hint}{asset_root_hint(TOOL)}"
        )
    elif sha256_of(path) != digest:
        problems["checkpoint"].append(
            f"HIT-EC checkpoint {path} does not match the pinned sha256 {digest[:12]}...; delete the file and "
            f"{setup_hint[0].lower()}{setup_hint[1:]}{asset_root_hint(TOOL)}"
        )
    for name, (size, digest) in HITEC_CODE_FILES.items():
        path = code_dir(root) / name
        if not _size_ok(path, size):
            problems["code"].append(
                f"HIT-EC code file missing or changed: {path} (expected {size} bytes, from tag {HITEC_TAG}). "
                f"{setup_hint}{asset_root_hint(TOOL)}"
            )
        elif sha256_of(path) != digest:
            problems["code"].append(
                f"HIT-EC code file {path} does not match the pinned sha256 {digest[:12]}...; delete it and "
                f"{setup_hint[0].lower()}{setup_hint[1:]}{asset_root_hint(TOOL)}"
            )
    return problems


def missing_hitec_assets(root: Path | None = None) -> list[str]:
    """Flat list of :func:`hitec_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in hitec_asset_problems(root).values() for message in messages]


def check_hitec_health() -> dict[str, Any]:
    """Health record of the ``hitec`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the checkpoint and the four kept code files (size and sha256); ``binaries`` the helper environment's
    interpreter; ``packages`` what that interpreter can import. Every package must be at its pinned version
    (:data:`HITEC_PINNED_VERSIONS`: the stack whose answers were compared with the authors'). Nothing is downloaded or
    installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = hitec_asset_problems(hitec_root())
    for key in HITEC_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = hitec_env_python()
    status["binaries"]["hitec_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in HITEC_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"HIT-EC helper environment not configured{where}: {HITEC_HELPER_ENV_HINT}.{unset_variable_note(HITEC_ENV_VAR)}"
        )
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in HITEC_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the HIT-EC helper environment {python}: {', '.join(missing)}. They are installed "
            f"when {HITEC_ENV_FILES_TEXT} is created; nothing is installed at run time."
        )
        return status
    for dist, wanted in HITEC_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the HIT-EC helper environment {python}, but {wanted} is pinned "
                f"(the stack the checkpoint was checked against). Recreate the environment from "
                f"{HITEC_ENV_FILES_TEXT}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "pytorch-lightning")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of pytorch-lightning are not met in {python}: {'; '.join(unmet)}. "
            f"Recreate the environment from {HITEC_ENV_FILES_TEXT}."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-hitec)
# ---------------------------------------------------------------------------------------------


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _download(url: str, target: Path, size: int, digest: str, reporter: Any = None) -> None:
    """Fetch one pinned file through a ``.part`` file; refuse any size or sha256 but the pinned ones."""
    manual = f"Download {url} (sha256 {digest}) by hand into {target.parent} as {target.name} and rerun 'funsuite setup --tools {TOOL}'."
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(f"Downloading {url} ({size} bytes) -> {target}", reporter)
    hasher = hashlib.sha256()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            for chunk in iter(lambda: response.read(8 * 1024 * 1024), b""):
                out.write(chunk)
                hasher.update(chunk)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}. {manual}") from exc
    problem = None
    if part.stat().st_size != size:
        problem = f"{part.stat().st_size} bytes, not the pinned {size}"
    elif hasher.hexdigest() != digest:
        problem = f"sha256 {hasher.hexdigest()}, not the pinned {digest}"
    if problem:
        part.unlink()
        raise RuntimeError(
            f"The download of {url} has {problem}; it was deleted and nothing was installed. "
            f"Review the pins in src/funsuite_bgc_np/hitec.py. {manual}"
        )
    os.replace(part, target)


def _extract_code(archive: Path, root: Path, reporter: Any = None) -> None:
    """Keep the four pinned files of the tag archive under ``<root>/code/``. The archive's own paths are never used to
    write: each member is looked up by its fixed name and written to a fixed target, after its size and sha256 are checked."""
    target_root = code_dir(root)
    with tarfile.open(archive, "r:gz") as tar:
        commit = (tar.pax_headers or {}).get("comment")
        if commit != HITEC_COMMIT:
            raise RuntimeError(
                f"The HIT-EC archive names the commit {commit!r}, not the pinned {HITEC_COMMIT} of tag {HITEC_TAG}; nothing was "
                "installed. Review the pins in src/funsuite_bgc_np/hitec.py."
            )
        for name, (size, digest) in HITEC_CODE_FILES.items():
            try:
                member = tar.getmember(f"{HITEC_ARCHIVE_PREFIX}/{name}")
            except KeyError as exc:
                raise RuntimeError(f"The HIT-EC archive has no {name}; nothing was installed.") from exc
            handle = tar.extractfile(member) if member.isfile() else None
            data = handle.read() if handle is not None else b""
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError(
                    f"{name} of the HIT-EC archive is not the pinned file ({len(data)} bytes, sha256 "
                    f"{hashlib.sha256(data).hexdigest()}); nothing was installed. Review the pins in src/funsuite_bgc_np/hitec.py."
                )
            target = target_root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    _say(f"Kept {len(HITEC_CODE_FILES)} files of the tag archive in {target_root}", reporter)


def _write_manifest(root: Path) -> None:
    manifest = {
        "tool": HITEC_TOOL,
        "version": HITEC_VERSION,
        "tag": HITEC_TAG,
        "commit": HITEC_COMMIT,
        "repository": HITEC_REPO_URL,
        "licence": "MIT (LICENSE of the tag, kept in code/)",
        "paper": f"doi:{HITEC_PAPER_DOI}",
        "archive": {"url": HITEC_ARCHIVE_URL, "bytes": HITEC_ARCHIVE[0], "sha256": HITEC_ARCHIVE[1]},
        "checkpoint": {"url": HITEC_CHECKPOINT_URL, "bytes": HITEC_CHECKPOINT[0], "sha256": HITEC_CHECKPOINT[1]},
        "code_files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in HITEC_CODE_FILES.items()},
    }
    (root / HITEC_MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bootstrap_hitec(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download the weights and the code of HIT-EC v2.0.0 (installation only).

    Idempotent: a file that is present with its pinned size and sha256 is left alone; a missing, truncated or different one is
    downloaded again (the checkpoint from the GitHub release, the code from the tag archive) and verified before it replaces
    anything. The Python packages are **not** installed here: they come from ``workflow/envs/hitec.yaml`` (``hitec_macos.yaml`` on macOS) when the helper
    environment is created. Raises ``RuntimeError`` when the result does not pass :func:`missing_hitec_assets`.
    """
    root = target_dir or hitec_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping HIT-EC {HITEC_VERSION} (tag {HITEC_TAG}, commit {HITEC_COMMIT[:10]})...", reporter)
    problems = hitec_asset_problems(root)
    if problems["code"]:
        with tempfile.TemporaryDirectory(prefix="funsuite_hitec_", dir=root) as tmp:
            archive = Path(tmp) / f"hitec-{HITEC_TAG}.tar.gz"
            _download(HITEC_ARCHIVE_URL, archive, *HITEC_ARCHIVE, reporter=reporter)
            _extract_code(archive, root, reporter)
    else:
        _say(f"The upstream code files are already present and intact in {code_dir(root)}", reporter)
    if problems["checkpoint"]:
        _download(HITEC_CHECKPOINT_URL, checkpoint_path(root), *HITEC_CHECKPOINT, reporter=reporter)
    else:
        _say(f"{HITEC_CHECKPOINT_NAME} is already present and intact in {root}", reporter)
    remaining = missing_hitec_assets(root)
    if remaining:
        raise RuntimeError("HIT-EC bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    _say(
        f"HIT-EC assets ready: {HITEC_CHECKPOINT_NAME} ({HITEC_CHECKPOINT[0]} bytes) and {len(HITEC_CODE_FILES)} code files in "
        f"{root}. Python packages: {HITEC_HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# The driver
# ---------------------------------------------------------------------------------------------


class HitecDriver:
    """Run :mod:`funsuite_bgc_np.hitec_driver` in the helper environment: JSON in, JSON out.

    :meth:`predict` starts one process with the helper environment's interpreter (:func:`hitec_env_python`:
    ``FUNSUITE_HITEC_ENV``) that loads the checkpoint once and scores every sequence it is given. It opens no port and reads
    no terminal: the request and the answer are two files in a temporary directory. ``threads`` is the job's allocation
    (``None``: every available CPU, T100) for torch's pools. ``time_limit`` bounds each process (default: a fresh
    ``TOOL_TIMEOUTS_MIN["hitec"]`` budget); past it the process group is killed and
    :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` is raised. The driver's output lines go to ``log`` and to ``on_line``
    (the caller's run log) as they come.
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
        self.root = (root or hitec_root()).resolve()
        self.python = Path(python) if python else hitec_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: How many driver processes this object started (each loads the checkpoint once).
        self.runs = 0
        #: What the last answer reported (torch's version, the windows scored, the driver's own time).
        self.report: dict[str, Any] = {}

    def environment(self) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of this environment's
        ``PYTHONPATH``, the thread pools at the job's allocation."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["PYTHONUNBUFFERED"] = "1"
        return thread_environment(self.threads, base=env)

    def predict(
        self,
        sequences: Sequence[tuple[str, str]],
        min_probability: float,
        max_tokens: int,
        stride: int,
        batch_size: int,
    ) -> list[dict[str, Any]]:
        """One entry per sequence, in order: ``{"id", "tokens", "n_windows", "levels", "skipped"}``.

        ``levels`` maps ``"1"``..``"4"`` to the classes whose probability is strictly above ``min_probability`` (each
        ``{"ec", "probability", "chain"}``), or is ``None`` for a protein with nothing the tokenizer knows (``skipped``
        says so). A refusal or a crash of the driver raises :class:`HitecDriverError` with what it printed; a run past its
        time limit raises :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`.
        """
        if self.python is None or not Path(self.python).is_file():
            raise HitecDriverError(
                f"HIT-EC helper environment not configured: {HITEC_HELPER_ENV_HINT}.{unset_variable_note(HITEC_ENV_VAR)}"
            )
        problems = missing_hitec_assets(self.root)
        if problems:
            raise HitecDriverError("HIT-EC is not ready:\n  - " + "\n  - ".join(problems))
        if not sequences:
            return []
        limit = self.time_limit or TimeLimit.start(TOOL, tool="the HIT-EC driver")
        threads = resolve_cpus(self.threads)
        with tempfile.TemporaryDirectory(prefix="funsuite_hitec_") as tmp:
            scratch = Path(tmp)
            request = scratch / "request.json"
            response = scratch / "response.json"
            request.write_text(
                json.dumps(
                    {
                        "version": PROTOCOL_VERSION,
                        "code_dir": str(code_dir(self.root)),
                        "checkpoint": str(checkpoint_path(self.root)),
                        "sequences": [{"id": name, "sequence": sequence} for name, sequence in sequences],
                        "min_probability": float(min_probability),
                        "max_tokens": int(max_tokens),
                        "stride": int(stride),
                        "batch_size": int(batch_size),
                        "threads": threads,
                    }
                ),
                encoding="utf-8",
            )
            # -I: isolated mode. This package's directory (base.py, reporting.py, ...) must not lead sys.path in an environment
            # that has none of its dependencies, and no PYTHON* variable of the caller may change what upstream imports. -B:
            # write no __pycache__ into the environment or the upstream code directory.
            cmd = [str(self.python), "-I", "-B", str(HITEC_DRIVER_SCRIPT), str(request), str(response)]
            self.log.info(
                "HIT-EC driver: %d sequence(s), with %s on %d thread(s) (the checkpoint loads once in the process)",
                len(sequences),
                self.python,
                threads,
            )
            tail: deque[str] = deque(maxlen=15)
            self.runs += 1
            try:
                # A driver reads its request from a file, never the terminal (T117).
                proc = subprocess.Popen(
                    cmd,
                    cwd=scratch,
                    env=self.environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                )
            except OSError as exc:
                raise HitecDriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[hitec driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise HitecDriverError(f"{HITEC_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail))
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise HitecDriverError(f"the HIT-EC driver wrote no readable answer: {exc}") from exc
        return self._proteins(answer, [name for name, _ in sequences])

    def _proteins(self, answer: Any, names: Sequence[str]) -> list[dict[str, Any]]:
        """The driver's answer in the documented shape; anything else is a driver error."""
        if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
            raise HitecDriverError(
                f"the HIT-EC driver answered format version {answer.get('version') if isinstance(answer, dict) else None!r}, "
                f"expected {PROTOCOL_VERSION}: {str(answer)[:200]}"
            )
        proteins = answer.get("proteins")
        if not isinstance(proteins, list) or [str(p.get("id")) for p in proteins if isinstance(p, dict)] != list(names):
            raise HitecDriverError(f"the HIT-EC driver answered an unexpected payload: {str(answer)[:200]}")
        self.report = {
            key: answer.get(key) for key in ("torch", "python", "threads", "proteins_scored", "windows", "wall_time_s")
        }
        return proteins
