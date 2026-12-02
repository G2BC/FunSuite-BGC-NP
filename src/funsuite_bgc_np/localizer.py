"""LOCALIZER wrapper: the installation, the pre-flight and the run of BGC Annotate's host-localization annotator (T831).

LOCALIZER (Sperschneider, Catanzariti, DeBoer, Petre, Gardiner, Singh, Dodds and Taylor,
"LOCALIZER: subcellular localization prediction of both plant and effector proteins in the plant cell", *Scientific Reports*
7:44598, 2017, doi:10.1038/srep44598; https://github.com/JanaSperschneider/LOCALIZER) predicts, for a protein inside a PLANT
cell, a chloroplast transit peptide, a mitochondrial transit peptide and a nuclear localization signal. Its two transit-peptide
classifiers are WEKA 3.6.12 support vector machines over sliding windows of sequence features (charge, isoelectric point,
amino-acid classes and frequencies, GRAVY, secondary-structure propensities, aromaticity), and the NLS search is a motif scan
plus NLStradamus.

**This is a prediction about the HOST plant cell, never about the fungal cell.** BGC Annotate's `localization` annotator (T275)
is the fungal one (SignalP, DeepTMHMM2, Phobius, DeepLoc, TargetP); this annotator answers a different question: where a
secreted fungal protein would go once it is inside a plant cell. The two must never be read as one, which is why this module's
rows carry their own feature type and say "in the plant cell" wherever they are worded.

**Effector mode takes a mature sequence.** LOCALIZER's ``-e`` mode removes a signal peptide before it predicts, because an
effector's transit peptide lies downstream of its secretion signal. Upstream's own ``-S n`` cuts a fixed number of residues
(20 by default); FunSuite instead cuts at the cleavage site SignalP or TargetP actually recorded for the protein and passes
``-M`` ("the input is already mature"), which is what upstream's README recommends. The two are equivalent where the lengths
agree: measured on upstream's own ToxA, ``-e -S 20`` on the full 178-residue protein and ``-M`` on the same protein stripped by
20 both report probability 0.877, at ``62-130`` and ``42-110`` respectively. **Coordinates are 1-based in the sequence
submitted**, so :func:`run_localizer` is given mature sequences and the annotator maps the positions back to the full protein.

**Nothing of upstream is modified, vendored or re-implemented.** ``funsuite setup --tools localizer``
(:func:`bootstrap_localizer`) downloads the source archive of the pinned commit :data:`LOCALIZER_COMMIT`, checks it against its
size and sha256, and installs from it, each file checked against :func:`pinned_files`
(``resources/localizer/localizer_files.tsv``: size and sha256), only what a run reads into ``third_party/localizer``
(``FUNSUITE_LOCALIZER_DIR``): the five python modules, ``nlstradamus.pl``, the two ``.model`` files, the licences, the two test
FASTA files, and ``weka-3-6-12/weka.jar`` with WEKA's ``COPYING`` taken from the WEKA 3.6.12 zip the repository ships
(:data:`WEKA_ZIP`, pinned by size and sha256). The layout under ``Scripts/`` is kept because ``LOCALIZER.py`` derives the paths
of WEKA, the models and NLStradamus from its own directory (``sys.path[0]``). The 95 MB EMBOSS source tarball the repository
ships is **not** installed: ``pepstats`` comes from the ``emboss`` package of the helper environment, reached through the one
launcher FunSuite writes at the path upstream looks it up at (:data:`PEPSTATS_RELATIVE`, :data:`PEPSTATS_LAUNCHER`), so no
upstream file is edited.

**Which commit, and why it matters.** The repository's newest tag is ``v1.0.5`` (2020-06-25), but the pinned commit is the head
of 2024-07-31, three commits later. Those commits replace Biopython's ``ProtParam.ProteinAnalysis.secondary_structure_fraction``
and ``.aromaticity`` with a hand-written reimplementation and drop the Biopython dependency, and that is **not** cosmetic:
Biopython 1.82 changed both the letter sets and the return order of ``secondary_structure_fraction`` (its own docstring: "prior
to v1.82, this method wrongly returned (Sheet, Turn, Helix) while claiming to return (Helix, Turn, Sheet)"), while the
``.model`` files were not retrained. Measured on 2026-11-27: the pinned commit reproduces upstream's own documented output for
its test set (``ToxA  Y (0.877 | 62-130)``) and so does ``v1.0.5`` with Biopython 1.79, whose sets and order it reimplements
exactly; ``v1.0.5`` with Biopython 1.88 loses that call entirely. The helper environment therefore carries **no Biopython**, and
a published window from a ``v1.0.5``-with-current-Biopython run can differ from what FunSuite reports at the same probability.

**A protein with an ambiguous residue is refused, not scored.** ``functions.filterX`` of upstream replaces every ``B``, ``Z``
and ``X`` with ``random.choice`` of the residues it could be, and seeds nothing, so such a protein gets a different answer at
every run: measured on a 381-residue protein with 20 ``X`` residues, three runs gave ``0.998 | 89-109``, ``0.999 | 120-141`` and
no call at all. :func:`assessable` refuses those proteins (:data:`AMBIGUOUS_RESIDUES`) and the annotator records them as
``not_assessed`` with the reason, never a score on a randomised sequence. A protein with no ambiguous residue is reproducible:
three runs of the same input gave the same line.

**Licence.** "CSIRO Open Source Software License Agreement (GPLv3)": the GNU GPL version 3 with CSIRO's additional warranty and
liability terms under clause 7 (``LICENCE.txt`` of the repository, kept in the asset root); WEKA 3.6.12 and NLStradamus are
under the GNU GPL too (upstream's ``LICENCE.txt`` states it; WEKA's ``COPYING`` is kept). All of it runs only as separate
processes and is downloaded by each user, never shipped with FunSuite.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import re
import shutil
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

logger = logging.getLogger("funsuite.localizer")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-11-27)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "localizer"
LOCALIZER_TOOL = "LOCALIZER"
LOCALIZER_METHOD_TOOL = "localizer"
#: The version upstream's own ``usage()`` and output header print ("LOCALIZER 1.0.5"); the pinned commit is past that tag (see the module docstring).
LOCALIZER_VERSION = "1.0.5"
LOCALIZER_REPO_URL = "https://github.com/JanaSperschneider/LOCALIZER"
#: The commit the source archive is pinned to (the head of 2024-07-31; the newest tag, ``v1.0.5`` of 2020-06-25, is three commits
#: behind it and needs a Biopython older than 1.82 to give the same answers: see the module docstring).
LOCALIZER_COMMIT = "f9ed4cb6061f148ccd8d1142628cfbad168926a8"
LOCALIZER_RELEASE_TAG = "v1.0.5"
LOCALIZER_PAPER_DOI = "10.1038/srep44598"
#: The source archive of the pinned commit, by size and sha256 (the transport of the files below, which are checked one by one too).
LOCALIZER_ARCHIVE_URL = f"https://github.com/JanaSperschneider/LOCALIZER/archive/{LOCALIZER_COMMIT}.tar.gz"
LOCALIZER_ARCHIVE_SIZE = 122_541_228
LOCALIZER_ARCHIVE_SHA256 = "b798a4856a9f87b44f6535d197eb42ceb7b1b3d9fd16f3716ba3b0fc716e763f"
#: The WEKA 3.6.12 zip the repository ships ("Both are already provided in the LOCALIZER distribution to ensure that compatible
#: versions are used", its README), by size and sha256.
WEKA_VERSION = "3.6.12"
WEKA_ZIP = "Scripts/weka-3-6-12.zip"
WEKA_ZIP_SIZE = 24_335_916
WEKA_ZIP_SHA256 = "504f8ccc0915cd6664eb6aff74bcf5b3796dbdd55917e0b37c3d976cc38eb069"
#: The members of the WEKA zip a run needs (``localization.py`` runs ``java -cp Scripts/weka-3-6-12/weka.jar``) and the licence
#: that travels with them; the keys are the names inside the zip, the values the paths under the asset root.
WEKA_MEMBERS: dict[str, str] = {
    "weka-3-6-12/weka.jar": "Scripts/weka-3-6-12/weka.jar",
    "weka-3-6-12/COPYING": "Scripts/weka-3-6-12/COPYING",
}
#: The entry point, under the asset root. ``LOCALIZER.py`` imports its four sibling modules from its own directory.
SCRIPT = "Scripts/LOCALIZER.py"
#: Upstream's own test sets, kept for the integration self-test (``Effector_Testing.fasta`` is the one the README documents).
SELFTEST_FASTA = "Scripts/Effector_Testing.fasta"
PLANT_SELFTEST_FASTA = "Scripts/Plant_Testing.fasta"

LOCALIZER_ENV_VAR = "FUNSUITE_LOCALIZER_ENV"
LOCALIZER_DIR_VAR = asset_dir_variable(TOOL)
LOCALIZER_ENV_FILE = "workflow/envs/localizer.yaml"
LOCALIZER_ENV_NAME = "funsuite-localizer"
LOCALIZER_MANIFEST = "funsuite_localizer_manifest.json"
#: The directory of a sample's results ``funsuite localizer`` writes (``<sample>/localizer/``).
SAMPLE_DIR = "localizer"

#: The packages the helper environment must provide and their pinned versions (``workflow/envs/localizer.yaml``; a test keeps the
#: two equal). Biopython is deliberately absent: the pinned commit needs none, and a Biopython at or after 1.82 would change the
#: answers of the ``v1.0.5`` code path (see the module docstring).
LOCALIZER_PINNED_VERSIONS: dict[str, str] = {"python": "3.12", "openjdk": "17", "perl": "5", "emboss": "6.6.0"}

#: The path, under the asset root, at which ``LOCALIZER.py`` looks ``pepstats`` up: it builds ``PEPSTATS_PATH`` from its own
#: directory (``sys.path[0] + '/EMBOSS-6.5.7/emboss/'``) and checks that the directory exists.
PEPSTATS_RELATIVE = "Scripts/EMBOSS-6.5.7/emboss/pepstats"
#: The launcher ``funsuite setup`` writes there. It is FunSuite's own file, not upstream's, and it is why no upstream file is
#: edited and why the 95 MB EMBOSS tarball the repository ships is not installed. Every LOCALIZER process FunSuite starts puts
#: the helper environment's ``bin/`` first on ``PATH`` (:func:`localizer_environment`), and conda's own ``pepstats`` is a shell
#: wrapper that locates its data with ``which pepstats``, so resolving it on ``PATH`` is what it expects.
PEPSTATS_LAUNCHER = (
    "#!/bin/sh\n"
    "# Written by 'funsuite setup --tools localizer' (FunSuite-BGC-NP). NOT an upstream file.\n"
    "# LOCALIZER.py derives the directory it looks pepstats up in from its own Scripts/ directory, so this\n"
    "# is that path; the real program is EMBOSS's pepstats in the funsuite-localizer environment, whose bin/\n"
    "# every FunSuite LOCALIZER process puts first on PATH. Upstream's own files are never edited.\n"
    'exec pepstats "$@"\n'
)



def launcher_commands(text: str) -> str:
    """The lines of a launcher that do something: its first line and its commands, without the comment lines. The comment
    names the program that wrote the file and its wording may differ between versions of FunSuite, so an installed launcher is
    compared on its commands and an earlier comment does not ask for ``funsuite setup`` again."""
    lines = text.splitlines()
    return "\n".join(line for number, line in enumerate(lines) if number == 0 or not line.lstrip().startswith("#"))


#: The residues upstream's ``functions.filterX`` replaces at random, so a protein that carries one is not reproducible.
AMBIGUOUS_RESIDUES = frozenset("BZX")
#: Upstream blacklists a sequence with more than this share of ambiguous residues and reports it as all ``-``; FunSuite refuses
#: any ambiguous residue at all, so this is recorded for the reader, not applied.
UPSTREAM_BLACKLIST_FRACTION = 0.10
#: The window probability upstream keeps (``localization.py``); below it a window is no call. Recorded, not applied here.
WINDOW_THRESHOLD = 0.6

#: The three compartments a row can name, in the order of the table's columns.
CHLOROPLAST = "chloroplast"
MITOCHONDRION = "mitochondrion"
NUCLEUS = "nucleus"
COMPARTMENTS: tuple[str, ...] = (CHLOROPLAST, MITOCHONDRION, NUCLEUS)
#: The column names upstream writes, in order, and the compartment each belongs to.
TABLE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("Chloroplast", CHLOROPLAST),
    ("Mitochondria", MITOCHONDRION),
    ("Nucleus", NUCLEUS),
)
#: The name of the results file upstream writes into the folder ``-o`` names, and the name FunSuite keeps it under.
UPSTREAM_RESULTS = "Results.txt"
TABLE_FILE = "localizer.tsv"

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {LOCALIZER_ENV_FILE} (conda env '{LOCALIZER_ENV_NAME}') and stores "
    f"{LOCALIZER_ENV_VAR} in the funsuite environments; otherwise point {LOCALIZER_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)

LICENCE_NOTICE = (
    "LOCALIZER is under the 'CSIRO Open Source Software License Agreement (GPLv3)' (the GNU GPL version 3 with CSIRO's additional "
    "warranty and liability terms under clause 7), and the WEKA 3.6.12 and NLStradamus it ships are under the GNU GPL. All of it is "
    "downloaded for you and runs only as separate processes; the licence files are kept in the LOCALIZER directory."
)


class LocalizerError(RuntimeError):
    """LOCALIZER could not run, or wrote something FunSuite cannot read."""


def localizer_method() -> str:
    """``upstream:localizer@1.0.5``: the provenance label of every value LOCALIZER printed."""
    return upstream_method(LOCALIZER_METHOD_TOOL, LOCALIZER_VERSION)


# ---------------------------------------------------------------------------------------------
# The pinned files
# ---------------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def files_table_text() -> str:
    return (resources.files("funsuite_bgc_np") / "resources" / "localizer" / "localizer_files.tsv").read_text(encoding="utf-8")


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


def localizer_root() -> Path:
    """The asset root: ``FUNSUITE_LOCALIZER_DIR`` or ``third_party/localizer`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def localizer_env_bin() -> Path | None:
    """``bin/`` of the helper environment (``FUNSUITE_LOCALIZER_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(LOCALIZER_ENV_VAR)


def localizer_env_python() -> Path | None:
    """The helper environment's interpreter (the path is returned even when it does not exist, so the pre-flight names it)."""
    bin_dir = localizer_env_bin()
    return None if bin_dir is None else bin_dir / "python"


def localizer_java_home() -> Path | None:
    """``lib/jvm`` of the helper environment (conda's OpenJDK: ``JAVA_HOME`` and the directory whose ``bin/`` holds ``java``)."""
    bin_dir = localizer_env_bin()
    return None if bin_dir is None else bin_dir.parent / "lib" / "jvm"


def localizer_java() -> Path | None:
    home = localizer_java_home()
    return None if home is None else home / "bin" / "java"


def localizer_perl() -> Path | None:
    """The helper environment's ``perl`` (``localization.py`` runs ``perl nlstradamus.pl`` by name)."""
    bin_dir = localizer_env_bin()
    return None if bin_dir is None else bin_dir / "perl"


def localizer_pepstats() -> Path | None:
    """The helper environment's ``pepstats`` (EMBOSS); the launcher of :data:`PEPSTATS_RELATIVE` resolves it on ``PATH``."""
    bin_dir = localizer_env_bin()
    return None if bin_dir is None else bin_dir / "pepstats"


def localizer_environment(tmp_dir: Path | None = None, base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment of a LOCALIZER process: the helper environment's ``bin/`` and its JVM's ``bin/`` first on ``PATH``
    (upstream runs ``java``, ``perl`` and, through FunSuite's launcher, ``pepstats`` by name), ``JAVA_HOME`` its JVM, no
    ``PYTHONPATH`` or user site (``LOCALIZER.py`` imports its own siblings from its directory), no bytecode written into the
    asset root, no JVM option from the host, and ``TMPDIR`` the run's scratch directory (upstream makes its working directory
    with ``tempfile.mkdtemp``)."""
    bin_dir = localizer_env_bin()
    java_home = localizer_java_home()
    if bin_dir is None or java_home is None:
        raise LocalizerError(f"The LOCALIZER environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(LOCALIZER_ENV_VAR)}")
    env = tool_subprocess_env(bin_dir, base)
    rest = [part for part in env.get("PATH", "").split(os.pathsep) if part and part != str(java_home / "bin")]
    env["PATH"] = os.pathsep.join([str(bin_dir), str(java_home / "bin"), *[p for p in rest if p != str(bin_dir)]])
    env["JAVA_HOME"] = str(java_home)
    for key in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH", "PERL5LIB", "PERLLIB"):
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

LOCALIZER_ASSET_KEYS: tuple[str, ...] = ("files", "pepstats_launcher")


def localizer_asset_problems(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`LOCALIZER_ASSET_KEYS`); every list empty when the assets are ready.

    ``files``: the manifest ``funsuite setup`` wrote (and the files table it was made from, which must be the one this package
    carries), and each of :func:`pinned_files` at its size (``deep``: and its sha256, which reads 8 MB).
    ``pepstats_launcher``: the one file FunSuite writes itself (:data:`PEPSTATS_RELATIVE`), compared on its commands
    (:func:`launcher_commands`). Nothing is downloaded.
    """
    root = root or localizer_root()
    problems: dict[str, list[str]] = {key: [] for key in LOCALIZER_ASSET_KEYS}
    hint = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation.{asset_root_hint(TOOL)}"
    # The launcher is FunSuite's own file and is checked on its own, before the manifest: a broken launcher is named even when the
    # installation is incomplete, because LOCALIZER looks pepstats up at that exact path and fails with a message about EMBOSS.
    launcher = root / PEPSTATS_RELATIVE
    try:
        written = launcher.read_text(encoding="utf-8")
    except OSError:
        written = None
    if written is None or launcher_commands(written) != launcher_commands(PEPSTATS_LAUNCHER):
        problems["pepstats_launcher"].append(
            f"The pepstats launcher {launcher} is missing or is not the one this FunSuite writes; LOCALIZER looks pepstats up at that "
            f"exact path. {hint}"
        )
    elif not os.access(launcher, os.X_OK):
        problems["pepstats_launcher"].append(f"The pepstats launcher {launcher} is not executable. {hint}")
    manifest_path = root / LOCALIZER_MANIFEST
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems["files"].append(f"LOCALIZER is not installed: {manifest_path} is missing or unreadable. {hint}")
        return problems
    if manifest.get("commit") != LOCALIZER_COMMIT or manifest.get("files_table_sha256") != files_table_sha256():
        problems["files"].append(
            f"LOCALIZER in {root} was installed from another pin than this FunSuite's (commit {manifest.get('commit')!r}, expected "
            f"{LOCALIZER_COMMIT}). {hint}"
        )
        return problems
    for name, (size, digest) in pinned_files().items():
        path = root / name
        if not _size_ok(path, size):
            problems["files"].append(
                f"LOCALIZER file missing or changed: {path} (expected {size} bytes, from commit {LOCALIZER_COMMIT[:10]}). {hint}"
            )
        elif deep and sha256_of(path) != digest:
            problems["files"].append(f"LOCALIZER file {path} does not match the pinned sha256 {digest[:12]}...; delete it and run setup again. {hint}")
    return problems


def missing_localizer_assets(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """Flat list of :func:`localizer_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in localizer_asset_problems(root, deep=deep).values() for message in messages]


