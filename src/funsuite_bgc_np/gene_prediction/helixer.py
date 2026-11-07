"""Helixer + HelixerPost: the installation, the pre-flight, the local-model arguments and the runner of Gene Prediction's fourth predictor (T556).

Helixer (Holst et al., "Helixer: ab initio prediction of primary eukaryotic gene models combining deep learning and a hidden Markov model", *Nature Methods* 2025,
doi:10.1038/s41592-025-02939-1; https://github.com/weberlab-hhu/Helixer, tag ``v0.3.7``, GPL-3.0) predicts, base by base, a CNN-BiLSTM network's class probabilities, which
HelixerPost (https://github.com/usadellab/HelixerPost, tag ``v0.3.0``, GPL-3.0, a Rust program) turns into gene models with a hidden Markov model. FunSuite runs
them **only as their own processes** in the helper environment ``funsuite-helixer`` (``workflow/envs/helixer.yaml``; ``helixer.post-deploy.sh`` installs
Helixer, GeenuFF, dustdas, tensorflow-addons, keras-layer-normalization and SQLAlchemy hash-checked and builds HelixerPost against the environment's
HDF5 1.12.1) and never import them: both are GPL-3.0 and the package is AGPL-3.0-or-later (``NOTICE``).

**The model and why no run downloads.** The model ``fungi_v0.3_a_0100`` is one file of the authors' Zenodo record 10836346 (CC-BY-4.0; 25,089,032 bytes, sha256
:data:`HELIXER_MODEL_FILE`, md5 ``c62d9615...`` as Zenodo states it). ``funsuite setup --tools helixer`` (:func:`bootstrap_helixer`) downloads it into
``third_party/helixer`` (``FUNSUITE_HELIXER_DIR``) and checks it. Read at the tag (``Helixer.py``, ``helixer/core/data.py``): with ``--lineage`` Helixer
**fetches the model list from GitHub and downloads models** into ``~/.local/share/Helixer``; with ``--model-filepath`` it does neither (and then needs
``--subsequence-length``). Every run therefore names the local file with :func:`helixer_model_arguments` and never ``--lineage``.

**The runner** (T556, :func:`run_helixer`) follows the shape T549 set for geneML (``runner.py``): one process in the helper environment under the step's time
limit, Helixer's own files kept unchanged under ``raw/helixer/``, a normalised GFF3, one candidate per transcript, a run record. What is Helixer's own:

* **The command** is ``python -I <env>/bin/Helixer.py --model-filepath <root>/fungi/fungi_v0.3_a_0100.h5 --subsequence-length 21384 --batch-size 32 --window-size 100
  --edge-threshold 0.1 --peak-threshold 0.8 --min-coding-length 60 --no-multiprocess --species <name> --fasta-path input/<id>.fa --gff-output-path
  raw/helixer/helixer.gff3 --temporary-dir raw/helixer/tmp`` (flags read from ``Helixer.py --help`` and ``Helixer.py`` at the tag; the numbers are
  ``TOOL_DEFAULTS["gene_prediction"]["helixer"]``, Helixer's own defaults stated so that a run records them). ``Helixer.py`` calls ``helixer_post_bin``, ``md5sum``
  and ``git`` by name: the environment's ``bin/`` leads ``PATH`` and holds all three (``md5sum`` is a Linux tool that macOS lacks, and Helixer raises
  ``FileNotFoundError`` without it: the environment carries coreutils). ``--no-multiprocess`` keeps the numerification (which uses a process pool only for a sequence of
  1 Mb or more) from depending on the host's core count.
* **``Helixer.py`` exits 0 when HelixerPost fails.** It prints "An error occurred during post processing. Exiting." and returns 0, so the run is accepted only when
  its console holds the line ``Helixer successfully finished the annotation`` and the GFF3 exists; otherwise it fails with the last lines of the console.
* **``--species`` is a label.** It names the temporary files, the ``##species`` header line and the prefix of the gene ids (``<species>_<sequence>_000001``); the
  integration test shows the gene and CDS coordinates do not depend on it. The run passes the input's organism (letters, digits, ``.``, ``_`` and ``-`` only) or ``unknown``.
* **The sequence is predicted as chunks of 21,384 bp** (the model's ``--subsequence-length`` for fungi, a multiple of its timestep width, 9) with an overlap of half a chunk
  whose core is three quarters of it: a sequence's genes depend on its own length only through where the chunks fall, and Gene Prediction gives one sequence per file.
* **Threads.** ``--cpus`` sets ``OMP_NUM_THREADS`` and the other pools of ``defaults.thread_environment`` and TensorFlow's own ``TF_NUM_INTRAOP_THREADS`` /
  ``TF_NUM_INTEROP_THREADS`` (Helixer has no thread option). No GPU is used (Gene Prediction is CPU only, decision T543 D4).
* **Candidates.** One transcript per gene, no score, no protein file (the gate derives its own translation). Helixer predicts UTRs and may start or end a gene at the
  sequence's edge or without a start or stop codon: whether a model is intact is the gate's question.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import GenePredictorRun, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from ..tool_envs import (
    distribution_version,
    env_python,
    module_status,
    unmet_requirements,
    unset_variable_note,
)
from .assets import download_pinned, file_problem, say, sha256_of, write_manifest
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
    run_predictor_process,
    write_guarded_sequence,
    write_outputs,
    write_run_record,
)

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against the GitHub API, Zenodo, PyPI and the downloaded files on 2026-10-30)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "helixer"
HELIXER_TOOL = "Helixer"
HELIXER_METHOD_TOOL = "helixer"
HELIXER_VERSION = "0.3.7"
HELIXER_TAG = "v0.3.7"
HELIXER_REPO_URL = "https://github.com/weberlab-hhu/Helixer"
#: The commit the tag points at (``GET /repos/weberlab-hhu/Helixer/tags``).
HELIXER_COMMIT = "d17bb496b8842542590644b2437798711c0125d5"
HELIXER_POST_VERSION = "0.3.0"
HELIXER_POST_TAG = "v0.3.0"
HELIXER_POST_REPO_URL = "https://github.com/usadellab/HelixerPost"
HELIXER_POST_COMMIT = "77e77102d0ab8affa7046ffc3947e5a065d59fe0"
HELIXER_LICENCE = "GPL-3.0 (Helixer and HelixerPost, run only as their own processes); the model is CC-BY-4.0"
HELIXER_PAPER = "Holst et al., Nature Methods 2025, doi:10.1038/s41592-025-02939-1"
HELIXER_ENV_VAR = "FUNSUITE_HELIXER_ENV"
HELIXER_DIR_VAR = asset_dir_variable(TOOL)
HELIXER_ENV_FILE = "workflow/envs/helixer.yaml"
#: The spec ``funsuite setup`` creates the environment from on Linux (``CondaEnvSpec.linux_file``, T658): ``helixer.yaml`` with the older rust that can share an
#: environment with HDF5 1.12.1 on linux-64 (``workflow/envs/helixer_linux.yaml`` has the reason); ``helixer.post-deploy.sh`` serves both.
HELIXER_LINUX_ENV_FILE = "workflow/envs/helixer_linux.yaml"
HELIXER_ENV_NAME = "funsuite-helixer"
HELIXER_MANIFEST = "funsuite_helixer_manifest.json"

#: The model the card names (the only one wrapped): ``fungi_v0.3_a_0100``, Zenodo record 10836346 (``v0.3``, CC-BY-4.0, 2024-03-19): size and sha256
#: (the record states md5 c62d9615e722c2f927a0de3f4fcf5b70, which ``Helixer.py`` also writes in the GFF3 header).
HELIXER_MODEL = "fungi_v0.3_a_0100"
HELIXER_LINEAGE = "fungi"
HELIXER_MODEL_URL = "https://zenodo.org/records/10836346/files/fungi_v0.3_a_0100.h5?download=1"
HELIXER_MODEL_MD5 = "c62d9615e722c2f927a0de3f4fcf5b70"
HELIXER_MODEL_ZENODO = "10836346"
HELIXER_MODEL_FILE_NAME = f"{HELIXER_LINEAGE}/{HELIXER_MODEL}.h5"
HELIXER_MODEL_FILE: tuple[int, str] = (25_089_032, "8771f071769931519da8b504216fb16d1a97cc031034419bcf884a2f5d0a52cf")
HELIXER_PINS_MODULE = "src/funsuite_bgc_np/gene_prediction/helixer.py"

#: The sources ``helixer.post-deploy.sh`` installs (each checked against its sha256 there; a test keeps the script equal to these): size and sha256 of the commit-pinned
#: GitHub archives. The wheels and sdists of PyPI are pinned in the script only.
HELIXER_ARCHIVES: dict[str, tuple[int, str]] = {
    "Helixer v0.3.7": (7_999_118, "258009e6ccf9cf9728b2816ec749ce2b3a671bed2dd5cdd1ee07dd82d36e22a5"),
    "HelixerPost v0.3.0": (546_712, "710aa75bd789cf8cba7c122db1f12a099fffd03ba18623ebd7e2469c519e24a6"),
    "GeenuFF v0.3.2": (117_654, "fdead94c06e8ffa5ec577b4421abc66082889530290433a8479f9861706b8c68"),
    "dustdas v0.2": (23_255, "b08f88faad8169469be60ca474edf9f29765502c4bb24ab18a814ab5ba43cfae"),
}
#: The Cargo.lock pinned beside the post-deploy script (HelixerPost's archive has none): sha256, and the rustc that built it.
HELIXER_POST_LOCK = "workflow/envs/helixer_post.Cargo.lock"
HELIXER_POST_LOCK_SHA256 = "f4dcd71a13ba459d6d76b0cd4eed69df8cc17265d9db1138618a148c2a7b0e93"

#: The packages the helper environment must provide (``{distribution: module}``) and the versions it pins (``workflow/envs/helixer.yaml`` and
#: ``helixer.post-deploy.sh``; a test keeps them equal).
HELIXER_PACKAGES: dict[str, str] = {
    "helixer": "helixer",
    "geenuff": "geenuff",
    "dustdas": "dustdas",
    "tensorflow": "tensorflow",
    "keras": "keras",
    "tensorflow-addons": "tensorflow_addons",
    "keras-layer-normalization": "keras_layer_normalization",
    "h5py": "h5py",
    "numpy": "numpy",
    "SQLAlchemy": "sqlalchemy",
    "scikit-learn": "sklearn",
    "numcodecs": "numcodecs",
    "multiprocess": "multiprocess",
    "intervaltree": "intervaltree",
    "terminaltables": "terminaltables",
    "termcolor": "termcolor",
    "appdirs": "appdirs",
    "requests": "requests",
    "seaborn": "seaborn",
}
HELIXER_PINNED_VERSIONS: dict[str, str] = {
    "helixer": HELIXER_VERSION,
    "geenuff": "0.3.2",
    "dustdas": "0.2",
    "tensorflow": "2.15.0",
    "keras": "2.15.0",
    "tensorflow-addons": "0.23.0",
    "keras-layer-normalization": "0.16.0",
    "h5py": "3.6.0",
    "numpy": "1.26.4",
    "SQLAlchemy": "1.3.22",
    "scikit-learn": "1.7.2",
    "numcodecs": "0.13.1",
    "multiprocess": "0.70.19",
    "intervaltree": "3.1.0",
    "terminaltables": "3.1.10",
    "termcolor": "3.3.0",
    "appdirs": "1.4.4",
    "requests": "2.34.2",
    "seaborn": "0.13.2",
}
#: What the environment's ``bin/`` must hold (``Helixer.py`` runs the last three by name) and the HDF5 HelixerPost is built against.
HELIXER_BINARIES: tuple[str, ...] = ("Helixer.py", "helixer_post_bin", "md5sum", "git")
HELIXER_HDF5_VERSION = "1.12.1"
#: The one requirement Helixer declares that the environment does not meet, by design: ``HTSeq`` is imported only by ``helixer/evaluation/rnaseq.py`` (RNA-seq
#: evaluation), which no prediction imports, and has no cp310 wheel for macOS arm64.
UNUSED_REQUIREMENTS: tuple[str, ...] = ("HTSeq",)

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {HELIXER_ENV_FILE} (conda env '{HELIXER_ENV_NAME}') and stores "
    f"{HELIXER_ENV_VAR} in the funsuite environments; otherwise point {HELIXER_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation."


def helixer_method() -> str:
    """``upstream:helixer@0.3.7``: the provenance label of every value Helixer gave."""
    return upstream_method(HELIXER_METHOD_TOOL, HELIXER_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def helixer_root() -> Path:
    """The asset root: ``FUNSUITE_HELIXER_DIR`` or ``third_party/helixer`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def helixer_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_HELIXER_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    return env_python(HELIXER_ENV_VAR)


def model_path(root: Path | None = None) -> Path:
    """``<root>/fungi/fungi_v0.3_a_0100.h5``."""
    return (root or helixer_root()) / HELIXER_MODEL_FILE_NAME


def helixer_parameters() -> dict[str, Any]:
    """The numbers a run passes, from ``TOOL_DEFAULTS["gene_prediction"]["helixer"]``."""
    return dict(TOOL_DEFAULTS["gene_prediction"]["helixer"])


# ---------------------------------------------------------------------------------------------
# The local-model form of a run (no download at run time)
# ---------------------------------------------------------------------------------------------


def helixer_model_arguments(root: Path | None = None) -> list[str]:
    """The arguments that point a Helixer run at the local model: ``--model-filepath <root>/fungi/fungi_v0.3_a_0100.h5 --subsequence-length 21384``.

    This is the only form a run uses. It never contains ``--lineage``: with ``--lineage`` ``Helixer.py`` fetches a model list from GitHub and downloads
    models (``helixer/core/data.py``). With ``--model-filepath`` it needs the subsequence length, which is the model's lineage default, 21,384 for fungi.
    Raises ``RuntimeError`` when the model is not installed: nothing is downloaded in its place.
    """
    root = root or helixer_root()
    problems = helixer_asset_problems(root)
    if problems:
        raise RuntimeError("Helixer is not installed:\n  - " + "\n  - ".join(problems))
    return ["--model-filepath", str(model_path(root)), "--subsequence-length", str(helixer_parameters()["subsequence_length"])]


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

HELIXER_ASSET_KEYS: tuple[str, ...] = ("model",)


def helixer_asset_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed model (empty: usable). ``deep`` also compares the sha256 (``funsuite setup`` and ``--check-only``; a run sizes the file)."""
    return [message for messages in helixer_asset_problems_by_key(root, deep=deep).values() for message in messages]


def helixer_asset_problems_by_key(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`HELIXER_ASSET_KEYS`); every list empty when the assets are ready."""
    root = root or helixer_root()
    fix = f"{SETUP_HINT}{asset_root_hint(TOOL)}"
    problem = file_problem(
        model_path(root), HELIXER_MODEL_FILE[0], HELIXER_MODEL_FILE[1], deep=deep, what="The Helixer model file", fix=fix
    )
    return {"model": [problem] if problem else []}


def helixer_deep_problems() -> list[str]:
    """The sha256 check ``funsuite setup`` and ``--check-only`` add to the size a run checks."""
    return helixer_asset_problems(deep=True)


def _hdf5_version(python: Path) -> str | None:
    """The HDF5 library h5py in the helper environment was built against (``h5py.version.hdf5_version``), or ``None``."""
    from ..tool_envs import _run_probe

    answer = _run_probe(python, "import h5py; print(h5py.version.hdf5_version)")
    return answer[1].strip() or None if answer is not None and answer[0] == 0 else None


def _post_binary_prints_usage(binary: Path) -> bool:
    """``helixer_post_bin`` with no argument prints its usage line and exits 1 (``Helixer.py`` relies on exactly that)."""
    try:
        done = run_process([str(binary)], limit=TimeLimit.probe(f"the usage probe of {binary.name}"), capture_output=True, text=True)
    except (OSError, ToolTimeoutError):
        return False
    return done.returncode == 1 and "HelixerPost" in (done.stdout + done.stderr)


def check_helixer_health() -> dict[str, Any]:
    """Health record of the ``helixer`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the model (size; the sha256 is ``funsuite setup``'s and ``--check-only``'s, :func:`helixer_deep_problems`); ``binaries`` the helper
    environment's interpreter and the four programs ``Helixer.py`` needs in its ``bin/``, ``helixer_post_bin`` among them, which must print its usage;
    ``packages`` what that interpreter can find, each at its pinned version (:data:`HELIXER_PINNED_VERSIONS`, Helixer's own among them), the HDF5 h5py and
    HelixerPost share, and Helixer's declared requirements (but :data:`UNUSED_REQUIREMENTS`). Nothing is downloaded or installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    by_key = helixer_asset_problems_by_key(helixer_root())
    for key in HELIXER_ASSET_KEYS:
        status["assets"][key] = not by_key[key]
        if by_key[key]:
            status["ready"] = False
            status["errors"].extend(by_key[key])

    python = helixer_env_python()
    status["binaries"]["helixer_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in HELIXER_PACKAGES:
            status["packages"][dist] = False
        for binary in HELIXER_BINARIES:
            status["binaries"][binary] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"Helixer helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(HELIXER_ENV_VAR)}"
        )
        return status

    for binary in HELIXER_BINARIES:
        present = (python.parent / binary).is_file()
        status["binaries"][binary] = present
        if not present:
            status["ready"] = False
            status["errors"].append(
                f"{binary} is missing from the Helixer helper environment's bin/ ({python.parent}): Helixer.py runs it by name. {HELPER_ENV_HINT}."
            )
    if status["binaries"]["helixer_post_bin"] and not _post_binary_prints_usage(python.parent / "helixer_post_bin"):
        status["ready"] = False
        status["errors"].append(
            f"{python.parent / 'helixer_post_bin'} does not print its usage and exit 1: HelixerPost did not build or does not run. Recreate the environment "
            f"from {HELIXER_ENV_FILE} (helixer.post-deploy.sh builds it); nothing is installed at run time."
        )

    status["packages"].update(module_status(python, {module: dist for dist, module in HELIXER_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the Helixer helper environment {python}: {', '.join(missing)}. They are installed when "
            f"{HELIXER_ENV_FILE} is created and helixer.post-deploy.sh has run; nothing is installed at run time."
        )
        return status
    for dist, wanted in HELIXER_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the Helixer helper environment {python}, but {wanted} is pinned. "
                f"Recreate the environment from {HELIXER_ENV_FILE}; nothing is installed at run time."
            )
    hdf5 = _hdf5_version(python)
    status.setdefault("versions", {})["hdf5"] = hdf5
    if hdf5 != HELIXER_HDF5_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"HDF5 {hdf5 or '(unknown)'} in the Helixer helper environment {python}, but HelixerPost is built against {HELIXER_HDF5_VERSION} "
            f"(hdf5-sys 0.8.1 accepts nothing newer than 1.12.1). Recreate the environment from {HELIXER_ENV_FILE}."
        )
    unmet = [entry for entry in unmet_requirements(python, "helixer") if not entry.lower().startswith(tuple(name.lower() for name in UNUSED_REQUIREMENTS))]
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of helixer are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {HELIXER_ENV_FILE}."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-helixer)
# ---------------------------------------------------------------------------------------------


def _write_manifest(root: Path) -> None:
    write_manifest(
        root,
        HELIXER_MANIFEST,
        {
            "tool": HELIXER_TOOL,
            "version": HELIXER_VERSION,
            "tag": HELIXER_TAG,
            "commit": HELIXER_COMMIT,
            "repository": HELIXER_REPO_URL,
            "helixer_post": {"version": HELIXER_POST_VERSION, "tag": HELIXER_POST_TAG, "commit": HELIXER_POST_COMMIT, "repository": HELIXER_POST_REPO_URL},
            "licence": HELIXER_LICENCE,
            "paper": HELIXER_PAPER,
            "model": HELIXER_MODEL,
            "lineage": HELIXER_LINEAGE,
            "model_source": {"zenodo_record": HELIXER_MODEL_ZENODO, "url": HELIXER_MODEL_URL, "md5": HELIXER_MODEL_MD5, "licence": "CC-BY-4.0"},
            "model_file": {HELIXER_MODEL_FILE_NAME: {"bytes": HELIXER_MODEL_FILE[0], "sha256": HELIXER_MODEL_FILE[1]}},
            "archives": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in HELIXER_ARCHIVES.items()},
        },
    )


