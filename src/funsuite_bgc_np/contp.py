"""ConTP wrapper: the installation, the pre-flight and the driver launcher of BGC Annotate's transporter annotator (T540).

ConTP (Feng, He, ..., Gao, "ConTP reshapes transporter functional space to resolve substrate specificity beyond evolutionary
proximity", *Communications Biology*, 2026, doi:10.1038/s42003-026-11044-8; https://github.com/Wonka1999/ConTP, tag ``v1.0.0``)
predicts the substrate (70 types, multi-label) and the TC family (1,064 prototypes) of a protein that is already a transporter:
the mean over the residues of the last layer of ESM-2 650M, a three-layer MLP trained with a supervised contrastive loss, and the
nearest class prototype by Euclidean distance between L2-normalised vectors. It has **no "not a transporter" output**: every
protein gets a nearest prototype. The annotator that uses it (:mod:`funsuite_bgc_np.bgc_annotate.contp`, ``contp``) therefore
records the distance and, as a FunSuite rule, calls a protein transporter-like only within a cut-off (card T540, the user's
answer of 2026-10-29); this module is what the annotator and ``funsuite setup`` share.

Nothing of upstream is modified or re-implemented. The release of tag ``v1.0.0`` (commit :data:`CONTP_COMMIT`) keeps in the
repository itself the two checkpoints (``last.ckpt`` of the substrate and TC tasks), the class prototypes of each, the label
maps and the model class (``model/ConTP.py``). ``funsuite setup --tools contp`` (:func:`bootstrap_contp`) downloads each of the
ten files :data:`CONTP_FILES` into ``third_party/contp`` (``FUNSUITE_CONTP_DIR``), pinned by size and sha256, and puts ESM-2 650M
(:data:`ESM2_FILES`, pinned too) in torch's hub cache, where fair-esm reads it. :class:`ContpDriver` runs
:mod:`funsuite_bgc_np.contp_driver` in the helper environment ``funsuite-contp`` (``workflow/envs/contp.yaml``; reached through
``FUNSUITE_CONTP_ENV`` as HIT-EC, PARAS and DeepLoc 2.1 reach theirs): JSON in, JSON out, upstream's own ``model.ConTP.ConTP`` and
its released tensors. :func:`check_contp_health` is the pre-flight every execution path runs first: it verifies and downloads
nothing, and a run never lets fair-esm download a weight.

**Licence of what is installed.** "ConTP Research and Non-Commercial License" (``LICENSE`` of the tag, kept in
``third_party/contp``; Copyright (c) 2026 Wenjia He): research, teaching and internal evaluation are permitted, **Commercial Use
is not** without written authorisation, and the software may be distributed to third parties only for non-commercial research
and with a copy of the licence. Nothing of ConTP is shipped with FunSuite; each user downloads it under that licence and setup
prints the notice (:data:`LICENCE_NOTICE`). The default download follows the KOfam precedent (T492, T500); ``--no-contp`` leaves
it out. A commercial user leaves it out or asks the copyright holder (``NOTICE``, ``docs/third_party_licenses.md``). ESM-2 is MIT.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections import deque
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from .bgc_mac_map import torch_hub_checkpoints_dir
from .consolidation.models import upstream_method
from .contp_driver import PROTOCOL_VERSION
from .defaults import resolve_cpus, thread_environment
from .reporting import TimeLimit, guard_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import (
    distribution_version,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.contp")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "contp"
CONTP_TOOL = "ConTP"
CONTP_METHOD_TOOL = "contp"
CONTP_VERSION = "1.0.0"
CONTP_REPO_URL = "https://github.com/Wonka1999/ConTP"
CONTP_TAG = "v1.0.0"
#: The commit the tag points at (``GET /repos/Wonka1999/ConTP/git/ref/tags/v1.0.0``; the repository was ``Hill-Wenka/ConTP``).
CONTP_COMMIT = "943033b4b312380402db0a0edf983d48483aa613"
CONTP_PAPER_DOI = "10.1038/s42003-026-11044-8"
CONTP_ENV_VAR = "FUNSUITE_CONTP_ENV"
CONTP_DIR_VAR = asset_dir_variable(TOOL)
#: The directory of a sample's results ``funsuite contp`` writes (``<sample>/contp/``).
SAMPLE_DIR = "contp"
CONTP_ENV_FILE = "workflow/envs/contp.yaml"
CONTP_ENV_NAME = "funsuite-contp"
CONTP_MANIFEST = "funsuite_contp_manifest.json"

#: Where one file of the pinned commit is fetched from.
CONTP_RAW_URL = "https://raw.githubusercontent.com/Wonka1999/ConTP/{commit}/{path}"

#: The ten files a run reads, by their path in the repository (kept under the same relative path in the asset root): size and
#: sha256 of each. ``LICENSE`` is kept because the licence asks for a copy to travel with the software.
LICENCE_FILE = "LICENSE"
MODEL_SOURCE = "model/ConTP.py"
#: The two tasks of ConTP, each with its checkpoint, its class prototypes, its selected-class table and its label map.
HEADS: tuple[str, ...] = ("substrate", "tc")
CHECKPOINT_FILES = {
    "substrate": "ckpt/lightning_logs/substrate/checkpoints/last.ckpt",
    "tc": "ckpt/lightning_logs/tc/checkpoints/last.ckpt",
}
PROTOTYPE_FILES = {
    "substrate": "temp/inference_substrate/class_embeddings.pth",
    "tc": "temp/inference_tc/class_embeddings.pth",
}
SELECT_FILES = {
    "substrate": "temp/inference_substrate/select_cluster.npy",
    "tc": "temp/inference_tc/select_cluster.npy",
}
LABEL_FILES = {"substrate": "data/substrate_mapping.csv", "tc": "data/tc_mapping.csv"}
CONTP_FILES: dict[str, tuple[int, str]] = {
    LICENCE_FILE: (6_211, "5c89f250be8ddf086554865359b45aaa59a58ecddebaa1686df766e686e18c29"),
    MODEL_SOURCE: (4_469, "faa33d1980ef796d51dab663a89882fca9b8f5088ca90fe0e0c72c8d1a2ea733"),
    CHECKPOINT_FILES["substrate"]: (5_768_824, "17dbb925d0268ca2ac6e0545a8123099808b9c57d3f881d3ca1d9b64e794e755"),
    CHECKPOINT_FILES["tc"]: (5_768_824, "82fc18197d75155623c1645a9e873986ec00937a69311ec89b314fc312c778c0"),
    PROTOTYPE_FILES["substrate"]: (90_825, "0044ef933286a955c151cf482e048d2a2017152cc62e66d05edbb8022bff801c"),
    SELECT_FILES["substrate"]: (688, "96c087dcc3f614202ae4f6cf564dcd0fb6dfcbd32c5cc3476b95ba4205741a4b"),
    PROTOTYPE_FILES["tc"]: (1_363_145, "6964ee333434e1df5f585ac2bea8e11a0f13b963676739e4329c163ba6b925e3"),
    SELECT_FILES["tc"]: (8_640, "b8e4f9afde788a6ba6315293f61524ec1e6e18090ca65c90362b3094edaae46a"),
    LABEL_FILES["substrate"]: (1_681, "c395249dcfb16922bbfd75ae13c78e769d535a8c44730dc3f687235fcb874fcb"),
    LABEL_FILES["tc"]: (132_897, "899af5ec674494c222f3d66bb49b43dbb4cb16b7a5f87d6c44a6d793e640bf7e"),
}

#: ESM-2 650M, the language model ConTP's input is the mean embedding of (upstream's ``ESMWrapper`` default ``model_name``;
#: layer 33). The two files fair-esm 2.0.0 reads for it, from the URLs it uses itself, sha256 of the server's files measured on
#: 2026-10-29 (their md5 equal the ones ``bgc_mac_map.ASSET_FILES`` pins). The same files MASPR and BGC-MAC/BGC-MAP use.
ESM2_MODEL = "esm2_t33_650M_UR50D"
ESM2_LAYER = 33
ESM2_URLS: dict[str, str] = {
    f"{ESM2_MODEL}.pt": f"https://dl.fbaipublicfiles.com/fair-esm/models/{ESM2_MODEL}.pt",
    f"{ESM2_MODEL}-contact-regression.pt": f"https://dl.fbaipublicfiles.com/fair-esm/regression/{ESM2_MODEL}-contact-regression.pt",
}
ESM2_FILES: dict[str, tuple[int, str]] = {
    f"{ESM2_MODEL}.pt": (2_604_537_549, "ea9d0522b335a8778dea6535a65301f10208dece28cd5865482b0b1fc446168c"),
    f"{ESM2_MODEL}-contact-regression.pt": (3_687, "8ffe6edbd4173dc8d45c2cd5cb27d43aad77ec26b4c768200c58ae1f96693575"),
}

#: The packages the helper environment must provide (``{distribution: module}``) and their pinned versions
#: (``workflow/envs/contp.yaml``; a test keeps the two equal).
CONTP_PACKAGES: dict[str, str] = {"torch": "torch", "fair-esm": "esm", "numpy": "numpy"}
CONTP_PINNED_VERSIONS: dict[str, str] = {"torch": "2.5.1", "fair-esm": "2.0.0", "numpy": "2.1.3"}

#: The file run by path in the helper environment (it imports nothing of this package).
CONTP_DRIVER_SCRIPT = Path(__file__).with_name("contp_driver.py")
CONTP_DRIVER_NAME = "contp_driver.py"

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {CONTP_ENV_FILE} (conda env '{CONTP_ENV_NAME}') and stores "
    f"{CONTP_ENV_VAR} in the funsuite environments; otherwise point {CONTP_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)

#: What setup prints before it downloads (the licence is the authors', quoted by its own words).
LICENCE_NOTICE = (
    "ConTP is under the 'ConTP Research and Non-Commercial License' (Copyright (c) 2026 Wenjia He): research, teaching and internal "
    "evaluation are permitted; Commercial Use (a commercial product, a paid or revenue-generating service, paid analysis or "
    "computation for third parties, a commercial production system) is NOT permitted without the written authorisation of the "
    "copyright holder (wenjia.he@kaust.edu.sa). Pass --no-contp to bgc-annotate, or set bgc_annotate.contp.enabled: false, to run "
    "without it. Its LICENSE is kept in the ConTP directory."
)


class ContpError(RuntimeError):
    """Base of this module's errors."""


