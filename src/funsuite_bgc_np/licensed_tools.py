"""Licensed tools installed from the user's own copies (board decision 40, T293; Phobius: T306, decision 77).

SignalP 6.0 (its fast, distilled model) and DeepLoc 2.1 are programs of DTU Health Tech. Their academic
licence lets a licensee use and copy them for internal research at one site and forbids giving them to
third parties or integrating them into software given to third parties, and modifying their source code.
Phobius 1.01 (Käll, Krogh and Sonnhammer 2004) is offered by Stockholm University's Stockholm Bioinformatics Centre
to "academic users only", under the agreement "to use the obtained software only for private study, education or
nonprofit research" (https://software.sbc.su.se/phobius.html, read 2026-11-04); its archive holds no licence file.
FunSuite therefore never ships, vendors, downloads, copies into an image or modifies them: each user
downloads the packages from their licensors under their own licence, and ``funsuite setup`` installs the copy the
user names into the tool's asset root, where FunSuite's runs read it.

**Where the copy comes from.** ``funsuite setup --licensed-package <tool>=<dir>`` (repeatable), else the
variable ``FUNSUITE_<TOOL>_PACKAGE`` (:func:`package_variable`), names the directory the user extracted
from the licensor's archive: for SignalP 6 the one that holds ``signalp-6-package/`` (the directory InterProScan's
``licensed.conf`` names), for DeepLoc 2.1 the one that holds ``DeepLoc2/`` (``deeploc2_package``), for Phobius the one that holds ``phobius/``
(``tar -zxf phobius101_linux.tgz`` makes it). Either inner directory is accepted too and read from its parent. A
``.tar.gz`` is refused: extract it first. A package whose archive extracts into a shared directory
(:attr:`LicensedPackage.only_inner`: Phobius's ``phobius/`` lands beside whatever else is in ``~/Downloads``) is copied
from its inner directory alone, never from the directory that holds it.

**What setup does with it** (:func:`install_package`): checks the layout the tool needs, copies every file
(the macOS and Python droppings of :data:`EXCLUDED_NAMES` left out) into ``third_party/<tool>``
(``FUNSUITE_<TOOL>_DIR``; decision 23: tied to the checkout's installation) through a staging directory
that replaces the old copy only once it is complete, and writes :data:`MANIFEST_NAME` beside it: the
source path, the date, the version the package declares, the licence file found next to it and its
sha256, and the size and sha256 of every file. Setting up again from an identical package copies
nothing; a different package replaces the copy. Nothing is downloaded and nothing of the package is
changed. A package that ships no licence file (Phobius) is recorded as such: the manifest holds
``licence_files: []`` and ``licence_statement`` (the user named the package to setup, which states that they hold
the licence; FunSuite verifies nothing of it), and, for a package whose release FunSuite's author has read
(:class:`PackageRelease`), the archive's name and sha256 and whether every file is identical to the one in that archive.

**What a run checks** (:func:`package_health`): the manifest, the layout and the size of every file it
lists (no hashing of the 1.6 GB SignalP model at every run); ``funsuite setup`` (phase 4) and
``--check-only`` also compare every sha256 (:func:`installed_problems` with ``deep=True``). A tool that is
not installed is reported as :data:`NOT_INSTALLED` (decision 39: "not installed (licensed, optional)"),
which no default run needs; a ``FUNSUITE_<TOOL>_DIR`` that names a directory without an installation is
a failure instead, as for every asset root (the variable is never worked around).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__ as FUNSUITE_VERSION
from .tool_assets import asset_dir_override, asset_dir_variable, asset_root_hint, tool_asset_root

#: The state and the first words of the message of a licensed tool that is not installed (decision 39).
NOT_INSTALLED = "not installed (licensed, optional)"

#: The file ``funsuite setup`` writes into the installed copy.
MANIFEST_NAME = "funsuite_licensed_manifest.json"
MANIFEST_FORMAT = 1

#: File and directory names never copied: Finder metadata, AppleDouble files (``._*``) and Python caches.
EXCLUDED_NAMES: frozenset[str] = frozenset({".DS_Store", "__pycache__", "Thumbs.db"})
EXCLUDED_SUFFIXES: tuple[str, ...] = (".pyc", ".pyo")

_CHUNK = 8 * 1024 * 1024


class LicensedPackageError(RuntimeError):
    """A licensed package cannot be installed from the directory given, or its copy is not usable."""


@dataclass(frozen=True)
class PackageRelease:
    """A release of a licensed package as FunSuite's author read it: the archive's name, size and sha256 and the sha256 of each of its
    files (hashes only; no file of the package is stored). The manifest records whether an installed copy is identical to it, so a
    package without a licence file still says which archive it is (card T306)."""

    archive: str
    archive_sha256: str
    archive_bytes: int
    #: ``(path relative to the installed directory, sha256)`` of every file of the archive.
    files: tuple[tuple[str, str], ...]
    read_on: str


@dataclass(frozen=True)
class LicensedPackage:
    """What FunSuite needs of one licensed package (the layout, never the content)."""

    tool: str
    #: The name the messages use.
    label: str
    #: Where the user obtains the package and its licence.
    url: str
    #: Files (relative to the installed directory) every run needs; a source without one is refused.
    required: tuple[str, ...]
    #: The inner directory of the package: a source given as that directory is read from its parent.
    inner_dir: str
    #: The file that states the package's version and the pattern of the version in it.
    version_file: str
    version_pattern: str
    #: The version family FunSuite wraps: a package whose version does not start with it is refused.
    version_prefix: str
    #: Who licenses it and under what terms, as the notes and the manifest word them (``"<label>: <licensor> <terms> of the user"``).
    licensor: str = "DTU Health Tech"
    licence_terms: str = "academic licence"
    #: Copy the inner directory alone, never the directory that holds it (an archive that extracts into a shared directory).
    only_inner: bool = False
    #: Files (relative to the installed directory) that must be executable: a run starts them by name.
    executable: tuple[str, ...] = ()
    #: ``(file, text)``: the file must still hold that text. A guard on a file FunSuite never edits but whose content a wrapper's
    #: own rewrite depends on (InterProScan's ``sed`` of ``phobius.pl``).
    required_text: tuple[tuple[str, str], ...] = ()
    #: The release of the package whose files FunSuite's author has read (``None``: not recorded).
    release: PackageRelease | None = None


SIGNALP6 = LicensedPackage(
    tool="signalp6",
    label="SignalP 6.0 (fast)",
    url="https://services.healthtech.dtu.dk/services/SignalP-6.0/",
    required=(
        "signalp-6-package/signalp/__init__.py",
        "signalp-6-package/signalp/predict.py",
        "signalp-6-package/models/distilled_model_signalp6.pt",
    ),
    inner_dir="signalp-6-package",
    version_file="signalp-6-package/signalp/__init__.py",
    version_pattern=r"""__version__\s*=\s*["']([^"']+)["']""",
    version_prefix="6.0",
)

#: The checkpoints DeepLoc 2.1's Fast model loads (``model.py``: five folds of the localization, signal-type
#: and membrane-type heads on ESM-1b) and the alphabet ``deeploc2.py`` opens.
_DEEPLOC2_FAST_FILES: tuple[str, ...] = (
    "DeepLoc2/models/ESM1b_alphabet.pkl",
    *(f"DeepLoc2/models/models_esm1b/{fold}_1Layer.ckpt" for fold in range(5)),
    *(f"DeepLoc2/models/models_esm1b/{fold}_1Layer_memtype.ckpt" for fold in range(5)),
    *(f"DeepLoc2/models/models_esm1b/signaltype/{fold}.ckpt" for fold in range(5)),
)

DEEPLOC2 = LicensedPackage(
    tool="deeploc2",
    label="DeepLoc 2.1",
    url="https://services.healthtech.dtu.dk/services/DeepLoc-2.1/",
    required=(
        "DeepLoc2/__init__.py",
        "DeepLoc2/deeploc2.py",
        "DeepLoc2/model.py",
        "DeepLoc2/data.py",
        "DeepLoc2/utils.py",
        "DeepLoc2/attr_prior.py",
        *_DEEPLOC2_FAST_FILES,
    ),
    inner_dir="DeepLoc2",
    version_file="README.md",
    version_pattern=r"^DeepLoc (\d+(?:\.\d+)+)\s*$",
    version_prefix="2.1",
)

#: The line of ``phobius.pl`` that InterProScan 6.0.3.0's ``SEARCH_PHOBIUS`` rewrites in its own copy of the directory
#: (``sed -i 's|/decodeanhmm";|/decodeanhmm.64bit";|'``, ``modules/phobius/main.nf``): the 32-bit decoder the script names runs on no
#: 64-bit host without 32-bit libraries, the 64-bit one in the archive does. A ``phobius.pl`` without it was edited, and FunSuite
#: never edits the user's copy.
PHOBIUS_DECODER_TEXT = '/decodeanhmm";'

#: Phobius 1.01 as the user's archive ``phobius101_linux.tgz`` (608,972 bytes) holds it, read on 2026-11-04: the sha256 of the archive
#: and of each member (the hashes only; the user's archive and its files are never stored).
PHOBIUS_RELEASE = PackageRelease(
    archive="phobius101_linux.tgz",
    archive_sha256="caf6256d04f8977578b8f0914ee4f4a5bf7bd82af1e67af3932c7762a6627f3e",
    archive_bytes=608_972,
    files=(
        ("phobius/OPSD_SHEEP", "8211c33997d89e492a010a0e934d6392de77d49b3ae7283100bc819e1be44c45"),
        ("phobius/Q8TCT8", "2c78218b5510afe14355bbb93072105ab49dd9a65367b3bad8b322d0030f6eb2"),
        ("phobius/README", "5850027baefc0ae8232d6388b934818f4eb7d9dcc136703bf415ae1112fd0a78"),
        ("phobius/decodeanhmm", "84d74966512960213b9fba8d496231cb43c58cbaebac348c1a5c26ae7bbc45ae"),
        ("phobius/decodeanhmm.64bit", "1d314da59ea745b8fba109b9d2188b2a1f769a79573ec169c365ee060c382286"),
        ("phobius/phobius.model", "a9d4f264ac72a7cd641dcb4bb244e9d29641a3dbaad2a48712d56381fd5465f7"),
        ("phobius/phobius.options", "a7604adbf048af90ef6bb35143a2552c9e3eb91127a927b74de7c775c74bd36d"),
        ("phobius/phobius.pl", "4847c0515134c52a32533ad3d04143288a9fd721dc48571833969d66993c8fbd"),
    ),
    read_on="2026-11-04",
)

#: Phobius 1.01, run by InterProScan 6.0.3.0 as its ``phobius`` member (``modules/phobius/main.nf``: it copies the directory
#: ``appsConfig.phobius.dir`` names, rewrites the copy's ``phobius.pl`` to call ``decodeanhmm.64bit`` and runs it). The archive
#: extracts into one directory, ``phobius/``, which is that ``dir``. Its README states ``Phobius ver 1.01``. No licence file.
PHOBIUS = LicensedPackage(
    tool="phobius",
    label="Phobius 1.01",
    url="https://software.sbc.su.se/phobius.html",
    required=(
        "phobius/phobius.pl",
        "phobius/decodeanhmm.64bit",
        "phobius/phobius.model",
        "phobius/phobius.options",
    ),
    inner_dir="phobius",
    version_file="phobius/README",
    version_pattern=r"^Phobius ver (\d+(?:\.\d+)+)\s*$",
    version_prefix="1.01",
    licensor="Stockholm University (Stockholm Bioinformatics Centre)",
    licence_terms=(
        "academic licence (the download page: \"intended for academic users only\"; \"I agree to use the obtained software only for "
        "private study, education or nonprofit research\")"
    ),
    only_inner=True,
    executable=("phobius/phobius.pl", "phobius/decodeanhmm.64bit"),
    required_text=(("phobius/phobius.pl", PHOBIUS_DECODER_TEXT),),
    release=PHOBIUS_RELEASE,
)

#: Every licensed package ``funsuite setup`` installs from a user's copy, by tool id.
PACKAGES: dict[str, LicensedPackage] = {spec.tool: spec for spec in (SIGNALP6, DEEPLOC2, PHOBIUS)}
LICENSED_TOOLS: tuple[str, ...] = tuple(PACKAGES)


# ---------------------------------------------------------------------------------------------
# Locations and sources
# ---------------------------------------------------------------------------------------------


def package_root(tool: str) -> Path:
    """The installed copy of ``tool``: ``FUNSUITE_<TOOL>_DIR`` or ``third_party/<tool>``."""
    return tool_asset_root(_spec(tool).tool)


def package_variable(tool: str) -> str:
    """The variable that names the user's package for ``funsuite setup`` (``FUNSUITE_SIGNALP6_PACKAGE``)."""
    return f"FUNSUITE_{_spec(tool).tool.upper()}_PACKAGE"


