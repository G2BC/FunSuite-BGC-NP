"""Vipsania: the installation, the pre-flight, the local-model arguments and the runner of Gene Prediction's third predictor (T555).

Vipsania (Krieg and Stanke, "Vipsania: an unsupervised deep learning ab initio gene finder", bioRxiv 2026, doi:10.64898/2026.08.26.747235;
https://github.com/gaius-augustus/vipsania, tag ``v1.1.0``, MIT) predicts genes with a recurrent network trained by masked language modelling
on raw genomic sequence whose output is decoded by a gene-structure HMM. It is on PyPI (a pure-Python wheel), and so are its two dependencies
bricks2marble and hidten. FunSuite runs it only as its own process in the helper environment ``funsuite-vipsania``
(``workflow/envs/vipsania.yaml``; the three wheels are installed hash-checked by ``vipsania.post-deploy.sh``).

**The weights and why no run downloads.** The model ``fh1kg88z`` (the clade ``Fungi`` of the authors' ``versions.json``) is two files of the
authors' server (:data:`VIPSANIA_MODEL_FILES`: ``config.json`` and ``latest_checkpoint.weights.h5``, 100.8 MB), pinned by size and sha256.
``funsuite setup --tools vipsania`` (:func:`bootstrap_vipsania`) downloads them into ``third_party/vipsania`` (``FUNSUITE_VIPSANIA_DIR``).
Read at the tag (``vipsania/hub.py`` and ``cli/annotate.py``): without ``--model_dir`` the command **downloads** the model into
``~/.cache/vipsania/models`` on a miss; with ``--model_dir <directory>`` it looks the model up in that directory only
(``model_id_for(..., download=False)``) and ``create_model`` loads ``<directory>/<id>/config.json`` and the weights. Every run therefore names
the local directory with :func:`vipsania_model_arguments` and never relies on the default.

**Licence.** The code is MIT (the ``LICENSE`` of the tag and the wheel). The weights' licence is **not stated** by Vipsania: neither the README,
the docs, the model server nor the repository says one. Nothing of Vipsania is shipped with FunSuite; the weights are downloaded for the user
from the authors' server. A question to the authors is drafted in ``docs/third_party_licenses.md`` (section 7.6) for the maintainer to send, and
the files are flagged for decision 13's review.

**The runner** (T555, :func:`run_vipsania`) follows the shape T549 set for geneML (``runner.py``): one process in the helper environment under the
step's time limit, Vipsania's own files kept unchanged under ``raw/vipsania/``, a normalised GFF3, one candidate per transcript, a run record. What is
Vipsania's own:

* **The command** is ``python -I -m vipsania annotate fh1kg88z input/<record id>.fa -o raw/vipsania/vipsania.gff3 --model_dir <root> -T 200000 -B 1
  --protein raw/vipsania/vipsania.faa --coding raw/vipsania/vipsania.cds.fna`` (flags read from ``vipsania annotate --help`` and ``vipsania/cli/annotate.py`` at
  v1.1.0). ``-B`` is mandatory on a CPU: the automatic batch size reads the free GPU memory, which a CPU does not have. ``-T`` is the context
  length, its default; it is passed so that a run states it. No finetuning is offered (``--finetune`` trains on the input; never tried on a CPU).
* **The batch size is 1, not benchmark v1's 4, and why.** ``vipsania/annotate.py`` (``_evaluate``) keeps one batch shape "even at the end of a sequence": it
  fills a short batch with copies of its last chunk. A Starship of up to 200 kb is one chunk, so ``-B 4`` computes it four times. Measured on the 60 kb
  fragment of Af293 chromosome 1 (4 CPUs): ``-B 4`` 474 s and 10.1 GB, ``-B 1`` 94 s and 3.6 GB (3.4 GiB at the process), with byte-identical GFF3, protein and coding files. A longer input
  is a series of chunks either way, so ``-B 1`` costs no time there and a quarter of the memory. The number is ``TOOL_DEFAULTS["gene_prediction"]["vipsania"]["batch_size"]``
  and the run records it.
* **Repeat masking.** Vipsania reads lowercase nucleotides as repeats; the guard's sequence is uppercase, so the model sees none, as in benchmark v1.
* **The chunk length depends on the input's length, and the run records it.** ``bricks2marble.tools.annotate_genome`` (the function Tiberius runs
  through as well) puts every sequence of at least a tenth of the context (20,000 bp) in a group whose chunk is the whole context (200,000); a
  shorter sequence gets a chunk of its own length (rounded to a multiple of 400, the HMM's parallel factor). A sequence is therefore padded to
  200,000 (it is what costs the time: ~90 s on a 60 kb fragment here) and a longer one is cut into chunks of 200,000 with a reprediction of the
  boundaries. The chunk lengths of the groups are in the log and the run record (``group_chunk_lengths``); the maximal chunk length must equal the
  context the run asked for or the run fails. Because the network reads the whole chunk, a sequence's genes can depend on its neighbours in a
  multi-sequence file: Gene Prediction accepts one sequence per file (the guard), and a test shows what changes next to another record.
* **Threads.** ``--cpus`` sets ``OMP_NUM_THREADS`` and the other pools of ``defaults.thread_environment`` and TensorFlow's own
  ``TF_NUM_INTRAOP_THREADS`` / ``TF_NUM_INTEROP_THREADS`` (Vipsania has no thread option; TensorFlow uses every core otherwise).
* **A sequence Vipsania did not annotate is not an answer.** It skips a sequence under 1000 bp with exit 0, no GFF3 and the log line ``annotated
  sequences: 0``; the run then fails saying so. A sequence it annotated and found no gene in gives a GFF3 with its header only: an answer with no candidate.
* **Postprocessing is Vipsania's own:** it removes genes with a coding length under 9 bases and genes with an in-frame stop
  (``check_min_coding_length``, ``check_inframe_stop_codons`` in ``vipsania/annotate.py``), before the gate sees anything; the genes before and after
  are both in the run record.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import GenePredictorRun, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit
from ..tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from ..tool_envs import (
    distribution_version,
    env_python,
    module_status,
    unmet_requirements,
    unset_variable_note,
)
from .assets import download_pinned, file_problem, say, sha256_of, write_manifest
from .bricks2marble_log import Bricks2MarbleLog, parse_bricks2marble_log, transcript_key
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
# Upstream pins (verified against PyPI, the GitHub API and the downloaded files on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "vipsania"
VIPSANIA_TOOL = "Vipsania"
VIPSANIA_METHOD_TOOL = "vipsania"
VIPSANIA_VERSION = "1.1.0"
VIPSANIA_REPO_URL = "https://github.com/gaius-augustus/vipsania"
VIPSANIA_TAG = "v1.1.0"
#: The commit the tag points at (``GET /repos/gaius-augustus/vipsania/tags``).
VIPSANIA_COMMIT = "62a49aa1e2aa139ed09f2bfecd890720682bd0cd"
VIPSANIA_LICENCE = "MIT (code); the weights' licence is not stated upstream"
VIPSANIA_PAPER_DOI = "10.64898/2026.08.26.747235"
VIPSANIA_ENV_VAR = "FUNSUITE_VIPSANIA_ENV"
VIPSANIA_DIR_VAR = asset_dir_variable(TOOL)
VIPSANIA_ENV_FILE = "workflow/envs/vipsania.yaml"
VIPSANIA_ENV_NAME = "funsuite-vipsania"
VIPSANIA_MANIFEST = "funsuite_vipsania_manifest.json"

#: The wheel ``vipsania.post-deploy.sh`` installs (PyPI's sha256 of the pure-Python wheel): size and sha256.
VIPSANIA_WHEEL_URL = (
    "https://files.pythonhosted.org/packages/67/ab/ca236cb767afc76175f00075958757c74603f4639f547061a91854bd0ec3/vipsania-1.1.0-py3-none-any.whl"
)
VIPSANIA_WHEEL: tuple[int, str] = (79_107, "53ad4af5309f79f488e1ee4ccffa3ff2248aa5ef2952a2c53ae02208d554b2f6")

#: The model the card names (the only one wrapped): ``fh1kg88z``, the model of the clade ``Fungi`` in the authors' ``versions.json`` (2026-08-20).
VIPSANIA_MODEL = "fh1kg88z"
VIPSANIA_CLADE = "Fungi"
VIPSANIA_MODEL_URL = f"https://bioinf.uni-greifswald.de/bioinf/vipsania/models/{VIPSANIA_MODEL}"
#: The two files of the model folder (``hub.MODEL_FILES``), installed under ``<root>/fh1kg88z/``: size and sha256 of each, as served on 2026-10-29
#: (``Last-Modified`` 2026-08-19 for ``config.json``, 2026-05-11 for the weights). The authors publish no checksum.
VIPSANIA_WEIGHTS_FILE = f"{VIPSANIA_MODEL}/latest_checkpoint.weights.h5"
VIPSANIA_CONFIG_FILE = f"{VIPSANIA_MODEL}/config.json"
VIPSANIA_MODEL_FILES: dict[str, tuple[int, str]] = {
    VIPSANIA_CONFIG_FILE: (8_199, "aea10aa2eeebdb81c55e3b0e96e93bc2e65124c7f53ce6886c2706631e8b48e6"),
    VIPSANIA_WEIGHTS_FILE: (100_848_920, "c317ee1b55a5ac632e10449a48d5b82cb4f7e6329e5734761d6c686ae78ba51c"),
}
VIPSANIA_PINS_MODULE = "src/funsuite_bgc_np/gene_prediction/vipsania.py"

#: The packages the helper environment must provide (``{distribution: module}``) and the versions it pins
#: (``workflow/envs/vipsania.yaml`` and ``vipsania.post-deploy.sh``; a test keeps them equal). ``wandb`` is declared by Vipsania (its training
#: code logs to Weights & Biases); a run never imports it, but the declared requirement must be met.
VIPSANIA_PACKAGES: dict[str, str] = {
    "vipsania": "vipsania",
    "bricks2marble": "bricks2marble",
    "hidten": "hidten",
    "tensorflow": "tensorflow",
    "keras": "keras",
    "numpy": "numpy",
    "pydantic": "pydantic",
    "wandb": "wandb",
}
VIPSANIA_PINNED_VERSIONS: dict[str, str] = {
    "vipsania": VIPSANIA_VERSION,
    "bricks2marble": "0.1.3",
    "hidten": "1.0.0",
    "tensorflow": "2.19.1",
    "keras": "3.15.1",
    "numpy": "2.5.4",
    "pydantic": "2.14.1",
    "wandb": "0.30.0",
}

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {VIPSANIA_ENV_FILE} (conda env '{VIPSANIA_ENV_NAME}') and stores "
    f"{VIPSANIA_ENV_VAR} in the funsuite environments; otherwise point {VIPSANIA_ENV_VAR} at that environment's prefix or bin/ "
    "directory; nothing is installed at run time"
)
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (or 'funsuite bootstrap-{TOOL}') during installation."


def vipsania_method() -> str:
    """``upstream:vipsania@1.1.0``: the provenance label of every value Vipsania gave."""
    return upstream_method(VIPSANIA_METHOD_TOOL, VIPSANIA_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def vipsania_root() -> Path:
    """The asset root: ``FUNSUITE_VIPSANIA_DIR`` or ``third_party/vipsania`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def vipsania_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_VIPSANIA_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    return env_python(VIPSANIA_ENV_VAR)


def model_dir(root: Path | None = None) -> Path:
    """The model folder: ``<root>/fh1kg88z`` (``config.json`` and ``latest_checkpoint.weights.h5``)."""
    return (root or vipsania_root()) / VIPSANIA_MODEL


def weights_path(root: Path | None = None) -> Path:
    """``<root>/fh1kg88z/latest_checkpoint.weights.h5``."""
    return (root or vipsania_root()) / VIPSANIA_WEIGHTS_FILE


# ---------------------------------------------------------------------------------------------
# The local-model form of a run (no download at run time)
# ---------------------------------------------------------------------------------------------


def vipsania_parameters() -> dict[str, int]:
    """The numbers a run passes, from ``TOOL_DEFAULTS["gene_prediction"]["vipsania"]``: ``batch_size`` (``-B``) and ``context`` (``-T``)."""
    section = TOOL_DEFAULTS["gene_prediction"]["vipsania"]
    return {"batch_size": int(section["batch_size"]), "context": int(section["context"])}


def vipsania_model_arguments(root: Path | None = None) -> list[str]:
    """The arguments that point a Vipsania run at the local model: ``fh1kg88z ... --model_dir <root>`` (the model id comes first: it is a positional argument).

    This is the only form a run uses. Without ``--model_dir`` Vipsania looks in ``~/.cache/vipsania/models`` and **downloads** the model on a miss
    (``hub.resolve``); with it the model is looked up in that directory alone. Raises ``RuntimeError`` when the model is not installed: nothing is
    downloaded in its place.
    """
    root = root or vipsania_root()
    problems = vipsania_asset_problems(root)
    if problems:
        raise RuntimeError("Vipsania is not installed:\n  - " + "\n  - ".join(problems))
    return [VIPSANIA_MODEL, "--model_dir", str(root)]


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------

VIPSANIA_ASSET_KEYS: tuple[str, ...] = ("weights", "config")


def vipsania_asset_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed model (empty: usable). ``deep`` also compares every sha256.

    A run's pre-flight sizes each file; ``funsuite setup`` and ``--check-only`` compare the sha256 too (card T548's rule). Nothing is
    downloaded or repaired.
    """
    return [message for messages in vipsania_asset_problems_by_key(root, deep=deep).values() for message in messages]


def vipsania_asset_problems_by_key(root: Path | None = None, *, deep: bool = False) -> dict[str, list[str]]:
    """Problems per asset key (:data:`VIPSANIA_ASSET_KEYS`); every list empty when the assets are ready.

    ``weights``: ``fh1kg88z/latest_checkpoint.weights.h5``. ``config``: ``fh1kg88z/config.json``.
    """
    root = root or vipsania_root()
    fix = f"{SETUP_HINT}{asset_root_hint(TOOL)}"
    out: dict[str, list[str]] = {key: [] for key in VIPSANIA_ASSET_KEYS}
    for key, name, what in (
        ("weights", VIPSANIA_WEIGHTS_FILE, "The Vipsania weights file"),
        ("config", VIPSANIA_CONFIG_FILE, "The Vipsania model configuration"),
    ):
        size, digest = VIPSANIA_MODEL_FILES[name]
        problem = file_problem(root / name, size, digest, deep=deep, what=what, fix=fix)
        if problem:
            out[key].append(problem)
    return out


def vipsania_deep_problems() -> list[str]:
    """The sha256 check ``funsuite setup`` and ``--check-only`` add to the sizes a run checks."""
    return vipsania_asset_problems(deep=True)


def check_vipsania_health() -> dict[str, Any]:
    """Health record of the ``vipsania`` tool id (the ``check_tool_health`` shape).

    ``assets`` covers the weights and the configuration (size; the sha256 is ``funsuite setup``'s and ``--check-only``'s,
    :func:`vipsania_deep_problems`); ``binaries`` the helper environment's interpreter; ``packages`` what that interpreter can find, each at its
    pinned version (:data:`VIPSANIA_PINNED_VERSIONS`, which includes Vipsania's own). Nothing is downloaded or installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    by_key = vipsania_asset_problems_by_key(vipsania_root())
    for key in VIPSANIA_ASSET_KEYS:
        status["assets"][key] = not by_key[key]
        if by_key[key]:
            status["ready"] = False
            status["errors"].extend(by_key[key])

    python = vipsania_env_python()
    status["binaries"]["vipsania_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in VIPSANIA_PACKAGES:
            status["packages"][dist] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"Vipsania helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(VIPSANIA_ENV_VAR)}"
        )
        return status

    status["packages"].update(module_status(python, {module: dist for dist, module in VIPSANIA_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["errors"].append(
            f"Python packages missing from the Vipsania helper environment {python}: {', '.join(missing)}. They are installed when "
            f"{VIPSANIA_ENV_FILE} is created and vipsania.post-deploy.sh has run; nothing is installed at run time."
        )
        return status
    for dist, wanted in VIPSANIA_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the Vipsania helper environment {python}, but {wanted} is pinned. "
                f"Recreate the environment from {VIPSANIA_ENV_FILE}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "vipsania")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of vipsania are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {VIPSANIA_ENV_FILE}."
        )
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-vipsania)
# ---------------------------------------------------------------------------------------------


def _write_manifest(root: Path) -> None:
    write_manifest(
        root,
        VIPSANIA_MANIFEST,
        {
            "tool": VIPSANIA_TOOL,
            "version": VIPSANIA_VERSION,
            "tag": VIPSANIA_TAG,
            "commit": VIPSANIA_COMMIT,
            "repository": VIPSANIA_REPO_URL,
            "licence": VIPSANIA_LICENCE,
            "model": VIPSANIA_MODEL,
            "clade": VIPSANIA_CLADE,
            "paper": f"doi:{VIPSANIA_PAPER_DOI}",
            "wheel": {"url": VIPSANIA_WHEEL_URL, "bytes": VIPSANIA_WHEEL[0], "sha256": VIPSANIA_WHEEL[1]},
            "model_url": VIPSANIA_MODEL_URL,
            "model_files": {name: {"bytes": size, "sha256": digest} for name, (size, digest) in VIPSANIA_MODEL_FILES.items()},
        },
    )


def bootstrap_vipsania(reporter: Any = None, target_dir: Path | None = None) -> Path:
    """Download the two files of Vipsania's ``fh1kg88z`` model (installation only).

    Idempotent: a file present with its pinned size and sha256 is left alone; a missing, truncated or different one is downloaded again and
    verified before it replaces anything (a refused download leaves nothing behind). The Python packages are **not** installed here: they come
    from ``workflow/envs/vipsania.yaml`` and ``vipsania.post-deploy.sh`` when the helper environment is created. Raises ``RuntimeError`` when the
    result does not pass :func:`vipsania_asset_problems` (``deep``).
    """
    root = target_dir or vipsania_root()
    root.mkdir(parents=True, exist_ok=True)
    say(f"Bootstrapping Vipsania {VIPSANIA_VERSION} (tag {VIPSANIA_TAG}, commit {VIPSANIA_COMMIT[:10]}), model {VIPSANIA_MODEL} ({VIPSANIA_CLADE})...", reporter)
    say(
        "NOTICE: Vipsania's code is MIT; its weights' licence is not stated by the authors (docs/third_party_licenses.md, section 7.6; "
        "flagged for decision 13's review). The weights are downloaded for you, never redistributed by FunSuite.",
        reporter,
    )
    by_key = vipsania_asset_problems_by_key(root, deep=True)
    for key, name in (("config", VIPSANIA_CONFIG_FILE), ("weights", VIPSANIA_WEIGHTS_FILE)):
        size, digest = VIPSANIA_MODEL_FILES[name]
        if not by_key[key]:
            say(f"{name} is already present and intact in {root}", reporter)
            continue
        download_pinned(
            f"{VIPSANIA_MODEL_URL}/{Path(name).name}",
            root / name,
            size,
            digest,
            tool=TOOL,
            pins_file=VIPSANIA_PINS_MODULE,
            reporter=reporter,
        )
    remaining = vipsania_asset_problems(root, deep=True)
    if remaining:
        raise RuntimeError("Vipsania bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _write_manifest(root)
    say(
        f"Vipsania assets ready: {VIPSANIA_WEIGHTS_FILE} ({VIPSANIA_MODEL_FILES[VIPSANIA_WEIGHTS_FILE][0]} bytes) and {VIPSANIA_CONFIG_FILE} in {root}. "
        f"Python packages: {HELPER_ENV_HINT}.",
        reporter,
    )
    return root


# ---------------------------------------------------------------------------------------------
# The runner (T555)
# ---------------------------------------------------------------------------------------------

#: The names of the files of a run, under ``raw/vipsania/`` (Vipsania writes its log beside its output file, named after it).
RAW_GFF3 = "vipsania.gff3"
RAW_PROTEINS = "vipsania.faa"
RAW_CODING = "vipsania.cds.fna"
RAW_LOG = "vipsania.log"
#: The directory ``TMPDIR`` names for the process, under ``raw/vipsania/``; it is removed after the run.
RAW_TMP = "tmp"

#: Vipsania's minimum sequence size (``min_sequence_size`` of ``annotate_genome``, 1000): a shorter sequence is not annotated.
MIN_SEQUENCE_BP = 1000
#: A sequence of at least this fraction of the context is predicted at the whole context (``T_delta`` of ``annotate_genome``, 0.1; ``--delta``).
CONTEXT_PADDING_FRACTION = 0.1


def vipsania_label() -> str:
    return VIPSANIA_TOOL


VipsaniaLog = Bricks2MarbleLog


def parse_vipsania_log(text: str) -> VipsaniaLog:
    """Read Vipsania's log (the format Tiberius' is: bricks2marble's ``annotate_genome`` writes both). A log that is not a finished run is a
    :class:`PredictorError`: the output of a run FunSuite cannot account for is not used."""
    return parse_bricks2marble_log(text, VIPSANIA_TOOL)


def context_problems(log: VipsaniaLog, expected: int) -> list[str]:
    """Why the run's context length is not the one it was asked for (empty: it is).

    Vipsania's ``-T`` is the maximal chunk length. The log states it (``maximal chunk length``); a value other than the one passed means the command was
    not the one FunSuite built, and a group chunk longer than it cannot be the chunk of this run.
    """
    problems: list[str] = []
    if log.maximal_chunk_length != expected:
        problems.append(f"Vipsania's log reports a maximal chunk length of {log.maximal_chunk_length}, not the context {expected} the run asked for (-T)")
    too_long = [length for length in log.group_chunk_lengths if length > expected]
    if too_long:
        problems.append(f"Vipsania predicted at a chunk length of {max(too_long)}, longer than the context {expected}")
    return problems


def vipsania_python_command(python: Path, sequence: Path, raw: Path, model_arguments: list[str], parameters: dict[str, int]) -> list[str]:
    """``python -I -m vipsania annotate fh1kg88z <sample>.fa -o <raw>/vipsania.gff3 --model_dir <root> -T 200000 -B 1 --protein <raw>/vipsania.faa --coding
    <raw>/vipsania.cds.fna``: the entry point of v1.1.0 with the local-model arguments, and no other option. ``-I`` (isolated mode) keeps every
    ``PYTHON*`` variable and the working directory off the interpreter's path. The positional arguments are the model id (first of
    ``model_arguments``) and the sequence file."""
    model, *rest = model_arguments
    return [
        str(python),
        "-I",
        "-m",
        "vipsania",
        "annotate",
        model,
        str(sequence),
        "-o",
        str(raw / RAW_GFF3),
        *rest,
        "-T",
        str(parameters["context"]),
        "-B",
        str(parameters["batch_size"]),
        "--protein",
        str(raw / RAW_PROTEINS),
        "--coding",
        str(raw / RAW_CODING),
    ]


def run_vipsania(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> PredictorResult:
    """Run Vipsania on the guard's sequence (as ``input/<record id>.fa``) and leave the layout of :mod:`.runner` in ``output_dir``.

    ``cpus`` sets the thread pools of the process (and TensorFlow's), ``limit`` bounds it, ``required`` marks the run as one the strategy cannot do without. The
    result is ``answered`` with the candidates (every transcript Vipsania wrote; none is an answer when it annotated the sequence and found no gene) or
    ``failed`` with the reason: the time limit, a non-zero exit, a context other than the one asked for, a sequence it skipped, a log or a GFF3 FunSuite cannot
    account for. Nothing is downloaded: a missing environment or weight file is a failed run naming ``funsuite setup --tools vipsania``.
    """
    label, method = VIPSANIA_TOOL, vipsania_method()
    raw = raw_directory(output_dir, TOOL)
    python = vipsania_env_python()
    argv: list[str] = []
    parameters: dict[str, Any] = {}
    identity: dict[str, Any] = {"model_name": VIPSANIA_MODEL}
    elapsed: float | None = None
    try:
        if python is None or not python.is_file():
            raise PredictorError(
                f"The Vipsania helper environment is not usable ({python if python else VIPSANIA_ENV_VAR} is missing): {HELPER_ENV_HINT}."
                f"{unset_variable_note(VIPSANIA_ENV_VAR)}"
            )
        try:
            model_arguments = vipsania_model_arguments()
        except RuntimeError as exc:
            raise PredictorError(str(exc)) from exc
        numbers = vipsania_parameters()
        weights = weights_path()
        weights_sha = sha256_of(weights)
        identity["model_sha256"] = weights_sha
        if weights_sha != VIPSANIA_MODEL_FILES[VIPSANIA_WEIGHTS_FILE][1]:
            raise PredictorError(
                f"The Vipsania weights {weights} have sha256 {weights_sha[:12]}..., not the pinned {VIPSANIA_MODEL_FILES[VIPSANIA_WEIGHTS_FILE][1][:12]}...: "
                f"{SETUP_HINT}{asset_root_hint(TOOL)}"
            )
        found_version = distribution_version(python, "vipsania")
        identity["version"] = found_version
        if found_version != VIPSANIA_VERSION:
            raise PredictorError(f"Vipsania {found_version or '(not installed)'} is in the helper environment, but {VIPSANIA_VERSION} is pinned: {HELPER_ENV_HINT}.")

        clear_previous_run(output_dir, TOOL)
        sequence = write_guarded_sequence(guard, output_dir)
        raw.mkdir(parents=True, exist_ok=True)
        tmp = raw / RAW_TMP
        tmp.mkdir()
        argv = vipsania_python_command(python, sequence, raw, model_arguments, numbers)
        try:
            elapsed = run_predictor_process(
                argv,
                limit=limit,
                env=predictor_environment(
                    python.parent,
                    cpus,
                    {
                        "TMPDIR": str(tmp),
                        "TF_NUM_INTRAOP_THREADS": str(cpus),
                        "TF_NUM_INTEROP_THREADS": str(cpus),
                        "WANDB_MODE": "disabled",  # never imported by an annotation run; stated so that nothing can reach a server
                    },
                ),
                cwd=raw,
                console=raw / CONSOLE_FILE,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        # Vipsania writes its log beside its output file, named after it: raw/vipsania.log
        if not (raw / RAW_LOG).is_file():
            raise PredictorError(f"Vipsania wrote no log ({raw / RAW_LOG}): its output cannot be accounted for")
        log = parse_vipsania_log((raw / RAW_LOG).read_text(encoding="utf-8", errors="replace"))
        problems = context_problems(log, numbers["context"])
        parameters = {
            "context": numbers["context"],
            "maximal_chunk_length": log.maximal_chunk_length,
            "group_chunk_lengths": list(log.group_chunk_lengths),
            "batch_size": numbers["batch_size"],
            "batch_size_logged": log.batch_size,
            "minimum_sequence_length": log.minimum_sequence_length,
            "forced_divisors_of_the_chunk_length": log.settings.get("forced divisors of the chunk length"),
            "model_parameters": log.settings.get("Vipsania total parameters"),
            "input_format": "fasta",
            "input_length_bp": guard.length,
            "input_sha256": sha256_of(sequence),
            "annotated_sequences": log.annotated_sequences,
            "genes_predicted": log.genes_predicted,
            "genes_after_postprocessing": log.genes_after_postprocessing,
            "peak_memory_gib": log.peak_memory_gib,
        }
        if problems:
            raise PredictorError("; ".join(problems))
        if log.annotated_sequences != 1 or (log.annotated_nt is not None and log.annotated_nt != guard.length):
            raise PredictorError(
                f"Vipsania annotated {log.annotated_sequences} sequence(s) ({log.annotated_nt} nt) of the one input sequence of {guard.length:,} bp: it skips a "
                f"sequence under its minimum size of {log.minimum_sequence_length or MIN_SEQUENCE_BP:,} bp, so this input was not predicted on"
            )

        if not (raw / RAW_GFF3).is_file():
            raise PredictorError(f"Vipsania wrote no GFF3 ({raw / RAW_GFF3}) although its log says it annotated the sequence")
        normalised = candidates_directory(output_dir) / f"{TOOL}.gff3"
        result_gff = normalise_gff3(raw / RAW_GFF3, normalised, tool=VIPSANIA_TOOL)
        models = read_gff3_gene_models(normalised)
        proteins = read_fasta(raw / RAW_PROTEINS, key=transcript_key) if (raw / RAW_PROTEINS).is_file() else {}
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
                f"Vipsania's log reports {log.genes_after_postprocessing} genes after postprocessing, but its GFF3 holds {genes} genes with {len(candidates)} transcripts: "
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
            commit=VIPSANIA_COMMIT,
            model_name=VIPSANIA_MODEL,
            model_sha256=weights_sha,
            argv=argv,
            parameters=parameters,
            genes_called=genes,
            wall_time_s=round(elapsed, 3),
            raw_dir=f"raw/{TOOL}",
            note=f"{genes} gene model(s) proposed; chunk length {', '.join(str(n) for n in log.group_chunk_lengths) or 'not logged'} (context {numbers['context']}), batch size {numbers['batch_size']}",
        )
        files = {
            "sequence": sequence,
            "raw_gff3": raw / RAW_GFF3,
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
            commit=VIPSANIA_COMMIT,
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
