"""NP-Classifier wrapper: upstream's classifier, run locally in a helper environment (T38, T191).

NPClassifier (Kim et al. 2021, *J. Nat. Prod.* 84(11): 2795-2807, DOI 10.1021/acs.jnatprod.1c00399)
is a deep-neural-network classifier of natural products: from a SMILES it answers the pathway,
superclass and class lists of the NPClassifier ontology and a glycoside flag. The upstream
repository (https://github.com/mwang87/NP-Classifier, MIT) is cloned at the pinned commit
:data:`NPCLASSIFIER_PINNED_SHA` into ``third_party/npclassifier``, the three Keras models of its
``Classifier/models_folder/models/get_models.sh`` are downloaded from Zenodo record 5068687 next to
it, and nothing of the upstream code is modified or re-implemented here:

* ``app.py`` is the module behind ``https://npclassifier.gnps2.org``. Its ``/classify`` route calls
  ``_process_full_classification(smiles)``, which calls ``classify_structure(smiles)``:
  ``Classifier/fingerprint_handler.calculate_fingerprint`` (RDKit Morgan counts of radius 0 to 2,
  2048 + 4096 inputs), ``_isglycoside``, the three model outputs thresholded at 0.3 (superclass),
  0.1 (class) and 0.5 (pathway), the class -> pathway hierarchy of ``Classifier/dict/index_v1.json``
  and ``Classifier/prediction_voting.vote_classification``. The answer is the dictionary
  ``{"class_results", "superclass_results", "pathway_results", "isglycoside"}``.
* The models are ``NP_classifier_{pathway,superclass,class}_V1.hdf5`` (Keras HDF5, 800 MB), Zenodo
  record 5068687 (DOI 10.26434/chemrxiv.12885494.v1; the record says CC-BY-4.0 and upstream's README
  says all data, models and ontology are CC0).

**No service runs.** Importing ``app`` starts nothing; upstream's deployment is two containers
(Flask/Dash and TensorFlow Serving), so the module posts the fingerprint to ``http://npclassifier-tf-server:8501``
and opens a SQLite cache at ``/data``. :class:`NPClassifierDriver` therefore runs
:mod:`funsuite_bgc_np.npclassifier_driver` in the interpreter of the helper environment
(``workflow/envs/npclassifier.yaml``, conda env ``funsuite-npclassifier``, reached through
``FUNSUITE_NPCLASSIFIER_ENV`` exactly as MASPR, BGC-MAC/BGC-MAP, FunBGCeX and CoreFinder reach
theirs): JSON in, JSON out, the models loaded once per process, every SMILES answered by calling
upstream's own ``_process_full_classification``. The driver's docstring says which two things of
upstream's *deployment* it stands in for (the TensorFlow Serving endpoint, answered in-process by the
same Keras models, and the response cache, which is not used) and that nothing of the classification
is copied. There is no HTTP, no port, no request spacing and no cache here: the answer of a SMILES
is a function of the pinned code and models.

**Why the environment is pinned the way it is.** The models were trained on fingerprints of
RDKit 2019.09; RDKit 2021.09.5, 2022.03.5 and 2024.03.6 compute different Morgan counts for the same
molecule (measured on 73 SMILES: 0 of 73 differ from 2019.09.3 for the eight releases from 2019.09.1
to 2021.09.1 tested, 73 of 73 for those three), and with those fingerprints the models answer
"Alkaloids" for nearly everything. The environment
therefore pins RDKit 2021.03.5, the newest build that reproduces 2019.09.3's fingerprints and that
conda-forge also builds for osx-arm64 (``docs/chemical_classification.md`` §2.3b).

What FunSuite adds is plumbing only: launching that process, the wildcard rule (a SMILES with a
dummy atom, which RAIChU draws for an unassigned module, is a fragment and not a compound: it is
never classified, T113, decision 19), de-duplication, and aligning the answers to Chemical Classification's records.
Nothing is downloaded at run time: :func:`bootstrap_npclassifier` (``funsuite setup`` / ``funsuite
bootstrap-npclassifier``) clones the repository, checks out the pinned commit and downloads the
models; :func:`check_npclassifier_health` is the pre-flight that every execution path runs first.
RDKit must also be importable where FunSuite runs (``structure_completeness`` counts the dummy
atoms), which the health check verifies.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .npclassifier_driver import (
    MODEL_FILES,
    MODELS_SUBDIR,
    UPSTREAM_CACHE_MODULE,
    UPSTREAM_CLASSIFY,
    UPSTREAM_MODULE,
    UPSTREAM_PREDICT_CALLER,
    UPSTREAM_TRANSPORT,
)
from .reporting import TimeLimit, guard_process, run_installation
from .structure_completeness import split_wildcard
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import module_status, tool_subprocess_env, unset_variable_note

logger = logging.getLogger("funsuite.npclassifier")

# ---------------------------------------------------------------------------------------------
# Upstream pin (verified against the clone and Zenodo on 2026-10-06)
# ---------------------------------------------------------------------------------------------

NPCLASSIFIER_REPO_URL = "https://github.com/mwang87/NP-Classifier"
#: Commit "Upgrade Python version from 3.9 to 3.11", 2026-01-15, the head of ``master``. The
#: classification code (``app.py``, ``Classifier/``) last changed on 2022-11-14 (commit efa653e).
NPCLASSIFIER_PINNED_SHA = "78e52f1d27484841b303417dc2847430036092d6"
NPCLASSIFIER_TOOL = "NP-Classifier"
NPCLASSIFIER_ENV_VAR = "FUNSUITE_NPCLASSIFIER_ENV"
NPCLASSIFIER_DIR_VAR = asset_dir_variable("npclassifier")
NPCLASSIFIER_ENV_FILE = "workflow/envs/npclassifier.yaml"
NPCLASSIFIER_ENV_NAME = "funsuite-npclassifier"

#: Zenodo record of the models (the one ``get_models.sh`` names) and the version label of an answer.
NPCLASSIFIER_MODEL_RECORD = "zenodo-5068687"
NPCLASSIFIER_VERSION = f"{NPCLASSIFIER_PINNED_SHA[:12]}-{NPCLASSIFIER_MODEL_RECORD}"

#: The URL ``get_models.sh`` downloads, the record's own size and md5 (Zenodo API, 2026-10-06), and
#: the sha256 of the file as downloaded then.
NPCLASSIFIER_MODELS_ZIP_URL = "https://zenodo.org/record/5068687/files/model.zip?download=1"
NPCLASSIFIER_MODELS_ZIP_SIZE = 732_938_302
NPCLASSIFIER_MODELS_ZIP_MD5 = "7f5cf472aa970afd525267c595baf733"
NPCLASSIFIER_MODELS_ZIP_SHA256 = "6f0b6ae524f7797d70bbfa210600c3c0f8cc0508789800280e89510215715db4"

#: Each model file the zip holds: its size and sha256 (what the pre-flight verifies every time).
NPCLASSIFIER_MODELS: dict[str, tuple[int, str]] = {
    "NP_classifier_class_V1.hdf5": (
        268_865_404,
        "e602e2803cf6836ac4504ab23bd7dad3dc6fcdd3599220389f4e5a700e49385f",
    ),
    "NP_classifier_pathway_V1.hdf5": (
        265_729_244,
        "070a9c684ac303a0c86998b943e094b394a9756efd631819ff39af8641036509",
    ),
    "NP_classifier_superclass_V1.hdf5": (
        266_052_084,
        "1287e7cfc4cf72c19e917fa7cd4da9902728e56502bedf03654ea66cef62ead1",
    ),
}

#: Upstream files the driver's import reads (and the script the models come from).
NPCLASSIFIER_SOURCE_FILES: tuple[str, ...] = (
    "app.py",
    "models.py",
    "Classifier/fingerprint_handler.py",
    "Classifier/prediction_voting.py",
    "Classifier/dict/index_v1.json",
    "Classifier/models_folder/models/get_models.sh",
)

#: Import names probed inside the helper environment -> conda names: what the driver and upstream's
#: ``app.py`` import (``app.py`` builds a Dash layout at import time, with the deprecated
#: ``dash_core_components`` / ``dash_html_components`` / ``dash_table`` shims of Dash 2).
NPCLASSIFIER_PACKAGES: dict[str, str] = {
    "tensorflow": "tensorflow",
    "rdkit": "rdkit",
    "numpy": "numpy",
    "pandas": "pandas",
    "tqdm": "tqdm",
    "requests": "requests",
    "flask": "flask",
    "dash": "dash",
    "dash_core_components": "dash-core-components",
    "dash_html_components": "dash-html-components",
    "dash_table": "dash-table",
    "dash_bootstrap_components": "dash-bootstrap-components",
    "plotly": "plotly",
}

#: The file run by path in the helper environment (it imports nothing of this package).
NPCLASSIFIER_DRIVER_SCRIPT = Path(__file__).with_name("npclassifier_driver.py")
NPCLASSIFIER_DRIVER_NAME = "npclassifier_driver.py"

NPCLASSIFIER_HELPER_ENV_HINT = (
    "'funsuite setup --tools npclassifier' creates workflow/envs/npclassifier.yaml (conda env "
    f"'funsuite-npclassifier') and stores {NPCLASSIFIER_ENV_VAR} in the funsuite environments; "
    f"otherwise point {NPCLASSIFIER_ENV_VAR} at that environment's prefix or bin/ directory; "
    "nothing is installed at run time"
)

#: Why ``--npclassifier-endpoint`` / ``-timeout`` / ``-retries`` / ``-rate`` / ``-cache-dir`` (and the
#: same without the prefix on ``funsuite npclassifier``) and the ``npclassifier:`` config keys of the
#: REST call are refused (T191): refused, never read as an alias or ignored.
RETIRED_REST_SETTINGS: dict[str, str] = {
    "endpoint": "--npclassifier-endpoint",
    "timeout_s": "--npclassifier-timeout",
    "max_retries": "--npclassifier-retries",
    "requests_per_second": "--npclassifier-rate",
    "cache_dir": "--npclassifier-cache-dir",
}
RETIRED_REST_MESSAGE = (
    "{setting} was removed in T191: NP-Classifier no longer runs through the GNPS2 REST service, so "
    "there is no endpoint, request timeout, retry count, request rate or answer cache to set. "
    "Upstream's classifier runs locally in the funsuite-npclassifier environment that 'funsuite "
    "setup --tools npclassifier' installs; the run is bounded by --timeout-min (timeouts.npclassifier "
    "in config/config.yaml for `funsuite npclassifier`, timeouts.chemical_classification for `funsuite chemical-classification`). "
    "Drop it."
)


class NPClassifierError(RuntimeError):
    """Base of this module's errors."""