def install_hint(tool: str) -> str:
    """The one command that installs ``tool`` from the user's own copy."""
    spec = _spec(tool)
    return (
        f"download {spec.label} under your own licence from {spec.url}, extract it, then run "
        f"'funsuite setup --tools {spec.tool} --licensed-package {spec.tool}=<the extracted directory>' "
        f"(or set {package_variable(tool)})"
    )


def not_installed_note(tool: str) -> str:
    """Why ``tool`` is not there and how to install it, for the pre-flight and setup's summary."""
    spec = _spec(tool)
    return (
        f"{NOT_INSTALLED}: {spec.label} is licensed by {spec.licensor} and never shipped or downloaded "
        f"by FunSuite; nothing needs it unless you ask for it. To use it, {install_hint(tool)}."
    )


def is_installed(tool: str, root: Path | None = None) -> bool:
    """True when ``funsuite setup`` installed a copy there (its manifest exists)."""
    return ((root or package_root(tool)) / MANIFEST_NAME).is_file()


def is_optional_absence(tool: str) -> bool:
    """True when ``tool`` is simply not installed: no manifest in its default location and no
    ``FUNSUITE_<TOOL>_DIR`` naming another one (an explicit directory is checked, never skipped)."""
    return asset_dir_override(_spec(tool).tool) is None and not is_installed(tool)


