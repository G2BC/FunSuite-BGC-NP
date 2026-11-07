"""minimap2 and GenomeTools in their helper environment: the installation, the pre-flight and the two commands of Gene Prediction's host-model placement and
validation (T564, ``docs/gene_prediction.md`` §5a).

* **minimap2 2.31** (Li, "Minimap2: pairwise alignment for nucleotide sequences", *Bioinformatics* 2018, doi:10.1093/bioinformatics/bty191;
  https://github.com/lh3/minimap2, MIT) places the input sequence (the query) on the host assembly or a contig (the target) with the parameters of
  truth set v3: ``-x asm5 -c --eqx --cs -N 50 --secondary=yes`` (:data:`~funsuite_bgc_np.gene_prediction.lift.MINIMAP2_PARAMETERS`). It runs as its
  own process and its PAF is read by :mod:`~funsuite_bgc_np.gene_prediction.lift`; FunSuite reimplements none of the alignment.
* **GenomeTools 1.6.6** (Gremme, Steinbiss and Kurtz, "GenomeTools: a comprehensive software library for efficient processing of structured genome
  annotations", *IEEE/ACM TCBB* 2013, doi:10.1109/TCBB.2013.68; http://genometools.org, ISC-style licence) validates the lifted models' GFF3 with
  ``gt gff3validator`` (exit 0: valid).

Both live in ``workflow/envs/minimap2.yaml`` (conda env ``funsuite-minimap2``, no funsuite package, no database): ``funsuite setup --tools minimap2``
creates it and stores ``FUNSUITE_MINIMAP2_ENV``; nothing is installed at run time and a missing program is a pre-flight failure.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..consolidation.models import upstream_method
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note
from .lift import MINIMAP2_PARAMETERS

#: The ``funsuite setup`` tool and the pre-flight's name.
TOOL = "minimap2"
MINIMAP2_ENV_VAR = "FUNSUITE_MINIMAP2_ENV"
MINIMAP2_ENV_FILE = "workflow/envs/minimap2.yaml"
MINIMAP2_ENV_NAME = "funsuite-minimap2"
BINARY = "minimap2"
GT_BINARY = "gt"

#: The versions ``workflow/envs/minimap2.yaml`` pins, as the programs print them (``minimap2 --version``: ``2.31-r1302``; ``gt --version``: ``gt (GenomeTools) 1.6.6``).
MINIMAP2_VERSION = "2.31"
MINIMAP2_RELEASE = "2.31-r1302"
MINIMAP2_REPO_URL = "https://github.com/lh3/minimap2"
MINIMAP2_LICENCE = "MIT (LICENSE.txt of the repository; run only as its own process)"
MINIMAP2_PAPER_DOI = "10.1093/bioinformatics/bty191"
GENOMETOOLS_VERSION = "1.6.6"
GENOMETOOLS_LICENCE = "ISC-style (LICENSE of GenomeTools; run only as its own process)"
GENOMETOOLS_PAPER_DOI = "10.1109/TCBB.2013.68"

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {MINIMAP2_ENV_FILE} (conda env '{MINIMAP2_ENV_NAME}') and stores "
    f"{MINIMAP2_ENV_VAR} in the funsuite environments; otherwise point {MINIMAP2_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)


class Minimap2Error(RuntimeError):
    """minimap2 or GenomeTools could not run, or wrote something FunSuite cannot use."""


def minimap2_method() -> str:
    """``upstream:minimap2@2.31``: the provenance label of every placement minimap2 gave."""
    return upstream_method("minimap2", MINIMAP2_VERSION)


def genometools_method() -> str:
    """``upstream:genometools@1.6.6``: the provenance label of the validation GenomeTools gave."""
    return upstream_method("genometools", GENOMETOOLS_VERSION)


def env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_MINIMAP2_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(MINIMAP2_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, or ``minimap2`` / ``gt`` missing from its ``bin/``."""
    bin_dir = env_bin()
    if bin_dir is None:
        return f"The minimap2 environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(MINIMAP2_ENV_VAR)}"
    for name in (BINARY, GT_BINARY):
        binary = bin_dir / name
        if not (binary.is_file() and os.access(binary, os.X_OK)):
            return f"{MINIMAP2_ENV_VAR} names {bin_dir}, which lacks '{name}': {HELPER_ENV_HINT}."
    return None


