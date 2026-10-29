"""The pinned Gene Ontology release ``funsuite setup --tools go`` installs (T483; the reader is
:mod:`funsuite_bgc_np.go_ontology`).

One file of the Gene Ontology Consortium's release archive is installed byte for byte, pinned by size and sha256, into the asset
root ``FUNSUITE_GO_DIR`` (default ``third_party/go``): ``go-basic.obo`` of release **2026-08-05** (data-version
``releases/2026-07-26``), and ``manifest.json`` last: the pin, the release, the data-version read from the file's header, the
licence the header carries, the counts and the citation. Every GO row of BGC Annotate is checked against this one release
(``go_primary_id``, ``go_status``, ``go_release``), whichever tool wrote it and whichever GO release the tool used. A run only
verifies (:func:`check_go_health`) and reads; nothing is downloaded at run time.

**Licence** (read 2026-10-29): "Gene Ontology Consortium data and data products are licensed under the Creative Commons
Attribution 4.0 Unported License" (https://geneontology.org/docs/go-citation-policy/, section *License*), and the header of
``go-basic.obo`` says the same (``property_value: terms:license http://creativecommons.org/licenses/by/4.0/``). The data are
downloaded for the user at setup and never shipped (a small excerpt of real stanzas is a test fixture, with the notice of
``tests/fixtures/go/README.md``); the attribution is in ``NOTICE`` and ``docs/third_party_licenses.md``. The builder refuses a
download whose header no longer carries the licence line. GO asks that a use name the release by date: every stamped row does
(``go_release``).

**The release archive is permanent.** ``https://release.geneontology.org/<date>/ontology/go-basic.obo`` keeps every release,
unlike ``current.geneontology.org``, which moves on at the next one (and, unlike ENZYME at ExPASy, a pin here stays fetchable).
``current`` pointed at 2026-08-05 when this pin was set (2026-10-29) and the two files had the same sha256.

**Refreshing the pin** (a newer GO release; never on its own, because every GO row a report records names the release that
checked it, and the rules of ``resources/go/overpropagation_rules.yaml`` name terms of this one):

1. ``curl -fLO https://release.geneontology.org/<date>/ontology/go-basic.obo``; its header gives ``data-version``.
2. ``shasum -a 256 go-basic.obo`` and ``stat -f %z go-basic.obo`` (``stat -c %s`` on Linux) give the sha256 and the size.
3. Change :data:`RELEASE`, :data:`DATA_VERSION` and :data:`ONTOLOGY`.
4. ``funsuite setup --tools go`` installs it (the pre-flight refuses an installation of another release, naming that command),
   ``go_ontology.rules_problems`` checks the rules against it (``tests/test_go_hygiene.py``, the integration test on the installed
   release) and the rules file is changed with it if a term it names was renamed or made obsolete.
5. Re-running ``funsuite bgc-annotate`` checks the GO rows again, from the cache, against the new release (no tool runs).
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

from .go_ontology import (
    MANIFEST_FILE,
    ONTOLOGY_FILE,
    SETUP_HINT,
    TOOL,
    GoError,
    GoOntology,
    go_root,
    load_rules,
    rules_problems,
)
from .refhits_db import PinMismatch, PinnedFile, download
from .reporting import PipelineReporter
from .tool_assets import asset_root_hint

#: The version of the build rules (and of the manifest layout): in the manifest, so a change reinstalls.
BUILDER_VERSION = "1"
DATABASE = "Gene Ontology (go-basic.obo)"
#: The GO release (its date, the name GO's citation policy asks for) and the ``data-version`` header of the file.
RELEASE = "2026-08-05"
DATA_VERSION = "releases/2026-07-26"
#: The file as the release archive serves it (size and sha256 measured 2026-10-29; the same as ``current.geneontology.org``'s then).
ONTOLOGY = PinnedFile(
    ONTOLOGY_FILE,
    f"https://release.geneontology.org/{RELEASE}/ontology/{ONTOLOGY_FILE}",
    32227785,
    "b08d45b268b8c24ccb2513dbbbc7d4df9f6521c099b413f79eb31e06e0fa3bcc",
)
FILES: tuple[PinnedFile, ...] = (ONTOLOGY,)
#: What the header of ``go-basic.obo`` must still say (the licence the data are distributed under).
LICENCE_STATEMENT = "terms:license http://creativecommons.org/licenses/by/4.0/"
LICENCE = (
    "CC BY 4.0: 'Gene Ontology Consortium data and data products are licensed under the Creative Commons Attribution 4.0 "
    "Unported License' (https://geneontology.org/docs/go-citation-policy/, read 2026-10-29) and the header of go-basic.obo "
    "(property_value: terms:license http://creativecommons.org/licenses/by/4.0/)."
)
CITATION = (
    "Ashburner M et al. Gene Ontology: tool for the unification of biology. Nat Genet 25:25-29 (2000), doi:10.1038/75556; "
    "The Gene Ontology Consortium. The Gene Ontology knowledgebase in 2023. Genetics 224(1):iyad031 (2023), "
    "doi:10.1093/genetics/iyad031. Release " + RELEASE + "."
)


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


def fetch_pinned(pin: PinnedFile, directory: Path, fetch: Callable[[str, Path], tuple[int, str]]) -> Path:
    """The pinned file in ``directory``, downloaded and refused when its size or sha256 is not the pinned one."""
    target = directory / pin.name
    size, digest = fetch(pin.url, target)
    if size != pin.size or digest != pin.sha256:
        target.unlink(missing_ok=True)
        raise PinMismatch(
            f"{pin.url}: size {size} sha256 {digest}, pinned {pin.size} {pin.sha256}. The release archive keeps release {RELEASE} "
            "unchanged, so this is a corrupted transfer or a changed URL; refresh the pin only as funsuite_bgc_np/go_db.py describes."
        )
    return target


def installation_problems(root: Path) -> list[str]:
    """What makes the files in ``root`` not the pinned release (empty: they are): each file at its pinned size and sha256."""
    problems: list[str] = []
    for pin in FILES:
        path = root / pin.name
        if not path.is_file():
            problems.append(f"{path} is missing")
        elif path.stat().st_size != pin.size:
            problems.append(f"{path} is {path.stat().st_size} bytes, the pinned {RELEASE} release has {pin.size}")
        elif sha256_file(path) != pin.sha256:
            problems.append(f"{path} is not the pinned {RELEASE} release (sha256 differs)")
    return problems


def build_installation(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
) -> dict[str, Any]:
    """Download the pinned file, check it and the licence statement, parse it once (a file that does not parse, or that the
    rules of ``overpropagation_rules.yaml`` do not fit, is refused), write the manifest. The file lands in ``root`` only when it
    is checked and the manifest is written last (a failure leaves ``root`` as it was, bar a removed manifest). Returns the
    manifest."""
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        for pin in FILES:
            _say(f"{TOOL}: Gene Ontology release {RELEASE}: downloading {pin.name} ({max(1, pin.size // 1_000_000)} MB)", reporter)
            fetch_pinned(pin, staging, fetch)
        text = (staging / ONTOLOGY_FILE).read_text(encoding="utf-8")
        if LICENCE_STATEMENT not in text[:8192]:
            raise GoError(f"the header of {ONTOLOGY_FILE} no longer states the licence ({LICENCE_STATEMENT!r}); read it and decide before installing")
        ontology = GoOntology.from_text(text, RELEASE, ONTOLOGY.sha256)
        if ontology.data_version != DATA_VERSION:
            raise GoError(f"the file states data-version {ontology.data_version}, this package pins {DATA_VERSION}")
        problems = rules_problems(ontology, load_rules())
        if problems:
            raise GoError("the over-propagation rules do not fit the pinned release: " + "; ".join(problems))
        manifest: dict[str, Any] = {
            "tool": TOOL,
            "builder_version": BUILDER_VERSION,
            "database": DATABASE,
            "release": RELEASE,
            "data_version": DATA_VERSION,
            "files": [source_record(pin) for pin in FILES],
            "licence": LICENCE,
            "citation": CITATION,
            "counts": ontology.counts(),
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
        errors.append(f"the GO release in {root} is {manifest.get('release')}, not the pinned {RELEASE}")
    errors.extend(installation_problems(root))
    return errors


def check_go_health() -> dict[str, Any]:
    """The pre-flight of the Gene Ontology: a manifest written by this builder for the pinned release and ``go-basic.obo`` there
    at its pinned size and sha256 (about 0.1 s). Nothing runs and nothing is downloaded."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = go_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The Gene Ontology is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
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
    status["data_version"] = manifest.get("data_version")
    status["terms"] = (manifest.get("counts") or {}).get("terms")
    return status


def bootstrap_go(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools go``: download the pinned file and write the manifest. An installation that is complete for
    this pin is kept."""
    root = go_root()
    health = check_go_health()
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} (GO release {health.get('release')}, {health.get('terms')} terms)", reporter)
        return root
    _say(f"{TOOL}: installing the Gene Ontology {RELEASE} in {root} (a {ONTOLOGY.size // 1_000_000} MB download)", reporter)
    manifest = build_installation(root, reporter)
    counts = manifest["counts"]
    _say(
        f"{TOOL}: {counts['terms']} terms ({counts['obsolete']} obsolete, {counts['do_not_annotate']} do-not-annotate, "
        f"{counts['alt_ids']} alt_ids) of data-version {manifest['data_version']} in {root}",
        reporter,
    )
    return root


__all__ = [
    "BUILDER_VERSION",
    "CITATION",
    "DATABASE",
    "DATA_VERSION",
    "FILES",
    "LICENCE",
    "LICENCE_STATEMENT",
    "ONTOLOGY",
    "RELEASE",
    "bootstrap_go",
    "build_installation",
    "check_go_health",
    "fetch_pinned",
    "installation_problems",
    "manifest_problems",
    "source_record",
]