def source_from(tool: str, given: str | Path | None = None) -> Path | None:
    """The package directory for setup: ``given`` (``--licensed-package``), else ``FUNSUITE_<TOOL>_PACKAGE``."""
    raw = str(given) if given else os.environ.get(package_variable(tool))
    return Path(raw).expanduser().resolve() if raw else None


def resolve_source(tool: str, raw: str | Path) -> Path:
    """The package directory the user named, checked; raises :class:`LicensedPackageError`."""
    spec = _spec(tool)
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise LicensedPackageError(f"{spec.label}: {path} does not exist.")
    if path.is_file():
        raise LicensedPackageError(
            f"{spec.label}: {path} is a file; extract the archive you downloaded from {spec.url} and give "
            "the directory it creates."
        )
    if path.name == spec.inner_dir and not (path / spec.inner_dir).is_dir():
        path = path.parent
    problems = layout_problems(tool, path)
    if problems:
        raise LicensedPackageError(
            f"{spec.label}: {path} is not the package FunSuite expects:\n  - " + "\n  - ".join(problems)
        )
    return path


# ---------------------------------------------------------------------------------------------
# Layout, files, manifest
# ---------------------------------------------------------------------------------------------


def layout_problems(tool: str, root: Path) -> list[str]:
    """The required files missing from ``root`` and a version FunSuite does not wrap (empty: usable)."""
    spec = _spec(tool)
    problems = [f"missing {name}" for name in spec.required if not (root / name).is_file()]
    if not problems:
        problems += [f"{name} is not executable" for name in spec.executable if not os.access(root / name, os.X_OK)]
        for name, text in spec.required_text:
            if text not in _read_text(root / name):
                problems.append(
                    f"{name} does not hold {text!r}: it was edited, and FunSuite wraps {spec.label} as the licensor ships it "
                    "(extract the archive again)"
                )
        version = package_version(tool, root)
        if version is None:
            problems.append(f"{spec.version_file} states no version (expected {spec.label})")
        elif not version.startswith(spec.version_prefix):
            problems.append(
                f"{spec.version_file} states version {version}; FunSuite wraps {spec.label} "
                f"({spec.version_prefix}*)"
            )
    return problems


