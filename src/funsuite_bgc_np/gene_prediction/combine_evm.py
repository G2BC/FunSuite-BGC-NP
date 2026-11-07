"""EVidenceModeler as the consensus of Gene Prediction's strategy ``combined_evm`` (T559, T561 N6 and N7, ``docs/gene_prediction.md`` §4.11).

EVidenceModeler 2.1.0 (Haas et al., *Genome Biology* 9:R7, 2008, doi:10.1186/gb-2008-9-1-r7; ``EVidenceModeler/EVidenceModeler``, tag ``EVidenceModeler-v2.1.0`` = commit
``8eb4fec90f1c01c8e8f97ebb0e745bd9832634fa``; BSD-3-Clause) builds weighted consensus gene models from ab initio predictions and protein alignments. It runs as its own set of
Perl programs in the ``funsuite-evm`` helper environment (``workflow/envs/evm.yaml``: bioconda's ``evidencemodeler`` 2.1.0 with perl); it is never imported and nothing is
downloaded at run time.

**The inputs** (the formats are the EVM wiki's and ``testing/`` of the tag, read at the release):

* ``gene_predictions.gff3``: the five predictors' gate-kept models as EVM's gene GFF3 (``gene``, ``mRNA``, ``exon`` and ``CDS`` with ``ID`` / ``Parent``), column 2 the predictor's
  id, which is the evidence type the weights file names;
* ``protein_alignments.gff3``: the two protein tracks Gene Prediction already wrote, MetaEuk's predictions (``evidence/metaeuk_protein_alignments.gff3``, type ``metaeuk_protAln``, T563) and
  miniprot's intact alignments (``evidence/miniprot_protein_alignments.gff3``, type ``miniprot_protAln``, T558), concatenated;
* ``weights.txt`` (T561 N6, decided 2026-10-29): ``ABINITIO_PREDICTION`` for each predictor with the gene-level precision of benchmark v1 as its weight, and ``PROTEIN`` for each
  protein track with the highest of those weights (``TOOL_DEFAULTS["gene_prediction"]["combined"]["evm"]``).

**The run.** The ``EVidenceModeler`` driver of 2.1.0 is a sequence of the programs of ``EvmUtils/`` followed by ParaFly; FunSuite runs the same programs with the same
arguments, one by one (partition the inputs, write the command list, run the list, recombine the partial outputs, convert to GFF3), and runs the command list with
``xargs -P`` where the driver runs ParaFly. The reason: the driver starts ``plugins/ParaFly/bin/ParaFly`` of the package, which in the osx-arm64 build of bioconda is a Linux ELF
executable (``cannot execute binary file``), while the same package also ships a native ``bin/ParaFly``. ParaFly only runs the listed commands, so its replacement cannot change a
result; the unit-tier test and the integration test of this module compare the output with a serial ``sh`` run and, where the package's ParaFly runs, with ParaFly's, and they are
byte-identical (checked on EVM's own example, on 1 and 4 workers).

**The output** is EVM's ``evm.out.gff3`` of every partition, read in partition order (``raw/evm/evm.gff3``): each ``mRNA`` is a candidate model of the tool ``evm``
(``upstream:evidencemodeler@2.1.0``). EVM's models are new models, not copies of a predictor's: the strategy runs them through the intact-model gate like every candidate.

Coordinates are 1-based inclusive, strand ``1`` / ``-1``; EVM's GFF3 is 1-based inclusive with ``+`` / ``-``.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..consolidation.genome_io import read_gff3_gene_models
from ..consolidation.models import GenePredictorRun, StepStatusReason, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import env_bin_dir, env_prefix, tool_subprocess_env, unset_variable_note
from .candidates import CandidateError, GeneCandidate, candidates_from_models, gene_line_count, normalise_gff3
from .gate import GateModel, implied_phases
from .runner import PredictorError, predictor_environment, raw_directory

#: The ``funsuite setup`` tool, the tool id of the run record and of the candidates, and the name in ``method``.
TOOL = "evm"
TOOL_NAME = "EVidenceModeler"
METHOD_TOOL = "evidencemodeler"
BINARY = "EVidenceModeler"
EVM_ENV_VAR = "FUNSUITE_EVM_ENV"
EVM_ENV_FILE = "workflow/envs/evm.yaml"
EVM_ENV_NAME = "funsuite-evm"

EVM_VERSION = "2.1.0"
EVM_TAG = "EVidenceModeler-v2.1.0"
EVM_COMMIT = "8eb4fec90f1c01c8e8f97ebb0e745bd9832634fa"
EVM_REPO_URL = "https://github.com/EVidenceModeler/EVidenceModeler"
EVM_LICENCE = "BSD-3-Clause (LICENSE.txt of the release)"
EVM_PAPER = "Haas BJ, Salzberg SL, Zhu W, et al. Automated eukaryotic gene structure annotation using EVidenceModeler and the Program to Assemble Spliced Alignments. Genome Biology 9:R7 (2008), doi:10.1186/gb-2008-9-1-r7"

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {EVM_ENV_FILE} (conda env '{EVM_ENV_NAME}') and stores {EVM_ENV_VAR} in the funsuite environments; "
    f"otherwise point {EVM_ENV_VAR} at that environment's prefix or bin/ directory; nothing is installed at run time"
)

#: The sample id EVM names its files with, and the files of a run under ``raw/evm/``.
SAMPLE_ID = "evm"
GENE_PREDICTIONS_FILE = "gene_predictions.gff3"
PROTEIN_ALIGNMENTS_FILE = "protein_alignments.gff3"
WEIGHTS_FILE = "weights.txt"
COMMANDS_FILE = f"{SAMPLE_ID}.partitions.evm_cmds"
LISTING_FILE = f"{SAMPLE_ID}.partitions.listing"
PARTITIONS_DIRECTORY = f"{SAMPLE_ID}.partitions"
OUTPUT_FILE = "evm.gff3"
CONSOLE_FILE = "console.txt"
#: The name EVM gives the partition outputs.
PARTITION_OUTPUT = "evm.out"


class EvmError(RuntimeError):
    """EVidenceModeler could not run, or wrote something FunSuite cannot use."""


def evm_method() -> str:
    """``upstream:evidencemodeler@2.1.0``: the provenance label of every value EVM gave."""
    return upstream_method(METHOD_TOOL, EVM_VERSION)


def settings() -> dict[str, Any]:
    """``TOOL_DEFAULTS["gene_prediction"]["combined"]["evm"]``."""
    return TOOL_DEFAULTS["gene_prediction"]["combined"]["evm"]


# ---------------------------------------------------------------------------------------------
# The helper environment and the pre-flight
# ---------------------------------------------------------------------------------------------


def evm_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_EVM_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(EVM_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, ``EVidenceModeler``, ``EvmUtils/`` or ``perl`` missing from its ``bin/``, or no ``xargs`` on the host."""
    bin_dir = evm_env_bin()
    if bin_dir is None:
        return f"The EVidenceModeler environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(EVM_ENV_VAR)}"
    for name, kind in ((BINARY, "file"), ("perl", "file"), ("EvmUtils", "dir")):
        path = bin_dir / name
        ok = path.is_dir() if kind == "dir" else (path.is_file() and os.access(path, os.X_OK))
        if not ok:
            return f"{EVM_ENV_VAR} names {bin_dir}, which lacks '{name}': {HELPER_ENV_HINT}."
    if shutil.which("xargs") is None:
        return "xargs is not on the PATH of this host; Gene Prediction runs EVidenceModeler's command list with 'xargs -P' (docs/gene_prediction.md §4.11)"
    return None


