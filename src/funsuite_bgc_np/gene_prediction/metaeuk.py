"""MetaEuk in its helper environment: the installation, the pre-flight and the target database of Step 0's protein evidence (T562; the
search runner comes with T563).

MetaEuk (Levy Karin, Mirdita and Soeding, "MetaEuk - sensitive, high-throughput gene discovery, and annotation for large-scale eukaryotic
metagenomics", *Microbiome* 2020, doi:10.1186/s40168-020-00808-x; https://github.com/soedinglab/metaeuk, GPL-3.0) is the protein search of
Step 0 (board decision 65, T561 N5): it searches the light set and the OrthoDB Pezizomycotina partition per sequence, and its hits choose the
OrthoDB proteins that miniprot aligns. The release is ``7-bba0d80`` (2024-05-30, commit ``bba0d801c0959d70de6735f0d6b8fff6dd4cab0a``), the
newest on 2026-10-29 (the user's rule U28: the latest MetaEuk); ``metaeuk version`` prints ``7.bba0d80``. bioconda's ``metaeuk`` 7.bba0d80
(``workflow/envs/metaeuk.yaml``) is installed in the helper environment ``funsuite-metaeuk``, which carries no funsuite package and no
database: ``funsuite setup --tools metaeuk`` creates it and stores ``FUNSUITE_METAEUK_ENV``.

**The target database** (:func:`create_database`) is ``metaeuk createdb <light set> <partition> <prefix> --dbtype 1`` (read in
``metaeuk createdb -h`` and the README of the pinned release: MetaEuk's modules take MMseqs2-formatted databases, and ``createdb`` is the
MMseqs2 command of MetaEuk). The options that were checked on 2026-10-29:

* ``--dbtype 1`` (amino acid) is named, not left to the auto-detection of the first records;
* ``--shuffle`` stays at MMseqs2's default (1): the shuffle is seeded, the database is byte-identical between two builds of the same
  FASTA (tested on 84,045 records), and the shuffled order balances the splits of a large search;
* ``createdb`` has no thread option (it is a single-thread step: ``metaeuk createdb -h`` lists none), and it stores the sequences exactly as
  the FASTA gives them: B, J, Z, X, U and O stay in the database (``metaeuk convert2fasta`` returns the input bytes);
* the ``.lookup`` file keeps the internal id, the FASTA id and the **number of the input FASTA** (0 = the light set, 1 = the partition),
  which tells a hit's source without a second table.

**Residues.** MMseqs2's ``SubstitutionMatrix::setupLetterMapping`` (``lib/mmseqs/src/commons/SubstitutionMatrix.cpp`` of the release) reads
a B as D, a J as L, a Z as E, and U, O, X and any other letter as the unknown X, whatever a record holds, so no record fails or is dropped; a
test target with 9 B, 8 Z, 6 J, 3 X, 14 U and 18 O among 300 residues was still found (bit score 541 against 688 for the clean protein).
miniprot 0.18-r281 (``nasw-tab.c``) maps every letter that is not one of ``ARNDCQEGHILKMFPSTWYV*`` to the ambiguous X, which also breaks its
seed k-mers; the same target aligned over its whole length at identity 0.81. Neither tool needs a rule: the partition's records with
X (40,929), B (238), J (156) and Z (85) are searched and aligned as they are, and the census is in the manifest.

**Pre-flight.** :func:`check_metaeuk_health` checks the helper environment, ``metaeuk`` in its ``bin/`` and the pinned version. Nothing is
installed at run time.
"""

from __future__ import annotations

import os
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..consolidation.models import upstream_method
from ..reporting import TimeLimit, ToolTimeoutError, run_process
from ..tool_envs import env_bin_dir, tool_subprocess_env, unset_variable_note

#: The ``funsuite setup`` tool and the pre-flight's name.
TOOL = "metaeuk"
#: The tool name records carry and the name in the provenance label (``upstream:metaeuk@7.bba0d80``).
TOOL_NAME = "MetaEuk"
METHOD_TOOL = "metaeuk"
BINARY = "metaeuk"
METAEUK_ENV_VAR = "FUNSUITE_METAEUK_ENV"
METAEUK_ENV_FILE = "workflow/envs/metaeuk.yaml"
METAEUK_ENV_NAME = "funsuite-metaeuk"

#: The release ``workflow/envs/metaeuk.yaml`` pins, as ``metaeuk version`` prints it (the GitHub tag ``7-bba0d80``).
METAEUK_VERSION = "7.bba0d80"
METAEUK_TAG = "7-bba0d80"
METAEUK_COMMIT = "bba0d801c0959d70de6735f0d6b8fff6dd4cab0a"
METAEUK_REPO_URL = "https://github.com/soedinglab/metaeuk"
METAEUK_LICENCE = "GPL-3.0 (LICENCE.md of the release; run only as its own process)"
METAEUK_PAPER_DOI = "10.1186/s40168-020-00808-x"

#: The options of ``metaeuk createdb`` that FunSuite names (the rest is MMseqs2's default; see the module docstring).
CREATEDB_OPTIONS: tuple[str, ...] = ("--dbtype", "1", "-v", "2")
#: The files ``createdb`` writes for a protein database, as suffixes of the prefix (verified with 7.bba0d80, 2026-10-29).
DATABASE_SUFFIXES: tuple[str, ...] = ("", ".dbtype", ".index", ".lookup", ".source", "_h", "_h.dbtype", "_h.index")

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {METAEUK_ENV_FILE} (conda env '{METAEUK_ENV_NAME}') and stores "
    f"{METAEUK_ENV_VAR} in the funsuite environments; otherwise point {METAEUK_ENV_VAR} at that environment's prefix or "
    "bin/ directory; nothing is installed at run time"
)


