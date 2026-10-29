"""Tiberius: the installation, the pre-flight, the local-weights arguments and the runner of Step 0's second predictor (T548, T550).

Tiberius (Gabriel et al., "Tiberius: end-to-end deep learning with an HMM for gene prediction", *Bioinformatics* 2024,
doi:10.1093/bioinformatics/btae685; the clade models: Gabriel et al., bioRxiv 2026, doi:10.64898/2026.04.24.720536;
https://github.com/Gaius-Augustus/Tiberius, tag ``v2.0.9``, MIT) predicts genes with a convolutional-LSTM network whose output is
decoded by a gene-structure HMM. It is on neither PyPI nor a conda channel. FunSuite runs it only as its own process in the helper
environment ``funsuite-tiberius`` (``workflow/envs/tiberius.yaml``; the tag's archive and two PyPI-only dependencies are installed
hash-checked by ``tiberius.post-deploy.sh``).

**The weights and why no run downloads.** The model ``fungi`` is the 29.8 MB archive ``fungi.tar.gz`` of the authors' server
(:data:`TIBERIUS_MODEL_ARCHIVE`, pinned by size and sha256). ``funsuite setup --tools tiberius`` (:func:`bootstrap_tiberius`)
downloads it into ``third_party/tiberius`` (``FUNSUITE_TIBERIUS_DIR``), checks it, unpacks it and pins each member
(:data:`TIBERIUS_MODEL_FILES`), with the model's configuration (``model_cfg/fungi.yaml`` of the tag) and the tag's ``LICENSE``.
Read at the tag (``tiberius/main.py``, ``run_tiberius``): with ``--model_cfg`` Tiberius calls ``resolve_weight_download``, which looks for
``<package>/../model_weights/<name>`` and, on a miss, **downloads** ``weights_url`` (into that directory when it is writable, else
the working directory); with ``--model <directory>`` ``config`` stays empty, that call is skipped, and the directory's
``model_config.json`` and ``weights.h5`` are loaded. Every run therefore names the local model with :func:`tiberius_model_arguments`
(``--model``, ``--seq_len`` of the model's ``default_seq_len``, ``--no_softmasking`` for a model that is not softmasked) and never
``--model_cfg``. The two are the same run: the configuration's ``softmasking`` and ``default_seq_len`` are what the arguments pass,
and ``load_model`` takes the architecture and ``softmasking`` from ``model_config.json`` in both.

**Licence.** The code is MIT (the ``LICENSE`` of the tag, kept in the asset root). The weight file's licence is **not stated** by
Tiberius: neither ``model_cfg/fungi.yaml``, the model README nor the repository's README says one. Nothing of Tiberius is shipped with
FunSuite; the weights are downloaded for the user from the authors' server. A question to the authors is drafted in
``docs/third_party_licenses.md`` (section 7.5) for the maintainer to send, and the file is flagged for decision 13's review.

**The runner** (T550, :func:`run_tiberius`) follows the shape T549 set for geneML (``runner.py``): one process in the helper environment under the
step's time limit, Tiberius' own files kept unchanged under ``raw/tiberius/``, a normalised GFF3, one candidate per transcript, a run record. What is
Tiberius' own:

* **The input is gzip.** ``tiberius.main.clamp_seq_len_to_genome`` (read at v2.0.9) lowers ``seq_len`` to the longest contig when every contig is
  shorter than it (``logging.warning("... clamping seq_len to N ... (issue #115)")``), which changes the chunks the network and the HMM see and so can change
  the output (benchmark v1: 1 of 38 transcripts differed for one Starship between a single and a batch run). 3,958 of the 4,673 Starships are shorter than
  the model's 100,080 bp. The function returns before clamping when the genome path ends in ``.gz`` or ``.bgz``, so the runner writes the guard's
  sequence as ``input/<record id>.fa.gz`` (no timestamp, no name in the gzip header: the same bytes every time) and Tiberius extracts it to a temporary file in
  the run's own ``raw/tiberius/tmp``, which is removed. The runner **fails the run** when Tiberius' log or console says it clamped (:func:`chunk_length_problems`)
  or when the chunk length its log reports is not the model's ``default_seq_len``: a result that depended on the input's length is never used.
* **The arguments are the local-weights form** of :func:`tiberius_model_arguments` (``--model <root>/fungi --seq_len 100080 --no_softmasking``), never ``--model_cfg``
  (which downloads when it finds no weights). The batch size is Tiberius' own default (16 on a host with no GPU, auto-computed from the GPU memory otherwise) and
  is recorded with the run.
* **Threads.** ``--cpus`` sets ``OMP_NUM_THREADS`` and the other pools of ``defaults.thread_environment`` and TensorFlow's own ``TF_NUM_INTRAOP_THREADS`` /
  ``TF_NUM_INTEROP_THREADS`` (Tiberius' ``--cpus`` does not exist; TensorFlow uses every core otherwise). The outputs are byte-identical for 1 and 4 threads.
* **A sequence Tiberius did not annotate is not an answer.** Its ``--min_genome_seqlen`` is 1000 bp: a shorter sequence is skipped with exit 0, no GFF3 and the
  log line ``annotated sequences: 0``; the run then fails saying so. A sequence it annotated and found no gene in gives a GFF3 with its header only: an answer with
  no candidate.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import GenePredictorRun, upstream_method
from ..reporting import TimeLimit
from ..tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from ..tool_envs import (
    distribution_version,
    env_python,
    module_status,
    unmet_requirements,
    unset_variable_note,
)
from .assets import CHUNK_BYTES, download_pinned, file_problem, say, sha256_of, size_ok, write_manifest
from .candidates import CandidateError, candidates_from_models, gene_line_count, normalise_gff3
from .input_guard import GuardResult
from .runner import (
    CONSOLE_FILE,
    PredictorError,
    PredictorResult,
    candidates_directory,
    clear_previous_run,
    failed_run,
    predictor_environment,
    raw_directory,
    read_fasta,
    run_predictor_process,
    write_guarded_sequence,
    write_outputs,
    write_run_record,
)

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API, PyPI and the downloaded files on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "tiberius"
TIBERIUS_TOOL = "Tiberius"
TIBERIUS_METHOD_TOOL = "tiberius"
TIBERIUS_VERSION = "2.0.9"
TIBERIUS_REPO_URL = "https://github.com/Gaius-Augustus/Tiberius"
TIBERIUS_TAG = "v2.0.9"
#: The commit the tag points at (``GET /repos/Gaius-Augustus/Tiberius/git/ref/tags/v2.0.9`` and the archive's own header).
TIBERIUS_COMMIT = "2562badaba40f1fbaf76cb3046d09e6cab24aef5"
TIBERIUS_LICENCE = "MIT (code); the weight file's licence is not stated upstream"
TIBERIUS_PAPER_DOI = "10.1093/bioinformatics/btae685"
TIBERIUS_ENV_VAR = "FUNSUITE_TIBERIUS_ENV"
TIBERIUS_DIR_VAR = asset_dir_variable(TOOL)
TIBERIUS_ENV_FILE = "workflow/envs/tiberius.yaml"
TIBERIUS_ENV_NAME = "funsuite-tiberius"
TIBERIUS_MANIFEST = "funsuite_tiberius_manifest.json"

#: The source archive of the tag that ``tiberius.post-deploy.sh`` installs: size and sha256 (the same on two downloads).
TIBERIUS_ARCHIVE_URL = f"{TIBERIUS_REPO_URL}/archive/refs/tags/{TIBERIUS_TAG}.tar.gz"
TIBERIUS_ARCHIVE: tuple[int, str] = (86_013_179, "7a53c0f991479e272b426488f1f3125fe902994d7f4975bc60df5901c73dfce1")

#: The model the card names (the only one wrapped): ``fungi``, trained by Katharina Hoff; ``model_cfg/fungi.yaml`` of the tag.
TIBERIUS_MODEL = "fungi"
TIBERIUS_MODEL_ARCHIVE_URL = "https://bioinf.uni-greifswald.de/bioinf/tiberius/models/fungi.tar.gz"
TIBERIUS_MODEL_ARCHIVE_NAME = "fungi.tar.gz"
#: The weights archive of the authors' server (``Last-Modified`` 2026-02-08): size and sha256 of the file served on 2026-10-29.
TIBERIUS_MODEL_ARCHIVE: tuple[int, str] = (29_803_826, "4a309a630574f395d82d747dcf64716704dab056db534e427ae0cec1b7410e20")
#: The members of that archive, installed under ``<root>/fungi/``: size and sha256 of each. ``weights.h5`` and ``model_config.json`` are
#: what Tiberius reads; ``model_layers.json`` is kept because the archive carries it.
TIBERIUS_MODEL_FILES: dict[str, tuple[int, str]] = {
    "fungi/weights.h5": (32_204_736, "b8be8c45236226aa46efd537fed9a0ef5b0b53066552b5d7ed11e48fc1d58e88"),
    "fungi/model_config.json": (346, "e6c708f1702b065d7c6c3bc72e48e9c0dbbe9a31b6f343011bb23f87c0486663"),
    "fungi/model_layers.json": (7_888, "ddfff6ab96e1f719b56076bfa6151cd85712bfb82d592e828c5a66d934e23bf6"),
}
TIBERIUS_WEIGHTS_FILE = "fungi/weights.h5"
#: Two files of the tag, kept in the asset root and fetched from the tag's commit: the model's configuration (``default_seq_len``,
#: ``softmasking``, the authors' benchmark) and the licence. Size and sha256 of each.
TIBERIUS_RAW_URL = "https://raw.githubusercontent.com/Gaius-Augustus/Tiberius/{commit}/{path}"
TIBERIUS_TAG_FILES: dict[str, tuple[int, str]] = {
    "model_cfg/fungi.yaml": (47_952, "62969f8e3c2959b524bca30417766aa4be9331c31f58b87734e78a970a4e7f0a"),
    "LICENSE": (1_069, "e92274969030297b3d4935d97fa6fde967a768152366d1e2a266ecd85c66386a"),
}
TIBERIUS_CONFIG_FILE = "model_cfg/fungi.yaml"
TIBERIUS_PINS_MODULE = "src/funsuite_bgc_np/gene_prediction/tiberius.py"

#: The packages the helper environment must provide (``{distribution: module}``) and the versions it pins
#: (``workflow/envs/tiberius.yaml`` and ``tiberius.post-deploy.sh``; a test keeps them equal).
TIBERIUS_PACKAGES: dict[str, str] = {
    "tiberius": "tiberius",
    "tensorflow": "tensorflow",
    "keras": "keras",
    "numpy": "numpy",
    "bricks2marble": "bricks2marble",
    "hidten": "hidten",
    "pandas": "pandas",
    "biopython": "Bio",
    "requests": "requests",
    "pyyaml": "yaml",
    "pydantic": "pydantic",
    "rich": "rich",
    "packaging": "packaging",
}
TIBERIUS_PINNED_VERSIONS: dict[str, str] = {
    "tiberius": TIBERIUS_VERSION,
    "tensorflow": "2.19.1",
    "keras": "3.15.1",
    "numpy": "2.5.4",
    "bricks2marble": "0.1.3",
    "hidten": "1.0.0",
    "pandas": "3.1.0",
    "biopython": "1.88",
    "requests": "2.34.2",
    "pyyaml": "6.0.3",
    "pydantic": "2.14.1",
    "rich": "15.0.0",
    "packaging": "26.3",
}

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {TIBERIUS_ENV_FILE} (conda env '{TIBERIUS_ENV_NAME}') and stores "
    f"{TIBERIUS_ENV_VAR} in the funsuite environments; otherwise point {TIBERIUS_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation."


def tiberius_method() -> str:
    """``upstream:tiberius@2.0.9``: the provenance label of every value Tiberius gave."""
    return upstream_method(TIBERIUS_METHOD_TOOL, TIBERIUS_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def tiberius_root() -> Path:
    """The asset root: ``FUNSUITE_TIBERIUS_DIR`` or ``third_party/tiberius`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def tiberius_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_TIBERIUS_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    return env_python(TIBERIUS_ENV_VAR)


def model_dir(root: Path | None = None) -> Path:
    """The directory ``--model`` names: ``<root>/fungi`` (``model_config.json`` and ``weights.h5``)."""
    return (root or tiberius_root()) / TIBERIUS_MODEL


def weights_path(root: Path | None = None) -> Path:
    """``<root>/fungi/weights.h5``."""
    return (root or tiberius_root()) / TIBERIUS_WEIGHTS_FILE


def config_path(root: Path | None = None) -> Path:
    """The tag's ``model_cfg/fungi.yaml`` kept in the asset root."""
    return (root or tiberius_root()) / TIBERIUS_CONFIG_FILE


# ---------------------------------------------------------------------------------------------
# The local-weights form of a run (no download at run time)
# ---------------------------------------------------------------------------------------------


def read_model_config(root: Path | None = None) -> dict[str, Any]:
    """The facts a run needs from the model's configuration: ``default_seq_len``, ``softmasking``, ``clamsa`` and ``weights_url``.

    Read from the pinned ``model_cfg/fungi.yaml`` (the file is size- and sha256-checked at setup; a run's pre-flight sizes it).
    A missing file or a missing key is a ``RuntimeError`` naming ``funsuite setup --tools tiberius``: nothing is guessed.
    """
    import yaml

    path = config_path(root)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RuntimeError(f"Cannot read the Tiberius model configuration {path}: {exc}. {SETUP_HINT}{asset_root_hint(TOOL)}") from exc
    config: dict[str, Any] = {}
    for key in ("default_seq_len", "softmasking", "clamsa", "weights_url"):
        if not isinstance(raw, dict) or key not in raw:
            raise RuntimeError(f"The Tiberius model configuration {path} has no '{key}'. {SETUP_HINT}{asset_root_hint(TOOL)}")
        config[key] = raw[key]
    return config


def tiberius_model_arguments(root: Path | None = None) -> list[str]:
    """The arguments that point a Tiberius run at the local weights: ``--model <root>/fungi --seq_len <default_seq_len> [--no_softmasking]``.

    This is the only form a run uses. It never contains ``--model_cfg``: with ``--model_cfg`` Tiberius resolves its weights through
    ``resolve_weight_download``, which downloads on a miss (see the module docstring). The sequence length is the model's own
    ``default_seq_len`` and ``--no_softmasking`` is passed because ``fungi`` is not softmasked (``softmasking: false``), the two
    values ``--model_cfg`` would have taken from the configuration. Raises ``RuntimeError`` when the weights or the configuration are
    not installed: nothing is downloaded in their place.
    """
    root = root or tiberius_root()
    problems = tiberius_asset_problems(root)
    if problems:
        raise RuntimeError("Tiberius is not installed:\n  - " + "\n  - ".join(problems))
    config = read_model_config(root)
    arguments = ["--model", str(model_dir(root)), "--seq_len", str(int(config["default_seq_len"]))]
    if not config["softmasking"]:
        arguments.append("--no_softmasking")
    return arguments


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

TIBERIUS_ASSET_KEYS: tuple[str, ...] = ("weights", "model_files", "config")


def tiberius_asset_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed model (empty: usable). ``deep`` also compares every sha256.

    A run's pre-flight sizes each file; ``funsuite setup`` and ``--check-only`` compare the sha256 too (card T548). Nothing is
    downloaded or repaired.
    """
    return [message for messages in tiberius_asset_problems_by_key(root, deep=deep).values() for message in messages]


def tiberius_asset_problems_by_key(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`TIBERIUS_ASSET_KEYS`); every list empty when the assets are ready.

    ``weights``: ``fungi/weights.h5``. ``model_files``: the other members of the weights archive. ``config``: the tag's
    ``model_cfg/fungi.yaml`` and ``LICENSE``.
    """
    root = root or tiberius_root()
    fix = f"{SETUP_HINT}{asset_root_hint(TOOL)}"
    out: dict[str, list[str]] = {key: [] for key in TIBERIUS_ASSET_KEYS}

    def check(key: str, relative: str, pin: tuple[int, str], what: str) -> None:
        problem = file_problem(root / relative, pin[0], pin[1], deep=deep, what=what, fix=fix)
        if problem:
            out[key].append(problem)

    check("weights", TIBERIUS_WEIGHTS_FILE, TIBERIUS_MODEL_FILES[TIBERIUS_WEIGHTS_FILE], "The Tiberius weights file")
    for name, pin in TIBERIUS_MODEL_FILES.items():
        if name != TIBERIUS_WEIGHTS_FILE:
            check("model_files", name, pin, "A Tiberius model file")
    for name, pin in TIBERIUS_TAG_FILES.items():
        check("config", name, pin, "A Tiberius file of the tag")
    return out


def tiberius_deep_problems() -> list[str]:
    """The sha256 check ``funsuite setup`` and ``--check-only`` add to the sizes a run checks."""
    return tiberius_asset_problems(deep=True)


def check_tiberius_health() -> dict[str, Any]:
    """Health record of the ``tiberius`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the weights, the other model files and the tag's two files (size; the sha256 is ``funsuite setup``'s and
    ``--check-only``'s, :func:`tiberius_deep_problems`); ``binaries`` the helper environment's interpreter; ``packages`` what that
    interpreter can import, each at its pinned version (:data:`TIBERIUS_PINNED_VERSIONS`, which includes Tiberius' own version
    string, ``importlib.metadata.version("tiberius")``). Nothing is downloaded or installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    by_key = tiberius_asset_problems_by_key(tiberius_root())
    for key in TIBERIUS_ASSET_KEYS:
        status["assets"][key] = not by_key[key]
        if by_key[key]:
            status["ready"] = False
            status["errors"].extend(by_key[key])

    python = tiberius_env_python()
    status["binaries"]["tiberius_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in TIBERIUS_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"Tiberius helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(TIBERIUS_ENV_VAR)}"
        )
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in TIBERIUS_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the Tiberius helper environment {python}: {', '.join(missing)}. They are installed when "
            f"{TIBERIUS_ENV_FILE} is created and tiberius.post-deploy.sh has run; nothing is installed at run time."
        )
        return status
    for dist, wanted in TIBERIUS_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the Tiberius helper environment {python}, but {wanted} is pinned. "
                f"Recreate the environment from {TIBERIUS_ENV_FILE}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "tiberius")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of tiberius are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {TIBERIUS_ENV_FILE}."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-tiberius)
