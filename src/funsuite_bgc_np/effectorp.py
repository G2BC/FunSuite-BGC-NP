"""EffectorP 3.0 wrapper: the installation, the pre-flight and the run of BGC Annotate's effector annotator (T682, board decision 79).

EffectorP 3.0 (Sperschneider & Dodds, "EffectorP 3.0: prediction of apoplastic and cytoplasmic effectors in fungi and oomycetes",
*Molecular Plant-Microbe Interactions* 35:146-156, 2022, doi:10.1094/MPMI-08-21-0201-R; https://github.com/JanaSperschneider/EffectorP-3.0)
is two ensembles of WEKA 3.8.4 classifiers, one trained on apoplastic and one on cytoplasmic effectors of plant-pathogenic fungi and
oomycetes, on 34 sequence features (amino-acid composition, molecular weight, charge, hydrophobicity, disorder, secondary-structure
propensities ...). It is a python 3 program that starts WEKA (a Java program) once for each of its 60 models. **It is not a secretome
predictor**: its authors state that signal-peptide prediction is essential before it, because its cytoplasmic model recognises a
cytoplasmic signal in intracellular, non-secreted proteins too.

**Nothing of upstream is modified, vendored or re-implemented.** ``funsuite setup --tools effectorp`` (:func:`bootstrap_effectorp`)
downloads the source archive of the pinned commit :data:`EFFECTORP_COMMIT` of the upstream repository (the repository has one tagged
release, ``v3.0.0-beta`` of 2021-03-22; the pinned commit is the head of 2026-03-31, which keeps upstream's later fixes: stop codons
removed from the sequences, and per-protein identifiers so that duplicate FASTA headers cannot break a run), checks it against its
size and sha256, and installs from it, each file checked against :func:`pinned_files` (``resources/effectorp/effectorp_files.tsv``:
size and sha256), only what a run reads into ``third_party/effectorp`` (``FUNSUITE_EFFECTORP_DIR``): ``EffectorP.py`` and
``functions.py``, the 90 ``.model`` files they name, the licence files, and ``weka-3-8-4/weka.jar`` taken from the WEKA 3.8.4 zip the
repository ships (:data:`WEKA_ZIP`, pinned by size and sha256). The training data of the repository (about 27 MB of ``.arff`` and FASTA
files) is not kept. The environment ``funsuite-effectorp`` (``workflow/envs/effectorp.yaml``: python and OpenJDK 17, nothing else;
``FUNSUITE_EFFECTORP_ENV``) provides the interpreter and the ``java`` upstream looks up on ``PATH`` (conda puts it in ``lib/jvm/bin``).
:func:`run_effectorp` runs ``python EffectorP.py -i <fasta> -o <table>`` as its own process through
:func:`~funsuite_bgc_np.reporting.run_process` under a :class:`~funsuite_bgc_np.reporting.TimeLimit` and reads upstream's own table
(:func:`parse_table`). :func:`check_effectorp_health` is the pre-flight every execution path runs first: it verifies and downloads nothing.

**What the table gives, and what it does not.** For each protein EffectorP prints a probability only for a class it calls: the
cytoplasmic and the apoplastic ensembles are each compared with its call threshold of 0.5 (``EFFECTOR_THRESHOLD`` of ``EffectorP.py``),
and a protein under both is a non-effector whose printed probability is the lower of the two non-effector probabilities. The probability
of a class the protein is not called in is **not printed**; this module reports it as ``None`` ("not printed by EffectorP"), never as 0 and
never from FunSuite's own arithmetic. The two class probabilities are separate and are never summed.

**Licence.** "CSIRO Open Source Software License Agreement (GPLv3)": the GNU GPL version 3 with CSIRO's additional warranty and
liability terms under clause 7 (``LICENCE.txt`` of the repository, kept in the asset root; the file headers say "version 3 ... or (at your
option) any later version", GPL-3.0-or-later); WEKA 3.8.4 is under the GNU GPL (``COPYING``, kept). Both run only as separate
processes and are downloaded by each user, never shipped with FunSuite.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import re
import tarfile
import urllib.request
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .reporting import TimeLimit, ToolTimeoutError, run_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note

logger = logging.getLogger("funsuite.effectorp")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-11-05)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "effectorp"
EFFECTORP_TOOL = "EffectorP"
EFFECTORP_METHOD_TOOL = "effectorp"
#: What upstream calls this release ("EffectorP 3.0"): ``EffectorP.py`` prints no version and the repository has no version file.
EFFECTORP_VERSION = "3.0"
EFFECTORP_REPO_URL = "https://github.com/JanaSperschneider/EffectorP-3.0"
#: The commit the source archive is pinned to (``GET /repos/JanaSperschneider/EffectorP-3.0/commits``: the head of 2026-03-31; the only
#: tagged release, ``v3.0.0-beta``, is commit 2281af87b40ce47e0bc1b49021c16f336b584ace of 2021-03-22 and lacks the fixes named above).
EFFECTORP_COMMIT = "157a99d54c9ee02101c6b7a4ed5fb55d69193f18"
EFFECTORP_RELEASE_TAG = "v3.0.0-beta"
EFFECTORP_PAPER_DOI = "10.1094/MPMI-08-21-0201-R"
#: The source archive of the pinned commit, by size and sha256 (the transport of the files below, which are checked one by one too).
EFFECTORP_ARCHIVE_URL = f"https://github.com/JanaSperschneider/EffectorP-3.0/archive/{EFFECTORP_COMMIT}.tar.gz"
EFFECTORP_ARCHIVE_SIZE = 66_917_368
EFFECTORP_ARCHIVE_SHA256 = "b2219812660b0e8b4f3380831cf4c7d304bb85f508214bcdcf22673580a5ea5b"
#: The WEKA 3.8.4 zip the repository ships ("to ensure that a compatible version is used", its README), by size and sha256.
WEKA_VERSION = "3.8.4"
WEKA_ZIP = "weka-3-8-4.zip"
WEKA_ZIP_SIZE = 55_903_656
WEKA_ZIP_SHA256 = "d44a972c03c34f3fcafa0cfa15ced016c8ad67ff730c1fc6c72ed0c6797d6813"
#: The files of the WEKA zip a run needs (``EffectorP.py`` runs ``java -cp weka-3-8-4/weka.jar``) and the licence that travels with them.
WEKA_JAR = "weka-3-8-4/weka.jar"
WEKA_COPYING = "weka-3-8-4/COPYING"
SCRIPT = "EffectorP.py"
SELFTEST_FASTA = "Effectors.fasta"

EFFECTORP_ENV_VAR = "FUNSUITE_EFFECTORP_ENV"
EFFECTORP_DIR_VAR = asset_dir_variable(TOOL)
EFFECTORP_ENV_FILE = "workflow/envs/effectorp.yaml"
EFFECTORP_ENV_NAME = "funsuite-effectorp"
EFFECTORP_MANIFEST = "funsuite_effectorp_manifest.json"
#: The directory of a sample's results ``funsuite effectorp`` writes (``<sample>/effectorp/``).
SAMPLE_DIR = "effectorp"

#: The packages the helper environment must provide and their pinned versions (``workflow/envs/effectorp.yaml``; a test keeps the two equal).
EFFECTORP_PINNED_VERSIONS: dict[str, str] = {"python": "3.12", "openjdk": "17"}
#: The conda package puts the JVM in ``<prefix>/lib/jvm``, not in ``bin/``; ``JAVA_HOME`` is that directory and upstream looks ``java`` up on ``PATH``.

#: EffectorP's call threshold (``EFFECTOR_THRESHOLD`` of ``EffectorP.py``): a class's probability is printed only from here.
CALL_THRESHOLD = 0.5
#: The authors' estimated false-positive rates of the two ensembles on fungal and oomycete secretomes (the abstract of the paper:
#: "low estimated false-positive rates of 3 and 8%, respectively", apoplastic then cytoplasmic).
STATED_FALSE_POSITIVE_RATES: dict[str, float] = {"apoplastic": 0.03, "cytoplasmic": 0.08}

#: The five labels of the table's last column, and the classes each calls, in upstream's order (the first is the more probable).
PREDICTIONS: dict[str, tuple[str, ...]] = {
    "Cytoplasmic effector": ("cytoplasmic",),
    "Apoplastic effector": ("apoplastic",),
    "Cytoplasmic/apoplastic effector": ("cytoplasmic", "apoplastic"),
    "Apoplastic/cytoplasmic effector": ("apoplastic", "cytoplasmic"),
    "Non-effector": (),
}
TABLE_HEADER = "# Identifier\tCytoplasmic effector\tApoplastic effector\tNon-effector\tPrediction"

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {EFFECTORP_ENV_FILE} (conda env '{EFFECTORP_ENV_NAME}') and stores "
    f"{EFFECTORP_ENV_VAR} in the funsuite environments; otherwise point {EFFECTORP_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)

LICENCE_NOTICE = (
    "EffectorP 3.0 is under the 'CSIRO Open Source Software License Agreement (GPLv3)' (the GNU GPL version 3 with CSIRO's additional "
    "warranty and liability terms under clause 7; the file headers say 'or (at your option) any later version') and WEKA 3.8.4 under the "
    "GNU GPL. Both are downloaded for you and run only as separate processes; their licence files are kept in the EffectorP directory."
)


class EffectorpError(RuntimeError):
    """EffectorP could not run, or wrote something FunSuite cannot read."""


def effectorp_method() -> str:
    """``upstream:effectorp@3.0``: the provenance label of every value EffectorP printed (the class probabilities and the label)."""
    return upstream_method(EFFECTORP_METHOD_TOOL, EFFECTORP_VERSION)


# ---------------------------------------------------------------------------------------------
# The pinned files
# ---------------------------------------------------------------------------------------------

#: The files table (package data, ``resources/effectorp/effectorp_files.tsv``): path under the asset root, size and sha256 of each file a run reads or that travels with it.


@lru_cache(maxsize=1)
def files_table_text() -> str:
    return (resources.files("funsuite_bgc_np") / "resources" / "effectorp" / "effectorp_files.tsv").read_text(encoding="utf-8")


def files_table_sha256() -> str:
    return hashlib.sha256(files_table_text().encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def pinned_files() -> dict[str, tuple[int, str]]:
    """``{path under the asset root: (size, sha256)}`` of the packaged files table."""
    rows = list(csv.DictReader(files_table_text().splitlines(), delimiter="\t"))
    return {row["path"]: (int(row["bytes"]), row["sha256"]) for row in rows}


def sha256_of(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _size_ok(path: Path, expected: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == expected
    except OSError:
        return False


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def effectorp_root() -> Path:
    """The asset root: ``FUNSUITE_EFFECTORP_DIR`` or ``third_party/effectorp`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def effectorp_env_bin() -> Path | None:
    """``bin/`` of the helper environment (``FUNSUITE_EFFECTORP_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(EFFECTORP_ENV_VAR)


def effectorp_env_python() -> Path | None:
    """The helper environment's interpreter (the path is returned even when it does not exist, so the pre-flight names it)."""
    bin_dir = effectorp_env_bin()
    return None if bin_dir is None else bin_dir / "python"


def effectorp_java_home() -> Path | None:
    """``lib/jvm`` of the helper environment (conda's OpenJDK: ``JAVA_HOME`` and the directory whose ``bin/`` holds ``java``)."""
    bin_dir = effectorp_env_bin()
    return None if bin_dir is None else bin_dir.parent / "lib" / "jvm"


def effectorp_java() -> Path | None:
    home = effectorp_java_home()
    return None if home is None else home / "bin" / "java"


def effectorp_environment(tmp_dir: Path | None = None, base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment of an EffectorP process: the helper environment's ``bin/`` and its JVM's ``bin/`` first on ``PATH`` (upstream
    runs ``java`` by name), ``JAVA_HOME`` its JVM, no ``PYTHONPATH`` or user site (the program imports its own ``functions.py`` from
    its directory), no bytecode written into the asset root, no JVM option from the host (a ``JAVA_TOOL_OPTIONS`` banner on the error
    stream would be read by upstream as a failure), ``TMPDIR`` the run's scratch directory (upstream makes its working directory with
    ``tempfile.mkdtemp``)."""
    bin_dir = effectorp_env_bin()
    java_home = effectorp_java_home()
    if bin_dir is None or java_home is None:
        raise EffectorpError(f"The EffectorP environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(EFFECTORP_ENV_VAR)}")
    env = tool_subprocess_env(bin_dir, base)
    rest = [part for part in env.get("PATH", "").split(os.pathsep) if part and part != str(java_home / "bin")]
    env["PATH"] = os.pathsep.join([str(bin_dir), str(java_home / "bin"), *[p for p in rest if p != str(bin_dir)]])
    env["JAVA_HOME"] = str(java_home)
    for key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH"):
        env.pop(key, None)
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    if tmp_dir is not None:
        env["TMPDIR"] = str(tmp_dir)
    return env


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

EFFECTORP_ASSET_KEYS: tuple[str, ...] = ("files",)


def effectorp_asset_problems(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`EFFECTORP_ASSET_KEYS`); every list empty when the assets are ready.

    ``files``: the manifest ``funsuite setup`` wrote (and the files table it was made from, which must be the one this package carries),
    and each of :func:`pinned_files` at its size (``deep``: and its sha256, which reads 14 MB). Nothing is downloaded.
    """
    root = root or effectorp_root()
    problems: dict[str, list[str]] = {key: [] for key in EFFECTORP_ASSET_KEYS}
    hint = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation.{asset_root_hint(TOOL)}"
    manifest_path = root / EFFECTORP_MANIFEST
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems["files"].append(f"EffectorP is not installed: {manifest_path} is missing or unreadable. {hint}")
        return problems
    if manifest.get("commit") != EFFECTORP_COMMIT or manifest.get("files_table_sha256") != files_table_sha256():
        problems["files"].append(
            f"EffectorP in {root} was installed from another pin than this FunSuite's (commit {manifest.get('commit')!r}, expected "
            f"{EFFECTORP_COMMIT}). {hint}"
        )
        return problems
    for name, (size, digest) in pinned_files().items():
        path = root / name
        if not _size_ok(path, size):
            problems["files"].append(f"EffectorP file missing or changed: {path} (expected {size} bytes, from commit {EFFECTORP_COMMIT[:10]}). {hint}")
        elif deep and sha256_of(path) != digest:
            problems["files"].append(f"EffectorP file {path} does not match the pinned sha256 {digest[:12]}...; delete it and run setup again. {hint}")
    return problems


def missing_effectorp_assets(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """Flat list of :func:`effectorp_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in effectorp_asset_problems(root, deep=deep).values() for message in messages]