class MetaeukError(RuntimeError):
    """MetaEuk could not run, or wrote something FunSuite cannot use."""


def metaeuk_method() -> str:
    """``upstream:metaeuk@7.bba0d80``: the provenance label of every value MetaEuk gave."""
    return upstream_method(METHOD_TOOL, METAEUK_VERSION)


def metaeuk_env_bin() -> Path | None:
    """``bin/`` of the helper env (``FUNSUITE_METAEUK_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(METAEUK_ENV_VAR)


def env_problem() -> str | None:
    """Why the helper env cannot be used (``None``: it can): the variable unset, or ``metaeuk`` missing from its ``bin/``."""
    bin_dir = metaeuk_env_bin()
    if bin_dir is None:
        return f"The MetaEuk environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(METAEUK_ENV_VAR)}"
    binary = bin_dir / BINARY
    if not (binary.is_file() and os.access(binary, os.X_OK)):
        return f"{METAEUK_ENV_VAR} names {bin_dir}, which lacks '{BINARY}': {HELPER_ENV_HINT}."
    return None


def metaeuk_binary() -> Path:
    """The ``metaeuk`` of the helper env; :class:`MetaeukError` saying why when it cannot be used."""
    problem = env_problem()
    if problem:
        raise MetaeukError(problem)
    bin_dir = metaeuk_env_bin()
    assert bin_dir is not None
    return bin_dir / BINARY


def _run(command: Sequence[Any], limit: TimeLimit, what: str) -> Any:
    bin_dir = metaeuk_env_bin()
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
        tail = (result.stderr or result.stdout or "").strip()[-800:]
        raise MetaeukError(f"{what} failed (exit {result.returncode}): {tail}")
    return result


def metaeuk_version(limit: TimeLimit) -> str:
    """MetaEuk's version as ``metaeuk version`` prints it (``7.bba0d80``)."""
    result = _run([metaeuk_binary(), "version"], limit, "'metaeuk version'")
    text = (result.stdout or "").strip()
    version = text.splitlines()[0].strip() if text else ""
    if not version:
        raise MetaeukError("'metaeuk version' printed no version")
    return version


def check_metaeuk_health() -> dict[str, Any]:
    """Health record of the ``metaeuk`` tool id (the ``check_tool_health`` shape): the helper env, ``metaeuk`` in its ``bin/`` and the
    pinned version. Nothing is downloaded or installed."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = env_problem()
    status["binaries"][BINARY] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    try:
        version = metaeuk_version(TimeLimit.probe(f"'metaeuk version' of {metaeuk_env_bin()}"))
    except (MetaeukError, OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(str(exc))
        return status
    status["version"] = version
    if version != METAEUK_VERSION:
        status["ready"] = False
        status["errors"].append(
            f"MetaEuk {version} in {metaeuk_env_bin()}, but {METAEUK_VERSION} is pinned. Recreate the environment from "
            f"{METAEUK_ENV_FILE}; nothing is installed at run time."
        )
    return status


def database_files(prefix: Path) -> list[Path]:
    """The files of the MMseqs2 database ``prefix`` (the paths, whether they exist or not)."""
    return [prefix.with_name(prefix.name + suffix) for suffix in DATABASE_SUFFIXES]


def createdb_command(inputs: Sequence[Path], prefix: Path) -> list[str]:
    """The ``metaeuk createdb`` command over ``inputs`` (FASTA files, in this order: the lookup numbers them 0, 1, ...)."""
    return [str(metaeuk_binary()), "createdb", *[str(path) for path in inputs], str(prefix), *CREATEDB_OPTIONS]


def create_database(inputs: Sequence[Path], prefix: Path, *, seconds: float) -> dict[str, Any]:
    """Build the MetaEuk target database ``prefix`` from the FASTA ``inputs`` and return what the build records.

    The database is written under a temporary prefix beside ``prefix`` and renamed file by file only when ``createdb`` succeeded and
    every expected file exists, so a failed build leaves nothing at ``prefix``. ``seconds`` is the time limit (installation commands
    have a fixed one). The record has the argv, the version, the wall time and the byte size of each file.
    """
    for path in inputs:
        if not path.is_file():
            raise MetaeukError(f"The FASTA {path} for the MetaEuk database does not exist.")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    temporary = prefix.with_name(prefix.name + ".building")
    for stale in database_files(temporary):
        stale.unlink(missing_ok=True)
    command = createdb_command(inputs, temporary)
    started = time.monotonic()
    try:
        _run(command, TimeLimit.fixed("metaeuk createdb", seconds, "the fixed installation limit (INSTALL_TIMEOUT_S in defaults.py)"), "'metaeuk createdb'")
        missing = [path.name for path in database_files(temporary) if not path.is_file()]
        if missing:
            raise MetaeukError(f"'metaeuk createdb' did not write {', '.join(missing)}")
        for built, final in zip(database_files(temporary), database_files(prefix), strict=True):
            os.replace(built, final)
    except BaseException:
        for leftover in database_files(temporary):
            leftover.unlink(missing_ok=True)
        raise
    elapsed = time.monotonic() - started
    sizes = {path.name: path.stat().st_size for path in database_files(prefix)}
    return {
        "metaeuk_version": METAEUK_VERSION,
        "method": metaeuk_method(),
        "argv": [BINARY, "createdb", *[path.name for path in inputs], prefix.name, *CREATEDB_OPTIONS],
        "build_seconds": round(elapsed, 1),
        "files": sizes,
        "bytes": sum(sizes.values()),
    }
