"""The shape of a Gene Prediction predictor runner: what geneML (T549) and Tiberius (T550) share (``docs/gene_prediction.md`` §4.2).

A predictor runs **as its own process** in its helper environment (never imported: geneML is GPL-3.0), on the guard's single
uppercased sequence, under the step's time limit, and leaves this layout in the step's output directory::

    input/<record id>.fa            the guard's sequence (Tiberius also reads input/<record id>.fa.gz)
    raw/<tool>/                     the tool's own files, unchanged, and console.txt (its standard output and error)
    candidates/<tool>.gff3          the normalised copy of its GFF3 (candidates.py)
    candidates/<tool>.tsv           one row per transcript the tool proposed
    candidates/<tool>.run.json      the run record (GenePredictorRun) and the counts

A runner is a function ``run_<tool>(guard, output_dir, *, cpus, limit, required) -> PredictorResult`` and the same function serves the
standalone command, the single-predictor strategy and, later, the combination (T559). It does not raise for a run that failed in a way
the tool or its output explains: the result then holds a ``failed`` run record with the reason (a timeout, a non-zero exit, output that
is not gene models), so a strategy can record the failure and go on; a programming error propagates.

``method`` of everything the tool gave is ``upstream:<tool>@<version>``; the run record is the report's :class:`GenePredictorRun`
(``consolidation.models``), the same object ``gene_prediction.json`` holds from T551 on.
"""

from __future__ import annotations

import gzip
import json
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..consolidation.models import GenePredictorRun, StepStatusReason
from ..defaults import thread_environment
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import tool_subprocess_env
from .candidates import GeneCandidate, write_candidates_tsv
from .input_guard import GuardResult

#: The width of a FASTA line the runners write.
FASTA_LINE_WIDTH = 60
#: The name of the file that holds a tool's standard output and error, beside its own files.
CONSOLE_FILE = "console.txt"


class PredictorError(RuntimeError):
    """A predictor run failed in a way the tool or its output explains; ``str(error)`` is the reason the report records."""


@dataclass(frozen=True)
class PredictorResult:
    """What one predictor run left: its run record and the candidates it proposed (none when it failed).

    ``run`` is the report's :class:`GenePredictorRun` (``state`` ``answered`` or ``failed``); ``transcripts`` and ``genes`` count what the
    tool wrote (``genes`` are its gene loci, ``run.genes_called``); ``files`` maps a role (``raw_gff3``, ``normalised_gff3``,
    ``candidates_tsv`` ...) to the file the run wrote, empty for a run that failed before it wrote any.
    """

    run: GenePredictorRun
    candidates: tuple[GeneCandidate, ...] = ()
    transcripts: int = 0
    genes: int = 0
    files: Mapping[str, Path] = field(default_factory=dict)

    @property
    def answered(self) -> bool:
        return self.run.state == "answered"

    @property
    def reason(self) -> str:
        """The recorded reasons of a failed run, joined (``""`` for a run that answered)."""
        return "; ".join(item.reason or "" for item in self.run.reasons)


# ---------------------------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------------------------


def input_directory(output_dir: Path) -> Path:
    return output_dir / "input"


def raw_directory(output_dir: Path, tool: str) -> Path:
    return output_dir / "raw" / tool


def candidates_directory(output_dir: Path) -> Path:
    return output_dir / "candidates"


def run_record_path(output_dir: Path, tool: str) -> Path:
    return candidates_directory(output_dir) / f"{tool}.run.json"