def localizer_deep_problems() -> list[str]:
    """The sha256 comparison of every installed file that ``funsuite setup`` and ``--check-only`` add to the sizes a run checks (reads 8 MB)."""
    return missing_localizer_assets(deep=True)


def _probe(program: Path, arguments: Sequence[str], pattern: str, what: str) -> str:
    """Run ``program`` and return the first group of ``pattern`` in its output; :class:`LocalizerError` saying why when it cannot."""
    if not program.is_file() or not os.access(program, os.X_OK):
        raise LocalizerError(f"The LOCALIZER environment has no {what} at {program}: {HELPER_ENV_HINT}.")
    limit = TimeLimit.probe(f"'{program.name} {' '.join(arguments)}' of {program}")
    result = run_process(
        [str(program), *arguments], limit=limit, capture_output=True, text=True, check=False, env=localizer_environment()
    )
    text = (result.stderr or "") + (result.stdout or "")
    found = re.search(pattern, text)
    if not found:
        raise LocalizerError(f"'{program} {' '.join(arguments)}' printed no {what} version (exit {result.returncode}): {text.strip()[-300:]}")
    return found.group(1)


def java_version() -> str:
    """The helper environment's JVM version as ``java -version`` prints it (``17.0.21``)."""
    java = localizer_java()
    if java is None:
        raise LocalizerError(f"The LOCALIZER environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(LOCALIZER_ENV_VAR)}")
    return _probe(java, ["-version"], r'version "([0-9][^"]*)"', "java")


