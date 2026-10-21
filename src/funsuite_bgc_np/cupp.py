"""CUPP (Conserved Unique Peptide Patterns): the release ``funsuite setup`` installs, the pre-flight and the run (T339;
spec ``docs/bgc_annotate.md`` §4.1, §5, §8, §9 and §24; board decision 42, option A: an opt-in annotator).

CUPP (Barrett and Lange, Biotechnol. Biofuels 12:102, 2019, doi:10.1186/s13068-019-1436-5; the online platform: Barrett
et al., Nucleic Acids Res. 48:W110, 2020, doi:10.1093/nar/gkaa375) assigns a CAZy family, a CUPP group, a subfamily and
EC numbers to a protein from the conserved unique peptide patterns (8-mers with two ambiguous positions) of a library
built from CAZy's members. Its authors (DTU) put two offline releases on Zenodo on 2026-10-08, both CC BY 4.0 (the
records' metadata, read 2026-10-21):

* record 23248690, "CUPP (Python v1.0.14)": the Python programs ``CUPPprediction.py`` / ``CUPPclustering.py`` with their
  1.16 GB JSON library ``8x2_90_v1.0.14_CUPPlibrary.json``, whose newest families are GT105 and PL28;
* record 23248714, "CUPP 2023 release" (:data:`ZENODO_RECORD`, the one installed): ``cupp``, the Rust rewrite of the
  prediction (its ``readme.md``: "the implementation of the CUPP predication algorithm in RUST, offering increased
  annotation speed with a significant reduction in memory overhead"), precompiled for x86_64 macOS, x86_64 Linux and
  Windows, with the library and meta files of the 2023.1 release (``lib/2023_CUPP_lib_CUPPlibrary.lib`` / ``.meta``).

FunSuite installs the 2023 release: it is the newer library (2023.1, the version both files and every output state) and
the authors' current program, with a documented command line and table (its ``readme.md``, quoted in §24); measured on
the 177 BGC proteins of NC_007199.1 it ran in 38-41 s (40 s of them loading the library) with 9.7-11.0 GB of maximum
resident memory under Rosetta 2, the Python 1.0.14 in 26 s with 9.1 GB on its own example. The readme calls the release
"v: 2.0.0 (before, it was called 4.0.0 but changed to 2.0.0)"; the binaries of the archive still answer ``CUPP 4.0.0``
to ``--version`` and write ``# Version: 4.0.0`` in their table, so 4.0.0 is the version FunSuite records (``live``).

* **Setup** (:func:`bootstrap_cupp`, ``funsuite setup --tools cupp``): downloads ``CUPP_2023.tar.gz`` from the Zenodo
  record (:data:`ARCHIVE_URL`), checks its size, the md5 Zenodo publishes and the sha256 FunSuite pinned
  (:data:`ARCHIVE`), extracts only the files of :data:`INSTALLED_FILES` (the two Unix binaries, the library and meta
  files, the readme and the three licence texts) into the asset root ``FUNSUITE_CUPP_DIR`` (default
  ``third_party/cupp``), checks each against its pinned size and sha256, removes the archive and writes
  ``funsuite_cupp_manifest.json`` last. Nothing else is downloaded; there is no conda environment (the binary is
  self-contained: on macOS it links only system frameworks).
* **Pre-flight** (:func:`check_cupp_health`): the manifest records these pins, every installed file has its pinned size,
  the binary of this platform (:func:`platform_binary`: x86_64 macOS, also on Apple silicon under Rosetta 2, or x86_64
  Linux; no binary exists for linux-aarch64) is executable and answers ``CUPP`` :data:`CUPP_VERSION` to ``--version``.
* **Run** (:func:`run_cupp`): ``cupp --query <query.faa> --library <lib> --cwd <out> --nproc <CPUs> --output TABS`` with
  upstream's defaults written out (``TOOL_DEFAULTS["cupp"]``): one process loads the library once (about 40 s and
  10-11 GB here) and annotates every protein it is given. :func:`read_table` reads the ``<query>.tsv`` it writes.
  Offline: the program reads its two files and the query and writes two files.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import tarfile
import tempfile
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .defaults import TOOL_DEFAULTS
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_process
from .tool_assets import asset_root_hint, tool_asset_root

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_CUPP_DIR``).
TOOL = "cupp"
#: The tool name rows and records carry, and the name in the provenance label (``upstream:cupp@<version>``).
TOOL_NAME = "CUPP"
METHOD_TOOL = "cupp"
#: Where ``funsuite cupp`` writes in a sample's results tree when it is given a sample.
CUPP_DIR = "cupp"

# ---------------------------------------------------------------------------------------------
# Upstream pins (read on 2026-10-21 from the Zenodo records and the archive)
# ---------------------------------------------------------------------------------------------

#: Zenodo record 23248714 ("CUPP 2023 release", Kristian Barrett, published 2026-10-08, CC BY 4.0, supplement to
#: doi:10.1093/nar/gkad385) and its one file.
ZENODO_RECORD = "23248714"
ZENODO_DOI = "10.5281/zenodo.23248714"
ARCHIVE_NAME = "CUPP_2023.tar.gz"
ARCHIVE_URL = f"https://zenodo.org/api/records/{ZENODO_RECORD}/files/{ARCHIVE_NAME}/content"
#: ``(size in bytes, md5 Zenodo publishes, sha256 computed on the file downloaded on 2026-10-21)``.
ARCHIVE: tuple[int, str, str] = (
    373_084_597,
    "91ab072e9eebac0db6b69dbc67b98d64",
    "ff048c135a0a72c3cb187ec96ff4cee7efeff03efca4f890a47876d3684cd11f",
)
#: The version the binaries state (``cupp --version``: ``CUPP 4.0.0``; the table's ``# Version: 4.0.0``); the readme
#: calls the release 2.0.0 (module docstring).
CUPP_VERSION = "4.0.0"
#: The release of the library and meta files (the table's ``# Library file version`` / ``# Meta file version``).
LIBRARY_VERSION = "2023.1"

LIBRARY_FILE = "lib/2023_CUPP_lib_CUPPlibrary.lib"
META_FILE = "lib/2023_CUPP_lib_CUPPlibrary.meta"
#: The binary of each platform the archive has one for (``platform.system()``, ``platform.machine()``): x86_64 builds
#: only, so Apple silicon runs the macOS one under Rosetta 2 and linux-aarch64 has none.
BINARIES: dict[tuple[str, str], str] = {
    ("Darwin", "x86_64"): "bin/x86_64-apple-darwin/cupp",
    ("Darwin", "arm64"): "bin/x86_64-apple-darwin/cupp",
    ("Linux", "x86_64"): "bin/x86_64-unknown-linux-gnu/cupp",
}
#: The archive's members FunSuite installs: ``installed path -> (member, size in bytes, sha256)``. The Windows binary,
#: the reduced GH30/GH43/GH124 library and the examples are left in the archive.
INSTALLED_FILES: dict[str, tuple[str, int, str]] = {
    "bin/x86_64-apple-darwin/cupp": (
        "CUPP_2023/x86_64-apple-darwin/cupp",
        2_158_768,
        "86452d9398674bb507d04812f46bbc572049831a9565b95cd77f943142b0ec07",
    ),
    "bin/x86_64-unknown-linux-gnu/cupp": (
        "CUPP_2023/x86_64-unknown-linux-gnu/cupp",
        6_734_088,
        "9f24e07fd35d0437a291590c7a16ed4273758d6ce0f61d8d24664b8b076b3d8c",
    ),
    LIBRARY_FILE: (
        "CUPP_2023/lib/2023_CUPP_lib_CUPPlibrary.lib",
        1_773_329_978,
        "0b6549fcba5f1176ff7c31e152502414b037c114a491e67652244c6680bfdf21",
    ),
    META_FILE: (
        "CUPP_2023/lib/2023_CUPP_lib_CUPPlibrary.meta",
        910_236,
        "738da0bf08895b6b85b11622f0111563e81e78a1ca53771ff6ac17430f1f2d8b",
    ),
    "readme.md": ("CUPP_2023/readme.md", 25_131, "111a7fc9bef140e6eb234d2ba183bf9229c5a4d577a0349cbbb6aaa2f7087f05"),
    "LICENSE-MIT": ("CUPP_2023/LICENSE-MIT", 1_087, "ca89b8cda3151735307d86c96944b406081f7936717c35818a13e08d76df84ae"),
    "LICENSE-APACHE": ("CUPP_2023/LICENSE-APACHE", 11_359, "6c73f0ee3d5b5a23b1908e72c77e44c8757acdfc6891d6dd6ae594b447979181"),
    "LICENSE-MPL": ("CUPP_2023/LICENSE-MPL", 16_724, "4b89d4518bd135ab4ee154a7bce722246b57a98c3d7efc1a09409898160c2bd1"),
}
EXECUTABLES: frozenset[str] = frozenset(path for path in INSTALLED_FILES if path.startswith("bin/"))
MANIFEST_FILE = "funsuite_cupp_manifest.json"
#: The version of the manifest's layout and of the checks below.
INSTALLER_VERSION = "1"

SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
ROSETTA_HINT = "on Apple silicon install Rosetta 2 ('softwareupdate --install-rosetta')"


class CuppError(RuntimeError):
    """CUPP could not run or answered something FunSuite cannot read."""


# ---------------------------------------------------------------------------------------------
# Locations and the pre-flight
# ---------------------------------------------------------------------------------------------


def cupp_root() -> Path:
    """The installation (``FUNSUITE_CUPP_DIR``, else ``third_party/cupp``)."""
    return tool_asset_root(TOOL)


def platform_binary(system: str | None = None, machine: str | None = None) -> str | None:
    """The installed path of this platform's binary (:data:`BINARIES`), or ``None`` when upstream ships none."""
    return BINARIES.get((system or platform.system(), machine or platform.machine()))