def installed_version() -> str | None:
    """The version of the ``evidencemodeler`` conda package installed in the helper env, read from its ``conda-meta`` record (``None``: no such record)."""
    prefix = env_prefix(EVM_ENV_VAR)
    if prefix is None:
        return None
    for record in sorted((prefix / "conda-meta").glob("evidencemodeler-*.json")):
        try:
            data = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("name") == "evidencemodeler":
            return str(data.get("version"))
    return None


def check_evm_health() -> dict[str, Any]:
    """Health record of the ``evm`` tool id (the ``check_tool_health`` shape): the helper env, the driver, ``EvmUtils/`` and ``perl``, the pinned version of the installed package
    and the version the driver prints (``EVidenceModeler --version``). Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    bin_dir = evm_env_bin()
    assert bin_dir is not None
    version = installed_version()
    status["version"] = version
    if version != EVM_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"{EVM_ENV_VAR} holds evidencemodeler {version or 'with no conda-meta record'}, but {EVM_VERSION} is pinned. Recreate the environment from {EVM_ENV_FILE}; nothing is installed at run time."
        )
        return status
    try:
        result = run_process(
            [str(bin_dir / BINARY), "--version"],
            limit=TimeLimit.probe(f"'EVidenceModeler --version' of {bin_dir}"),
            capture_output=True,
            text=True,
            check=False,
            env=tool_subprocess_env(bin_dir),
        )
    except (OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(f"'EVidenceModeler --version' could not run: {exc}")
        return status
    printed = ((result.stdout or "") + (result.stderr or "")).strip()
    if result.returncode != 0 or EVM_TAG not in printed:
        status["ready"] = False
        status["errors"].append(f"'EVidenceModeler --version' printed {printed[-200:]!r} (exit {result.returncode}), not {EVM_TAG}")
    return status


# ---------------------------------------------------------------------------------------------
# The inputs
# ---------------------------------------------------------------------------------------------


def gene_predictions_gff3(models_by_tool: Mapping[str, Sequence[GateModel]], seqid: str) -> str:
    """EVM's gene-prediction GFF3 (module docstring) of the predictors' models: a ``gene``, an ``mRNA``, and an ``exon`` and a ``CDS`` for each part, ``ID`` and ``Parent`` linking
    them, column 2 the predictor's id; the parts ascending, the ``CDS`` phase the one the model implies."""
    lines: list[str] = []
    for tool, models in models_by_tool.items():
        ordered = sorted(models, key=lambda m: (m.start, m.end, m.strand, m.candidate.candidate_id))
        for number, model in enumerate(ordered, start=1):
            strand = "+" if model.strand == 1 else "-"
            gene, mrna = f"{tool}.g{number}", f"{tool}.m{number}"
            transcript_order = list(model.segments) if model.strand == 1 else list(reversed(model.segments))
            phases = dict(zip(transcript_order, implied_phases([end - start + 1 for start, end in transcript_order], model.codon_start - 1), strict=True))

            def row(feature: str, start: int, end: int, phase: str, attributes: str, _tool: str = tool, _strand: str = strand) -> str:
                return "\t".join([seqid, _tool, feature, str(start), str(end), ".", _strand, phase, attributes])

            lines.append(row("gene", model.start, model.end, ".", f"ID={gene};Name={tool}%20model%20{number}"))
            lines.append(row("mRNA", model.start, model.end, ".", f"ID={mrna};Parent={gene}"))
            for index, (start, end) in enumerate(model.segments, start=1):
                lines.append(row("exon", start, end, ".", f"ID={mrna}.e{index};Parent={mrna}"))
                lines.append(row("CDS", start, end, str(phases[(start, end)]), f"ID=cds_of_{mrna};Parent={mrna}"))
    return "".join(line + "\n" for line in lines)


