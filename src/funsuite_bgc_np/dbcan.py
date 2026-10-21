"""run_dbcan with the dbCAN databases: the helper environment, the databases ``funsuite setup`` installs, the pre-flight
and the run (T272; spec ``docs/bgc_annotate.md`` §3-§5, §8, §9 and §19).

The newest release of https://github.com/bcb-unl/run_dbcan on 2026-10-21 is ``v5.2.9`` (2026-05-27, commit ``614c93f``;
GPL-3.0 per its ``LICENSE``; on PyPI and bioconda as ``dbcan`` 5.2.9). It pins its database release in
``dbcan/constants/databases_constants.py`` (``S3_DATABASE_RELEASE = "db_v5-2-9_5-5-2026"``, the files of
https://dbcan.s3.us-west-2.amazonaws.com/db_v5-2-9_5-5-2026/), which its own ``run_dbcan database --aws_s3`` downloads; the
HTTP default of that command is the moving ``db_current`` snapshot, which FunSuite never uses. The conda env
``funsuite-dbcan`` (``workflow/envs/dbcan.yaml``) holds bioconda's ``dbcan`` 5.2.9 with the versions its ``pyproject.toml``
pins (pyhmmer 0.11.0 ...) and DIAMOND 2.2.6.

* **Setup** (:func:`bootstrap_dbcan`, ``funsuite setup --tools dbcan``) runs upstream's own ``run_dbcan database --db_dir
  <root> --aws_s3 --no-cgc`` in that env, into the asset root ``FUNSUITE_DBCAN_DIR`` (default ``third_party/dbcan``):
  the four files of the CAZyme annotation (the CAZy DIAMOND database, the dbCAN HMMs, the dbCAN-sub HMMs and their
  substrate table; ``--no-cgc`` leaves out the CAZyme-gene-cluster databases, which FunSuite does not run). Every file is
  then checked against its pinned size and sha256 (:data:`DATA_FILES`; the bucket publishes no checksum: the sizes are
  its own listing's, the sha256 FunSuite's of the files downloaded on 2026-10-21). A file that does not match is deleted
  and setup fails. ``funsuite_dbcan_manifest.json`` is written last.
* **Pre-flight** (:func:`check_dbcan_health`): the env's interpreter, ``run_dbcan`` and ``diamond`` in its ``bin/``,
  ``dbcan`` :data:`DBCAN_VERSION`, pyhmmer :data:`PYHMMER_VERSION` and DIAMOND :data:`DIAMOND_VERSION` there, and an
  installation whose manifest records these pins with every file at its pinned size. Nothing is downloaded.
* **Run** (:func:`run_cazyme_annotation`): ``run_dbcan CAZyme_annotation --mode protein`` with its three methods (CAZy
  DIAMOND, dbCAN HMM, dbCAN-sub HMM), upstream's thresholds written out (``TOOL_DEFAULTS["dbcan"]``), no SignalP and no
  topology (``--no-run_signalp --no-run_deeptmhmm``: BGC Annotate's localization annotator owns them, T275) and no
  CAZyme gene clusters (``gff_process`` / ``cgc_finder`` are never called). Offline: ``CAZyme_annotation`` has no network
  code. :func:`read_hmm_results`, :func:`read_sub_results`, :func:`read_diamond_results` and :func:`read_overview` read its
  four tables.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .defaults import TOOL_DEFAULTS
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_installation, run_process
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import distribution_version, env_bin_dir, module_status, tool_subprocess_env, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_DBCAN_DIR``).
TOOL = "dbcan"
#: The tool name rows and records carry, and the name in the provenance label (``upstream:run_dbcan@<version>``).
TOOL_NAME = "run_dbcan"
METHOD_TOOL = "run_dbcan"
#: Where ``funsuite cazy`` writes in a sample's results tree when it is given a sample.
CAZY_DIR = "cazy"

DBCAN_ENV_VAR = "FUNSUITE_DBCAN_ENV"
DBCAN_ENV_FILE = "workflow/envs/dbcan.yaml"
DBCAN_ENV_NAME = "funsuite-dbcan"

# ---------------------------------------------------------------------------------------------
# Upstream pins (read on 2026-10-21 from the GitHub API, PyPI, bioconda and the tag's sources)
# ---------------------------------------------------------------------------------------------

DBCAN_REPO_URL = "https://github.com/bcb-unl/run_dbcan"
#: The newest release (GitHub release ``v5.2.9`` of 2026-05-27; PyPI and bioconda ``dbcan`` 5.2.9), its commit, and the
#: versions of its env file: pyhmmer as its ``pyproject.toml`` pins it, DIAMOND the newest release bioconda builds for
#: osx-arm64, osx-64 and linux-64 (upstream pins none; 2.2.7 and 2.2.8 have no osx-64 build; 2.2.8 wrote byte-identical
#: tables on the 177 BGC proteins of NC_007199.1, measured).
DBCAN_VERSION = "5.2.9"
DBCAN_TAG = "v5.2.9"
DBCAN_COMMIT = "614c93f896939042ae5bd574b9c6b971e80803f6"
PYHMMER_VERSION = "0.11.0"
DIAMOND_VERSION = "2.2.6"

#: The database release 5.2.9 pins (``S3_DATABASE_RELEASE``) and where its own ``--aws_s3`` downloader reads it.
DATABASE_RELEASE = "db_v5-2-9_5-5-2026"
DATABASE_URL = f"https://dbcan.s3.us-west-2.amazonaws.com/{DATABASE_RELEASE}"
#: The four files of ``DATABASES_CAZYME_S3`` (the set ``run_dbcan database --no-cgc`` installs), under the names the
#: downloader gives them: ``name -> (size in bytes, sha256)``. The sizes are the bucket's own listing of 2026-10-21; the
#: sha256 were computed on the files downloaded that day (the bucket publishes none; its ETags are md5 sums of single-part
#: uploads, and dbCAN-sub's was a multipart upload).
DATA_FILES: dict[str, tuple[int, str]] = {
    "CAZy.dmnd": (2_177_198_564, "aed31a864ee6fed9a5550eb34750b51f379cf151013f50a9cccd5bf2499b4662"),
    "dbCAN.hmm": (129_842_960, "396c791fb13defab152864d8046687ef03b492937ec6f9bbab008bc77cbaa7a5"),
    "dbCAN-sub.hmm": (5_132_429_983, "8e58b944108272142b57c0c260f996220b4f11c8ef290896a46d67dba6ab5136"),
    "fam-substrate-mapping.tsv": (94_399, "6d31a84cac27dec72a3d0f209b81291336bccb8572abc5acb995d71f54df03dc"),
}
DIAMOND_DB = "CAZy.dmnd"
HMM_DB = "dbCAN.hmm"
SUB_DB = "dbCAN-sub.hmm"
SUBSTRATE_TABLE = "fam-substrate-mapping.tsv"
#: What each file is, recorded with its sha256 in every tool run. No file states a release of its own
#: (``version_source`` ``pinned``); identified on 2026-10-21: ``dbCAN.hmm`` is byte for byte the site's
#: ``dbCAN-HMMdb-V14.txt`` (the same sha256; 875 models, HMMdb V14 of 2025-08-26, built on CAZyDB 07/10/2025);
#: ``CAZy.dmnd`` holds 4,098,879 sequences, the count the site gives V14's CAZyDB for DIAMOND (``diamond dbinfo``; the
#: release also holds ``CAZyDB.07242025.fa``, not downloaded); ``dbCAN-sub.hmm`` holds 53,411 models and has the size of
#: the site's ``dbCAN_sub_2025.hmm``; the substrate table has 1,017 rows. The site released HMMdb V15 (CAZyDB 07/24/2026) on
#: 2026-08-06, which no run_dbcan release pins yet.
DATABASE_IDENTITY: dict[str, dict[str, str]] = {
    DIAMOND_DB: {"name": "CAZy DIAMOND database", "version": "HMMdb V14 release (CAZyDB 2025, 4098879 sequences)"},
    HMM_DB: {"name": "dbCAN HMMdb", "version": "V14 (875 HMMs)"},
    SUB_DB: {"name": "dbCAN-sub HMMdb", "version": "dbCAN_sub_2025 (53411 models)"},
    SUBSTRATE_TABLE: {"name": "dbCAN-sub substrate mapping", "version": DATABASE_RELEASE},
}
MANIFEST_FILE = "funsuite_dbcan_manifest.json"
#: The version of the manifest's layout and of the checks below.
INSTALLER_VERSION = "1"

SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {DBCAN_ENV_FILE} (conda env '{DBCAN_ENV_NAME}') and stores "
    f"{DBCAN_ENV_VAR} in the funsuite environments; otherwise point {DBCAN_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)

#: The programs the env's ``bin/`` must hold: the package's entry point and the DIAMOND it searches with.
ENV_PROGRAMS: tuple[str, ...] = ("run_dbcan", "diamond")
#: Import names probed in the env -> distribution names (the package and the libraries ``CAZyme_annotation`` imports).
ENV_PACKAGES: dict[str, str] = {"dbcan": "dbcan", "pyhmmer": "pyhmmer", "pandas": "pandas", "Bio": "biopython", "psutil": "psutil"}


class DbcanError(RuntimeError):
    """run_dbcan could not run or answered something FunSuite cannot read."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def dbcan_root() -> Path:
    """The database directory (``FUNSUITE_DBCAN_DIR``, else ``third_party/dbcan``)."""
    return tool_asset_root(TOOL)


