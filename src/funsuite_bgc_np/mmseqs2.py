"""MMseqs2 in its helper environment: the pre-flight and the two runs BGC Annotate's P450 annotator makes (T278; spec
``docs/bgc_annotate.md`` §22).

The newest release of https://github.com/soedinglab/MMseqs2 on 2026-10-21 is ``18-8cc5c`` (2025-07-27; MIT per its
``LICENSE.md`` and the GitHub API), on bioconda as ``mmseqs2`` 18.8cc5c for linux-64, linux-aarch64, osx-64 and osx-arm64.
The conda env ``funsuite-mmseqs2`` (``workflow/envs/mmseqs2.yaml``) holds it and nothing else; it carries no funsuite
package and no database, so ``funsuite setup --tools mmseqs2`` creates it, stores ``FUNSUITE_MMSEQS2_ENV`` and downloads
nothing.

* **Pre-flight** (:func:`check_mmseqs2_health`): ``FUNSUITE_MMSEQS2_ENV`` names the env, its ``bin/`` holds ``mmseqs``
  and ``mmseqs version`` answers the pinned :data:`MMSEQS2_VERSION`. Nothing is installed at run time.
* **The runs** (options read from ``mmseqs easy-cluster -h`` / ``mmseqs easy-search -h`` of 18.8cc5c, 2026-10-21):
  :func:`easy_cluster` is ``mmseqs easy-cluster <fasta> <prefix> <tmp> --min-seq-id <id> -c <coverage> --cov-mode 0
  --cluster-reassign 1 --threads <n> -v 1`` (``--cov-mode 0``: the coverage of query and target; ``--cluster-reassign
  1``: MMseqs2's own correction of cascaded clustering, which "can cluster sequence that do not fulfill the clustering
  criteria", so every member meets the identity and coverage against its representative), read from ``<prefix>_cluster.tsv``
  (representative, member); :func:`easy_search` is ``mmseqs easy-search <query> <target> <out> <tmp> --min-seq-id <id> -c
  <coverage> --cov-mode 0 --alignment-mode 3 --format-output query,target,fident,alnlen,qcov,tcov,evalue,bits --threads
  <n> -v 1`` (``--alignment-mode 3``: the alignment computes the sequence identity, ``fident``, over the alignment length,
  ``--seq-id-mode 0``, the default of both commands). Every other option is MMseqs2's default. Each run goes through
  :func:`~funsuite_bgc_np.reporting.run_process` under the step's time limit, with the env's ``bin/`` first on ``PATH``.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .reporting import TimeLimit, ToolTimeoutError, run_process
from .tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note

#: The ``funsuite setup`` tool and the pre-flight's name.
TOOL = "mmseqs2"
#: The tool name rows and records carry, and the name in the provenance label (``upstream:mmseqs2@<version>``).
TOOL_NAME = "MMseqs2"
METHOD_TOOL = "mmseqs2"
BINARY = "mmseqs"

MMSEQS2_ENV_VAR = "FUNSUITE_MMSEQS2_ENV"
MMSEQS2_ENV_FILE = "workflow/envs/mmseqs2.yaml"
MMSEQS2_ENV_NAME = "funsuite-mmseqs2"

#: The release ``workflow/envs/mmseqs2.yaml`` pins, as ``mmseqs version`` prints it (the GitHub tag ``18-8cc5c``).
MMSEQS2_VERSION = "18.8cc5c"
MMSEQS2_REPO_URL = "https://github.com/soedinglab/MMseqs2"
MMSEQS2_TAG = "18-8cc5c"

#: The columns :func:`easy_search` asks for (``--format-output``), in this order.
SEARCH_COLUMNS: tuple[str, ...] = ("query", "target", "fident", "alnlen", "qcov", "tcov", "evalue", "bits")
#: ``--cov-mode 0``: the coverage threshold applies to the query and to the target (``mmseqs easy-cluster -h``).
COVERAGE_MODE = 0

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {MMSEQS2_ENV_FILE} (conda env '{MMSEQS2_ENV_NAME}') and stores "
    f"{MMSEQS2_ENV_VAR} in the funsuite environments; otherwise point {MMSEQS2_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)


class Mmseqs2Error(RuntimeError):
    """MMseqs2 could not run, or wrote something FunSuite cannot read."""


def mmseqs2_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_MMSEQS2_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(MMSEQS2_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, or ``mmseqs`` missing from its ``bin/``."""
    bin_dir = mmseqs2_env_bin()
    if bin_dir is None:
        return f"The MMseqs2 environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(MMSEQS2_ENV_VAR)}"
    binary = bin_dir / BINARY
    if not (binary.is_file() and os.access(binary, os.X_OK)):
        return f"{MMSEQS2_ENV_VAR} names {bin_dir}, which lacks '{BINARY}': {HELPER_ENV_HINT}."
    return None