def _read_text(path: Path) -> str:
    """The text of a file of a package (undecodable bytes replaced: Phobius's README holds a Latin-1 letter); empty when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def package_version(tool: str, root: Path) -> str | None:
    """The version the package states in :attr:`LicensedPackage.version_file`, or ``None``."""
    spec = _spec(tool)
    text = _read_text(root / spec.version_file)
    if not text:
        return None
    match = re.search(spec.version_pattern, text, flags=re.MULTILINE)
    return match.group(1) if match else None


def _excluded(name: str) -> bool:
    return name in EXCLUDED_NAMES or name.startswith("._") or name.endswith(EXCLUDED_SUFFIXES)


def scan_files(root: Path) -> tuple[list[str], list[str]]:
    """``(files, excluded)``: every file under ``root`` (relative POSIX paths, sorted, links followed,
    :data:`MANIFEST_NAME` left out) and the paths left out by :data:`EXCLUDED_NAMES`."""
    files: list[str] = []
    excluded: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        base = Path(dirpath)
        for name in list(dirnames):
            if _excluded(name):
                excluded.append((base / name).relative_to(root).as_posix() + "/")
                dirnames.remove(name)
        dirnames.sort()
        for name in sorted(filenames):
            relative = (base / name).relative_to(root).as_posix()
            if relative == MANIFEST_NAME:
                continue
            (excluded if _excluded(name) else files).append(relative)
    return sorted(files), sorted(excluded)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_records(root: Path, files: list[str]) -> list[dict[str, Any]]:
    """``[{"path", "size", "sha256"}]`` of ``files`` under ``root``."""
    return [
        {"path": name, "size": (root / name).stat().st_size, "sha256": sha256_of(root / name)} for name in files
    ]


def licence_files(root: Path) -> list[str]:
    """Licence files next to the package (top level, a name with ``licen``), sorted. FunSuite's own manifest
    (``funsuite_licensed_manifest.json``, which a copy installed by setup holds) is no licence file."""
    return sorted(
        child.name
        for child in root.iterdir()
        if child.is_file() and "licen" in child.name.lower() and not _excluded(child.name) and child.name != MANIFEST_NAME
    )


def read_manifest(root: Path) -> dict[str, Any] | None:
    """The manifest of the copy in ``root``, ``None`` when there is none; raises
    :class:`LicensedPackageError` for one that cannot be read."""
    path = root / MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LicensedPackageError(f"{path} cannot be read: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise LicensedPackageError(f"{path} is not a FunSuite manifest")
    return data


def manifest_sha256(tool: str, root: Path | None = None) -> str | None:
    """sha256 of the manifest file: one number that names the installed copy (recorded in results)."""
    path = (root or package_root(tool)) / MANIFEST_NAME
    return sha256_of(path) if path.is_file() else None


def installed_problems(tool: str, root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed copy (empty: usable). ``deep`` also compares every sha256.

    A missing manifest is one problem (:func:`is_installed` tells the caller whether that is an
    optional absence). Nothing is downloaded or repaired.
    """
    spec = _spec(tool)
    root = root or package_root(tool)
    rerun = f"Run 'funsuite setup --tools {spec.tool} --licensed-package {spec.tool}=<your copy>' again."
    try:
        manifest = read_manifest(root)
    except LicensedPackageError as exc:
        return [f"{exc}. {rerun}{asset_root_hint(spec.tool)}"]
    if manifest is None:
        return [
            f"{spec.label} is not installed in {root} (no {MANIFEST_NAME}): {install_hint(tool)}."
            f"{asset_root_hint(spec.tool)}"
        ]
    if manifest.get("tool") != spec.tool:
        return [f"{root / MANIFEST_NAME} describes {manifest.get('tool')!r}, not {spec.tool}. {rerun}"]
    problems = [f"{spec.label} copy in {root}: {problem}" for problem in layout_problems(tool, root)]
    changed: list[str] = []
    for record in manifest["files"]:
        path = root / str(record.get("path"))
        try:
            size = path.stat().st_size
        except OSError:
            changed.append(f"{record.get('path')} is missing")
            continue
        if size != record.get("size"):
            changed.append(f"{record.get('path')} is {size} bytes, the manifest says {record.get('size')}")
        elif deep and sha256_of(path) != record.get("sha256"):
            changed.append(f"{record.get('path')} does not match its sha256 in the manifest")
    if changed:
        shown = "; ".join(changed[:5]) + (f"; and {len(changed) - 5} more" if len(changed) > 5 else "")
        problems.append(
            f"{spec.label} copy in {root} differs from what setup installed: {shown}. {rerun}"
            f"{asset_root_hint(spec.tool)}"
        )
    return problems