def dbcan_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_DBCAN_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(DBCAN_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): unset, or its interpreter or a program missing."""
    bin_dir = dbcan_env_bin()
    if bin_dir is None:
        return f"The run_dbcan environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(DBCAN_ENV_VAR)}"
    missing = [name for name in ("python", *ENV_PROGRAMS) if not (bin_dir / name).is_file()]
    if missing:
        return f"{DBCAN_ENV_VAR} names {bin_dir}, which lacks {', '.join(missing)}: {HELPER_ENV_HINT}."
    return None


def _env_or_raise() -> Path:
    problem = env_problem()
    if problem:
        raise DbcanError(problem)
    bin_dir = dbcan_env_bin()
    assert bin_dir is not None
    return bin_dir


def run_environment(bin_dir: Path, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a run_dbcan process: its env's ``bin/`` first on ``PATH`` (upstream starts ``diamond`` by name),
    without ``PYTHONPATH`` / ``PYTHONHOME``."""
    return tool_subprocess_env(bin_dir, base)


# ---------------------------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------------------------


def dbcan_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The run_dbcan version as the installed program states it (``run_dbcan version`` prints ``dbCAN version: 5.2.9``)."""
    result = run_process([str(bin_dir / "run_dbcan"), "version"], limit=limit, capture_output=True, text=True, env=run_environment(bin_dir))
    found = re.search(r"dbCAN version:\s*(\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise DbcanError(f"'run_dbcan version' of {bin_dir} gave no version (exit {result.returncode})")
    return found.group(1)


def diamond_version(bin_dir: Path, limit: TimeLimit) -> str:
    """The DIAMOND of the env, as ``diamond version`` prints it (``diamond version 2.2.6`` -> ``2.2.6``)."""
    result = run_process([str(bin_dir / "diamond"), "version"], limit=limit, capture_output=True, text=True)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise DbcanError(f"'diamond version' of {bin_dir} gave no version (exit {result.returncode})")
    return found.group(1)


# ---------------------------------------------------------------------------------------------
# The installation and its pre-flight
# ---------------------------------------------------------------------------------------------


def sha256_of(path: Path, chunk_size: int = 16 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def pinned_manifest() -> dict[str, Any]:
    """What the manifest of an installation made from these pins records."""
    return {
        "installer_version": INSTALLER_VERSION,
        "run_dbcan": DBCAN_VERSION,
        "database_release": DATABASE_RELEASE,
        "database_url": DATABASE_URL,
        "files": {name: {"size": size, "sha256": digest} for name, (size, digest) in DATA_FILES.items()},
    }


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes the installation in ``root`` not the one these pins make (empty: it is): the manifest's pins, and
    every file at its pinned size. The sha256 are computed at setup only (7.4 GB)."""
    errors: list[str] = []
    expected = pinned_manifest()
    for key in ("installer_version", "run_dbcan", "database_release", "database_url", "files"):
        if manifest.get(key) != expected[key]:
            shown = "the files of DATA_FILES" if key == "files" else expected[key]
            errors.append(f"{root} was installed for another {key.replace('_', ' ')} than this package pins ({shown})")
    for name, (size, _digest) in DATA_FILES.items():
        path = root / name
        if not path.is_file():
            errors.append(f"{path} is missing")
        elif path.stat().st_size != size:
            errors.append(f"{path} has {path.stat().st_size} bytes, not the pinned {size}")
    return errors