def perl_version() -> str:
    """The helper environment's perl version as ``perl -V:version`` prints it (``5.44.0``)."""
    perl = localizer_perl()
    if perl is None:
        raise LocalizerError(f"The LOCALIZER environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(LOCALIZER_ENV_VAR)}")
    return _probe(perl, ["-V:version"], r"version='([0-9][^']*)'", "perl")


def pepstats_version() -> str:
    """EMBOSS's version as ``pepstats --help`` prints it (``EMBOSS:6.6.0.0``)."""
    pepstats = localizer_pepstats()
    if pepstats is None:
        raise LocalizerError(f"The LOCALIZER environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(LOCALIZER_ENV_VAR)}")
    return _probe(pepstats, ["--help"], r"EMBOSS:([0-9][0-9.]*)", "EMBOSS")


def check_localizer_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of the ``localizer`` tool id (the ``check_tool_health`` shape): the pinned files (size; ``deep``: sha256 too),
    the launcher FunSuite writes, and the helper environment's interpreter, JVM, perl and EMBOSS at their pinned versions. Nothing
    is downloaded, installed or run but the three version probes."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = localizer_asset_problems(deep=deep)
    for key in LOCALIZER_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = localizer_env_python()
    java = localizer_java()
    perl = localizer_perl()
    pepstats = localizer_pepstats()
    status["binaries"]["localizer_env_python"] = python is not None and python.is_file()
    status["binaries"]["java"] = java is not None and java.is_file()
    status["binaries"]["perl"] = perl is not None and perl.is_file()
    status["binaries"]["pepstats"] = pepstats is not None and pepstats.is_file()
    if not all(status["binaries"].values()):
        status["ready"] = False
        missing = [name for name, ok in status["binaries"].items() if not ok]
        status["errors"].append(
            f"LOCALIZER helper environment not configured ({', '.join(missing)} missing): {HELPER_ENV_HINT}."
            f"{unset_variable_note(LOCALIZER_ENV_VAR)}"
        )
        return status
    for name, probe, wanted in (
        ("openjdk", java_version, LOCALIZER_PINNED_VERSIONS["openjdk"]),
        ("perl", perl_version, LOCALIZER_PINNED_VERSIONS["perl"]),
        ("emboss", pepstats_version, LOCALIZER_PINNED_VERSIONS["emboss"]),
    ):
        try:
            found = probe()
        except (LocalizerError, OSError, ToolTimeoutError) as exc:
            status["ready"] = False
            status["errors"].append(str(exc))
            continue
        status.setdefault("versions", {})[name] = found
        if not found.startswith(wanted):
            status["ready"] = False
            status["errors"].append(
                f"{name} {found} in the LOCALIZER helper environment {localizer_env_bin()}, but {wanted} is pinned. Recreate the "
                f"environment from {LOCALIZER_ENV_FILE}; nothing is installed at run time."
            )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-localizer)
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
            f"Review the pins in src/funsuite_bgc_np/localizer.py. {manual}"
        )
    os.replace(part, target)


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def write_pepstats_launcher(root: Path) -> Path:
    """Write :data:`PEPSTATS_LAUNCHER` at :data:`PEPSTATS_RELATIVE` and make it executable (installation only)."""
    path = root / PEPSTATS_RELATIVE
    _write_atomic(path, PEPSTATS_LAUNCHER.encode("utf-8"))
    path.chmod(0o755)
    return path


