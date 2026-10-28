"""A small Gene Ontology release for the unit tests (T483): ``tests/fixtures/go/go-basic.excerpt.obo`` holds the header and the
verbatim stanzas of 160 terms of the pinned ``go-basic.obo`` (GO release 2026-08-05, data-version ``releases/2026-07-26``) that
the tests use, with everything they reach (ancestors, ``regulates`` targets, ``replaced_by`` targets). GO data, CC BY 4.0
(``tests/fixtures/go/README.md``). The installed release is 32 MB and is never read by a unit test."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

EXCERPT = Path(__file__).resolve().parent / "fixtures" / "go" / "go-basic.excerpt.obo"
RELEASE = "2026-08-05"
DATA_VERSION = "releases/2026-07-26"


def excerpt_text() -> str:
    return EXCERPT.read_text(encoding="utf-8")


def write_release(root: Path, text: str | None = None) -> Path:
    """``go-basic.obo`` (the excerpt, or ``text``) in ``root`` (made if need be). Returns ``root``."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "go-basic.obo").write_text(excerpt_text() if text is None else text, encoding="utf-8")
    return root


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def install_for_unit_tests(monkeypatch, root: Path, text: str | None = None) -> Path:
    """Point ``FUNSUITE_GO_DIR`` at the excerpt (or ``text``) in ``root``, with the pin of ``funsuite_bgc_np.go_db`` patched to it and
    the manifest written, so the pre-flight (:func:`funsuite_bgc_np.go_db.check_go_health`) is ready and a run reads the excerpt.
    Returns ``root``."""
    import funsuite_bgc_np.go_db as go_db

    write_release(root, text)
    content = (root / "go-basic.obo").read_text(encoding="utf-8")
    monkeypatch.setenv("FUNSUITE_GO_DIR", str(root))
    monkeypatch.setattr(go_db, "ONTOLOGY", go_db.PinnedFile("go-basic.obo", go_db.ONTOLOGY.url, (root / "go-basic.obo").stat().st_size, sha256_text(content)))
    monkeypatch.setattr(go_db, "FILES", (go_db.ONTOLOGY,))
    manifest = {
        "tool": "go",
        "builder_version": go_db.BUILDER_VERSION,
        "release": go_db.RELEASE,
        "data_version": DATA_VERSION,
        "files": [go_db.source_record(pin) for pin in go_db.FILES],
        "counts": {"terms": content.count("\n[Term]")},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root
