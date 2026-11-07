"""The pinned ExPASy ENZYME release ``funsuite setup --tools enzyme`` installs (T489; the reader is
:mod:`funsuite_bgc_np.ec_nomenclature`).

ENZYME is the SIB Swiss Institute of Bioinformatics' repository of the IUBMB enzyme nomenclature: the accepted name of every
EC number, and which ECs were transferred to another number or deleted. Two files of https://ftp.expasy.org/databases/enzyme/
are installed byte for byte, each pinned by size and sha256, into the asset root ``FUNSUITE_ENZYME_DIR`` (default
``third_party/enzyme``): ``enzyme.dat`` (the records) and ``enzclass.txt`` (the classes, subclasses and sub-subclasses), and
``manifest.json`` last: the pins, the release read from the header of ``enzyme.dat`` (``Release of 04-Nov-2026``, and the same
date in ``enzclass.txt``), the counts by status, the licence statement the header carries and the citation. A run only
verifies (:func:`check_enzyme_health`) and reads; nothing is downloaded at run time.

**Licence** (read 2026-10-28): ``ftp.expasy.org/databases/enzyme/enzyme.get`` and the ``README`` state "Copyrighted by the SIB
Swiss Institute of Bioinformatics and distributed under the Creative Commons Attribution (CC BY 4.0) License", the header of
``enzyme.dat`` says the same, and so does the Expasy resource page (https://www.expasy.org/resources/enzyme). The data are
downloaded for the user at setup and never shipped; the attribution is in ``NOTICE``. The builder refuses a download whose header
no longer carries that statement.

**The release moves under the pin.** ExPASy overwrites the files in place at each release and keeps no archive of the earlier
ones (the directory lists the current six files), so a pin cannot be fetched for ever: once ENZYME is released again, a fresh
``funsuite setup --tools enzyme`` fails naming the release now served and this procedure, and an installation made before keeps
working (its manifest and sha256 are the pinned ones). Reports on disk name the release that normalised their ECs
(``enzyme_release``).

**History of the pin.** The pin was the release of 02-Sep-2026 (T489, checked again on 2026-11-04 by T495 part 1: ExPASy still served those
bytes). ExPASy published the release of **04-Nov-2026** that afternoon (``Last-Modified: Wed, 04 Nov 2026 15:00:00 GMT`` on both files), and
the user decided on 2026-11-07 (board decision 84, "Move new files") to move the pin to it (T751): ``enzyme.dat`` 9,622,539 bytes and
``enzclass.txt`` 20,805, downloaded from ftp.expasy.org on 2026-11-07 and byte for byte the files of version 2 of the Zenodo record of the
pinned data (``10.5281/zenodo.24010963``, :mod:`~funsuite_bgc_np.pinned_data_record`). The release adds 31 active ECs, deletes EC 2.1.1.55 and
renames three ECs (1.1.1.316, 2.3.1.204, 3.2.1.215); its ``enzclass.txt`` differs from the old one by a stray full stop. When ExPASy fails
or serves a later release, setup reads the same file from the record and checks it against the same pin (card T673), and the manifest's
``downloaded`` says which source served each file. A later release is a new pin *and* a new record version: the old record keeps the bytes
of the old pin. **An installation of the release of 02-Sep-2026 fails its pre-flight** (its manifest names another release): re-running
``funsuite setup --tools enzyme`` replaces the two files and the manifest; no other asset changes, and no cached annotator answer is read
again, because the normalisation is a function of the cached answer and the release.

**Refreshing the pin** (a newer ENZYME; never on its own, because every EC a report records names the release that checked it):

1. Download the two files with ``curl -fLO https://ftp.expasy.org/databases/enzyme/enzyme.dat`` and ``.../enzclass.txt``; the
   header of each must give the same ``Release of <date>`` / ``Release: <date>``.
2. ``shasum -a 256 <file>`` and ``stat -f %z <file>`` (``stat -c %s`` on Linux) give each sha256 and size.
3. Change :data:`RELEASE`, :data:`RELEASE_LABEL` and the two :data:`ENTRIES` / :data:`CLASSES` pins.
4. ``funsuite setup --tools enzyme`` installs them (the pre-flight refuses an installation of another release, naming that
   command) and ``tests/test_ec_nomenclature.py`` keeps the pins and the URL layout consistent.
5. Re-running ``funsuite bgc-annotate`` normalises the ECs again, from the cache, against the new release (no tool runs: the
   normalisation is a function of the cached answer and the release).
6. Add the two files, as they were downloaded, to a new version of the Zenodo record of the pinned data (with the README section and
   ``SHA256SUMS``), and point :data:`~funsuite_bgc_np.pinned_data_record.ENZYME` at that version (its ``record_id`` and the files'
   sha256; TCDB's :data:`~funsuite_bgc_np.pinned_data_record.TCDB` keeps its own version; T673, T751).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .ec_nomenclature import (
    CLASSES_FILE,
    ENTRIES_FILE,
    MANIFEST_FILE,
    SETUP_HINT,
    TOOL,
    EnzymeError,
    Nomenclature,
    enzyme_root,
)
from . import pinned_data_record
from .refhits_db import PinMismatch, PinnedFile, download
from .reporting import PipelineReporter
from .tool_assets import asset_root_hint

#: The version of the build rules (and of the manifest layout): in the manifest, so a change reinstalls.
BUILDER_VERSION = "1"
DATABASE = "ExPASy ENZYME"
#: The release the pins are of (the header of both files): ISO date, and as ENZYME writes it.
RELEASE = "2026-11-04"
RELEASE_LABEL = "04-Nov-2026"
_DIRECTORY = "https://ftp.expasy.org/databases/enzyme"
#: The files as ExPASy served them on 2026-11-07 (``Last-Modified: Wed, 04 Nov 2026 15:00:00 GMT``; T751).
ENTRIES = PinnedFile(
    ENTRIES_FILE,
    f"{_DIRECTORY}/{ENTRIES_FILE}",
    9622539,
    "8864b3b5312248ffbc30dbc8443f925d71a031eec62886648f2415f38ed06942",
)
CLASSES = PinnedFile(
    CLASSES_FILE,
    f"{_DIRECTORY}/{CLASSES_FILE}",
    20805,
    "aab30cca937cb1cd4f546eaf4694580bb457f1558d5ed9c9967e6aaae553ac9c",
)
FILES: tuple[PinnedFile, ...] = (ENTRIES, CLASSES)
#: What the header of ``enzyme.dat`` must still say (the licence the data are distributed under).
LICENCE_STATEMENT = "distributed under the Creative Commons Attribution (CC BY 4.0) License"
LICENCE = (
    "CC BY 4.0: 'Copyrighted by the SIB Swiss Institute of Bioinformatics and distributed under the Creative Commons Attribution "
    "(CC BY 4.0) License' (ftp.expasy.org/databases/enzyme/enzyme.get and README, the header of enzyme.dat and "
    "https://www.expasy.org/resources/enzyme, read 2026-10-28)."
)
CITATION = "Bairoch A. The ENZYME database in 2000. Nucleic Acids Res. 28:304-305 (2000), doi:10.1093/nar/28.1.304"


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def source_record(pin: PinnedFile) -> dict[str, Any]:
    """One pin as the manifest records it."""
    return {"name": pin.name, "url": pin.url, "size": pin.size, "sha256": pin.sha256}


def _served_release(path: Path) -> str:
    """The release a downloaded ``enzyme.dat`` says it is (for the message of a moved pin), or why that cannot be read."""
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            head = handle.read(4096)
    except OSError as exc:
        return f"unreadable ({exc})"
    for line in head.splitlines():
        if "Release of" in line:
            return line.split("Release of", 1)[1].strip()
    return "of no stated release"


def fetch_pinned(
    pin: PinnedFile, directory: Path, fetch: Callable[[str, Path], tuple[int, str]], reporter: PipelineReporter | None = None
) -> tuple[Path, dict[str, Any]]:
    """The pinned file in ``directory``, downloaded and refused when its size or sha256 is not the pinned one. ExPASy first; when
    it fails or serves other bytes, the file of the Zenodo record of the pinned data that has the pinned sha256 (T673), checked
    against the same pin. A mismatch of ``enzyme.dat`` says which release ExPASy serves now (the files are replaced in place at
    each release) and where the refresh procedure is. Returns the file and what was downloaded (its size and sha256, the source
    and URL that served it)."""
    target = directory / pin.name

    def attempt(url: str) -> tuple[int, str]:
        size, digest = fetch(url, target)
        if size != pin.size or digest != pin.sha256:
            served = _served_release(target) if pin is ENTRIES else "not checked"
            target.unlink(missing_ok=True)
            raise PinMismatch(
                f"{url}: size {size} sha256 {digest}, pinned {pin.size} {pin.sha256}. ExPASy replaces ENZYME in place at each "
                f"release: it serves release {served} now, this package pins {RELEASE_LABEL}. Refresh the pin as "
                "funsuite_bgc_np/enzyme_db.py describes."
            )
        return size, digest

    fallback = pinned_data_record.ENZYME.url_for_sha256(pin.sha256)
    downloaded = pinned_data_record.fetch_with_fallback(
        pinned_data_record.ENZYME, pin.name, pin.url, "ftp.expasy.org", fallback, attempt, lambda m: _say(f"{TOOL}: {m}", reporter)
    )
    return target, downloaded


def installation_problems(root: Path) -> list[str]:
    """What makes the files in ``root`` not the pinned release (empty: they are): each file at its pinned size and sha256."""
    problems: list[str] = []
    for pin in FILES:
        path = root / pin.name
        if not path.is_file():
            problems.append(f"{path} is missing")
        elif path.stat().st_size != pin.size:
            problems.append(f"{path} is {path.stat().st_size} bytes, the pinned {RELEASE_LABEL} release has {pin.size}")
        elif sha256_file(path) != pin.sha256:
            problems.append(f"{path} is not the pinned {RELEASE_LABEL} release (sha256 differs)")
    return problems


def build_installation(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
) -> dict[str, Any]:
    """Download the two pinned files, check them and the licence statement, parse them once (a file that does not parse is
    refused), write the manifest. The files land in ``root`` only when all are checked and the manifest is written last (a
    failure leaves ``root`` as it was, bar a removed manifest). Returns the manifest."""
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        downloaded = []
        for pin in FILES:
            _say(f"{TOOL}: ENZYME release {RELEASE_LABEL}: downloading {pin.name} ({max(1, pin.size // 1000)} kB)", reporter)
            downloaded.append(fetch_pinned(pin, staging, fetch, reporter)[1])
        entries_text = (staging / ENTRIES_FILE).read_text(encoding="utf-8")
        if LICENCE_STATEMENT not in entries_text[:4096]:
            raise EnzymeError(f"the header of {ENTRIES_FILE} no longer states the licence ({LICENCE_STATEMENT!r}); read it and decide before installing")
        nomenclature = Nomenclature.from_text(entries_text, (staging / CLASSES_FILE).read_text(encoding="utf-8"))
        if nomenclature.release != RELEASE or nomenclature.release_label != RELEASE_LABEL:
            raise EnzymeError(f"the files state release {nomenclature.release_label}, this package pins {RELEASE_LABEL}")
        manifest: dict[str, Any] = {
            "tool": TOOL,
            "builder_version": BUILDER_VERSION,
            "database": DATABASE,
            "release": RELEASE,
            "release_label": RELEASE_LABEL,
            "files": [source_record(pin) for pin in FILES],
            # T673: which source served each file (ExPASy or the Zenodo record); never inside ``files``, which manifest_problems compares with the pins
            "downloaded": downloaded,
            "licence": LICENCE,
            "citation": CITATION,
            "counts": {**nomenclature.counts(), "entries": len(nomenclature), "classes": nomenclature.class_count},
            "build_seconds": round(time.monotonic() - started, 2),
        }
        manifest_part = staging / f"{MANIFEST_FILE}.part"
        manifest_part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        # No manifest means not installed: it goes first and comes back last, so an installation of another release is never
        # left half replaced and described as complete.
        (root / MANIFEST_FILE).unlink(missing_ok=True)
        for pin in FILES:
            os.replace(staging / pin.name, root / pin.name)
        os.replace(manifest_part, root / MANIFEST_FILE)
    return manifest


def manifest_problems(manifest: dict[str, Any], root: Path) -> list[str]:
    """What makes an installation not the one these pins describe (empty: it is): the builder, the release, the pins in the
    manifest, and the files at their pinned size and sha256."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        errors.append(f"{root} was installed by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    if manifest.get("release") != RELEASE or manifest.get("files") != [source_record(pin) for pin in FILES]:
        errors.append(f"the ENZYME release in {root} is {manifest.get('release_label') or manifest.get('release')}, not the pinned {RELEASE_LABEL}")
    errors.extend(installation_problems(root))
    return errors