def protein_alignments_text(tracks: Sequence[Path]) -> str:
    """The protein-alignment GFF3 of EVM: the tracks' lines (their ``##gff-version`` headers dropped) one after the other, in the order given."""
    lines = []
    for track in tracks:
        for line in track.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                lines.append(line)
    return "".join(line + "\n" for line in lines)


def protein_sources(text: str) -> list[str]:
    """The evidence types (column 2) of a protein-alignment GFF3, in order of first appearance."""
    found: list[str] = []
    for line in text.splitlines():
        columns = line.split("\t")
        if len(columns) >= 9 and columns[1] not in found:
            found.append(columns[1])
    return found


def weights_text(tools: Sequence[str], protein_types: Sequence[str]) -> str:
    """EVM's weights file (T561 N6): ``ABINITIO_PREDICTION`` for each predictor in ``tools`` and ``PROTEIN`` for each evidence type of the protein tracks, tab-separated, with the
    weights of ``TOOL_DEFAULTS``. A predictor without a configured weight is a :class:`EvmError` (a tool is never silently given a weight)."""
    values = settings()
    rows = []
    for tool in tools:
        if tool not in values["weights"]:
            raise EvmError(f"no EVidenceModeler weight is configured for the predictor {tool!r} (TOOL_DEFAULTS['gene_prediction']['combined']['evm']['weights'])")
        rows.append(f"ABINITIO_PREDICTION\t{tool}\t{values['weights'][tool]}")
    for evidence_type in protein_types:
        rows.append(f"PROTEIN\t{evidence_type}\t{values['protein_weight']}")
    return "".join(row + "\n" for row in rows)