def bootstrap_helixer(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download Helixer's ``fungi_v0.3_a_0100`` model (installation only).

    Idempotent: a file present with its pinned size and sha256 is left alone; a missing, truncated or different one is downloaded again and verified before it
    replaces anything (a refused download leaves nothing behind). The programs are **not** installed here: they come from ``workflow/envs/helixer.yaml`` and
    ``helixer.post-deploy.sh`` when the helper environment is created. Raises ``RuntimeError`` when the result does not pass :func:`helixer_asset_problems` (``deep``).
    """
    root = target_dir or helixer_root()
    root.mkdir(parents=True, exist_ok=True)
    say(f"Bootstrapping Helixer {HELIXER_VERSION} (tag {HELIXER_TAG}, commit {HELIXER_COMMIT[:10]}) with HelixerPost {HELIXER_POST_VERSION}, model {HELIXER_MODEL}...", reporter)
    say(
        "NOTICE: Helixer and HelixerPost are GPL-3.0 and run only as their own processes (docs/third_party_licenses.md, section 3.3); the model "
        f"{HELIXER_MODEL} is CC-BY-4.0 (Zenodo record {HELIXER_MODEL_ZENODO}; cite {HELIXER_PAPER}). It is downloaded for you, never redistributed by FunSuite.",
        reporter,
    )
    if helixer_asset_problems_by_key(root, deep=True)["model"]:
        download_pinned(
            HELIXER_MODEL_URL, model_path(root), *HELIXER_MODEL_FILE, tool=TOOL, pins_file=HELIXER_PINS_MODULE, reporter=reporter
        )
    else:
        say(f"{HELIXER_MODEL_FILE_NAME} is already present and intact in {root}", reporter)
    remaining = helixer_asset_problems(root, deep=True)
    if remaining:
        raise RuntimeError("Helixer bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    say(f"Helixer assets ready: {HELIXER_MODEL_FILE_NAME} ({HELIXER_MODEL_FILE[0]} bytes) in {root}. Programs: {HELPER_ENV_HINT}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# The runner (T556)
# ---------------------------------------------------------------------------------------------

#: The names of the files of a run, under ``raw/helixer/``.
RAW_GFF3 = "helixer.gff3"
#: The directory ``--temporary-dir`` and ``TMPDIR`` name, under ``raw/helixer/``; it is removed after the run.
RAW_TMP = "tmp"
#: The line ``Helixer.py`` prints when HelixerPost succeeded; without it the run failed, whatever the exit status (see the module docstring).
SUCCESS_LINE = "Helixer successfully finished the annotation"
POST_FAILURE_LINE = "An error occurred during post processing"
#: The keys of the configuration ``Helixer.py`` prints at its start that the run compares with what it asked for.
CONFIG_KEYS: tuple[str, ...] = (
    "batch_size",
    "subsequence_length",
    "window_size",
    "edge_threshold",
    "peak_threshold",
    "min_coding_length",
    "overlap",
    "overlap_offset",
    "overlap_core_length",
    "no_multiprocess",
    "species",
)
_CONFIG_BLOCK = re.compile(r"^Helixer\.py config:\s*$", re.MULTILINE)
_CONFIG_ENTRY = re.compile(r"^[{ ]'([a-z_]+)': (.+?)[,}]*$", re.MULTILINE)


def helixer_label() -> str:
    return HELIXER_TOOL


def species_label(guard: GuardResult) -> str:
    """The ``--species`` value: the input's organism with every character but letters, digits, ``.``, ``_`` and ``-`` replaced by ``_``, else ``unknown``.

    It names Helixer's temporary files and prefixes its gene ids, so it must be safe in both; it does not change the predictions.
    """
    organism = ((guard.organism or {}).get("organism") or "").strip()
    return re.sub(r"[^A-Za-z0-9._-]+", "_", organism).strip("_.-")[:60] or "unknown"


def parse_helixer_config(console: str) -> dict[str, str]:
    """The configuration ``Helixer.py`` printed at its start (``Helixer.py config:`` and a Python dict, one entry a line), as ``{key: value text}``.

    Empty when the console has no such block; the caller treats that as a run it cannot account for.
    """
    start = _CONFIG_BLOCK.search(console)
    if start is None:
        return {}
    block = console[start.end() :].split("\n\n", 1)[0]
    return {key: value.strip().strip("'") for key, value in _CONFIG_ENTRY.findall(block)}


def config_problems(config: dict[str, str], expected: dict[str, Any]) -> list[str]:
    """Why the configuration Helixer printed is not the one the run asked for (empty: it is).

    ``Helixer.py`` also reads ``config/helixer_config.yaml`` of its working directory and gives the command line precedence; the run's directory holds none, but a value
    that differs would change the predictions and is therefore a failure.
    """
    if not config:
        return ["Helixer's console has no 'Helixer.py config:' block: the parameters it used cannot be accounted for"]
    problems = []
    for key, wanted in expected.items():
        found = config.get(key)
        if found is None:
            problems.append(f"Helixer's configuration has no '{key}'")
        elif str(found) != str(wanted):
            problems.append(f"Helixer used {key} = {found}, not the {wanted} the run asked for")
    return problems


def helixer_python_command(python: Path, sequence: Path, raw: Path, model_arguments: list[str], parameters: dict[str, Any], species: str) -> list[str]:
    """``python -I <env>/bin/Helixer.py --model-filepath ... --subsequence-length 21384 --batch-size 32 --window-size 100 ... --species <name> --fasta-path <sample>.fa
    --gff-output-path <raw>/helixer.gff3 --temporary-dir <raw>/tmp``: the script ``Helixer.py`` installs in the environment's ``bin/``, with the local-model arguments and no
    other option. ``-I`` (isolated mode) keeps every ``PYTHON*`` variable and the working directory off the interpreter's path."""
    return [
        str(python),
        "-I",
        str(python.parent / "Helixer.py"),
        *model_arguments,
        "--batch-size",
        str(parameters["batch_size"]),
        "--window-size",
        str(parameters["window_size"]),
        "--edge-threshold",
        str(parameters["edge_threshold"]),
        "--peak-threshold",
        str(parameters["peak_threshold"]),
        "--min-coding-length",
        str(parameters["min_coding_length"]),
        "--no-multiprocess",
        "--species",
        species,
        "--fasta-path",
        str(sequence),
        "--gff-output-path",
        str(raw / RAW_GFF3),
        "--temporary-dir",
        str(raw / RAW_TMP),
    ]


def run_helixer(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> PredictorResult:
    """Run Helixer and HelixerPost on the guard's sequence (as ``input/<record id>.fa``) and leave the layout of :mod:`.runner` in ``output_dir``.

    ``cpus`` sets the thread pools of the process (and TensorFlow's), ``limit`` bounds it, ``required`` marks the run as one the strategy cannot do without. The
    result is ``answered`` with the candidates (every transcript Helixer wrote; none is an answer when it finished and wrote no gene) or ``failed`` with the reason:
    the time limit, a non-zero exit, a console without the success line (HelixerPost failed), a configuration other than the one asked for, or a GFF3 FunSuite cannot
    account for. Nothing is downloaded: a missing environment or model is a failed run naming ``funsuite setup --tools helixer``.
    """
    label, method = HELIXER_TOOL, helixer_method()
    raw = raw_directory(output_dir, TOOL)
    python = helixer_env_python()
    argv: list[str] = []
    parameters: dict[str, Any] = {}
    identity: dict[str, Any] = {"model_name": HELIXER_MODEL}
    elapsed: float | None = None
    try:
        if python is None or not python.is_file():
            raise PredictorError(
                f"The Helixer helper environment is not usable ({python if python else HELIXER_ENV_VAR} is missing): {HELPER_ENV_HINT}."
                f"{unset_variable_note(HELIXER_ENV_VAR)}"
            )
        for binary in HELIXER_BINARIES:
            if not (python.parent / binary).is_file():
                raise PredictorError(f"{binary} is missing from the Helixer helper environment's bin/ ({python.parent}): {HELPER_ENV_HINT}.")
        try:
            model_arguments = helixer_model_arguments()
        except RuntimeError as exc:
            raise PredictorError(str(exc)) from exc
        numbers = helixer_parameters()
        model_sha = sha256_of(model_path())
        identity["model_sha256"] = model_sha
        if model_sha != HELIXER_MODEL_FILE[1]:
            raise PredictorError(
                f"The Helixer model {model_path()} has sha256 {model_sha[:12]}..., not the pinned {HELIXER_MODEL_FILE[1][:12]}...: {SETUP_HINT}{asset_root_hint(TOOL)}"
            )
        found_version = distribution_version(python, "helixer")
        identity["version"] = found_version
        if found_version != HELIXER_VERSION:
            raise PredictorError(f"Helixer {found_version or '(not installed)'} is in the helper environment, but {HELIXER_VERSION} is pinned: {HELPER_ENV_HINT}.")

        clear_previous_run(output_dir, TOOL)
        sequence = write_guarded_sequence(guard, output_dir)
        raw.mkdir(parents=True, exist_ok=True)
        tmp = raw / RAW_TMP
        tmp.mkdir()
        species = species_label(guard)
        argv = helixer_python_command(python, sequence, raw, model_arguments, numbers, species)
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
            shutil.rmtree(tmp, ignore_errors=True)  # Helixer's temporary directory (the genome and prediction HDF5 files) is removed by Helixer itself; whatever is left goes too

        console = (raw / CONSOLE_FILE).read_text(encoding="utf-8", errors="replace")
        config = parse_helixer_config(console)
        expected = {key: numbers[key] for key in ("batch_size", "subsequence_length", "window_size", "edge_threshold", "peak_threshold", "min_coding_length")}
        expected.update({"overlap": True, "no_multiprocess": True, "species": species})
        parameters = {
            "subsequence_length": numbers["subsequence_length"],
            "batch_size": numbers["batch_size"],
            "window_size": numbers["window_size"],
            "edge_threshold": numbers["edge_threshold"],
            "peak_threshold": numbers["peak_threshold"],
            "min_coding_length": numbers["min_coding_length"],
            "overlap": True,
            "overlap_offset": config.get("overlap_offset"),
            "overlap_core_length": config.get("overlap_core_length"),
            "species": species,
            "input_format": "fasta",
            "input_length_bp": guard.length,
            "input_sha256": sha256_of(sequence),
            "helixer_post": f"{HELIXER_POST_VERSION} ({HELIXER_POST_COMMIT[:7]})",
        }
        problems = config_problems(config, expected)
        if POST_FAILURE_LINE in console or SUCCESS_LINE not in console:
            tail = "\n".join(console.strip().splitlines()[-6:])
            says = f" Its console says '{POST_FAILURE_LINE}'." if POST_FAILURE_LINE in console else ""
            problems.append(
                "Helixer.py did not report success (it exits 0 even when HelixerPost fails; its success line "
                f"'{SUCCESS_LINE}' is missing).{says} Its last lines:\n{tail}"
            )
        if problems:
            raise PredictorError("; ".join(problems))

        if not (raw / RAW_GFF3).is_file():
            raise PredictorError(f"Helixer wrote no GFF3 ({raw / RAW_GFF3}) although it reported success")
        normalised = candidates_directory(output_dir) / f"{TOOL}.gff3"
        result_gff = normalise_gff3(raw / RAW_GFF3, normalised, tool=HELIXER_TOOL)
        models = read_gff3_gene_models(normalised)
        candidates = candidates_from_models(
            models,
            tool=TOOL,
            method=method,
            seqid=guard.record_id or "",
            length=guard.length or 0,
            source=normalised,
            scores=result_gff.scores,
        )
        genes = gene_line_count(models)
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
            commit=HELIXER_COMMIT,
            model_name=HELIXER_MODEL,
            model_sha256=model_sha,
            argv=argv,
            parameters=parameters,
            genes_called=genes,
            wall_time_s=round(elapsed, 3),
            raw_dir=f"raw/{TOOL}",
            note=f"{genes} gene model(s) proposed; subsequence length {numbers['subsequence_length']}, batch size {numbers['batch_size']}, HelixerPost {HELIXER_POST_VERSION}",
        )
        files = {
            "sequence": sequence,
            "raw_gff3": raw / RAW_GFF3,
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
            commit=HELIXER_COMMIT,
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