def check_enzyme_health() -> dict[str, Any]:
    """The pre-flight of the ENZYME nomenclature: a manifest written by this builder for the pinned release and both files
    there at their pinned size and sha256 (about 25 ms). Nothing runs and nothing is downloaded."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = enzyme_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The ENZYME nomenclature is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    problems = manifest_problems(manifest, root)
    for pin in FILES:
        status["assets"][pin.name] = (root / pin.name).is_file()
    if problems:
        status["ready"] = False
        status["errors"].append("; ".join(problems) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    status["release"] = manifest.get("release")
    status["entries"] = (manifest.get("counts") or {}).get("entries")
    return status


def bootstrap_enzyme(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools enzyme``: download the two pinned files and write the manifest. An installation that is
    complete for these pins is kept."""
    root = enzyme_root()
    health = check_enzyme_health()
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} (ENZYME release {health.get('release')}, {health.get('entries')} entries)", reporter)
        return root
    _say(f"{TOOL}: installing the ENZYME nomenclature {RELEASE_LABEL} in {root} (a {sum(p.size for p in FILES) // 1_000_000} MB download)", reporter)
    manifest = build_installation(root, reporter)
    counts = manifest["counts"]
    _say(
        f"{TOOL}: {counts['entries']} entries ({counts['active']} active, {counts['preliminary']} preliminary, {counts['transferred']} "
        f"transferred, {counts['deleted']} deleted) and {counts['classes']} classes in {root}",
        reporter,
    )
    return root


__all__ = [
    "BUILDER_VERSION",
    "CITATION",
    "CLASSES",
    "DATABASE",
    "ENTRIES",
    "FILES",
    "LICENCE",
    "LICENCE_STATEMENT",
    "RELEASE",
    "RELEASE_LABEL",
    "bootstrap_enzyme",
    "build_installation",
    "check_enzyme_health",
    "fetch_pinned",
    "installation_problems",
    "manifest_problems",
    "source_record",
]
