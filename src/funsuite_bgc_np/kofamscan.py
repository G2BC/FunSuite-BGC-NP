"""KofamScan with the KOfam profile HMMs: the helper environment, the KOfam release ``funsuite setup`` installs, the
pre-flight and the run (T492; spec ``docs/bgc_annotate.md`` §3-§5, §8, §9 and §27).

KofamScan (https://github.com/takaram/kofam_scan, tag ``v1.3.0`` of 2020-05-17 = commit ``62cee39``, the newest tag on
2026-10-28; MIT per its ``LICENSE.txt``) assigns KEGG orthologs (KO) to protein sequences: it runs HMMER's ``hmmsearch`` of every
KOfam profile (one per KO, 28,000 of them) against the proteins through GNU parallel and marks a hit ``*`` (assigned) when
its score reaches the KO's **own** threshold, the one KOfam derives for each profile from its F-measure (``ko_list``). That
KO-specific, adaptive threshold is what eggNOG-mapper's orthology transfer lacks (R. edulis audit §13: 234 of 251 pathway- or
compound-specific KOs that only eggNOG gave had no support). The conda env ``funsuite-kofamscan``
(``workflow/envs/kofamscan.yaml``) holds bioconda's noarch ``kofamscan`` 1.3.0 with HMMER 3.4, Ruby 3.4.8 and GNU parallel.

* **Setup** (:func:`bootstrap_kofamscan`, ``funsuite setup --tools kofamscan``) downloads the two files of one dated KOfam release
  (:data:`DATABASE_RELEASE`, the ``archives/`` directory of https://www.genome.jp/ftp/db/kofam/: the top-level files are
  replaced every month and so cannot be pinned), each checked against its pinned size and sha256 (:data:`ARCHIVES`; GenomeNet
  publishes no checksum), unpacks the profiles into ``profiles/`` and ``ko_list.gz`` into ``ko_list`` in the asset root
  ``FUNSUITE_KOFAMSCAN_DIR`` (default ``third_party/kofamscan``), removes the archives and writes
  ``funsuite_kofamscan_manifest.json`` last. An interrupted download resumes (``.part`` file, ``Range``). **Licence:** the
  KofamScan code is MIT; the KOfam files are KEGG data, copyrighted by Kanehisa Laboratories, and GenomeNet states that
  commercial users must obtain authorization from KEGG (its KOfam ``README``, https://www.kegg.jp/kegg/legal.html): setup says so
  before it downloads, ``docs/third_party_licenses.md`` and ``NOTICE`` record it, and whoever downloads them follows KEGG's terms.
  FunSuite never redistributes the files.
* **Pre-flight** (:func:`check_kofamscan_health`): the env's ``exec_annotation``, ``hmmsearch``, ``ruby`` and ``parallel``
  (KofamScan :data:`KOFAMSCAN_VERSION`, HMMER :data:`HMMER_VERSION`, Ruby :data:`RUBY_VERSION` and GNU parallel
  :data:`PARALLEL_VERSION` as the programs state them) and an installation whose manifest records these pins, ``ko_list`` at
  its pinned size and sha256 and the profile directory with the pinned names and sizes. Nothing is downloaded.
* **Run** (:func:`run_exec_annotation`): ``exec_annotation -f detail-tsv`` of every profile (``-p <root>/profiles``) on a protein
  FASTA, KofamScan's own defaults (no ``-E``, no ``-T``, ``hmmsearch -T 0``: every hit with a score of at least 0 is listed, the
  assigned ones marked ``*``). Offline: KofamScan has no network code. The temporary directory (28,000 ``hmmsearch`` tables) is
  removed after the run and only the detail table is kept.
  :func:`read_detail` reads it.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import tarfile
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .defaults import TOOL_DEFAULTS
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_process
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_KOFAMSCAN_DIR``).
TOOL = "kofamscan"
#: The tool name rows and records carry, and the name in the provenance label (``upstream:kofamscan@<version>``).
TOOL_NAME = "kofamscan"
METHOD_TOOL = "kofamscan"
#: Where ``funsuite kofamscan`` writes in a sample's results tree when it is given a sample.
KOFAMSCAN_DIR = "kofamscan"

KOFAMSCAN_ENV_VAR = "FUNSUITE_KOFAMSCAN_ENV"
KOFAMSCAN_ENV_FILE = "workflow/envs/kofamscan.yaml"
KOFAMSCAN_ENV_NAME = "funsuite-kofamscan"

# ---------------------------------------------------------------------------------------------
# Upstream pins (read on 2026-10-28 from the GitHub API, bioconda, conda-forge and the KOfam directory listing)
# ---------------------------------------------------------------------------------------------

KOFAMSCAN_REPO_URL = "https://github.com/takaram/kofam_scan"
#: The newest tag (``v1.3.0``, 2020-05-17; ``master`` was ahead on 2026-10-28 by a README-only commit), its commit, and the
#: versions of its env file: HMMER the newest release (3.4, 2023-08), Ruby the 3.4 series (KofamScan's ``.ruby-version`` says
#: 2.4.1 and its code needs 2.4 or later; Ruby 4 is not what it was written for) and GNU parallel the newest conda-forge
#: release.
KOFAMSCAN_VERSION = "1.3.0"
KOFAMSCAN_TAG = "v1.3.0"
KOFAMSCAN_COMMIT = "62cee3943aa28b96f498150f5e0bb2d7c498e648"
HMMER_VERSION = "3.4"
RUBY_VERSION = "3.4.8"
PARALLEL_VERSION = "20260922"

#: The KOfam release: the dated directory of https://www.genome.jp/ftp/db/kofam/archives/ that was the newest on 2026-10-28
#: (published 2026-10-27; its files date from 2026-09-24 and 2026-09-29). The files at the top of ``/ftp/db/kofam/`` are the
#: next release (``ko_list.gz`` of 2026-10-26, ``profiles.tar.gz`` of 2026-10-27) and move every month; an archive directory
#: does not.
DATABASE_RELEASE = "2026-09-01"
DATABASE_URL = f"https://www.genome.jp/ftp/db/kofam/archives/{DATABASE_RELEASE}"
DATABASE_NAME = "KOfam"
#: The two downloads: ``name -> (size in bytes, sha256)``. The sizes are the server's ``Content-Length``; the sha256 are
#: FunSuite's of the files downloaded on 2026-10-28 (GenomeNet publishes none).
ARCHIVES: dict[str, tuple[int, str]] = {
    "profiles.tar.gz": (1_565_093_840, "6f5e69cd2c7811ad0eb6f4dc5cec603f4c6c7034c4321ba21ac84b68a7825a59"),
    "ko_list.gz": (915_450, "4131a8aebc7e68f9a03939bdd575d3cee58c2b42135b1893828270bb179fca01"),
}
PROFILES_ARCHIVE = "profiles.tar.gz"
KO_LIST_ARCHIVE = "ko_list.gz"
#: What setup unpacks them into, relative to the asset root: the directory of ``K*.hmm`` profiles (and the ``.hal`` lists of
#: profiles upstream ships beside them) and the tab-separated ``ko_list``.
PROFILES_DIR = "profiles"
KO_LIST = "ko_list"
#: The unpacked ``ko_list``: size and sha256 (28,453 KOs: 17,890 with a full-sequence and 8,697 with a domain score, 1,866 with
#: no threshold).
KO_LIST_SIZE = 2_882_087
KO_LIST_SHA256 = "cc0faba048e3d8038688617f898880d50b7c76cb2fe1ce82ace59850a6929307"
#: The profile directory as the pre-flight can check it without reading 7 GB: the number of ``*.hmm`` files and the sha256 of
#: the sorted lines ``<name>\t<size>`` of every file in it (``PROFILES_LISTING_SHA256``), pinned from the unpacked archive.
PROFILE_COUNT = 27_930
PROFILES_LISTING_SHA256 = "5c4455ba76ef9158ca4b3b6bf2ad9c3957fb0ca2b5cecf73d8c8dfcd86639aae"

MANIFEST_FILE = "funsuite_kofamscan_manifest.json"
#: The version of the manifest's layout and of the checks below.
INSTALLER_VERSION = "1"

LICENCE_NOTICE = (
    "KofamScan's source is MIT-licensed; the KOfam profiles and ko_list are KEGG data, copyrighted by Kanehisa Laboratories "
    "(https://www.kegg.jp/kegg/legal.html): academic users may use them freely, commercial users must obtain authorization "
    "from KEGG. FunSuite downloads them from GenomeNet for your use and never redistributes them."
)

SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {KOFAMSCAN_ENV_FILE} (conda env '{KOFAMSCAN_ENV_NAME}') and stores "
    f"{KOFAMSCAN_ENV_VAR} in the funsuite environments; otherwise point {KOFAMSCAN_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)

#: The programs the env's ``bin/`` must hold: KofamScan's script, HMMER's ``hmmsearch``, the Ruby it runs on and GNU parallel.
ENV_PROGRAMS: tuple[str, ...] = ("exec_annotation", "hmmsearch", "ruby", "parallel")


class KofamscanError(RuntimeError):
    """KofamScan could not run or answered something FunSuite cannot read."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def kofamscan_root() -> Path:
    """The KOfam directory (``FUNSUITE_KOFAMSCAN_DIR``, else ``third_party/kofamscan``)."""
    return tool_asset_root(TOOL)