def install_from_archive(archive: Path, root: Path, reporter: Any = None) -> None:
    """Install the files of :func:`pinned_files` into ``root`` from the pinned source archive (already checked against its size and
    sha256). Only the members the table names are read, each by its exact name (a member's own name is never used as a path), each
    checked against its pinned size and sha256 before it is written; ``weka.jar`` and WEKA's ``COPYING`` come out of the WEKA zip,
    whose size and sha256 are checked first. Nothing is written for a file that fails: the installation stops, naming it."""
    table = pinned_files()
    from_weka = set(WEKA_MEMBERS.values())
    wanted_tar = {name: spec for name, spec in table.items() if name not in from_weka}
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
                raise RuntimeError(f"The LOCALIZER archive has more than one top directory ({prefix!r}, {top!r}); nothing was installed.")
            if relative in wanted_tar or relative == WEKA_ZIP:
                handle = tar.extractfile(member)
                if handle is None:
                    raise RuntimeError(f"The LOCALIZER archive member {relative} cannot be read; nothing was installed.")
                data = handle.read()
                if relative == WEKA_ZIP:
                    weka_zip = data
                else:
                    found[relative] = data
    for name, (size, digest) in wanted_tar.items():
        data = found.get(name)
        if data is None:
            raise RuntimeError(f"The LOCALIZER archive lacks {name}; nothing was installed. Review the pins in src/funsuite_bgc_np/localizer.py.")
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError(f"{name} of the LOCALIZER archive is not the pinned file (size {len(data)}, expected {size}); nothing was installed.")
    if weka_zip is None or len(weka_zip) != WEKA_ZIP_SIZE or hashlib.sha256(weka_zip).hexdigest() != WEKA_ZIP_SHA256:
        raise RuntimeError(f"{WEKA_ZIP} of the LOCALIZER archive is not the pinned WEKA {WEKA_VERSION} zip; nothing was installed.")
    with zipfile.ZipFile(io.BytesIO(weka_zip)) as zipped:
        for member, name in WEKA_MEMBERS.items():
            data = zipped.read(member)
            size, digest = table[name]
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError(f"{member} of the WEKA zip is not the pinned file (size {len(data)}, expected {size}); nothing was installed.")
            found[name] = data
    for name, data in found.items():
        _write_atomic(root / name, data)
    write_pepstats_launcher(root)
    _say(f"Installed {len(found)} LOCALIZER and WEKA file(s) in {root}, and the pepstats launcher", reporter)


