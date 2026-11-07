"""Opened results folders (T759): results that are already on this machine, outside the server's own results directory.

The Home page's "Open a results folder" gives the server a path. The server reads it (so every view works as for its own results),
finds the samples inside it, checks that the current version can load each one and lists them with the folder they came from.
The folders are remembered in ``<upload dir>/.results_folders.json`` until they are removed.

**Addressing.** A sample of an opened folder is named ``<folder id>/<name>`` wherever a sample is named in a request (the ``sample``
query parameter of ``GET /api/results``, the annotation rows, the exports, the final output and the ZIP), because a plain sample name
never holds a ``/`` (:func:`~funsuite_bgc_np.server.pipeline_runner.plain_name`): the key is unambiguous, and two folders may hold
samples of the same name. :func:`parse_sample_key` is the one place the key is read; the name part is still a ``plain_name``.

**What is read.** Only inside a sample's tree. The scan follows no link (a link to a directory is not a sample and is not entered), a
sample directory is never entered, and every file the endpoints read goes through the same allow-lists and ``tree_file`` checks as
the server's own results. The server is unauthenticated, so all of it works only when it listens on a loopback address
(``app.is_loopback_host``): the handler refuses the endpoints and every ``<folder id>/<name>`` key otherwise.

**Old versions.** A sample that cannot be loaded is listed with the reason and is never loaded: a tree that predates the five-step
layout (``step_reports.pre_five_step_problem``), a tree with no BGC Mining report, or a report the current version cannot read
(``load_merged_dataset`` is run on it at scan time, which is cheap: about 10 ms for a Starship, 0.2 s for a whole genome). A folder
with no loadable sample is not added.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..results_layout import FOLDERS, LEGACY_FOLDERS, MANIFEST_NAME, ResultsLayout
from ..step_reports import (
    BGC_ANNOTATE_REPORT,
    BGC_MINING_REPORT,
    BIOACTIVITY_PROPERTIES_REPORT,
    CHEMICAL_CLASSIFICATION_REPORT,
    CHEMICAL_STRUCTURE_REPORT,
    GENE_PREDICTION_REPORT,
    MERGED_DATASET_REPORT,
    PRE_FIVE_STEP_REPORTS,
    pre_five_step_problem,
)
from .pipeline_runner import load_merged_dataset, plain_name

logger = logging.getLogger(__name__)

#: The remembered folders, in the server's upload directory. A hidden name: a sample name is a ``plain_name`` (no leading ``.``), so no
#: staged sample can be this file.
FOLDERS_FILE = ".results_folders.json"
#: The version of the file's own small schema; a file of another version is not read (and the next save replaces it).
FOLDERS_FILE_VERSION = 1

#: The folder id: the first characters of the sha256 of the folder's real path, so the same folder is always the same id.
FOLDER_ID_CHARS = 12
MAX_PATH_CHARS = 4096
#: How many folders may be open at once.
MAX_OPENED_FOLDERS = 50
#: How many directory levels below the folder are looked in (the Starbase batch folder holds its samples two levels down: ``results/<sample>``).
MAX_SCAN_DEPTH = 3
#: Caps on a scan, said in the folder's note when one is hit: the directories listed, the samples kept, the seconds spent.
MAX_SCAN_DIRECTORIES = 20_000
MAX_SCAN_SAMPLES = 2_000
SCAN_TIME_LIMIT_S = 60.0
#: A reason is cut to this many characters in a listing.
MAX_REASON_CHARS = 300

#: Why a sample is not loaded (``FolderSample.kind``).
KIND_OLDER_VERSION = "older_version"
KIND_NO_REPORT = "no_report"
KIND_UNREADABLE = "unreadable_report"
KIND_BAD_NAME = "bad_name"
KIND_DUPLICATE_NAME = "duplicate_name"

LOOPBACK_ONLY_MESSAGE = (
    "Opening a results folder is available only when this server listens on this machine (a loopback address, the default 127.0.0.1): "
    "the server has no authentication, so a path sent to a server that other machines reach would be read on its disk."
)

#: The step reports whose presence tells a directory is a sample's results tree, in either layout (never a guess from a name).
_REPORTS = (
    GENE_PREDICTION_REPORT,
    BGC_MINING_REPORT,
    BGC_ANNOTATE_REPORT,
    CHEMICAL_STRUCTURE_REPORT,
    CHEMICAL_CLASSIFICATION_REPORT,
    BIOACTIVITY_PROPERTIES_REPORT,
    MERGED_DATASET_REPORT,
)
#: The names a sample tree can hold at its top: a directory without one is not looked at any further (one ``scandir`` serves the test and the descent).
_TREE_MARKERS = frozenset(
    {MANIFEST_NAME, "fungi_bgc_consolidated.json", *FOLDERS.values(), *LEGACY_FOLDERS.values(), *(old.parts[0] for old, _ in PRE_FIVE_STEP_REPORTS.values())}
)


class FolderRefused(Exception):
    """A request about a folder that cannot be served: ``status`` is the HTTP status and the message says why."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class SampleKey:
    """The ``sample`` of a request: ``folder`` is the id of an opened folder (``None``: the server's own results directory)."""

    raw: str
    folder: str | None
    name: str