def kofamscan_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_KOFAMSCAN_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(KOFAMSCAN_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): unset, or a program missing."""
    bin_dir = kofamscan_env_bin()
    if bin_dir is None:
        return f"The KofamScan environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(KOFAMSCAN_ENV_VAR)}"
    missing = [name for name in ENV_PROGRAMS if not (bin_dir / name).is_file()]
    if missing:
        return f"{KOFAMSCAN_ENV_VAR} names {bin_dir}, which lacks {', '.join(missing)}: {HELPER_ENV_HINT}."
    return None


def _env_or_raise() -> Path:
    problem = env_problem()
    if problem:
        raise KofamscanError(problem)
    bin_dir = kofamscan_env_bin()
    assert bin_dir is not None
    return bin_dir


def run_environment(bin_dir: Path, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a KofamScan process: its env's ``bin/`` first on ``PATH`` (``exec_annotation`` is
    ``#!/usr/bin/env ruby`` and starts ``hmmsearch`` and ``parallel`` by name), without ``PYTHONPATH`` / ``PYTHONHOME``."""
    return tool_subprocess_env(bin_dir, base)


# ---------------------------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------------------------


def _first_match(command: Sequence[str | Path], pattern: str, what: str, bin_dir: Path, limit: TimeLimit) -> str:
    result = run_process([str(part) for part in command], limit=limit, capture_output=True, text=True, env=run_environment(bin_dir))
    found = re.search(pattern, f"{result.stdout}\n{result.stderr}")
    if not found:
        raise KofamscanError(f"'{' '.join(str(part) for part in command[-2:])}' of {bin_dir} gave no {what} (exit {result.returncode})")
    return found.group(1)