# ---------------------------------------------------------------------------------------------
# The commands
# ---------------------------------------------------------------------------------------------


def evm_utils(bin_dir: Path, name: str) -> str:
    return str(bin_dir / "EvmUtils" / name)


def partition_command(bin_dir: Path, genome: Path, with_protein: bool) -> list[str]:
    """``partition_EVM_inputs.pl`` with the arguments the driver of 2.1.0 gives it."""
    params = settings()
    command = [
        evm_utils(bin_dir, "partition_EVM_inputs.pl"),
        "--partition_dir", PARTITIONS_DIRECTORY,
        "--genome", str(genome),
        "--gene_predictions", GENE_PREDICTIONS_FILE,
    ]  # fmt: skip
    if with_protein:
        command += ["--protein_alignments", PROTEIN_ALIGNMENTS_FILE]
    command += ["--segmentSize", str(params["segment_size"]), "--overlapSize", str(params["overlap_size"]), "--partition_listing", LISTING_FILE]
    return command


def write_commands_command(bin_dir: Path, genome: Path, with_protein: bool, weights: Path | None = None) -> list[str]:
    """``write_EVM_commands.pl`` with the arguments the driver gives it (its standard output is the command list). ``--weights`` must be a full path ("weights file weights.txt must
    be specified by the full path": found by the first real run, 2026-10-30; the driver absolutises it)."""
    command = [
        evm_utils(bin_dir, "write_EVM_commands.pl"),
        "--genome", str(genome),
        "--weights", str((weights or Path(WEIGHTS_FILE)).resolve()),
        "--gene_predictions", GENE_PREDICTIONS_FILE,
    ]  # fmt: skip
    if with_protein:
        command += ["--protein_alignments", PROTEIN_ALIGNMENTS_FILE]
    command += ["--min_intron_length", str(TOOL_DEFAULTS["gene_prediction"]["gate"]["min_intron_nt"])]
    command += ["--terminal_intergenic_re_search", "10000", "--output_file_name", PARTITION_OUTPUT, "--partitions", LISTING_FILE]
    return command


def run_commands_command(cpus: int) -> list[str]:
    """The command list run with ``xargs -P`` (module docstring): each line of ``evm.partitions.evm_cmds`` is a shell command, run by its own ``sh -c``."""
    script = f"tr '\\n' '\\0' < {shlex.quote(COMMANDS_FILE)} | xargs -0 -n 1 -P {int(cpus)} sh -c"
    return ["sh", "-c", script]


def recombine_command(bin_dir: Path) -> list[str]:
    return [evm_utils(bin_dir, "recombine_EVM_partial_outputs.pl"), "--partitions", LISTING_FILE, "--output_file_name", PARTITION_OUTPUT]


def convert_command(bin_dir: Path, genome: Path) -> list[str]:
    return [evm_utils(bin_dir, "convert_EVM_outputs_to_GFF3.pl"), "--partitions", LISTING_FILE, "--output", PARTITION_OUTPUT, "--genome", str(genome)]


def read_listing(path: Path) -> list[Path]:
    """The partition directories of ``evm.partitions.listing`` (``contig  directory  strand-info``), in file order."""
    directories = []
    for line in path.read_text(encoding="utf-8").splitlines():
        columns = line.split("\t")
        if len(columns) >= 2 and columns[1].strip():
            directories.append(Path(columns[1].strip()))
    return directories