def safe_file_name(record_id: str) -> str:
    """A record id as a file name: letters, digits, dots, dashes and underscores kept, anything else an underscore."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", record_id) or "sequence"


def clear_previous_run(output_dir: Path, tool: str) -> None:
    """Remove what an earlier run of ``tool`` left in ``output_dir`` (its ``raw/<tool>/`` and its ``candidates/<tool>.*``), so a rerun
    holds only its own files: geneML writes no file at all for a sequence with no gene, and a stale GFF3 must never be read as that answer."""
    shutil.rmtree(raw_directory(output_dir, tool), ignore_errors=True)
    for stale in candidates_directory(output_dir).glob(f"{tool}.*"):
        stale.unlink()


# ---------------------------------------------------------------------------------------------
# The guarded sequence
# ---------------------------------------------------------------------------------------------


def fasta_text(record_id: str, sequence: str) -> str:
    """``>record_id`` and the sequence in lines of :data:`FASTA_LINE_WIDTH` (nothing of the input's description is kept)."""
    body = "\n".join(sequence[index : index + FASTA_LINE_WIDTH] for index in range(0, len(sequence), FASTA_LINE_WIDTH))
    return f">{record_id}\n{body}\n"


def write_guarded_sequence(guard: GuardResult, output_dir: Path, *, compressed: bool = False) -> Path:
    """Write the guard's uppercased single-record sequence to ``input/<record id>.fa`` (``.fa.gz`` with ``compressed``) and return the path.

    The file holds exactly the sequence the report records (``input.sequence_sha256``): the predictors never read the input file itself,
    so a GenBank's case and layout cannot change a result. The gzip form has no timestamp and no name in its header, so the same
    sequence always gives the same bytes. An input the guard refused has no sequence: ``ValueError``.
    """
    if not guard.accepted or guard.sequence is None or guard.record_id is None:
        raise ValueError("only an input the guard accepted is written for a predictor")
    directory = input_directory(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    text = fasta_text(guard.record_id, guard.sequence).encode("ascii")
    name = f"{safe_file_name(guard.record_id)}.fa"
    if not compressed:
        path = directory / name
        path.write_bytes(text)
        return path
    path = directory / f"{name}.gz"
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as handle:
        handle.write(text)
    return path


def read_fasta(path: Path, key: Callable[[str], str] | None = None) -> dict[str, str]:
    """``{key of the header: sequence}`` of a FASTA file, in file order (a tool's protein file; no Biopython needed).

    The key is the first word of the header, or ``key(first word)`` when a tool names its records otherwise (Tiberius writes
    ``>g1|g1_t1|contig:4856-6096(+)`` for the transcript ``g1_t1``)."""
    records: dict[str, list[str]] = {}
    name: str | None = None
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                words = line[1:].split()
                name = words[0] if words else ""
                if key is not None:
                    name = key(name)
                records.setdefault(name, [])
            elif name is not None and line.strip():
                records[name].append(line.strip())
    return {record: "".join(parts) for record, parts in records.items()}


# ---------------------------------------------------------------------------------------------
# The process
# ---------------------------------------------------------------------------------------------


def predictor_environment(bin_dir: Path, cpus: int, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a predictor process: its helper environment's ``bin/`` first on ``PATH``, no ``PYTHONPATH`` or ``PYTHONHOME``,
    every library thread pool at ``cpus`` (decision 17), and ``extra`` on top."""
    env = tool_subprocess_env(bin_dir, thread_environment(cpus))
    env.update(extra or {})
    return env


def run_predictor_process(
    command: Sequence[str | Path],
    *,
    limit: TimeLimit,
    env: Mapping[str, str],
    cwd: Path,
    console: Path,
) -> float:
    """Run ``command`` as its own process (own process group, closed standard input) under ``limit`` with its output in ``console``; return the
    wall time in seconds.

    Past the limit the whole process group is killed and the run fails with the time limit's message; a non-zero exit fails it with the
    last lines of the console. Both are :class:`PredictorError` (the caller records them); nothing is retried.
    """
    console.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    try:
        with open(console, "wb") as handle:
            result = run_process(command, limit=limit, stdout=handle, stderr=subprocess.STDOUT, cwd=cwd, env=dict(env))
    except ToolTimeoutError as exc:
        raise PredictorError(str(exc)) from exc
    except OSError as exc:
        raise PredictorError(f"{command[0]} could not be started: {exc}") from exc
    elapsed = time.monotonic() - started
    if result.returncode != 0:
        tail = "\n".join(console.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-12:])
        raise PredictorError(f"{Path(str(command[0])).name} exited with status {result.returncode}. Its last lines:\n{tail}")
    return elapsed


# ---------------------------------------------------------------------------------------------
# The records
# ---------------------------------------------------------------------------------------------


def failed_run(
    *,
    tool: str,
    label: str,
    required: bool,
    reason: str,
    method: str | None = None,
    version: str | None = None,
    commit: str | None = None,
    model_name: str | None = None,
    model_sha256: str | None = None,
    argv: Sequence[str] = (),
    parameters: Mapping[str, Any] | None = None,
    wall_time_s: float | None = None,
    raw_dir: str | None = None,
) -> GenePredictorRun:
    """The run record of a predictor that failed: its identity, what was known of the run and the reason, verbatim."""
    return GenePredictorRun(
        tool=tool,
        label=label,
        role="predictor",
        state="failed",
        required=required,
        reasons=[StepStatusReason(reason=reason, count=1)],
        method=method,
        version=version,
        commit=commit,
        model_name=model_name,
        model_sha256=model_sha256,
        argv=[str(part) for part in argv],
        parameters=dict(parameters or {}),
        wall_time_s=None if wall_time_s is None else round(wall_time_s, 3),
        raw_dir=raw_dir,
    )


def write_outputs(output_dir: Path, run: GenePredictorRun, candidates: Sequence[GeneCandidate]) -> dict[str, Path]:
    """Write ``candidates/<tool>.tsv`` and ``candidates/<tool>.run.json`` for a run that answered; return the two paths by role."""
    return {
        "candidates_tsv": write_candidates_tsv(candidates, candidates_directory(output_dir) / f"{run.tool}.tsv"),
        "run_json": write_run_record(run, output_dir, candidates=len(candidates)),
    }


def write_run_record(run: GenePredictorRun, output_dir: Path, *, candidates: int) -> Path:
    """Write ``candidates/<tool>.run.json``: the run record as the report holds it, and how many candidates the run made."""
    path = run_record_path(output_dir, run.tool)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"run": run.model_dump(mode="json"), "candidates": candidates}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