def kofamscan_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The KofamScan version as the installed script states it (``exec_annotation --version`` prints ``exec_annotation 1.3.0``)."""
    return _first_match([bin_dir / "exec_annotation", "--version"], r"exec_annotation\s+(\S+)", "version", bin_dir, limit)


def hmmer_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The HMMER of the env, as ``hmmsearch -h`` prints it (``# HMMER 3.4 (Aug 2023); ...`` -> ``3.4``)."""
    return _first_match([bin_dir / "hmmsearch", "-h"], r"# HMMER\s+(\S+)", "HMMER version", bin_dir, limit)


def ruby_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The Ruby of the env, as ``ruby --version`` prints it (``ruby 3.4.8 (2025-12-17 ...)`` -> ``3.4.8``)."""
    return _first_match([bin_dir / "ruby", "--version"], r"ruby\s+(\S+)", "Ruby version", bin_dir, limit)


def parallel_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The GNU parallel of the env, as ``parallel --version`` prints it (``GNU parallel 20260922`` -> ``20260922``)."""
    return _first_match([bin_dir / "parallel", "--version"], r"GNU parallel\s+(\S+)", "GNU parallel version", bin_dir, limit)


# ---------------------------------------------------------------------------------------------
# The installation and its pre-flight
# ---------------------------------------------------------------------------------------------