def collect_output(work: Path, destination: Path) -> int:
    """Write ``destination`` from the ``evm.out.gff3`` of every partition, in listing order; returns how many partition files were read. A partition whose file is missing is an :class:`EvmError`."""
    parts = []
    for directory in read_listing(work / LISTING_FILE):
        file = work / directory / f"{PARTITION_OUTPUT}.gff3"
        if not file.is_file():
            raise EvmError(f"EVidenceModeler wrote no {file.relative_to(work)} for the partition {directory}")
        parts.append(file.read_text(encoding="utf-8"))
    destination.write_text("".join(parts), encoding="utf-8")
    return len(parts)


# ---------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EvmResult:
    """What one EVM run left: its run record (role ``consensus``), the models it made as candidates of the tool ``evm`` and the files."""

    run: GenePredictorRun
    candidates: tuple[GeneCandidate, ...] = ()
    files: Mapping[str, Path] = field(default_factory=dict)

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        return "; ".join(item.reason or "" for item in self.run.reasons)


def _run_step(name: str, command: Sequence[str], *, limit: TimeLimit, env: Mapping[str, str], cwd: Path, console: Path, stdout: Path | None = None) -> float:
    """Run one command of the sequence in ``cwd`` (its standard error and, unless ``stdout`` is a file, its output appended to ``console``); returns the seconds."""
    started = time.monotonic()
    with open(console, "ab") as log:
        log.write(f"$ {' '.join(shlex.quote(str(part)) for part in command)}\n".encode())
        log.flush()
        try:
            if stdout is not None:
                with open(stdout, "wb") as out:
                    result = run_process(list(command), limit=limit, stdout=out, stderr=log, cwd=cwd, env=dict(env), check=False)
            else:
                result = run_process(list(command), limit=limit, stdout=log, stderr=subprocess.STDOUT, cwd=cwd, env=dict(env), check=False)
        except ToolTimeoutError as exc:
            raise PredictorError(str(exc)) from exc
        except OSError as exc:
            raise PredictorError(f"{command[0]} could not be started: {exc}") from exc
    if result.returncode != 0:
        tail = "\n".join(console.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-12:])
        raise PredictorError(f"EVidenceModeler's step {name} ({Path(str(command[0])).name}) exited with status {result.returncode}. The last lines of the console:\n{tail}")
    return time.monotonic() - started