def parse_sample_key(raw: Any) -> SampleKey | None:
    """``<name>`` or ``<folder id>/<name>`` as a :class:`SampleKey`; ``None`` for anything else.

    The name is a ``plain_name`` in both forms; the folder id is exactly :data:`FOLDER_ID_CHARS` lower-case hexadecimal digits.
    """
    if not isinstance(raw, str):
        return None
    if "/" not in raw:
        name = plain_name(raw)
        return SampleKey(raw, None, name) if name is not None else None
    folder, _, name_part = raw.partition("/")
    name = plain_name(name_part)
    if name is None or len(folder) != FOLDER_ID_CHARS or any(ch not in "0123456789abcdef" for ch in folder):
        return None
    return SampleKey(raw, folder, name)


def folder_id_of(real_path: Path) -> str:
    return hashlib.sha256(os.fsencode(str(real_path))).hexdigest()[:FOLDER_ID_CHARS]


@dataclass(frozen=True)
class FolderSample:
    """One sample tree found in a folder. ``problem`` is why it is not loaded (``None``: it loads) and ``kind`` the class of that reason."""

    name: str
    path: Path
    relative: str
    organism: str = ""
    strain: str = ""
    problem: str | None = None
    kind: str | None = None

    @property
    def loadable(self) -> bool:
        return self.problem is None


@dataclass
class FolderScan:
    samples: list[FolderSample] = field(default_factory=list)
    #: A cap that was hit, in words (``None``: the scan looked at everything it meant to).
    note: str | None = None
    scanned_at: str = ""
    directories: int = 0

    @property
    def loadable_count(self) -> int:
        return sum(1 for sample in self.samples if sample.loadable)


