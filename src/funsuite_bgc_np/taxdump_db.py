"""The pinned NCBI taxdump ``funsuite setup --tools taxdump`` installs (T458; the reader is :mod:`funsuite_bgc_np.taxonomy`).

One dated monthly archive of NCBI's taxdump archive (https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive/, whose
``taxdmp_<YYYY-MM-DD>.zip`` files hold the classic dump: ``nodes.dmp``, ``names.dmp``, ``merged.dmp``, ``delnodes.dmp``, ``division.dmp``,
``gencode.dmp``, ``citations.dmp``, ``images.dmp``, ``gc.prt`` and ``readme.txt``; the ``new_taxdump_<date>.zip`` files beside them
hold the "new" dump with ranked lineages, twice the size, and nothing this reader needs that ``nodes.dmp`` does not give) is
pinned by size and sha256 and downloaded only by ``funsuite setup --tools taxdump`` (:func:`bootstrap_taxdump`) into the asset root
``FUNSUITE_TAXDUMP_DIR`` (default ``third_party/taxdump``). NCBI publishes an md5 only for the rolling ``taxdump.tar.gz`` /
``taxdmp.zip`` in ``/pub/taxonomy/`` (their ``.md5`` files), which change every day and cannot pin a snapshot; the archive has no
checksum file (``taxdmp_2026-10-01.zip.md5`` answers 404), so the pin is the size and the sha256 measured when the pin was set
(the md5 of the same file is recorded in ``ARCHIVE_MD5`` for the record only).

Only ``nodes.dmp``, ``names.dmp``, ``merged.dmp`` and ``delnodes.dmp`` are read, streamed out of the archive (nothing is extracted to disk and
no member is ever written under its archive path), and what is installed is **not** those 560 MB of text but the compact index
:func:`funsuite_bgc_np.taxonomy.build_index` makes of them (``taxonomy.sqlite``, about 300 MB; the reasons are in that module), with
``manifest.json`` written last: the pin, the size, sha256 and line count of every member read, the counts of the index, the
name classes indexed and left out, the index's own size and sha256. The archive is deleted when the build ends. A run only
verifies (:func:`check_taxdump_health`) and reads: nothing is downloaded or built at run time.

**Refreshing the pin** (a newer taxonomy, for a card that needs one; never on its own, because every lineage a report records
names the archive it came from):

1. Pick the newest ``taxdmp_<date>.zip`` in the archive listing and download it with ``curl -fLO``.
2. ``shasum -a 256 <file>`` and ``stat -f %z <file>`` (``stat -c %s`` on Linux) give the size and the sha256; ``md5 -q <file>`` the md5; ``unzip -l <file>`` must list
   ``nodes.dmp``, ``names.dmp``, ``merged.dmp`` and ``delnodes.dmp``.
3. Change :data:`SNAPSHOT_DATE` and :data:`ARCHIVE` (name, URL, size, sha256) and :data:`ARCHIVE_MD5`.
4. ``funsuite setup --tools taxdump`` rebuilds the index (the pre-flight refuses an installation of another archive, naming
   the command) and the test ``tests/test_taxonomy.py`` keeps the date, the file name and the URL consistent.
5. Rows that cite the older archive (reports on disk) keep citing it: a lineage is only ever as old as the pin that drew it. A
   taxid that was merged or deleted between the two archives is what T437's relation tiers must report, never guess.

NCBI's own statement on the terms of use of its data (https://www.ncbi.nlm.nih.gov/home/about/policies/, section *Molecular Data
Usage*, read 2026-10-28): "NCBI itself places no restrictions on the use or distribution of the data contained therein. Nor do we
accept data when the submitter has requested restrictions on reuse or redistribution. However, some submitters of the original
data (or the country of origin of such data) may claim patent, copyright, or other intellectual property rights in all or a
portion of the data". The taxonomy is NCBI's curation of names and ranks; the files carry no licence header of their own. They
are downloaded for the user at setup and never shipped.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from .refhits_db import PinMismatch, PinnedFile, download, fetch_pinned
from .reporting import PipelineReporter
from .taxonomy import (
    INDEX_FILE,
    INDEX_FORMAT,
    MANIFEST_FILE,
    SETUP_HINT,
    SOURCE_MEMBERS,
    TOOL,
    TaxonomyError,
    build_index,
    read_index_meta,
    sha256_file,
    taxdump_root,
)
from .tool_assets import asset_root_hint

#: The version of the build rules (and of the manifest layout): in the manifest, so a change rebuilds the index.
BUILDER_VERSION = "1"
DATABASE = "NCBI Taxonomy"
#: The day of the pinned archive (its name's date: the dump as NCBI wrote it on that morning).
SNAPSHOT_DATE = "2026-10-01"
_ARCHIVE_DIRECTORY = "https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive"
#: The newest monthly archive when the pin was set (2026-10-28: the listing ends with ``taxdmp_2026-10-01.zip``, 76 MB, last
#: modified 2026-10-01 03:30 GMT; the ``new_taxdump_`` twin is 155 MB). Size and sha256 are those of the download of 2026-10-28.
ARCHIVE = PinnedFile(
    f"taxdmp_{SNAPSHOT_DATE}.zip",
    f"{_ARCHIVE_DIRECTORY}/taxdmp_{SNAPSHOT_DATE}.zip",
    79650311,
    "d744af371c0b9fc7269d80b49546b6ac4c9ddc52a2fd97bcbfd02783edb5c9eb",
)
#: The md5 of that download. NCBI publishes none for an archive file: this is a record, not a pin.
ARCHIVE_MD5 = "4e3ae75fd0bea9743c554a40efe592d8"
LICENCE = (
    "No restriction stated by NCBI: \"NCBI itself places no restrictions on the use or distribution of the data contained "
    "therein\" (NCBI Website and Data Usage Policies, 'Molecular Data Usage', https://www.ncbi.nlm.nih.gov/home/about/policies/, "
    "read 2026-10-28); submitters of the original data may claim rights NCBI cannot assess."
)
CITATION = (
    "Schoch, C.L., Ciufo, S., Domrachev, M., et al. (2020) NCBI Taxonomy: a comprehensive update on curation, resources and "
    "tools. Database (Oxford) 2020:baaa062, doi:10.1093/database/baaa062, PMID 32761142"
)


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def source_record() -> dict[str, Any]:
    """The pin as the manifest and the index record it."""
    return {
        "name": ARCHIVE.name,
        "url": ARCHIVE.url,
        "size": ARCHIVE.size,
        "sha256": ARCHIVE.sha256,
        "md5_observed": ARCHIVE_MD5,
        "snapshot_date": SNAPSHOT_DATE,
    }


def index_meta() -> dict[str, str]:
    """The rows the index's ``meta`` table carries beside its counts: which archive it was built from."""
    return {
        "database": DATABASE,
        "builder_version": BUILDER_VERSION,
        "snapshot_date": SNAPSHOT_DATE,
        "source_name": ARCHIVE.name,
        "source_url": ARCHIVE.url,
        "source_size": str(ARCHIVE.size),
        "source_sha256": ARCHIVE.sha256,
    }