def package_health(tool: str, *, deep: bool = False) -> dict[str, Any]:
    """Health record of a licensed package (the ``check_tool_health`` shape plus ``licensed``,
    ``installed``, ``optional`` and ``version``).

    Not installed in its default location: not ready, ``optional`` true and one error,
    :func:`not_installed_note`; the callers that run a default set of tools (``funsuite setup``) report
    it as such and do not fail. Installed: ready when :func:`installed_problems` finds nothing.
    """
    spec = _spec(tool)
    root = package_root(tool)
    status: dict[str, Any] = {
        "name": spec.tool,
        "ready": True,
        "licensed": True,
        "installed": is_installed(tool, root),
        "optional": False,
        "version": None,
        "install_dir": str(root),
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    if not status["installed"] and asset_dir_override(spec.tool) is None:
        status.update(ready=False, optional=True)
        status["assets"]["package"] = False
        status["errors"].append(not_installed_note(tool))
        return status
    problems = installed_problems(tool, root, deep=deep)
    status["assets"]["package"] = not problems
    status["version"] = package_version(tool, root)
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup only)
# ---------------------------------------------------------------------------------------------


def _copy_and_hash(source: Path, target: Path) -> str:
    """Copy one file (bytes, then its times and mode) and return the sha256 of what was written."""
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with open(source, "rb") as reader, open(target, "wb") as writer:
        for chunk in iter(lambda: reader.read(_CHUNK), b""):
            digest.update(chunk)
            writer.write(chunk)
    shutil.copystat(source, target)
    return digest.hexdigest()