def _binary(name: str) -> Path:
    problem = env_problem()
    if problem:
        raise Minimap2Error(problem)
    bin_dir = env_bin()
    assert bin_dir is not None
    return bin_dir / name


def _run(command: Sequence[Any], limit: TimeLimit, what: str, *, check: bool = True, cwd: Path | None = None) -> Any:
    bin_dir = env_bin()
    assert bin_dir is not None
    result = run_process(
        [str(part) for part in command],
        limit=limit,
        capture_output=True,
        text=True,
        check=False,
        env=tool_subprocess_env(bin_dir),
        cwd=str(cwd) if cwd else None,
    )
    if check and result.returncode != 0:
        tail = (result.stderr or result.stdout or "").strip()[-800:]
        raise Minimap2Error(f"{what} failed (exit {result.returncode}): {tail}")
    return result


def minimap2_version(limit: TimeLimit) -> str:
    """minimap2's release as ``minimap2 --version`` prints it (``2.31-r1302``)."""
    result = _run([_binary(BINARY), "--version"], limit, "'minimap2 --version'")
    text = (result.stdout or "").strip()
    if not text:
        raise Minimap2Error("'minimap2 --version' printed no version")
    return text.splitlines()[0].strip()


def genometools_version(limit: TimeLimit) -> str:
    """GenomeTools' version as ``gt --version`` prints it (``1.6.6``)."""
    result = _run([_binary(GT_BINARY), "--version"], limit, "'gt --version'")
    match = re.search(r"GenomeTools\)\s+(\d+(?:\.\d+)+)", result.stdout or "")
    if not match:
        raise Minimap2Error(f"'gt --version' did not print a GenomeTools version: {(result.stdout or '')[:200]!r}")
    return match.group(1)


def check_minimap2_health() -> dict[str, Any]:
    """Health record of the ``minimap2`` tool id (the ``check_tool_health`` shape): the helper env, ``minimap2`` and ``gt`` in its ``bin/`` and
    their pinned versions. Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    status["binaries"][GT_BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    limit = TimeLimit.probe(f"'minimap2 --version' and 'gt --version' of {env_bin()}")
    try:
        release = minimap2_version(limit)
        genometools = genometools_version(limit)
    except (Minimap2Error, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status["version"] = release
    status["packages"]["genometools"] = genometools
    if release.split("-")[0] != MINIMAP2_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"minimap2 {release} in {env_bin()}, but {MINIMAP2_VERSION} is pinned. Recreate the environment from {MINIMAP2_ENV_FILE}; "
            "nothing is installed at run time."
        )
    if genometools != GENOMETOOLS_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"GenomeTools {genometools} in {env_bin()}, but {GENOMETOOLS_VERSION} is pinned. Recreate the environment from "
            f"{MINIMAP2_ENV_FILE}; nothing is installed at run time."
        )
    return status


def place(query_fasta: Path, target_fasta: Path, paf: Path, *, cpus: int, limit: TimeLimit) -> list[str]:
    """Run ``minimap2 <parameters> -t <cpus> <target> <query>`` and write its PAF to ``paf``; returns the command line (the report records it).
    The alignment is deterministic and does not depend on ``-t``. A non-zero exit is a :class:`Minimap2Error`."""
    command = [str(_binary(BINARY)), *MINIMAP2_PARAMETERS, "-t", str(max(1, cpus)), str(target_fasta), str(query_fasta)]
    result = _run(command, limit, "minimap2")
    paf.parent.mkdir(parents=True, exist_ok=True)
    paf.write_text(result.stdout or "", encoding="utf-8")
    return command


def validate_gff3(gff3: Path, *, limit: TimeLimit) -> tuple[bool, str]:
    """``gt gff3validator <gff3>``: ``(True, "")`` when GenomeTools reads the file as valid GFF3, else ``(False, <its message>)``."""
    result = _run([_binary(GT_BINARY), "gff3validator", gff3], limit, "gt gff3validator", check=False)
    if result.returncode == 0:
        return True, ""
    return False, ((result.stderr or result.stdout or "").strip() or f"gt gff3validator exited {result.returncode}")[-800:]