def build_installation(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
) -> dict[str, Any]:
    """Download the pinned archive, build the index from its four members, write the manifest. The files land in ``root`` only
    once the index is complete (a failure leaves ``root`` as it was, bar a removed manifest) and the manifest is the last one
    written. Returns the manifest."""
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        _say(f"{TOOL}: NCBI Taxonomy {SNAPSHOT_DATE}: downloading {ARCHIVE.name} ({ARCHIVE.size // 1_000_000} MB)", reporter)
        archive = fetch_pinned(ARCHIVE, staging, fetch)
        _say(f"{TOOL}: building the lineage and name index from {', '.join(SOURCE_MEMBERS)}", reporter)
        index = staging / INDEX_FILE
        with zipfile.ZipFile(archive) as bundle:
            names = set(bundle.namelist())
            missing = [member for member in SOURCE_MEMBERS if member not in names]
            if missing:
                raise PinMismatch(f"{ARCHIVE.url} does not hold {', '.join(missing)}")

            def open_member(name: str) -> IO[bytes]:
                return bundle.open(name)

            built = build_index(open_member, index, meta=index_meta(), work_dir=staging)
        manifest: dict[str, Any] = {
            "tool": TOOL,
            "builder_version": BUILDER_VERSION,
            "index_format": INDEX_FORMAT,
            "database": DATABASE,
            "snapshot_date": SNAPSHOT_DATE,
            "source": source_record(),
            "licence": LICENCE,
            "citation": CITATION,
            "members_read": built["members"],
            "counts": built["counts"],
            "ranks": built["ranks"],
            "name_classes_indexed": built["name_classes_indexed"],
            "name_classes_not_indexed": built["name_classes_not_indexed"],
            "index": {"file": INDEX_FILE, "size": index.stat().st_size, "sha256": sha256_file(index)},
            "build_seconds": round(time.monotonic() - started, 1),
        }
        manifest_part = staging / f"{MANIFEST_FILE}.part"
        manifest_part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        # The archive is deleted with the staging directory when this block ends. An installation of another archive is not left
        # half replaced: no manifest means not installed, and the manifest is the last file written.
        (root / MANIFEST_FILE).unlink(missing_ok=True)
        os.replace(index, root / INDEX_FILE)
        os.replace(manifest_part, root / MANIFEST_FILE)
    return manifest


