"""DeepLoc 2.1 from the user's own licensed copy, run in a helper environment (board decision 40, T293).

DeepLoc 2.1 (Odum et al., *Nucleic Acids Res.* 2024, doi:10.1093/nar/gkae237; DTU Health Tech,
https://services.healthtech.dtu.dk/services/DeepLoc-2.1/) predicts the subcellular localization(s) of a
eukaryotic protein (ten labels), the sorting signals behind them and its membrane type(s) (four labels).
Its academic licence forbids redistribution, so FunSuite installs only the copy the user downloaded
(:mod:`funsuite_bgc_np.licensed_tools`): ``funsuite setup --tools deeploc2 --licensed-package
deeploc2=<deeploc2_package>`` copies it into ``third_party/deeploc2`` (``FUNSUITE_DEEPLOC2_DIR``) with a
manifest, creates the helper environment ``funsuite-deeploc2`` (``workflow/envs/deeploc2.yaml``, reached
through ``FUNSUITE_DEEPLOC2_ENV``) and fetches the ESM-1b weights of the Fast model into torch's hub cache.
DeepLoc 2.1 is the user's choice at ``funsuite setup`` (T668, decisions 77 and 78): the pre-flight reports it as "not chosen at setup" when
the user did not choose it, and fails, naming ``funsuite setup``, when the user chose it and its copy is missing or broken.

**What runs.** :class:`DeepLoc2Driver` starts :mod:`funsuite_bgc_np.deeploc2_driver` with the helper
environment's interpreter: it puts the installed copy on ``sys.path`` and calls upstream's own
``DeepLoc2.deeploc2.main`` (what upstream's ``deeploc2 -f <fasta> -o <dir> -m Fast`` runs), which writes
upstream's result table. The package is never pip-installed (its ``setup.py`` would download ESM-1b from
a post-install hook) and never modified. ``funsuite deeploc2`` copies that table unchanged to
``deeploc2_results.csv`` and writes ``deeploc2_predictions.json``: per protein the localizations, signals
and membrane types upstream called and its probabilities, with ``method`` ``upstream:deeploc@2.1``.

**Only the Fast model.** Upstream's Accurate model (ProtT5-XL-UniRef50, about 32 GB of memory) loads its
weights with ``transformers``' ``from_pretrained``, which downloads them the first time; a run never
downloads (AGENTS.md), so ``--model Accurate`` is refused. The Fast model reads ESM-1b
(``esm1b_t33_650M_UR50S``) through fair-esm's ``esm.pretrained``, from ``<torch hub>/checkpoints``
(``TORCH_HOME``, else ``XDG_CACHE_HOME/torch``, else ``~/.cache/torch``: torch's own rule), where setup
downloads the two files fair-esm would fetch from the same URLs, size and sha256 pinned
(:data:`ESM1B_FILES`). Upstream's Fast model reads at most 1022 residues: a longer protein is read as its
first and last 511 (``clip_middle`` in ``deeploc2.py``); the JSON records each protein's length.

**Pipeline wiring** (Step 2 BGC Annotate's localization evidence, Snakemake, web) is card T275's; this
module is the install, the pre-flight and the standalone command.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .bgc_mac_map import torch_hub_checkpoints_dir
from .consolidation.models import upstream_method
from .defaults import resolve_cpus, thread_environment
from .deeploc2_driver import MODEL as DRIVER_MODEL
from .deeploc2_driver import PROTOCOL_VERSION
from . import licensed_tools
from .licensed_tools import DEEPLOC2, manifest_sha256, package_health, sha256_of
from .reporting import TimeLimit, guard_process
from .tool_assets import asset_dir_variable
from .tool_envs import (
    distribution_version,
    module_status,
    tool_subprocess_env,
    unset_variable_note,
)

logger = logging.getLogger("funsuite.deeploc2")

DEEPLOC2_TOOL = "DeepLoc 2.1"
DEEPLOC2_VERSION = "2.1"
#: ``upstream:deeploc@2.1``: every value FunSuite writes from DeepLoc 2.1's answer carries it.
DEEPLOC2_METHOD = upstream_method("deeploc", DEEPLOC2_VERSION)
DEEPLOC2_ENV_VAR = "FUNSUITE_DEEPLOC2_ENV"
DEEPLOC2_DIR_VAR = asset_dir_variable("deeploc2")
DEEPLOC2_ENV_FILE = "workflow/envs/deeploc2.yaml"
DEEPLOC2_ENV_NAME = "funsuite-deeploc2"

#: Upstream's two models (``-m``) and the one installed (:data:`DEEPLOC2_MODEL`).
DEEPLOC2_MODELS: tuple[str, ...] = ("Fast", "Accurate")
DEEPLOC2_MODEL = DRIVER_MODEL
#: The protein language model of the Fast model (fair-esm's name).
DEEPLOC2_ESM_MODEL = "esm1b_t33_650M_UR50S"
ACCURATE_REFUSAL = (
    "DeepLoc 2.1's Accurate model (ProtT5-XL-UniRef50, about 32 GB of memory) is not installed: upstream "
    "downloads its weights from Hugging Face the first time it runs, and FunSuite downloads nothing at run "
    "time (board decision 40). Use the Fast model (ESM-1b), which 'funsuite setup --tools deeploc2' installs."
)

#: The two files fair-esm 2.0.0 reads for ``esm1b_t33_650M_UR50S`` (``esm.pretrained``
#: ``_download_model_and_regression_data``), the URLs it fetches them from, and their size and sha256
#: (2026-10-19: sizes from the server's Content-Length; sha256 computed on the files downloaded then, whose
#: md5 matched the server's ETag, an 8 MiB-part multipart ETag ``80558ee2...-934`` for the model and the plain
#: md5 ``e7fe626d...`` for the regression head).
ESM1B_URLS: dict[str, str] = {
    f"{DEEPLOC2_ESM_MODEL}.pt": f"https://dl.fbaipublicfiles.com/fair-esm/models/{DEEPLOC2_ESM_MODEL}.pt",
    f"{DEEPLOC2_ESM_MODEL}-contact-regression.pt": (
        f"https://dl.fbaipublicfiles.com/fair-esm/regression/{DEEPLOC2_ESM_MODEL}-contact-regression.pt"
    ),
}
ESM1B_FILES: dict[str, tuple[int, str]] = {
    f"{DEEPLOC2_ESM_MODEL}.pt": (
        7_828_576_466,
        "0569754efaff7dcb7e068c27367bc73f10afb4b450ea30aac30d9bc60783a8b1",
    ),
    f"{DEEPLOC2_ESM_MODEL}-contact-regression.pt": (
        3_174,
        "77193a8814f0db0b36a03aebb1a311adc6b4745f463c04839defc15407bbb28a",
    ),
}

#: Import names probed inside the helper environment -> distribution names: what the driver's import of
#: ``DeepLoc2.deeploc2`` reaches (upstream's ``install_requires``; ``Bio`` is Biopython's ``Bio``).
DEEPLOC2_PACKAGES: dict[str, str] = {
    "torch": "torch",
    "esm": "fair-esm",
    "pytorch_lightning": "pytorch-lightning",
    "transformers": "transformers",
    "onnxruntime": "onnxruntime",
    "sentencepiece": "sentencepiece",
    "pandas": "pandas",
    "numpy": "numpy",
    "scipy": "scipy",
    "matplotlib": "matplotlib",
    "Bio": "biopython",
    "pkg_resources": "setuptools",
}
#: The versions ``workflow/envs/deeploc2.yaml`` pins of the packages the numbers depend on (the stack
#: that reproduced the package's own reference output, ``docs/third_party_licenses.md``).
DEEPLOC2_PINS: dict[str, str] = {"torch": "2.5.1", "fair-esm": "2.0.0", "pytorch-lightning": "2.4.0"}

#: The header of upstream's result table (``deeploc2.py``): four call columns, then the probability of each
#: of the ten localizations and of the four membrane types, in this order. Another header is refused.
LOCALIZATIONS: tuple[str, ...] = (
    "Cytoplasm",
    "Nucleus",
    "Extracellular",
    "Cell membrane",
    "Mitochondrion",
    "Plastid",
    "Endoplasmic reticulum",
    "Lysosome/Vacuole",
    "Golgi apparatus",
    "Peroxisome",
)
MEMBRANE_TYPES: tuple[str, ...] = ("Peripheral", "Transmembrane", "Lipid anchor", "Soluble")
UPSTREAM_HEADER: tuple[str, ...] = (
    "Protein_ID",
    "Localizations",
    "Signals",
    "Membrane types",
    *LOCALIZATIONS,
    *MEMBRANE_TYPES,
)
#: The longest protein upstream's Fast model reads whole (``clip_middle``: first and last 511 residues beyond it).
FAST_MAX_RESIDUES = 1022

#: The files ``funsuite deeploc2`` writes in its output directory.
RESULTS_CSV = "deeploc2_results.csv"
PREDICTIONS_JSON = "deeploc2_predictions.json"

DEEPLOC2_DRIVER_SCRIPT = Path(__file__).with_name("deeploc2_driver.py")
DEEPLOC2_DRIVER_NAME = "deeploc2_driver.py"

DEEPLOC2_HELPER_ENV_HINT = (
    f"'funsuite setup --tools deeploc2 --licensed-package deeploc2=<your DeepLoc 2.1 copy>' creates "
    f"{DEEPLOC2_ENV_FILE} (conda env '{DEEPLOC2_ENV_NAME}') and stores {DEEPLOC2_ENV_VAR} in the funsuite "
    f"environments; otherwise point {DEEPLOC2_ENV_VAR} at that environment's prefix or bin/ directory; "
    "nothing is installed at run time"
)


class DeepLoc2Error(RuntimeError):
    """Base of this module's errors."""