class ContpDriverError(ContpError):
    """The driver process failed as a whole: no interpreter, a refusal, a crash, or no answer written."""


def contp_method() -> str:
    """``upstream:contp@1.0.0``: the provenance label of every value the model gave (the prototype distance and the labels)."""
    return upstream_method(CONTP_METHOD_TOOL, CONTP_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def contp_root() -> Path:
    """The asset root: ``FUNSUITE_CONTP_DIR`` or ``third_party/contp`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def contp_file(name: str, root: Path | None = None) -> Path:
    """One of :data:`CONTP_FILES` under the asset root."""
    return (root or contp_root()) / name


def contp_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_CONTP_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    raw = os.environ.get(CONTP_ENV_VAR)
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

CONTP_ASSET_KEYS: tuple[str, ...] = ("files", "esm2_weights")


def contp_asset_problems(root: Path | None = None, hub_dir: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`CONTP_ASSET_KEYS`); every list empty when the assets are ready.

    ``files``: each of the ten :data:`CONTP_FILES`, its size and sha256 (all small: the checkpoints are 5.7 MB). ``esm2_weights``:
    the two ESM-2 650M files in torch's hub cache, their sizes (``deep``: and their sha256, which reads 2.6 GB). Nothing is
    downloaded.
    """
    root = root or contp_root()
    hub_dir = hub_dir or torch_hub_checkpoints_dir()
    problems: dict[str, list[str]] = {key: [] for key in CONTP_ASSET_KEYS}
    setup_hint = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation."
    for name, (size, digest) in CONTP_FILES.items():
        path = contp_file(name, root)
        if not _size_ok(path, size):
            problems["files"].append(
                f"ConTP file missing or changed: {path} (expected {size} bytes, from tag {CONTP_TAG}). {setup_hint}{asset_root_hint(TOOL)}"
            )
        elif sha256_of(path) != digest:
            problems["files"].append(
                f"ConTP file {path} does not match the pinned sha256 {digest[:12]}...; delete it and "
                f"{setup_hint[0].lower()}{setup_hint[1:]}{asset_root_hint(TOOL)}"
            )
    for name, (size, digest) in ESM2_FILES.items():
        path = hub_dir / name
        if not _size_ok(path, size):
            problems["esm2_weights"].append(
                f"ESM-2 650M file missing or truncated in the torch hub cache: {path} (expected {size} bytes). {setup_hint} "
                "(TORCH_HOME / XDG_CACHE_HOME choose the cache, as torch does)."
            )
        elif deep and sha256_of(path) != digest:
            problems["esm2_weights"].append(
                f"{path} does not match the pinned sha256 {digest[:12]}...: delete it and run 'funsuite setup --tools {TOOL}' again."
            )
    return problems


def missing_contp_assets(root: Path | None = None, hub_dir: Path | None = None, *, deep: bool = False) -> list[str]:
    """Flat list of :func:`contp_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in contp_asset_problems(root, hub_dir, deep=deep).values() for message in messages]


def check_contp_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of the ``contp`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the ten pinned files (size and sha256) and the two ESM-2 files in torch's hub cache (size; ``deep``: sha256
    too); ``binaries`` the helper environment's interpreter; ``packages`` what that interpreter can import, each at its pinned
    version (:data:`CONTP_PINNED_VERSIONS`). Nothing is downloaded or installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = contp_asset_problems(deep=deep)
    for key in CONTP_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = contp_env_python()
    status["binaries"]["contp_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in CONTP_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"ConTP helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(CONTP_ENV_VAR)}"
        )
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in CONTP_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the ConTP helper environment {python}: {', '.join(missing)}. They are installed "
            f"when {CONTP_ENV_FILE} is created; nothing is installed at run time."
        )
        return status
    for dist, wanted in CONTP_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the ConTP helper environment {python}, but {wanted} is pinned "
                f"(torch below 2.6, whose torch.load reads fair-esm's checkpoint). Recreate the environment from "
                f"{CONTP_ENV_FILE}; nothing is installed at run time."
            )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-contp)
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
            f"Review the pins in src/funsuite_bgc_np/contp.py. {manual}"
        )
    os.replace(part, target)


def _write_manifest(root: Path) -> None:
    manifest = {
        "tool": CONTP_TOOL,
        "version": CONTP_VERSION,
        "tag": CONTP_TAG,
        "commit": CONTP_COMMIT,
        "repository": CONTP_REPO_URL,
        "licence": "ConTP Research and Non-Commercial License (LICENSE of the tag, kept here): commercial use is not permitted",
        "paper": f"doi:{CONTP_PAPER_DOI}",
        "files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in CONTP_FILES.items()},
        "esm2": {
            "model": ESM2_MODEL,
            "layer": ESM2_LAYER,
            "files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in ESM2_FILES.items()},
        },
    }
    (root / CONTP_MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bootstrap_contp(reporter: Any = None, target_dir: Path | None = None, hub_dir: Path | None = None) -> Path:
    """Download the weights, prototypes and code of ConTP v1.0.0 and ESM-2 650M (installation only).

    Idempotent: a file present with its pinned size and sha256 is left alone; a missing, truncated or different one is downloaded
    again (ConTP's from the raw URL of the pinned commit, ESM-2's from the URL fair-esm uses) and verified before it replaces
    anything. The licence notice is printed first. The Python packages are **not** installed here: they come from
    ``workflow/envs/contp.yaml`` when the helper environment is created. Raises ``RuntimeError`` when the result does not pass
    :func:`missing_contp_assets`.
    """
    root = target_dir or contp_root()
    hub_dir = hub_dir or torch_hub_checkpoints_dir()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping ConTP {CONTP_VERSION} (tag {CONTP_TAG}, commit {CONTP_COMMIT[:10]})...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE_NOTICE}", reporter)
    for name, (size, digest) in CONTP_FILES.items():
        path = contp_file(name, root)
        if _size_ok(path, size) and sha256_of(path) == digest:
            _say(f"{name} is already present and intact in {root}", reporter)
            continue
        _download(CONTP_RAW_URL.format(commit=CONTP_COMMIT, path=name), path, size, digest, reporter)
    for name, (size, digest) in ESM2_FILES.items():
        path = hub_dir / name
        if _size_ok(path, size) and sha256_of(path) == digest:
            _say(f"{name} is already present and intact in {hub_dir}", reporter)
            continue
        _download(ESM2_URLS[name], path, size, digest, reporter)
    remaining = missing_contp_assets(root, hub_dir, deep=True)
    if remaining:
        raise RuntimeError("ConTP bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    _say(
        f"ConTP assets ready: {len(CONTP_FILES)} files in {root} and ESM-2 650M in {hub_dir}. Python packages: {HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# The driver
# ---------------------------------------------------------------------------------------------


class ContpDriver:
    """Run :mod:`funsuite_bgc_np.contp_driver` in the helper environment: JSON in, JSON out.

    :meth:`predict` starts one process with the helper environment's interpreter (:func:`contp_env_python`:
    ``FUNSUITE_CONTP_ENV``) that loads ESM-2 650M and the two ConTP heads once and embeds every sequence it is given. It opens no
    port and reads no terminal: the request and the answer are two files in a temporary directory. ``threads`` is the job's
    allocation (``None``: every available CPU, T100) for torch's pools. ``device`` is ``auto`` (the GPU when there is one: CUDA, then
    Apple's MPS, else the CPU), ``cpu``, ``mps`` or ``cuda``; the answer says which one ran. ``time_limit`` bounds each process
    (default: a fresh ``TOOL_TIMEOUTS_MIN["contp"]`` budget); past it the process group is killed and
    :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` is raised. The driver's output lines go to ``log`` and to ``on_line`` as
    they come.
    """

    def __init__(
        self,
        root: Path | None = None,
        python: str | Path | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        log: logging.Logger | None = None,
        on_line: Callable[[str], None] | None = None,
        hub_dir: Path | None = None,
    ) -> None:
        self.root = (root or contp_root()).resolve()
        self.hub_dir = hub_dir or torch_hub_checkpoints_dir()
        self.python = Path(python) if python else contp_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: How many driver processes this object started (each loads the models once).
        self.runs = 0
        #: What the last answer reported (the device, torch's and fair-esm's versions, the proteins scored, the time).
        self.report: dict[str, Any] = {}

    def environment(self) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of this environment's
        ``PYTHONPATH``, the thread pools at the job's allocation, torch's hub cache where this package looks for it."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["PYTHONUNBUFFERED"] = "1"
        return thread_environment(self.threads, base=env)

    def predict(
        self,
        sequences: Sequence[tuple[str, str]],
        *,
        device: str = "auto",
        max_residues: int,
        batch_tokens: int,
        top_substrates: int,
        top_tc: int,
    ) -> list[dict[str, Any]]:
        """One entry per sequence, in order: ``{"id", "length", "status", "reason", "tc", "substrates"}`` (the driver's
        docstring has the shape). A refusal or a crash of the driver raises :class:`ContpDriverError` with what it printed; a run
        past its time limit raises :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`."""
        if self.python is None or not Path(self.python).is_file():
            raise ContpDriverError(f"ConTP helper environment not configured: {HELPER_ENV_HINT}.{unset_variable_note(CONTP_ENV_VAR)}")
        problems = missing_contp_assets(self.root, self.hub_dir)
        if problems:
            raise ContpDriverError("ConTP is not ready:\n  - " + "\n  - ".join(problems))
        if not sequences:
            return []
        limit = self.time_limit or TimeLimit.start(TOOL, tool="the ConTP driver")
        threads = resolve_cpus(self.threads)
        with tempfile.TemporaryDirectory(prefix="funsuite_contp_") as tmp:
            scratch = Path(tmp)
            request = scratch / "request.json"
            response = scratch / "response.json"
            request.write_text(
                json.dumps(
                    {
                        "version": PROTOCOL_VERSION,
                        "contp_dir": str(self.root),
                        "hub_checkpoints": str(self.hub_dir),
                        "esm_model": ESM2_MODEL,
                        "esm_layer": ESM2_LAYER,
                        "esm_files": list(ESM2_FILES),
                        "device": device,
                        "threads": threads,
                        "max_residues": int(max_residues),
                        "batch_tokens": int(batch_tokens),
                        "top_substrates": int(top_substrates),
                        "top_tc": int(top_tc),
                        "sequences": [{"id": name, "sequence": sequence} for name, sequence in sequences],
                    }
                ),
                encoding="utf-8",
            )
            # -I: isolated mode (no package directory of this environment, no PYTHON* variable); -B: write no __pycache__ into the
            # environment or the upstream code directory.
            cmd = [str(self.python), "-I", "-B", str(CONTP_DRIVER_SCRIPT), str(request), str(response)]
            self.log.info(
                "ConTP driver: %d sequence(s), with %s on %d thread(s), device %s (ESM-2 650M and the two heads load once in the process)",
                len(sequences),
                self.python,
                threads,
                device,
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
                raise ContpDriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[contp driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise ContpDriverError(f"{CONTP_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail))
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ContpDriverError(f"the ConTP driver wrote no readable answer: {exc}") from exc
        return self._proteins(answer, [name for name, _ in sequences])

    def _proteins(self, answer: Any, names: Sequence[str]) -> list[dict[str, Any]]:
        """The driver's answer in the documented shape; anything else is a driver error."""
        if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
            raise ContpDriverError(
                f"the ConTP driver answered format version {answer.get('version') if isinstance(answer, dict) else None!r}, "
                f"expected {PROTOCOL_VERSION}: {str(answer)[:200]}"
            )
        proteins = answer.get("proteins")
        if not isinstance(proteins, list) or [str(p.get("id")) for p in proteins if isinstance(p, dict)] != list(names):
            raise ContpDriverError(f"the ConTP driver answered an unexpected payload: {str(answer)[:200]}")
        self.report = {
            key: answer.get(key)
            for key in ("device", "device_requested", "torch", "fair_esm", "python", "threads", "proteins_scored", "wall_time_s")
        }
        return proteins