def _same_files(manifest: dict[str, Any] | None, records: list[dict[str, Any]]) -> bool:
    if manifest is None:
        return False
    installed = [
        (str(r.get("path")), r.get("size"), r.get("sha256")) for r in manifest.get("files", []) if isinstance(r, dict)
    ]
    return sorted(installed) == sorted((r["path"], r["size"], r["sha256"]) for r in records)


def _package_files(spec: LicensedPackage, source: Path) -> tuple[list[str], list[str], list[str]]:
    """``(files, excluded, licence files)`` of the package in ``source``, paths relative to ``source``. A package that is
    :attr:`~LicensedPackage.only_inner` is read from its inner directory alone: its archive extracts beside whatever else the user's
    directory holds, and none of that is the package's."""
    if not spec.only_inner:
        files, excluded = scan_files(source)
        return files, excluded, licence_files(source)
    inner = source / spec.inner_dir
    files, excluded = scan_files(inner)
    prefix = f"{spec.inner_dir}/"
    return (
        [prefix + name for name in files],
        [prefix + name for name in excluded],
        [prefix + name for name in licence_files(inner)],
    )


def licence_statement(spec: LicensedPackage, licences: Sequence[str]) -> dict[str, Any]:
    """What the manifest records of the licence when it is the user's to hold: the package's own licence files (their sha256 is in
    ``licence_files``), or, for a package that ships none (Phobius), that the user named it to ``funsuite setup`` and the terms the
    licensor states on its download page. FunSuite checks nothing of it."""
    return {
        "licence_files_in_package": list(licences),
        "stated_by": "the user, by naming this package to 'funsuite setup' (--licensed-package or FUNSUITE_<TOOL>_PACKAGE)",
        "terms": f"{spec.licensor} {spec.licence_terms}",
        "terms_url": spec.url,
        "verified": False,
    }