@dataclass
class FolderEntry:
    id: str
    path: Path
    added: str
    scan: FolderScan | None = None


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _cut(text: str, limit: int = MAX_REASON_CHARS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ----- finding the samples ------------------------------------------------------------------------------------------------------------------


def is_sample_tree(directory: Path, names: set[str] | None = None) -> bool:
    """Whether ``directory`` is a sample's results tree: it holds a step report in either layout (never told by its name).

    ``names`` are the names the directory holds (one ``scandir``): a directory with none of the names a tree holds is not asked any further.
    """
    if names is not None and names.isdisjoint(_TREE_MARKERS):
        return False
    layout = ResultsLayout(directory)
    if any(layout.locate(report).is_file() for report in _REPORTS):
        return True
    if (directory / "fungi_bgc_consolidated.json").is_file():
        return True
    return any((directory / old).is_file() for old, _ in PRE_FIVE_STEP_REPORTS.values())


def recorded_version(sample_dir: Path) -> str | None:
    """The FunSuite-BGC-NP version a tree records (``results_manifest.json``, T645), when it does."""
    try:
        manifest = json.loads((sample_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    version = manifest.get("funsuite_version") if isinstance(manifest, dict) else None
    return version if isinstance(version, str) and version and version != "not_available" else None


def _written_by(sample_dir: Path) -> str:
    version = recorded_version(sample_dir)
    return f"FunSuite-BGC-NP {version}" if version else "an older FunSuite-BGC-NP"


def organism_and_strain(data: Any) -> tuple[str, str]:
    """The organism and strain a dataset names, the way the server's own sample list reads them."""
    if not isinstance(data, dict):
        return "", ""
    metadata = data.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    organism = data.get("organism") or data.get("species") or metadata.get("organism") or metadata.get("species") or ""
    strain = data.get("strain") or metadata.get("strain") or ""
    return str(organism), str(strain)


def check_sample(sample_dir: Path) -> tuple[str, str, str | None, str | None]:
    """``(organism, strain, problem, kind)``: ``problem`` is ``None`` when the current version loads the sample, else the reason it does not.

    The same loader ``GET /api/results`` runs (``load_merged_dataset``), so a sample listed as loadable is one the page can open. It
    writes nothing.
    """
    older = pre_five_step_problem(sample_dir, detail=False)
    if older:
        return "", "", f"Written by {_written_by(sample_dir)}: {older[0].lower()}{older[1:]}", KIND_OLDER_VERSION
    report = ResultsLayout(sample_dir).locate(BGC_MINING_REPORT)
    if not report.is_file():
        report = sample_dir / "fungi_bgc_consolidated.json"
    if not report.is_file():
        return "", "", "It holds no BGC Mining report, which the web needs to show a sample; run BGC Mining on it.", KIND_NO_REPORT
    try:
        enrichment = load_merged_dataset(report)
    except Exception as err:  # whatever stops the loader, the sample is not loaded and the page says why
        logger.warning("Sample %s is not loaded: %s: %s", sample_dir, type(err).__name__, err)
        return "", "", _unreadable(sample_dir, str(err) or type(err).__name__), KIND_UNREADABLE
    if enrichment.failures:
        return "", "", _unreadable(sample_dir, "; ".join(enrichment.failures)), KIND_UNREADABLE
    organism, strain = organism_and_strain(enrichment.data)
    return organism, strain, None, None


def _unreadable(sample_dir: Path, reason: str) -> str:
    reason = reason.replace(str(sample_dir) + os.sep, "").split(" For further information visit")[0]  # pydantic's link says nothing about the sample
    return f"This version of FunSuite-BGC-NP cannot read its results (written by {_written_by(sample_dir)}, or damaged): {_cut(reason)}"


def scan_folder(root: Path, *, clock: Callable[[], float] = time.monotonic) -> FolderScan:
    """The samples in ``root`` (a real, existing directory): ``root`` itself when it is a sample tree, else the trees below it.

    Breadth first to :data:`MAX_SCAN_DEPTH` levels, a sample tree is never entered, no link is followed and a hidden directory is not
    looked in (a ``plain_name`` has no leading ``.``). The caps are :data:`MAX_SCAN_DIRECTORIES`, :data:`MAX_SCAN_SAMPLES` and
    :data:`SCAN_TIME_LIMIT_S`; the one that was hit is the scan's ``note``, and what was found before it is kept.
    """
    started = clock()
    scan = FolderScan(scanned_at=_now())
    queue: deque[tuple[Path, int]] = deque([(root, 0)])
    taken: set[str] = set()
    while queue:
        directory, depth = queue.popleft()
        if scan.directories >= MAX_SCAN_DIRECTORIES:
            scan.note = f"Stopped after {MAX_SCAN_DIRECTORIES:,} directories; open a narrower folder for the rest."
            break
        if clock() - started > SCAN_TIME_LIMIT_S:
            scan.note = f"Stopped after {SCAN_TIME_LIMIT_S:.0f} s with {len(scan.samples)} sample(s) listed; open a narrower folder for the rest."
            break
        scan.directories += 1
        try:
            with os.scandir(directory) as entries:
                children = sorted((entry for entry in entries), key=lambda entry: entry.name)
        except OSError as err:
            logger.warning("Results folder %s: %s cannot be listed: %s", root, directory, err)
            continue
        names = {entry.name for entry in children}
        if is_sample_tree(directory, names):
            if len(scan.samples) >= MAX_SCAN_SAMPLES:
                scan.note = f"Stopped after {MAX_SCAN_SAMPLES:,} samples; open a narrower folder for the rest."
                break
            scan.samples.append(_sample_of(directory, root, taken))
            continue
        if depth >= MAX_SCAN_DEPTH:
            continue
        for entry in children:
            try:
                is_directory = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_directory and not entry.name.startswith("."):
                queue.append((Path(entry.path), depth + 1))
    return scan


def _sample_of(directory: Path, root: Path, taken: set[str]) -> FolderSample:
    relative = "." if directory == root else directory.relative_to(root).as_posix()
    name = directory.name
    if plain_name(name) is None:
        return FolderSample(
            name or relative, directory, relative, problem="Its folder name cannot be used as a sample name (it is empty, starts with '.' or holds a control character).", kind=KIND_BAD_NAME
        )
    if name in taken:
        return FolderSample(
            name, directory, relative, problem=f"Another sample of this folder has the same name; open the folder holding this one ({relative}) on its own.", kind=KIND_DUPLICATE_NAME
        )
    taken.add(name)
    organism, strain, problem, kind = check_sample(directory)
    return FolderSample(name, directory, relative, organism, strain, problem, kind)


# ----- the opened folders -------------------------------------------------------------------------------------------------------------------


def _no_sample_message(path: Path, scan: FolderScan) -> str:
    if not scan.samples:
        message = f"No FunSuite results found in {path}: no sample's results tree in it or in the {MAX_SCAN_DEPTH} directory levels below it."
    else:
        first = scan.samples[0]
        count = len(scan.samples)
        found = "1 sample found" if count == 1 else f"{count} samples found"
        others = f" (and {count - 1} more)" if count > 1 else ""
        verdict = "it cannot be loaded" if count == 1 else "none can be loaded"
        message = f"{found} in {path}, {verdict}. {first.name}{others}: {first.problem}"
    return f"{message} {scan.note}" if scan.note else message


class ResultsFolders:
    """The opened folders of one server: the registry behind ``/api/results/folders`` and the ``<folder id>/<name>`` samples.

    One instance per upload directory (:func:`registry_for`). Reading the remembered file is the constructor's; a folder read from it is
    scanned when it is first asked for, never at start (a large Starbase folder would delay the server). All state is behind one lock; a
    scan runs outside it, one at a time.
    """

    def __init__(self, upload_dir: Path) -> None:
        self.file = Path(upload_dir) / FOLDERS_FILE
        self._lock = threading.RLock()
        self._scan_lock = threading.Lock()
        self._entries: dict[str, FolderEntry] = {}
        self._read()

    # -- the remembered file
    def _read(self) -> None:
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as err:
            logger.warning("%s cannot be read, no folder is remembered: %s", self.file, err)
            return
        folders = raw.get("folders") if isinstance(raw, dict) and raw.get("version") == FOLDERS_FILE_VERSION else None
        if not isinstance(folders, list):
            logger.warning("%s is not a list of opened folders of version %s, no folder is remembered", self.file, FOLDERS_FILE_VERSION)
            return
        for item in folders:
            text = item.get("path") if isinstance(item, dict) else None
            if not isinstance(text, str) or not text or not os.path.isabs(text):
                continue
            path = Path(text)
            added = item.get("added") if isinstance(item.get("added"), str) else ""
            self._entries[folder_id_of(path)] = FolderEntry(folder_id_of(path), path, added)

    def _write(self) -> str | None:
        """Save the list atomically; ``None`` or the reason it could not be saved (the folders then stay open for this server only)."""
        payload = {
            "version": FOLDERS_FILE_VERSION,
            "folders": [{"path": str(entry.path), "added": entry.added} for entry in self._entries.values()],
        }
        try:
            handle, temporary = tempfile.mkstemp(prefix=f"{FOLDERS_FILE}.", suffix=".tmp", dir=self.file.parent)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as out:
                    json.dump(payload, out, indent=2)
                    out.write("\n")
                os.replace(temporary, self.file)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                raise
        except OSError as err:
            logger.warning("The opened folders could not be saved to %s: %s", self.file, err)
            return f"The folder is open but could not be remembered: {err.strerror or err}."
        return None

    # -- the state of a folder
    @staticmethod
    def _state(entry: FolderEntry) -> tuple[str, str | None]:
        if not os.path.isdir(entry.path):
            return "missing", f"{entry.path} is not a folder any more; it is not loaded."
        if not os.access(entry.path, os.R_OK | os.X_OK):
            return "unreadable", f"{entry.path} cannot be read by the server; it is not loaded."
        return "ok", None

    def _scanned(self, entry: FolderEntry) -> FolderScan:
        """The folder's scan, made now when it has none (a folder read from the remembered file)."""
        with self._lock:
            if entry.scan is not None:
                return entry.scan
        with self._scan_lock:
            with self._lock:
                if entry.scan is not None:  # another request scanned it while this one waited
                    return entry.scan
            scan = scan_folder(entry.path)
            with self._lock:
                entry.scan = scan
            return scan

    def view(self, entry: FolderEntry) -> dict[str, Any]:
        """The folder as the API serves it: its state, counts, note and samples (a missing or unreadable folder has none)."""
        state, message = self._state(entry)
        scan = self._scanned(entry) if state == "ok" else FolderScan()
        return {
            "id": entry.id,
            "path": str(entry.path),
            "added": entry.added,
            "state": state,
            "message": message,
            "note": scan.note,
            "scanned_at": scan.scanned_at or None,
            "sample_count": len(scan.samples),
            "loadable_count": scan.loadable_count,
            "samples": [sample_view(entry, sample) for sample in scan.samples],
        }

    # -- the operations
    def listing(self) -> list[dict[str, Any]]:
        with self._lock:
            entries = list(self._entries.values())
        return [self.view(entry) for entry in entries]

    def samples(self) -> list[dict[str, Any]]:
        """Every sample of every folder that is there, as ``GET /api/samples`` lists it."""
        return [sample for folder in self.listing() for sample in folder["samples"]]

    def open(self, text: Any, *, own_results: Path | None = None) -> tuple[dict[str, Any], bool, str | None]:
        """Open (or open again, which scans it again) the folder ``text`` names: ``(its view, refreshed, a warning about saving)``.

        Raises :class:`FolderRefused`: the path is not a path (400), not a directory (400, 404), not readable (403), the server's own results
        directory (400), holds no loadable sample (422) or too many folders are open (409). A refused folder is not added.
        """
        path = real_directory(text)
        if own_results is not None and path == own_results.resolve():
            raise FolderRefused(f"{path} is this server's own results directory; its runs are already listed.", 400)
        folder_id = folder_id_of(path)
        with self._lock:
            known = folder_id in self._entries
            if not known and len(self._entries) >= MAX_OPENED_FOLDERS:
                raise FolderRefused(f"{MAX_OPENED_FOLDERS} folders are open; remove one first.", 409)
        with self._scan_lock:
            scan = scan_folder(path)
        if scan.loadable_count == 0:
            raise FolderRefused(_no_sample_message(path, scan), 422)
        with self._lock:
            entry = self._entries.get(folder_id)
            if entry is None:
                entry = self._entries[folder_id] = FolderEntry(folder_id, path, _now())
            entry.scan = scan
            warning = self._write()
        return self.view(entry), known, warning

    def remove(self, folder_id: Any) -> bool:
        """Forget a folder: the entry only, never a file of the folder. ``False`` when no such folder is open."""
        with self._lock:
            if not isinstance(folder_id, str) or folder_id not in self._entries:
                return False
            del self._entries[folder_id]
            self._write()
        return True

    def sample(self, folder_id: str, name: str) -> FolderSample | None:
        """The sample ``name`` of the opened folder ``folder_id`` while its directory is there, else ``None``."""
        with self._lock:
            entry = self._entries.get(folder_id)
        if entry is None or self._state(entry)[0] != "ok":
            return None
        for sample in self._scanned(entry).samples:
            if sample.name == name:
                return sample if sample.path.is_dir() else None
        return None


def sample_view(entry: FolderEntry, sample: FolderSample) -> dict[str, Any]:
    """One sample as ``GET /api/samples`` lists it: ``id`` is the ``<folder id>/<name>`` key every endpoint takes."""
    return {
        "id": f"{entry.id}/{sample.name}",
        "name": sample.name,
        "organism": sample.organism,
        "strain": sample.strain,
        "path": str(sample.path),
        "is_bundled": False,
        "unreadable": False,
        "error": sample.problem,
        "folder": entry.id,
        "folder_path": str(entry.path),
        "relative": sample.relative,
        "loadable": sample.loadable,
        "kind": sample.kind,
    }


def real_directory(text: Any) -> Path:
    """The existing, readable directory ``text`` names: ``~`` expanded, made absolute, links followed. Raises :class:`FolderRefused`."""
    if not isinstance(text, str) or not text.strip():
        raise FolderRefused("Give the path of a results folder on this machine.", 400)
    text = text.strip()
    if len(text) > MAX_PATH_CHARS or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise FolderRefused("That is not a path: it is too long or holds a control character.", 400)
    try:
        path = Path(text).expanduser().resolve(strict=False)
    except (OSError, RuntimeError, ValueError) as err:  # RuntimeError: a link loop (Path.resolve up to 3.12)
        raise FolderRefused(f"That path cannot be resolved: {err}", 400) from err
    if not path.exists():
        raise FolderRefused(f"{path} does not exist on this machine.", 404)
    if not path.is_dir():
        raise FolderRefused(f"{path} is a file, not a folder.", 400)
    if not os.access(path, os.R_OK | os.X_OK):
        raise FolderRefused(f"{path} cannot be read by the server (permission denied).", 403)
    return path


_REGISTRIES: dict[str, ResultsFolders] = {}
_REGISTRIES_LOCK = threading.Lock()


def registry_for(upload_dir: Path) -> ResultsFolders:
    """The registry of ``upload_dir``'s server (made, reading the remembered file, on first use: ``run_server`` asks at start)."""
    key = str(Path(upload_dir).resolve())
    with _REGISTRIES_LOCK:
        registry = _REGISTRIES.get(key)
        if registry is None:
            registry = _REGISTRIES[key] = ResultsFolders(Path(key))
        return registry


def forget_registry(upload_dir: Path) -> None:
    """Drop the in-memory registry of ``upload_dir`` (the file stays): the next ask reads the file again, as a restarted server does."""
    with _REGISTRIES_LOCK:
        _REGISTRIES.pop(str(Path(upload_dir).resolve()), None)