class NPClassifierDriverError(NPClassifierError):
    """The driver process failed as a whole: no interpreter, a crash, or no answer written."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def npclassifier_root() -> Path:
    """Upstream clone: ``FUNSUITE_NPCLASSIFIER_DIR`` or ``third_party/npclassifier`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("npclassifier")


def npclassifier_models_dir(root: Path | None = None) -> Path:
    """Where ``get_models.sh`` leaves the models: ``Classifier/models_folder/models`` of the clone."""
    return (root or npclassifier_root()) / MODELS_SUBDIR


def npclassifier_env_python() -> Path | None:
    """Interpreter of the helper environment, or ``None`` when none is configured.

    ``FUNSUITE_NPCLASSIFIER_ENV`` may name the environment prefix or its ``bin/`` directory.
    Without it, the current interpreter is used only when it can already import ``tensorflow``,
    ``rdkit`` and ``dash`` (inside the helper environment itself).
    """
    raw = os.environ.get(NPCLASSIFIER_ENV_VAR)
    if raw:
        base = Path(raw).expanduser().resolve()
        for candidate in (base / "python", base / "bin" / "python"):
            if candidate.is_file():
                return candidate
        return base / "bin" / "python"  # reported as missing by the health check
    if all(importlib.util.find_spec(m) is not None for m in ("tensorflow", "rdkit", "dash")):
        return Path(sys.executable)
    return None


def clone_commit(root: Path | None = None) -> str | None:
    """Full commit of the clone's HEAD, or ``None`` when it is not a git checkout."""
    root = root or npclassifier_root()
    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return None
    try:
        res = subprocess.run(
            [git, "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def upstream_entry_problem(root: Path) -> str | None:
    """Why upstream's ``app.py`` lacks what the batch driver calls, or ``None`` when it has it.

    The driver imports the module, replaces the name through which it talks to TensorFlow Serving
    and its response-cache module, and calls the function behind ``/classify``
    (:mod:`funsuite_bgc_np.npclassifier_driver`). The file is read as text and parsed, never
    imported (importing loads TensorFlow and builds a Dash app), so a checkout that was edited or
    is not the pinned one is told from one that is intact.
    """
    source = root / f"{UPSTREAM_MODULE}.py"
    try:
        text = source.read_text(encoding="utf-8")
        tree = ast.parse(text)
    except (OSError, SyntaxError, ValueError) as exc:
        return f"{source} cannot be read as Python ({type(exc).__name__}: {exc})"
    defined = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    imported: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported |= {alias.asname or alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    missing = [name for name in (UPSTREAM_CLASSIFY, UPSTREAM_PREDICT_CALLER) if name not in defined]
    missing += [
        f"an import of {name}"
        for name in (UPSTREAM_TRANSPORT, UPSTREAM_CACHE_MODULE)
        if name not in imported
    ]
    # The three endpoints classify_structure posts to must still be the ones the driver answers.
    unanswered = [
        name for name in MODEL_FILES if f"http://npclassifier-tf-server:8501/v1/models/{name}:predict" not in text
    ]
    if missing or unanswered:
        what = ", ".join(missing + [f"the endpoint of {name}" for name in unanswered])
        return (
            f"{source} lacks {what}, which the NP-Classifier batch driver relies on "
            f"(the pinned commit {NPCLASSIFIER_PINNED_SHA[:12]} has them)"
        )
    return None


def _sha256(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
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
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

NPCLASSIFIER_ASSET_KEYS: tuple[str, ...] = ("upstream_clone", "models")


def npclassifier_asset_problems(root: Path | None = None) -> dict[str, list[str]]:
    """Problems per asset key (``NPCLASSIFIER_ASSET_KEYS``); every list empty when the assets are ready.

    Covers the clone (source files present, HEAD at the pinned commit, the entry points the driver
    calls) and the three models (size and sha256). Nothing is downloaded.
    """
    root = root or npclassifier_root()
    problems: dict[str, list[str]] = {key: [] for key in NPCLASSIFIER_ASSET_KEYS}
    setup_hint = "Run 'funsuite setup --tools npclassifier' (or 'funsuite bootstrap-npclassifier') during installation."

    missing_sources = [name for name in NPCLASSIFIER_SOURCE_FILES if not (root / name).is_file()]
    if missing_sources:
        problems["upstream_clone"].append(
            f"Upstream NP-Classifier clone missing or incomplete at {root} "
            f"({', '.join(missing_sources)} absent). {setup_hint}{asset_root_hint('npclassifier')}"
        )
    else:
        head = clone_commit(root)
        if head is None:
            problems["upstream_clone"].append(
                f"NP-Classifier clone at {root} is not a git checkout, so its commit cannot be "
                f"verified against the pinned {NPCLASSIFIER_PINNED_SHA}. {setup_hint}"
            )
        elif head != NPCLASSIFIER_PINNED_SHA:
            problems["upstream_clone"].append(
                f"NP-Classifier clone at {root} is at commit {head}, not the pinned "
                f"{NPCLASSIFIER_PINNED_SHA}. {setup_hint}"
            )
        else:
            entry = upstream_entry_problem(root)
            if entry:
                problems["upstream_clone"].append(f"{entry}. {setup_hint}")

    models_dir = npclassifier_models_dir(root)
    for filename, (size, digest) in NPCLASSIFIER_MODELS.items():
        model = models_dir / filename
        if not _size_ok(model, size):
            problems["models"].append(
                f"NP-Classifier model missing or truncated: {model} (expected {size} bytes, from "
                f"Zenodo record 5068687). {setup_hint}{asset_root_hint('npclassifier')}"
            )
        elif _sha256(model) != digest:
            problems["models"].append(
                f"NP-Classifier model at {model} does not match the pinned sha256 "
                f"{digest[:12]}...; delete the file and {setup_hint}"
            )
    return problems


def missing_npclassifier_assets(root: Path | None = None) -> list[str]:
    """Flat list of :func:`npclassifier_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in npclassifier_asset_problems(root).values() for message in messages]