def release_record(spec: LicensedPackage, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The ``release`` entry of the manifest of a package whose release FunSuite's author has read (:class:`PackageRelease`): the archive
    and whether every file of ``records`` is identical to its member. Informational: a difference does not refuse the package."""
    assert spec.release is not None
    installed = {str(r["path"]): str(r["sha256"]) for r in records}
    expected = dict(spec.release.files)
    missing = sorted(set(expected) - set(installed))
    differing = sorted(name for name in expected if name in installed and installed[name] != expected[name])
    extra = sorted(set(installed) - set(expected))
    identical = not (missing or differing or extra)
    parts = [f"{len(differing)} file(s) differ ({', '.join(differing)})"] if differing else []
    parts += [f"{len(missing)} missing ({', '.join(missing)})"] if missing else []
    parts += [f"{len(extra)} not in the archive ({', '.join(extra)})"] if extra else []
    return {
        "archive": spec.release.archive,
        "archive_sha256": spec.release.archive_sha256,
        "archive_bytes": spec.release.archive_bytes,
        "read_on": spec.release.read_on,
        "files_checked": len(expected),
        "identical": identical,
        "differing": differing,
        "missing": missing,
        "not_in_archive": extra,
        "summary": "every file identical" if identical else "; ".join(parts),
    }


def install_package(
    tool: str,
    source: str | Path,
    root: Path | None = None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Install the user's copy of ``tool`` from ``source`` into its asset root; return the manifest.

    The source is checked (:func:`resolve_source`) and hashed. When the installed copy came from an
    identical package and is intact, nothing is copied. Otherwise every file is copied into a staging
    directory beside the root, verified against the source's sha256, the manifest is written, and the
    staging directory replaces the old copy. A root that holds files but no manifest was not made by
    ``funsuite setup`` and is never deleted: the installation stops and says so.
    """
    spec = _spec(tool)
    source = resolve_source(tool, source)
    root = (root or package_root(tool)).resolve()
    if root == source or source in root.parents or root in source.parents:
        raise LicensedPackageError(
            f"{spec.label}: the package {source} and the installation directory {root} overlap; give the "
            f"directory you extracted, not the installed copy ({asset_dir_variable(spec.tool)} names where "
            "setup installs)."
        )
    files, excluded, licence_candidates = _package_files(spec, source)
    say(f"{spec.label}: reading {len(files)} file(s) of {source} (sha256)...")
    records = file_records(source, files)
    current = read_manifest(root) if root.exists() else None
    if _same_files(current, records) and not installed_problems(tool, root):
        say(f"{spec.label}: {root} already holds this package (identical files): nothing copied.")
        return current or {}
    if root.exists() and current is None and any(root.iterdir()):
        raise LicensedPackageError(
            f"{spec.label}: {root} holds files but no {MANIFEST_NAME}, so it was not installed by "
            f"'funsuite setup' and is left alone; move it away (or point {asset_dir_variable(spec.tool)} "
            "at another directory) and run setup again."
        )
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = root.parent / f".{root.name}.partial-{os.getpid()}"
    old = root.parent / f".{root.name}.replaced-{os.getpid()}"
    for leftover in (staging, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    total = sum(record["size"] for record in records)
    say(f"{spec.label}: copying {len(files)} file(s), {total} bytes, into {root}...")
    try:
        for record in records:
            written = _copy_and_hash(source / record["path"], staging / record["path"])
            if written != record["sha256"]:
                raise LicensedPackageError(
                    f"{spec.label}: {record['path']} changed while it was copied (sha256 {written} after, "
                    f"{record['sha256']} before); nothing was installed."
                )
        licences = licence_candidates
        manifest: dict[str, Any] = {
            "format": MANIFEST_FORMAT,
            "tool": spec.tool,
            "label": spec.label,
            "version": package_version(tool, source),
            "source": str(source),
            "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "installed_by": f"funsuite setup (FunSuite-BGC-NP {FUNSUITE_VERSION})",
            "licence": f"{spec.label}: {spec.licensor} {spec.licence_terms} of the user ({spec.url}); never redistributed",
            "licence_files": [
                {"path": name, "sha256": next(r["sha256"] for r in records if r["path"] == name)}
                for name in licences
            ],
            "licence_statement": licence_statement(spec, licences),
            **({"release": release_record(spec, records)} if spec.release is not None else {}),
            "excluded": excluded,
            "total_bytes": total,
            "files": records,
        }
        (staging / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if root.exists():
            root.rename(old)
        staging.rename(root)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if old.exists() and not root.exists():
            old.rename(root)
        raise
    if old.exists():
        shutil.rmtree(old)
    if not licences:
        say(
            f"{spec.label}: no licence file in the package {source}; the manifest records none and records instead that you "
            "named this package to setup, which states that you hold the licence (FunSuite verifies nothing of it; the licence "
            "is yours to hold: FunSuite only uses the copy you installed)."
        )
    release = manifest.get("release")
    if release is not None:
        archive = f"{release['archive']} (sha256 {release['archive_sha256'][:12]}...)"
        say(
            f"{spec.label}: every file is identical to the one in {archive}."
            if release["identical"]
            else f"{spec.label}: differs from {archive}: {release['summary']}."
        )
    say(f"{spec.label} (the package states version {manifest['version']}) installed in {root} ({MANIFEST_NAME} written).")
    return manifest


def install_or_verify(
    tool: str,
    source: str | Path | None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Setup's step for a licensed package: install from ``source`` when given (option or variable),
    else verify the copy already installed. Raises :class:`LicensedPackageError` when there is neither
    (``funsuite setup`` reports that tool as :data:`NOT_INSTALLED` before it gets here)."""
    spec = _spec(tool)
    if source is not None:
        return install_package(tool, source, say=say)
    root = package_root(tool)
    problems = installed_problems(tool, root)
    if problems:
        raise LicensedPackageError("\n".join(problems))
    say(f"{spec.label} already installed in {root} (version {package_version(tool, root)}); no package given, nothing copied.")
    return read_manifest(root) or {}


def _spec(tool: str) -> LicensedPackage:
    try:
        return PACKAGES[tool.lower().strip()]
    except KeyError:
        raise ValueError(f"{tool!r} is not a licensed tool: {', '.join(PACKAGES)}") from None