def mmseqs_binary() -> Path:
    """The ``mmseqs`` of the helper env; :class:`Mmseqs2Error` saying why when it cannot be used."""
    problem = env_problem()
    if problem:
        raise Mmseqs2Error(problem)
    bin_dir = mmseqs2_env_bin()
    assert bin_dir is not None
    return bin_dir / BINARY


def _run(command: Sequence[Any], limit: TimeLimit, what: str) -> Any:
    bin_dir = mmseqs2_env_bin()
    assert bin_dir is not None
    result = run_process(
        [str(part) for part in command],
        limit=limit,
        capture_output=True,
        text=True,
        check=False,
        env=tool_subprocess_env(bin_dir),
    )
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "").strip()[-600:]
        raise Mmseqs2Error(f"{what} failed (exit {result.returncode}): {tail}")
    return result


def mmseqs2_version(limit: TimeLimit) -> str:
    """MMseqs2's version as ``mmseqs version`` prints it (``18.8cc5c``)."""
    result = _run([mmseqs_binary(), "version"], limit, "'mmseqs version'")
    version = (result.stdout or "").strip().splitlines()[0].strip() if (result.stdout or "").strip() else ""
    if not version:
        raise Mmseqs2Error("'mmseqs version' printed no version")
    return version


def check_mmseqs2_health() -> dict[str, Any]:
    """Health record of the ``mmseqs2`` tool id (the ``check_tool_health`` shape): the helper env, ``mmseqs`` in its
    ``bin/`` and the pinned version. Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    try:
        version = mmseqs2_version(TimeLimit.probe(f"'mmseqs version' of {mmseqs2_env_bin()}"))
    except (Mmseqs2Error, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status["version"] = version
    if version != MMSEQS2_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"MMseqs2 {version} in {mmseqs2_env_bin()}, but {MMSEQS2_VERSION} is pinned. Recreate the environment from "
            f"{MMSEQS2_ENV_FILE}; nothing is installed at run time."
        )
    return status


def write_fasta(records: Sequence[tuple[str, str]], path: Path) -> Path:
    """``records`` (name, sequence) as FASTA at ``path``, one line per sequence."""
    path.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in records), encoding="utf-8")
    return path


def _number(value: float | str) -> str:
    return value if isinstance(value, str) else f"{value:g}"


def cluster_command_args(
    fasta: Path | str, prefix: Path | str, tmp: Path | str, *, min_seq_id: float | str, coverage: float, threads: int
) -> list[str]:
    """The arguments of :func:`easy_cluster`'s ``mmseqs easy-cluster`` (without the binary)."""
    return [
        "easy-cluster",
        str(fasta),
        str(prefix),
        str(tmp),
        "--min-seq-id",
        _number(min_seq_id),
        "-c",
        _number(coverage),
        "--cov-mode",
        str(COVERAGE_MODE),
        "--cluster-reassign",
        "1",
        "--threads",
        str(max(1, int(threads))),
        "-v",
        "1",
    ]


def search_command_args(
    query: Path | str,
    target: Path | str,
    out: Path | str,
    tmp: Path | str,
    *,
    min_seq_id: float | str,
    coverage: float,
    threads: int,
) -> list[str]:
    """The arguments of :func:`easy_search`'s ``mmseqs easy-search`` (without the binary)."""
    return [
        "easy-search",
        str(query),
        str(target),
        str(out),
        str(tmp),
        "--min-seq-id",
        _number(min_seq_id),
        "-c",
        _number(coverage),
        "--cov-mode",
        str(COVERAGE_MODE),
        "--alignment-mode",
        "3",
        "--format-output",
        ",".join(SEARCH_COLUMNS),
        "--threads",
        str(max(1, int(threads))),
        "-v",
        "1",
    ]


