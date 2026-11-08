"""The pinned Pfam-A release ``funsuite setup --tools pfam`` installs for Gene Prediction's domain scan (T567; the reader is
:mod:`funsuite_bgc_np.gene_prediction.pfam_scan`).

One file, ``Pfam-A.hmm`` (the HMMER3 profile HMMs of every family), of Pfam release **38.2** (30,134 families, dated 2026-01-22) is
installed into the asset root ``FUNSUITE_PFAM_DIR`` (default ``third_party/pfam``), pinned by size and sha256, with ``manifest.json``
last. A run only verifies (:func:`check_pfam_health`) and reads; nothing is downloaded at run time.

**InterProScan's copy is reused when it is the same file.** InterProScan 6.0.3.0's Pfam member data is the very same release, byte for
byte: ``<interproscan>/data/pfam/38.2/pfam_a.hmm`` has the pinned size and sha256 (checked 2026-10-30 against the official
``Pfam-A.hmm.gz`` of ``ftp.ebi.ac.uk``: its decompressed sha256 is the same). When that file is installed and equals the pin,
setup links ``Pfam-A.hmm`` to it (no second 2.2 GB copy; the manifest says ``source: interproscan``); otherwise setup downloads the
pinned ``Pfam-A.hmm.gz`` (418 MB, the gzip's own size and sha256 pinned), decompresses it and checks the pin again (``source:
download``). **antiSMASH's pressed Pfam-A (release 35.0) is never used for this step** (the card's rule: it predates the families the
Starships carry); BiG-SCAPE's ``FUNSUITE_PFAM_PATH`` is another thing.

**Licence** (read 2026-10-30, ``relnotes.txt`` of the release, section 12): Pfam is "free; you can redistribute it and/or modify it as
you wish, under the terms of the CC0 1.0 license". Nothing is shipped: ``funsuite setup`` links or downloads it.

**Refreshing the pin** (a newer Pfam release; never on its own: every domain locus a report records names the release, and the
committed lists of ``resources/gene_prediction/pfam_*.tsv`` name families of this one):

1. Download ``Pfam-A.hmm.gz`` of the release from ``https://ftp.ebi.ac.uk/pub/databases/Pfam/releases/Pfam<release>/`` and check it against
   that directory's ``md5_checksums``.
2. ``shasum -a 256`` the gzip, and the decompressed ``Pfam-A.hmm`` (``gunzip -c ... | shasum -a 256``), with their sizes
   (``stat -f %z`` on macOS, ``stat -c %s`` on Linux) and the number of ``NAME`` lines.
3. Change :data:`RELEASE`, :data:`HMM_SIZE`, :data:`HMM_SHA256`, :data:`FAMILIES` and :data:`DOWNLOAD`; rebuild the two lists with
   ``resources/gene_prediction/build_pfam_lists.py`` and read the families it adds or drops; bump the Gene Prediction policy version.
4. ``funsuite setup --tools pfam`` installs it (the pre-flight refuses an installation of another release, naming that command).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .refhits_db import PinMismatch, PinnedFile, download
from .reporting import PipelineReporter
from .tool_assets import asset_root_hint, tool_asset_root

TOOL = "pfam"
MANIFEST_FILE = "manifest.json"
HMM_FILE = "Pfam-A.hmm"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
#: The version of the build rules (and of the manifest layout): in the manifest, so a change reinstalls.
BUILDER_VERSION = "1"
DATABASE = "Pfam-A"
RELEASE = "38.2"
#: ``Pfam-A.hmm``: the size, sha256 and the number of families measured 2026-10-30 on InterProScan 6.0.3.0's ``pfam_a.hmm`` and on the decompressed official gzip (the same file).
HMM_SIZE = 2246909846
HMM_SHA256 = "4b0da6399b97d2b23329de82190b2e5705bde1dea4cb2d028a52712d5966739e"
FAMILIES = 30134
#: The official download (size and sha256 of the gzip measured 2026-10-30; its md5, 7ab3c4e215d0daaea3004e37c4e24f8a, is the one in the release's ``md5_checksums``).
DOWNLOAD = PinnedFile(
    "Pfam-A.hmm.gz",
    f"https://ftp.ebi.ac.uk/pub/databases/Pfam/releases/Pfam{RELEASE}/Pfam-A.hmm.gz",
    418160514,
    "2d82087b6c5c60d762cc767f98e8260b273134c215ab7efccf7440614a4e5dab",
)
#: Where InterProScan 6.0.3.0 keeps its Pfam member data, relative to its install directory.
INTERPROSCAN_HMM = Path("data") / "pfam" / RELEASE / "pfam_a.hmm"
LICENCE = (
    "CC0 1.0: 'This database is free; you can redistribute it and/or modify it as you wish, under the terms of the CC0 1.0 license, a "
    "no copyright license' (relnotes.txt of Pfam 38.2, section 12, read 2026-10-30)."
)
CITATION = (
    "Paysan-Lafosse T et al. The Pfam protein families database: embracing AI/ML. Nucleic Acids Res 53(D1):D523-D534 (2025), doi:10.1093/nar/gkae997 "
    "(Pfam release " + RELEASE + ")."
)
#: What the first line of a HMMER3 profile file says.
HMM_MAGIC = b"HMMER3/f"


def pfam_root() -> Path:
    """The asset root (``FUNSUITE_PFAM_DIR``, else ``third_party/pfam``)."""
    return tool_asset_root(TOOL)


def hmm_path() -> Path:
    return pfam_root() / HMM_FILE


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()


def pin_record() -> dict[str, Any]:
    """The pin as the manifest records it."""
    return {"name": HMM_FILE, "size": HMM_SIZE, "sha256": HMM_SHA256, "families": FAMILIES, "download": {"name": DOWNLOAD.name, "url": DOWNLOAD.url, "size": DOWNLOAD.size, "sha256": DOWNLOAD.sha256}}


def interproscan_hmm() -> Path | None:
    """InterProScan's Pfam file when an installation holds one at the pinned size (its sha256 is checked by the caller), else ``None``. The install directory is the one
    ``FUNSUITE_INTERPROSCAN_DIR`` names (default ``third_party/interproscan-6.0.3.0``), read through InterProScan's own helper."""
    from .interproscan import interproscan_dir

    candidate = interproscan_dir() / INTERPROSCAN_HMM
    try:
        return candidate if candidate.is_file() and candidate.stat().st_size == HMM_SIZE else None
    except OSError:
        return None