def probe_packages(python: Path, modules: dict[str, str] | None = None) -> dict[str, bool]:
    """``{conda name: importable}`` for ``modules`` inside the interpreter ``python`` (no import runs)."""
    return module_status(python, modules or NPCLASSIFIER_PACKAGES)


def check_npclassifier_health() -> dict[str, Any]:
    """Health record of the ``npclassifier`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the pinned clone (and that its ``app.py`` has what the batch driver calls) and
    the three models; ``binaries`` the helper environment's interpreter; ``packages`` what that
    interpreter can import, which is what the driver's import of upstream's module needs, plus RDKit
    in this environment (the wildcard rule counts dummy atoms with it). Nothing is downloaded or
    installed and no model is loaded.
    """
    status: dict[str, Any] = {
        "name": "npclassifier",
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    problems = npclassifier_asset_problems(npclassifier_root())
    for key in NPCLASSIFIER_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    here_has_rdkit = importlib.util.find_spec("rdkit") is not None
    status["packages"]["rdkit (this environment)"] = here_has_rdkit
    if not here_has_rdkit:
        status["ready"] = False
        status["errors"].append(
            "Missing Python package: rdkit (a SMILES with a wildcard atom is withheld from "
            "NP-Classifier, and RDKit counts the atoms). It is installed when the environment is "
            "created from environment.yml (conda-forge rdkit) or workflow/envs/bgc_mac_map.yaml "
            "(Chemical Classification rule); nothing is pip-installed at run time."
        )

    python = npclassifier_env_python()
    status["binaries"]["npclassifier_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for pip in NPCLASSIFIER_PACKAGES.values():
            status["packages"][pip] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"NP-Classifier helper environment not configured{where}: {NPCLASSIFIER_HELPER_ENV_HINT}."
            f"{unset_variable_note(NPCLASSIFIER_ENV_VAR)}"
        )
        return status

    status["packages"].update(probe_packages(python))
    missing = [pip for pip, ok in status["packages"].items() if not ok and pip != "rdkit (this environment)"]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the NP-Classifier helper environment {python}: "
            f"{', '.join(missing)}. They are installed when workflow/envs/npclassifier.yaml is created; "
            "nothing is installed at run time."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-npclassifier)
