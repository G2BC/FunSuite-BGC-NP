"""Baktfold wrapper: structure search of proteins with ProstT5 3Di strings and Foldseek, installed at setup and run offline on the CPU (T287, split (a)).

Baktfold (Bouras et al.; https://github.com/gbouras13/baktfold, version 0.4.0, MIT) predicts the 3Di structural alphabet of every protein with the ProstT5 language
model (the package ``pholdlib`` 0.1.2 runs it) and searches the 3Di strings with Foldseek 10.941cd33 (GPL-3.0, an external binary) against four structure databases:
the AlphaFold models of Swiss-Prot, AFDBClusters (the AlphaFold database clustered by Foldseek), the PDB and CATH. ``funsuite baktfold`` runs its two commands as their own
processes, ``baktfold proteins-predict --cpu`` and ``baktfold proteins-compare --keep-tmp-files``, in the helper environment ``funsuite-baktfold``
(``workflow/envs/baktfold.yaml``, ``FUNSUITE_BAKTFOLD_ENV``), and keeps Baktfold's per-database hit tables (``foldseek_results_{swissprot,afdb_clusters,pdb,cath}.tsv``: every
hit at E <= 1e-3, up to 1000 per query and database). Nothing of Baktfold is modified or re-implemented, and this module transfers no label, applies no threshold and
sets no level: what a hit means is a later step's (the BGC Annotate annotator is split (b) of the same work).

**The device.** ProstT5 runs on the CPU only, always (``--cpu``; the log must say ``['cpu']`` or the run fails): Baktfold would pick CUDA, then the Apple GPU, then the CPU, and
this host's GPU is not used. There is no option for a GPU. Measured on 8 threads of an Apple M5: 7.1 ms per residue for the 3Di prediction (6 GB resident per process) and
0.46 s per query for the four searches (7 GB at the peak, 6.5 GB for AFDBClusters alone), plus a fixed cost of about a minute per ``proteins-compare`` whatever the number of queries (the databases load: one protein took 50 s on 3 threads).

**Setup installs exactly two pinned files, and never ``baktfold install``** (:func:`bootstrap_baktfold`): the database tarball of Zenodo record 23966802
(``baktfold_db_v0.2.0.tar.gz``, 8,733,619,674 bytes, md5 checked on the stream) is streamed through ``tarfile`` and never stored (52 files, 11.5 GB, each checked against its
pinned size and sha256 before it replaces anything); and ``pytorch_model.bin`` of ``Rostlab/ProstT5_fp16`` at a pinned commit (5,637,876,077 bytes) with the five small
files of the model, which Baktfold reads from a Hugging Face cache layout inside the database directory (``models--Rostlab--ProstT5_fp16/{blobs,refs,snapshots}``). ``baktfold install``
keeps a Hugging Face blob, a copy of the tarball and the extracted files at once (about 3 times the database) and, with transformers 5.x, also fetches a second 5.3 GB
``model.safetensors``; none of that is done. One asset root, ``FUNSUITE_BAKTFOLD_DIR`` (default ``third_party/baktfold``), holds both, with ``funsuite_baktfold_manifest.json``
written last. ``funsuite setup --baktfold-from-dir DIR`` registers an existing copy (a ``baktfold install`` directory or another asset root) after every file matches its pin,
downloading nothing (hard-linked when on the same disk, else copied).

**The pre-flight** (:func:`check_baktfold_health`) verifies and downloads nothing: the manifest, every pinned file at its size (``deep``: its sha256, which reads 17 GB; setup and
``--check-only`` do), the Hugging Face cache layout, the environment's ``baktfold`` and ``foldseek`` programs and the versions of Baktfold, pholdlib, Foldseek, PyTorch and transformers.
**A run makes no request**: ``HF_HUB_OFFLINE=1`` and ``TRANSFORMERS_OFFLINE=1`` are set, and the weights are read from the asset root. Baktfold checks the md5 of the six ProstT5 files at
every run and, were one wrong, would try to download it (from Hugging Face, then Zenodo); the pre-flight refuses such a root first.

**Licences.** Baktfold: MIT. pholdlib: MIT. ProstT5 code: MIT; the weights' Hugging Face card states ``license: mit`` and nothing else (accepted by the user as stated). Foldseek: GPL-3.0, run
only as a separate process, never shipped. The database bundle: CC BY 4.0 (Zenodo record 23966802, credited in ``NOTICE``); its parts: the AlphaFold Protein Structure Database
(CC BY 4.0), the PDB (CC0), CATH (CC BY 4.0) and the UniProt names of Swiss-Prot (CC BY 4.0). The origin of the other tables of ``baktfold.db`` (PDB chain names through SIFTS) is not stated by the record.
"""

from __future__ import annotations

import csv
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import tarfile
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache, partial
from importlib import resources
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import TOOL_DEFAULTS, thread_environment
from .reporting import TimeLimit, ToolTimeoutError, run_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import distribution_version, env_bin_dir, tool_subprocess_env, unset_variable_note

logger = logging.getLogger("funsuite.baktfold")

# ---------------------------------------------------------------------------------------------
# Pins (verified 2026-11-11 and 12 against the Zenodo and Hugging Face APIs and the study's installation)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name a record carries and the name in the provenance label.
TOOL = "baktfold"
BAKTFOLD_TOOL = "Baktfold"
BAKTFOLD_METHOD_TOOL = "baktfold"
BAKTFOLD_VERSION = "0.4.0"
PHOLDLIB_VERSION = "0.1.2"
FOLDSEEK_VERSION = "10.941cd33"
BAKTFOLD_REPO_URL = "https://github.com/gbouras13/baktfold"
BAKTFOLD_ENV_VAR = "FUNSUITE_BAKTFOLD_ENV"
BAKTFOLD_DIR_VAR = asset_dir_variable(TOOL)
BAKTFOLD_ENV_FILE = "workflow/envs/baktfold.yaml"
BAKTFOLD_ENV_NAME = "funsuite-baktfold"
BAKTFOLD_MANIFEST = "funsuite_baktfold_manifest.json"
#: The directory of a sample's results ``funsuite baktfold`` writes (``<sample>/baktfold/``).
SAMPLE_DIR = "baktfold"

#: What the helper environment must provide (``workflow/envs/baktfold.yaml``, which a test keeps equal): distribution name -> version. Foldseek is checked by its own ``version`` command.
BAKTFOLD_PINNED_VERSIONS: dict[str, str] = {
    "baktfold": BAKTFOLD_VERSION,
    "pholdlib": PHOLDLIB_VERSION,
    "torch": "2.14.1",
    "transformers": "5.22.2",
}