def _write_manifest(root: Path) -> None:
    manifest = {
        "tool": LOCALIZER_TOOL,
        "version": LOCALIZER_VERSION,
        "commit": LOCALIZER_COMMIT,
        "release_tag": LOCALIZER_RELEASE_TAG,
        "repository": LOCALIZER_REPO_URL,
        "archive": {"url": LOCALIZER_ARCHIVE_URL, "bytes": LOCALIZER_ARCHIVE_SIZE, "sha256": LOCALIZER_ARCHIVE_SHA256},
        "weka": {"version": WEKA_VERSION, "zip": WEKA_ZIP, "zip_bytes": WEKA_ZIP_SIZE, "zip_sha256": WEKA_ZIP_SHA256},
        "licence": (
            "CSIRO Open Source Software License Agreement (GPLv3) (LICENCE.txt, kept here); WEKA 3.6.12 and NLStradamus: GNU GPL "
            "(Scripts/weka-3-6-12/COPYING, kept)"
        ),
        "paper": f"doi:{LOCALIZER_PAPER_DOI}",
        "pepstats": (
            f"EMBOSS's pepstats comes from the {LOCALIZER_ENV_NAME} environment; {PEPSTATS_RELATIVE} is a launcher FunSuite writes, "
            "not an upstream file, and upstream's own EMBOSS source tarball is not installed"
        ),
        "biopython": (
            "deliberately absent from the helper environment: the pinned commit needs none, and biopython 1.82 changed the letter sets "
            "and the return order of secondary_structure_fraction, which the v1.0.5 code path feeds to models that were not retrained"
        ),
        "files_table_sha256": files_table_sha256(),
        "files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in pinned_files().items()},
    }
    (root / LOCALIZER_MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bootstrap_localizer(reporter: Any = None, target_dir: Path | None = None, archive: Path | None = None) -> Path:
    """Download LOCALIZER and WEKA 3.6.12 and install what a run reads (installation only).

    Idempotent: an installation that already passes :func:`missing_localizer_assets` ``deep`` is left alone. The 123 MB source
    archive is downloaded to a ``.part`` file, checked against its size and sha256, read once (:func:`install_from_archive`) and
    deleted; of it 8 MB are kept. ``archive`` names an archive already on disk (it is checked the same way and kept). The Python,
    Java, perl and EMBOSS runtimes are **not** installed here: they come from ``workflow/envs/localizer.yaml`` when the helper
    environment is created.
    """
    root = target_dir or localizer_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping LOCALIZER {LOCALIZER_VERSION} (commit {LOCALIZER_COMMIT[:10]}) with WEKA {WEKA_VERSION}...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE_NOTICE}", reporter)
    if not missing_localizer_assets(root, deep=True):
        _say(f"LOCALIZER is already installed and intact in {root}", reporter)
        return root
    keep = archive is not None
    path = archive or (root / f".download-{LOCALIZER_COMMIT[:10]}.tar.gz")
    if archive is None:
        _download(LOCALIZER_ARCHIVE_URL, path, LOCALIZER_ARCHIVE_SIZE, LOCALIZER_ARCHIVE_SHA256, reporter)
    elif path.stat().st_size != LOCALIZER_ARCHIVE_SIZE or sha256_of(path) != LOCALIZER_ARCHIVE_SHA256:
        raise RuntimeError(f"{path} is not the pinned LOCALIZER archive (size {LOCALIZER_ARCHIVE_SIZE}, sha256 {LOCALIZER_ARCHIVE_SHA256}).")
    try:
        install_from_archive(path, root, reporter)
    finally:
        if not keep:
            path.unlink(missing_ok=True)
    remaining = missing_localizer_assets(root, deep=True)
    if remaining and LOCALIZER_MANIFEST not in " ".join(remaining):
        raise RuntimeError("LOCALIZER bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    remaining = missing_localizer_assets(root, deep=True)
    if remaining:
        raise RuntimeError("LOCALIZER bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _say(f"LOCALIZER assets ready in {root}. Python, Java, perl and EMBOSS: {HELPER_ENV_HINT}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# What a protein may be asked about
# ---------------------------------------------------------------------------------------------


def ambiguous_residues(sequence: str) -> tuple[str, ...]:
    """The ambiguous residues of ``sequence``, each once, in the order they are first seen (``()`` when there are none)."""
    found: list[str] = []
    for residue in sequence.upper():
        if residue in AMBIGUOUS_RESIDUES and residue not in found:
            found.append(residue)
    return tuple(found)


def assessable(sequence: str) -> str | None:
    """``None`` when LOCALIZER may be asked about ``sequence``, else the reason it may not, in the words a row records.

    A protein with a ``B``, ``Z`` or ``X`` is refused: upstream replaces those residues with ``random.choice`` and seeds nothing,
    so the answer is not reproducible (see the module docstring). An empty sequence is refused too.
    """
    if not sequence.strip():
        return "the protein has no sequence"
    found = ambiguous_residues(sequence)
    if found:
        return (
            f"the protein carries the ambiguous residue(s) {', '.join(found)}, which LOCALIZER replaces at random "
            "(functions.filterX), so its answer would not be reproducible"
        )
    return None


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------

#: A transit-peptide cell: ``Y (0.877 | 62-130)`` (the probability, then the 1-based inclusive window in the sequence submitted).
_TRANSIT = re.compile(r"^Y \((?P<probability>[0-9]*\.?[0-9]+) \| (?P<start>[0-9]+)-(?P<end>[0-9]+)\)$")
#: A nucleus cell: ``Y (KRKR)`` or ``Y (KRKR,RKRKR)`` (the NLS motifs; upstream prints no probability for the nucleus).
_MOTIFS = re.compile(r"^Y \((?P<motifs>[^()|]+)\)$")


@dataclass(frozen=True)
class LocalizerCall:
    """One compartment LOCALIZER called for a protein, as it printed it.

    ``probability`` and the window are ``None`` for the nucleus, for which upstream prints motifs and no probability; ``motifs``
    is empty for the two transit peptides. ``start`` and ``end`` are 1-based inclusive **in the sequence submitted**, which for
    an effector-mode run is the mature sequence.
    """

    compartment: str
    probability: float | None = None
    start: int | None = None
    end: int | None = None
    motifs: tuple[str, ...] = ()


@dataclass(frozen=True)
class LocalizerResult:
    """One line of LOCALIZER's table: the protein and the compartments it called (``()`` when it called none)."""

    identifier: str
    calls: tuple[LocalizerCall, ...]

    @property
    def compartments(self) -> tuple[str, ...]:
        """The compartments called, in the order of upstream's columns."""
        return tuple(call.compartment for call in self.calls)

    def call(self, compartment: str) -> LocalizerCall | None:
        return next((call for call in self.calls if call.compartment == compartment), None)


def _cell(text: str, compartment: str, line_number: int) -> LocalizerCall | None:
    text = text.strip()
    if text == "-":
        return None
    if compartment == NUCLEUS:
        found = _MOTIFS.match(text)
        if not found:
            raise LocalizerError(f"LOCALIZER's table line {line_number} has {text!r} in the Nucleus column, where 'Y (motif,...)' or '-' is expected")
        motifs = tuple(part.strip() for part in found.group("motifs").split(",") if part.strip())
        if not motifs:
            raise LocalizerError(f"LOCALIZER's table line {line_number} names no NLS motif in {text!r}")
        return LocalizerCall(compartment, motifs=motifs)
    found = _TRANSIT.match(text)
    if not found:
        raise LocalizerError(
            f"LOCALIZER's table line {line_number} has {text!r} in the {compartment} column, where 'Y (probability | start-end)' or '-' is expected"
        )
    probability = float(found.group("probability"))
    start = int(found.group("start"))
    end = int(found.group("end"))
    if not 0.0 <= probability <= 1.0:
        raise LocalizerError(f"LOCALIZER's table line {line_number} has the probability {probability} outside 0 to 1")
    if start < 1 or end < start:
        raise LocalizerError(f"LOCALIZER's table line {line_number} has the window {start}-{end}, which is not a 1-based range")
    return LocalizerCall(compartment, probability=probability, start=start, end=end)


def parse_table(text: str) -> list[LocalizerResult]:
    """The results of LOCALIZER's ``Results.txt``, in file order.

    The comment header, the four column names and every cell are checked: anything else is a :class:`LocalizerError`, never a
    guess. Upstream pads the identifier column to its longest identifier, so each cell is read stripped. Every protein given has
    exactly one line, a protein with no call included (all three columns ``-``).
    """
    lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if not lines:
        raise LocalizerError("LOCALIZER wrote an empty table")
    header = [cell.strip() for cell in lines[0].split("\t")]
    expected = ["Identifier", *[name for name, _ in TABLE_COLUMNS]]
    if header != expected:
        raise LocalizerError(f"LOCALIZER's table does not have the expected columns {expected}; its header is {header}")
    results: list[LocalizerResult] = []
    for number, line in enumerate(lines[1:], start=2):
        cells = line.split("\t")
        if len(cells) != 4:
            raise LocalizerError(f"LOCALIZER's table line {number} has {len(cells)} column(s), not 4: {line[:160]!r}")
        identifier = cells[0].strip()
        if not identifier:
            raise LocalizerError(f"LOCALIZER's table line {number} names no protein: {line[:160]!r}")
        calls = tuple(
            call for cell, (_, compartment) in zip(cells[1:], TABLE_COLUMNS, strict=True) if (call := _cell(cell, compartment, number)) is not None
        )
        results.append(LocalizerResult(identifier, calls))
    return results


def write_fasta(proteins: Sequence[tuple[str, str]], path: Path) -> Path:
    """``proteins`` (identifier, sequence) as FASTA, one line per sequence.

    An identifier is one word with no tab: upstream keeps the whole header after ``>`` as the identifier and writes it into a
    tab-separated table, so a space or a tab in it would make the table unreadable.
    """
    for name, sequence in proteins:
        if not name or any(ch.isspace() for ch in name):
            raise LocalizerError(f"LOCALIZER identifiers are one word each, not {name!r}")
        reason = assessable(sequence)
        if reason is not None:
            raise LocalizerError(f"{name} cannot be given to LOCALIZER: {reason}")
    path.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
    return path


@dataclass(frozen=True)
class LocalizerRun:
    """What one LOCALIZER process left in its work directory."""

    results: list[LocalizerResult]
    table: Path
    console_log: Path
    seconds: float
    command: tuple[str, ...]


def run_localizer(
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    limit: TimeLimit,
    *,
    root: Path | None = None,
) -> LocalizerRun:
    """Run ``python Scripts/LOCALIZER.py -e -M -i <fasta> -o <folder>`` on ``proteins`` as its own process and read its table.

    ``proteins`` are **mature** sequences (the signal peptide already removed by the caller), which is what ``-M`` says; the
    positions LOCALIZER reports are then 1-based in those sequences and the caller maps them back. The files are
    ``workdir/input.faa``, ``workdir/localizer.tsv`` (upstream's ``Results.txt``, kept under that name) and
    ``workdir/localizer.log`` (its console); upstream's output folder and its nine per-class FASTA files, and its scratch
    directory, are removed. Past ``limit`` the process group is terminated
    (:class:`~funsuite_bgc_np.reporting.ToolTimeoutError`).

    **Upstream's exit code is not trusted**: its ``usage()`` ends in a bare ``sys.exit()``, so a usage or option error exits 0.
    A non-zero exit, a missing or unreadable table, or a table that does not name the proteins in order is a
    :class:`LocalizerError` with the tail of the console.
    """
    import time

    root = root or localizer_root()
    python = localizer_env_python()
    if python is None or not python.is_file():
        raise LocalizerError(f"The LOCALIZER environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(LOCALIZER_ENV_VAR)}")
    problems = missing_localizer_assets(root)
    if problems:
        raise LocalizerError("LOCALIZER is not ready:\n  - " + "\n  - ".join(problems))
    if not proteins:
        raise LocalizerError("no protein to run LOCALIZER on")
    workdir.mkdir(parents=True, exist_ok=True)
    tmp = workdir / "tmp"
    tmp.mkdir(exist_ok=True)
    out_dir = workdir / "out"
    fasta = write_fasta(proteins, workdir / "input.faa")
    table = workdir / TABLE_FILE
    log_path = workdir / "localizer.log"
    command = (str(python), str(root / SCRIPT), "-e", "-M", "-i", str(fasta), "-o", str(out_dir))
    started = time.monotonic()
    try:
        result = run_process(
            command,
            limit=limit,
            capture_output=True,
            text=True,
            check=False,
            cwd=workdir,
            env=localizer_environment(tmp),
        )
        seconds = round(time.monotonic() - started, 3)
        log_path.write_text((result.stdout or "") + (("\n[stderr]\n" + result.stderr) if result.stderr else ""), encoding="utf-8")
        if result.returncode != 0:
            tail = ((result.stdout or "") + (result.stderr or "")).strip()[-600:]
            raise LocalizerError(f"LOCALIZER exited with {result.returncode} on {len(proteins)} protein(s): {tail}")
        written = out_dir / UPSTREAM_RESULTS
        try:
            text = written.read_text(encoding="utf-8")
        except OSError as exc:
            tail = ((result.stdout or "") + (result.stderr or "")).strip()[-600:]
            raise LocalizerError(
                f"LOCALIZER wrote no {UPSTREAM_RESULTS} at {written} although it exited 0 (its usage() exits 0 too): {tail}"
            ) from exc
        table.write_text(text, encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(out_dir, ignore_errors=True)
    results = parse_table(table.read_text(encoding="utf-8"))
    if [item.identifier for item in results] != [name for name, _ in proteins]:
        raise LocalizerError(
            f"LOCALIZER's table names {len(results)} protein(s) that are not, in order, the {len(proteins)} given (first lines: "
            f"{[item.identifier for item in results[:3]]!r} against {[name for name, _ in proteins[:3]]!r})"
        )
    return LocalizerRun(results, table, log_path, seconds, command)