def sha256_of(path: Path, chunk_size: int = 16 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def profiles_listing(directory: Path) -> tuple[int, str]:
    """``(number of *.hmm files, sha256 of the sorted ``<name>\\t<size>`` lines of every file)`` of a profile directory: a
    stat of each file, never a read of the 7 GB, so the pre-flight can check the installation on every run."""
    lines: list[str] = []
    hmm = 0
    with os.scandir(directory) as entries:
        for entry in entries:
            if not entry.is_file():
                continue
            lines.append(f"{entry.name}\t{entry.stat().st_size}")
            hmm += entry.name.endswith(".hmm")
    digest = hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()
    return hmm, digest


def pinned_manifest() -> dict[str, Any]:
    """What the manifest of an installation made from these pins records."""
    return {
        "installer_version": INSTALLER_VERSION,
        "kofamscan": KOFAMSCAN_VERSION,
        "database_release": DATABASE_RELEASE,
        "database_url": DATABASE_URL,
        "archives": {name: {"size": size, "sha256": digest} for name, (size, digest) in ARCHIVES.items()},
        "ko_list": {"size": KO_LIST_SIZE, "sha256": KO_LIST_SHA256},
        "profiles": {"hmm_files": PROFILE_COUNT, "listing_sha256": PROFILES_LISTING_SHA256},
    }


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes the installation in ``root`` not the one these pins make (empty: it is): the manifest's pins, ``ko_list`` at
    its pinned size and sha256 and the profile directory with the pinned names and sizes."""
    errors: list[str] = []
    expected = pinned_manifest()
    for key in ("installer_version", "kofamscan", "database_release", "database_url", "archives", "ko_list", "profiles"):
        if manifest.get(key) != expected[key]:
            shown = {"archives": "the archives of ARCHIVES", "ko_list": "the ko_list of KO_LIST_SHA256", "profiles": "the profiles of PROFILES_LISTING_SHA256"}.get(key, expected[key])
            errors.append(f"{root} was installed for another {key.replace('_', ' ')} than this package pins ({shown})")
    ko_list = root / KO_LIST
    if not ko_list.is_file():
        errors.append(f"{ko_list} is missing")
    elif ko_list.stat().st_size != KO_LIST_SIZE or sha256_of(ko_list) != KO_LIST_SHA256:
        errors.append(f"{ko_list} is not the pinned ko_list of KOfam {DATABASE_RELEASE} ({KO_LIST_SIZE} bytes, sha256 {KO_LIST_SHA256[:12]}...)")
    profiles = root / PROFILES_DIR
    if not profiles.is_dir():
        errors.append(f"{profiles} is missing")
    else:
        count, listing = profiles_listing(profiles)
        if count != PROFILE_COUNT or listing != PROFILES_LISTING_SHA256:
            errors.append(
                f"{profiles} holds {count} profiles, not the pinned {PROFILE_COUNT} (or their names and sizes differ from KOfam {DATABASE_RELEASE}'s)"
            )
    return errors


def asset_problems(root: Path | None = None) -> list[str]:
    """The database problems the pre-flight reports (empty: the KOfam files are ready)."""
    root = root or kofamscan_root()
    manifest_file = root / MANIFEST_FILE
    if not manifest_file.is_file():
        return [f"The KOfam profiles are not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    errors = manifest_problems(manifest, root)
    return ["; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}"] if errors else []


def check_kofamscan_health() -> dict[str, Any]:
    """Health record of the ``kofamscan`` tool id (the ``check_tool_health`` shape): the helper env (``exec_annotation``,
    ``hmmsearch``, ``ruby`` and ``parallel`` in its ``bin/``, each at its pinned version) and the installed KOfam files
    (:func:`asset_problems`). Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = asset_problems()
    status["assets"]["kofam_profiles"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)

    bin_dir = kofamscan_env_bin()
    if bin_dir is None:
        status["ready"] = False
        for name in ENV_PROGRAMS:
            status["binaries"][name] = False
        status["errors"].append(f"KofamScan helper environment not configured: {HELPER_ENV_HINT}.{unset_variable_note(KOFAMSCAN_ENV_VAR)}")
        return status
    for name in ENV_PROGRAMS:
        found = (bin_dir / name).is_file() and os.access(bin_dir / name, os.X_OK)
        status["binaries"][name] = found
        if not found:
            status["ready"] = False
            status["errors"].append(f"'{name}' not found in {bin_dir}: {HELPER_ENV_HINT}.")
    if not all(status["binaries"].values()):
        return status
    versions: dict[str, str | None] = {}
    for label, reader, pinned in (
        ("KofamScan", kofamscan_version, KOFAMSCAN_VERSION),
        ("HMMER", hmmer_version, HMMER_VERSION),
        ("Ruby", ruby_version, RUBY_VERSION),
        ("GNU parallel", parallel_version, PARALLEL_VERSION),
    ):
        try:
            found_version: str | None = reader(bin_dir, TimeLimit.probe(f"the {label} version probe of {bin_dir}"))
        except (KofamscanError, OSError, ToolTimeoutError) as exc:
            found_version = None
            status["errors"].append(str(exc))
            status["ready"] = False
        versions[label] = found_version
        if found_version is not None and found_version != pinned:
            status["ready"] = False
            status["errors"].append(
                f"{label} {found_version} in {bin_dir}, but {pinned} is pinned (KofamScan {KOFAMSCAN_TAG}). "
                f"Recreate the environment from {KOFAMSCAN_ENV_FILE}; nothing is installed at run time."
            )
    status["version"] = versions.get("KofamScan")
    status["versions"] = versions
    return status


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


#: ``urlopen``-shaped callable: ``(request, timeout) -> response``; the setup passes the real one, a test its own.
Opener = Callable[..., Any]


def archive_problem(path: Path, name: str) -> str | None:
    """``None`` when ``path`` is the pinned archive ``name`` (size and sha256), else what differs."""
    size, digest = ARCHIVES[name]
    if path.stat().st_size != size:
        return f"{path.stat().st_size} bytes, not the pinned {size}"
    found = sha256_of(path)
    if found != digest:
        return f"sha256 {found}, not the pinned {digest}"
    return None


def download_archive(name: str, target: Path, reporter: PipelineReporter | None = None, opener: Opener | None = None) -> None:
    """Fetch the pinned archive ``name`` of :data:`DATABASE_URL` through ``<target>.part``, resuming a partial file with an HTTP
    ``Range`` request, and refuse any size or sha256 but the pinned ones (the file is then deleted)."""
    size, digest = ARCHIVES[name]
    url = f"{DATABASE_URL}/{name}"
    manual = f"Download {url} (sha256 {digest}) by hand to {target} and rerun 'funsuite setup --tools {TOOL}'."
    part = target.with_name(target.name + ".part")
    opener = opener or urllib.request.urlopen
    have = part.stat().st_size if part.is_file() else 0
    if have > size:
        part.unlink()
        have = 0
    _say(f"{TOOL}: downloading {url} ({size / 1e6:.0f} MB{f', resuming at {have / 1e6:.0f} MB' if have else ''}) -> {target}", reporter)
    try:
        if have < size:
            headers = {"User-Agent": "FunSuite-BGC-NP"}
            if have:
                headers["Range"] = f"bytes={have}-"
            with opener(urllib.request.Request(url, headers=headers), timeout=120) as response:
                status = getattr(response, "status", 200)
                if have and status != 206:  # the server ignored the Range header: start again from the beginning
                    have = 0
                with part.open("ab" if have else "wb") as out:
                    shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except (OSError, urllib.error.URLError) as exc:  # the partial file stays: the next setup resumes it
        raise KofamscanError(f"Failed to download {url}: {exc}. {manual}") from exc
    problem = archive_problem(part, name) if part.is_file() else "no file"
    if problem:
        part.unlink(missing_ok=True)
        raise KofamscanError(f"The download of {url} has {problem}; it was deleted and nothing was installed. {manual}")
    os.replace(part, target)


def unpack_profiles(archive: Path, root: Path, reporter: PipelineReporter | None = None) -> Path:
    """Unpack the profile archive into ``<root>/profiles/`` through ``.profiles.part/``. Only regular files and directories under
    a top-level ``profiles/`` are accepted; any other member, an absolute path or a ``..`` is refused and nothing is installed."""
    target = root / PROFILES_DIR
    stage = root / ".profiles.part"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    count = 0
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                parts = Path(member.name).parts
                if member.name.startswith("/") or ".." in parts or not parts or parts[0] != PROFILES_DIR:
                    raise KofamscanError(f"{archive} holds {member.name!r}, which is not under {PROFILES_DIR}/: it is not the pinned release")
                if member.isdir():
                    (stage / Path(*parts)).mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    raise KofamscanError(f"{archive} holds {member.name!r}, which is not a regular file: it is not the pinned release")
                destination = stage / Path(*parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                assert source is not None
                with source, destination.open("wb") as out:
                    shutil.copyfileobj(source, out, length=8 * 1024 * 1024)
                count += 1
    except (tarfile.TarError, OSError, KofamscanError):
        shutil.rmtree(stage, ignore_errors=True)
        raise
    if target.exists():
        shutil.rmtree(target)
    os.replace(stage / PROFILES_DIR, target)
    shutil.rmtree(stage, ignore_errors=True)
    _say(f"{PROFILES_DIR}/: {count} files unpacked from {archive.name}", reporter)
    return target


def unpack_ko_list(archive: Path, root: Path, reporter: PipelineReporter | None = None) -> Path:
    """Unpack ``ko_list.gz`` into ``<root>/ko_list`` through a ``.part`` file and check its pinned size and sha256."""
    target = root / KO_LIST
    part = target.with_name(target.name + ".part")
    with gzip.open(archive, "rb") as source, part.open("wb") as out:
        shutil.copyfileobj(source, out, length=8 * 1024 * 1024)
    if part.stat().st_size != KO_LIST_SIZE or sha256_of(part) != KO_LIST_SHA256:
        part.unlink()
        raise KofamscanError(f"{archive} does not unpack to the pinned ko_list ({KO_LIST_SIZE} bytes, sha256 {KO_LIST_SHA256})")
    os.replace(part, target)
    _say(f"{KO_LIST}: {KO_LIST_SIZE} bytes, sha256 {KO_LIST_SHA256[:12]}... as pinned", reporter)
    return target


def bootstrap_kofamscan(reporter: PipelineReporter | None = None, opener: Opener | None = None) -> Path:
    """``funsuite setup --tools kofamscan``: download the two files of KOfam :data:`DATABASE_RELEASE`, check each against its
    pin, unpack the profiles and ``ko_list``, remove the archives and write the manifest. An installation that is already
    complete for these pins is kept; an archive that is already there and matches its pin is not downloaded again."""
    root = kofamscan_root()
    if not asset_problems(root):
        _say(f"{TOOL}: KOfam {DATABASE_RELEASE} present in {root}", reporter)
        return root
    root.mkdir(parents=True, exist_ok=True)
    (root / MANIFEST_FILE).unlink(missing_ok=True)
    _say(f"{TOOL}: {LICENCE_NOTICE}", reporter)
    for name in ARCHIVES:
        archive = root / name
        if archive.is_file() and archive_problem(archive, name) is None:
            _say(f"{name}: present, {ARCHIVES[name][0]} bytes, sha256 {ARCHIVES[name][1][:12]}... as pinned", reporter)
            continue
        archive.unlink(missing_ok=True)
        download_archive(name, archive, reporter, opener)
        _say(f"{name}: {ARCHIVES[name][0]} bytes, sha256 {ARCHIVES[name][1][:12]}... as pinned", reporter)
    unpack_ko_list(root / KO_LIST_ARCHIVE, root, reporter)
    profiles = unpack_profiles(root / PROFILES_ARCHIVE, root, reporter)
    count, listing = profiles_listing(profiles)
    if count != PROFILE_COUNT or listing != PROFILES_LISTING_SHA256:
        raise KofamscanError(
            f"{PROFILES_ARCHIVE} unpacked to {count} profiles with the listing sha256 {listing}, not the pinned {PROFILE_COUNT} / "
            f"{PROFILES_LISTING_SHA256}: review PROFILE_COUNT and PROFILES_LISTING_SHA256 in src/funsuite_bgc_np/kofamscan.py"
        )
    for name in ARCHIVES:
        (root / name).unlink(missing_ok=True)
    manifest = {**pinned_manifest(), "profiles": {"hmm_files": count, "listing_sha256": listing}}
    part = root / f".{MANIFEST_FILE}.part"
    part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, root / MANIFEST_FILE)
    _say(f"{TOOL}: KOfam {DATABASE_RELEASE} ({count} profiles) installed in {root}", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------------------------

#: The files of one run's output directory: KofamScan's detail table (kept), the query FASTA and its temporary directory
#: (removed after the run).
DETAIL_FILE = "kofamscan.tsv"
QUERY_FILE = "query.faa"
TMP_DIR = "tmp"
DETAIL_FORMAT = "detail-tsv"


def options() -> dict[str, Any]:
    """The KofamScan options of every run: ``TOOL_DEFAULTS["kofamscan"]`` (a constant of the code)."""
    return dict(TOOL_DEFAULTS["kofamscan"])


def exec_command(exec_annotation: str | Path, query: str | Path, out: str | Path, root: str | Path, tmp_dir: str | Path, cpus: int) -> list[str]:
    """``exec_annotation`` on a protein FASTA, every profile of ``<root>/profiles`` and ``<root>/ko_list``, the detail table to
    ``out``. KofamScan's own defaults are written out (:data:`TOOL_DEFAULTS` ``kofamscan``): no ``-E``, no ``-T``."""
    root = Path(root)
    return [
        str(exec_annotation),
        "-f", str(options()["format"]),
        "-o", str(out),
        "-p", str(root / PROFILES_DIR),
        "-k", str(root / KO_LIST),
        "--cpu", str(max(1, int(cpus))),
        "--tmp-dir", str(tmp_dir),
        str(query),
    ]


def display_command(cpus: int) -> list[str]:
    """A run's command line as a record shows it: the database directory and the run's files under placeholders."""
    return exec_command("exec_annotation", "<query>.faa", f"<chunk>/{DETAIL_FILE}", "<kofamscan>", "<chunk>/tmp", cpus)


@dataclass(frozen=True)
class KofamHit:
    """One line of KofamScan's detail table: a KOfam profile's hit on a protein. ``assigned`` is KofamScan's own mark (``*``: the
    score reached the KO's threshold); ``threshold`` is ``None`` for a KO that has none (KofamScan never assigns it). The score
    is the table's (one decimal) and the E-value is HMMER's against the proteins of the run, so it depends on how many
    proteins the run held: it is kept in the table and not in a row."""

    query: str
    ko: str
    threshold: float | None
    score: float
    evalue: float
    definition: str
    assigned: bool


DETAIL_PATTERN = re.compile(r"^(?P<mark>\*?)\t(?P<query>[^\t]+)\t(?P<ko>K\d{5})\t(?P<threshold>[^\t]*)\t(?P<score>[^\t]+)\t(?P<evalue>[^\t]+)\t\"(?P<definition>.*)\"$")


def read_detail(path: Path) -> dict[str, list[KofamHit]]:
    """KofamScan's ``detail-tsv`` table by protein, each protein's hits from the best score down (ties by KO). A line that is not
    a hit (``#`` comments, blanks) is skipped; one that cannot be read is an error, never a skipped hit."""
    if not path.is_file():
        raise KofamscanError(f"KofamScan wrote no {path.name}")
    found: dict[str, list[KofamHit]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for number, raw in enumerate(handle, start=1):
            line = raw.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            match = DETAIL_PATTERN.match(line)
            if match is None:
                raise KofamscanError(f"{path}:{number}: not a KofamScan detail-tsv line: {line[:120]!r}")
            threshold = match["threshold"].strip()
            try:
                hit = KofamHit(
                    query=match["query"],
                    ko=match["ko"],
                    threshold=float(threshold) if threshold else None,
                    score=float(match["score"]),
                    evalue=float(match["evalue"]),
                    definition=match["definition"].replace('""', '"'),
                    assigned=match["mark"] == "*",
                )
            except ValueError as exc:
                raise KofamscanError(f"{path}:{number}: not a KofamScan detail-tsv line ({exc}): {line[:120]!r}") from exc
            found.setdefault(hit.query, []).append(hit)
    return {query: sorted(hits, key=lambda h: (-h.score, h.ko)) for query, hits in found.items()}


@dataclass(frozen=True)
class KoInfo:
    """What ``ko_list`` says of one KO beyond the detail table: how its threshold is scored (``full`` sequence or best
    ``domain``) and whether its profile was built from trimmed alignments."""

    ko: str
    score_type: str | None
    profile_type: str | None
    f_measure: float | None
    definition: str


def read_ko_list(path: Path) -> dict[str, KoInfo]:
    """``ko_list`` by KO (``-`` is ``None``): the second column onwards as KofamScan's ``KO.parse`` reads it."""
    if not path.is_file():
        raise KofamscanError(f"{path} is missing. {SETUP_HINT}")
    found: dict[str, KoInfo] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        next(handle, None)  # header
        for number, raw in enumerate(handle, start=2):
            columns = [None if cell == "-" else cell for cell in raw.rstrip("\n").split("\t")]
            if len(columns) != 12 or not columns[0]:
                raise KofamscanError(f"{path}:{number}: a ko_list line has 12 columns, this has {len(columns)}")
            f_measure = columns[4]
            found[str(columns[0])] = KoInfo(
                ko=str(columns[0]),
                score_type=columns[2],
                profile_type=columns[3],
                f_measure=float(f_measure) if f_measure else None,
                definition=columns[11] or "",
            )
    return found


@dataclass(frozen=True)
class KofamRun:
    """What one run read back: the hits by protein and the command."""

    hits: dict[str, list[KofamHit]]
    command: list[str]


def run_exec_annotation(
    proteins: Sequence[tuple[str, str]], workdir: Path, cpus: int, limit: TimeLimit, root: Path | None = None
) -> KofamRun:
    """Run ``exec_annotation`` on ``proteins`` (``(query id, sequence)``): the detail table is written to ``workdir`` (the query
    FASTA and the temporary directory with KofamScan's 28,000 ``hmmsearch`` tables are removed). Raises on any failure; a
    failed ``hmmsearch`` makes KofamScan exit 2."""
    bin_dir = _env_or_raise()
    root = root or kofamscan_root()
    problems = asset_problems(root)
    if problems:
        raise KofamscanError(problems[0])
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    query = workdir / QUERY_FILE
    tmp = workdir / TMP_DIR
    try:
        query.write_text("".join(f">{name}\n{sequence.rstrip('*')}\n" for name, sequence in proteins), encoding="utf-8")
        command = exec_command(bin_dir / "exec_annotation", query, workdir / DETAIL_FILE, root, tmp, cpus)
        result = run_process(command, limit=limit, capture_output=True, text=True, cwd=workdir, env=run_environment(bin_dir))
        if result.returncode != 0:
            tail = "\n".join(((result.stdout or "") + "\n" + (result.stderr or "")).strip().splitlines()[-12:])
            raise KofamscanError(f"KofamScan failed (exit {result.returncode}): {tail}")
    finally:
        query.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
    hits = read_detail(workdir / DETAIL_FILE)
    wanted = {name for name, _ in proteins}
    stray = sorted(set(hits) - wanted)
    if stray:
        raise KofamscanError(f"KofamScan named the protein {stray[0]!r}, which this run did not ask about")
    return KofamRun(hits=hits, command=display_command(cpus))


def read_run(workdir: Path) -> KofamRun:
    """The detail table of a run's output directory."""
    return KofamRun(hits=read_detail(workdir / DETAIL_FILE), command=[])
