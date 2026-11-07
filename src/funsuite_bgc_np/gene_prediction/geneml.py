"""geneML: the installation, the pre-flight and the runner of Gene Prediction's first predictor (T548, T549).

geneML (Vader et al., "geneML: gene annotation across diverse fungal species using deep learning", bioRxiv 2026,
doi:10.64898/2026.05.18.725946; https://github.com/hexagonbio/geneML, tag ``v1.3.2``, GPL-3.0-only) predicts the protein-coding
genes of a fungal sequence with a residual convolutional network that scores every base for exon and CDS starts and ends, then
assembles the transcripts. It is on PyPI and on no conda channel. FunSuite runs it **only as its own process**
(``geneml <sequence> -o ... -p ...`` in the helper environment ``funsuite-geneml``) and never imports it: it is GPL-3.0 and the
package is AGPL-3.0-or-later (``NOTICE``).

The helper environment (``workflow/envs/geneml.yaml`` and ``geneml.post-deploy.sh``) holds everything, so this predictor has no
asset directory of its own: the trained model ``geneml/models/geneML_default.keras`` is a file of the wheel, byte-identical in
1.3.1 and 1.3.2 (sha256 ``a9d45118...``, checked against both wheels on 2026-10-29), and geneML takes a ``--model`` path only to
override it, which FunSuite never passes. :func:`geneml_asset_problems` finds the file in the installed package and checks its size
(a run's pre-flight) and its sha256 (``funsuite setup`` and ``--check-only``). The pre-flight verifies and downloads nothing.

**The runner** (T549, :func:`run_geneml`) starts ``geneml <sequence.fa> -o raw/geneml/geneml.gff3 -p ...faa -g ...fna -c <cpus>`` as its own
process on the guard's uppercased single-record FASTA, under the step's time limit, in the helper environment's ``bin/`` (flags read
from ``geneml --help`` at 1.3.2 and ``geneml/args.py``: ``-o`` the GFF3, ``-p`` the proteins, ``-g`` the transcript sequences, ``-c`` the
number of parallel processes; FunSuite passes no other option, so every threshold is geneML's default). It keeps geneML's files unchanged
under ``raw/geneml/`` and reads its log for what decides the output: **geneML's score threshold depends on its input** (``geneml/pipeline.py``,
``produce_genes.py``): below 100,000 bp a fixed 0.50, from 100,000 bp a threshold from the valley of the score histogram when there are at least
100 gene loci and a valley in [0.20, 0.80], else the fallback 0.50. One sequence per process is the only setting in which a Starship's genes
depend on that Starship alone, and the mode and the value are recorded with the run (:func:`parse_geneml_log`). Every transcript geneML wrote is a
candidate (``candidates.py``); the intact-model gate (T551) chooses.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import GenePredictorRun, upstream_method
from ..reporting import TimeLimit
from ..tool_assets import asset_dir_variable
from ..tool_envs import (
    distribution_version,
    env_python,
    module_location,
    module_status,
    unmet_requirements,
    unset_variable_note,
)
from .assets import file_problem, say, sha256_of
from .candidates import CandidateError, candidates_from_models, gene_line_count, normalise_gff3
from .input_guard import GuardResult
from .runner import (
    CONSOLE_FILE,
    PredictorError,
    PredictorResult,
    failed_run,
    predictor_environment,
    raw_directory,
    read_fasta,
    run_predictor_process,
    candidates_directory,
    clear_previous_run,
    write_guarded_sequence,
    write_outputs,
    write_run_record,
)

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against PyPI, the GitHub API and the downloaded wheels on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "geneml"
GENEML_TOOL = "geneML"
GENEML_METHOD_TOOL = "geneml"
GENEML_VERSION = "1.3.2"
GENEML_REPO_URL = "https://github.com/hexagonbio/geneML"
GENEML_TAG = "v1.3.2"
#: The commit the tag points at (``GET /repos/hexagonbio/geneML/git/ref/tags/v1.3.2``); the release is the PyPI upload of 2026-10-27.
GENEML_COMMIT = "3026e27caa26b55139e765bada1a729a5ff83391"
GENEML_PAPER_DOI = "10.64898/2026.05.18.725946"
GENEML_LICENCE = "GPL-3.0-only"
GENEML_ENV_VAR = "FUNSUITE_GENEML_ENV"
#: geneML needs no asset directory (the model is a file of the wheel), so there is no ``FUNSUITE_GENEML_DIR``; the name is kept
#: here so that a test can state that nothing reads one.
GENEML_DIR_VAR = asset_dir_variable(TOOL)
GENEML_ENV_FILE = "workflow/envs/geneml.yaml"
GENEML_ENV_NAME = "funsuite-geneml"

#: The wheel ``geneml.post-deploy.sh`` installs: URL, size and sha256 (PyPI's, and the downloaded file's).
GENEML_WHEEL_URL = (
    "https://files.pythonhosted.org/packages/09/fc/847f45be10d5d7e7e190cc970ec9343ade27a63f302bb8b9af1850a4bd7f/"
    "geneml-1.3.2-py3-none-any.whl"
)
GENEML_WHEEL: tuple[int, str] = (2_684_228, "be7f44e37603202985844dde493e76a2ae6ca94223cb2c57e614c117f7978b21")
#: The trained model inside the package, relative to the ``geneml`` package directory: size and sha256. The same bytes are in the
#: 1.3.1 wheel (2,684,222 bytes, sha256 ``a5aab3fa...``), as the card asked to verify.
GENEML_MODEL_RELATIVE = "models/geneML_default.keras"
GENEML_MODEL: tuple[int, str] = (3_146_286, "a9d45118c7b06bbe9aea4798f59b4624dd1db142528d577a72054e9433a12fa1")

#: The packages the helper environment must provide (``{distribution: module}``) and the versions it pins
#: (``workflow/envs/geneml.yaml``; a test keeps the two equal). geneML's own requirements are all lower bounds.
GENEML_PACKAGES: dict[str, str] = {
    "geneml": "geneml",
    "tensorflow": "tensorflow",
    "keras": "keras",
    "numpy": "numpy",
    "numba": "numba",
    "biopython": "Bio",
    "enlighten": "enlighten",
    "helperlibs": "helperlibs",
    "psutil": "psutil",
}
GENEML_PINNED_VERSIONS: dict[str, str] = {
    "geneml": GENEML_VERSION,
    "tensorflow": "2.21.0",
    "keras": "3.15.1",
    "numpy": "2.5.4",
    "numba": "0.68.0",
    "biopython": "1.88",
    "enlighten": "1.14.1",
    "helperlibs": "0.2.2",
    "psutil": "7.2.2",
}

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {GENEML_ENV_FILE} (conda env '{GENEML_ENV_NAME}') and stores {GENEML_ENV_VAR} in "
    f"the funsuite environments; otherwise point {GENEML_ENV_VAR} at that environment's prefix or bin/ directory; nothing is "
    "installed at run time"
)


def geneml_method() -> str:
    """``upstream:geneml@1.3.2``: the provenance label of every value geneML gave."""
    return upstream_method(GENEML_METHOD_TOOL, GENEML_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def geneml_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_GENEML_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    return env_python(GENEML_ENV_VAR)


def geneml_model_path(python: Path | None = None) -> Path | None:
    """The trained model in the package installed in the helper environment, or ``None`` when geneML is not importable there.

    Found with ``importlib.util.find_spec`` in the environment's interpreter: nothing is imported.
    """
    python = python or geneml_env_python()
    if python is None or not python.is_file():
        return None
    package = module_location(python, "geneml")
    return None if package is None else package / GENEML_MODEL_RELATIVE


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------


def geneml_asset_problems(python: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed model (empty: usable). ``deep`` also compares its sha256.

    A run's pre-flight sizes the model; ``funsuite setup`` and ``--check-only`` compare the sha256 too (card T548). Nothing is
    downloaded or repaired.
    """
    python = python or geneml_env_python()
    fix = f"Recreate the environment: {HELPER_ENV_HINT}."
    path = geneml_model_path(python)
    if path is None:
        return [f"geneML is not importable in the helper environment {python}, so its model cannot be checked. {fix}"]
    size, digest = GENEML_MODEL
    problem = file_problem(path, size, digest, deep=deep, what="The geneML model", fix=fix, delete_first=False)
    return [problem] if problem else []


