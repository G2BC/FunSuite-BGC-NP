"""FunVFPred wrapper: the installation, the pre-flight and the driver launcher of BGC Annotate's animal-track virulence classifier (T683, board decision 79).

FunVFPred (Kaur & Acharya, "FunVFPred: Predicting fungal virulence factors using a unified representation learning model", *iScience* 29(9):117217,
2026, doi:10.1016/j.isci.2026.117217; https://github.com/ekjotkaurm/FunVFPred, code MIT) is a random forest of 100 trees on the amino-acid composition, a
dipeptide deviation and the UniRep embedding (TAPE's ``babbler-1900``) of a protein, trained on 616 virulence factors of eight *Candida* species (Saccharomycotina,
from DFVF, Victors and PHI-base) against 57,841 putatively non-virulent proteins of the same species, balanced 1:1. It is the only predictor with human-pathogen
training material that FunSuite wraps, and it is still one step removed from the organisms it is asked about: the clade it was trained on is not the one it is applied
to (Pezizomycotina), and its one test outside Candida is on *Aspergillus fumigatus* (accuracy 0.625 to 0.6875, MCC 0.38 to 0.48 on 73 + 73 proteins, Table 5 of the paper).
The annotator that uses it is :mod:`funsuite_bgc_np.bgc_annotate.funvfpred` (``funvfpred``, host-gated to ``host_context`` animal or both, E5 until T688 measures it);
this module is what it and ``funsuite setup`` share.

**Nothing of upstream is modified, vendored or re-implemented.** The repository publishes no release, no tag and no weights. ``funsuite setup --tools funvfpred``
(:func:`bootstrap_funvfpred`) downloads, each file pinned by size and sha256 in ``resources/funvfpred/funvfpred_files.tsv``: upstream's ``predict_virulence.py`` and
``LICENSE`` at commit :data:`FUNVFPRED_COMMIT` of the code repository (its head on 2025-06-12; there is no later commit); the trained forest ``rf_model.joblib``, which
the authors publish in their separate ``FunVFPred-GUI`` repository (commit :data:`FUNVFPRED_GUI_COMMIT`; its Streamlit app loads exactly this file, with scikit-learn
1.6.1, which the pickle records); and the two files of the UniRep model that TAPE (``tape-proteins`` 0.5) downloads at run time from ``s3.amazonaws.com/songlabdata``
(:data:`UNIREP_FILES`): a download that setup does instead, so that **nothing is fetched at run time**. They go into ``third_party/funvfpred``
(``FUNSUITE_FUNVFPRED_DIR``). :class:`FunvfpredDriver` runs :mod:`funsuite_bgc_np.funvfpred_driver` in the helper environment ``funsuite-funvfpred``
(``workflow/envs/funvfpred.yaml``: python 3.12, PyTorch 2.7.0 CPU, scikit-learn 1.6.1, numpy 2.0.2, the versions of the authors' Docker image but for python, and
``tape-proteins`` installed hash-checked by ``funvfpred.post-deploy.sh``; reached through ``FUNSUITE_FUNVFPRED_ENV``): JSON in, JSON out, upstream's own feature
functions and ``joblib.load`` of the forest. :func:`check_funvfpred_health` is the pre-flight every execution path runs first: it verifies and downloads nothing.

**Licence of what is installed.** The code is MIT ("Copyright (c) 2024 ekjotkaurm", ``code/LICENSE``). The forest is published in the authors' ``FunVFPred-GUI``
repository, which states **no licence**; it was trained by the same authors (that repository's README credits "Model development and core script creation" to
Ekjot Kaur) with the MIT repository's training script on its data, and is downloaded for each user at setup, never redistributed. The UniRep files are the converted
weights that TAPE (BSD-3-Clause, "Data, weights, and code for running the TAPE benchmark") hosts; they carry no licence file of their own and the original UniRep
repository declares none. Both are flagged for decision 13's review in ``docs/third_party_licenses.md`` and ``NOTICE``, and setup prints the notice before it downloads.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .funvfpred_driver import PROTOCOL_VERSION
from .reporting import TimeLimit, guard_process
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import (
    distribution_version,
    module_status,
    tool_subprocess_env,
    unmet_requirements,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.funvfpred")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API and the downloaded files on 2026-11-05)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "funvfpred"
FUNVFPRED_TOOL = "FunVFPred"
FUNVFPRED_METHOD_TOOL = "funvfpred"
#: The code repository (MIT) and the commit every code file is pinned to: its head on 2025-06-12 ("Update predict_virulence.py"); the repository has no tag or release,
#: so the abbreviated commit is the version a row records.
FUNVFPRED_REPO_URL = "https://github.com/ekjotkaurm/FunVFPred"
FUNVFPRED_COMMIT = "1909ded170096a599b9edcbcb90853fbbb0f5e5a"
FUNVFPRED_VERSION = FUNVFPRED_COMMIT[:7]
#: The authors' GUI repository, the only place the trained forest is published (its head on 2025-06-17: "Add files via upload"), and the path of the file in it.
FUNVFPRED_GUI_REPO_URL = "https://github.com/ekjotkaurm/FunVFPred-GUI"
FUNVFPRED_GUI_COMMIT = "c3baf5d739553ba7089ce8e769816482dd20cb8c"
FUNVFPRED_PAPER_DOI = "10.1016/j.isci.2026.117217"
FUNVFPRED_PAPER = "Kaur & Acharya, iScience 29(9):117217, 2026"
#: The model a row names: the forest, and the embedding it was trained on.
MODEL_NAME = "FunVFPred random forest (AAC + DDE + UniRep babbler-1900)"
#: What the paper states of the training, for the rows and the docs (verified in the article's text on 2026-11-05).
TRAINING_CLADE = "Saccharomycotina"
TRAINING_SPECIES = (
    "Candida albicans",
    "Candida glabrata",
    "Candida tropicalis",
    "Candida parapsilosis",
    "Candida dubliniensis",
    "Candida orthopsilosis",
    "Candida metapsilosis",
    "Pichia kudriavzevii",
)
TRAINING_SOURCES = ("DFVF", "Victors", "PHI-base")
TRAINING_POSITIVES = 616
TRAINING_NEGATIVES = 57_841
EVALUATED_ON = "Aspergillus fumigatus"
#: The paper's own evaluation on A. fumigatus (Table 5, random forest, AAC + DDE + UniRep): 73 virulent and 73 non-virulent proteins, balanced by undersampling.
PAPER_EVALUATION: dict[str, Any] = {
    "species": EVALUATED_ON,
    "virulent": 73,
    "non_virulent": 73,
    "accuracy": 0.6250,
    "mcc": 0.3779,
    "auc_roc": 0.8125,
    "source": "Table 5 of the paper (AAC + DDE + UniRep random forest)",
}

FUNVFPRED_ENV_VAR = "FUNSUITE_FUNVFPRED_ENV"
FUNVFPRED_DIR_VAR = asset_dir_variable(TOOL)
FUNVFPRED_ENV_FILE = "workflow/envs/funvfpred.yaml"
FUNVFPRED_ENV_NAME = "funsuite-funvfpred"
FUNVFPRED_MANIFEST = "funsuite_funvfpred_manifest.json"
#: The directory of a sample's results ``funsuite funvfpred`` writes (``<sample>/funvfpred/``).
SAMPLE_DIR = "funvfpred"

#: The files table (package data, ``resources/funvfpred/funvfpred_files.tsv``): path under the asset root, size, sha256 and URL of each pinned file.
CODE_DIR = "code"
UPSTREAM_SCRIPT = f"{CODE_DIR}/predict_virulence.py"
CODE_LICENCE = f"{CODE_DIR}/LICENSE"
MODEL_FILE = "model/rf_model.joblib"
UNIREP_CONFIG = "unirep/unirep-base-config.json"
UNIREP_WEIGHTS = "unirep/unirep-base-pytorch_model.bin"
#: The two UniRep files TAPE would download (``tape.models.modeling_unirep.UNIREP_PRETRAINED_*_ARCHIVE_MAP``), as paths of the table.
UNIREP_FILES: tuple[str, ...] = (UNIREP_CONFIG, UNIREP_WEIGHTS)
#: The files whose bytes are executed or unpickled (python code and a joblib pickle): their sha256 is checked by EVERY pre-flight, not only by setup. The 73 MB UniRep
#: weights are read by ``torch.load`` (``weights_only`` since torch 2.6), so only their size is checked at run time.
EXECUTED_FILES: tuple[str, ...] = (UPSTREAM_SCRIPT, MODEL_FILE)

#: The packages the helper environment must provide (``{distribution: module}``) and their pinned versions (``workflow/envs/funvfpred.yaml``; a test keeps the two equal).
FUNVFPRED_PACKAGES: dict[str, str] = {
    "torch": "torch",
    "numpy": "numpy",
    "scikit-learn": "sklearn",
    "joblib": "joblib",
    "pandas": "pandas",
    "biopython": "Bio",
    "tape-proteins": "tape",
}
FUNVFPRED_PINNED_VERSIONS: dict[str, str] = {
    "torch": "2.7.0",
    "numpy": "2.0.2",
    "scikit-learn": "1.6.1",
    "joblib": "1.5.1",
    "pandas": "2.2.3",
    "biopython": "1.85",
    "tape-proteins": "0.5",
}

#: The file run by path in the helper environment (it imports nothing of this package).
FUNVFPRED_DRIVER_SCRIPT = Path(__file__).with_name("funvfpred_driver.py")
FUNVFPRED_DRIVER_NAME = "funvfpred_driver.py"
#: Proteins scored between two progress lines of the driver (each call of upstream's UniRep function loads the embedding model once: about 0.5 s).
PROGRESS_EVERY = 25

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {FUNVFPRED_ENV_FILE} (conda env '{FUNVFPRED_ENV_NAME}') and stores "
    f"{FUNVFPRED_ENV_VAR} in the funsuite environments; otherwise point {FUNVFPRED_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)

LICENCE_NOTICE = (
    "FunVFPred's code is MIT-licensed (code/LICENSE). Its trained random forest is published in the authors' FunVFPred-GUI repository, which states no licence; "
    "the UniRep weights are the converted files that TAPE (BSD-3-Clause) hosts and carry no licence file of their own. Both are downloaded for you, run only as "
    "FunSuite's own process of the helper environment and never redistributed; they are flagged for the maintainers' licence review (docs/third_party_licenses.md)."
)


class FunvfpredError(RuntimeError):
    """FunVFPred could not run, or answered something FunSuite cannot read."""


class FunvfpredDriverError(FunvfpredError):
    """The driver process failed as a whole: no interpreter, a refusal, a crash, or no answer written."""


def funvfpred_method() -> str:
    """``upstream:funvfpred@1909ded``: the provenance label of every value the forest gave."""
    return upstream_method(FUNVFPRED_METHOD_TOOL, FUNVFPRED_VERSION)


# ---------------------------------------------------------------------------------------------
# The pinned files
# ---------------------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def files_table_text() -> str:
    return (resources.files("funsuite_bgc_np") / "resources" / "funvfpred" / "funvfpred_files.tsv").read_text(encoding="utf-8")


def files_table_sha256() -> str:
    return hashlib.sha256(files_table_text().encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def pinned_files() -> dict[str, tuple[int, str, str]]:
    """``{path under the asset root: (size, sha256, url)}`` of the packaged files table."""
    rows = list(csv.DictReader(files_table_text().splitlines(), delimiter="\t"))
    return {row["path"]: (int(row["bytes"]), row["sha256"], row["url"]) for row in rows}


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


def funvfpred_root() -> Path:
    """The asset root: ``FUNSUITE_FUNVFPRED_DIR`` or ``third_party/funvfpred`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def code_dir(root: Path | None = None) -> Path:
    """The kept files of upstream's code repository (``predict_virulence.py``, ``LICENSE``)."""
    return (root or funvfpred_root()) / CODE_DIR


def funvfpred_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_FUNVFPRED_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    raw = os.environ.get(FUNVFPRED_ENV_VAR)
    if not raw:
        return None
    base = Path(raw).expanduser().resolve()
    for candidate in (base / "python", base / "bin" / "python"):
        if candidate.is_file():
            return candidate
    return base / "bin" / "python"


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

FUNVFPRED_ASSET_KEYS: tuple[str, ...] = ("files",)


def funvfpred_asset_problems(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`FUNVFPRED_ASSET_KEYS`); every list empty when the assets are ready.

    ``files``: the manifest ``funsuite setup`` wrote (and the files table it was made from, which must be the one this package carries), and each of
    :func:`pinned_files` at its size; the sha256 of the files that are executed or unpickled (:data:`EXECUTED_FILES`, 1.3 MB) on every call, and of every file
    (the 73 MB UniRep weights too) with ``deep``. Nothing is downloaded.
    """
    root = root or funvfpred_root()
    problems: dict[str, list[str]] = {key: [] for key in FUNVFPRED_ASSET_KEYS}
    hint = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation.{asset_root_hint(TOOL)}"
    manifest_path = root / FUNVFPRED_MANIFEST
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems["files"].append(f"FunVFPred is not installed: {manifest_path} is missing or unreadable. {hint}")
        return problems
    if manifest.get("commit") != FUNVFPRED_COMMIT or manifest.get("files_table_sha256") != files_table_sha256():
        problems["files"].append(
            f"FunVFPred in {root} was installed from another pin than this FunSuite's (commit {manifest.get('commit')!r}, expected {FUNVFPRED_COMMIT}). {hint}"
        )
        return problems
    for name, (size, digest, _url) in pinned_files().items():
        path = root / name
        if not _size_ok(path, size):
            problems["files"].append(f"FunVFPred file missing or changed: {path} (expected {size} bytes). {hint}")
        elif (deep or name in EXECUTED_FILES) and sha256_of(path) != digest:
            problems["files"].append(f"FunVFPred file {path} does not match the pinned sha256 {digest[:12]}...; delete it and run setup again. {hint}")
    return problems


def missing_funvfpred_assets(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """Flat list of :func:`funvfpred_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in funvfpred_asset_problems(root, deep=deep).values() for message in messages]