def library_path(root: Path | None = None) -> Path:
    """The library file ``--library`` names (the meta file is found beside it by upstream)."""
    return (root or cupp_root()) / LIBRARY_FILE


def sha256_of(path: Path, chunk_size: int = 16 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def pinned_manifest() -> dict[str, Any]:
    """What the manifest of an installation made from these pins records."""
    size, md5, digest = ARCHIVE
    return {
        "installer_version": INSTALLER_VERSION,
        "cupp": CUPP_VERSION,
        "library_version": LIBRARY_VERSION,
        "zenodo_record": ZENODO_RECORD,
        "archive": {"name": ARCHIVE_NAME, "url": ARCHIVE_URL, "size": size, "md5": md5, "sha256": digest},
        "files": {path: {"member": member, "size": size_, "sha256": sha} for path, (member, size_, sha) in INSTALLED_FILES.items()},
    }


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes the installation in ``root`` not the one these pins make (empty: it is): the manifest's pins and every
    file at its pinned size. The sha256 are computed at setup only (1.8 GB)."""
    errors: list[str] = []
    expected = pinned_manifest()
    for key in ("installer_version", "cupp", "library_version", "zenodo_record", "archive", "files"):
        if manifest.get(key) != expected[key]:
            shown = "the files of INSTALLED_FILES" if key == "files" else expected[key]
            errors.append(f"{root} was installed for another {key.replace('_', ' ')} than this package pins ({shown})")
    for path, (_member, size, _digest) in INSTALLED_FILES.items():
        target = root / path
        if not target.is_file():
            errors.append(f"{target} is missing")
        elif target.stat().st_size != size:
            errors.append(f"{target} has {target.stat().st_size} bytes, not the pinned {size}")
    return errors


def asset_problems(root: Path | None = None) -> list[str]:
    """The installation problems the pre-flight reports (empty: CUPP is installed as pinned)."""
    root = root or cupp_root()
    manifest_file = root / MANIFEST_FILE
    if not manifest_file.is_file():
        return [f"CUPP is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    errors = manifest_problems(manifest, root)
    return ["; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}"] if errors else []


def binary_problem(root: Path | None = None, system: str | None = None, machine: str | None = None) -> str | None:
    """Why this platform's binary cannot be used (``None``: it can): no build for the platform, or not executable."""
    root = root or cupp_root()
    relative = platform_binary(system, machine)
    if relative is None:
        found = f"{system or platform.system()} {machine or platform.machine()}"
        return (
            f"CUPP has no binary for {found}: its 2023 release ships x86_64 builds for macOS and Linux only (Zenodo record "
            f"{ZENODO_RECORD}); {ROSETTA_HINT}."
        )
    binary = root / relative
    if not binary.is_file():
        return f"The CUPP binary {binary} is missing. {SETUP_HINT}{asset_root_hint(TOOL)}"
    if not os.access(binary, os.X_OK):
        return f"The CUPP binary {binary} is not executable. {SETUP_HINT}{asset_root_hint(TOOL)}"
    return None


def cupp_binary(root: Path | None = None) -> Path:
    """This platform's binary, or :class:`CuppError` saying why there is none."""
    root = root or cupp_root()
    problem = binary_problem(root)
    if problem:
        raise CuppError(problem)
    relative = platform_binary()
    assert relative is not None
    return root / relative


def cupp_version(binary: Path, limit: TimeLimit) -> str:
    """The version the binary states (``cupp --version`` prints ``CUPP 4.0.0``)."""
    try:
        result = run_process([str(binary), "--version"], limit=limit, capture_output=True, text=True)
    except OSError as exc:  # an x86_64 binary on Apple silicon without Rosetta 2: "Bad CPU type in executable"
        raise CuppError(
            f"The CUPP binary {binary} cannot be executed on this host ({platform.machine()}): {exc}. Upstream ships x86_64 "
            f"builds only: {ROSETTA_HINT}."
        ) from exc
    found = re.search(r"\bCUPP\s+(\S+)", f"{result.stdout}\n{result.stderr}", flags=re.IGNORECASE)
    if result.returncode != 0 or not found:
        detail = ((result.stderr or result.stdout or "").strip())[:200]
        raise CuppError(f"'cupp --version' of {binary} gave no version (exit {result.returncode}): {detail}")
    return found.group(1)


def check_cupp_health() -> dict[str, Any]:
    """Health record of the ``cupp`` tool id (the ``check_tool_health`` shape): the installation (:func:`asset_problems`)
    and this platform's binary, which must run and state :data:`CUPP_VERSION`. Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = cupp_root()
    problems = asset_problems(root)
    status["assets"]["cupp_library"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    problem = binary_problem(root)
    status["binaries"]["cupp"] = problem is None
    if problem:
        status["ready"] = False
        if not problems or platform_binary() is None:  # a missing installation is said once
            status["errors"].append(problem)
        return status
    try:
        version = cupp_version(cupp_binary(root), TimeLimit.probe(f"'cupp --version' of {root}"))
    except (CuppError, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["binaries"]["cupp"] = False
        status["errors"].append(str(exc))
        return status
    status["version"] = version
    if version != CUPP_VERSION:
        status["ready"] = False
        status["errors"].append(f"CUPP {version} in {root}, but {CUPP_VERSION} is pinned. {SETUP_HINT}")
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup --tools cupp)
# ---------------------------------------------------------------------------------------------


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _download_archive(target: Path, reporter: PipelineReporter | None = None) -> None:
    """Fetch the pinned archive through a ``.part`` file; refuse any size, md5 or sha256 but the pinned ones."""
    size, md5, digest = ARCHIVE
    manual = f"Download {ARCHIVE_URL} (sha256 {digest}) by hand to {target} and rerun 'funsuite setup --tools {TOOL}'."
    part = target.with_name(target.name + ".part")
    _say(f"{TOOL}: downloading {ARCHIVE_URL} ({size / 1e6:.0f} MB) -> {target}", reporter)
    try:
        request = urllib.request.Request(ARCHIVE_URL, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=120) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise CuppError(f"Failed to download {ARCHIVE_URL}: {exc}. {manual}") from exc
    problem = archive_problem(part)
    if problem:
        part.unlink()
        raise CuppError(f"The download of {ARCHIVE_URL} has {problem}; it was deleted and nothing was installed. {manual}")
    os.replace(part, target)


def archive_problem(path: Path) -> str | None:
    """``None`` when ``path`` is the pinned archive (size, Zenodo's md5, the pinned sha256), else what differs."""
    size, md5, digest = ARCHIVE
    if path.stat().st_size != size:
        return f"{path.stat().st_size} bytes, not the pinned {size}"
    found_md5 = hashlib.md5()  # the checksum Zenodo publishes for the record: integrity, not security
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            found_md5.update(chunk)
    if found_md5.hexdigest() != md5:
        return f"md5 {found_md5.hexdigest()}, not the one Zenodo publishes ({md5})"
    found = sha256_of(path)
    if found != digest:
        return f"sha256 {found}, not the pinned {digest}"
    return None


def extract_files(archive: Path, root: Path, reporter: PipelineReporter | None = None) -> dict[str, dict[str, Any]]:
    """Copy the members of :data:`INSTALLED_FILES` out of ``archive`` into ``root``, each through a ``.part`` file and
    checked against its pinned size and sha256 (a member that is missing, not a regular file or different fails the
    setup and leaves nothing of it). Members are read by name: no path of the archive is ever written."""
    checked: dict[str, dict[str, Any]] = {}
    with tarfile.open(archive, "r:gz") as tar:
        members = {member.name: member for member in tar.getmembers()}
        for path, (name, size, digest) in INSTALLED_FILES.items():
            member = members.get(name)
            if member is None or not member.isfile():
                raise CuppError(f"{archive} holds no regular file {name}: it is not the pinned release. {SETUP_HINT}")
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            source = tar.extractfile(member)
            assert source is not None
            with source, part.open("wb") as out:
                shutil.copyfileobj(source, out, length=8 * 1024 * 1024)
            found_size = part.stat().st_size
            found = sha256_of(part) if found_size == size else None
            if found != digest:
                part.unlink()
                what = f"sha256 {found}" if found is not None else f"{found_size} bytes"
                raise CuppError(f"{name} of {archive} has {what}, not the pinned {digest if found is not None else size}")
            os.chmod(part, 0o755 if path in EXECUTABLES else 0o644)
            os.replace(part, target)
            _say(f"{path}: {size} bytes, sha256 {digest[:12]}... as pinned", reporter)
            checked[path] = {"member": name, "size": size, "sha256": digest}
    return checked


def bootstrap_cupp(reporter: PipelineReporter | None = None, root: Path | None = None) -> Path:
    """``funsuite setup --tools cupp``: download the pinned archive of Zenodo record :data:`ZENODO_RECORD`, check it,
    install the files of :data:`INSTALLED_FILES`, remove the archive and write the manifest. An installation that is
    already complete for these pins is kept."""
    root = root or cupp_root()
    if not asset_problems(root):
        _say(f"{TOOL}: CUPP {CUPP_VERSION} with the library {LIBRARY_VERSION} present in {root}", reporter)
        return root
    root.mkdir(parents=True, exist_ok=True)
    (root / MANIFEST_FILE).unlink(missing_ok=True)
    archive = root / ARCHIVE_NAME
    if not (archive.is_file() and archive_problem(archive) is None):
        archive.unlink(missing_ok=True)
        _download_archive(archive, reporter)
    files = extract_files(archive, root, reporter)
    archive.unlink()
    manifest = {**pinned_manifest(), "files": files}
    part = root / f".{MANIFEST_FILE}.part"
    part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, root / MANIFEST_FILE)
    _say(
        f"{TOOL}: CUPP {CUPP_VERSION} (Zenodo record {ZENODO_RECORD}, CC BY 4.0) with the library {LIBRARY_VERSION} "
        f"installed in {root} ({sum(size for _m, size, _d in INSTALLED_FILES.values()) / 1e9:.1f} GB)",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------------------------

#: The input file a run writes and the table and log ``cupp`` writes beside it in ``--cwd`` (``<query>.tsv``,
#: ``<query>.log``: the readme's "Output", ``--output TABS`` leaves out the annotated FASTA).
QUERY_FILE = "query.faa"
TABLE_FILE = f"{QUERY_FILE}.tsv"
LOG_FILE = f"{QUERY_FILE}.log"
#: The table's columns (the readme's "TSV" section; the header line starts with ``#``).
COLUMNS: tuple[str, ...] = (
    "Significant",
    "Accession",
    "Family",
    "CUPP_Group",
    "CUPP_Branch",
    "Score",
    "EC_Best",
    "SubFamily_Best",
    "Start",
    "End",
    "Coverage",
    "Protein_Length",
    "EC_Full",
    "SubFamily_Full",
)
#: The mark the readme gives an annotation (and its group, EC or subfamily) whose score does not pass
#: ``--cuppconfidence`` / ``--subfamilyconfidence``.
NOT_SIGNIFICANT = "!"


def options() -> dict[str, Any]:
    """The options of every run: ``TOOL_DEFAULTS["cupp"]`` (a constant of the code: upstream's defaults written out)."""
    return dict(TOOL_DEFAULTS["cupp"])


def option_arguments(settings: Mapping[str, Any] | None = None) -> list[str]:
    """The options as ``cupp`` arguments (each a flag of the pinned 4.0.0 command, ``cupp --help``)."""
    s = dict(options() if settings is None else settings)
    return [
        "--eratio", f"{float(s['eratio']):g}",
        "--posthreshold", f"{float(s['posthreshold']):g}",
        "--domainmin", str(int(s["domainmin"])),
        "--overlap", f"{float(s['overlap']):g}",
        "--cratio", f"{float(s['cratio']):g}",
        "--cuppconfidence", f"{float(s['cuppconfidence']):g}",
        "--subfamilyconfidence", f"{float(s['subfamilyconfidence']):g}",
        "--output", str(s["output"]),
    ]  # fmt: skip


def cupp_command(binary: str | Path, query: str | Path, out_dir: str | Path, library: str | Path, cpus: int) -> list[str]:
    """``cupp`` on a protein FASTA, writing its table and log to ``out_dir`` (``--cwd``)."""
    return [
        str(binary),
        "--query", str(query),
        "--library", str(library),
        "--cwd", str(out_dir),
        *option_arguments(),
        "--nproc", str(max(1, int(cpus))),
    ]  # fmt: skip


def display_command(cpus: int) -> list[str]:
    """A run's command line as a record shows it: the installation and the run's files under placeholders."""
    return cupp_command("cupp", f"<chunk>/{QUERY_FILE}", "<chunk>", f"<cupp>/{LIBRARY_FILE}", cpus)


def _split(value: str) -> tuple[tuple[str, ...], bool]:
    """A ``-``-joined field of the table (readme: "If a CUPP Group contains more than one EC number or SubFamily in
    either the Best or All columns, then these are separated by a '-'") as its values, and whether upstream marked it
    ``!``. A ``-`` is a separator only before a letter (``GH43:3.2.1.37-GH43:3.2.1.55``), so an EC number's own ``-``
    stays in it. Each value keeps upstream's spelling (``GH18:3.2.1.14``, ``GH16_18``, ``Unk``)."""
    text = value.strip()
    marked = False
    parts: list[str] = []
    for part in re.split(r"-(?=[A-Za-z!])", text) if text else []:
        part = part.strip()
        if part.startswith(NOT_SIGNIFICANT):
            marked = True
            part = part[len(NOT_SIGNIFICANT) :]
        if part:
            parts.append(part)
    return tuple(parts), marked


@dataclass(frozen=True)
class CuppLine:
    """One line of the table: one CUPP group annotation of a domain of a protein (readme, "TSV"). Positions are on the
    protein, 1-based inclusive (the readme's example: the domain of AAU40201.1 is 49..326 of its 328 residues, the
    capitals of the annotated FASTA). ``significant`` is upstream's own mark (``Significant`` empty); ``below`` names
    the columns upstream prefixed with ``!`` (a group, EC or subfamily under its confidence threshold)."""

    query: str
    significant: bool
    family: str
    group: str
    branch: str
    score: float
    ec_best: tuple[str, ...]
    subfamily_best: tuple[str, ...]
    start: int
    end: int
    covered: int
    length: int
    ec_full: tuple[str, ...]
    subfamily_full: tuple[str, ...]
    below: tuple[str, ...] = ()


@dataclass(frozen=True)
class CuppTable:
    """What one table states: the program's and the library's versions (its ``#`` lines) and its lines."""

    version: str
    library_version: str
    meta_version: str
    lines: tuple[CuppLine, ...]


def _int(value: str, what: str, path: Path) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise CuppError(f"{path}: {what} {value!r} is not a whole number") from exc


def read_table(path: Path) -> CuppTable:
    """``<query>.tsv``: the ``#`` lines with the versions, the column header (checked against :data:`COLUMNS`) and one
    line per annotation."""
    if not path.is_file():
        raise CuppError(f"CUPP wrote no {path.name} in {path.parent}")
    versions: dict[str, str] = {}
    header: tuple[str, ...] | None = None
    lines: list[CuppLine] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        if raw.startswith("#"):
            found = re.match(r"#\s*(Version|Library file version|Meta file version):\s*(\S+)", raw)
            if found:
                versions[found.group(1)] = found.group(2)
            elif raw.startswith("#Significant"):
                header = tuple(raw[1:].split("\t"))
            continue
        if header is None:
            raise CuppError(f"{path}: an annotation line before the column header")
        parts = raw.split("\t")
        if len(parts) != len(COLUMNS):
            raise CuppError(f"{path}: a line of {len(parts)} columns where {len(COLUMNS)} are expected: {parts[:3]!r}")
        row = dict(zip(COLUMNS, parts, strict=True))
        below: list[str] = []
        group = row["CUPP_Group"].strip()
        if group.startswith(NOT_SIGNIFICANT):
            group = group[len(NOT_SIGNIFICANT) :]
            below.append("CUPP_Group")
        fields: dict[str, tuple[str, ...]] = {}
        for column in ("EC_Best", "SubFamily_Best", "EC_Full", "SubFamily_Full"):
            fields[column], marked = _split(row[column])
            if marked:
                below.append(column)
        mark = row["Significant"].strip()
        if mark not in ("", NOT_SIGNIFICANT):
            raise CuppError(f"{path}: Significant {mark!r} is neither empty nor {NOT_SIGNIFICANT!r}")
        try:
            score = float(row["Score"])
        except ValueError as exc:
            raise CuppError(f"{path}: Score {row['Score']!r} is not a number") from exc
        start, end = _int(row["Start"], "Start", path), _int(row["End"], "End", path)
        if not 1 <= start <= end:
            raise CuppError(f"{path}: the domain {start}..{end} of {row['Accession']} is not a 1-based range")
        lines.append(
            CuppLine(
                query=row["Accession"],
                significant=mark == "",
                family=row["Family"].strip(),
                group=group,
                branch=row["CUPP_Branch"].strip(),
                score=score,
                ec_best=fields["EC_Best"],
                subfamily_best=fields["SubFamily_Best"],
                start=start,
                end=end,
                covered=_int(row["Coverage"], "Coverage", path),
                length=_int(row["Protein_Length"], "Protein_Length", path),
                ec_full=fields["EC_Full"],
                subfamily_full=fields["SubFamily_Full"],
                below=tuple(below),
            )
        )
    if header != COLUMNS:
        raise CuppError(f"{path}: the column header {header!r} is not CUPP {CUPP_VERSION}'s ({len(COLUMNS)} columns)")
    missing = [name for name in ("Version", "Library file version", "Meta file version") if name not in versions]
    if missing:
        raise CuppError(f"{path}: no '# {missing[0]}:' line (CUPP {CUPP_VERSION} writes three version lines)")
    return CuppTable(
        version=versions["Version"],
        library_version=versions["Library file version"],
        meta_version=versions["Meta file version"],
        lines=tuple(lines),
    )


@dataclass(frozen=True)
class CuppRun:
    """What one run read back: its table (lines by protein) and the command."""

    table: CuppTable
    by_query: dict[str, list[CuppLine]]
    command: list[str]


def run_cupp(proteins: Sequence[tuple[str, str]], workdir: Path, cpus: int, limit: TimeLimit, root: Path | None = None) -> CuppRun:
    """Run ``cupp`` on ``proteins`` (``(query id, sequence)``, the id a single word): its table and log are written to
    ``workdir``, the query FASTA to a directory beside it that is removed afterwards. Raises on any failure, on a table
    whose versions are not the pinned ones and on a line about a protein this run did not ask about."""
    root = root or cupp_root()
    problems = asset_problems(root)
    if problems:
        raise CuppError(problems[0])
    binary = cupp_binary(root)
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix=".cupp-", dir=workdir.parent) as tmp:
        query = Path(tmp) / QUERY_FILE
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        command = cupp_command(binary, query, workdir, library_path(root), cpus)
        try:
            result = run_process(command, limit=limit, capture_output=True, text=True, cwd=tmp)
        except OSError as exc:
            raise CuppError(f"The CUPP binary {binary} cannot be executed here ({platform.machine()}): {exc}; {ROSETTA_HINT}.") from exc
    if result.returncode != 0:
        tail = "\n".join(((result.stdout or "") + "\n" + (result.stderr or "")).strip().splitlines()[-12:])
        raise CuppError(f"CUPP failed (exit {result.returncode}): {tail}")
    table = read_table(workdir / TABLE_FILE)
    if (table.version, table.library_version, table.meta_version) != (CUPP_VERSION, LIBRARY_VERSION, LIBRARY_VERSION):
        raise CuppError(
            f"{workdir / TABLE_FILE} states CUPP {table.version} with the library {table.library_version} and meta "
            f"{table.meta_version}, not the pinned {CUPP_VERSION} / {LIBRARY_VERSION}"
        )
    wanted = {name for name, _ in proteins}
    by_query: dict[str, list[CuppLine]] = {}
    for line in table.lines:
        if line.query not in wanted:
            raise CuppError(f"CUPP named the protein {line.query!r}, which this run did not ask about")
        by_query.setdefault(line.query, []).append(line)
    return CuppRun(table=table, by_query=by_query, command=display_command(cpus))