# ---------------------------------------------------------------------------------------------


def _extract_model(archive: Path, root: Path, reporter: Any = None) -> None:
    """Install the pinned members of the weights archive under ``<root>/fungi/``. The archive's own paths are never used to write:
    each member is looked up by its fixed name and written to a fixed target, after its size and sha256 are checked."""
    with tarfile.open(archive, "r:gz") as tar:
        for name, (size, digest) in TIBERIUS_MODEL_FILES.items():
            try:
                member = tar.getmember(name)
            except KeyError as exc:
                raise RuntimeError(f"The Tiberius weights archive has no {name}; nothing was installed.") from exc
            handle = tar.extractfile(member) if member.isfile() else None
            if handle is None:
                raise RuntimeError(f"{name} of the Tiberius weights archive is not a regular file; nothing was installed.")
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".part")
            hasher = hashlib.sha256()
            written = 0
            with part.open("wb") as out:
                while chunk := handle.read(CHUNK_BYTES):
                    out.write(chunk)
                    hasher.update(chunk)
                    written += len(chunk)
            if written != size or hasher.hexdigest() != digest:
                part.unlink()
                raise RuntimeError(
                    f"{name} of the Tiberius weights archive is not the pinned file ({written} bytes, sha256 {hasher.hexdigest()}); "
                    f"nothing was installed. Review the pins in {TIBERIUS_PINS_MODULE}."
                )
            part.replace(target)
    say(f"Installed {len(TIBERIUS_MODEL_FILES)} model files in {model_dir(root)}", reporter)