def funvfpred_deep_problems() -> list[str]:
    """The sha256 comparison of every installed file that ``funsuite setup`` and ``--check-only`` add to what a run checks (reads 74 MB)."""
    return missing_funvfpred_assets(deep=True)


def check_funvfpred_health() -> dict[str, Any]:
    """Health record of the ``funvfpred`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the five pinned files (size; the sha256 of the executed ones); ``binaries`` the helper environment's interpreter; ``packages`` what that
    interpreter can import, every one at its pinned version (:data:`FUNVFPRED_PINNED_VERSIONS`: the stack the features were compared against the authors'
    shipped matrix with), and the requirements of ``tape-proteins`` (it declares ``boto3``, ``tensorboardX``, ``lmdb`` ...). Nothing is downloaded or installed and
    no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = funvfpred_asset_problems()
    for key in FUNVFPRED_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = funvfpred_env_python()
    status["binaries"]["funvfpred_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in FUNVFPRED_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(f"FunVFPred helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(FUNVFPRED_ENV_VAR)}")
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in FUNVFPRED_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the FunVFPred helper environment {python}: {', '.join(missing)}. They are installed "
            f"when {FUNVFPRED_ENV_FILE} is created; nothing is installed at run time."
        )
        return status
    for dist, wanted in FUNVFPRED_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the FunVFPred helper environment {python}, but {wanted} is pinned (the stack the features were checked "
                f"against the authors' with). Recreate the environment from {FUNVFPRED_ENV_FILE}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "tape-proteins")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of tape-proteins are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {FUNVFPRED_ENV_FILE}."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-funvfpred)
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
            f"Review the pins in src/funsuite_bgc_np/resources/funvfpred/funvfpred_files.tsv. {manual}"
        )
    os.replace(part, target)


def _write_manifest(root: Path) -> None:
    manifest = {
        "tool": FUNVFPRED_TOOL,
        "version": FUNVFPRED_VERSION,
        "commit": FUNVFPRED_COMMIT,
        "repository": FUNVFPRED_REPO_URL,
        "gui_repository": FUNVFPRED_GUI_REPO_URL,
        "gui_commit": FUNVFPRED_GUI_COMMIT,
        "licence": LICENCE_NOTICE,
        "paper": f"doi:{FUNVFPRED_PAPER_DOI}",
        "files_table_sha256": files_table_sha256(),
        "files": {name: {"bytes": size, "sha256": digest, "url": url} for name, (size, digest, url) in pinned_files().items()},
    }
    (root / FUNVFPRED_MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def bootstrap_funvfpred(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download FunVFPred's code, its trained forest and the UniRep files it needs (installation only; 74 MB).

    Idempotent: a file that is present with its pinned size and sha256 is left alone; a missing, truncated or different one is downloaded again and verified
    before it replaces anything. The Python packages are **not** installed here: they come from ``workflow/envs/funvfpred.yaml`` (and its post-deploy script)
    when the helper environment is created. Raises ``RuntimeError`` when the result does not pass :func:`missing_funvfpred_assets`.
    """
    root = target_dir or funvfpred_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping FunVFPred {FUNVFPRED_VERSION} (commit {FUNVFPRED_COMMIT[:10]}; the forest from FunVFPred-GUI {FUNVFPRED_GUI_COMMIT[:10]})...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE_NOTICE}", reporter)
    for name, (size, digest, url) in pinned_files().items():
        path = root / name
        if _size_ok(path, size) and sha256_of(path) == digest:
            _say(f"{name} is already present and intact in {root}", reporter)
            continue
        _download(url, path, size, digest, reporter)
    _write_manifest(root)
    remaining = missing_funvfpred_assets(root, deep=True)
    if remaining:
        raise RuntimeError("FunVFPred bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _say(f"FunVFPred assets ready in {root}. Python packages: {HELPER_ENV_HINT}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# The driver
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FunvfpredCall:
    """One protein of the driver's answer: upstream's label and the forest's two probabilities (``None``: the protein was skipped, with the reason)."""

    identifier: str
    length: int
    unirep_truncated: bool
    label: str | None
    probability_virulent: float | None
    probability_non_virulent: float | None
    skipped: str | None

    @property
    def virulent(self) -> bool | None:
        """Whether the forest called the protein a virulence factor (``None``: it was not scored)."""
        return None if self.label is None else self.label == "Virulent"


class FunvfpredDriver:
    """Run :mod:`funsuite_bgc_np.funvfpred_driver` in the helper environment: JSON in, JSON out.

    :meth:`predict` starts one process with the helper environment's interpreter (:func:`funvfpred_env_python`: ``FUNSUITE_FUNVFPRED_ENV``) that loads the
    forest and the UniRep model and scores every sequence it is given. It opens no port and reads no terminal: the request and the answer are two files in a
    temporary directory. ``threads`` is the job's allocation (``None``: every available CPU, T100) for torch's pools. ``time_limit`` bounds each process; past it
    the process group is killed and :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` is raised. The driver's output lines go to ``log`` and to ``on_line``.
    """

    def __init__(
        self,
        root: Path | None = None,
        python: str | Path | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        log: logging.Logger | None = None,
        on_line: Callable[[str], None] | None = None,
    ) -> None:
        self.root = (root or funvfpred_root()).resolve()
        self.python = Path(python) if python else funvfpred_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: How many driver processes this object started (each loads the models once).
        self.runs = 0
        #: What the last answer reported (torch's version, the proteins scored and skipped, the driver's own time).
        self.report: dict[str, Any] = {}

    def environment(self) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of this environment's ``PYTHONPATH``, the thread pools at the job's allocation."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return thread_environment(self.threads, base=env)

    def predict(self, sequences: Sequence[tuple[str, str]]) -> list[FunvfpredCall]:
        """One call per sequence, in order. A refusal or a crash of the driver raises :class:`FunvfpredDriverError` with what it printed; a run past its time limit raises
        :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`."""
        if self.python is None or not Path(self.python).is_file():
            raise FunvfpredDriverError(f"FunVFPred helper environment not configured: {HELPER_ENV_HINT}.{unset_variable_note(FUNVFPRED_ENV_VAR)}")
        problems = missing_funvfpred_assets(self.root)
        if problems:
            raise FunvfpredDriverError("FunVFPred is not ready:\n  - " + "\n  - ".join(problems))
        if not sequences:
            return []
        limit = self.time_limit or TimeLimit.start(TOOL, tool="the FunVFPred driver")
        threads = resolve_cpus(self.threads)
        with tempfile.TemporaryDirectory(prefix="funsuite_funvfpred_") as tmp:
            scratch = Path(tmp)
            request = scratch / "request.json"
            response = scratch / "response.json"
            request.write_text(
                json.dumps(
                    {
                        "version": PROTOCOL_VERSION,
                        "code_dir": str(code_dir(self.root)),
                        "model": str(self.root / MODEL_FILE),
                        "unirep_config": str(self.root / UNIREP_CONFIG),
                        "unirep_weights": str(self.root / UNIREP_WEIGHTS),
                        "sequences": [{"id": name, "sequence": sequence} for name, sequence in sequences],
                        "threads": threads,
                        "progress_every": PROGRESS_EVERY,
                    }
                ),
                encoding="utf-8",
            )
            # -I: isolated mode (this package's directory must not lead sys.path in an environment that has none of its dependencies, and no PYTHON* variable of the
            # caller may change what upstream imports). -B: write no __pycache__ into the environment or the upstream code directory.
            cmd = [str(self.python), "-I", "-B", str(FUNVFPRED_DRIVER_SCRIPT), str(request), str(response)]
            self.log.info("FunVFPred driver: %d sequence(s), with %s on %d thread(s) (the models load once in the process)", len(sequences), self.python, threads)
            tail: deque[str] = deque(maxlen=15)
            self.runs += 1
            try:
                # A driver reads its request from a file, never the terminal (T117).
                proc = subprocess.Popen(
                    cmd,
                    cwd=scratch,
                    env=self.environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                )
            except OSError as exc:
                raise FunvfpredDriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[funvfpred driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise FunvfpredDriverError(f"{FUNVFPRED_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail))
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise FunvfpredDriverError(f"the FunVFPred driver wrote no readable answer: {exc}") from exc
        return self._calls(answer, [name for name, _ in sequences])

    def _calls(self, answer: Any, names: Sequence[str]) -> list[FunvfpredCall]:
        """The driver's answer in the documented shape; anything else is a driver error."""
        if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
            raise FunvfpredDriverError(
                f"the FunVFPred driver answered format version {answer.get('version') if isinstance(answer, dict) else None!r}, expected {PROTOCOL_VERSION}: {str(answer)[:200]}"
            )
        proteins = answer.get("proteins")
        if not isinstance(proteins, list) or [str(p.get("id")) for p in proteins if isinstance(p, dict)] != list(names):
            raise FunvfpredDriverError(f"the FunVFPred driver answered an unexpected payload: {str(answer)[:200]}")
        calls = [parse_call(p) for p in proteins]
        self.report = {key: answer.get(key) for key in ("torch", "python", "threads", "proteins_scored", "proteins_skipped", "wall_time_s")}
        return calls


def parse_call(entry: dict[str, Any]) -> FunvfpredCall:
    """One protein of the driver's answer as a :class:`FunvfpredCall`; a scored protein must carry a label that agrees with the larger probability, a skipped one a reason."""
    identifier = str(entry["id"])
    skipped = entry.get("skipped")
    label = entry.get("label")
    p1, p0 = entry.get("probability_virulent"), entry.get("probability_non_virulent")
    if skipped is not None:
        if label is not None or p1 is not None or p0 is not None or not str(skipped).strip():
            raise FunvfpredError(f"{identifier}: a skipped protein carries a prediction or no reason: {entry!r}")
        return FunvfpredCall(identifier, int(entry["length"]), bool(entry["unirep_truncated"]), None, None, None, str(skipped))
    if label not in ("Virulent", "Non-Virulent") or not isinstance(p1, (int, float)) or not isinstance(p0, (int, float)):
        raise FunvfpredError(f"{identifier}: an unexpected answer {entry!r}")
    if not (0.0 <= p1 <= 1.0 and 0.0 <= p0 <= 1.0) or abs(p0 + p1 - 1.0) > 1e-6:
        raise FunvfpredError(f"{identifier}: the probabilities {p0}, {p1} are not a distribution")
    if (label == "Virulent") != (p1 > p0):
        raise FunvfpredError(f"{identifier}: the label {label!r} disagrees with the probabilities {p0}, {p1}")
    return FunvfpredCall(identifier, int(entry["length"]), bool(entry["unirep_truncated"]), str(label), float(p1), float(p0), None)