def effectorp_deep_problems() -> list[str]:
    """The sha256 comparison of every installed file that ``funsuite setup`` and ``--check-only`` add to the sizes a run checks (reads 14 MB)."""
    return missing_effectorp_assets(deep=True)


def java_version(limit: TimeLimit | None = None) -> str:
    """The helper environment's JVM version as ``java -version`` prints it (``17.0.18``); :class:`EffectorpError` saying why when it cannot."""
    java = effectorp_java()
    if java is None or not java.is_file() or not os.access(java, os.X_OK):
        raise EffectorpError(f"The EffectorP environment has no JVM at {java}: {HELPER_ENV_HINT}.")
    limit = limit or TimeLimit.probe(f"'java -version' of {java}")
    result = run_process([str(java), "-version"], limit=limit, capture_output=True, text=True, check=False, env=effectorp_environment())
    text = (result.stderr or "") + (result.stdout or "")
    found = re.search(r'version "([0-9][^"]*)"', text)
    if result.returncode != 0 or not found:
        raise EffectorpError(f"'{java} -version' failed (exit {result.returncode}): {text.strip()[-300:]}")
    return found.group(1)


def check_effectorp_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of the ``effectorp`` tool id (the ``check_tool_health`` shape): the pinned files (size; ``deep``: sha256 too), the
    helper environment's interpreter and its JVM at the pinned major version. Nothing is downloaded, installed or run but ``java -version``."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = effectorp_asset_problems(deep=deep)
    for key in EFFECTORP_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = effectorp_env_python()
    java = effectorp_java()
    status["binaries"]["effectorp_env_python"] = python is not None and python.is_file()
    status["binaries"]["java"] = java is not None and java.is_file()
    if python is None or not python.is_file() or java is None or not java.is_file():
        status["ready"] = False
        where = f" ({python} or {java} does not exist)" if python is not None else ""
        status["errors"].append(f"EffectorP helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(EFFECTORP_ENV_VAR)}")
        return status
    try:
        found = java_version()
    except (EffectorpError, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status.setdefault("versions", {})["openjdk"] = found
    wanted = EFFECTORP_PINNED_VERSIONS["openjdk"]
    if found.split(".")[0] != wanted:
        status["ready"] = False
        status["errors"].append(
            f"OpenJDK {found} in the EffectorP helper environment {effectorp_env_bin()}, but {wanted} is pinned. Recreate the environment "
            f"from {EFFECTORP_ENV_FILE}; nothing is installed at run time."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-effectorp)
# ---------------------------------------------------------------------------------------------


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _download(url: str, target: Path, size: int, digest: str, reporter: Any = None) -> None:
    """Fetch one pinned file through a ``.part`` file; refuse any size or sha256 but the pinned ones."""
    manual = f"Download {url} (sha256 {digest}) by hand to {target} and rerun 'funsuite setup --tools {TOOL}'."
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(f"Downloading {url} ({size} bytes) -> {target}", reporter)
    hasher = hashlib.sha256()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            for chunk in iter(lambda: response.read(8 * 1024 * 1024), b""):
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
            f"Review the pins in src/funsuite_bgc_np/effectorp.py. {manual}"
        )
    os.replace(part, target)


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def install_from_archive(archive: Path, root: Path, reporter: Any = None) -> None:
    """Install the files of :func:`pinned_files` into ``root`` from the pinned source archive (already checked against its size and
    sha256). Only the members the table names are read, each by its exact name (a member's own name is never used as a path), each
    checked against its pinned size and sha256 before it is written; ``weka.jar`` and WEKA's ``COPYING`` come out of the WEKA zip, whose
    size and sha256 are checked first. Nothing is written for a file that fails: the installation stops, naming it."""
    table = pinned_files()
    wanted_tar = {name: spec for name, spec in table.items() if not name.startswith("weka-3-8-4/")}
    prefix: str | None = None
    found: dict[str, bytes] = {}
    weka_zip: bytes | None = None
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            top, _, relative = member.name.partition("/")
            if prefix is None:
                prefix = top
            if top != prefix:
                raise RuntimeError(f"The EffectorP archive has more than one top directory ({prefix!r}, {top!r}); nothing was installed.")
            if relative in wanted_tar or relative == WEKA_ZIP:
                handle = tar.extractfile(member)
                if handle is None:
                    raise RuntimeError(f"The EffectorP archive member {relative} cannot be read; nothing was installed.")
                data = handle.read()
                if relative == WEKA_ZIP:
                    weka_zip = data
                else:
                    found[relative] = data
    for name, (size, digest) in wanted_tar.items():
        data = found.get(name)
        if data is None:
            raise RuntimeError(f"The EffectorP archive lacks {name}; nothing was installed. Review the pins in src/funsuite_bgc_np/effectorp.py.")
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError(f"{name} of the EffectorP archive is not the pinned file (size {len(data)}, expected {size}); nothing was installed.")
    if weka_zip is None or len(weka_zip) != WEKA_ZIP_SIZE or hashlib.sha256(weka_zip).hexdigest() != WEKA_ZIP_SHA256:
        raise RuntimeError(f"{WEKA_ZIP} of the EffectorP archive is not the pinned WEKA {WEKA_VERSION} zip; nothing was installed.")
    import io

    with zipfile.ZipFile(io.BytesIO(weka_zip)) as zipped:
        for name in (WEKA_JAR, WEKA_COPYING):
            data = zipped.read(name)
            size, digest = table[name]
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError(f"{name} of the WEKA zip is not the pinned file (size {len(data)}, expected {size}); nothing was installed.")
            found[name] = data
    for name, data in found.items():
        _write_atomic(root / name, data)
    _say(f"Installed {len(found)} EffectorP and WEKA file(s) in {root}", reporter)