def geneml_deep_problems() -> list[str]:
    """The sha256 check ``funsuite setup`` and ``--check-only`` add to the sizes a run checks."""
    return geneml_asset_problems(deep=True)


def check_geneml_health() -> dict[str, Any]:
    """Health record of the ``geneml`` tool id (the ``check_tool_health`` shape).

    ``binaries`` the helper environment's interpreter and its ``geneml`` command; ``packages`` what that interpreter can
    import, each at its pinned version (:data:`GENEML_PINNED_VERSIONS`); ``assets`` the model's size. Nothing is downloaded or
    installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    python = geneml_env_python()
    status["binaries"]["geneml_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in GENEML_PACKAGES:
            status["packages"][dist] = False
        status["assets"]["model"] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"geneML helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(GENEML_ENV_VAR)}"
        )
        return status

    status["binaries"]["geneml"] = (python.parent / "geneml").is_file()
    if not status["binaries"]["geneml"]:
        status["ready"] = False
        status["errors"].append(f"geneML command missing: {python.parent / 'geneml'} does not exist. {HELPER_ENV_HINT}.")
    status["packages"].update(module_status(python, {module: dist for dist, module in GENEML_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["assets"]["model"] = False
        status["errors"].append(
            f"Python packages missing from the geneML helper environment {python}: {', '.join(missing)}. They are installed when "
            f"{GENEML_ENV_FILE} is created and geneml.post-deploy.sh has run; nothing is installed at run time."
        )
        return status
    for dist, wanted in GENEML_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the geneML helper environment {python}, but {wanted} is pinned. "
                f"Recreate the environment from {GENEML_ENV_FILE}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "geneml")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of geneml are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {GENEML_ENV_FILE}."
        )
    problems = geneml_asset_problems(python, deep=False)
    status["assets"]["model"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-geneml)
# ---------------------------------------------------------------------------------------------


def bootstrap_geneml(reporter: Any = None) -> None:
    """geneML's installation step: nothing to download.

    The package and its model come from the helper environment (:data:`GENEML_ENV_FILE` and ``geneml.post-deploy.sh``, which pin
    the wheel by size and sha256), created by ``funsuite setup`` before this step. This step checks the model it carries
    (size and sha256) and raises ``RuntimeError`` when it is not the pinned file, so a damaged environment fails at setup.
    """
    say(
        f"geneML {GENEML_VERSION} (tag {GENEML_TAG}, commit {GENEML_COMMIT[:10]}, {GENEML_LICENCE}) comes with its helper "
        f"environment; nothing to download",
        reporter,
    )
    problems = geneml_asset_problems(deep=True)
    if problems:
        raise RuntimeError("geneML bootstrap incomplete:\n  - " + "\n  - ".join(problems))
    say(f"geneML model ready: {GENEML_MODEL_RELATIVE} ({GENEML_MODEL[0]} bytes, sha256 {GENEML_MODEL[1][:12]}...)", reporter)


# ---------------------------------------------------------------------------------------------
# The runner (T549)
# ---------------------------------------------------------------------------------------------

#: The attribute geneML writes on its ``mRNA`` lines that GFF3 does not allow (GFF3 reserves the capitalised names), and the name of the
#: normalised copy. Its value (``PRIMARY``, ``COMPLEX`` ...) is geneML's own classification of the transcript variant.
TRANSCRIPT_VARIANT_ATTRIBUTE = "TranscriptVariant"
TRANSCRIPT_VARIANT_NORMALISED = "transcript_variant"

#: The names of the files of a run, under ``raw/geneml/`` (the log is named by geneML after its ``-o`` file).
RAW_GFF3 = "geneml.gff3"
RAW_PROTEINS = "geneml.faa"
RAW_TRANSCRIPTS = "geneml.fna"
RAW_LOG = "geneml.log"

#: The three ways geneML's score threshold is decided (``parse_geneml_log``), and the words the run record uses for them.
THRESHOLD_DYNAMIC = "dynamic"
THRESHOLD_FALLBACK = "fallback"
THRESHOLD_FIXED = "fixed"


def threshold_label(mode: str, value: float) -> str:
    """The words of a threshold mode: ``dynamic``, ``fallback 0.5 (no bimodal scores)`` or ``fixed 0.5 (<100 kb)``."""
    if mode == THRESHOLD_DYNAMIC:
        return THRESHOLD_DYNAMIC
    if mode == THRESHOLD_FALLBACK:
        return f"fallback {value:g} (no bimodal scores)"
    if mode == THRESHOLD_FIXED:
        return f"fixed {value:g} (<100 kb)"
    raise ValueError(f"unknown geneML threshold mode {mode!r}")


# A line of geneML's log: ``<LEVEL>   <dd/mm HH:MM:SS>   <message>``; a message can continue on the lines that follow (the parameters).
_LOG_LINE = re.compile(r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+\d\d/\d\d \d\d:\d\d:\d\d {3}(.*)$")
_VERSION = re.compile(r"^Running geneML version (\S+)$")
# The five messages that state which threshold the run used (geneml/pipeline.py and geneml/produce_genes.py at 1.3.2).
_FIXED = re.compile(r"^Input sequence is too small \((\d+) bp\) for dynamic scoring\. Using fixed threshold of ([0-9.]+) instead\.")
_DYNAMIC = re.compile(r"^Dynamic threshold calculated: ([0-9.]+) \(based on (\d+) gene loci\)$")
_FEW_LOCI = re.compile(r"^Insufficient gene loci \((\d+)\) for dynamic scoring, using fallback threshold of ([0-9.]+)$")
_NO_PEAKS = re.compile(
    r"^No clear multimodal distribution found \(peaks: (\d+), valleys: (\d+)\), using fallback threshold of ([0-9.]+)$"
)
_NO_VALLEY = re.compile(
    r"^No local minimum found between the two most prominent peaks in range \[([0-9.]+), ([0-9.]+)\], "
    r"using fallback threshold of ([0-9.]+)$"
)
_FINISHED = re.compile(r"^Finished processing .+, [0-9.]+MB, in [0-9.]+ minutes$")
_TRANSCRIPTS = re.compile(r"^Total predicted transcripts: (\d+)$")
_GENES = re.compile(r"^Total predicted genes: (\d+) ")
_SECTION = re.compile(r"^\[([a-z_]+)\]$")
_SETTING = re.compile(r"^\s+([a-z_]+) = (.*)$")


@dataclass(frozen=True)
class GenemlLog:
    """What geneML's own log says about a run (``<output>.log``, written by ``-o``): the version that ran, the parameters it printed, the
    threshold it applied and the counts it reported.

    ``threshold_mode`` is ``dynamic``, ``fallback`` or ``fixed`` and ``threshold_value`` the score a transcript had to reach;
    ``threshold_gene_loci`` the number of loci the dynamic threshold was computed from (or found too few), ``threshold_fallback_reason``
    why a fallback was used (``insufficient_gene_loci``, ``no_multimodal_distribution``, ``no_valley_in_range``) and ``threshold_line``
    the log message the facts were read from, verbatim. ``transcripts`` and ``genes`` are geneML's own totals (``None``: not in the log).
    """

    version: str
    parameters: Mapping[str, Mapping[str, str]]
    threshold_mode: str
    threshold_value: float
    threshold_gene_loci: int | None
    threshold_fallback_reason: str | None
    threshold_line: str
    transcripts: int | None
    genes: int | None
    warnings: tuple[str, ...] = field(default=())

    @property
    def label(self) -> str:
        return threshold_label(self.threshold_mode, self.threshold_value)


def parse_geneml_log(text: str) -> GenemlLog:
    """Read geneML's log. The version, one threshold statement and the finished run are required: a log that lacks them is a
    :class:`PredictorError` (the output of a run FunSuite cannot account for is not used), never a guess.

    Exactly one of the five threshold messages must be present (geneML 1.3.2 prints one for every run): the fixed threshold of an input under
    100,000 bp, the dynamic threshold, or one of the three reasons for the fallback.
    """
    messages: list[tuple[str, str]] = []
    for line in text.splitlines():
        found = _LOG_LINE.match(line)
        if found:
            messages.append((found.group(1), found.group(2)))
        elif messages:  # the continuation of the previous message (the parameter block)
            level, message = messages[-1]
            messages[-1] = (level, message + "\n" + line)

    version: str | None = None
    parameters: dict[str, dict[str, str]] = {}
    statements: list[tuple[str, float, int | None, str | None, str]] = []
    transcripts = genes = None
    finished = False
    warnings: list[str] = []
    for level, message in messages:
        head = message.splitlines()[0] if message else ""
        if level in ("WARNING", "ERROR", "CRITICAL"):
            warnings.append(head)
        if (match := _VERSION.match(head)) and version is None:
            version = match.group(1)
        elif head == "Parameters:":
            section = None
            for line in message.splitlines()[1:]:
                if (matched := _SECTION.match(line.strip())) and not line.startswith(" "):
                    section = matched.group(1)
                    parameters[section] = {}
                elif section and (setting := _SETTING.match(line)):
                    parameters[section][setting.group(1)] = setting.group(2).strip()
        elif match := _FIXED.match(head):
            statements.append((THRESHOLD_FIXED, float(match.group(2)), None, None, head))
        elif match := _DYNAMIC.match(head):
            statements.append((THRESHOLD_DYNAMIC, float(match.group(1)), int(match.group(2)), None, head))
        elif match := _FEW_LOCI.match(head):
            statements.append((THRESHOLD_FALLBACK, float(match.group(2)), int(match.group(1)), "insufficient_gene_loci", head))
        elif match := _NO_PEAKS.match(head):
            statements.append((THRESHOLD_FALLBACK, float(match.group(3)), None, "no_multimodal_distribution", head))
        elif match := _NO_VALLEY.match(head):
            statements.append((THRESHOLD_FALLBACK, float(match.group(3)), None, "no_valley_in_range", head))
        elif match := _TRANSCRIPTS.match(head):
            transcripts = int(match.group(1))
        elif match := _GENES.match(head):
            genes = int(match.group(1))
        elif _FINISHED.match(head):
            finished = True

    if version is None:
        raise PredictorError("geneML's log does not say which version ran ('Running geneML version ...'): its output cannot be accounted for")
    if len(statements) != 1:
        raise PredictorError(
            f"geneML's log states {len(statements)} score thresholds where exactly one is expected "
            f"(fixed under 100 kb, dynamic, or a fallback): its output cannot be accounted for"
        )
    if not finished:
        raise PredictorError("geneML's log does not end with 'Finished processing': the run did not complete")
    mode, value, loci, reason, line = statements[0]
    return GenemlLog(
        version=version,
        parameters=parameters,
        threshold_mode=mode,
        threshold_value=value,
        threshold_gene_loci=loci,
        threshold_fallback_reason=reason,
        threshold_line=line,
        transcripts=transcripts,
        genes=genes,
        warnings=tuple(warnings),
    )


def geneml_command(bin_dir: Path, sequence: Path, raw: Path, cpus: int) -> list[str]:
    """``geneml <sequence> -o <raw>/geneml.gff3 -p <raw>/geneml.faa -g <raw>/geneml.fna -c <cpus>``: every option FunSuite passes.

    Nothing else is passed, so every threshold, the context length and the transcript limit are geneML's defaults, and the run is the one
    benchmark v1 measured. The model is geneML's own (``-m`` is never passed).
    """
    return [
        str(bin_dir / "geneml"),
        str(sequence),
        "-o",
        str(raw / RAW_GFF3),
        "-p",
        str(raw / RAW_PROTEINS),
        "-g",
        str(raw / RAW_TRANSCRIPTS),
        "-c",
        str(cpus),
    ]


def run_geneml(
    guard: GuardResult,
    output_dir: Path,
    *,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> PredictorResult:
    """Run geneML on the guard's sequence and leave the layout of :mod:`.runner` in ``output_dir``.

    ``cpus`` is geneML's ``-c`` (and every library thread pool of its process); ``limit`` bounds the process; ``required`` marks the run as one
    the strategy cannot do without. The result is ``answered`` with the candidates (every transcript geneML wrote; zero candidates is an
    answer) or ``failed`` with the reason: the time limit, a non-zero exit, a log or a GFF3 FunSuite cannot account for, a transcript outside the
    input sequence. The environment and the model are not downloaded or repaired: a missing environment is a failed run naming
    ``funsuite setup --tools geneml``.
    """
    label, method = GENEML_TOOL, geneml_method()
    raw = raw_directory(output_dir, TOOL)
    python = geneml_env_python()
    argv: list[str] = []
    parameters: dict[str, Any] = {}
    identity: dict[str, Any] = {"method": method, "commit": GENEML_COMMIT, "model_name": Path(GENEML_MODEL_RELATIVE).name}
    elapsed: float | None = None
    try:
        if python is None or not (python.parent / "geneml").is_file():
            raise PredictorError(
                f"The geneML helper environment is not usable ({python.parent / 'geneml' if python else GENEML_ENV_VAR} is missing): {HELPER_ENV_HINT}."
                f"{unset_variable_note(GENEML_ENV_VAR)}"
            )
        model = geneml_model_path(python)
        if model is None or not model.is_file():
            raise PredictorError(f"geneML's model is not in the helper environment {python.parent.parent}: {HELPER_ENV_HINT}.")
        model_sha = sha256_of(model)
        identity["model_sha256"] = model_sha
        if model_sha != GENEML_MODEL[1]:
            raise PredictorError(
                f"geneML's model {model} has sha256 {model_sha[:12]}..., not the pinned {GENEML_MODEL[1][:12]}...: {HELPER_ENV_HINT}."
            )

        clear_previous_run(output_dir, TOOL)
        sequence = write_guarded_sequence(guard, output_dir)
        raw.mkdir(parents=True, exist_ok=True)
        argv = geneml_command(python.parent, sequence, raw, cpus)
        elapsed = run_predictor_process(
            argv, limit=limit, env=predictor_environment(python.parent, cpus), cwd=raw, console=raw / CONSOLE_FILE
        )

        log = parse_geneml_log((raw / RAW_LOG).read_text(encoding="utf-8", errors="replace"))
        identity["version"] = log.version
        if log.version != GENEML_VERSION:
            raise PredictorError(f"geneML {log.version} ran, but {GENEML_VERSION} is pinned: {HELPER_ENV_HINT}.")
        parameters = {
            "threshold_mode": log.threshold_mode,
            "threshold_label": log.label,
            "threshold_value": log.threshold_value,
            "threshold_gene_loci": log.threshold_gene_loci,
            "threshold_fallback_reason": log.threshold_fallback_reason,
            "threshold_log_line": log.threshold_line,
            "input_length_bp": guard.length,
            "context_length": _as_int(log.parameters.get("model", {}).get("context_length")),
            "min_gene_score_setting": log.parameters.get("thresholds", {}).get("min_gene_score"),
            "dynamic_scoring_setting": log.parameters.get("thresholds", {}).get("dynamic_scoring"),
            "max_transcripts": _as_int(log.parameters.get("gene_calling", {}).get("max_transcripts")),
        }

        normalised = candidates_directory(output_dir) / f"{TOOL}.gff3"
        if (raw / RAW_GFF3).is_file():
            result_gff = normalise_gff3(
                raw / RAW_GFF3, normalised, rename={TRANSCRIPT_VARIANT_ATTRIBUTE: TRANSCRIPT_VARIANT_NORMALISED}, tool=GENEML_TOOL
            )
            models = read_gff3_gene_models(normalised)
            candidates = candidates_from_models(
                models,
                tool=TOOL,
                method=method,
                seqid=guard.record_id or "",
                length=guard.length or 0,
                source=normalised,
                scores=result_gff.scores,
                proteins=read_fasta(raw / RAW_PROTEINS) if (raw / RAW_PROTEINS).is_file() else {},
                keep_attributes=(TRANSCRIPT_VARIANT_NORMALISED,),
            )
            genes = gene_line_count(models)
            renamed, shared = result_gff.renamed_attributes, result_gff.shared_cds_ids
        elif (log.transcripts, log.genes) == (0, 0):
            # geneML writes no output file at all for a sequence in which it finds no gene (checked on a poly-A input): that is its answer
            candidates, genes, renamed, shared = [], 0, 0, 0
        else:
            raise PredictorError(f"geneML wrote no GFF3 ({raw / RAW_GFF3}) although its log reports {log.transcripts} transcripts in {log.genes} genes")
        if (log.transcripts, log.genes) != (len(candidates), genes):
            raise PredictorError(
                f"geneML's log reports {log.transcripts} transcripts in {log.genes} genes, but its GFF3 holds {len(candidates)} "
                f"transcripts in {genes} genes: the output cannot be accounted for"
            )
        parameters.update(
            {
                "transcripts": len(candidates),
                "genes": genes,
                "normalisation": {
                    "method": "funsuite-heuristic:gene-prediction-gff3-normalise",
                    "renamed_attributes": renamed,
                    "cds_lines_given_a_transcript_id": shared,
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
            version=log.version,
            commit=GENEML_COMMIT,
            model_name=identity["model_name"],
            model_sha256=model_sha,
            argv=argv,
            parameters=parameters,
            genes_called=genes,
            wall_time_s=round(elapsed, 3),
            raw_dir=f"raw/{TOOL}",
            note=f"{genes} gene model(s) proposed in {len(candidates)} transcript(s); score threshold {log.label} ({log.threshold_value:g})",
        )
        files = {
            "sequence": sequence,
            "raw_gff3": raw / RAW_GFF3,
            "raw_proteins": raw / RAW_PROTEINS,
            "raw_transcripts": raw / RAW_TRANSCRIPTS,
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
            commit=GENEML_COMMIT,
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


def _as_int(value: str | None) -> int | None:
    try:
        return None if value is None else int(value)
    except ValueError:
        return None