def asset_problems(root: Path | None = None) -> list[str]:
    """The database problems the pre-flight reports (empty: the databases are ready)."""
    root = root or dbcan_root()
    manifest_file = root / MANIFEST_FILE
    if not manifest_file.is_file():
        return [f"The dbCAN databases are not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}{asset_root_hint(TOOL)}"]
    errors = manifest_problems(manifest, root)
    return ["; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}"] if errors else []


def check_dbcan_health() -> dict[str, Any]:
    """Health record of the ``dbcan`` tool id (the ``check_tool_health`` shape): the helper env (its interpreter,
    ``run_dbcan`` and ``diamond`` in its ``bin/``, the packages, dbcan :data:`DBCAN_VERSION`, pyhmmer
    :data:`PYHMMER_VERSION` and DIAMOND :data:`DIAMOND_VERSION`) and the installed databases (:func:`asset_problems`).
    Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = asset_problems()
    status["assets"]["dbcan_databases"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)

    bin_dir = dbcan_env_bin()
    python = None if bin_dir is None else bin_dir / "python"
    status["binaries"]["dbcan_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for name in ENV_PROGRAMS:
            status["binaries"][name] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(f"run_dbcan helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(DBCAN_ENV_VAR)}")
        return status
    assert bin_dir is not None
    for name in ENV_PROGRAMS:
        found = (bin_dir / name).is_file() and os.access(bin_dir / name, os.X_OK)
        status["binaries"][name] = found
        if not found:
            status["ready"] = False
            status["errors"].append(f"'{name}' not found in {bin_dir}: {HELPER_ENV_HINT}.")
    status["packages"].update(module_status(python, ENV_PACKAGES))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the run_dbcan environment {python}: {', '.join(missing)}. They are installed when "
            f"{DBCAN_ENV_FILE} is created; nothing is installed at run time."
        )
        return status
    versions: dict[str, str | None] = {}
    for distribution, pinned in (("dbcan", DBCAN_VERSION), ("pyhmmer", PYHMMER_VERSION)):
        found_version = distribution_version(python, distribution)
        versions[distribution] = found_version
        if found_version != pinned:
            status["ready"] = False
            status["errors"].append(
                f"{distribution} {found_version or '(not installed)'} in {python}, but {pinned} is pinned "
                f"(run_dbcan {DBCAN_TAG}). Recreate the environment from {DBCAN_ENV_FILE}; nothing is installed at run time."
            )
    status["version"] = versions.get("dbcan")
    if status["binaries"].get("diamond"):
        try:
            dmnd: str | None = diamond_version(bin_dir, TimeLimit.probe(f"'diamond version' of {bin_dir}"))
        except (DbcanError, OSError, ToolTimeoutError) as exc:
            dmnd = None
            status["errors"].append(str(exc))
            status["ready"] = False
        status["versions"] = {"run_dbcan": versions.get("dbcan"), "pyhmmer": versions.get("pyhmmer"), "DIAMOND": dmnd}
        if dmnd is not None and dmnd != DIAMOND_VERSION:
            status["ready"] = False
            status["errors"].append(
                f"DIAMOND {dmnd} in {bin_dir}, but {DIAMOND_VERSION} is pinned. Recreate the environment from {DBCAN_ENV_FILE}."
            )
    return status


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def verify_files(root: Path, reporter: PipelineReporter | None = None) -> dict[str, dict[str, Any]]:
    """Check every pinned file's size and sha256; a file that does not match is deleted and the setup fails."""
    checked: dict[str, dict[str, Any]] = {}
    for name, (size, digest) in DATA_FILES.items():
        path = root / name
        if not path.is_file():
            raise DbcanError(f"upstream's downloader left no {path}. {SETUP_HINT}")
        found_size = path.stat().st_size
        found = sha256_of(path) if found_size == size else None
        if found != digest:
            path.unlink()
            what = f"sha256 {found}" if found is not None else f"{found_size} bytes"
            raise DbcanError(
                f"{path} has {what}, not the pinned {digest if found is not None else size}: it was deleted. The bucket's "
                f"file of {DATABASE_RELEASE} is not the one pinned on 2026-10-21 (upstream publishes no checksum): review "
                "DATA_FILES in src/funsuite_bgc_np/dbcan.py before installing another release."
            )
        _say(f"{name}: {size} bytes, sha256 {digest[:12]}... as pinned", reporter)
        checked[name] = {"size": size, "sha256": digest}
    return checked