def _write_manifest(root: Path) -> None:
    manifest = {
        "tool": EFFECTORP_TOOL,
        "version": EFFECTORP_VERSION,
        "commit": EFFECTORP_COMMIT,
        "release_tag": EFFECTORP_RELEASE_TAG,
        "repository": EFFECTORP_REPO_URL,
        "archive": {"url": EFFECTORP_ARCHIVE_URL, "bytes": EFFECTORP_ARCHIVE_SIZE, "sha256": EFFECTORP_ARCHIVE_SHA256},
        "weka": {"version": WEKA_VERSION, "zip": WEKA_ZIP, "zip_bytes": WEKA_ZIP_SIZE, "zip_sha256": WEKA_ZIP_SHA256},
        "licence": "CSIRO Open Source Software License Agreement (GPLv3) (LICENCE.txt, kept here); WEKA 3.8.4: GNU GPL (weka-3-8-4/COPYING)",
        "paper": f"doi:{EFFECTORP_PAPER_DOI}",
        "files_table_sha256": files_table_sha256(),
        "files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in pinned_files().items()},
    }
    (root / EFFECTORP_MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bootstrap_effectorp(reporter: Any = None, target_dir: Path | None = None, archive: Path | None = None) -> Path:
    """Download EffectorP 3.0 and WEKA 3.8.4 and install what a run reads (installation only).

    Idempotent: an installation that already passes :func:`missing_effectorp_assets` ``deep`` is left alone. The 67 MB source archive is
    downloaded to a ``.part`` file, checked against its size and sha256, read once (:func:`install_from_archive`) and deleted. ``archive``
    names an archive already on disk (it is checked the same way and kept). The Python and Java runtimes are **not** installed here:
    they come from ``workflow/envs/effectorp.yaml`` when the helper environment is created.
    """
    root = target_dir or effectorp_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping EffectorP {EFFECTORP_VERSION} (commit {EFFECTORP_COMMIT[:10]}) with WEKA {WEKA_VERSION}...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE_NOTICE}", reporter)
    if not missing_effectorp_assets(root, deep=True):
        _say(f"EffectorP is already installed and intact in {root}", reporter)
        return root
    keep = archive is not None
    path = archive or (root / f".download-{EFFECTORP_COMMIT[:10]}.tar.gz")
    if archive is None:
        _download(EFFECTORP_ARCHIVE_URL, path, EFFECTORP_ARCHIVE_SIZE, EFFECTORP_ARCHIVE_SHA256, reporter)
    elif path.stat().st_size != EFFECTORP_ARCHIVE_SIZE or sha256_of(path) != EFFECTORP_ARCHIVE_SHA256:
        raise RuntimeError(f"{path} is not the pinned EffectorP archive (size {EFFECTORP_ARCHIVE_SIZE}, sha256 {EFFECTORP_ARCHIVE_SHA256}).")
    try:
        install_from_archive(path, root, reporter)
    finally:
        if not keep:
            path.unlink(missing_ok=True)
    remaining = missing_effectorp_assets(root, deep=True)
    if remaining and EFFECTORP_MANIFEST not in " ".join(remaining):
        raise RuntimeError("EffectorP bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    remaining = missing_effectorp_assets(root, deep=True)
    if remaining:
        raise RuntimeError("EffectorP bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _say(f"EffectorP assets ready in {root}. Python and Java: {HELPER_ENV_HINT}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------

_PROBABILITY = re.compile(r"^Y \((0(?:\.[0-9]+)?|1(?:\.0+)?)\)$")  # a probability: 0 to 1


@dataclass(frozen=True)
class EffectorpCall:
    """One line of EffectorP's table: the protein, the probabilities it printed (``None``: not printed) and its label."""

    identifier: str
    cytoplasmic: float | None
    apoplastic: float | None
    non_effector: float | None
    prediction: str

    @property
    def called(self) -> tuple[str, ...]:
        """The effector classes the label calls, the more probable first (``()`` for a non-effector)."""
        return PREDICTIONS[self.prediction]


def _cell(text: str) -> float | None:
    text = text.strip()
    if text == "-":
        return None
    found = _PROBABILITY.match(text)
    if not found:
        raise EffectorpError(f"EffectorP printed {text!r} where a probability 'Y (p)' or '-' is expected")
    return float(found.group(1))


def parse_table(text: str) -> list[EffectorpCall]:
    """The calls of EffectorP's tab-delimited output (``-o``), in file order. The header, the five columns, the label and the agreement of the
    label with the printed probabilities are all checked: anything else is an :class:`EffectorpError`, never a guess."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines or lines[0].rstrip() != TABLE_HEADER:
        raise EffectorpError(f"EffectorP's table does not start with the expected header ({TABLE_HEADER!r}); first line {lines[0][:120]!r}" if lines else "EffectorP wrote an empty table")
    calls: list[EffectorpCall] = []
    for number, line in enumerate(lines[1:], start=2):
        cells = line.rstrip("\n").split("\t")
        if len(cells) != 5:
            raise EffectorpError(f"EffectorP's table line {number} has {len(cells)} column(s), not 5: {line[:160]!r}")
        identifier, cyto, apo, non, label = cells
        label = label.strip()
        if label not in PREDICTIONS:
            raise EffectorpError(f"EffectorP's table line {number} has the unknown prediction {label!r}")
        call = EffectorpCall(identifier.strip(), _cell(cyto), _cell(apo), _cell(non), label)
        expected = {"cytoplasmic": call.cytoplasmic is not None, "apoplastic": call.apoplastic is not None}
        if {name for name, printed in expected.items() if printed} != set(call.called) or (call.non_effector is not None) != (not call.called):
            raise EffectorpError(f"EffectorP's table line {number} prints probabilities that do not agree with its label {label!r}: {line[:160]!r}")
        calls.append(call)
    return calls


def write_fasta(proteins: Sequence[tuple[str, str]], path: Path) -> Path:
    """``proteins`` (identifier, sequence) as FASTA, one line per sequence. An identifier is one word: EffectorP strips and prints it as given."""
    for name, sequence in proteins:
        if not name or any(ch.isspace() for ch in name):
            raise EffectorpError(f"EffectorP identifiers are one word each, not {name!r}")
        if not sequence:
            raise EffectorpError(f"{name} has no sequence")
    path.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
    return path


@dataclass(frozen=True)
class EffectorpRun:
    """What one EffectorP process left in its work directory."""

    calls: list[EffectorpCall]
    table: Path
    console_log: Path
    seconds: float
    command: tuple[str, ...]


def run_effectorp(
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    limit: TimeLimit,
    *,
    fungal_mode: bool = False,
    root: Path | None = None,
) -> EffectorpRun:
    """Run ``python EffectorP.py -i <fasta> -o <table>`` (``-f`` in fungal mode) on ``proteins`` as its own process and read its table.

    The files are ``workdir/input.faa``, ``effectorp.tsv`` (upstream's table, kept) and ``effectorp.log`` (its console); its scratch
    directory is ``workdir/tmp`` and is removed. Past ``limit`` the process group is terminated
    (:class:`~funsuite_bgc_np.reporting.ToolTimeoutError`). A non-zero exit, a missing or unreadable table, or a table that does not name the
    proteins in order is an :class:`EffectorpError` with the tail of the console.
    """
    import time

    root = root or effectorp_root()
    python = effectorp_env_python()
    if python is None or not python.is_file():
        raise EffectorpError(f"The EffectorP environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(EFFECTORP_ENV_VAR)}")
    problems = missing_effectorp_assets(root)
    if problems:
        raise EffectorpError("EffectorP is not ready:\n  - " + "\n  - ".join(problems))
    if not proteins:
        raise EffectorpError("no protein to run EffectorP on")
    workdir.mkdir(parents=True, exist_ok=True)
    tmp = workdir / "tmp"
    tmp.mkdir(exist_ok=True)
    fasta = write_fasta(proteins, workdir / "input.faa")
    table = workdir / "effectorp.tsv"
    log_path = workdir / "effectorp.log"
    command = (str(python), str(root / SCRIPT), "-i", str(fasta), "-o", str(table), *(("-f",) if fungal_mode else ()))
    started = time.monotonic()
    try:
        result = run_process(
            command,
            limit=limit,
            capture_output=True,
            text=True,
            check=False,
            cwd=workdir,
            env=effectorp_environment(tmp),
        )
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
    seconds = round(time.monotonic() - started, 3)
    log_path.write_text((result.stdout or "") + (("\n[stderr]\n" + result.stderr) if result.stderr else ""), encoding="utf-8")
    if result.returncode != 0:
        tail = ((result.stdout or "") + (result.stderr or "")).strip()[-600:]
        raise EffectorpError(f"EffectorP exited with {result.returncode} on {len(proteins)} protein(s): {tail}")
    try:
        calls = parse_table(table.read_text(encoding="utf-8"))
    except OSError as exc:
        raise EffectorpError(f"EffectorP wrote no table at {table}: {exc}") from exc
    if [call.identifier for call in calls] != [name for name, _ in proteins]:
        raise EffectorpError(
            f"EffectorP's table names {len(calls)} protein(s) that are not, in order, the {len(proteins)} given (first lines: "
            f"{[call.identifier for call in calls[:3]]!r} against {[name for name, _ in proteins[:3]]!r})"
        )
    return EffectorpRun(calls, table, log_path, seconds, command)