def installation_problems(root: Path, *, deep: bool = False) -> list[str]:
    """What makes ``root`` not hold the pinned release (empty: it does): the file there (a link is followed) at the pinned size and with the HMMER3 header, and, with ``deep``, its sha256."""
    path = root / HMM_FILE
    if not path.is_file():
        return [f"{path} is missing" + (" (a link to a file that is gone)" if path.is_symlink() else "")]
    size = path.stat().st_size
    if size != HMM_SIZE:
        return [f"{path} is {size} bytes, the pinned Pfam {RELEASE} has {HMM_SIZE}"]
    with path.open("rb") as handle:
        if handle.read(len(HMM_MAGIC)) != HMM_MAGIC:
            return [f"{path} does not start with a HMMER3 profile header"]
    if deep and sha256_file(path) != HMM_SHA256:
        return [f"{path} is not the pinned Pfam {RELEASE} release (sha256 differs)"]
    return []


def _gunzip(source: Path, target: Path) -> None:
    with gzip.open(source, "rb") as src, target.open("wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 22)


def build_installation(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
    *,
    interproscan_file: Path | None = None,
) -> dict[str, Any]:
    """Install the pinned ``Pfam-A.hmm`` in ``root``: a link to InterProScan's copy when it has the pinned sha256 (``interproscan_file``: the caller's lookup; ``None``: look for it),
    else the decompressed official gzip, downloaded and checked against both pins. The manifest is written last and an installation of another release is never left half replaced."""
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    ips = interproscan_file if interproscan_file is not None else interproscan_hmm()
    source: str
    source_path: str | None = None
    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        staged: Path | None = None
        if ips is not None and sha256_file(ips) == HMM_SHA256:
            source, source_path = "interproscan", str(ips.resolve())
            _say(f"{TOOL}: InterProScan's Pfam {RELEASE} ({ips}) is the pinned file (sha256 checked): linking it, no download", reporter)
        else:
            source = "download"
            _say(f"{TOOL}: downloading Pfam {RELEASE} {DOWNLOAD.name} ({DOWNLOAD.size // 1_000_000} MB; InterProScan holds no copy of the pinned file)", reporter)
            gz = staging / DOWNLOAD.name
            size, digest = fetch(DOWNLOAD.url, gz)
            if size != DOWNLOAD.size or digest != DOWNLOAD.sha256:
                gz.unlink(missing_ok=True)
                raise PinMismatch(
                    f"{DOWNLOAD.url}: size {size} sha256 {digest}, pinned {DOWNLOAD.size} {DOWNLOAD.sha256}. A release directory of the Pfam FTP is not changed after "
                    "its publication, so this is a corrupted transfer or a changed URL; refresh the pin only as funsuite_bgc_np/pfam_db.py describes."
                )
            staged = staging / HMM_FILE
            _gunzip(gz, staged)
            gz.unlink(missing_ok=True)
            if staged.stat().st_size != HMM_SIZE or sha256_file(staged) != HMM_SHA256:
                raise PinMismatch(f"the decompressed {DOWNLOAD.name} is not the pinned Pfam {RELEASE} Pfam-A.hmm (size {staged.stat().st_size}, pinned {HMM_SIZE})")
        manifest: dict[str, Any] = {
            "tool": TOOL,
            "builder_version": BUILDER_VERSION,
            "database": DATABASE,
            "release": RELEASE,
            "file": pin_record(),
            "source": source,
            "source_path": source_path,
            "licence": LICENCE,
            "citation": CITATION,
            "build_seconds": round(time.monotonic() - started, 2),
        }
        manifest_part = staging / f"{MANIFEST_FILE}.part"
        manifest_part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        # No manifest means not installed: it goes first and comes back last
        (root / MANIFEST_FILE).unlink(missing_ok=True)
        target = root / HMM_FILE
        if target.is_symlink() or target.exists():
            target.unlink()
        if source == "interproscan":
            assert source_path is not None
            os.symlink(source_path, target)
        else:
            assert staged is not None
            os.replace(staged, target)
        os.replace(manifest_part, root / MANIFEST_FILE)
    return manifest


def manifest_problems(manifest: dict[str, Any], root: Path) -> list[str]:
    """What makes an installation not the one these pins describe (empty: it is): the builder, the release and the pin in the manifest, and the file in place."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        errors.append(f"{root} was installed by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    if manifest.get("release") != RELEASE or manifest.get("file") != pin_record():
        errors.append(f"the Pfam release in {root} is {manifest.get('release')}, not the pinned {RELEASE}")
    errors.extend(installation_problems(root))
    return errors


def check_pfam_health() -> dict[str, Any]:
    """The pre-flight of the Pfam database: a manifest written by this builder for the pinned release and ``Pfam-A.hmm`` there at its pinned size with the HMMER3 header (a few
    milliseconds; the sha256 was checked when setup installed it). Nothing runs and nothing is downloaded."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = pfam_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"Pfam {RELEASE} is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    problems = manifest_problems(manifest, root)
    status["assets"][HMM_FILE] = (root / HMM_FILE).is_file()
    if problems:
        status["ready"] = False
        status["errors"].append("; ".join(problems) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    status["release"] = manifest.get("release")
    status["source"] = manifest.get("source")
    status["families"] = (manifest.get("file") or {}).get("families")
    return status


def bootstrap_pfam(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools pfam``: link InterProScan's copy or download the pinned file, and write the manifest. An installation that is complete for this pin is kept."""
    root = pfam_root()
    health = check_pfam_health()
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} (Pfam {health.get('release')}, {health.get('families')} families, from {health.get('source')})", reporter)
        return root
    _say(f"{TOOL}: installing Pfam {RELEASE} in {root}", reporter)
    manifest = build_installation(root, reporter)
    _say(f"{TOOL}: Pfam {manifest['release']} ({manifest['file']['families']} families) in {root} (source: {manifest['source']})", reporter)
    return root


__all__ = [
    "BUILDER_VERSION",
    "CITATION",
    "DATABASE",
    "DOWNLOAD",
    "FAMILIES",
    "HMM_FILE",
    "HMM_SHA256",
    "HMM_SIZE",
    "LICENCE",
    "RELEASE",
    "TOOL",
    "bootstrap_pfam",
    "build_installation",
    "check_pfam_health",
    "hmm_path",
    "installation_problems",
    "manifest_problems",
    "pfam_root",
]