def manifest_problems(manifest: dict[str, Any], root: Path) -> list[str]:
    """What makes an installation not the one these pins build (empty: it is). Sizes only: the index's sha256 is compared by
    :func:`bootstrap_taxdump`, which keeps an installation only after it."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION or manifest.get("index_format") != INDEX_FORMAT:
        errors.append(
            f"{root} was built by builder version {manifest.get('builder_version')} (index format {manifest.get('index_format')}), "
            f"this package's is {BUILDER_VERSION} ({INDEX_FORMAT})"
        )
    source = manifest.get("source") or {}
    if any(source.get(key) != value for key, value in (("name", ARCHIVE.name), ("url", ARCHIVE.url), ("size", ARCHIVE.size), ("sha256", ARCHIVE.sha256))):
        errors.append(f"the taxonomy in {root} is built from {source.get('name')}, not the pinned {ARCHIVE.name}")
    index = manifest.get("index") or {}
    path = root / INDEX_FILE
    if not path.is_file():
        errors.append(f"{path} is missing")
    elif index.get("size") != path.stat().st_size:
        errors.append(f"{path} is not the file its manifest records")
    return errors


def check_taxdump_health() -> dict[str, Any]:
    """The pre-flight of the taxonomy: a manifest written by this builder from the pinned archive, an index file of the size it
    records, whose own ``meta`` table names that archive and holds the counts the manifest records. Nothing runs and nothing is
    downloaded. BGC Annotate's ``reference_homology`` requires it since T437 (``required_tools_for_step`` lists it for that annotator)."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = taxdump_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The NCBI taxonomy is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    problems = manifest_problems(manifest, root)
    status["assets"]["index"] = (root / INDEX_FILE).is_file()
    if not problems:
        try:
            meta = read_index_meta(root / INDEX_FILE)
        except TaxonomyError as exc:
            problems.append(str(exc))
        else:
            counts = manifest.get("counts") or {}
            if meta.get("source_sha256") != ARCHIVE.sha256 or meta.get("builder_version") != BUILDER_VERSION:
                problems.append(f"the index {root / INDEX_FILE} was not built from the pinned archive by this builder")
            elif any(meta.get(key) != str(counts.get(key)) for key in ("nodes", "names", "merged", "deleted")):
                problems.append(f"the index {root / INDEX_FILE} does not hold the counts its manifest records")
    if problems:
        status["ready"] = False
        status["errors"].append("; ".join(problems) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    status["snapshot_date"] = manifest.get("snapshot_date")
    status["nodes"] = (manifest.get("counts") or {}).get("nodes")
    return status


def bootstrap_taxdump(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools taxdump``: download the pinned archive, build the index, write the manifest. An installation that
    is complete for these pins (its index file has the sha256 its manifest records) is kept."""
    root = taxdump_root()
    health = check_taxdump_health()
    if health.get("ready"):
        manifest = json.loads((root / MANIFEST_FILE).read_text(encoding="utf-8"))
        if sha256_file(root / INDEX_FILE) == (manifest.get("index") or {}).get("sha256"):
            _say(f"{TOOL}: present in {root} (NCBI Taxonomy {health.get('snapshot_date')}, {health.get('nodes')} taxa)", reporter)
            return root
        _say(f"{TOOL}: the index in {root} is not the file its manifest records: building it again", reporter)
    _say(f"{TOOL}: installing the NCBI Taxonomy {SNAPSHOT_DATE} in {root} (a {ARCHIVE.size // 1_000_000} MB download)", reporter)
    manifest = build_installation(root, reporter)
    counts = manifest["counts"]
    _say(
        f"{TOOL}: {counts['nodes']} taxa, {counts['names']} names, {counts['merged']} merged and {counts['deleted']} deleted taxids "
        f"in {root} ({manifest['index']['size'] // 1_000_000} MB, {manifest['build_seconds']} s)",
        reporter,
    )
    return root


__all__ = [
    "ARCHIVE",
    "ARCHIVE_MD5",
    "BUILDER_VERSION",
    "CITATION",
    "LICENCE",
    "SNAPSHOT_DATE",
    "bootstrap_taxdump",
    "build_installation",
    "check_taxdump_health",
    "index_meta",
    "manifest_problems",
    "source_record",
]
