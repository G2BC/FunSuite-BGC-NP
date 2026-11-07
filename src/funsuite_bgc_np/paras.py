"""PARAS / PARASECT wrapper: the upstream A-domain substrate predictors, run in a helper environment (T232).

PARAS and PARASECT (Terlouw et al., *JACS Au* 2026, DOI 10.1021/jacsau.5c01636; code
https://github.com/BTheDragonMaster/parasect, AGPL-3.0; models on Zenodo record 18682178, CC BY 4.0)
predict the substrate of NRPS adenylation (A) domains. Both find the A domains of whole protein
sequences with HMMs (``hmmpfam2`` and ``hmmscan``), extract the 34-residue active-site signature and
score it with a random forest of 1000 trees (scikit-learn):

* **PARAS** is a multi-class forest on the signature alone. Its number is the proportion of trees that
  vote for a substrate (the numbers of one domain sum to 1). Two models ship: the standard one, trained
  on the 37 substrates with enough data (``paras``), and one trained on all 249 (``paras-all-substrates``).
* **PARASECT** is a binary forest on the signature joined to a fingerprint of one substrate: its number
  is the probability that the domain and the substrate interact (independent per substrate, so they do
  not sum to 1), asked for the 38 default substrates (``parasect``; ``parasect-bacterial`` is the model
  trained on bacterial domains only).

Fungal numbers in the paper (design ``docs/chemical_structure_routing.md`` E28): on an independent
130-domain fungal benchmark PARAS about 70 % and PARASECT about 66 %; for the standard PARAS model upstream
states that a confidence of 0.5 or more is 96.9 % reliable (``Interpreting output`` wiki page), and gives no
such figure for the all-substrates model.

Nothing of upstream is modified or re-implemented here. The package is ``paras`` 2.0.2 on PyPI (pinned
and hash-checked by ``workflow/envs/paras.post-deploy.sh``), installed in the helper environment
``workflow/envs/paras.yaml`` (conda env ``funsuite-paras``, reached through ``FUNSUITE_PARAS_ENV`` exactly
as MASPR, NP-Classifier, BGC-MAC/BGC-MAP, FunBGCeX and CoreFinder reach theirs). :class:`ParasDriver` runs
:mod:`funsuite_bgc_np.paras_driver` in that environment's interpreter: JSON in, JSON out, the model loaded
once per process, upstream's ``parasect.api.run_paras`` / ``run_parasect`` called on the proteins (the
functions its ``paras`` / ``parasect`` commands call). What FunSuite adds is plumbing only: reading the
proteins (a FASTA, a GenBank file or the antiSMASH region files of a sample, keyed by ``locus_tag``),
launching that process, and recording which model, which version and which checksum answered.

**Where the models are.** Upstream's commands download the models into the directory they are given the
first time they run, and re-train them when the installed scikit-learn is not the one recorded in
``model_metadata.txt``. Neither may happen at run time (AGENTS.md), so ``funsuite setup --tools paras``
(:func:`bootstrap_paras`) downloads the four published archives and that metadata file into
``third_party/paras`` (``FUNSUITE_PARAS_DIR``) with a pinned size and sha256 each, and the driver loads the
file itself, refusing a scikit-learn that is not the recorded one; upstream's own download and training
code paths are never reached. The layout is flat, the one upstream's ``--model_dir`` (GitHub tag
``release-2026.10.04``, version 2.0.3, not yet on PyPI) and ``-t`` directory (2.0.2) expect: the archives
under the names of the Zenodo record, next to ``model_metadata.txt``. :func:`check_paras_health` is the
pre-flight that every execution path runs first; it verifies and downloads nothing.

Measured on this host (darwin/arm64, CPU, 2026-10-16, ``docs/chemical_structure.md`` §4.3b):
the four models load under scikit-learn 1.8.0 on Python 3.12 (peak resident memory of a run 0.94 GB for
``paras``, 7.3 GB for ``paras-all-substrates``); on the 10 A domains of ``NC_007199.1`` PARAS finds the same ten
domains as antiSMASH, in about 2 s once the model is loaded.
"""

from __future__ import annotations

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
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .paras_driver import METADATA_FILE, MODELS, PROTOCOL_VERSION
from .reporting import TimeLimit, guard_process
from .step_reports import sample_dir_of_report
from .results_layout import ResultsLayout
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .tool_envs import (
    distribution_version,
    env_bin_dir,
    module_status,
    tool_subprocess_env,
    unmet_requirements,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.paras")

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against PyPI, GitHub and Zenodo on 2026-10-16)
# ---------------------------------------------------------------------------------------------