def run_evm(
    models_by_tool: Mapping[str, Sequence[GateModel]],
    protein_tracks: Sequence[Path],
    *,
    sequence_file: Path,
    seqid: str,
    length: int,
    output_dir: Path,
    cpus: int,
    limit: TimeLimit,
    required: bool = True,
) -> EvmResult:
    """Run EVidenceModeler 2.1.0 on the predictors' gate-kept models and the protein tracks (module docstring) and leave its files in ``raw/evm/`` of ``output_dir``.

    ``sequence_file`` is the guarded FASTA (``input/<id>.fa``). A failure the tool or its output explains is a ``failed`` run record, never an exception (a programming error
    still propagates).
    """
    method = evm_method()
    work = raw_directory(output_dir, TOOL)
    params = {key: value for key, value in settings().items() if key not in ("version", "commit")}
    parameters: dict[str, Any] = {"config": params, "command_list_runner": f"xargs -P {cpus}", "driver": "the programs of EvmUtils/ one by one (module docstring)"}
    commands: dict[str, list[str]] = {}
    started = time.monotonic()
    try:
        problem = env_problem()
        if problem:
            raise PredictorError(problem)
        bin_dir = evm_env_bin()
        assert bin_dir is not None
        if not any(models_by_tool.values()):
            raise PredictorError("no predictor gave a gate-kept model: there is nothing for EVidenceModeler to combine")
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True, exist_ok=True)
        (work / GENE_PREDICTIONS_FILE).write_text(gene_predictions_gff3(models_by_tool, seqid), encoding="utf-8")
        protein_text = protein_alignments_text([track for track in protein_tracks if track.is_file()])
        with_protein = bool(protein_text)
        if with_protein:
            (work / PROTEIN_ALIGNMENTS_FILE).write_text(protein_text, encoding="utf-8")
        types = protein_sources(protein_text)
        tools = [tool for tool, models in models_by_tool.items() if models]
        (work / WEIGHTS_FILE).write_text(weights_text(tools, types), encoding="utf-8")
        parameters["gene_sets"] = {tool: len(models_by_tool[tool]) for tool in tools}
        parameters["protein_evidence_types"] = types
        parameters["weights"] = {"ABINITIO_PREDICTION": {tool: settings()["weights"][tool] for tool in tools}, "PROTEIN": {kind: settings()["protein_weight"] for kind in types}}
        genome = sequence_file.resolve()
        commands = {
            "partition": partition_command(bin_dir, genome, with_protein),
            "write_commands": write_commands_command(bin_dir, genome, with_protein, work / WEIGHTS_FILE),
            "run_commands": run_commands_command(cpus),
            "recombine": recombine_command(bin_dir),
            "convert": convert_command(bin_dir, genome),
        }
        parameters["commands"] = commands
        env = predictor_environment(bin_dir, cpus)
        console = work / CONSOLE_FILE
        console.write_text("", encoding="utf-8")
        times: dict[str, float] = {}
        times["partition"] = _run_step("partition", commands["partition"], limit=limit, env=env, cwd=work, console=console)
        times["write_commands"] = _run_step("write_commands", commands["write_commands"], limit=limit, env=env, cwd=work, console=console, stdout=work / COMMANDS_FILE)
        times["run_commands"] = _run_step("run_commands", commands["run_commands"], limit=limit, env=env, cwd=work, console=console)
        times["recombine"] = _run_step("recombine", commands["recombine"], limit=limit, env=env, cwd=work, console=console)
        times["convert"] = _run_step("convert", commands["convert"], limit=limit, env=env, cwd=work, console=console)
        parameters["step_wall_time_s"] = {name: round(seconds, 3) for name, seconds in times.items()}
        output = work / OUTPUT_FILE
        partitions = collect_output(work, output)
        parameters["partitions"] = partitions
        normalised = work / "evm.normalised.gff3"
        normalise_gff3(output, normalised, tool=TOOL_NAME)
        gene_models = read_gff3_gene_models(normalised)
        candidates = candidates_from_models(gene_models, tool=TOOL, method=method, seqid=seqid, length=length, source=output)
        parameters["genes"] = gene_line_count(gene_models)
        parameters["models"] = len(candidates)
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="consensus",
            state="answered",
            required=required,
            method=method,
            version=EVM_VERSION,
            commit=EVM_COMMIT,
            argv=commands["partition"],
            parameters=parameters,
            genes_called=len(candidates),
            wall_time_s=round(time.monotonic() - started, 3),
            raw_dir=f"raw/{TOOL}",
            note=(
                f"{len(candidates)} consensus model(s) from {sum(parameters['gene_sets'].values())} gate-kept model(s) of {len(tools)} predictor(s) and "
                f"{len(types)} protein-alignment track(s) in {partitions} partition(s); the models still go through the intact-model gate"
            ),
        )
        files = {
            "gene_predictions": work / GENE_PREDICTIONS_FILE,
            "protein_alignments": work / PROTEIN_ALIGNMENTS_FILE,
            "weights": work / WEIGHTS_FILE,
            "commands": work / COMMANDS_FILE,
            "gff3": output,
            "console": console,
        }
        return EvmResult(run=run, candidates=tuple(candidates), files={k: v for k, v in files.items() if v.exists()})
    except (PredictorError, EvmError, CandidateError) as exc:
        run = GenePredictorRun(
            tool=TOOL,
            label=TOOL_NAME,
            role="consensus",
            state="failed",
            required=required,
            reasons=[StepStatusReason(reason=str(exc), count=1)],
            method=method,
            version=EVM_VERSION,
            commit=EVM_COMMIT,
            argv=commands.get("partition", []),
            parameters=parameters,
            wall_time_s=round(time.monotonic() - started, 3),
            raw_dir=f"raw/{TOOL}" if work.exists() else None,
        )
        return EvmResult(run=run)