#: Baktfold's database release (its ``DB_VERSION``) and where it is: Zenodo record 23966802, published 2026-11-05, CC BY 4.0.
DATABASE_VERSION = "0.2.0"
DATABASE_RECORD = "23966802"
DATABASE_DOI = "10.5281/zenodo.23966802"
DATABASE_LICENCE = "CC BY 4.0"
ZENODO_RECORD_URL = f"https://zenodo.org/records/{DATABASE_RECORD}"


@dataclass(frozen=True)
class TarballPin:
    """The database tarball: the URL baktfold's own ``VERSION_DICTIONARY["0.2.0"]`` names, the size and md5 the Zenodo record publishes (also baktfold's pinned md5) and the one
    directory its 52 members are in."""

    name: str
    url: str
    size: int
    md5: str
    top_directory: str


TARBALL = TarballPin(
    name="baktfold_db_v0.2.0.tar.gz",
    url=f"{ZENODO_RECORD_URL}/files/baktfold_db_v0.2.0.tar.gz?download=1",
    size=8_733_619_674,
    md5="350c4d2158ecbb8f411c2ec9519491fa",
    top_directory="baktfold_db",
)

#: ProstT5 (``Rostlab/ProstT5_fp16``): the model repository at the commit Baktfold's md5 table was made against (the head since 2023-08-07), and the Hugging Face cache directory
#: Baktfold and ``transformers`` read it from, inside the database directory.
PROSTT5_MODEL = "Rostlab/ProstT5_fp16"
PROSTT5_COMMIT = "07a6547d51de603f1be84fd9f2db4680ee535a86"
PROSTT5_CACHE_DIR = "models--Rostlab--ProstT5_fp16"
PROSTT5_URL = "https://huggingface.co/Rostlab/ProstT5_fp16/resolve/{commit}/{name}"
PROSTT5_LICENCE = "MIT (Hugging Face model card front matter and the ProstT5 repository; no separate weights terms are stated)"

BAKTFOLD_DATABASES: tuple[str, ...] = ("swissprot", "afdbclusters", "pdb", "cath")
#: The per-database hit table Baktfold keeps (``--keep-tmp-files``), by the name this module gives the database.
HIT_FILES: dict[str, str] = {
    "swissprot": "foldseek_results_swissprot.tsv",
    "afdbclusters": "foldseek_results_afdb_clusters.tsv",
    "pdb": "foldseek_results_pdb.tsv",
    "cath": "foldseek_results_cath.tsv",
}
#: The columns of those tables (``--format-output`` of baktfold's ``create_result_tsv``), in this order, with no header line.
HIT_COLUMNS: tuple[str, ...] = ("query", "target", "bits", "fident", "evalue", "qstart", "qend", "qlen", "tstart", "tend", "tlen")

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {BAKTFOLD_ENV_FILE} (conda env '{BAKTFOLD_ENV_NAME}') and stores {BAKTFOLD_ENV_VAR} in the funsuite "
    f"environments; otherwise point {BAKTFOLD_ENV_VAR} at that environment's prefix or bin/ directory; nothing is installed at run time"
)

LICENCE_NOTICE = (
    "Baktfold and pholdlib are MIT; the ProstT5 weights state 'license: mit' on their Hugging Face card and nothing more; Foldseek is GPL-3.0 and runs only as a "
    "separate process; the database bundle is CC BY 4.0 (Zenodo record 23966802: AlphaFold DB models CC BY 4.0, PDB CC0, CATH CC BY 4.0, UniProt names CC BY 4.0). "
    "Credit the Baktfold database when you use its results (NOTICE)."
)


class BaktfoldError(RuntimeError):
    """Baktfold could not be installed or run, or wrote something FunSuite cannot read."""


def baktfold_method() -> str:
    """``upstream:baktfold@0.4.0``: the provenance label of every value Baktfold computed (the 3Di strings and the Foldseek hits)."""
    return upstream_method(BAKTFOLD_METHOD_TOOL, BAKTFOLD_VERSION)


def options() -> dict[str, Any]:
    """The Baktfold options of every run: ``TOOL_DEFAULTS["baktfold"]`` (a constant of the code; upstream's defaults, written out)."""
    return dict(TOOL_DEFAULTS["baktfold"])


# ---------------------------------------------------------------------------------------------
# The pinned files
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FilePin:
    """One file of the asset root: its path under the root, size, sha256, where it comes from and the name it has upstream."""

    path: str
    size: int
    sha256: str
    source: str  # "tarball" | "huggingface" | "derived"
    upstream_name: str


@lru_cache(maxsize=1)
def files_table_text() -> str:
    return (resources.files("funsuite_bgc_np") / "resources" / "baktfold" / "baktfold_files.tsv").read_text(encoding="utf-8")