PARAS_REPO_URL = "https://github.com/BTheDragonMaster/parasect"
PARAS_PYPI_URL = "https://pypi.org/project/paras/"
#: The PyPI release installed in the helper environment (its sha256 are in ``paras.post-deploy.sh``,
#: which a test keeps equal to this). 2.0.3 exists on GitHub (tag ``release-2026.10.04``: ``--model_dir``,
#: A-OX domains, hmmer exit-status checks) but is not on PyPI; the move is this constant, the script's
#: hashes and ``workflow/envs/paras.yaml`` together.
PARAS_VERSION = "2.0.2"
PARAS_TOOL = "PARAS"
PARASECT_TOOL = "PARASECT"
PARAS_ENV_VAR = "FUNSUITE_PARAS_ENV"
PARAS_DIR_VAR = asset_dir_variable("paras")
PARAS_ENV_FILE = "workflow/envs/paras.yaml"
PARAS_ENV_NAME = "funsuite-paras"

#: The Zenodo record of the models (the one ``parasect.core.helpers.ZENODO_RECORD`` names at the
#: release above) and the label of an answer.
PARAS_ZENODO_RECORD = "18682178"
PARAS_MODEL_RECORD = f"zenodo-{PARAS_ZENODO_RECORD}"
PARAS_VERSION_LABEL = f"{PARAS_VERSION}-{PARAS_MODEL_RECORD}"
#: The URL upstream downloads each file from (``helpers.model_url``).
PARAS_MODEL_URL = "https://zenodo.org/records/" + PARAS_ZENODO_RECORD + "/files/{name}?download=1"

#: The scikit-learn every model was pickled with (``model_metadata.txt`` of the record) and that the
#: environment pins; the driver refuses any other.
PARAS_SKLEARN_VERSION = "1.8.0"

#: Each file of the model directory: its size and sha256 (what the pre-flight verifies every time).
#: The sizes and md5 are the record's own (Zenodo API, 2026-10-16); the sha256 were computed on the
#: files downloaded then.
PARAS_FILES: dict[str, tuple[int, str]] = {
    "model.paras.gz": (43_436_488, "07afc27ababce8bc37f6621ac59d9f4609f024080b36d81be92d10286fc38198"),
    "all_substrates_model.paras.gz": (
        132_389_913,
        "068c15b84bfdc3ffbccbb3f1d713c46e44b47adae99ad70f3bf4306d0d825d5a",
    ),
    "model.parasect.gz": (21_338_238, "afbabdc081b08aad4d9f4e72d67b397d818be69c43ae40b73b3f2ea75e644d1a"),
    "bacterial_model.parasect.gz": (
        16_468_771,
        "eaf26ce7e7759cd95e3fded73790f207119d3d1b4e461582c7f097e779bb65d4",
    ),
    METADATA_FILE: (143, "239a33c70a4faef6058f46cca1e185aaa6987dfcd54150ad45e8efed646dd73d"),
}
#: The md5 the record publishes for each file (checked on download, as a second, independent number).
PARAS_FILE_MD5: dict[str, str] = {
    "model.paras.gz": "5e628d3c90bf28a8a2ccec67190dbdf3",
    "all_substrates_model.paras.gz": "680065ea45875c4935757f6ed6c77983",
    "model.parasect.gz": "69a9c99c7b00df62bcf7a5d667d7fc37",
    "bacterial_model.parasect.gz": "0c18b0cf440a3574c0d2c603ee397a55",
    METADATA_FILE: "fa87493a314bf01d3c6f4a823e857446",
}

#: The model keys of ``funsuite paras --model``, in the order they are listed: the standard PARAS model
#: first (upstream's default).
PARAS_MODEL_KEYS: tuple[str, ...] = tuple(MODELS)
PARAS_DEFAULT_MODEL = "paras"
#: Ranked substrates kept per domain (upstream prints 3; Chemical Structure keeps five per A domain).
PARAS_DEFAULT_TOP_N = 5

#: What each model's number is, recorded in the answer: never read across the two kinds.
SCORE_KINDS: dict[str, tuple[str, str]] = {
    "paras": (
        "vote_fraction",
        "proportion of the 1000 trees that vote for the substrate; the numbers of one domain sum to 1",
    ),
    "parasect": (
        "interaction_probability",
        "probability that the domain and the substrate interact, one binary prediction per substrate; "
        "the numbers of one domain do not sum to 1",
    ),
}

#: Import names probed inside the helper environment -> distribution names: what the driver's import of
#: ``parasect.api`` needs (everything ``paras`` declares is installed, ``pip check`` in the post-deploy
#: script enforces it; these are the ones the import reaches).
PARAS_PACKAGES: dict[str, str] = {
    "parasect": "paras",
    "sklearn": "scikit-learn",
    "joblib": "joblib",
    "numpy": "numpy",
    "scipy": "scipy",
    "pandas": "pandas",
    "Bio": "biopython",
    "sqlalchemy": "sqlalchemy",
    "pikachu": "pikachu-chem",
    "ncbi_acc_download": "ncbi-acc-download",
}
#: The programs upstream starts by name, which must be in the helper environment's ``bin/``:
#: ``hmmpfam2`` (hmmer2) and ``hmmscan`` (hmmer) find the domains, ``muscle`` 3.8 aligns for ``--profile-alignment``.
PARAS_BINARIES: tuple[str, ...] = ("hmmpfam2", "hmmscan", "muscle")

