"""Installation helpers that the Gene Prediction predictors share: pinned downloads, sha256 and size checks, the install manifest (T548).

``funsuite setup`` is the only place a predictor's weights are downloaded (``AGENTS.md``, Mandatory Rule). Every file is pinned by
size and sha256 in the predictor's module; this module fetches one file through a ``.part`` file and refuses any size or hash but
the pinned ones, and answers the pure questions the pre-flight asks (is the file there, is it the right size, is it the right
bytes). Nothing here is called at run time except :func:`sha256_of` and :func:`size_ok`, which read and download nothing.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

#: The chunk size of a file read and of a download.
CHUNK_BYTES = 8 * 1024 * 1024
#: The network timeout of one request of a download, in seconds.
REQUEST_TIMEOUT_S = 60


def sha256_of(path: Path, chunk_size: int = CHUNK_BYTES) -> str:
    """The sha256 of a file's bytes, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def size_ok(path: Path, expected: int) -> bool:
    """``True`` when ``path`` is a regular file of exactly ``expected`` bytes."""
    try:
        return path.is_file() and path.stat().st_size == expected
    except OSError:
        return False


def say(message: str, reporter: Any = None) -> None:
    """One installation line: through the reporter when there is one, else printed."""
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def file_problem(
    path: Path, size: int, digest: str, *, deep: bool, what: str, fix: str, delete_first: bool = True
) -> str | None:
    """What is wrong with one pinned file, or ``None``.

    ``deep`` compares the sha256 as well as the size: ``funsuite setup`` and ``--check-only`` do, a run's pre-flight only sizes
    (card T548: the sha256 at setup and ``--check-only``, the size at run time). ``fix`` is the remedy sentence; a file that
    ``funsuite setup`` downloads is deleted first (``delete_first``), one inside an environment is not (the environment is
    recreated).
    """
    if not size_ok(path, size):
        return f"{what} missing or changed: {path} (expected {size} bytes). {fix}"
    if deep and sha256_of(path) != digest:
        remedy = f"delete it and {fix[0].lower()}{fix[1:]}" if delete_first else f"{fix[0].lower()}{fix[1:]}"
        return f"{what} {path} does not match the pinned sha256 {digest[:12]}...; {remedy}"
    return None


def download_pinned(
    url: str,
    target: Path,
    size: int,
    digest: str,
    *,
    tool: str,
    pins_file: str,
    reporter: Any = None,
) -> None:
    """Fetch ``url`` to ``target`` through a ``.part`` file; refuse any size or sha256 but the pinned ones.

    A refused or failed download leaves nothing behind and raises ``RuntimeError`` naming the file to fetch by hand.
    """
    manual = (
        f"Download {url} (sha256 {digest}) by hand into {target.parent} as {target.name} and rerun "
        f"'funsuite setup --tools {tool}'."
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    say(f"Downloading {url} ({size} bytes) -> {target}", reporter)
    hasher = hashlib.sha256()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response, part.open("wb") as out:
            for chunk in iter(lambda: response.read(CHUNK_BYTES), b""):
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
            f"Review the pins in {pins_file}. {manual}"
        )
    os.replace(part, target)


def write_manifest(root: Path, name: str, manifest: Mapping[str, Any]) -> None:
    """Write ``<root>/<name>``: the installed predictor's identity and every pin, sorted and newline-terminated."""
    (root / name).write_text(json.dumps(dict(manifest), indent=2, sort_keys=True) + "\n", encoding="utf-8")