def files_table_sha256() -> str:
    return hashlib.sha256(files_table_text().encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def pinned_files() -> dict[str, FilePin]:
    """``{path under the asset root: FilePin}`` of the packaged files table (``resources/baktfold/baktfold_files.tsv``), in file order."""
    rows = list(csv.DictReader(files_table_text().splitlines(), delimiter="\t"))
    return {r["path"]: FilePin(r["path"], int(r["bytes"]), r["sha256"], r["source"], r["upstream_name"]) for r in rows}


def database_pins() -> dict[str, FilePin]:
    """The files of the database tarball (``source`` ``tarball``), by their name in the tarball and the asset root."""
    return {path: pin for path, pin in pinned_files().items() if pin.source == "tarball"}


def prostt5_pins() -> dict[str, FilePin]:
    """The ProstT5 blobs downloaded from Hugging Face (``source`` ``huggingface``), by path under the asset root."""
    return {path: pin for path, pin in pinned_files().items() if pin.source == "huggingface"}


def refs_main_pin() -> FilePin:
    """The ``refs/main`` file of the Hugging Face cache layout (the commit, written by setup)."""
    return next(pin for pin in pinned_files().values() if pin.source == "derived")


def snapshot_directory(root: Path) -> Path:
    return root / PROSTT5_CACHE_DIR / "snapshots" / PROSTT5_COMMIT


def snapshot_path(root: Path, pin: FilePin) -> Path:
    """Where ``transformers`` finds the file ``pin`` as the model's ``pin.upstream_name``: a link (or copy) of the blob."""
    return snapshot_directory(root) / pin.upstream_name


def sha256_of(path: Path, chunk_size: int = 16 * 1024 * 1024) -> str:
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


def _intact(path: Path, pin: FilePin, *, deep: bool = True) -> bool:
    return _size_ok(path, pin.size) and (not deep or sha256_of(path) == pin.sha256)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def baktfold_root() -> Path:
    """The asset root: ``FUNSUITE_BAKTFOLD_DIR`` or ``third_party/baktfold`` (:func:`tool_assets.tool_asset_root`). It is the database directory Baktfold's ``-d`` names."""
    return tool_asset_root(TOOL)


def baktfold_env_bin() -> Path | None:
    """``bin/`` of the helper environment (``FUNSUITE_BAKTFOLD_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(BAKTFOLD_ENV_VAR)


def baktfold_env_python() -> Path | None:
    bin_dir = baktfold_env_bin()
    return None if bin_dir is None else bin_dir / "python"


def _executable(bin_dir: Path | None, name: str) -> Path | None:
    if bin_dir is None:
        return None
    path = bin_dir / name
    return path if path.is_file() and os.access(path, os.X_OK) else None


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

BAKTFOLD_ASSET_KEYS: tuple[str, ...] = ("database", "prostt5")


def _setup_hint() -> str:
    return f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation.{asset_root_hint(TOOL)}"


def read_manifest(root: Path) -> dict[str, Any] | None:
    try:
        manifest = json.loads((root / BAKTFOLD_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) else None


def baktfold_asset_problems(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`BAKTFOLD_ASSET_KEYS`); every list empty when the assets are ready.

    ``database``: the manifest ``funsuite setup`` wrote (and the files table it was made from, which must be the one this package carries) and each of the 52 database files at its size
    (``deep``: and its sha256). ``prostt5``: the six blobs and ``refs/main`` of the Hugging Face cache layout and the six files of the model's snapshot, which
    ``transformers`` opens (a link or a copy, at the blob's size). Nothing is downloaded.
    """
    root = root or baktfold_root()
    problems: dict[str, list[str]] = {key: [] for key in BAKTFOLD_ASSET_KEYS}
    hint = _setup_hint()
    manifest = read_manifest(root)
    if manifest is None:
        problems["database"].append(f"Baktfold is not installed: {root / BAKTFOLD_MANIFEST} is missing or unreadable. {hint}")
        return problems
    if manifest.get("baktfold_version") != BAKTFOLD_VERSION or manifest.get("files_table_sha256") != files_table_sha256():
        problems["database"].append(
            f"Baktfold in {root} was installed from another pin than this FunSuite's (version {manifest.get('baktfold_version')!r}, database "
            f"{manifest.get('database_version')!r}, expected {BAKTFOLD_VERSION} and database {DATABASE_VERSION}). {hint}"
        )
        return problems
    for path, pin in database_pins().items():
        target = root / path
        if not _size_ok(target, pin.size):
            problems["database"].append(f"Baktfold database file missing or changed: {target} (expected {pin.size} bytes, from Zenodo record {DATABASE_RECORD}). {hint}")
        elif deep and sha256_of(target) != pin.sha256:
            problems["database"].append(f"Baktfold database file {target} does not match the pinned sha256 {pin.sha256[:12]}...; delete it and run setup again. {hint}")
    for path, pin in prostt5_pins().items():
        target = root / path
        link = snapshot_path(root, pin)
        if not _size_ok(target, pin.size):
            problems["prostt5"].append(f"ProstT5 file missing or changed: {target} (expected {pin.size} bytes, {PROSTT5_MODEL} at {PROSTT5_COMMIT[:10]}). {hint}")
        elif deep and sha256_of(target) != pin.sha256:
            problems["prostt5"].append(f"ProstT5 file {target} does not match the pinned sha256 {pin.sha256[:12]}...; delete it and run setup again. {hint}")
        if not _size_ok(link, pin.size):
            problems["prostt5"].append(
                f"ProstT5 snapshot file missing or changed: {link} (the file {pin.upstream_name!r} of {PROSTT5_MODEL} at {PROSTT5_COMMIT[:10]} that transformers opens). {hint}"
            )
    refs = refs_main_pin()
    refs_path = root / refs.path
    try:
        refs_ok = refs_path.read_text(encoding="utf-8") == PROSTT5_COMMIT
    except OSError:
        refs_ok = False
    if not refs_ok:
        problems["prostt5"].append(f"ProstT5 reference file missing or changed: {refs_path} (it must hold the commit {PROSTT5_COMMIT}, which Baktfold's own md5 check reads). {hint}")
    return problems


def missing_baktfold_assets(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """Flat list of :func:`baktfold_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in baktfold_asset_problems(root, deep=deep).values() for message in messages]


def baktfold_deep_problems() -> list[str]:
    """The sha256 comparison of every installed file that ``funsuite setup`` and ``--check-only`` add to the sizes a run checks (reads 17 GB)."""
    return missing_baktfold_assets(deep=True)


def foldseek_version(bin_dir: Path, limit: TimeLimit | None = None) -> str:
    """What ``foldseek version`` prints (``10.941cd33``); :class:`BaktfoldError` saying why when it cannot be read."""
    foldseek = _executable(bin_dir, "foldseek")
    if foldseek is None:
        raise BaktfoldError(f"The Baktfold environment has no foldseek in {bin_dir}: {HELPER_ENV_HINT}.")
    limit = limit or TimeLimit.probe(f"'foldseek version' of {foldseek}")
    result = run_process([str(foldseek), "version"], limit=limit, capture_output=True, text=True, check=False, env=tool_subprocess_env(bin_dir))
    found = (result.stdout or "").strip().splitlines()
    if result.returncode != 0 or not found:
        raise BaktfoldError(f"'{foldseek} version' failed (exit {result.returncode}): {((result.stdout or '') + (result.stderr or '')).strip()[-300:]}")
    return found[0].strip()


def check_baktfold_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of the ``baktfold`` tool id (the ``check_tool_health`` shape): the pinned files (size; ``deep``: sha256 too), the helper environment's ``baktfold`` and
    ``foldseek`` programs and the versions of Baktfold, pholdlib, PyTorch, transformers and Foldseek. Nothing is downloaded, installed or loaded: the versions come from the
    packages' metadata, not from importing them."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "versions": {}, "errors": []}
    problems = baktfold_asset_problems(deep=deep)
    for key in BAKTFOLD_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    bin_dir = baktfold_env_bin()
    python = None if bin_dir is None else bin_dir / "python"
    status["binaries"]["baktfold_env_python"] = python is not None and python.is_file()
    for name in ("baktfold", "foldseek"):
        status["binaries"][name] = _executable(bin_dir, name) is not None
    if python is None or not python.is_file() or not status["binaries"]["baktfold"] or not status["binaries"]["foldseek"]:
        status["ready"] = False
        where = f" ({bin_dir} lacks python, baktfold or foldseek)" if bin_dir is not None else ""
        status["errors"].append(f"Baktfold helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(BAKTFOLD_ENV_VAR)}")
        return status

    for dist, wanted in BAKTFOLD_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status["versions"][dist] = found
        status["packages"][dist] = found is not None
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the Baktfold helper environment {python}, but {wanted} is pinned. Recreate the environment from "
                f"{BAKTFOLD_ENV_FILE}; nothing is installed at run time."
            )
    try:
        found_foldseek = foldseek_version(bin_dir)
    except (BaktfoldError, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status["versions"]["foldseek"] = found_foldseek
    if found_foldseek != FOLDSEEK_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"Foldseek {found_foldseek} in the Baktfold helper environment {bin_dir}, but {FOLDSEEK_VERSION} is pinned (Baktfold {BAKTFOLD_VERSION} requires it). "
            f"Recreate the environment from {BAKTFOLD_ENV_FILE}; nothing is installed at run time."
        )
    status["version"] = status["versions"].get("baktfold")
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-baktfold)
# ---------------------------------------------------------------------------------------------

#: ``urlopen``-shaped callable: ``(request, timeout) -> response``; setup passes the real one, a test its own.
Opener = Callable[..., Any]

#: Free space kept beyond what an installation writes.
FREE_SPACE_MARGIN = 1 << 30
INCOMING_DIR = ".incoming"


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def disk_problem(root: Path, needed: int) -> str | None:
    """``None`` when ``root`` (or its nearest existing parent) has ``needed`` bytes and :data:`FREE_SPACE_MARGIN` free, else the sentence that says how much more is needed."""
    probe = root
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if free < needed + FREE_SPACE_MARGIN:
        return (
            f"Not enough free disk space for the Baktfold installation: {free / 1e9:.1f} GB free at {probe}, {(needed + FREE_SPACE_MARGIN) / 1e9:.1f} GB needed "
            f"({needed / 1e9:.1f} GB of files and a margin). Free the space or point {BAKTFOLD_DIR_VAR} at a larger disk, then run 'funsuite setup --tools {TOOL}' again."
        )
    return None


class _CountingReader:
    """A read-only file object over a download that counts the bytes and computes the md5 of everything read, so the tarball is checked as it streams past."""

    def __init__(self, source: Any) -> None:
        self.source = source
        self.size = 0
        self.md5 = hashlib.md5(usedforsecurity=False)  # the checksum Zenodo publishes for the record: integrity, not security

    def read(self, size: int = -1) -> bytes:
        data = self.source.read(size)
        self.size += len(data)
        self.md5.update(data)
        return data

    def drain(self) -> None:
        while self.read(1 << 20):
            pass


def extract_database(stream: Any, root: Path, names: Sequence[str] | None = None, reporter: Any = None) -> dict[str, Any]:
    """Read the database tarball from ``stream`` (a binary file object: the HTTP response) through ``tarfile`` in streaming mode and install what it holds.

    Only the regular files ``<top directory>/<name>`` whose ``name`` is in :func:`database_pins` and in ``names`` (default: all) are written, each to
    ``<root>/.incoming/<name>`` and checked against its pinned size and sha256 on the way; any other member is not read (and counted). After the stream's end the whole tarball is
    checked against its pinned size and md5 and every wanted file must have been found; only then are the files moved into ``root``. A failure at any point removes
    ``.incoming`` and installs nothing. Returns ``{"installed": [...], "ignored_members": n, "tarball_bytes": n, "tarball_md5": ...}``.
    """
    pins = database_pins()
    wanted = set(pins) if names is None else set(names)
    incoming = root / INCOMING_DIR
    if incoming.exists():
        shutil.rmtree(incoming)
    incoming.mkdir(parents=True)
    reader = _CountingReader(stream)
    found: set[str] = set()
    ignored = 0
    try:
        try:
            with tarfile.open(fileobj=reader, mode="r|gz") as tar:  # a stream: members are read once, in order
                for member in tar:
                    parts = [part for part in member.name.split("/") if part not in ("", ".")]
                    name = parts[1] if len(parts) == 2 and parts[0] == TARBALL.top_directory else None
                    if not member.isreg() or name is None or name not in pins:
                        ignored += 1
                        continue
                    if name in found:
                        raise BaktfoldError(f"The tarball {TARBALL.name} holds {name} twice: it is not the pinned archive; nothing was installed.")
                    if name not in wanted:
                        found.add(name)
                        continue
                    pin = pins[name]
                    source = tar.extractfile(member)
                    if source is None:
                        raise BaktfoldError(f"The tarball member {name} cannot be read; nothing was installed.")
                    digest, written = hashlib.sha256(), 0
                    part = incoming / f"{name}.part"
                    with source, part.open("wb") as out:
                        for block in iter(partial(source.read, 8 * 1024 * 1024), b""):
                            out.write(block)
                            digest.update(block)
                            written += len(block)
                    if written != pin.size or digest.hexdigest() != pin.sha256:
                        raise BaktfoldError(
                            f"{name} of {TARBALL.name} is not the pinned file (size {written}, sha256 {digest.hexdigest()[:12]}...; expected {pin.size} and {pin.sha256[:12]}...); nothing was installed."
                        )
                    os.replace(part, incoming / name)
                    found.add(name)
                    _say(f"{name}: {written:,} bytes, sha256 {pin.sha256[:12]}... as pinned", reporter)
        except (tarfile.TarError, zlib.error, EOFError, OSError, http.client.HTTPException) as exc:
            raise BaktfoldError(f"The stream of {TARBALL.name} broke or is not a gzip tar archive ({type(exc).__name__}: {exc}); nothing was installed. Run setup again.") from exc
        reader.drain()
        if reader.size != TARBALL.size or reader.md5.hexdigest() != TARBALL.md5:
            raise BaktfoldError(
                f"The download of {TARBALL.name} has {reader.size} bytes and md5 {reader.md5.hexdigest()}, not the pinned {TARBALL.size} and {TARBALL.md5} "
                f"(Zenodo record {DATABASE_RECORD}); nothing was installed."
            )
        missing = sorted(set(pins) - found)
        if missing:
            raise BaktfoldError(f"The tarball {TARBALL.name} lacks {len(missing)} pinned file(s), e.g. {missing[:3]}; nothing was installed. Review the pins in resources/baktfold/baktfold_files.tsv.")
        for name in sorted(wanted):
            os.replace(incoming / name, root / name)
    finally:
        shutil.rmtree(incoming, ignore_errors=True)
    return {"installed": sorted(wanted), "ignored_members": ignored, "tarball_bytes": reader.size, "tarball_md5": reader.md5.hexdigest()}


def install_database(root: Path, names: Sequence[str] | None = None, reporter: Any = None, opener: Opener | None = None) -> dict[str, Any]:
    """Stream the pinned database tarball from Zenodo into ``root`` (:func:`extract_database`); the tarball is never stored."""
    request = urllib.request.Request(TARBALL.url, headers={"User-Agent": "FunSuite-BGC-NP"})
    manual = f"Check the network and run 'funsuite setup --tools {TOOL}' again (the database cannot be resumed: its {TARBALL.size / 1e9:.1f} GB are streamed again)."
    opener = opener or urllib.request.urlopen
    _say(f"Streaming {TARBALL.url} ({TARBALL.size:,} bytes, never stored) -> {root}", reporter)
    try:
        with opener(request, timeout=120) as response:
            return extract_database(response, root, names, reporter)
    except urllib.error.URLError as exc:
        raise BaktfoldError(f"Failed to download {TARBALL.url}: {exc}. {manual}") from exc


def download_pinned(url: str, target: Path, size: int, sha256: str, reporter: Any = None, opener: Opener | None = None) -> None:
    """Fetch one pinned file through ``<target>.part``, resuming a partial file with an HTTP ``Range`` request, and refuse any size or sha256 but the pinned ones."""
    manual = f"Download {url} (sha256 {sha256}) by hand to {target} and rerun 'funsuite setup --tools {TOOL}'."
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    opener = opener or urllib.request.urlopen
    have = part.stat().st_size if part.is_file() else 0
    if have > size:
        part.unlink()
        have = 0
    _say(f"Downloading {url} ({size:,} bytes{f', resuming at {have:,}' if have else ''}) -> {target}", reporter)
    try:
        if have < size:
            headers = {"User-Agent": "FunSuite-BGC-NP"}
            if have:
                headers["Range"] = f"bytes={have}-"
            with opener(urllib.request.Request(url, headers=headers), timeout=120) as response:
                if have and getattr(response, "status", 200) != 206:  # the server ignored the Range header: start again from the beginning
                    have = 0
                with part.open("ab" if have else "wb") as out:
                    shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except (OSError, urllib.error.URLError, http.client.HTTPException) as exc:  # the partial file stays: the next setup resumes it
        raise BaktfoldError(f"Failed to download {url}: {exc}. {manual}") from exc
    problem = None
    if part.stat().st_size != size:
        problem = f"{part.stat().st_size} bytes, not the pinned {size}"
    elif sha256_of(part) != sha256:
        problem = f"sha256 {sha256_of(part)}, not the pinned {sha256}"
    if problem:
        part.unlink()
        raise BaktfoldError(f"The download of {url} has {problem}; it was deleted and nothing was installed. {manual}")
    os.replace(part, target)


def link_prostt5_snapshot(root: Path) -> None:
    """Write ``refs/main`` and the snapshot links of the Hugging Face cache layout from the blobs in place: ``snapshots/<commit>/<name>`` -> ``../../blobs/<blob>`` (a relative link, so
    the root can be moved), and the commit in ``refs/main``. A link that is already right is kept."""
    refs = root / refs_main_pin().path
    if not refs.is_file() or refs.read_text(encoding="utf-8") != PROSTT5_COMMIT:
        _write_atomic(refs, PROSTT5_COMMIT.encode("utf-8"))
    snapshot = snapshot_directory(root)
    snapshot.mkdir(parents=True, exist_ok=True)
    for pin in prostt5_pins().values():
        link = snapshot / pin.upstream_name
        relative = os.path.join("..", "..", "blobs", Path(pin.path).name)
        if link.is_symlink() and os.readlink(link) == relative and link.exists():
            continue
        if link.is_symlink() or link.exists():
            link.unlink()
        try:
            os.symlink(relative, link)
        except OSError:  # a file system without links: a copy of the (small or large) blob
            shutil.copyfile(root / pin.path, link)


def install_prostt5(root: Path, names: Sequence[str] | None = None, reporter: Any = None, opener: Opener | None = None) -> None:
    """Download the ProstT5 files of :func:`prostt5_pins` that ``names`` selects (default: all) from Hugging Face at the pinned commit and lay out the cache."""
    for path, pin in prostt5_pins().items():
        if names is not None and path not in names:
            continue
        download_pinned(PROSTT5_URL.format(commit=PROSTT5_COMMIT, name=pin.upstream_name), root / path, pin.size, pin.sha256, reporter, opener)
    link_prostt5_snapshot(root)


def _write_manifest(root: Path, *, installed_via: str, registered_from: str | None = None, stream: dict[str, Any] | None = None) -> None:
    manifest: dict[str, Any] = {
        "tool": BAKTFOLD_TOOL,
        "baktfold_version": BAKTFOLD_VERSION,
        "pholdlib_version": PHOLDLIB_VERSION,
        "foldseek_version": FOLDSEEK_VERSION,
        "repository": BAKTFOLD_REPO_URL,
        "database_version": DATABASE_VERSION,
        "database": {
            "zenodo_record": DATABASE_RECORD,
            "doi": DATABASE_DOI,
            "licence": DATABASE_LICENCE,
            "tarball": TARBALL.name,
            "tarball_url": TARBALL.url,
            "tarball_bytes": TARBALL.size,
            "tarball_md5": TARBALL.md5,
        },
        "prostt5": {"model": PROSTT5_MODEL, "commit": PROSTT5_COMMIT, "licence": PROSTT5_LICENCE, "device": "cpu"},
        "installed_via": installed_via,
        "registered_from": registered_from,
        "stream": stream,
        "files_table_sha256": files_table_sha256(),
        "files": {path: {"bytes": pin.size, "sha256": pin.sha256, "source": pin.source} for path, pin in pinned_files().items()},
    }
    _write_atomic(root / BAKTFOLD_MANIFEST, (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def _source_file(source: Path, pin: FilePin) -> Path | None:
    """Where an existing Baktfold directory holds the file ``pin``: a database file next to the others; a ProstT5 file in the model's snapshot (the layout of ``baktfold install`` and of
    this asset root) or its blob; ``None`` when neither is there."""
    if pin.source == "tarball":
        candidate = source / pin.path
        return candidate if candidate.is_file() else None
    if pin.source == "huggingface":
        for candidate in (source / PROSTT5_CACHE_DIR / "snapshots" / PROSTT5_COMMIT / pin.upstream_name, source / pin.path):
            if candidate.is_file():
                return candidate
    return None


def register_existing(source: Path, root: Path, reporter: Any = None) -> dict[str, Any]:
    """``--baktfold-from-dir``: install an existing Baktfold database directory (a ``baktfold install`` directory or another asset root) after every file matches its pin.
    Nothing is downloaded and nothing is installed unless all files are right.

    Every database file and ProstT5 blob is looked up in ``source``, checked for its pinned size and sha256 (the source is read, never written), then hard-linked into ``root`` when
    on the same file system and copied through a ``.part`` otherwise; a file already in place and intact is left alone. Returns the stream-less manifest facts.
    """
    source = source.expanduser().resolve()
    if not source.is_dir():
        raise BaktfoldError(f"--baktfold-from-dir {source} is not a directory.")
    chosen: dict[str, Path] = {}
    pins = {**database_pins(), **prostt5_pins()}
    for path, pin in pins.items():
        found = _source_file(source, pin)
        if found is None:
            raise BaktfoldError(f"--baktfold-from-dir {source} has no {pin.upstream_name} ({'a database file' if pin.source == 'tarball' else 'a ProstT5 file'}); nothing was installed.")
        if not _size_ok(found, pin.size):
            raise BaktfoldError(f"{found} has {found.stat().st_size:,} bytes, not the pinned {pin.size:,}; it is not the file of Baktfold database {DATABASE_VERSION}. Nothing was installed.")
        chosen[path] = found
    for path, found in chosen.items():
        _say(f"Checking the sha256 of {found}", reporter)
        if sha256_of(found) != pins[path].sha256:
            raise BaktfoldError(f"{found} does not match the pinned sha256 {pins[path].sha256[:12]}...; it is not the file of Baktfold database {DATABASE_VERSION}. Nothing was installed.")
    root.mkdir(parents=True, exist_ok=True)
    todo = {path: found for path, found in chosen.items() if not (root / path).exists() or not os.path.samefile(found, root / path)}
    need = sum(pins[path].size for path in todo)
    how: dict[str, int] = {"in_place": len(chosen) - len(todo), "hard_linked": 0, "copied": 0}
    for path, found in todo.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        part.unlink(missing_ok=True)
        try:
            os.link(found.resolve(), part)
            how["hard_linked"] += 1
        except OSError:
            problem = disk_problem(root, need)
            if problem:
                raise BaktfoldError(problem) from None
            shutil.copyfile(found, part)
            how["copied"] += 1
        os.replace(part, target)
    link_prostt5_snapshot(root)
    _say(f"Registered {len(chosen)} file(s) from {source}: {how}", reporter)
    return {"registered_from": str(source), "how": how}


def bootstrap_baktfold(
    reporter: Any = None,
    target_dir: Path | None = None,
    from_dir: Path | str | None = None,
    opener: Opener | None = None,
) -> Path:
    """Install the Baktfold database and the ProstT5 weights (installation only).

    Idempotent: an installation that already passes :func:`missing_baktfold_assets` ``deep`` is left alone. Otherwise the database files that are missing or differ are streamed from
    the tarball (:func:`install_database`: the whole tarball is read again, only those files are written) and the missing or changed ProstT5 files are downloaded
    (:func:`install_prostt5`). ``from_dir`` registers an existing directory instead (:func:`register_existing`) and downloads nothing. The manifest is written last. The Python
    packages and Foldseek are **not** installed here: they come from ``workflow/envs/baktfold.yaml`` when the helper environment is created.
    """
    root = target_dir or baktfold_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping Baktfold {BAKTFOLD_VERSION} (database {DATABASE_VERSION}, ProstT5 at {PROSTT5_COMMIT[:10]}) in {root}...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE_NOTICE}", reporter)
    db_bad: list[str] = []
    prost_bad: list[str] = []
    if from_dir is None:
        _say("Checking the installed files against their pinned sha256 (17 GB)...", reporter)
        db_bad = [path for path, pin in database_pins().items() if not _intact(root / path, pin)]
        prost_bad = [path for path, pin in prostt5_pins().items() if not _intact(root / path, pin)]
        if not db_bad and not prost_bad and not missing_baktfold_assets(root):
            _say(f"Baktfold is already installed and intact in {root}", reporter)
            return root
    stream: dict[str, Any] | None = None
    registered: str | None = None
    if from_dir is not None:
        info = register_existing(Path(from_dir), root, reporter)
        registered = info["registered_from"]
    else:
        needed = sum(database_pins()[path].size for path in db_bad) + sum(prostt5_pins()[path].size for path in prost_bad)
        problem = disk_problem(root, needed)
        if problem:
            raise BaktfoldError(problem)
        if db_bad:
            stream = install_database(root, db_bad, reporter, opener)
        else:
            _say("The 52 database files are already present and intact; the tarball is not downloaded", reporter)
        if prost_bad or not (root / refs_main_pin().path).is_file():
            install_prostt5(root, prost_bad, reporter, opener)
        else:
            link_prostt5_snapshot(root)
    _write_manifest(root, installed_via="registered" if registered else "download", registered_from=registered, stream=stream)
    remaining = missing_baktfold_assets(root)
    if remaining:
        raise BaktfoldError("Baktfold bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _say(f"Baktfold assets ready in {root}. Python and Foldseek: {HELPER_ENV_HINT}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------

#: A query identifier Baktfold and Foldseek keep as written: Foldseek rewrites a ``|`` in a header to ``~PIPE~``, and a space ends the identifier.
SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9._:\-]+$")
DEVICE_LINE = re.compile(r"predictions on device\(s\): \[(.*?)\]")


def write_fasta(proteins: Sequence[tuple[str, str]], path: Path) -> Path:
    """``proteins`` (identifier, sequence) as FASTA, one line per sequence. An identifier must be one word of :data:`SAFE_IDENTIFIER` and unique."""
    seen: set[str] = set()
    for name, sequence in proteins:
        if not SAFE_IDENTIFIER.match(name):
            raise BaktfoldError(
                f"The identifier {name!r} cannot be used: Baktfold's Foldseek rewrites a '|' and splits a header at a blank, so identifiers must be made of letters, digits and . _ : - only. "
                "Rename the proteins in the FASTA."
            )
        if name in seen:
            raise BaktfoldError(f"The identifier {name!r} is used twice.")
        seen.add(name)
        if not sequence:
            raise BaktfoldError(f"{name} has no sequence")
    path.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
    return path


def baktfold_environment(scratch: Path, threads: int | None = None, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a Baktfold process: the helper environment's ``bin/`` first on ``PATH`` (Baktfold starts ``foldseek`` by name), no ``PYTHONPATH`` or user site, no bytecode
    written into the environment, the thread pools at ``threads``, **no network** (``HF_HUB_OFFLINE`` and ``TRANSFORMERS_OFFLINE``; the Hugging Face and torch caches, the
    temporary and matplotlib directories are in ``scratch``) and no Hugging Face endpoint or token from the host."""
    bin_dir = baktfold_env_bin()
    if bin_dir is None:
        raise BaktfoldError(f"The Baktfold environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(BAKTFOLD_ENV_VAR)}")
    env = thread_environment(threads, base=tool_subprocess_env(bin_dir, base))
    for key in ("HF_ENDPOINT", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "TRANSFORMERS_CACHE", "FOLDSEEK_DB"):
        env.pop(key, None)
    env.update(
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "HF_HOME": str(scratch / "huggingface"),
            "XDG_CACHE_HOME": str(scratch / "cache"),
            "TORCH_HOME": str(scratch / "torch"),
            "MPLCONFIGDIR": str(scratch / "matplotlib"),
            "TMPDIR": str(scratch / "tmp"),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )
    return env


def predict_command(executable: Path, fasta: Path, out: Path, root: Path, threads: int) -> list[str]:
    """``baktfold proteins-predict`` on the CPU with the options of :func:`options` written out. ``--cpu`` is always there: there is no GPU option."""
    opts = options()
    return [
        str(executable), "proteins-predict", "-i", str(fasta), "-o", str(out), "-d", str(root), "-t", str(threads), "-f", "--cpu",
        "--batch-size", str(opts["batch_size"]), "--mask-threshold", str(opts["mask_threshold"]),
    ]  # fmt: skip


def compare_command(executable: Path, fasta: Path, predictions: Path, out: Path, root: Path, threads: int) -> list[str]:
    """``baktfold proteins-compare`` of the 3Di strings of ``predictions`` against the four databases, every hit kept (``--keep-tmp-files``), with the options of :func:`options` written out."""
    opts = options()
    return [
        str(executable), "proteins-compare", "-i", str(fasta), "--predictions-dir", str(predictions), "-o", str(out), "-d", str(root), "-t", str(threads), "-f",
        "-e", str(opts["evalue"]), "-s", str(opts["sensitivity"]), "--max-seqs", str(opts["max_seqs"]), "--keep-tmp-files",
    ]  # fmt: skip


def _fasta_records(path: Path) -> dict[str, str]:
    records: dict[str, list[str]] = {}
    name = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0] if line[1:].split() else ""
            records[name] = []
        elif name is not None:
            records[name].append(line.strip())
    return {key: "".join(parts) for key, parts in records.items()}