def _write_manifest(root: Path) -> None:
    write_manifest(
        root,
        TIBERIUS_MANIFEST,
        {
            "tool": TIBERIUS_TOOL,
            "version": TIBERIUS_VERSION,
            "tag": TIBERIUS_TAG,
            "commit": TIBERIUS_COMMIT,
            "repository": TIBERIUS_REPO_URL,
            "licence": TIBERIUS_LICENCE,
            "model": TIBERIUS_MODEL,
            "paper": f"doi:{TIBERIUS_PAPER_DOI}",
            "code_archive": {"url": TIBERIUS_ARCHIVE_URL, "bytes": TIBERIUS_ARCHIVE[0], "sha256": TIBERIUS_ARCHIVE[1]},
            "model_archive": {
                "url": TIBERIUS_MODEL_ARCHIVE_URL,
                "bytes": TIBERIUS_MODEL_ARCHIVE[0],
                "sha256": TIBERIUS_MODEL_ARCHIVE[1],
            },
            "model_files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in TIBERIUS_MODEL_FILES.items()},
            "tag_files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in TIBERIUS_TAG_FILES.items()},
        },
    )


def bootstrap_tiberius(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download the weights of Tiberius' ``fungi`` model and two files of the tag (installation only).

    Idempotent: a file present with its pinned size and sha256 is left alone; a missing, truncated or different one is downloaded
    again (the weights archive from the authors' server, the two tag files from the raw URL of the pinned commit) and verified before
    it replaces anything. The archive is also checked as a whole (size, sha256) before its members are unpacked. The Python packages
    are **not** installed here: they come from ``workflow/envs/tiberius.yaml`` and ``tiberius.post-deploy.sh`` when the helper
    environment is created. Raises ``RuntimeError`` when the result does not pass :func:`tiberius_asset_problems` (``deep``).
    """
    root = target_dir or tiberius_root()
    root.mkdir(parents=True, exist_ok=True)
    say(f"Bootstrapping Tiberius {TIBERIUS_VERSION} (tag {TIBERIUS_TAG}, commit {TIBERIUS_COMMIT[:10]}), model {TIBERIUS_MODEL}...", reporter)
    say(
        "NOTICE: Tiberius' code is MIT; its weight file's licence is not stated by the authors (docs/third_party_licenses.md, "
        "section 7.5; flagged for decision 13's review). The weights are downloaded for you, never redistributed by FunSuite.",
        reporter,
    )
    by_key = tiberius_asset_problems_by_key(root, deep=True)
    if by_key["weights"] or by_key["model_files"]:
        with tempfile.TemporaryDirectory(prefix="funsuite_tiberius_", dir=root) as tmp:
            archive = Path(tmp) / TIBERIUS_MODEL_ARCHIVE_NAME
            download_pinned(
                TIBERIUS_MODEL_ARCHIVE_URL, archive, *TIBERIUS_MODEL_ARCHIVE, tool=TOOL, pins_file=TIBERIUS_PINS_MODULE, reporter=reporter
            )
            _extract_model(archive, root, reporter)
    else:
        say(f"The model files are already present and intact in {model_dir(root)}", reporter)
    for name, (size, digest) in TIBERIUS_TAG_FILES.items():
        path = root / name
        if size_ok(path, size) and sha256_of(path) == digest:
            say(f"{name} is already present and intact in {root}", reporter)
            continue
        download_pinned(
            TIBERIUS_RAW_URL.format(commit=TIBERIUS_COMMIT, path=name),
            path,
            size,
            digest,
            tool=TOOL,
            pins_file=TIBERIUS_PINS_MODULE,
            reporter=reporter,
        )
    remaining = tiberius_asset_problems(root, deep=True)
    if remaining:
        raise RuntimeError("Tiberius bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    say(
        f"Tiberius assets ready: {TIBERIUS_WEIGHTS_FILE} ({TIBERIUS_MODEL_FILES[TIBERIUS_WEIGHTS_FILE][0]} bytes) and "
        f"{len(TIBERIUS_TAG_FILES)} files of the tag in {root}. Python packages: {HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# The runner (T550)
# ---------------------------------------------------------------------------------------------

#: The names of the files of a run, under ``raw/tiberius/`` (Tiberius writes its log beside its first output file, named after it).
RAW_GFF3 = "tiberius.gff3"
RAW_GTF = "tiberius.gtf"
RAW_PROTEINS = "tiberius.faa"
RAW_CODING = "tiberius.cds.fna"
RAW_LOG = "tiberius.log"
#: The directory Tiberius extracts a gzip genome into (``TMPDIR`` of the process), under ``raw/tiberius/``; it is removed after the run.
RAW_TMP = "tmp"

#: What Tiberius says when it clamps ``seq_len`` to the longest contig (``tiberius/main.py``, ``clamp_seq_len_to_genome``, v2.0.9; its console) and the line
#: it adds to its log then. Either is a failure of the run.
CLAMP_MESSAGE = "clamping seq_len"
CLAMPED_LOG_LINE = "chunk length (clamped to longest contig)"
#: Tiberius' minimum sequence size (``--min_genome_seqlen``, default 1000): a shorter sequence is not annotated.
MIN_SEQUENCE_BP = 1000


def tiberius_label() -> str:
    return TIBERIUS_TOOL


def _transcript_key(word: str) -> str:
    """Tiberius names a protein ``g1|g1_t1|contig:4856-6096(+)``: the transcript is the second field."""
    parts = word.split("|")
    return parts[1] if len(parts) > 1 else word


_CONFIG_LINE = re.compile(r"^> ([A-Za-z ][A-Za-z ()-]*?): (.*)$")
_FINISHED = re.compile(r"^\|\s+Finished\s+\|\s*$", re.MULTILINE)
_GROUP_CHUNK = re.compile(r"^==+Group \d+==+$")
_COUNT = re.compile(r"^([0-9,]+)(?: \(([0-9,]+) nt\))?$")


@dataclass(frozen=True)
class TiberiusLog:
    """What Tiberius' own log says about a run (``<first output>.log``): the settings it used and the counts it reports.

    ``maximal_chunk_length`` (``> maximal chunk length``, what ``annotate_genome`` takes as ``T_max``) and ``chunk_length`` (``> chunk length`` in the
    settings) are the length of the sub-sequences the network reads; both are the model's ``default_seq_len`` unless Tiberius clamped them
    (``clamped_chunk_length`` is then the length it clamped to). ``group_chunk_lengths`` are the lengths ``annotate_genome`` chose for each group of sequences
    (at most the maximal one, shorter for a short sequence: its own padding rule, not the clamp). ``genes_predicted`` and ``genes_after_postprocessing`` are its
    totals, ``annotated_sequences`` and ``annotated_nt`` what it read (``0`` for a sequence under its minimum size).
    """

    maximal_chunk_length: int | None
    chunk_length: int | None
    clamped_chunk_length: int | None
    batch_size: int | None
    minimum_sequence_length: int | None
    softmasking: str | None
    hmm_parallel_factor: int | None
    group_chunk_lengths: tuple[int, ...]
    genes_predicted: int | None
    genes_after_postprocessing: int | None
    annotated_sequences: int | None
    annotated_nt: int | None
    model_path: str | None = None
    peak_memory_gib: float | None = None
    settings: dict[str, str] = field(default_factory=dict)


def _int(value: str | None) -> int | None:
    try:
        return None if value is None else int(value.replace(",", ""))
    except ValueError:
        return None


def parse_tiberius_log(text: str) -> TiberiusLog:
    """Read Tiberius' log. A log that is not a finished run (no ``Finished`` banner, no ``genes after postprocessing`` or ``annotated sequences`` line) is a
    :class:`PredictorError`: the output of a run FunSuite cannot account for is not used."""
    settings: dict[str, str] = {}
    group_chunks: list[int] = []
    in_group = False
    for line in text.splitlines():
        stripped = line.rstrip()
        if _GROUP_CHUNK.match(stripped):
            in_group = True
            continue
        found = _CONFIG_LINE.match(stripped)
        if not found:
            continue
        key, value = found.group(1).strip(), found.group(2).strip()
        if key == "chunk length" and in_group:
            number = _int(value)
            if number is not None:
                group_chunks.append(number)
            in_group = False
        elif key not in settings:  # the first statement of a setting is the one the run was configured with
            settings[key] = value
    if "genes after postprocessing" not in settings or "annotated sequences" not in settings or not _FINISHED.search(text):
        raise PredictorError("Tiberius' log is not that of a finished run (no 'Finished' banner with its counts): its output cannot be accounted for")
    counted = _COUNT.match(settings["annotated sequences"])
    memory = re.match(r"^([0-9.]+) GiB$", settings.get("peak memory", ""))
    return TiberiusLog(
        maximal_chunk_length=_int(settings.get("maximal chunk length")),
        chunk_length=_int(settings.get("chunk length")),
        clamped_chunk_length=_int(settings.get(CLAMPED_LOG_LINE)),
        batch_size=_int(settings.get("batch size")),
        minimum_sequence_length=_int(settings.get("minimum sequence length")),
        softmasking=settings.get("Softmasking"),
        hmm_parallel_factor=_int(settings.get("HMM parallel factor")),
        group_chunk_lengths=tuple(group_chunks),
        genes_predicted=_int(settings.get("genes predicted by Tiberius")),
        genes_after_postprocessing=_int(settings.get("genes after postprocessing")),
        annotated_sequences=_int(counted.group(1)) if counted else None,
        annotated_nt=_int(counted.group(2)) if counted and counted.group(2) else None,
        model_path=settings.get("Model path"),
        peak_memory_gib=float(memory.group(1)) if memory else None,
        settings=settings,
    )


def chunk_length_problems(log: TiberiusLog, console: str, expected: int) -> list[str]:
    """Why the run's chunk length is not the model's ``expected`` ``default_seq_len`` (empty: it is).

    Three signs, any of which fails the run: Tiberius' console says it is clamping ``seq_len`` (the message of ``clamp_seq_len_to_genome``), its log has the line
    ``chunk length (clamped to longest contig)``, or the chunk length its log reports differs from ``expected``. A gzip genome is never clamped (the function returns early
    for ``.gz`` and ``.bgz``); one of these signs on a gzip input means the pinned Tiberius changed.
    """
    problems: list[str] = []
    if CLAMP_MESSAGE in console:
        line = next((ln for ln in console.splitlines() if CLAMP_MESSAGE in ln), CLAMP_MESSAGE)
        problems.append(
            f"Tiberius clamped its chunk length to the input's length ({line.strip()}). The result depends on the input's length, so it is not used: "
            f"the runner gives Tiberius a gzip genome, which it never clamps, and this one was clamped anyway"
        )
    if log.clamped_chunk_length is not None:
        problems.append(f"Tiberius' log says its chunk length was clamped to {log.clamped_chunk_length} ('{CLAMPED_LOG_LINE}')")
    for name, value in (("maximal chunk length", log.maximal_chunk_length), ("chunk length", log.chunk_length)):
        if value != expected:
            problems.append(f"Tiberius' log reports a {name} of {value}, not the model's default_seq_len {expected}")
    return problems


def tiberius_python_command(python: Path, genome: Path, raw: Path, model_arguments: list[str]) -> list[str]:
    """``python -I -m tiberius.main --genome <sample>.fa.gz --model <root>/fungi --seq_len 100080 --no_softmasking --out <raw>/tiberius.gff3 <raw>/tiberius.gtf
    --protseq <raw>/tiberius.faa --codingseq <raw>/tiberius.cds.fna``: the entry point of v2.0.9 with the local-weights arguments (flags read from
    ``python -m tiberius.main --help`` and ``tiberius/main.py`` at the tag), and no other option. ``-I`` (isolated mode) keeps every ``PYTHON*``
    variable and the working directory off the interpreter's path."""
    return [
        str(python),
        "-I",
        "-m",
        "tiberius.main",
        "--genome",
        str(genome),
        *model_arguments,
        "--out",
        str(raw / RAW_GFF3),
        str(raw / RAW_GTF),
        "--protseq",
        str(raw / RAW_PROTEINS),
        "--codingseq",
        str(raw / RAW_CODING),
    ]


def run_tiberius(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> PredictorResult:
    """Run Tiberius on the guard's sequence (as ``input/<record id>.fa.gz``) and leave the layout of :mod:`.runner` in ``output_dir``.

    ``cpus`` sets the thread pools of the process (and TensorFlow's), ``limit`` bounds it, ``required`` marks the run as one the strategy cannot do without. The
    result is ``answered`` with the candidates (every transcript Tiberius wrote; none is an answer when it annotated the sequence and found no gene) or ``failed`` with
    the reason: the time limit, a non-zero exit, a clamped chunk length, a sequence it skipped, a log or a GFF3 FunSuite cannot account for. Nothing is downloaded: a
    missing environment or weight file is a failed run naming ``funsuite setup --tools tiberius``.
    """
    label, method = TIBERIUS_TOOL, tiberius_method()
    raw = raw_directory(output_dir, TOOL)
    python = tiberius_env_python()
    argv: list[str] = []
    parameters: dict[str, Any] = {}
    identity: dict[str, Any] = {"model_name": TIBERIUS_MODEL}
    elapsed: float | None = None
    try:
        if python is None or not python.is_file():
            raise PredictorError(
                f"The Tiberius helper environment is not usable ({python if python else TIBERIUS_ENV_VAR} is missing): {HELPER_ENV_HINT}."
                f"{unset_variable_note(TIBERIUS_ENV_VAR)}"
            )
        try:
            model_arguments = tiberius_model_arguments()
            config = read_model_config()
        except RuntimeError as exc:
            raise PredictorError(str(exc)) from exc
        expected = int(config["default_seq_len"])
        weights = weights_path()
        weights_sha = sha256_of(weights)
        identity["model_sha256"] = weights_sha
        if weights_sha != TIBERIUS_MODEL_FILES[TIBERIUS_WEIGHTS_FILE][1]:
            raise PredictorError(
                f"The Tiberius weights {weights} have sha256 {weights_sha[:12]}..., not the pinned {TIBERIUS_MODEL_FILES[TIBERIUS_WEIGHTS_FILE][1][:12]}...: "
                f"{SETUP_HINT}{asset_root_hint(TOOL)}"
            )
        found_version = distribution_version(python, "tiberius")
        identity["version"] = found_version
        if found_version != TIBERIUS_VERSION:
            raise PredictorError(f"Tiberius {found_version or '(not installed)'} is in the helper environment, but {TIBERIUS_VERSION} is pinned: {HELPER_ENV_HINT}.")

        clear_previous_run(output_dir, TOOL)
        genome = write_guarded_sequence(guard, output_dir, compressed=True)  # gzip: Tiberius never clamps seq_len for it
        raw.mkdir(parents=True, exist_ok=True)
        tmp = raw / RAW_TMP
        tmp.mkdir()
        argv = tiberius_python_command(python, genome, raw, model_arguments)
        try:
            elapsed = run_predictor_process(
                argv,
                limit=limit,
                env=predictor_environment(
                    python.parent,
                    cpus,
                    {"TMPDIR": str(tmp), "TF_NUM_INTRAOP_THREADS": str(cpus), "TF_NUM_INTEROP_THREADS": str(cpus)},
                ),
                cwd=raw,
                console=raw / CONSOLE_FILE,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)  # Tiberius' extracted copy of the genome and whatever its libraries cached there

        # Tiberius writes its log beside its first output file, named after it: raw/tiberius.log
        if not (raw / RAW_LOG).is_file():
            raise PredictorError(f"Tiberius wrote no log ({raw / RAW_LOG}): its output cannot be accounted for")
        log = parse_tiberius_log((raw / RAW_LOG).read_text(encoding="utf-8", errors="replace"))
        console = (raw / CONSOLE_FILE).read_text(encoding="utf-8", errors="replace")
        problems = chunk_length_problems(log, console, expected)
        clamped = CLAMP_MESSAGE in console or log.clamped_chunk_length is not None
        parameters = {
            "chunk_length": log.chunk_length,
            "maximal_chunk_length": log.maximal_chunk_length,
            "default_seq_len": expected,
            "clamped": clamped,
            "group_chunk_lengths": list(log.group_chunk_lengths),
            "batch_size": log.batch_size,
            "minimum_sequence_length": log.minimum_sequence_length,
            "softmasking": log.softmasking,
            "hmm_parallel_factor": log.hmm_parallel_factor,
            "input_format": "fasta.gz",
            "input_length_bp": guard.length,
            "input_sha256": sha256_of(genome),
            "annotated_sequences": log.annotated_sequences,
            "genes_predicted": log.genes_predicted,
            "genes_after_postprocessing": log.genes_after_postprocessing,
            "peak_memory_gib": log.peak_memory_gib,
        }
        if problems:
            raise PredictorError("; ".join(problems))
        if log.annotated_sequences != 1 or (log.annotated_nt is not None and log.annotated_nt != guard.length):
            raise PredictorError(
                f"Tiberius annotated {log.annotated_sequences} sequence(s) ({log.annotated_nt} nt) of the one input sequence of {guard.length:,} bp: it skips a "
                f"sequence under its minimum size of {log.minimum_sequence_length or MIN_SEQUENCE_BP:,} bp ('--min_genome_seqlen'), so this input was not predicted on"
            )

        if not (raw / RAW_GFF3).is_file():
            raise PredictorError(f"Tiberius wrote no GFF3 ({raw / RAW_GFF3}) although its log says it annotated the sequence")
        normalised = candidates_directory(output_dir) / f"{TOOL}.gff3"
        result_gff = normalise_gff3(raw / RAW_GFF3, normalised, tool=TIBERIUS_TOOL)
        models = read_gff3_gene_models(normalised)
        proteins = read_fasta(raw / RAW_PROTEINS, key=_transcript_key) if (raw / RAW_PROTEINS).is_file() else {}
        candidates = candidates_from_models(
            models,
            tool=TOOL,
            method=method,
            seqid=guard.record_id or "",
            length=guard.length or 0,
            source=normalised,
            scores=result_gff.scores,
            proteins=proteins,
        )
        genes = gene_line_count(models)
        if (log.genes_after_postprocessing, log.genes_after_postprocessing) != (genes, len(candidates)):
            raise PredictorError(
                f"Tiberius' log reports {log.genes_after_postprocessing} genes after postprocessing, but its GFF3 holds {genes} genes with {len(candidates)} transcripts: "
                f"the output cannot be accounted for"
            )
        parameters.update(
            {
                "transcripts": len(candidates),
                "genes": genes,
                "normalisation": {
                    "method": "funsuite-heuristic:gene-prediction-gff3-normalise",
                    "renamed_attributes": result_gff.renamed_attributes,
                    "cds_lines_given_a_transcript_id": result_gff.shared_cds_ids,
                },
            }
        )
        run = GenePredictorRun(
            tool=TOOL,
            label=label,
            role="predictor",
            state="answered",
            required=required,
            method=method,
            version=found_version,
            commit=TIBERIUS_COMMIT,
            model_name=TIBERIUS_MODEL,
            model_sha256=weights_sha,
            argv=argv,
            parameters=parameters,
            genes_called=genes,
            wall_time_s=round(elapsed, 3),
            raw_dir=f"raw/{TOOL}",
            note=f"{genes} gene model(s) proposed; chunk length {log.chunk_length}, batch size {log.batch_size}, not clamped",
        )
        files = {
            "sequence": genome,
            "raw_gff3": raw / RAW_GFF3,
            "raw_gtf": raw / RAW_GTF,
            "raw_proteins": raw / RAW_PROTEINS,
            "raw_coding": raw / RAW_CODING,
            "raw_log": raw / RAW_LOG,
            "console": raw / CONSOLE_FILE,
            "normalised_gff3": normalised,
        }
        files = {role: path for role, path in files.items() if path.is_file()}
        files.update(write_outputs(output_dir, run, candidates))
        return PredictorResult(run=run, candidates=tuple(candidates), transcripts=len(candidates), genes=genes, files=files)
    except (PredictorError, CandidateError) as exc:
        run = failed_run(
            tool=TOOL,
            label=label,
            required=required,
            reason=str(exc),
            version=identity.get("version"),
            commit=TIBERIUS_COMMIT,
            method=method,
            model_name=identity["model_name"],
            model_sha256=identity.get("model_sha256"),
            argv=argv,
            parameters=parameters,
            wall_time_s=elapsed,
            raw_dir=f"raw/{TOOL}" if raw.exists() else None,
        )
        write_run_record(run, output_dir, candidates=0)
        return PredictorResult(run=run)