def bootstrap_dbcan(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools dbcan``: download the databases of :data:`DATABASE_RELEASE` with upstream's ``run_dbcan
    database --aws_s3 --no-cgc`` (run in the helper env), check every file against its pin and write the manifest. An
    installation that is already complete for these pins is kept; upstream's downloader keeps a file whose size is the
    bucket's and resumes a partial one."""
    root = dbcan_root()
    if not asset_problems(root):
        _say(f"{TOOL}: dbCAN databases {DATABASE_RELEASE} present in {root}", reporter)
        return root
    bin_dir = _env_or_raise()
    root.mkdir(parents=True, exist_ok=True)
    (root / MANIFEST_FILE).unlink(missing_ok=True)
    total = sum(size for size, _ in DATA_FILES.values())
    missing = sum(size for name, (size, _) in DATA_FILES.items() if not ((root / name).is_file() and (root / name).stat().st_size == size))
    _say(
        f"{TOOL}: downloading the dbCAN databases {DATABASE_RELEASE} of run_dbcan {DBCAN_VERSION} ({DATABASE_URL}) into {root} "
        f"with upstream's 'run_dbcan database --aws_s3 --no-cgc': {missing / 1e9:.1f} of {total / 1e9:.1f} GB to fetch",
        reporter,
    )
    command = [str(bin_dir / "run_dbcan"), "database", "--db_dir", str(root), "--aws_s3", "--no-cgc"]
    result = run_installation(command, what="the dbCAN database download", env=run_environment(bin_dir), check=False)
    if result.returncode != 0:
        raise DbcanError(f"upstream's 'run_dbcan database' failed (exit {result.returncode}); rerun 'funsuite setup --tools {TOOL}'")
    files = verify_files(root, reporter)
    manifest = {**pinned_manifest(), "files": files, "identity": DATABASE_IDENTITY, "command": ["run_dbcan", "database", "--db_dir", "<root>", "--aws_s3", "--no-cgc"]}
    part = root / f".{MANIFEST_FILE}.part"
    part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, root / MANIFEST_FILE)
    _say(f"{TOOL}: dbCAN databases {DATABASE_RELEASE} installed in {root} ({total / 1e9:.1f} GB)", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------------------------

#: The tables ``CAZyme_annotation`` writes in its output directory (``dbcan/constants/base_constants.py``) and the input
#: copy it makes there (removed after a run: it is the query FunSuite wrote).
OVERVIEW_FILE = "overview.tsv"
DIAMOND_FILE = "diamond.out"
HMM_FILE = "dbCAN_hmm_results.tsv"
SUB_FILE = "dbCANsub_hmm_results.tsv"
SUB_RAW_FILE = "dbCANsub_hmm_raw.tsv"
INPUT_COPY = "uniInput.faa"
#: The header of each table in run_dbcan 5.2.9 (``dbcan/constants/*``): checked against the file's first line.
HMM_COLUMNS: tuple[str, ...] = (
    "HMM Name", "HMM Length", "Target Name", "Target Length", "i-Evalue", "HMM From", "HMM To", "Target From", "Target To", "Coverage", "HMM File Name",
)
SUB_COLUMNS: tuple[str, ...] = (
    "Subfam Name", "Subfam Composition", "Subfam EC", "Substrate", "HMM Length", "Target Name", "Target Length", "i-Evalue",
    "HMM From", "HMM To", "Target From", "Target To", "Coverage", "HMM File Name",
)
DIAMOND_COLUMNS: tuple[str, ...] = (
    "Gene ID", "CAZy ID", "% Identical", "Length", "Mismatches", "Gap Open", "Gene Start", "Gene End", "CAZy Start", "CAZy End", "E Value", "Bit Score",
)
OVERVIEW_COLUMNS: tuple[str, ...] = ("Gene ID", "EC#", "dbCAN_hmm", "dbCAN_sub", "DIAMOND", "#ofTools", "Recommend Results", "Substrate")
#: The three methods of ``CAZyme_annotation`` (its ``--methods`` values) and the names FunSuite records them under.
METHODS: dict[str, str] = {"hmm": "hmm", "dbCANsub": "dbcan_sub", "diamond": "diamond"}


def options() -> dict[str, Any]:
    """The run_dbcan options of every run: ``TOOL_DEFAULTS["dbcan"]`` (a constant of the code), without FunSuite's own
    agreement threshold."""
    return {key: value for key, value in TOOL_DEFAULTS["dbcan"].items() if key != "min_methods_agree"}


def option_arguments(settings: Mapping[str, Any] | None = None) -> list[str]:
    """The options as ``run_dbcan CAZyme_annotation`` arguments (each a flag of the pinned 5.2.9 command)."""
    s = dict(options() if settings is None else settings)
    return [
        "--mode", str(s["mode"]),
        "--methods", ",".join(s["methods"]),
        "--e_value_threshold", f"{float(s['e_value_threshold']):g}",
        "--e_value_threshold_dbcan", f"{float(s['e_value_threshold_dbcan']):g}",
        "--coverage_threshold_dbcan", f"{float(s['coverage_threshold_dbcan']):g}",
        "--e_value_threshold_dbsub", f"{float(s['e_value_threshold_dbsub']):g}",
        "--coverage_threshold_dbsub", f"{float(s['coverage_threshold_dbsub']):g}",
        "--no-run_signalp",
        "--no-run_deeptmhmm",
    ]


def cazyme_command(run_dbcan: str | Path, fasta: str | Path, out_dir: str | Path, db_dir: str | Path, cpus: int) -> list[str]:
    """``run_dbcan CAZyme_annotation`` on a protein FASTA, writing its tables to ``out_dir``."""
    return [
        str(run_dbcan),
        "CAZyme_annotation",
        "--input_raw_data", str(fasta),
        "--output_dir", str(out_dir),
        "--db_dir", str(db_dir),
        *option_arguments(),
        "--threads", str(max(1, int(cpus))),
    ]


def display_command(cpus: int) -> list[str]:
    """A run's command line as a record shows it: the database directory and the run's files under placeholders."""
    return cazyme_command("run_dbcan", "<query>.faa", "<chunk>", "<dbcan>", cpus)


def _read_table(path: Path, columns: Sequence[str]) -> list[dict[str, str]]:
    """The rows of one of run_dbcan's TSV tables; a header that is not ``columns`` is an error."""
    if not path.is_file():
        raise DbcanError(f"run_dbcan wrote no {path.name}")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        header = next(reader, None)
        if header is None:
            raise DbcanError(f"{path}: empty (run_dbcan writes a header even without hits)")
        if tuple(header) != tuple(columns):
            raise DbcanError(f"{path}: the header {tuple(header)!r} is not run_dbcan {DBCAN_VERSION}'s ({len(columns)} columns)")
        rows: list[dict[str, str]] = []
        for parts in reader:
            if not parts or not any(parts):
                continue
            if len(parts) != len(columns):
                raise DbcanError(f"{path}: a row of {len(parts)} columns where {len(columns)} are expected: {parts[:3]!r}")
            rows.append(dict(zip(columns, parts, strict=True)))
    return rows


def _model_name(raw: str) -> str:
    """A model name as run_dbcan's overview writes it: the ``.hmm`` suffix of the HMM file's entry dropped."""
    return raw.split(".hmm")[0] if ".hmm" in raw else raw


@dataclass(frozen=True)
class HmmHit:
    """One domain hit of a dbCAN or dbCAN-sub HMM on a protein (run_dbcan's pyhmmer ``hmmsearch``, Z = the number of
    models, so the E-value does not depend on how many proteins one run holds)."""

    model: str
    query: str
    q_start: int
    q_end: int
    q_length: int
    evalue: float
    model_length: int
    model_from: int
    model_to: int
    model_coverage: float
    substrates: tuple[str, ...] = ()
    ec: tuple[tuple[str, int], ...] = ()
    composition: tuple[tuple[str, int], ...] = ()


def _int(value: str) -> int:
    return int(float(value))


def read_hmm_results(path: Path) -> list[HmmHit]:
    """``dbCAN_hmm_results.tsv``: the dbCAN HMM domain hits (``HMM Name`` without ``.hmm``; run_dbcan already names every
    GT2 subfamily HMM ``GT2``)."""
    return [
        HmmHit(
            model=_model_name(row["HMM Name"]),
            query=row["Target Name"],
            q_start=_int(row["Target From"]),
            q_end=_int(row["Target To"]),
            q_length=_int(row["Target Length"]),
            evalue=float(row["i-Evalue"]),
            model_length=_int(row["HMM Length"]),
            model_from=_int(row["HMM From"]),
            model_to=_int(row["HMM To"]),
            model_coverage=float(row["Coverage"]),
        )
        for row in _read_table(path, HMM_COLUMNS)
    ]


def _counted(value: str) -> tuple[tuple[str, int], ...]:
    """``GH5_7:30;GH5_2:4`` -> ``(("GH5_7", 30), ("GH5_2", 4))`` (``-``: none); a part without a count is kept with 0."""
    found: list[tuple[str, int]] = []
    for part in (value or "-").split(";"):
        part = part.strip()
        if not part or part == "-":
            continue
        name, _, count = part.rpartition(":")
        if not name:
            name, count = count, "0"
        found.append((name, int(count) if count.isdigit() else 0))
    return tuple(found)


def read_sub_results(path: Path) -> list[HmmHit]:
    """``dbCANsub_hmm_results.tsv``: the dbCAN-sub HMM hits, with the substrates, EC numbers and CAZy subfamily
    composition run_dbcan derives from the model's name and its substrate table (``Substrate`` ``-``: none)."""
    hits: list[HmmHit] = []
    for row in _read_table(path, SUB_COLUMNS):
        substrates = tuple(dict.fromkeys(s.strip() for s in row["Substrate"].split(";") if s.strip() and s.strip() != "-"))
        hits.append(
            HmmHit(
                model=_model_name(row["Subfam Name"]),
                query=row["Target Name"],
                q_start=_int(row["Target From"]),
                q_end=_int(row["Target To"]),
                q_length=_int(row["Target Length"]),
                evalue=float(row["i-Evalue"]),
                model_length=_int(row["HMM Length"]),
                model_from=_int(row["HMM From"]),
                model_to=_int(row["HMM To"]),
                model_coverage=float(row["Coverage"]),
                substrates=substrates,
                ec=_counted(row["Subfam EC"]),
                composition=_counted(row["Subfam Composition"]),
            )
        )
    return hits


@dataclass(frozen=True)
class DiamondHit:
    """The CAZy DIAMOND hit of a protein (``--max-target-seqs 1``)."""

    query: str
    subject: str
    identity: float
    length: int
    q_start: int
    q_end: int
    s_start: int
    s_end: int
    evalue: float
    bitscore: float


def read_diamond_results(path: Path) -> list[DiamondHit]:
    """``diamond.out``: the CAZy DIAMOND hits as run_dbcan wrote them (``CAZy ID`` is the subject's whole name)."""
    return [
        DiamondHit(
            query=row["Gene ID"],
            subject=row["CAZy ID"],
            identity=float(row["% Identical"]),
            length=_int(row["Length"]),
            q_start=_int(row["Gene Start"]),
            q_end=_int(row["Gene End"]),
            s_start=_int(row["CAZy Start"]),
            s_end=_int(row["CAZy End"]),
            evalue=float(row["E Value"]),
            bitscore=float(row["Bit Score"]),
        )
        for row in _read_table(path, DIAMOND_COLUMNS)
    ]


def read_overview(path: Path) -> dict[str, dict[str, str]]:
    """``overview.tsv`` by protein: run_dbcan's own summary (the families each method named, ``#ofTools`` and its
    ``Recommend Results``)."""
    found: dict[str, dict[str, str]] = {}
    for row in _read_table(path, OVERVIEW_COLUMNS):
        if row["Gene ID"] in found:
            raise DbcanError(f"{path}: the protein {row['Gene ID']} has two rows")
        found[row["Gene ID"]] = row
    return found


@dataclass(frozen=True)
class CazymeRun:
    """What one run read back: each method's hits by protein, run_dbcan's overview and the command."""

    hmm: dict[str, list[HmmHit]]
    sub: dict[str, list[HmmHit]]
    diamond: dict[str, list[DiamondHit]]
    overview: dict[str, dict[str, str]]
    command: list[str]


def _by_query(hits: Sequence[Any]) -> dict[str, list[Any]]:
    grouped: dict[str, list[Any]] = {}
    for hit in hits:
        grouped.setdefault(hit.query, []).append(hit)
    return grouped


def read_run(workdir: Path) -> CazymeRun:
    """The four tables of a run's output directory."""
    return CazymeRun(
        hmm=_by_query(read_hmm_results(workdir / HMM_FILE)),
        sub=_by_query(read_sub_results(workdir / SUB_FILE)),
        diamond=_by_query(read_diamond_results(workdir / DIAMOND_FILE)),
        overview=read_overview(workdir / OVERVIEW_FILE),
        command=[],
    )


def run_cazyme_annotation(proteins: Sequence[tuple[str, str]], workdir: Path, cpus: int, limit: TimeLimit, root: Path | None = None) -> CazymeRun:
    """Run ``run_dbcan CAZyme_annotation`` on ``proteins`` (``(query id, sequence)``): its tables are written to
    ``workdir`` (its copy of the input is removed), the query FASTA to a directory beside it that is removed afterwards.
    Raises on any failure, a failed method included (run_dbcan 5.2.9 exits non-zero when one fails)."""
    bin_dir = _env_or_raise()
    root = root or dbcan_root()
    problems = asset_problems(root)
    if problems:
        raise DbcanError(problems[0])
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix=".dbcan-", dir=workdir.parent) as tmp:
        query = Path(tmp) / "query.faa"
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        command = cazyme_command(bin_dir / "run_dbcan", query, workdir, root, cpus)
        result = run_process(command, limit=limit, capture_output=True, text=True, cwd=tmp, env=run_environment(bin_dir))
    if result.returncode != 0:
        tail = "\n".join(((result.stdout or "") + "\n" + (result.stderr or "")).strip().splitlines()[-12:])
        raise DbcanError(f"run_dbcan failed (exit {result.returncode}): {tail}")
    (workdir / INPUT_COPY).unlink(missing_ok=True)
    run = read_run(workdir)
    wanted = {name for name, _ in proteins}
    stray = sorted((set(run.hmm) | set(run.sub) | set(run.diamond) | set(run.overview)) - wanted)
    if stray:
        raise DbcanError(f"run_dbcan named the protein {stray[0]!r}, which this run did not ask about")
    return CazymeRun(hmm=run.hmm, sub=run.sub, diamond=run.diamond, overview=run.overview, command=display_command(cpus))


def remove_tree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