def check_prediction(fasta: Path, predictions: Path, console: str) -> dict[str, Any]:
    """The checks of a finished ``proteins-predict`` (a protein without a 3Di, a 3Di of another length, a listed failure, any device but the CPU): :class:`BaktfoldError` when one fails.
    Returns ``{"device": "cpu", "queries": n}``."""
    inputs = _fasta_records(fasta)
    three_di_path = predictions / "baktfold_3di.fasta"
    if not three_di_path.is_file():
        raise BaktfoldError(f"Baktfold wrote no {three_di_path.name} in {predictions}")
    three_di = _fasta_records(three_di_path)
    if set(three_di) != set(inputs):
        raise BaktfoldError(f"Baktfold predicted 3Di for {len(three_di)} of the {len(inputs)} proteins")
    wrong = [name for name in inputs if len(three_di[name]) != len(inputs[name])]
    if wrong:
        raise BaktfoldError(f"The 3Di string of {len(wrong)} protein(s) has another length than the protein, e.g. {wrong[:3]}")
    fails = predictions / "fails.tsv"
    if fails.is_file() and fails.read_text(encoding="utf-8").strip():
        raise BaktfoldError(f"Baktfold listed failed proteins in {fails}")
    devices = DEVICE_LINE.findall(console)
    if devices != ["'cpu'"]:
        raise BaktfoldError(f"ProstT5 must run on the CPU only, but the log of Baktfold names the device(s) {devices or 'none'}")
    return {"device": "cpu", "queries": len(inputs)}