class DeepLoc2DriverError(DeepLoc2Error):
    """The driver process failed as a whole: no interpreter, a refusal, a crash, or no answer written."""


class DeepLoc2InputError(DeepLoc2Error, ValueError):
    """The input holds no usable protein sequence, or cannot be read as a protein FASTA."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def deeploc2_root() -> Path:
    """The installed copy: ``FUNSUITE_DEEPLOC2_DIR`` or ``third_party/deeploc2``."""
    return licensed_tools.package_root(DEEPLOC2.tool)


def deeploc2_env_python() -> Path | None:
    """Interpreter of the helper environment, or ``None`` when none is configured.

    ``FUNSUITE_DEEPLOC2_ENV`` may name the prefix or its ``bin/``. Without it, the current interpreter is
    used only when it can already import ``esm`` and ``pytorch_lightning`` (inside the helper environment).
    """
    raw = os.environ.get(DEEPLOC2_ENV_VAR)
    if raw:
        base = Path(raw).expanduser().resolve()
        for candidate in (base / "python", base / "bin" / "python"):
            if candidate.is_file():
                return candidate
        return base / "bin" / "python"  # reported as missing by the health check
    if all(importlib.util.find_spec(m) is not None for m in ("esm", "pytorch_lightning")):
        return Path(sys.executable)
    return None


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------


def _size_ok(path: Path, expected: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == expected
    except OSError:
        return False


def esm1b_problems(hub_dir: Path | None = None, *, deep: bool = False) -> list[str]:
    """The ESM-1b files missing from torch's hub cache or of another size (``deep``: or sha256)."""
    hub_dir = hub_dir or torch_hub_checkpoints_dir()
    problems: list[str] = []
    for name, (size, digest) in ESM1B_FILES.items():
        path = hub_dir / name
        if not _size_ok(path, size):
            problems.append(
                f"ESM-1b file missing or truncated in the torch hub cache: {path} (expected {size} bytes). "
                "Run 'funsuite setup --tools deeploc2' during installation (TORCH_HOME / XDG_CACHE_HOME choose "
                "the cache, as torch does)."
            )
        elif deep and sha256_of(path) != digest:
            problems.append(
                f"{path} does not match the pinned sha256 {digest[:12]}...: delete it and run "
                "'funsuite setup --tools deeploc2' again."
            )
    return problems