# ---------------------------------------------------------------------------------------------


def _git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is required to clone NP-Classifier during installation and is not on PATH.")
    return run_installation(
        [git, *args],
        what=f"NP-Classifier installation (git {args[0]})",
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _models_intact(models_dir: Path) -> bool:
    return all(
        _size_ok(models_dir / filename, size) and _sha256(models_dir / filename) == digest
        for filename, (size, digest) in NPCLASSIFIER_MODELS.items()
    )


def _download_models_zip(target: Path, reporter: Any = None) -> None:
    """Fetch the pinned Zenodo zip through a ``.part`` file; refuse any size, md5 or sha256 but the pinned ones."""
    manual = (
        f"Download {NPCLASSIFIER_MODELS_ZIP_URL} (sha256 {NPCLASSIFIER_MODELS_ZIP_SHA256}) by hand, "
        f"unzip the three .hdf5 files into {target.parent} and rerun 'funsuite setup --tools npclassifier'."
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(
        f"Downloading {NPCLASSIFIER_MODELS_ZIP_URL} ({NPCLASSIFIER_MODELS_ZIP_SIZE} bytes) -> {target}",
        reporter,
    )
    try:
        request = urllib.request.Request(NPCLASSIFIER_MODELS_ZIP_URL, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {NPCLASSIFIER_MODELS_ZIP_URL}: {exc}. {manual}") from exc
    problems = []
    if part.stat().st_size != NPCLASSIFIER_MODELS_ZIP_SIZE:
        problems.append(f"{part.stat().st_size} bytes, not the pinned {NPCLASSIFIER_MODELS_ZIP_SIZE}")
    else:
        md5 = hashlib.md5()  # the checksum Zenodo publishes for the record: integrity, not security
        with part.open("rb") as handle:
            for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                md5.update(chunk)
        if md5.hexdigest() != NPCLASSIFIER_MODELS_ZIP_MD5:
            problems.append(f"md5 {md5.hexdigest()}, not the one Zenodo publishes ({NPCLASSIFIER_MODELS_ZIP_MD5})")
        elif _sha256(part) != NPCLASSIFIER_MODELS_ZIP_SHA256:
            problems.append(f"sha256 {_sha256(part)}, not the pinned {NPCLASSIFIER_MODELS_ZIP_SHA256}")
    if problems:
        part.unlink()
        raise RuntimeError(
            f"The download of {NPCLASSIFIER_MODELS_ZIP_URL} has {problems[0]}; it was deleted and nothing "
            "was installed. Review the pins in src/funsuite_bgc_np/npclassifier.py."
        )
    os.replace(part, target)


def _extract_models(archive: Path, models_dir: Path) -> None:
    """Extract exactly the three pinned model files (never any other member or path) and verify each."""
    models_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
        missing = [name for name in NPCLASSIFIER_MODELS if name not in names]
        if missing:
            raise RuntimeError(f"{archive.name} does not hold {', '.join(missing)}; nothing was installed.")
        for filename, (size, digest) in NPCLASSIFIER_MODELS.items():
            part = models_dir / f"{filename}.part"
            with bundle.open(filename) as source, part.open("wb") as out:
                shutil.copyfileobj(source, out, length=8 * 1024 * 1024)
            if part.stat().st_size != size or _sha256(part) != digest:
                part.unlink()
                raise RuntimeError(
                    f"{filename} extracted from {archive.name} does not match the pinned size/sha256; "
                    "it was deleted and nothing was installed."
                )
            os.replace(part, models_dir / filename)


def bootstrap_npclassifier(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Clone NP-Classifier at the pinned commit and download its three models (installation only).

    Idempotent: an existing clone is fetched and reset to :data:`NPCLASSIFIER_PINNED_SHA` only when
    its HEAD differs; the models (the three files ``get_models.sh`` unzips, into the same
    ``Classifier/models_folder/models`` folder, which upstream's ``.gitignore`` ignores) are
    downloaded from Zenodo record 5068687 only when one is absent, truncated or not the pinned
    sha256, and the zip is deleted after the three files are verified. The Python packages are
    **not** installed here: they come from ``workflow/envs/npclassifier.yaml`` when that helper
    environment is created. Raises ``RuntimeError`` when the result does not pass
    :func:`missing_npclassifier_assets`.
    """
    root = target_dir or npclassifier_root()
    _say(f"Bootstrapping NP-Classifier (upstream clone at {NPCLASSIFIER_PINNED_SHA[:12]}, Zenodo models)...", reporter)

    if not (root / ".git").exists():
        root.parent.mkdir(parents=True, exist_ok=True)
        _say(f"Cloning {NPCLASSIFIER_REPO_URL} into {root}...", reporter)
        res = _git(["clone", NPCLASSIFIER_REPO_URL, str(root)])
        if res.returncode != 0:
            raise RuntimeError(f"Failed to clone NP-Classifier into {root}: {res.stderr.strip()}")
    if clone_commit(root) != NPCLASSIFIER_PINNED_SHA:
        _say(f"Checking out the pinned commit {NPCLASSIFIER_PINNED_SHA}...", reporter)
        fetch = _git(["fetch", "--quiet", "origin"], cwd=root)
        if fetch.returncode != 0:
            logger.warning("git fetch in %s failed: %s", root, fetch.stderr.strip())
        res = _git(["checkout", "--quiet", "--detach", NPCLASSIFIER_PINNED_SHA], cwd=root)
        if res.returncode != 0:
            raise RuntimeError(
                f"Could not check out NP-Classifier commit {NPCLASSIFIER_PINNED_SHA} in {root}: "
                f"{res.stderr.strip()}"
            )

    models_dir = npclassifier_models_dir(root)
    if _models_intact(models_dir):
        _say(f"NP-Classifier models already present and intact in {models_dir}", reporter)
    else:
        archive = models_dir / "models.zip"  # the name get_models.sh gives it (git-ignored upstream)
        _download_models_zip(archive, reporter)
        _say(f"Extracting the three Keras models into {models_dir}...", reporter)
        try:
            _extract_models(archive, models_dir)
        finally:
            archive.unlink(missing_ok=True)

    problems = missing_npclassifier_assets(root)
    if problems:
        raise RuntimeError("NP-Classifier bootstrap incomplete:\n  - " + "\n  - ".join(problems))
    _say(
        f"NP-Classifier assets ready: {root} @ {NPCLASSIFIER_PINNED_SHA[:12]}, 3 models ({NPCLASSIFIER_MODEL_RECORD}) "
        f"in {models_dir}. Python packages: {NPCLASSIFIER_HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------------------------

#: Keys of one answer of upstream's ``_process_full_classification``.
LIST_KEYS: tuple[str, ...] = ("pathway_results", "superclass_results", "class_results")
RESPONSE_KEYS: tuple[str, ...] = LIST_KEYS + ("isglycoside",)


@dataclass(frozen=True)
class NPClassifierResult:
    """One answer of upstream's classifier for one SMILES, as the driver returned it."""

    smiles: str
    pathway_results: tuple[str, ...]
    superclass_results: tuple[str, ...]
    class_results: tuple[str, ...]
    isglycoside: bool
    tensorflow: str | None = None

    @property
    def method(self) -> str:
        """``upstream:npclassifier@<commit>-zenodo-5068687``: the pinned code and the model record."""
        return upstream_method("npclassifier", NPCLASSIFIER_VERSION)

    @staticmethod
    def join(values: tuple[str, ...]) -> str | None:
        """Scalar form for the ``npclassifier_*`` schema fields: ``"; "``-joined, ``None`` if empty."""
        return "; ".join(values) if values else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "smiles": self.smiles,
            "pathway_results": list(self.pathway_results),
            "superclass_results": list(self.superclass_results),
            "class_results": list(self.class_results),
            "isglycoside": self.isglycoside,
            "upstream_commit": NPCLASSIFIER_PINNED_SHA,
            "model_record": NPCLASSIFIER_MODEL_RECORD,
            "models": sorted(NPCLASSIFIER_MODELS),
            "tensorflow": self.tensorflow,
            "method": self.method,
        }


def validate_payload(data: Any) -> dict[str, Any]:
    """Return the four fields of one driver answer or raise ``ValueError``.

    A missing key, a list holding non-strings or a non-boolean ``isglycoside`` are all reported as
    ``ValueError``: the driver broke its own contract (upstream returns ``"Input_error"`` for the
    glycoside flag of an SMILES RDKit cannot parse, which it never reaches: its fingerprint raises first).
    """
    if not isinstance(data, dict):
        raise TypeError(f"expected a JSON object, got {type(data).__name__}")
    missing = [k for k in RESPONSE_KEYS if k not in data]
    if missing:
        raise ValueError(f"answer lacks {', '.join(missing)}")
    out: dict[str, Any] = {}
    for key in LIST_KEYS:
        values = data[key]
        well_formed = isinstance(values, list) and all(isinstance(v, str) for v in values)
        if not well_formed:
            raise ValueError(f"{key} must be a list of strings, got {values!r}")
        out[key] = list(values)
    glycoside = data["isglycoside"]
    if type(glycoside) is not bool:
        raise ValueError(f"isglycoside must be a boolean, got {glycoside!r}")
    out["isglycoside"] = glycoside
    return out


# ---------------------------------------------------------------------------------------------
# Batch driver: upstream's classifier in a process of funsuite-npclassifier, no server, no port
# ---------------------------------------------------------------------------------------------


class NPClassifierDriver:
    """Run :mod:`funsuite_bgc_np.npclassifier_driver` in the helper environment: JSON in, JSON out.

    :meth:`classify_many` starts one process with the helper environment's interpreter
    (:func:`npclassifier_env_python`: ``FUNSUITE_NPCLASSIFIER_ENV``) in the clone (upstream opens
    ``Classifier/dict/index_v1.json`` by relative path), which loads the three models once and
    answers every SMILES by calling upstream's own ``_process_full_classification``. It opens no
    port: the request and the answer are two files in a temporary directory, and the process reads
    no terminal. ``threads`` is the job's allocation (``None``: every available CPU, T100): the
    process starts with its OpenMP/BLAS pools at that count and the driver sets TensorFlow's own to
    it. ``time_limit`` bounds each process (default: a fresh ``TOOL_TIMEOUTS_MIN["npclassifier"]``
    budget); past it the process group is killed and :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`
    is raised. The driver's output lines go to ``log`` (default: this module's logger) and to
    ``on_line`` (the caller's run log) as they come.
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
        self.root = (root or npclassifier_root()).resolve()
        self.python = Path(python) if python else npclassifier_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: How many driver processes this object started (each loads the models once).
        self.runs = 0
        #: TensorFlow version the last answer reported (recorded in each answer).
        self.tensorflow: str | None = None

    def environment(self) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of
        this environment's ``PYTHONPATH``, the thread pools at the job's allocation."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["TF_CPP_MIN_LOG_LEVEL"] = "2"
        env["PYTHONUNBUFFERED"] = "1"
        return thread_environment(self.threads, base=env)

    def classify_many(
        self, smiles_iterable: Iterable[str]
    ) -> tuple[dict[str, NPClassifierResult], list[dict[str, Any]]]:
        """Classify each *unique* SMILES once; failures are returned, never raised.

        Returns ``({smiles: result}, [{"stage": "npclassifier", "smiles", "message"}])``. A SMILES
        that failed is absent from the mapping. A SMILES with a wildcard atom (T113) is never
        classified: it is reported first, with the reason as its message and ``withheld: true``. A
        SMILES upstream raised on (an unparseable one) is reported with upstream's own exception
        text. When the driver process itself fails (it cannot start, crashes, or writes no answer),
        every SMILES of the call is reported with that reason: nothing is classified and nothing is
        invented. A run past its time limit raises :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`.
        """
        results: dict[str, NPClassifierResult] = {}
        failures: list[dict[str, Any]] = []
        whole, fragments = split_wildcard(unique_smiles(smiles_iterable))
        for smiles, reason in fragments.items():
            logger.warning("NP-Classifier: %s: %s; not classified", smiles, reason)
            failures.append(
                {
                    "stage": "npclassifier",
                    "smiles": smiles,
                    "message": f"{reason}; it was not given to NP-Classifier",
                    "withheld": True,
                }
            )
        if not whole:
            return results, failures
        try:
            answers = self._run(whole)
        except NPClassifierDriverError as exc:
            self.log.warning("NP-Classifier driver failed: %s", exc)
            failures.extend(
                {"stage": "npclassifier", "smiles": smiles, "message": f"not classified: {exc}"}
                for smiles in whole
            )
            return results, failures
        for smiles, answer in zip(whole, answers, strict=True):
            if isinstance(answer, str):
                self.log.warning("NP-Classifier: %s: %s", smiles, answer)
                failures.append(
                    {
                        "stage": "npclassifier",
                        "smiles": smiles,
                        "message": f"upstream NP-Classifier raised on this SMILES: {answer}",
                    }
                )
            else:
                results[smiles] = NPClassifierResult(
                    smiles=smiles,
                    pathway_results=tuple(answer["pathway_results"]),
                    superclass_results=tuple(answer["superclass_results"]),
                    class_results=tuple(answer["class_results"]),
                    isglycoside=answer["isglycoside"],
                    tensorflow=self.tensorflow,
                )
        return results, failures

    def _run(self, smiles_list: list[str]) -> list[dict[str, Any] | str]:
        """One driver process; one entry per SMILES, in order: its four fields, or upstream's error text."""
        if self.python is None or not Path(self.python).is_file():
            raise NPClassifierDriverError(
                f"NP-Classifier helper environment not configured: {NPCLASSIFIER_HELPER_ENV_HINT}."
                f"{unset_variable_note(NPCLASSIFIER_ENV_VAR)}"
            )
        problems = missing_npclassifier_assets(self.root)
        if problems:
            raise NPClassifierDriverError("NP-Classifier is not ready:\n  - " + "\n  - ".join(problems))
        limit = self.time_limit or TimeLimit.start("npclassifier", tool="the NP-Classifier driver")
        threads = resolve_cpus(self.threads)
        body = {
            "root": str(self.root),
            "threads": threads,
            "queries": [{"key": str(index), "smiles": smiles} for index, smiles in enumerate(smiles_list)],
        }
        with tempfile.TemporaryDirectory(prefix="funsuite_npclassifier_") as tmp:
            request = Path(tmp) / "request.json"
            response = Path(tmp) / "response.json"
            request.write_text(json.dumps(body), encoding="utf-8")
            # -I: isolated mode. This package's directory (base.py, reporting.py, ...) must not lead
            # sys.path in an environment that has none of its dependencies, and no PYTHON* variable
            # of the caller may change what upstream imports. -B: write no __pycache__ into the clone
            # (an isolated interpreter ignores PYTHONDONTWRITEBYTECODE).
            cmd = [str(self.python), "-I", "-B", str(NPCLASSIFIER_DRIVER_SCRIPT), str(request), str(response)]
            self.log.info(
                "NP-Classifier driver: %d SMILES, with %s on %d thread(s) (models load once in the process)",
                len(smiles_list), self.python, threads,
            )
            tail: deque[str] = deque(maxlen=15)
            self.runs += 1
            try:
                # A driver reads its request from a file, never the terminal (T117).
                proc = subprocess.Popen(
                    cmd,
                    cwd=self.root,
                    env=self.environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                )
            except OSError as exc:
                raise NPClassifierDriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[npclassifier driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise NPClassifierDriverError(
                    f"{NPCLASSIFIER_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail)
                )
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise NPClassifierDriverError(f"the NP-Classifier driver wrote no readable answer: {exc}") from exc
        return self._answers(smiles_list, answer)

    def _answers(self, smiles_list: list[str], answer: Any) -> list[dict[str, Any] | str]:
        """The driver's answers in query order; anything else than the documented shape is a driver error."""
        rows = answer.get("answers") if isinstance(answer, dict) else None
        if not isinstance(rows, list) or len(rows) != len(smiles_list):
            raise NPClassifierDriverError(
                f"the NP-Classifier driver answered {len(rows) if isinstance(rows, list) else 'no list of'} "
                f"answer(s) for {len(smiles_list)} SMILES: {str(answer)[:200]}"
            )
        version = answer.get("tensorflow")
        self.tensorflow = version if isinstance(version, str) else None
        results: list[dict[str, Any] | str] = []
        for index, row in enumerate(rows):
            if isinstance(row, dict) and row.get("key") == str(index) and isinstance(row.get("error"), str):
                results.append(row["error"])
                continue
            try:
                if not (isinstance(row, dict) and row.get("key") == str(index)):
                    raise ValueError("answer out of order or without its key")
                results.append(validate_payload(row))
            except (TypeError, ValueError) as exc:
                # Not "this SMILES has no class": the driver broke its own contract.
                raise NPClassifierDriverError(
                    f"the NP-Classifier driver answered an unexpected payload for SMILES {index} "
                    f"(expected the four fields of upstream's answer or {{\"error\": text}}): {exc}: {str(row)[:200]}"
                ) from exc
        return results


def unique_smiles(values: Iterable[Any]) -> list[str]:
    """Non-empty SMILES strings in first-seen order, each once."""
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if not isinstance(value, str):
            continue
        smiles = value.strip()
        if smiles and smiles not in seen:
            seen.add(smiles)
            out.append(smiles)
    return out


def smiles_from_input(path: Path) -> list[str]:
    """Unique SMILES from a FunSuite JSON report or a text file (one SMILES per line).

    JSON: ``predictions[].predicted_structure_smiles`` (Chemical Structure report),
    ``bgcs[].structure_prediction.predicted_structure_smiles`` (BGC Mining report with structures)
    or ``classifications[].predicted_structure_smiles`` (Chemical Classification report). Text: the first
    whitespace-separated token of each non-empty, non-``#`` line.
    """
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        records: list[Any]
        if isinstance(data, dict) and isinstance(data.get("predictions"), list):
            records = data["predictions"]
            values = [r.get("predicted_structure_smiles") for r in records if isinstance(r, dict)]
        elif isinstance(data, dict) and isinstance(data.get("bgcs"), list):
            values = [
                (b.get("structure_prediction") or {}).get("predicted_structure_smiles")
                for b in data["bgcs"]
                if isinstance(b, dict)
            ]
        elif isinstance(data, dict) and isinstance(data.get("classifications"), list):
            values = [
                c.get("predicted_structure_smiles") for c in data["classifications"] if isinstance(c, dict)
            ]
        else:
            raise ValueError(
                f"{path}: expected a Chemical Structure (predictions), BGC Mining (bgcs) or Chemical Classification (classifications) report"
            )
        return unique_smiles(values)
    values = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                values.append(line.split()[0])
    return unique_smiles(values)


def run_npclassifier(smiles_list: Iterable[str], driver: NPClassifierDriver) -> dict[str, Any]:
    """Standalone ``funsuite npclassifier`` payload: one entry per unique SMILES plus failures."""
    results, failures = driver.classify_many(smiles_list)
    return {
        "tool": "npclassifier",
        "method": upstream_method("npclassifier", NPCLASSIFIER_VERSION),
        "upstream_commit": NPCLASSIFIER_PINNED_SHA,
        "model_record": NPCLASSIFIER_MODEL_RECORD,
        "models": sorted(NPCLASSIFIER_MODELS),
        "results": [r.to_dict() for r in results.values()],
        "failures": failures,
        "driver_runs": driver.runs,
    }