def read_hit_table(path: Path, order: Mapping[str, int]) -> list[tuple[str, ...]]:
    """The hits of one ``foldseek_results_*.tsv`` as rows of :data:`HIT_COLUMNS` (the text Foldseek wrote, cell by cell), sorted by the query's position in the input, then decreasing
    bit score, target and the row's text (Baktfold's row order depends on the threads). A line that is not 11 columns, a query that is not an input or a number that does not parse is a
    :class:`BaktfoldError`."""
    keyed: list[tuple[tuple[Any, ...], tuple[str, ...]]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        cells = tuple(line.split("\t"))
        if len(cells) != len(HIT_COLUMNS):
            raise BaktfoldError(f"{path.name} line {number} has {len(cells)} column(s), not {len(HIT_COLUMNS)}: {line[:160]!r}")
        if cells[0] not in order:
            raise BaktfoldError(f"{path.name} line {number} names the query {cells[0]!r}, which is not one of the {len(order)} proteins given")
        try:
            bits = float(cells[2])
            float(cells[3])
            float(cells[4])
            for cell in cells[5:]:
                int(cell)
        except ValueError as exc:
            raise BaktfoldError(f"{path.name} line {number} has a number that does not parse ({exc}): {line[:160]!r}") from exc
        keyed.append(((order[cells[0]], -bits, cells[1], line), cells))
    keyed.sort(key=lambda item: item[0])
    return [cells for _, cells in keyed]


@dataclass(frozen=True)
class BaktfoldRun:
    """What one pair of Baktfold processes left in its work directory."""

    queries: int
    residues: int
    device: str
    hits: dict[str, list[tuple[str, ...]]]
    seconds: dict[str, float]
    commands: dict[str, list[str]]
    predict_dir: Path
    compare_dir: Path
    console_logs: dict[str, Path]


def installed_versions() -> dict[str, str | None]:
    """The versions of the run's helper environment, read from the packages' metadata and ``foldseek version`` (what the run record states)."""
    bin_dir = baktfold_env_bin()
    python = None if bin_dir is None else bin_dir / "python"
    versions: dict[str, str | None] = {dist: (distribution_version(python, dist) if python is not None else None) for dist in BAKTFOLD_PINNED_VERSIONS}
    try:
        versions["foldseek"] = foldseek_version(bin_dir) if bin_dir is not None else None
    except (BaktfoldError, OSError, ToolTimeoutError):
        versions["foldseek"] = None
    return versions


def _run(command: Sequence[str], log_path: Path, limit: TimeLimit, env: Mapping[str, str], cwd: Path, what: str) -> float:
    started = time.monotonic()
    with log_path.open("w", encoding="utf-8") as log:
        result = run_process(command, limit=limit, check=False, cwd=cwd, env=dict(env), stdout=log, stderr=log, text=True)
    seconds = round(time.monotonic() - started, 3)
    if result.returncode != 0:
        tail = log_path.read_text(encoding="utf-8", errors="replace").strip()[-800:]
        raise BaktfoldError(f"{what} exited with {result.returncode}; the end of its log ({log_path}):\n{tail}")
    return seconds


def run_baktfold(
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    limit: TimeLimit,
    *,
    threads: int | None = None,
    root: Path | None = None,
) -> BaktfoldRun:
    """Run ``baktfold proteins-predict --cpu`` and ``baktfold proteins-compare --keep-tmp-files`` on ``proteins`` as their own processes and read the hit tables.

    The files are ``workdir/input.faa``, ``predict/`` and ``compare/`` (Baktfold's own output directories, kept) and the two console logs. Both processes share the
    deadline of ``limit`` (past it the process group is terminated: :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`). The pre-flight is repeated cheaply (the pinned sizes and the
    environment) so a missing asset stops the run before anything starts; no request is made (:func:`baktfold_environment`).
    """
    from .defaults import resolve_cpus

    root = root or baktfold_root()
    bin_dir = baktfold_env_bin()
    executable = _executable(bin_dir, "baktfold")
    if bin_dir is None or executable is None or _executable(bin_dir, "foldseek") is None:
        raise BaktfoldError(f"The Baktfold environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(BAKTFOLD_ENV_VAR)}")
    problems = missing_baktfold_assets(root)
    if problems:
        raise BaktfoldError("Baktfold is not ready:\n  - " + "\n  - ".join(problems))
    if not proteins:
        raise BaktfoldError("no protein to run Baktfold on")
    count = resolve_cpus(threads)
    # Absolute paths: the processes run with the work directory as their working directory, and Baktfold opens its input and output by the path it is given.
    workdir = workdir.resolve()
    root = root.resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    scratch = workdir / "scratch"
    for name in ("huggingface", "cache", "torch", "matplotlib", "tmp"):
        (scratch / name).mkdir(parents=True, exist_ok=True)
    fasta = write_fasta(proteins, workdir / "input.faa")
    predict_dir, compare_dir = workdir / "predict", workdir / "compare"
    for directory in (predict_dir, compare_dir):
        if directory.exists():
            shutil.rmtree(directory)
    env = baktfold_environment(scratch, count)
    commands = {
        "proteins-predict": predict_command(executable, fasta, predict_dir, root, count),
        "proteins-compare": compare_command(executable, fasta, predict_dir, compare_dir, root, count),
    }
    logs = {"proteins-predict": workdir / "predict.console.log", "proteins-compare": workdir / "compare.console.log"}
    seconds: dict[str, float] = {}
    try:
        seconds["proteins-predict"] = _run(commands["proteins-predict"], logs["proteins-predict"], limit, env, workdir, "baktfold proteins-predict")
        checked = check_prediction(fasta, predict_dir, logs["proteins-predict"].read_text(encoding="utf-8", errors="replace"))
        seconds["proteins-compare"] = _run(commands["proteins-compare"], logs["proteins-compare"], limit, env, workdir, "baktfold proteins-compare")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    order = {name: index for index, (name, _) in enumerate(proteins)}
    hits: dict[str, list[tuple[str, ...]]] = {}
    for database, filename in HIT_FILES.items():
        path = compare_dir / filename
        hits[database] = read_hit_table(path, order) if path.is_file() else []
    seconds["total"] = round(seconds["proteins-predict"] + seconds["proteins-compare"], 3)
    return BaktfoldRun(checked["queries"], sum(len(sequence) for _, sequence in proteins), checked["device"], hits, seconds, commands, predict_dir, compare_dir, logs)


# ---------------------------------------------------------------------------------------------
# The standalone command (funsuite baktfold)
# ---------------------------------------------------------------------------------------------

#: The files ``funsuite baktfold`` writes: the run record, one line per protein, and one sorted hit table with a header line per database (the rows Baktfold's
#: ``foldseek_results_*.tsv`` hold, same columns, in a stable order); Baktfold's own files are in ``raw/``.
STANDALONE_RECORD = "baktfold.json"
STANDALONE_TABLE = "baktfold.tsv"
STANDALONE_COLUMNS: tuple[str, ...] = ("query", "locus_tags", "bgc_ids", "length", *(f"hits_{database}" for database in BAKTFOLD_DATABASES))


def hits_table_name(database: str) -> str:
    return f"baktfold_hits_{database}.tsv"


def _cell(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return "" if value is None else str(value).replace("\t", " ").replace("\n", " ")


def run_baktfold_command(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    limit: TimeLimit,
    *,
    threads: int | None = None,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """``funsuite baktfold``: run Baktfold on ``proteins`` and write :data:`STANDALONE_TABLE`, the four sorted hit tables, :data:`STANDALONE_RECORD` and Baktfold's own files
    (``raw/``) in ``out_dir``. **No label is transferred**: the tables hold the hits as Foldseek reports them (target, bit score, identity, E-value, coordinates and lengths) and
    nothing reads what a target is. ``identities`` maps a query (a sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    from .defaults import resolve_cpus

    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    run = run_baktfold(list(proteins), raw, limit, threads=threads, root=root)
    lengths = {name: len(sequence) for name, sequence in proteins}
    counts: dict[str, dict[str, int]] = {}
    tables: dict[str, dict[str, Any]] = {}
    for database in BAKTFOLD_DATABASES:
        rows = run.hits[database]
        per_query: dict[str, int] = {}
        for row in rows:
            per_query[row[0]] = per_query.get(row[0], 0) + 1
        counts[database] = per_query
        (out_dir / hits_table_name(database)).write_text(
            "\t".join(HIT_COLUMNS) + "\n" + "".join("\t".join(row) + "\n" for row in rows), encoding="utf-8"
        )
        tables[database] = {
            "file": hits_table_name(database),
            "baktfold_file": f"raw/compare/{HIT_FILES[database]}",
            "rows": len(rows),
            "queries_with_hit": len(per_query),
        }
    lines = ["\t".join(STANDALONE_COLUMNS)]
    for name, _ in proteins:
        tags, bgcs = (identities or {}).get(name, ((), ()))
        values: dict[str, Any] = {"query": name, "locus_tags": list(tags), "bgc_ids": list(bgcs), "length": lengths[name]}
        values.update({f"hits_{database}": counts[database].get(name, 0) for database in BAKTFOLD_DATABASES})
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = read_manifest(root or baktfold_root()) or {}
    record = {
        "tool": BAKTFOLD_TOOL,
        "tool_version": BAKTFOLD_VERSION,
        "method": baktfold_method(),
        "versions": installed_versions(),
        "database": {
            "release": DATABASE_VERSION,
            "zenodo_record": DATABASE_RECORD,
            "doi": DATABASE_DOI,
            "licence": DATABASE_LICENCE,
            "tarball_md5": TARBALL.md5,
            "files_table_sha256": manifest.get("files_table_sha256"),
            "installed_via": manifest.get("installed_via"),
        },
        "prostt5": {"model": PROSTT5_MODEL, "commit": PROSTT5_COMMIT, "device": run.device, "precision": "fp32 (full precision on the CPU)"},
        "options": options(),
        "threads": resolve_cpus(threads),
        "databases": list(BAKTFOLD_DATABASES),
        "hit_columns": list(HIT_COLUMNS),
        "hit_tables": tables,
        "queries": run.queries,
        "residues": run.residues,
        "queries_with_a_hit": len({row[0] for rows in run.hits.values() for row in rows}),
        "commands": run.commands,
        "wall_time_s": run.seconds,
        "network": "none: HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1, the ProstT5 files are read from the asset root",
        "label_transfer": "none: the tables hold Foldseek's hits; no target is read, named or classified here",
        "level_hint": None,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
