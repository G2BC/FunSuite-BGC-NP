"""The final output of a sample, offered as downloads (T620, T612 part c).

``funsuite export`` writes ``<sample>/h_final_output/`` with a ``manifest.tsv`` that lists each file (``file``, ``role``, ``bytes``, ``sha256``). The web offers
them through ``GET /api/results/final-output`` (the pattern of ``gene-prediction-files``):

- ``?sample=<sample>``: the listing as JSON, ``{"sample", "dir", "files": [{"name", "role", "size_bytes", "sha256"}]}``, from the manifest and the directory;
- ``?sample=<sample>&file=<name>``: that file as an attachment, ``manifest.tsv`` and ``README.txt`` included.

**What is served** is decided here: the name must be the name of a row of the manifest (never a path: one plain component), the file a regular file whose real path,
links followed, is inside ``h_final_output/``, and its bytes the ones the manifest records (a file changed since is a 409, never a silent download of another
file). A name the manifest does not list is a 400, a missing file a 404, a file that resolves out of the directory a 403. Nothing is written.
"""

from __future__ import annotations

import csv
import hashlib
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ..results_layout import FOLDERS
from .annotation_rows import AnnotationRowsRefused

FINAL_DIR = FOLDERS["final"]
MANIFEST = "manifest.tsv"
_TYPES = {".json": "application/json; charset=utf-8", ".tsv": "text/tab-separated-values; charset=utf-8", ".gbk": "text/plain; charset=utf-8", ".gff3": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8"}


def _inside(path: Path, directory: Path) -> bool:
    try:
        return path.resolve().is_relative_to(directory.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def _manifest(sample_dir: Path) -> dict[str, dict[str, str]]:
    """The manifest's rows by file name (``README.txt`` and ``manifest.tsv`` themselves are served without a row)."""
    path = sample_dir / FINAL_DIR / MANIFEST
    if not path.is_file() or not _inside(path, sample_dir / FINAL_DIR):
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no final output ({FINAL_DIR}/{MANIFEST}): run `funsuite export {sample_dir.name}`, or the run did not finish its last step",
            HTTPStatus.NOT_FOUND,
        )
    with open(path, encoding="utf-8", newline="") as handle:
        return {row["file"]: row for row in csv.DictReader(handle, delimiter="\t") if row.get("file")}


def list_files(sample_dir: Path) -> dict[str, Any]:
    rows = _manifest(sample_dir)
    directory = sample_dir / FINAL_DIR
    files = []
    for name, row in rows.items():
        path = directory / name
        if path.is_file() and _inside(path, directory):
            files.append({"name": name, "role": row.get("role"), "size_bytes": path.stat().st_size, "sha256": row.get("sha256")})
    for name in ("README.txt", MANIFEST):
        path = directory / name
        if path.is_file() and name not in rows:
            files.append({"name": name, "role": "readme" if name == "README.txt" else "manifest", "size_bytes": path.stat().st_size, "sha256": None})
    return {"sample": sample_dir.name, "dir": FINAL_DIR, "files": files}


def file_path(sample_dir: Path, name: str) -> Path:
    rows = _manifest(sample_dir)
    if name not in rows and name not in ("README.txt", MANIFEST):
        raise AnnotationRowsRefused(
            f"'{name}' is not a file of the final output: ask for one of {', '.join([*rows, 'README.txt', MANIFEST])} (the listing, without 'file', names them)",
            HTTPStatus.BAD_REQUEST,
        )
    directory = sample_dir / FINAL_DIR
    path = directory / name
    if not path.is_file():
        raise AnnotationRowsRefused(f"Sample '{sample_dir.name}' has no final output file '{name}' ({FINAL_DIR}/{name})", HTTPStatus.NOT_FOUND)
    if not _inside(path, directory):
        raise AnnotationRowsRefused(f"The final output file '{name}' of sample '{sample_dir.name}' is not served: it resolves outside {FINAL_DIR}/", HTTPStatus.FORBIDDEN)
    recorded = (rows.get(name) or {}).get("sha256")
    if recorded and hashlib.sha256(path.read_bytes()).hexdigest() != recorded:
        raise AnnotationRowsRefused(f"'{name}' changed since the manifest was written: run `funsuite export {sample_dir.name}` again", HTTPStatus.CONFLICT)
    return path


def content_type_of(name: str) -> str:
    return _TYPES.get(Path(name).suffix, "application/octet-stream")