def check_deeploc2_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of ``deeploc2`` (the ``check_tool_health`` shape plus the licensed fields).

    A tool the user did not choose at setup (T668): ``optional`` and "not chosen at setup", and nothing else is probed;
    one the user chose that is not installed is a failure naming ``funsuite setup``, and nothing else is probed either. Installed: the copy (manifest, layout, sizes; ``deep`` also the sha256), the
    helper environment's interpreter, the packages it imports and the pinned versions of torch, fair-esm
    and pytorch-lightning, and the two ESM-1b files in torch's hub cache (sizes; ``deep`` also the
    sha256). Nothing is downloaded or installed and no model is loaded.
    """
    status = package_health(DEEPLOC2.tool, deep=deep)
    if status["optional"] or not status["installed"]:
        return status  # not chosen at setup (T668), or chosen and not installed: the copy is the first thing to give, nothing else is probed
    esm = esm1b_problems(deep=deep)
    status["assets"]["esm1b_weights"] = not esm
    if esm:
        status["ready"] = False
        status["errors"].extend(esm)

    python = deeploc2_env_python()
    status["binaries"]["deeploc2_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in DEEPLOC2_PACKAGES.values():
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"DeepLoc 2.1 helper environment not configured{where}: {DEEPLOC2_HELPER_ENV_HINT}."
            f"{unset_variable_note(DEEPLOC2_ENV_VAR)}"
        )
        return status
    status["packages"].update(module_status(python, DEEPLOC2_PACKAGES))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the DeepLoc 2.1 helper environment {python}: {', '.join(missing)}. "
            f"They are installed when {DEEPLOC2_ENV_FILE} is created; nothing is installed at run time."
        )
        return status
    for dist, wanted in DEEPLOC2_PINS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the DeepLoc 2.1 helper environment {python}, but "
                f"{wanted} is pinned. Recreate the environment from {DEEPLOC2_ENV_FILE}."
            )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup only)
# ---------------------------------------------------------------------------------------------


def _say(message: str, reporter: Any = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _download_file(name: str, hub_dir: Path, reporter: Any = None) -> None:
    """Fetch one pinned ESM-1b file through a ``.part`` file; refuse any size or sha256 but the pinned ones."""
    size, digest = ESM1B_FILES[name]
    url = ESM1B_URLS[name]
    target = hub_dir / name
    hub_dir.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(f"Downloading {url} ({size} bytes) -> {target}", reporter)
    sha = hashlib.sha256()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            for chunk in iter(lambda: response.read(8 * 1024 * 1024), b""):
                sha.update(chunk)
                out.write(chunk)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(
            f"Failed to download {url}: {exc}. Download it by hand into {hub_dir} (sha256 {digest}) and rerun "
            "'funsuite setup --tools deeploc2'."
        ) from exc
    problem = None
    if part.stat().st_size != size:
        problem = f"{part.stat().st_size} bytes, not the pinned {size}"
    elif sha.hexdigest() != digest:
        problem = f"sha256 {sha.hexdigest()}, not the pinned {digest}"
    if problem:
        part.unlink()
        raise RuntimeError(f"The download of {url} has {problem}; it was deleted and nothing was installed.")
    os.replace(part, target)


def fetch_esm1b(hub_dir: Path | None = None, reporter: Any = None) -> Path:
    """Put the two ESM-1b files of the Fast model in torch's hub cache (installation only).

    A file present with the pinned size and sha256 is left alone; any other is downloaded again from the
    URL fair-esm itself uses and verified before it replaces anything.
    """
    hub_dir = hub_dir or torch_hub_checkpoints_dir()
    for name, (size, digest) in ESM1B_FILES.items():
        path = hub_dir / name
        if _size_ok(path, size) and sha256_of(path) == digest:
            _say(f"{name} already present and intact in {hub_dir}", reporter)
            continue
        _download_file(name, hub_dir, reporter)
    problems = esm1b_problems(hub_dir, deep=True)
    if problems:
        raise RuntimeError("ESM-1b weights incomplete:\n  - " + "\n  - ".join(problems))
    return hub_dir


def bootstrap_deeploc2(source: str | Path | None = None, reporter: Any = None, hub_dir: Path | None = None) -> Path:
    """Install the user's DeepLoc 2.1 copy (when ``source`` is given) and the ESM-1b weights (setup only).

    Without ``source`` the copy already installed is verified instead; with neither, raises
    :class:`~funsuite_bgc_np.licensed_tools.LicensedPackageError` (``funsuite setup`` stops before it gets here for a tool the
    user chose and gave no files for). The helper environment comes from
    ``workflow/envs/deeploc2.yaml`` (phase 1 of ``funsuite setup``), not from here.
    """
    from .licensed_tools import install_or_verify

    install_or_verify(DEEPLOC2.tool, source, say=lambda message: _say(message, reporter))
    fetch_esm1b(hub_dir, reporter)
    _say(
        f"DeepLoc 2.1 ready: the copy in {deeploc2_root()}, ESM-1b in {hub_dir or torch_hub_checkpoints_dir()}. "
        f"Python packages: {DEEPLOC2_HELPER_ENV_HINT}.",
        reporter,
    )
    return deeploc2_root()


# ---------------------------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------------------------


@dataclass
class DeepLoc2Input:
    """The proteins of one run, keyed by the identifier upstream reports them under (the FASTA id)."""

    proteins: list[tuple[str, str]] = field(default_factory=list)
    path: Path | None = None
    skipped: list[str] = field(default_factory=list)

    def fasta(self) -> str:
        return "".join(f">{name}\n{sequence}\n" for name, sequence in self.proteins)


def read_proteins(path: str | Path) -> DeepLoc2Input:
    """The proteins of a FASTA file, keyed by the first word of each header (upstream's ``record.id``).

    A terminal ``*`` is dropped and letters are upper-cased (as for PARAS). Refused: an unreadable file,
    an identifier with a comma (upstream writes its table with unquoted commas), one identifier for two
    different sequences (upstream keeps one of them silently), and a file with no sequence. An empty
    record is skipped and listed.
    """
    from Bio import SeqIO

    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise DeepLoc2InputError(f"{path} is not a file")
    found = DeepLoc2Input(path=path)
    try:
        records = list(SeqIO.parse(str(path), "fasta"))
    except (OSError, ValueError) as exc:
        raise DeepLoc2InputError(f"{path} cannot be read as a FASTA file: {exc}") from exc
    seen: dict[str, str] = {}
    for record in records:
        name = str(record.id)
        sequence = "".join(str(record.seq).split()).rstrip("*").upper()
        if "," in name:
            raise DeepLoc2InputError(
                f"{path}: the identifier {name!r} holds a comma, which upstream's comma-separated table cannot "
                "carry; rename it."
            )
        if not sequence:
            found.skipped.append(f"{name}: empty sequence")
            continue
        if name in seen:
            if seen[name] != sequence:
                raise DeepLoc2InputError(
                    f"{path}: the identifier {name!r} names two different proteins; upstream keeps one of them "
                    "silently, so the input is refused. Make the identifiers unique."
                )
            continue
        seen[name] = sequence
        found.proteins.append((name, sequence))
    if not found.proteins:
        raise DeepLoc2InputError(f"no protein sequence found in {path}")
    return found


# ---------------------------------------------------------------------------------------------
# Batch driver: upstream's main in a process of funsuite-deeploc2, no network
# ---------------------------------------------------------------------------------------------


class DeepLoc2Driver:
    """Run :mod:`funsuite_bgc_np.deeploc2_driver` in the helper environment: JSON in, JSON out.

    :meth:`predict` starts one process with the helper environment's interpreter
    (:func:`deeploc2_env_python`), whose ``PATH`` starts with that environment's ``bin/``, which calls
    upstream's ``main`` once on every protein (ESM-1b loads once). It opens no port and reads no terminal.
    ``threads`` (``None``: every available CPU, T100) sets torch's and the BLAS pools; ``time_limit`` bounds
    the process (default: a fresh ``TOOL_TIMEOUTS_MIN["deeploc2"]`` budget), past which its process group is
    killed and :class:`~funsuite_bgc_np.reporting.ToolTimeoutError` raised.
    """

    def __init__(
        self,
        root: Path | None = None,
        python: str | Path | None = None,
        threads: int | None = None,
        time_limit: TimeLimit | None = None,
        log: logging.Logger | None = None,
        on_line: Callable[[str], None] | None = None,
        hub_dir: Path | None = None,
    ) -> None:
        self.root = (root or deeploc2_root()).resolve()
        self.python = Path(python) if python else deeploc2_env_python()
        self.threads = threads
        self.time_limit = time_limit
        self.log = log or logger
        self.on_line = on_line
        self.hub_dir = hub_dir or torch_hub_checkpoints_dir()
        #: How many driver processes this object started (each loads ESM-1b once).
        self.runs = 0
        #: What the last answer reported (versions, interpreter, threads).
        self.answer: dict[str, Any] = {}

    def environment(self, scratch: Path) -> dict[str, str]:
        """The helper env's ``bin/`` first on ``PATH``, none of this environment's ``PYTHONPATH``, the
        thread pools at the job's allocation, matplotlib (imported by upstream) headless with its cache in the
        scratch directory, and Hugging Face offline."""
        env = tool_subprocess_env(Path(self.python or sys.executable).parent)
        env.update(
            PYTHONUNBUFFERED="1",
            MPLBACKEND="Agg",
            MPLCONFIGDIR=str(scratch / "matplotlib"),
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
        )
        return thread_environment(self.threads, base=env)

    def predict(self, proteins: DeepLoc2Input, model: str = DEEPLOC2_MODEL) -> str:
        """Upstream's result table (its CSV text) for ``proteins``.

        A refusal or a crash of the driver raises :class:`DeepLoc2DriverError` with what it printed; a run
        past its time limit raises :class:`~funsuite_bgc_np.reporting.ToolTimeoutError`.
        """
        if model != DEEPLOC2_MODEL:
            raise DeepLoc2Error(ACCURATE_REFUSAL if model == "Accurate" else f"unknown DeepLoc 2.1 model {model!r}")
        if self.python is None or not Path(self.python).is_file():
            raise DeepLoc2DriverError(
                f"DeepLoc 2.1 helper environment not configured: {DEEPLOC2_HELPER_ENV_HINT}."
                f"{unset_variable_note(DEEPLOC2_ENV_VAR)}"
            )
        if not proteins.proteins:
            raise DeepLoc2InputError("no protein sequence to predict")
        limit = self.time_limit or TimeLimit.start("deeploc2", tool="the DeepLoc 2.1 driver")
        threads = resolve_cpus(self.threads)
        with tempfile.TemporaryDirectory(prefix="funsuite_deeploc2_") as tmp:
            scratch = Path(tmp)
            fasta = scratch / "proteins.fasta"
            fasta.write_text(proteins.fasta(), encoding="utf-8")
            output = scratch / "upstream"
            request = scratch / "request.json"
            response = scratch / "response.json"
            request.write_text(
                json.dumps(
                    {
                        "version": PROTOCOL_VERSION,
                        "package_dir": str(self.root),
                        "fasta": str(fasta),
                        "output_dir": str(output),
                        "model": model,
                        "threads": threads,
                        "hub_checkpoints": str(self.hub_dir),
                        "esm_files": list(ESM1B_FILES),
                    }
                ),
                encoding="utf-8",
            )
            # -I: isolated mode, no PYTHON* variable and no script directory on sys.path; -B: no
            # __pycache__ written into the installed copy (its files are pinned by the manifest).
            cmd = [str(self.python), "-I", "-B", str(DEEPLOC2_DRIVER_SCRIPT), str(request), str(response)]
            self.log.info(
                "DeepLoc 2.1 driver: %d protein(s), model %s, with %s on %d thread(s) (ESM-1b loads once)",
                len(proteins.proteins),
                model,
                self.python,
                threads,
            )
            tail: deque[str] = deque(maxlen=15)
            self.runs += 1
            try:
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
                raise DeepLoc2DriverError(f"cannot run {self.python}: {exc}") from exc
            with proc:
                assert proc.stdout is not None
                with guard_process(proc, limit, cmd):
                    for line in proc.stdout:
                        line = line.rstrip()
                        if line:
                            tail.append(line)
                            self.log.info("[deeploc2 driver] %s", line)
                            if self.on_line is not None:
                                self.on_line(line)
                    returncode = proc.wait()
            if returncode != 0:
                raise DeepLoc2DriverError(
                    f"{DEEPLOC2_DRIVER_NAME} exited with {returncode} before answering:\n" + "\n".join(tail)
                )
            try:
                answer = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise DeepLoc2DriverError(f"the DeepLoc 2.1 driver wrote no readable answer: {exc}") from exc
            if not isinstance(answer, dict) or answer.get("version") != PROTOCOL_VERSION:
                raise DeepLoc2DriverError(f"the DeepLoc 2.1 driver answered an unexpected payload: {str(answer)[:200]}")
            self.answer = answer
            table = output / str(answer.get("results_csv"))
            try:
                return table.read_text(encoding="utf-8")
            except OSError as exc:
                raise DeepLoc2DriverError(f"upstream's result table {table} cannot be read: {exc}") from exc


# ---------------------------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------------------------


def _calls(text: str) -> list[str]:
    """One call column of upstream's table: labels joined by ``|`` (upstream's own separator), or none."""
    return [part for part in text.split("|") if part]


def parse_results(table: str, proteins: DeepLoc2Input) -> list[dict[str, Any]]:
    """One record per input protein, in input order, from upstream's result table.

    The header must be :data:`UPSTREAM_HEADER` and every input protein must have exactly one row (and no
    other row may appear): anything else means the driver or upstream broke the contract.
    """
    rows = list(csv.reader(io.StringIO(table)))
    if not rows or tuple(rows[0]) != UPSTREAM_HEADER:
        raise DeepLoc2DriverError(f"upstream's table has an unexpected header: {rows[0] if rows else None!r}")
    by_id: dict[str, list[str]] = {}
    for row in rows[1:]:
        if not row:
            continue
        if len(row) != len(UPSTREAM_HEADER):
            raise DeepLoc2DriverError(f"upstream's table has a row of {len(row)} fields: {row[:3]!r}")
        if row[0] in by_id:
            raise DeepLoc2DriverError(f"upstream's table lists {row[0]!r} twice")
        by_id[row[0]] = row
    wanted = [name for name, _ in proteins.proteins]
    missing = [name for name in wanted if name not in by_id]
    extra = sorted(set(by_id) - set(wanted))
    if missing or extra:
        raise DeepLoc2DriverError(f"upstream's table does not match the input (missing {missing[:5]}, extra {extra[:5]})")
    lengths = dict(proteins.proteins)
    records: list[dict[str, Any]] = []
    n_loc = len(LOCALIZATIONS)
    for name in wanted:
        row = by_id[name]
        numbers = [float(value) for value in row[4:]]
        records.append(
            {
                "protein": name,
                "sequence_length": len(lengths[name]),
                "localizations": _calls(row[1]),
                "signals": _calls(row[2]),
                "membrane_types": _calls(row[3]),
                "localization_probabilities": dict(zip(LOCALIZATIONS, numbers[:n_loc], strict=True)),
                "membrane_type_probabilities": dict(zip(MEMBRANE_TYPES, numbers[n_loc:], strict=True)),
                "method": DEEPLOC2_METHOD,
            }
        )
    return records


def run_deeploc2(proteins: DeepLoc2Input, driver: DeepLoc2Driver, output_dir: Path) -> dict[str, Any]:
    """Run the Fast model on ``proteins``; write upstream's table and the FunSuite JSON into ``output_dir``.

    ``deeploc2_results.csv`` is upstream's own table, byte for byte; ``deeploc2_predictions.json`` holds the
    same answer per protein, the model, the installed copy (its manifest's sha256) and the versions that
    answered. Returns the JSON payload.
    """
    table = driver.predict(proteins)
    records = parse_results(table, proteins)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / RESULTS_CSV).write_text(table, encoding="utf-8")
    payload: dict[str, Any] = {
        "tool": DEEPLOC2_TOOL,
        "method": DEEPLOC2_METHOD,
        "model": DEEPLOC2_MODEL,
        "embedding": DEEPLOC2_ESM_MODEL,
        "fast_max_residues": FAST_MAX_RESIDUES,
        "package_dir": str(driver.root),
        "package_manifest_sha256": manifest_sha256(DEEPLOC2.tool, driver.root),
        "versions": driver.answer.get("versions", {}),
        "threads": driver.answer.get("torch_threads"),
        "input": {
            "path": str(proteins.path) if proteins.path else None,
            "proteins": len(proteins.proteins),
            "skipped": list(proteins.skipped),
        },
        "upstream_table": RESULTS_CSV,
        "localization_labels": list(LOCALIZATIONS),
        "membrane_type_labels": list(MEMBRANE_TYPES),
        "proteins": records,
        "driver_runs": driver.runs,
    }
    (output_dir / PREDICTIONS_JSON).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