#: The file run by path in the helper environment (it imports nothing of this package).
PARAS_DRIVER_SCRIPT = Path(__file__).with_name("paras_driver.py")
PARAS_DRIVER_NAME = "paras_driver.py"

PARAS_HELPER_ENV_HINT = (
    "'funsuite setup --tools paras' creates workflow/envs/paras.yaml (conda env 'funsuite-paras') and "
    f"stores {PARAS_ENV_VAR} in the funsuite environments; otherwise point {PARAS_ENV_VAR} at that "
    "environment's prefix or bin/ directory; nothing is installed at run time"
)


class ParasError(RuntimeError):
    """Base of this module's errors."""


class ParasDriverError(ParasError):
    """The driver process failed as a whole: no interpreter, a refusal, a crash, or no answer written."""


class ParasInputError(ParasError, ValueError):
    """The input holds no protein sequences, or cannot be read as a FASTA, GenBank file or sample."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def paras_root() -> Path:
    """The model directory: ``FUNSUITE_PARAS_DIR`` or ``third_party/paras`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root("paras")


def paras_env_python() -> Path | None:
    """Interpreter of the helper environment, or ``None`` when none is configured.

    ``FUNSUITE_PARAS_ENV`` may name the environment prefix or its ``bin/`` directory. Without it, the
    current interpreter is used only when it can already import ``parasect`` and ``sklearn`` (inside the
    helper environment itself).
    """
    raw = os.environ.get(PARAS_ENV_VAR)
    if raw:
        base = Path(raw).expanduser().resolve()
        for candidate in (base / "python", base / "bin" / "python"):
            if candidate.is_file():
                return candidate
        return base / "bin" / "python"  # reported as missing by the health check
    if all(importlib.util.find_spec(m) is not None for m in ("parasect", "sklearn")):
        return Path(sys.executable)
    return None


def paras_env_bin(python: Path | None = None) -> Path | None:
    """``bin/`` of the helper environment (where ``hmmpfam2``, ``hmmscan`` and ``muscle`` must be), or ``None``."""
    if python is not None:
        return python.parent
    return env_bin_dir(PARAS_ENV_VAR)


def model_file(model: str, root: Path | None = None) -> Path:
    """The archive of ``model`` (a key of :data:`PARAS_MODEL_KEYS`) in the model directory."""
    if model not in MODELS:
        raise ValueError(f"unknown PARAS model {model!r}: expected one of {', '.join(PARAS_MODEL_KEYS)}")
    return (root or paras_root()) / MODELS[model][0]


def model_tool(model: str) -> str:
    """``PARAS`` or ``PARASECT``: the tool name a call of ``model`` carries."""
    return PARAS_TOOL if MODELS[model][2] == "paras" else PARASECT_TOOL


def model_method(model: str) -> str:
    """``upstream:paras@2.0.2-zenodo-18682178`` (or ``upstream:parasect@...``): the model family, the PyPI
    release of the code and the Zenodo record of the models."""
    return upstream_method(MODELS[model][2], PARAS_VERSION_LABEL)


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
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

PARAS_ASSET_KEYS: tuple[str, ...] = ("models", "model_metadata")


def paras_asset_problems(root: Path | None = None) -> dict[str, list[str]]:
    """Problems per asset key (``PARAS_ASSET_KEYS``); every list empty when the assets are ready.

    Covers the four model archives (size and sha256) and ``model_metadata.txt`` (the file the driver
    reads the pickling scikit-learn from: size and sha256). Nothing is downloaded.
    """
    root = root or paras_root()
    problems: dict[str, list[str]] = {key: [] for key in PARAS_ASSET_KEYS}
    setup_hint = "Run 'funsuite setup --tools paras' (or 'funsuite bootstrap-paras') during installation."
    for filename, (size, digest) in PARAS_FILES.items():
        key = "model_metadata" if filename == METADATA_FILE else "models"
        path = root / filename
        if not _size_ok(path, size):
            problems[key].append(
                f"PARAS file missing or truncated: {path} (expected {size} bytes, from Zenodo record "
                f"{PARAS_ZENODO_RECORD}). {setup_hint}{asset_root_hint('paras')}"
            )
        elif sha256_of(path) != digest:
            problems[key].append(
                f"PARAS file {path} does not match the pinned sha256 {digest[:12]}...; delete the file and "
                f"{setup_hint[0].lower()}{setup_hint[1:]}{asset_root_hint('paras')}"
            )
    return problems


def missing_paras_assets(root: Path | None = None) -> list[str]:
    """Flat list of :func:`paras_asset_problems` messages (empty when the assets are ready)."""
    return [message for messages in paras_asset_problems(root).values() for message in messages]


def probe_packages(python: Path, modules: dict[str, str] | None = None) -> dict[str, bool]:
    """``{distribution name: importable}`` for ``modules`` inside the interpreter ``python`` (no import runs)."""
    return module_status(python, modules or PARAS_PACKAGES)


def check_paras_health() -> dict[str, Any]:
    """Health record of the ``paras`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the four models and the metadata file in the model directory (size and sha256);
    ``binaries`` the helper environment's interpreter and the programs upstream starts by name
    (``hmmpfam2``, ``hmmscan``, ``muscle``, in that environment's ``bin/``); ``packages`` what that
    interpreter can import. The installed ``paras`` must be :data:`PARAS_VERSION`, scikit-learn must be
    :data:`PARAS_SKLEARN_VERSION` (the version the models were pickled with) and every requirement
    ``paras`` declares must be met. Nothing is downloaded or installed and no model is loaded.
    """
    status: dict[str, Any] = {
        "name": "paras",
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    problems = paras_asset_problems(paras_root())
    for key in PARAS_ASSET_KEYS:
        status["assets"][key] = not problems[key]
        if problems[key]:
            status["ready"] = False
            status["errors"].extend(problems[key])

    python = paras_env_python()
    status["binaries"]["paras_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in PARAS_PACKAGES.values():
            status["packages"][dist] = False
        for name in PARAS_BINARIES:
            status["binaries"][name] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"PARAS helper environment not configured{where}: {PARAS_HELPER_ENV_HINT}."
            f"{unset_variable_note(PARAS_ENV_VAR)}"
        )
        return status

    bin_dir = paras_env_bin(python)
    for name in PARAS_BINARIES:
        # Strict: upstream starts these by name, and the driver puts this bin/ first on PATH, so a
        # copy elsewhere on the host's PATH is not the one a run uses (and is not looked up).
        found = bin_dir is not None and (bin_dir / name).is_file() and os.access(bin_dir / name, os.X_OK)
        status["binaries"][name] = found
        if not found:
            status["ready"] = False
            status["errors"].append(
                f"Required program '{name}' not found in {bin_dir}: it comes with the helper environment "
                f"(hmmer2 for hmmpfam2, hmmer for hmmscan, muscle 3.8.1551). {PARAS_HELPER_ENV_HINT}."
            )

    status["packages"].update(probe_packages(python))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the PARAS helper environment {python}: {', '.join(missing)}. "
            "They are installed when workflow/envs/paras.yaml is created and paras.post-deploy.sh has run; "
            "nothing is installed at run time."
        )
        return status

    versions = {
        "paras": (distribution_version(python, "paras"), PARAS_VERSION),
        "scikit-learn": (distribution_version(python, "scikit-learn"), PARAS_SKLEARN_VERSION),
    }
    for dist, (found_version, wanted) in versions.items():
        status["version" if dist == "paras" else "sklearn_version"] = found_version
        if found_version != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found_version or '(not installed)'} in the PARAS helper environment {python}, "
                f"but {wanted} is pinned"
                + (
                    " (the published models were pickled with it, and upstream re-trains them under another "
                    "version instead of loading them)"
                    if dist == "scikit-learn"
                    else ""
                )
                + ". Recreate the environment from workflow/envs/paras.yaml and run paras.post-deploy.sh; "
                "nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "paras")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of paras {PARAS_VERSION} are not met in {python}: {'; '.join(unmet)}. "
            "Recreate the environment from workflow/envs/paras.yaml and run paras.post-deploy.sh."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-paras)
# ---------------------------------------------------------------------------------------------


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _file_intact(root: Path, filename: str) -> bool:
    size, digest = PARAS_FILES[filename]
    path = root / filename
    return _size_ok(path, size) and sha256_of(path) == digest


def _download_file(filename: str, root: Path, reporter: Any = None) -> None:
    """Fetch one pinned file through a ``.part`` file; refuse any size, md5 or sha256 but the pinned ones."""
    size, digest = PARAS_FILES[filename]
    url = PARAS_MODEL_URL.format(name=filename)
    target = root / filename
    manual = (
        f"Download {url} (sha256 {digest}) by hand into {root} and rerun 'funsuite setup --tools paras'."
    )
    root.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(f"Downloading {url} ({size} bytes) -> {target}", reporter)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}. {manual}") from exc
    problems: list[str] = []
    if part.stat().st_size != size:
        problems.append(f"{part.stat().st_size} bytes, not the pinned {size}")
    else:
        md5 = hashlib.md5()  # the checksum Zenodo publishes for the record: integrity, not security
        with part.open("rb") as handle:
            for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                md5.update(chunk)
        if md5.hexdigest() != PARAS_FILE_MD5[filename]:
            problems.append(f"md5 {md5.hexdigest()}, not the one Zenodo publishes ({PARAS_FILE_MD5[filename]})")
        elif sha256_of(part) != digest:
            problems.append(f"sha256 {sha256_of(part)}, not the pinned {digest}")
    if problems:
        part.unlink()
        raise RuntimeError(
            f"The download of {url} has {problems[0]}; it was deleted and nothing was installed. "
            "Review the pins in src/funsuite_bgc_np/paras.py."
        )
    os.replace(part, target)


def bootstrap_paras(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download the four published models and their metadata file (installation only).

    Idempotent: a file that is present with the pinned size and sha256 is left alone; a missing,
    truncated or different one is downloaded again from Zenodo record 18682178 (the URLs upstream's
    own commands use) and verified before it replaces anything. The Python packages and the
    programs are **not** installed here: they come from ``workflow/envs/paras.yaml`` and
    ``paras.post-deploy.sh`` when the helper environment is created. Raises ``RuntimeError`` when the
    result does not pass :func:`missing_paras_assets`.
    """
    root = target_dir or paras_root()
    _say(f"Bootstrapping PARAS / PARASECT (the models of Zenodo record {PARAS_ZENODO_RECORD})...", reporter)
    for filename in PARAS_FILES:
        if _file_intact(root, filename):
            _say(f"{filename} already present and intact in {root}", reporter)
        else:
            _download_file(filename, root, reporter)
    problems = missing_paras_assets(root)
    if problems:
        raise RuntimeError("PARAS bootstrap incomplete:\n  - " + "\n  - ".join(problems))
    _say(
        f"PARAS assets ready: {len(PARAS_FILES) - 1} models ({PARAS_MODEL_RECORD}) and {METADATA_FILE} in {root}. "
        f"Python packages and programs: {PARAS_HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# Input: proteins
# ---------------------------------------------------------------------------------------------

GENBANK_SUFFIXES = (".gbk", ".gb", ".gbff", ".genbank")
FASTA_SUFFIXES = (".fasta", ".fa", ".faa", ".fas", ".fsa", ".pep")


@dataclass
class ProteinInput:
    """The proteins a run gives upstream, keyed by the identifier the answer reports them under."""

    #: ``(identifier, sequence)`` in first-seen order, each identifier once.
    proteins: list[tuple[str, str]] = field(default_factory=list)
    #: ``"sample"`` (the antiSMASH region files of a sample), ``"genbank"``, ``"fasta"`` or ``"chemical_structure"``
    #: (the A domains of a Chemical Structure run, T243).
    kind: str = "fasta"
    #: The files the proteins were read from.
    files: list[Path] = field(default_factory=list)
    #: ``protein identifier -> {"protein_id": ..., "file": ...}`` for a GenBank source (the NCBI protein
    #: accession upstream's own GenBank mode would name the protein by).
    details: dict[str, dict[str, str | None]] = field(default_factory=dict)
    #: CDS features of a GenBank source that were left out, with the reason.
    skipped: list[str] = field(default_factory=list)

    def fasta(self) -> str:
        return "".join(f">{name}\n{sequence}\n" for name, sequence in self.proteins)

    def describe(self, path: Path) -> dict[str, Any]:
        return {
            "path": str(path),
            "kind": self.kind,
            "files": [str(f) for f in self.files],
            "proteins": len(self.proteins),
            "skipped": list(self.skipped),
        }


def _clean_sequence(raw: str) -> str:
    return "".join(raw.split()).rstrip("*").upper()


def _add_protein(found: ProteinInput, name: str, sequence: str, source: Path) -> None:
    sequence = _clean_sequence(sequence)
    if not sequence:
        found.skipped.append(f"{name}: empty sequence ({source.name})")
        return
    for known_name, known_sequence in found.proteins:
        if known_name == name:
            if known_sequence != sequence:
                raise ParasInputError(
                    f"{source}: the identifier {name!r} names two different proteins; upstream keeps one "
                    "of them silently, so the input is refused. Make the identifiers unique."
                )
            return
    found.proteins.append((name, sequence))


def read_fasta(path: Path, found: ProteinInput | None = None) -> ProteinInput:
    """Protein sequences of a FASTA file, keyed by the first word of each header."""
    from Bio import SeqIO

    found = found or ProteinInput(kind="fasta")
    try:
        records = list(SeqIO.parse(str(path), "fasta"))
    except (OSError, ValueError) as exc:
        raise ParasInputError(f"{path} cannot be read as a FASTA file: {exc}") from exc
    for record in records:
        _add_protein(found, record.id, str(record.seq), path)
    found.files.append(path)
    return found


def read_genbank(path: Path, found: ProteinInput | None = None) -> ProteinInput:
    """The ``/translation`` of every CDS of a GenBank file, keyed by ``locus_tag`` (else ``protein_id``,
    else ``gene``). Upstream's own GenBank mode keys them by ``protein_id`` first; FunSuite keys proteins by
    ``locus_tag`` everywhere (design rule R6), and the ``protein_id`` is kept in the answer."""
    from Bio import SeqIO

    found = found or ProteinInput(kind="genbank")
    try:
        records = list(SeqIO.parse(str(path), "genbank"))
    except (OSError, ValueError) as exc:
        raise ParasInputError(f"{path} cannot be read as a GenBank file: {exc}") from exc
    for record in records:
        for feature in record.features:
            if feature.type != "CDS":
                continue
            qualifiers = feature.qualifiers
            name = next(
                (qualifiers[q][0] for q in ("locus_tag", "protein_id", "gene") if qualifiers.get(q)), None
            )
            where = f"{record.id}:{int(feature.location.start) + 1}-{int(feature.location.end)}"
            if name is None:
                found.skipped.append(f"CDS {where}: no locus_tag, protein_id or gene")
                continue
            if not qualifiers.get("translation"):
                found.skipped.append(f"{name}: no /translation ({where})")
                continue
            _add_protein(found, name, qualifiers["translation"][0], path)
            found.details.setdefault(
                name,
                {"protein_id": (qualifiers.get("protein_id") or [None])[0], "file": path.name},
            )
    found.files.append(path)
    return found


def sample_region_files(path: Path) -> list[Path]:
    """The antiSMASH region GenBank files of a sample: ``<sample>/antismash/*.region*.gbk``.

    ``path`` is the sample's results directory, its ``antismash`` directory, or a report in it
    (``consolidated/fungi_bgc_consolidated.json``, ``chemical_structure/chemical_structure.json``...).
    """
    if path.is_file():
        path = sample_dir_of_report(path)
    candidates = [ResultsLayout(path).locate("antismash"), path] if path.name != "antismash" else [path]
    for directory in candidates:
        files = sorted(directory.glob("*.region*.gbk")) if directory.is_dir() else []
        if files:
            return files
    return []


def collect_proteins(path: str | Path) -> ProteinInput:
    """The proteins of ``path``: a FASTA, a GenBank file, or a sample (its antiSMASH region files)."""
    path = Path(path).expanduser().resolve()
    if not path.exists():
        raise ParasInputError(f"input does not exist: {path}")
    if path.is_dir() or path.suffix.lower() == ".json":
        regions = sample_region_files(path)
        if not regions:
            raise ParasInputError(
                f"no antiSMASH region GenBank file (antismash/*.region*.gbk) found for {path}; give a "
                "GenBank file or a protein FASTA instead"
            )
        found = ProteinInput(kind="sample")
        for region in regions:
            read_genbank(region, found)
    else:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            head = handle.read(4096).lstrip()
        if path.suffix.lower() in GENBANK_SUFFIXES or head.startswith("LOCUS"):
            found = read_genbank(path)
        elif path.suffix.lower() in FASTA_SUFFIXES or head.startswith(">"):
            found = read_fasta(path)
        else:
            raise ParasInputError(
                f"{path} is neither a FASTA ('>' first) nor a GenBank file ('LOCUS' first) nor a sample directory"
            )
    if not found.proteins:
        raise ParasInputError(f"no protein sequence found in {path}")
    return found


# ---------------------------------------------------------------------------------------------
# Batch driver: upstream's predictor in a process of funsuite-paras, no network
# ---------------------------------------------------------------------------------------------


class ParasDriver:
    """Run :mod:`funsuite_bgc_np.paras_driver` in the helper environment: JSON in, JSON out.

    :meth:`predict` starts one process with the helper environment's interpreter
    (:func:`paras_env_python`: ``FUNSUITE_PARAS_ENV``) whose ``PATH`` starts with that environment's
    ``bin/`` (upstream starts ``hmmpfam2``, ``hmmscan`` and ``muscle`` by name), which loads the model once
    and answers every protein by calling upstream's own ``run_paras`` / ``run_parasect``. It opens no port
    and reads no terminal: the request and the answer are two files in a temporary directory. ``threads``
    is the job's allocation (``None``: every available CPU, T100) for the BLAS pools (the forests are
    pickled with ``n_jobs=1`` and a fixed seed, so an answer does not depend on it). ``time_limit`` bounds
    each process (default: a fresh ``TOOL_TIMEOUTS_MIN["paras"]`` budget); past it the process group is
    killed and :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` is raised. The driver's output lines go
    to ``log`` (default: this module's logger) and to ``on_line`` (the caller's run log) as they come.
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
        self.root = (root or paras_root()).resolve()
        self.python = Path(python) if python else paras_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        #: How many driver processes this object started (each loads the model once).
        self.runs = 0
        #: Versions the last answer reported (recorded in the payload).
        self.versions: dict[str, str | None] = {}

    def environment(self, scratch: Path) -> dict[str, str]:
        """Environment of the driver process: the helper env's ``bin/`` first on ``PATH``, none of this
        environment's ``PYTHONPATH``, the thread pools at the job's allocation, matplotlib (imported by
        pikachu) headless and with its cache in the scratch directory instead of the user's home."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env["PYTHONUNBUFFERED"] = "1"
        env["MPLBACKEND"] = "Agg"
        env["MPLCONFIGDIR"] = str(scratch / "matplotlib")
        return thread_environment(self.threads, base=env)

    def predict(
        self,
        proteins: ProteinInput,
        model: str = PARAS_DEFAULT_MODEL,
        top_n: int | None = PARAS_DEFAULT_TOP_N,
        profile_alignment: bool = False,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """``(domains, note)``: one entry per A domain upstream found, in its order, with its ranked substrates.

        ``note`` is upstream's own ``no adenylation domains found`` when none of the proteins holds one.
        A refusal or a crash of the driver raises :class:`ParasDriverError` with what it printed; a run
        past its time limit raises :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`.
        """
        if model not in MODELS:
            raise ValueError(f"unknown PARAS model {model!r}: expected one of {', '.join(PARAS_MODEL_KEYS)}")
        if self.python is None or not Path(self.python).is_file():
            raise ParasDriverError(
                f"PARAS helper environment not configured: {PARAS_HELPER_ENV_HINT}."
                f"{unset_variable_note(PARAS_ENV_VAR)}"
            )
        problems = missing_paras_assets(self.root)
        if problems:
            raise ParasDriverError("PARAS is not ready:\n  - " + "\n  - ".join(problems))
        if not proteins.proteins:
            raise ParasInputError("no protein sequence to predict")
        limit = self.time_limit or TimeLimit.start("paras", tool="the PARAS driver")
        threads = resolve_cpus(self.threads)
        with tempfile.TemporaryDirectory(prefix="funsuite_paras_") as tmp:
            scratch = Path(tmp)
            fasta = scratch / "proteins.fasta"
            fasta.write_text(proteins.fasta(), encoding="utf-8")
            temp_dir = scratch / "upstream"
            temp_dir.mkdir()
            request = scratch / "request.json"
            response = scratch / "response.json"
            request.write_text(
                json.dumps(
                    {
                        "version": PROTOCOL_VERSION,
                        "model": model,
                        "model_dir": str(self.root),
                        "fasta": str(fasta),
                        "temp_dir": str(temp_dir),
                        "profile_alignment": bool(profile_alignment),
                        "top_n": top_n,
                    }
                ),
                encoding="utf-8",
            )
            # -I: isolated mode. This package's directory (base.py, reporting.py, ...) must not lead
            # sys.path in an environment that has none of its dependencies, and no PYTHON* variable of
            # the caller may change what upstream imports. -B: write no __pycache__ into the environment.
            cmd = [str(self.python), "-I", "-B", str(PARAS_DRIVER_SCRIPT), str(request), str(response)]
            self.log.info(
                "PARAS driver: %d protein(s), model %s, with %s on %d thread(s) (the model loads once in the process)",
                len(proteins.proteins),
                model,
                self.python,
                threads,
            )
            tail: deque[str] = deque(maxlen=15)
            self.runs += 1
            try:
                # A driver reads its request from a file, never the terminal (T117).
                proc = subprocess.Popen(
                    cmd,
                    cwd=scratch,
                    env=self.environment(scratch),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    start_new_session=True,
                )
            except OSError as exc:
                raise ParasDriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[paras driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise ParasDriverError(
                    f"{PARAS_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail)
                )
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ParasDriverError(f"the PARAS driver wrote no readable answer: {exc}") from exc
        return self._domains(answer, model)

    def _domains(self, answer: Any, model: str) -> tuple[list[dict[str, Any]], str | None]:
        """The driver's answer in the documented shape; anything else is a driver error."""
        if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
            raise ParasDriverError(
                f"the PARAS driver answered format version {answer.get('version') if isinstance(answer, dict) else None!r}, "
                f"expected {PROTOCOL_VERSION}: {str(answer)[:200]}"
            )
        rows = answer.get("domains")
        if not isinstance(rows, list) or answer.get("model") != model:
            raise ParasDriverError(f"the PARAS driver answered an unexpected payload: {str(answer)[:200]}")
        self.versions = {"paras": answer.get("paras"), "sklearn": answer.get("sklearn")}
        domains: list[dict[str, Any]] = []
        for index, row in enumerate(rows):
            try:
                domains.append(validate_domain(row))
            except (TypeError, ValueError, KeyError) as exc:
                raise ParasDriverError(
                    f"the PARAS driver answered an unexpected payload for domain {index}: {exc}: {str(row)[:200]}"
                ) from exc
        note = answer.get("note")
        return domains, note if isinstance(note, str) else None


def validate_domain(row: Any) -> dict[str, Any]:
    """The fields of one driver domain or raise: a missing key, a non-integer coordinate, an empty or
    unsorted substrate list all mean the driver broke its own contract."""
    if not isinstance(row, dict):
        raise TypeError(f"expected a JSON object, got {type(row).__name__}")
    for key in ("protein", "sequence", "signature", "extended_signature"):
        if not isinstance(row[key], str):
            raise ValueError(f"{key} must be a string, got {row[key]!r}")
    for key in ("domain_nr", "start", "end", "n_substrates"):
        if type(row[key]) is not int:
            raise ValueError(f"{key} must be an integer, got {row[key]!r}")
    if not 0 <= row["start"] < row["end"]:
        raise ValueError(f"the coordinates {row['start']}-{row['end']} are not a slice")
    predictions = row["predictions"]
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("predictions must be a non-empty list")
    numbers: list[float] = []
    for prediction in predictions:
        if not isinstance(prediction["substrate"], str) or not isinstance(prediction["probability"], float):
            raise ValueError(f"malformed prediction {prediction!r}")
        numbers.append(prediction["probability"])
    if numbers != sorted(numbers, reverse=True):
        raise ValueError("predictions are not sorted by decreasing number")
    return row


# ---------------------------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------------------------


def domain_record(
    row: dict[str, Any],
    model: str,
    details: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """One A domain as ``funsuite paras`` writes it.

    Coordinates follow FunSuite (1-based inclusive in the protein); ``upstream_start`` /
    ``upstream_end`` are upstream's own (the slice ``protein[start:end]``, 0-based start: the numbers its
    output file prints). ``confidence`` is the model's own number for the top substrate, whose meaning is
    ``score_kind`` (:data:`SCORE_KINDS`); ``alternative_substrates`` lists the top ``n`` substrates with
    the call first, as Chemical Structure records its predictors' lists.
    """
    top = row["predictions"][0]
    return {
        "protein": row["protein"],
        "protein_id": (details or {}).get("protein_id"),
        "domain_nr": row["domain_nr"],
        "domain_start": row["start"] + 1,
        "domain_end": row["end"],
        "upstream_start": row["start"],
        "upstream_end": row["end"],
        "domain_length": len(row["sequence"]),
        "signature": row["signature"],
        "extended_signature": row["extended_signature"],
        "predicted_substrate": top["substrate"],
        "confidence": top["probability"],
        "substrate_smiles": top["smiles"],
        "alternative_substrates": [
            {"substrate": p["substrate"], "confidence": p["probability"]} for p in row["predictions"]
        ],
        "n_substrates": row["n_substrates"],
        "tool": model_tool(model),
        "model": model,
        "method": model_method(model),
    }


def run_paras(
    proteins: ProteinInput,
    driver: ParasDriver,
    model: str = PARAS_DEFAULT_MODEL,
    top_n: int | None = PARAS_DEFAULT_TOP_N,
    profile_alignment: bool = False,
    source: Path | None = None,
) -> dict[str, Any]:
    """Standalone ``funsuite paras`` payload: one entry per A domain upstream found, plus what answered."""
    rows, note = driver.predict(proteins, model=model, top_n=top_n, profile_alignment=profile_alignment)
    kind, kind_note = SCORE_KINDS[MODELS[model][2]]
    domains = [domain_record(row, model, proteins.details.get(row["protein"])) for row in rows]
    return {
        "tool": model_tool(model),
        "model": model,
        "method": model_method(model),
        "upstream_version": PARAS_VERSION,
        "model_record": PARAS_MODEL_RECORD,
        "model_file": MODELS[model][0],
        "model_sha256": PARAS_FILES[MODELS[model][0]][1],
        "sklearn": driver.versions.get("sklearn") or PARAS_SKLEARN_VERSION,
        "score_kind": kind,
        "score_note": kind_note,
        "profile_alignment": bool(profile_alignment),
        "top_n": top_n,
        "input": proteins.describe(source) if source is not None else None,
        "proteins_with_domains": len({d["protein"] for d in domains}),
        "domains": domains,
        "note": note,
        "driver_runs": driver.runs,
    }