def easy_cluster(
    records: Sequence[tuple[str, str]],
    workdir: Path,
    name: str,
    *,
    min_seq_id: float,
    coverage: float,
    threads: int,
    limit: TimeLimit,
) -> tuple[list[tuple[str, str]], list[str]]:
    """Cluster ``records`` (name, sequence) with ``mmseqs easy-cluster`` in ``workdir`` (files ``<name>.fasta`` and
    ``<name>_cluster.tsv``, ``_rep_seq.fasta``, ``_all_seqs.fasta``, kept; the temporary directory removed). Returns the
    (representative, member) pairs as MMseqs2 wrote them (a representative is its own member) and the command."""
    fasta = write_fasta(records, workdir / f"{name}.fasta")
    prefix = workdir / name
    tmp = workdir / f"{name}.tmp"
    command = [str(mmseqs_binary()), *cluster_command_args(fasta, prefix, tmp, min_seq_id=min_seq_id, coverage=coverage, threads=threads)]
    try:
        _run(command, limit, f"'mmseqs easy-cluster' of {fasta.name}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    table = Path(f"{prefix}_cluster.tsv")
    if not table.is_file():
        raise Mmseqs2Error(f"'mmseqs easy-cluster' wrote no {table.name}")
    pairs: list[tuple[str, str]] = []
    for line in table.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) != 2:
            raise Mmseqs2Error(f"{table.name}: a line is not 'representative<TAB>member': {line[:120]!r}")
        pairs.append((cells[0], cells[1]))
    names = {record_name for record_name, _ in records}
    clustered = {member for _, member in pairs}
    if clustered != names or any(rep not in names for rep, _ in pairs):
        raise Mmseqs2Error(
            f"{table.name} does not hold each of the {len(names)} sequence(s) exactly as given ({len(clustered)} member(s) read)"
        )
    return pairs, command


def easy_search(
    queries: Sequence[tuple[str, str]],
    targets: Sequence[tuple[str, str]],
    workdir: Path,
    name: str,
    *,
    min_seq_id: float,
    coverage: float,
    threads: int,
    limit: TimeLimit,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Search ``queries`` against ``targets`` with ``mmseqs easy-search`` in ``workdir`` (files ``<name>.query.fasta``,
    ``<name>.target.fasta`` and ``<name>.m8``, kept). Returns one dict per hit (the :data:`SEARCH_COLUMNS`, numbers as
    numbers) and the command."""
    query = write_fasta(queries, workdir / f"{name}.query.fasta")
    target = write_fasta(targets, workdir / f"{name}.target.fasta")
    out = workdir / f"{name}.m8"
    tmp = workdir / f"{name}.tmp"
    command = [str(mmseqs_binary()), *search_command_args(query, target, out, tmp, min_seq_id=min_seq_id, coverage=coverage, threads=threads)]
    try:
        _run(command, limit, f"'mmseqs easy-search' of {query.name}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not out.is_file():
        raise Mmseqs2Error(f"'mmseqs easy-search' wrote no {out.name}")
    hits: list[dict[str, Any]] = []
    for line in out.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) != len(SEARCH_COLUMNS):
            raise Mmseqs2Error(f"{out.name}: a line has {len(cells)} column(s), not {len(SEARCH_COLUMNS)}: {line[:120]!r}")
        hit: dict[str, Any] = dict(zip(SEARCH_COLUMNS, cells, strict=True))
        for key in ("fident", "qcov", "tcov", "evalue", "bits"):
            hit[key] = float(hit[key])
        hit["alnlen"] = int(hit["alnlen"])
        hits.append(hit)
    return hits, command


def display_commands(coverage: float, threads: int) -> tuple[str, ...]:
    """The two commands of :func:`easy_cluster` and :func:`easy_search` as a tool run records them: ``<...>`` stands
    for each chunk's files and each level's identity, ``;`` separates the two."""
    cluster = cluster_command_args("<new>.fasta", "<new>", "<tmp>", min_seq_id="<identity>", coverage=coverage, threads=threads)
    search = search_command_args("<new>.fasta", "<representatives>.fasta", "<hits>.m8", "<tmp>", min_seq_id="<identity>", coverage=coverage, threads=threads)
    return (BINARY, *cluster, ";", BINARY, *search)
