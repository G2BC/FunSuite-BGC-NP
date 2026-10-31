"""BiG-SCAPE 2 Integration for Candidate BGC Clustering.

Runs the upstream BiG-SCAPE 2 CLI (``big_scape``'s own ``__main__``, started by the launcher
:data:`BIGSCAPE_LAUNCHER`; pinned to 2.0.3 in ``workflow/envs/bigscape.yaml``, the only environment
that carries it) across candidate BGCs prior to consensus consolidation, and reads the Gene
Cluster Families (GCFs) and pairwise distances it writes. Nothing here computes a distance or a
family. The interpreter is that of the ``funsuite-bigscape`` environment named by
``FUNSUITE_BIGSCAPE_ENV`` (:func:`bigscape_python`), which ``funsuite setup`` creates and stores.

Output contract of BiG-SCAPE 2.0.3 (``big_scape/output/legacy_output.py``,
``big_scape/cli/cli_validations.py``), verified against the installed package:

- ``--label L`` names a run ``L_<YYYY-MM-DD_HH-MM-SS>`` (the start time is appended).
- Each cutoff gets ``output_files/<run label>_c<cutoff>/``; each bin that keeps records
  after singleton culling gets a sub-directory ``<bin>/`` holding
  ``<bin>_clustering_c<cutoff>.tsv`` (``Record``, ``GBK``, ``Record_Type``,
  ``Record_Number``, ``CC``, ``Family``) and ``<bin>_c<cutoff>.network`` (the edges with
  ``distance < cutoff``).
- ``<output dir>/<output dir name>.db`` is shared by every run in the directory; the
  ``run`` table records each run's label and ``end_time``, and ``family`` rows are
  keyed on ``cutoff``, ``bin_label`` and ``run_id``.

Several runs may share one output directory, so results are always read from one run
and one cutoff, never by globbing the whole directory.

Rule:
All dependencies (bigscape, hmmer) and databases (Pfam-A.hmm, the optional reference BGCs)
must be downloaded and configured during installation. At runtime, checks are
pre-flight only with NO background downloads.
"""

from __future__ import annotations

import csv
import glob
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from .base import NON_MINING_RESULT_DIRS, declared_directories
from .results_layout import BGC_MINING_WORK_STEP, FOLDERS, TOOLS_DIR, outside_mining_tools, stash_in_work, work_dir
from .defaults import TOOL_DEFAULTS, resolve_cpus
from .mining import antismash_database_dir
from .reporting import PipelineReporter, TimeLimit, run_process
from .tool_assets import HOME, asset_root_hint, default_asset_root, tool_asset_root
from .tool_envs import (
    distribution_version,
    env_bin_dir,
    env_prefix,
    env_python,
    module_location,
    tool_subprocess_env,
    unset_variable_note,
)

#: The dedicated BiG-SCAPE environment and the variable naming its prefix (or ``bin/``).
BIGSCAPE_ENV_FILE = "workflow/envs/bigscape.yaml"
BIGSCAPE_ENV_NAME = "funsuite-bigscape"
BIGSCAPE_ENV_VAR = "FUNSUITE_BIGSCAPE_ENV"

#: Run label FunSuite passes to ``--label`` unless told otherwise.
DEFAULT_LABEL = "funsuite"
#: Label of the pre-consolidation run over staged candidate BGCs.
CANDIDATES_LABEL = "funsuite_candidates"
#: ``--classify`` choices of BiG-SCAPE 2.0.3 (upstream default: ``category``).
CLASSIFY_MODES = ("none", "class", "category", "legacy")
#: Sub-directory of the output directory holding one FunSuite manifest per completed run.
MANIFEST_DIR = "funsuite_runs"
#: Sub-directory of the output directory holding a copy of each GenBank file
#: :func:`stage_sample_inputs` selected, the only directory BiG-SCAPE is given (T108).
INPUT_DIR = "funsuite_input"
#: ``PYTHONHASHSEED`` of every BiG-SCAPE process (T111). BiG-SCAPE 2.0.3 has no seed option, but it
#: numbers its records by iterating a ``set`` of GenBank objects hashed by a string
#: (``file_input/load_files.py`` ``remove_duplicate_gbk``, ``genbank/gbk.py`` ``__hash__``), and that
#: order sets the orientation in which every record pair is compared, which the default ``glocal``
#: distance is not symmetric in. Python draws string hashes at random per process, so without a fixed
#: seed the same input gave different distances (about 7 % of the pairs), edges and families on every
#: run, at 1 core as at every core count. A fixed value costs nothing and leaves ``--cores`` alone.
#: Part of the cache key and the run manifest; see ``docs/bgc_mining.md`` (Reproducibility).
BIGSCAPE_HASH_SEED = "0"
#: Seed of numpy's global random generator in every BiG-SCAPE process (T135, decision 26). BiG-SCAPE
#: 2.0.3 groups the records of a bin into families with scikit-learn's ``AffinityPropagation`` and
#: passes no ``random_state`` (``network/families.py``), so the noise that estimator adds to break ties
#: comes from numpy's unseeded global generator and the families of a network that is not trivial
#: changed from run to run even with :data:`BIGSCAPE_HASH_SEED` fixed. FunSuite seeds that one
#: generator, in the BiG-SCAPE process and nowhere else, before upstream's own entry point runs
#: (:data:`BIGSCAPE_LAUNCHER`). The value is FunSuite's reproducibility choice (``AGENTS.md``: a fixed
#: seed for every stochastic step): it selects one reproducible outcome among the equally valid ones
#: upstream may draw, not a better one. No option, source file or algorithm of BiG-SCAPE is changed.
#: Part of the cache key and the run manifest; see ``docs/bgc_mining.md`` (Reproducibility).
BIGSCAPE_NUMPY_SEED = 0
#: Program of the ``python -c`` launcher (``{seed}`` is :data:`BIGSCAPE_NUMPY_SEED`): seed numpy's global
#: generator, then run ``big_scape``'s ``__main__`` as ``python -m big_scape`` would (``runpy`` sets
#: ``__name__`` to ``"__main__"`` and ``sys.argv[0]`` to that file), with the arguments the launcher
#: was given, unchanged; click's ``SystemExit`` carries upstream's exit code out.
BIGSCAPE_LAUNCHER = (
    "import runpy, numpy; numpy.random.seed({seed}); "
    "runpy.run_module('big_scape', run_name='__main__', alter_sys=True)"
)

_RUN_TIMESTAMP = r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}"
_LABEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


@dataclass(frozen=True)
class BigscapeRun:
    """One completed BiG-SCAPE run at one cutoff, as FunSuite launched or reused it."""

    output_dir: Path
    run_label: str  # BiG-SCAPE's own label: ``<label>_<YYYY-MM-DD_HH-MM-SS>``
    label: str
    cutoff: float
    classify: str
    mix: bool
    version: str
    reused: bool
    command: list[str] = field(default_factory=list)
    #: The MIBiG release BiG-SCAPE compared the input with (``--mibig-version``), ``None`` for a run without references.
    mibig_version: str | None = None

    @property
    def cutoff_dir(self) -> Path:
        return run_cutoff_dir(self.output_dir, self.run_label, self.cutoff)


def bigscape_launcher_command(python: Path | str) -> list[str]:
    """``[python, "-c", <launcher>]``: the start of every BiG-SCAPE command; the arguments follow.

    The launcher seeds numpy's global generator with :data:`BIGSCAPE_NUMPY_SEED` and then runs
    upstream's own ``big_scape.__main__`` (:data:`BIGSCAPE_LAUNCHER`).
    """
    return [str(python), "-c", BIGSCAPE_LAUNCHER.format(seed=BIGSCAPE_NUMPY_SEED)]


def bigscape_python() -> Path | None:
    """Interpreter that runs BiG-SCAPE (:func:`bigscape_launcher_command`).

    The ``funsuite-bigscape`` environment's when ``FUNSUITE_BIGSCAPE_ENV`` is set (strict: that
    interpreter or none), else this one when it can import ``big_scape`` (inside that
    environment or Snakemake's ``bigscape.yaml`` rule environment), else ``None``. A ``bigscape``
    executable elsewhere on PATH does not count: FunSuite always runs the module, through the
    launcher.
    """
    python = env_python(BIGSCAPE_ENV_VAR)
    if python is not None:
        return python
    return Path(sys.executable) if importlib.util.find_spec("big_scape") is not None else None


def bigscape_version() -> str:
    """Version of the ``big-scape`` distribution in :func:`bigscape_python`.

    Raises ``importlib.metadata.PackageNotFoundError`` when it is not installed there.
    """
    python = bigscape_python()
    version = distribution_version(python, "big-scape") if python is not None else None
    if version is None:
        raise importlib.metadata.PackageNotFoundError("big-scape")
    return version


#: Distribution whose version :func:`sqlalchemy_problem` reads in the BiG-SCAPE interpreter.
SQLALCHEMY_DISTRIBUTION = "sqlalchemy"
#: SQLAlchemy range BiG-SCAPE 2.0.3 runs with, and the pin ``workflow/envs/bigscape.yaml`` holds (T94,
#: T118). Sources, read on 2026-10-01: the lower bound and the pin are BiG-SCAPE's own requirement,
#: ``sqlalchemy=2.0.2`` in its ``environment.yml`` at tag v2.0.3 (the installed ``big-scape``
#: distribution declares no runtime requirement at all, only ``dev`` extras) and the bioconda recipe's
#: ``sqlalchemy >=2.0.2``, which has no upper bound. The exclusive upper bound is SQLAlchemy's own: its
#: 2.1 changelog (2.1.0b1, January 2026) says "The private method ``Connection._execute_compiled`` is
#: removed", and the sources of 2.1.0 and 2.1.1 have no ``Compiled._execute_on_connection`` (2.0.54
#: has it), so ``Connection.execute(compiled)`` raises ``ObjectNotExecutableError``. ``DB.init_run`` /
#: ``DB.set_run_end`` of BiG-SCAPE's ``big_scape/data/sqlite.py`` execute ``insert(...).compile()`` /
#: ``update(...).compile()``, so every 2.0.3 run fails at start with "Not an executable object:
#: StrSQLCompiler". Measured on this host (2026-10-01): a full BiG-SCAPE run fails on 2.1.0 and runs on
#: 2.0.2 (T86, T94), and executing ``insert(...).returning(...).compile()`` itself works on 2.0.2, 2.0.52
#: and 2.0.54 and raises that error on 2.1.0 and 2.1.1. Not run: a full BiG-SCAPE run on any other
#: version, and 2.1.2 (the removal is part of the series; the 2.0 changelog never restores or removes it).
SQLALCHEMY_MIN_VERSION = (2, 0, 2)
SQLALCHEMY_BELOW_VERSION = (2, 1)
SQLALCHEMY_PIN = "2.0.2"


def _release_tuple(version: str) -> tuple[int, ...] | None:
    """The leading ``N.N.N`` of a version as integers (``2.1.0b1`` -> ``(2, 1, 0)``), or ``None``."""
    match = re.match(r"\s*(\d+(?:\.\d+)*)", version)
    return tuple(int(part) for part in match.group(1).split(".")) if match else None


def sqlalchemy_problem(python: Path, version: str | None) -> str | None:
    """Why SQLAlchemy ``version`` (found in ``python``) cannot run BiG-SCAPE 2.0.3, or ``None``.

    Refuses a SQLAlchemy that is not installed, one that is older than BiG-SCAPE's own requirement
    and one from the 2.1 series, which removed the ``Connection._execute_compiled`` that
    BiG-SCAPE's ``DB.init_run`` reaches (:data:`SQLALCHEMY_MIN_VERSION`). A ``funsuite-bigscape``
    built before the ``sqlalchemy=2.0.2`` pin of ``workflow/envs/bigscape.yaml`` (T94) resolved 2.1.
    """
    wanted = f">={'.'.join(map(str, SQLALCHEMY_MIN_VERSION))},<{'.'.join(map(str, SQLALCHEMY_BELOW_VERSION))}"
    fix = (
        f"The spec {BIGSCAPE_ENV_FILE} pins sqlalchemy={SQLALCHEMY_PIN}: 'funsuite setup --tools bigscape' "
        f"recreates '{BIGSCAPE_ENV_NAME}' from it (nothing is installed at run time)."
    )
    if version is None:
        return (
            f"SQLAlchemy is not installed for {python}, and BiG-SCAPE 2.0.3 needs sqlalchemy {wanted} "
            f"(it stores its run in an SQLite database). {fix}"
        )
    release = _release_tuple(version)
    if release is None or release < SQLALCHEMY_MIN_VERSION:
        return (
            f"SQLAlchemy {version} is installed for {python}, but BiG-SCAPE 2.0.3 needs sqlalchemy "
            f"{wanted} (its environment.yml pins {SQLALCHEMY_PIN}). {fix}"
        )
    if release >= SQLALCHEMY_BELOW_VERSION:
        return (
            f"SQLAlchemy {version} is installed for {python}, but BiG-SCAPE 2.0.3 needs sqlalchemy "
            f"{wanted}: SQLAlchemy 2.1 removed Connection._execute_compiled, which BiG-SCAPE's "
            "DB.init_run reaches with its compiled insert, so every run would fail at start with "
            f"'ObjectNotExecutableError: Not an executable object: StrSQLCompiler'. {fix}"
        )
    return None


def bigscape_runtime_problem() -> str | None:
    """Why :func:`bigscape_python` cannot run BiG-SCAPE 2, or ``None`` when it can.

    That is: no interpreter, no ``big-scape`` there, a version other than 2, or a SQLAlchemy outside
    the range BiG-SCAPE 2.0.3 runs with (:func:`sqlalchemy_problem`, T118). The setup health check,
    :func:`verify_bigscape_dependencies`, ``funsuite bigscape`` and the Snakemake ``onstart`` gate
    all read this one answer.
    """
    python = bigscape_python()
    hint = (
        f"BiG-SCAPE 2 lives only in its own conda env '{BIGSCAPE_ENV_NAME}' ({BIGSCAPE_ENV_FILE}, "
        f"bigscape=2.0.3): 'funsuite setup' creates it and stores {BIGSCAPE_ENV_VAR} in the funsuite "
        f"environments.{unset_variable_note(BIGSCAPE_ENV_VAR)} Nothing is installed at run time."
    )
    if python is None:
        return (
            f"BiG-SCAPE 2 is not installed in this Python environment ({sys.executable}) and "
            f"{BIGSCAPE_ENV_VAR} is not set. {hint}"
        )
    if not python.is_file():
        return f"{BIGSCAPE_ENV_VAR} names {env_bin_dir(BIGSCAPE_ENV_VAR)}, which has no python. {hint}"
    try:
        version = bigscape_version()
    except importlib.metadata.PackageNotFoundError:
        return f"BiG-SCAPE 2 (big-scape) is not installed for {python}. {hint}"
    if not version.startswith("2."):
        return (
            f"BiG-SCAPE {version} is installed ({python}), but FunSuite reads the BiG-SCAPE 2 "
            f"output layout (pinned bigscape=2.0.3). Recreate '{BIGSCAPE_ENV_NAME}' from "
            f"{BIGSCAPE_ENV_FILE}."
        )
    return sqlalchemy_problem(python, distribution_version(python, SQLALCHEMY_DISTRIBUTION))


def verify_bigscape_dependencies(pfam_path: Path | None = None, reference_dir: Path | None = None) -> None:
    """Verify BiG-SCAPE 2 (:func:`bigscape_runtime_problem`), its Pfam-A.hmm and, when one is
    configured, its reference directory.

    ``pfam_path`` / ``reference_dir`` are the explicit paths a run was given (see
    :func:`find_pfam_database` and :func:`find_bigscape_reference_dir`).

    Raises:
        RuntimeError: If the ``big_scape`` package is missing or not version 2, its SQLAlchemy is
            outside the supported range, Pfam-A.hmm is missing, an explicit reference directory
            holds no ``.gbk`` file, the retired ``FUNSUITE_BIGSCAPE_MIBIG`` is set (T130), or the
            MIBiG reference set every run compares with (T451, :func:`mibig_references_problem`) is
            not installed.
    """
    problem = bigscape_runtime_problem()
    if problem:
        raise RuntimeError(problem)

    try:
        find_pfam_database(pfam_path)
    except FileNotFoundError as err:
        raise RuntimeError(f"BiG-SCAPE Pfam database verification failed: {err}") from err
    try:
        find_bigscape_reference_dir(reference_dir)
    except (FileNotFoundError, RetiredVariableError) as err:
        raise RuntimeError(f"BiG-SCAPE reference directory verification failed: {err}") from err
    mibig_problem = mibig_references_problem()
    if mibig_problem:
        raise RuntimeError(f"BiG-SCAPE MIBiG reference verification failed: {mibig_problem}")


#: Variables naming the Pfam-A.hmm BiG-SCAPE reads, in precedence order (T99: used alone).
PFAM_PATH_VARIABLES = ("FUNSUITE_PFAM_PATH", "PFAM_PATH")
#: Variable naming the reference GenBank directory passed as ``--reference-dir`` (T99: used alone).
#: BiG-SCAPE documents that option as "user defined, non-MIBiG" antiSMASH-processed reference BGCs;
#: its own MIBiG set comes from ``--mibig-version``, which FunSuite does not pass (T130).
REFERENCE_DIR_VARIABLE = "FUNSUITE_BIGSCAPE_REFERENCE_DIR"
#: What :data:`REFERENCE_DIR_VARIABLE` was called until T130. It named a MIBiG comparison that never
#: happened, so it is refused (never read as an alias) with a message naming the new variable.
RETIRED_REFERENCE_VARIABLE = "FUNSUITE_BIGSCAPE_MIBIG"


class RetiredVariableError(RuntimeError):
    """A variable FunSuite stopped reading is set: the run is refused, naming its replacement."""


def default_pfam_candidates() -> list[Path]:
    """Where a Pfam-A.hmm is looked for when none is named, in order.

    ``~/.funsuite/pfam/Pfam-A.hmm``, then the Pfam-A.hmm of every Pfam version of the antiSMASH
    databases (``antismash_database_dir() / "pfam" / <version>``, newest first), which
    ``download-antismash-databases`` presses.
    """
    candidates = [default_asset_root("pfam", HOME) / "Pfam-A.hmm"]
    as_pfam_dir = antismash_database_dir() / "pfam"
    if as_pfam_dir.is_dir():
        candidates += [ver_dir / "Pfam-A.hmm" for ver_dir in sorted(as_pfam_dir.iterdir(), reverse=True)]
    return candidates


def _explicit_path(custom: Path | str | None, flag: str, variables: tuple[str, ...]) -> tuple[Path, str] | None:
    """The path a caller or a variable names (``~`` expanded) and what named it, or ``None``."""
    if custom:
        return Path(custom).expanduser(), flag
    for variable in variables:
        value = os.environ.get(variable)
        if value:
            return Path(value).expanduser(), variable
    return None


def find_pfam_database(custom_path: Path | None = None) -> Path:
    """Locate the Pfam-A.hmm BiG-SCAPE reads.

    An explicit file is used alone, never replaced by a default (T99): ``custom_path``
    (``funsuite bigscape --pfam-path``), else ``FUNSUITE_PFAM_PATH``, else ``PFAM_PATH``. Only
    when none is set are :func:`default_pfam_candidates` searched.

    Returns:
        Path to Pfam-A.hmm

    Raises:
        FileNotFoundError: If the explicit file does not exist (the message names what set it
            and the default it replaced), or no default candidate exists.
    """
    explicit = _explicit_path(custom_path, "--pfam-path", PFAM_PATH_VARIABLES)
    if explicit is not None:
        path, source = explicit
        if path.is_file():
            return path
        default = next((c for c in default_pfam_candidates() if c.is_file()), None)
        instead = (
            f"FunSuite would otherwise read {default}"
            if default
            else "no default Pfam-A.hmm is installed either ('funsuite setup' installs antiSMASH's)"
        )
        # `funsuite bigscape --pfam-path` reaches the pre-flight as FUNSUITE_PFAM_PATH.
        note = " (which 'funsuite bigscape --pfam-path' sets)" if source == PFAM_PATH_VARIABLES[0] else ""
        raise FileNotFoundError(
            f"Pfam-A.hmm not found at {path}, the file named by {source}{note}. An explicit Pfam "
            f"file is never replaced by the default one ({instead}). Point {source} at an existing "
            "pressed Pfam-A.hmm, or unset it."
        )

    candidates = default_pfam_candidates()
    for p in candidates:
        if p.is_file():
            return p

    searched = ", ".join(str(c) for c in candidates) or "none"
    raise FileNotFoundError(
        f"Pfam-A.hmm not found on local disk (searched: {searched}; antiSMASH databases: "
        f"{antismash_database_dir()}). FunSuite enforces that all databases must be configured "
        "during installation: run 'funsuite setup', which downloads and presses antiSMASH's "
        "Pfam-A.hmm, or name an installed one with FUNSUITE_PFAM_PATH."
    )


#: The binary files ``hmmpress`` writes next to an HMM file.
PRESSED_SUFFIXES = (".h3f", ".h3i", ".h3m", ".h3p")


def pfam_is_pressed(pfam: Path) -> bool:
    """True when ``hmmpress`` output sits next to ``pfam``.

    BiG-SCAPE 2.0.3 presses an unpressed Pfam-A.hmm itself at the start of a run
    (``run_bigscape.py``: ``HMMer.are_profiles_pressed`` / ``HMMer.press``, about 1.5 GB), so an
    unpressed file would be configured at run time; ``funsuite setup`` presses it instead.
    """
    return all(pfam.with_name(pfam.name + suffix).is_file() for suffix in PRESSED_SUFFIXES)


def press_pfam(pfam: Path) -> None:
    """Press ``pfam`` exactly as BiG-SCAPE would (``pyhmmer.hmmer.hmmpress``; installation only)."""
    from pyhmmer.hmmer import hmmpress
    from pyhmmer.plan7 import HMMFile

    with HMMFile(pfam) as hmm_file:
        hmmpress(hmm_file, pfam)


def default_reference_dir_candidates() -> list[Path]:
    """Where a reference GenBank directory is looked for when none is named, in order:
    ``~/.funsuite/bigscape/mibig``, then ``<FUNSUITE_BIGSCAPE_ENV or this prefix>/share/bigscape/mibig``.

    The directory names keep ``mibig`` (T130): they predate the rename of the variable, an
    existing installation may hold references there, and renaming them would stop it being found.
    What they hold is the same non-MIBiG, antiSMASH-processed reference set as the variable names.
    """
    return [
        default_asset_root("bigscape", HOME) / "mibig",
        (env_prefix(BIGSCAPE_ENV_VAR) or Path(sys.prefix)) / "share" / "bigscape" / "mibig",
    ]


def _is_reference_dir(path: Path) -> bool:
    return path.is_dir() and any(path.glob("*.gbk"))


def find_bigscape_reference_dir(custom_dir: Path | None = None) -> Path | None:
    """Locate the antiSMASH-processed reference GenBank directory passed as ``--reference-dir``.

    The reference set is optional: ``None`` means none is configured and BiG-SCAPE runs without
    one. An explicit directory is used alone, never replaced by a default (T99): ``custom_dir``
    (``run_bigscape(reference_dir=...)``), else ``FUNSUITE_BIGSCAPE_REFERENCE_DIR``. Only when
    neither is set are :func:`default_reference_dir_candidates` searched, and the first holding a
    ``.gbk`` file is used.

    Raises:
        RetiredVariableError: If ``FUNSUITE_BIGSCAPE_MIBIG``, the name this variable had until
            T130, is set. It is never read as an alias, whatever its value: the message names
            :data:`REFERENCE_DIR_VARIABLE`.
        FileNotFoundError: If the explicit directory holds no ``.gbk`` file (the message names
            what set it and the default it replaced).
    """
    if os.environ.get(RETIRED_REFERENCE_VARIABLE):
        raise RetiredVariableError(
            f"{RETIRED_REFERENCE_VARIABLE} is no longer read: it was renamed {REFERENCE_DIR_VARIABLE}, "
            "because BiG-SCAPE's --reference-dir takes user-defined, non-MIBiG, antiSMASH-processed "
            "reference BGCs, not MIBiG, and the old name promised a MIBiG comparison FunSuite does "
            f"not make. Export {REFERENCE_DIR_VARIABLE} with the same directory instead, or unset "
            f"{RETIRED_REFERENCE_VARIABLE}. It is refused rather than read as an alias so that a "
            "run never uses a reference set you did not name."
        )
    explicit = _explicit_path(custom_dir, "the reference_dir argument", (REFERENCE_DIR_VARIABLE,))
    if explicit is not None:
        path, source = explicit
        if _is_reference_dir(path):
            return path
        default = next((c for c in default_reference_dir_candidates() if _is_reference_dir(c)), None)
        instead = (
            f"FunSuite would otherwise pass {default}"
            if default
            else "no default reference directory exists: unset, BiG-SCAPE runs without one"
        )
        raise FileNotFoundError(
            f"BiG-SCAPE reference directory {path}, named by {source}, holds no .gbk file (or "
            f"does not exist). An explicit directory is never replaced by the default one "
            f"({instead}). Point {source} at a directory of antiSMASH-processed GenBank files, "
            "or unset it."
        )

    for d in default_reference_dir_candidates():
        if _is_reference_dir(d):
            return d
    return None


# ---------------------------------------------------------------------------
# MIBiG references (T451, audit C12, decision 56 / Q9.3)
# ---------------------------------------------------------------------------

#: The MIBiG release BiG-SCAPE compares every run with (``--mibig-version``). It is the newest release for which the antiSMASH
#: team's processed GenBank set exists, the only kind BiG-SCAPE accepts (a raw MIBiG GenBank has no region features); there is
#: no antiSMASH-processed 5.0 (``mibig_json_5.0rc1`` is JSON only). So BiG-SCAPE stays on MIBiG 4.0 (as do antiSMASH's ClusterCompare
#: and CompaRiPPson), while the characterized references of BGC Annotate (T491) and the KnownClusterBlast data antiSMASH and the
#: MIBiG search read (T536, ``kcb_mibig5``) are MIBiG 5.0rc1, a pre-release.
MIBIG_VERSION = "4.0"
#: Why a single genome runs with references and reports a ``reference_family`` where the cohort reports a ``gcf_id``
#: (decision 56, Q9.3): BiG-SCAPE's families of one genome are made of the tool predictions of that genome and of nothing
#: else (the audit's 25 of 25 edges were the same locus seen by two tools), so they say nothing about a family. A family
#: that holds a MIBiG entry does say something.
GCF_MIN_GENOMES = 2
#: ``FUNSUITE_BIGSCAPE_DIR`` (default ``third_party/bigscape``): the MIBiG GenBank set ``funsuite setup`` installs.
BIGSCAPE_ASSET_TOOL = "bigscape"
#: The directory name BiG-SCAPE 2.0.3 looks for below its own package directory (``file_input/load_files.py``
#: ``get_mibig``: ``<big_scape>/MIBiG/mibig_antismash_<version>_gbk``). It uses a directory that is already there and
#: downloads one only when it is missing, which a run must never do (``AGENTS.md``): setup installs it, the pre-flight
#: refuses a run without it.
MIBIG_SET_DIR = f"mibig_antismash_{MIBIG_VERSION}_gbk"
MIBIG_MANIFEST_FILE = "funsuite_mibig_manifest.json"
#: The release archive of the antiSMASH-processed MIBiG 4.0 (63.0 MiB, 2,632 ``BGC*.gbk``, processed with antiSMASH 8 beta
#: 1, 2025-01-27). Size and sha256 are what ``funsuite setup`` checks before it extracts anything.
MIBIG_ARCHIVE_NAME = "mibig_antismash_4.0_gbk_as8b1.tar.bz2"
MIBIG_ARCHIVE_URL = f"https://dl.secondarymetabolites.org/mibig/{MIBIG_ARCHIVE_NAME}"
MIBIG_ARCHIVE_SIZE = 66068532
MIBIG_ARCHIVE_SHA256 = "cf7e27514197983c814fbe2b6ade68e723311d10e2f12b2583447192ad6d3310"
MIBIG_ARCHIVE_TOP = "mibig_antismash_4.0_gbk_as8b1"
MIBIG_RECORDS = 2632
MIBIG_PROCESSED_WITH = "antiSMASH 8.0 beta 1 (as8b1)"
MIBIG_LICENCE = "CC BY 4.0 (MIBiG's licence; the antiSMASH-processed files are derived from it)"
MIBIG_REFERENCE_SET = f"MIBiG {MIBIG_VERSION}, antiSMASH-processed GenBank ({MIBIG_PROCESSED_WITH})"
_MIBIG_ENTRY = re.compile(r"BGC\d{7}")
_MIBIG_MEMBER = re.compile(rf"{re.escape(MIBIG_ARCHIVE_TOP)}/(?P<name>BGC\d{{7}}\.gbk)")
SETUP_HINT_MIBIG = "Run 'funsuite setup --tools bigscape' (nothing is downloaded at run time)."


def mibig_asset_root() -> Path:
    """The directory ``funsuite setup`` installs the MIBiG set in: ``FUNSUITE_BIGSCAPE_DIR``, else ``third_party/bigscape``."""
    return tool_asset_root(BIGSCAPE_ASSET_TOOL)


def mibig_set_dir() -> Path:
    return mibig_asset_root() / MIBIG_SET_DIR


def is_mibig_record(stem: str) -> bool:
    """True for the name BiG-SCAPE gives a MIBiG entry's record (the GenBank file stem: ``BGC0000001``)."""
    return _MIBIG_ENTRY.fullmatch(stem) is not None


def _sha256_stream(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_mibig_manifest(root: Path | None = None) -> dict[str, Any] | None:
    """The manifest ``funsuite setup`` wrote beside the set, or ``None`` when it is missing or not a JSON object."""
    path = (root or mibig_asset_root()) / MIBIG_MANIFEST_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def mibig_set_problem(*, deep: bool = False) -> str | None:
    """Why the installed MIBiG GenBank set is not the pinned one, or ``None`` when it is.

    A run checks the manifest (this release, this archive) and that every file it lists is there at its recorded size;
    ``deep`` (``funsuite setup``) also compares each file's sha256.
    """
    root = mibig_asset_root()
    where = f"{root}{asset_root_hint(BIGSCAPE_ASSET_TOOL)}"
    manifest = read_mibig_manifest(root)
    if manifest is None:
        return (
            f"The MIBiG {MIBIG_VERSION} reference set of BiG-SCAPE is not installed ({where} has no {MIBIG_MANIFEST_FILE}). "
            f"Every BiG-SCAPE run compares the genome with it (T451). {SETUP_HINT_MIBIG}"
        )
    source = manifest.get("source") or {}
    if manifest.get("mibig_version") != MIBIG_VERSION or source.get("sha256") != MIBIG_ARCHIVE_SHA256:
        return (
            f"The MIBiG set in {where} is release {manifest.get('mibig_version')!r} from archive sha256 "
            f"{source.get('sha256')!r}, not the pinned MIBiG {MIBIG_VERSION} ({MIBIG_ARCHIVE_NAME}, sha256 "
            f"{MIBIG_ARCHIVE_SHA256}). {SETUP_HINT_MIBIG}"
        )
    files = manifest.get("files")
    directory = root / str(manifest.get("directory") or MIBIG_SET_DIR)
    if not isinstance(files, dict) or len(files) != MIBIG_RECORDS or not directory.is_dir():
        return (
            f"The MIBiG {MIBIG_VERSION} set in {where} is incomplete (its manifest lists "
            f"{len(files) if isinstance(files, dict) else 0} of {MIBIG_RECORDS} records, or {directory.name} is missing). "
            f"{SETUP_HINT_MIBIG}"
        )
    bad: list[str] = []
    for name, entry in sorted(files.items()):
        path = directory / name
        try:
            size, digest = int(entry[0]), str(entry[1])
            ok = path.is_file() and path.stat().st_size == size and (not deep or _sha256_stream(path) == digest)
        except (OSError, TypeError, ValueError, IndexError):
            ok = False
        if not ok:
            bad.append(name)
    if bad:
        return (
            f"{len(bad)} MIBiG {MIBIG_VERSION} record(s) in {where} are missing or not what the manifest recorded "
            f"(first: {', '.join(bad[:3])}). {SETUP_HINT_MIBIG}"
        )
    return None


def mibig_env_link() -> Path | None:
    """Where BiG-SCAPE looks for the set: ``<big_scape package>/MIBiG/<MIBIG_SET_DIR>`` of its own interpreter."""
    python = bigscape_python()
    package = module_location(python, "big_scape") if python is not None else None
    return package / "MIBiG" / MIBIG_SET_DIR if package is not None else None


def mibig_link_problem() -> str | None:
    """Why BiG-SCAPE would not read the installed set (it would download one), or ``None``.

    ``get_mibig`` of BiG-SCAPE 2.0.3 uses the directory ``<big_scape>/MIBiG/mibig_antismash_<version>_gbk`` when it exists
    and scrapes the MIBiG download page when it does not. Setup makes that directory a link to the pinned set; a rebuilt
    ``funsuite-bigscape`` has none until ``funsuite setup`` runs again.
    """
    link = mibig_env_link()
    if link is None:
        return None  # no interpreter: bigscape_runtime_problem says so
    target = mibig_set_dir()
    try:
        same = link.exists() and os.path.samefile(link, target)
    except OSError:
        same = False
    if not same:
        return (
            f"BiG-SCAPE would not find the MIBiG {MIBIG_VERSION} set: {link} is not the installed set {target} "
            f"(BiG-SCAPE downloads a missing MIBiG set at run time, which FunSuite never allows). {SETUP_HINT_MIBIG}"
        )
    return None


def mibig_references_problem(*, deep: bool = False) -> str | None:
    """Why a run cannot compare with MIBiG, or ``None``: the pinned set is installed and BiG-SCAPE reads it."""
    return mibig_set_problem(deep=deep) or mibig_link_problem()


def _mibig_manifest_sha256() -> str | None:
    """sha256 of the installed set's manifest (it names every record's size and sha256), for the cache key."""
    path = mibig_asset_root() / MIBIG_MANIFEST_FILE
    try:
        return _sha256_stream(path)
    except OSError:
        return None


def _safe_member(member: tarfile.TarInfo) -> str | None:
    """The file name of an archive member that is one of the expected ``BGC<7 digits>.gbk`` regular files, else ``None``."""
    match = _MIBIG_MEMBER.fullmatch(member.name)
    return match["name"] if match and member.isreg() else None


def install_mibig_references(
    reporter: PipelineReporter | None = None,
    fetch: Any = None,
) -> Path:
    """Download, check and install the pinned MIBiG set, and link it where BiG-SCAPE looks (``funsuite setup`` only).

    The archive is refused unless its size and sha256 are the pinned ones; only ``BGC<7 digits>.gbk`` regular files of
    the expected directory are written (never a path from the archive); the set is built beside its final place and
    moved in whole, so an interrupted setup leaves nothing half installed. Nothing is replaced when the installed set
    already is the pinned one. ``fetch(url, path)`` is the download (tests).
    """
    from .refhits_db import download

    fetch = fetch or download
    say = (lambda message: reporter.progress(message)) if reporter else (lambda message: print(f"  • {message}"))
    root = mibig_asset_root()
    root.mkdir(parents=True, exist_ok=True)
    if mibig_set_problem(deep=True) is None:
        say(f"MIBiG {MIBIG_VERSION} reference set already installed and verified: {mibig_set_dir()}")
    else:
        staging = Path(tempfile.mkdtemp(prefix=".mibig-incoming-", dir=root))
        try:
            archive = staging / MIBIG_ARCHIVE_NAME
            say(f"Downloading {MIBIG_ARCHIVE_URL} ({MIBIG_ARCHIVE_SIZE / 2**20:.1f} MiB)")
            size, digest = fetch(MIBIG_ARCHIVE_URL, archive)
            if size != MIBIG_ARCHIVE_SIZE or digest != MIBIG_ARCHIVE_SHA256:
                raise RuntimeError(
                    f"{MIBIG_ARCHIVE_URL}: size {size} sha256 {digest}, pinned {MIBIG_ARCHIVE_SIZE} {MIBIG_ARCHIVE_SHA256}; "
                    "the download was deleted and nothing was installed. Review the pin in src/funsuite_bgc_np/bigscape.py."
                )
            built = staging / MIBIG_SET_DIR
            built.mkdir()
            files: dict[str, list[Any]] = {}
            with tarfile.open(archive, "r:bz2") as tar:
                for member in tar:
                    name = _safe_member(member)
                    if name is None:
                        continue
                    source = tar.extractfile(member)
                    if source is None:
                        continue
                    with source, open(built / name, "wb") as sink:
                        shutil.copyfileobj(source, sink)
                    files[name] = [(built / name).stat().st_size, _sha256_stream(built / name)]
            if len(files) != MIBIG_RECORDS:
                raise RuntimeError(f"{MIBIG_ARCHIVE_NAME} holds {len(files)} MIBiG records, pinned {MIBIG_RECORDS}.")
            manifest = {
                "mibig_version": MIBIG_VERSION,
                "processed_with": MIBIG_PROCESSED_WITH,
                "licence": MIBIG_LICENCE,
                "source": {
                    "name": MIBIG_ARCHIVE_NAME,
                    "url": MIBIG_ARCHIVE_URL,
                    "size": MIBIG_ARCHIVE_SIZE,
                    "sha256": MIBIG_ARCHIVE_SHA256,
                },
                "directory": MIBIG_SET_DIR,
                "records": len(files),
                "bytes": sum(entry[0] for entry in files.values()),
                "files": dict(sorted(files.items())),
            }
            (staging / MIBIG_MANIFEST_FILE).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
            final = root / MIBIG_SET_DIR
            if final.exists():
                shutil.rmtree(final)
            os.replace(built, final)
            os.replace(staging / MIBIG_MANIFEST_FILE, root / MIBIG_MANIFEST_FILE)
            say(f"Installed MIBiG {MIBIG_VERSION}: {len(files)} records in {final}")
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    link = mibig_env_link()
    if link is None:
        raise RuntimeError(f"BiG-SCAPE is not importable by its interpreter: {bigscape_runtime_problem()}")
    target = mibig_set_dir()
    if link.is_symlink() or link.exists():
        if link.is_symlink() and os.path.samefile(link, target):
            say(f"BiG-SCAPE already reads the MIBiG set through {link}")
            return target
        if not link.is_symlink():
            raise RuntimeError(
                f"{link} is a real directory, not a link to {target}: BiG-SCAPE would read what is in it (a set it downloaded "
                "itself, unverified). Remove it, then run 'funsuite setup --tools bigscape' again."
            )
        link.unlink()
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target, target_is_directory=True)
    say(f"BiG-SCAPE reads the MIBiG set through {link} -> {target}")
    return target


def sanitize_locus_tag(val: str) -> str:
    """Sanitize identifier to comply with GenBank LOCUS <= 16 characters."""
    clean = "".join(c if c.isalnum() or c == "_" else "_" for c in val)
    return clean[:16] if clean else "BGC_CLUSTER"


def staged_record_stem(tool_name: str, scaffold: str, original_id: str) -> str:
    """File stem of a candidate BGC staged for BiG-SCAPE: ``<tool>_<scaffold>_<original id>``.

    BiG-SCAPE reports it in the ``GBK`` column of its clustering and network files. The
    scaffold is part of it because original IDs are not unique per sample (antiSMASH
    numbers regions per record: ``region001`` exists on every scaffold with a region).
    Characters outside ``[A-Za-z0-9._-]`` become ``_``.
    """
    return re.sub(r"[^A-Za-z0-9._-]", "_", f"{tool_name}_{scaffold}_{original_id}")


def _cds_is_pseudo(feat: SeqFeature) -> bool:
    """CDS flagged ``/pseudo`` or ``/pseudogene`` (no functional translation)."""
    return "pseudo" in feat.qualifiers or "pseudogene" in feat.qualifiers


def _cds_has_translation(feat: SeqFeature) -> bool:
    return any(v is not None and str(v).strip() for v in feat.qualifiers.get("translation", []))


def _cds_label(feat: SeqFeature) -> str:
    """Name of a CDS in a skip reason: its locus tag, protein id or gene, else its 1-based span."""
    for key in ("locus_tag", "protein_id", "gene"):
        value = feat.qualifiers.get(key, [None])[0]
        if value:
            return str(value)
    return f"CDS {int(feat.location.start) + 1}..{int(feat.location.end)}"


def _stage_cds(feat: SeqFeature, record_seq: Any) -> str | None:
    """Give a CDS the ``/translation`` BiG-SCAPE reads, or return why it cannot be staged.

    A declared ``/translation`` is kept (the assembly's own annotation). Otherwise the protein is
    derived from ``record_seq`` by ``consolidation.genome_io.derive_cds_translation``: exons in
    transcript order, ``/codon_start`` and ``/transl_table`` honoured, no truncation at an
    internal stop. A CDS flagged ``/pseudo`` or without a derivable protein is left out.
    """
    # Imported here: consolidation.etl imports this module at import time.
    from .consolidation.genome_io import derive_cds_translation

    if _cds_is_pseudo(feat):
        return "flagged /pseudo (no functional translation)"
    if _cds_has_translation(feat):
        return None
    protein, reason = derive_cds_translation(feat, record_seq)
    if protein is None:
        return f"no derivable translation ({reason})"
    feat.qualifiers["translation"] = [protein]
    return None


@dataclass
class StagingResult:
    """What :func:`stage_predicted_bgcs` wrote, and the CDS it left out of each staged record.

    ``skipped_cds`` maps a staged record stem to ``"<CDS>: <reason>"`` entries: CDS flagged
    ``/pseudo``, CDS without a derivable translation and, for a slice of the assembly, CDS that
    cross the candidate's boundary (a partial gene is not staged).
    """

    files: list[Path] = field(default_factory=list)
    skipped_cds: dict[str, list[str]] = field(default_factory=dict)

    @property
    def cds_skipped(self) -> int:
        return sum(len(reasons) for reasons in self.skipped_cds.values())


def stage_predicted_bgcs(
    raw_bgcs: list[Any],
    assembly_records: dict[str, SeqRecord] | None,
    staging_dir: Path,
) -> StagingResult:
    """Stage candidate BGCs as standardized BiG-SCAPE compliant GenBank files.

    Ensures every staged .gbk record:
    - Is named ``<tool>_<scaffold>_<original id>.gbk`` (``staged_record_stem``) and has a
      valid LOCUS line <= 16 characters; two candidates with the same name raise
      ``ValueError`` instead of overwriting each other.
    - Is the candidate's own GenBank file (``gbk_path``, antiSMASH's region) when it has one. One
      that is missing, malformed or empty raises ``ValueError`` naming it: it is never replaced
      by a slice of the assembly, which lacks the region features BiG-SCAPE bins by (T114).
    - Has CDS features with a /translation (BiG-SCAPE's Pfam scan reads it): the declared one,
      or one derived by ``derive_cds_translation`` (:func:`_stage_cds`). CDS flagged /pseudo
      or without a derivable translation are left out rather than staged with an empty,
      truncated or invented sequence.
    - Keeps the exon structure of a slice of the assembly: Biopython record slicing re-bases
      every location (``CompoundLocation`` parts included) and keeps only the CDS lying wholly
      inside the candidate; a CDS crossing its boundary is left out, not clipped.
    - Marks core genes only where a tool's own record does. BiG-SCAPE treats ``gene_kind="biosynthetic"``
      as a core gene (``CDS.is_core``; on a record without antiSMASH's structured comment, which it reads
      as antiSMASH 4, also ``/sec_met="Kind: biosynthetic"``): antiSMASH's region GenBank keeps the
      ``/gene_kind`` antiSMASH wrote, and a slice of the assembly keeps only the identity of each input
      gene model (``consolidation.genome_io.keep_identity_qualifiers``, decision 34, T309), so an input
      ``/gene_kind``, ``/sec_met`` or any other functional note of the input never marks a core gene.
      FunSuite adds none either: a slice is compared on its full length, as upstream does.
    - Carries the source record's date, or none (Biopython's placeholder) for a slice of
      an undated assembly record.

    BiG-SCAPE reads every ``.gbk`` under ``staging_dir``, so ``.gbk`` files left there by
    an earlier staging are removed first. The CDS left out are listed per record in the
    returned :class:`StagingResult`.
    """
    # Imported here: consolidation.etl imports this module at import time.
    from .consolidation.genome_io import keep_identity_qualifiers

    staging_dir.mkdir(parents=True, exist_ok=True)
    for stale in staging_dir.glob("*.gbk"):
        stale.unlink()
    result = StagingResult()

    staged_by_stem: dict[str, str] = {}

    for bgc in raw_bgcs:
        tool_name = bgc.tool_name.replace(" ", "_")
        scaffold = bgc.scaffold
        file_stem = staged_record_stem(bgc.tool_name, scaffold, bgc.original_id)
        if file_stem in staged_by_stem:
            raise ValueError(
                f"Two candidate BGCs share the BiG-SCAPE record name {file_stem!r} "
                f"({staged_by_stem[file_stem]} and {bgc.tool_name}:{bgc.original_id}); "
                "each (tool, scaffold, original id) must be unique."
            )
        staged_by_stem[file_stem] = f"{bgc.tool_name}:{bgc.original_id}"
        out_file = staging_dir / f"{file_stem}.gbk"

        # 1. If BGC already has an existing .gbk file, read and standardize. That file is the
        # tool's own record: antiSMASH's region GenBank, whose region / protocluster features give
        # BiG-SCAPE the product it bins by and whose gene_kind qualifiers mark the core genes it
        # extends a comparison from (2.0.3 comparison/binning.py, comparable_region.py). A slice
        # of the assembly has neither: with --force-gbk BiG-SCAPE reads it as one artificial
        # region of product "other". A file that cannot be read is therefore an error naming it,
        # never a silent substitute record (T114).
        gbk_path = getattr(bgc, "gbk_path", None)
        if gbk_path:
            try:
                recs = list(SeqIO.parse(str(gbk_path), "genbank"))
            except (OSError, ValueError) as exc:  # a missing file; Biopython's parse errors, UnicodeDecodeError
                raise ValueError(
                    f"{bgc.tool_name}:{bgc.original_id}: its GenBank file {gbk_path} cannot be staged "
                    f"for BiG-SCAPE ({type(exc).__name__}: {exc}). It is not replaced by a slice of the "
                    "assembly, which lacks the tool's own region features; repair or regenerate that file."
                ) from exc
            if not recs:
                raise ValueError(
                    f"{bgc.tool_name}:{bgc.original_id}: its GenBank file {gbk_path} holds no GenBank record "
                    "and cannot be staged for BiG-SCAPE; repair or regenerate that file."
                )
            rec = recs[0]
            rec.name = sanitize_locus_tag(file_stem)
            # Keep the CDS with a declared or derivable protein; drop the others
            kept_features = []
            skipped: list[str] = []
            for feat in rec.features:
                if feat.type == "CDS":
                    reason = _stage_cds(feat, rec.seq)
                    if reason is not None:
                        skipped.append(f"{_cds_label(feat)}: {reason}")
                        continue
                kept_features.append(feat)
            rec.features = kept_features
            SeqIO.write(rec, str(out_file), "genbank")
            result.files.append(out_file)
            if skipped:
                result.skipped_cds[file_stem] = skipped
            continue

        # 2. Slice scaffold from assembly_records
        start = int(bgc.start)
        end = int(bgc.end)

        if assembly_records and scaffold in assembly_records:
            parent_rec = assembly_records[scaffold]
            s_idx = max(0, start - 1)
            e_idx = min(len(parent_rec.seq), end)
            # Biopython slicing keeps only the features lying wholly inside the window and
            # re-bases their locations, the parts of a CompoundLocation (exons) included.
            window = parent_rec[s_idx:e_idx]
            sub_seq = window.seq

            rec = SeqRecord(
                sub_seq,
                id=file_stem,
                name=sanitize_locus_tag(file_stem),
                description=f"Predicted BGC by {tool_name} on {scaffold}:{start}-{end}",
            )
            rec.annotations["molecule_type"] = "DNA"
            if parent_rec.annotations.get("date"):
                rec.annotations["date"] = parent_rec.annotations["date"]

            # Region feature
            rec.features.append(
                SeqFeature(
                    FeatureLocation(0, len(sub_seq)),
                    type="region",
                    qualifiers={
                        "tool": [tool_name],
                        "product": [getattr(bgc, "raw_class", "other")],
                    },
                )
            )

            skipped = [
                f"{_cds_label(feat)}: crosses the candidate boundary {scaffold}:{start}-{end}"
                for feat in parent_rec.features
                if feat.type == "CDS"
                and int(feat.location.start) < e_idx
                and int(feat.location.end) > s_idx
                and not (s_idx <= int(feat.location.start) and int(feat.location.end) <= e_idx)
            ]
            for feat in window.features:
                if feat.type != "CDS":
                    continue
                # _shift copied the qualifier dict: these assignments leave the parent unchanged. The input gives the
                # gene model its identity only (decision 34, T309): an input /gene_kind or /sec_met would make
                # BiG-SCAPE read the gene as a core gene, so every functional qualifier of the input is dropped.
                keep_identity_qualifiers(feat)
                lt = feat.qualifiers.get("locus_tag", [None])[0] or f"{file_stem}_cds_{int(feat.location.start)}"
                feat.qualifiers["locus_tag"] = [lt]
                reason = _stage_cds(feat, sub_seq)
                if reason is not None:
                    skipped.append(f"{lt}: {reason}")
                    continue
                rec.features.append(feat)

            SeqIO.write(rec, str(out_file), "genbank")
            result.files.append(out_file)
            if skipped:
                result.skipped_cds[file_stem] = skipped

    return result


def bigscape_sample_root(bs_dir: str | Path) -> Path | None:
    """The sample directory of a layout-2 tree that holds ``bs_dir`` (its BiG-SCAPE output folder); ``None`` for any other place (nothing is moved there).

    Two places write BiG-SCAPE's output in layout 2: the consolidation's ``c_step1_bgc_mining/bigscape/`` and the standalone command's
    ``c_step1_bgc_mining/tools/bigscape/``.
    """
    p = Path(bs_dir).expanduser().resolve()
    if p.parent.name == FOLDERS["bgc_mining"]:
        return p.parent.parent
    if p.parent.name == TOOLS_DIR and p.parent.parent.name == FOLDERS["bgc_mining"]:
        return p.parent.parent.parent
    return None


def bigscape_work_names(bs_dir: Path) -> list[Path]:
    """The files of a BiG-SCAPE output folder that are working data (T624): the SQLite database and each run's ``<label>_full.network``.

    Nothing reads the full network (the edges FunSuite keeps are the per-bin ``<bin>_c<cutoff>.network`` files of the run's cutoff folder) and the
    database is read only to see whether a run finished, which :func:`find_bigscape_db` does in ``z_work/`` too.
    """
    found = [bs_dir / f"{bs_dir.name}.db"]
    found.extend(sorted((bs_dir / "output_files").glob("*_full.network")))
    return [path for path in found if path.is_file()]


def stash_bigscape_working_files(bs_dir: str | Path) -> list[Path]:
    """Move the working data of a finished run to ``z_work/c_step1_bgc_mining/bigscape/`` (layout 2 only); the files moved."""
    p = Path(bs_dir).expanduser().resolve()
    root = bigscape_sample_root(p)
    if root is None:
        return []
    return [moved for path in bigscape_work_names(p) if (moved := stash_in_work(root, BGC_MINING_WORK_STEP, "bigscape", path))]


def restore_bigscape_database(bs_dir: str | Path) -> None:
    """Put the database back beside its output before BiG-SCAPE runs in the folder again, so its runs keep one shared database."""
    p = Path(bs_dir).expanduser().resolve()
    root = bigscape_sample_root(p)
    if root is None:
        return
    stashed = work_dir(root, BGC_MINING_WORK_STEP, "bigscape") / f"{p.name}.db"
    target = p / stashed.name
    if stashed.is_file() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(stashed), str(target))


def find_bigscape_db(bs_dir: str | Path) -> Path | None:
    """The SQLite database BiG-SCAPE 2 writes by default: ``<dir>/<dir name>.db``, or the copy a finished run left in ``z_work/`` (layout 2, T624)."""
    p = Path(bs_dir).expanduser().resolve()
    db = p / f"{p.name}.db"
    if db.is_file():
        return db
    root = bigscape_sample_root(p)
    if root is not None:
        stashed = work_dir(root, BGC_MINING_WORK_STEP, "bigscape") / db.name
        if stashed.is_file():
            return stashed
    return None


def run_cutoff_dir(output_dir: Path, run_label: str, cutoff: float) -> Path:
    """``output_files/<run label>_c<cutoff>`` (BiG-SCAPE formats the cutoff as a float)."""
    return output_dir / "output_files" / f"{run_label}_c{float(cutoff)}"


def find_run_labels(output_dir: str | Path, cutoff: float, label: str | None = None) -> list[str]:
    """BiG-SCAPE run labels with an output directory for ``cutoff``, oldest first.

    With ``label`` only runs launched with ``--label <label>`` count; without it every
    run does. Runs are ordered by the start time BiG-SCAPE put in the label.
    """
    root = Path(output_dir) / "output_files"
    if not root.is_dir():
        return []
    suffix = f"_c{float(cutoff)}"
    prefix = f"{re.escape(label)}_" if label else r"(?:.+_)?"
    pattern = re.compile(rf"{prefix}(?P<ts>{_RUN_TIMESTAMP})")
    found: list[tuple[str, str]] = []
    for entry in root.iterdir():
        if entry.is_dir() and entry.name.endswith(suffix):
            run_label = entry.name[: -len(suffix)]
            match = pattern.fullmatch(run_label)
            if match:
                found.append((match["ts"], run_label))
    return [run_label for _, run_label in sorted(found)]


def bigscape_run_completed(output_dir: str | Path, run_label: str) -> bool:
    """True when the output database records ``run_label`` with an ``end_time``."""
    db = find_bigscape_db(output_dir)
    if db is None:
        return False
    try:
        with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as conn:
            row = conn.execute(
                "SELECT end_time FROM run WHERE label = ? ORDER BY id DESC LIMIT 1", (run_label,)
            ).fetchone()
    except sqlite3.Error:
        return False
    return bool(row and row[0])


def bigscape_input_files(input_dir: Path) -> list[Path]:
    """The ``.gbk`` files BiG-SCAPE reads with ``--include-gbk '*'`` (recursive input mode)."""
    return sorted(Path(f) for f in glob.glob(os.path.join(input_dir, "**/*.gbk"), recursive=True))


@dataclass
class BigscapeSelection:
    """The GenBank files of a sample directory that BiG-SCAPE is given, and what was left out.

    ``files`` are the selected paths (sorted, absolute). ``elsewhere`` are ``.gbk`` files below a
    directory of another step or of consolidation (:data:`~funsuite_bgc_np.base.NON_MINING_RESULT_DIRS`)
    or below the output directory; ``whole_record`` are antiSMASH's combined GenBank files (T108, T147);
    ``undeclared`` are files outside the directories ``only`` named (T133); ``duplicates`` are
    files byte-identical to an earlier selected one (T133).
    """

    root: Path
    files: list[Path] = field(default_factory=list)
    elsewhere: list[Path] = field(default_factory=list)
    whole_record: list[Path] = field(default_factory=list)
    undeclared: list[Path] = field(default_factory=list)
    duplicates: list[Path] = field(default_factory=list)

    def summary(self) -> str:
        """One sentence: how many files were selected under ``root`` and how many were left out."""
        left = []
        if self.elsewhere:
            left.append(f"{len(self.elsewhere)} in results directories of other steps")
        if self.whole_record:
            left.append(f"{len(self.whole_record)} antiSMASH whole-record GenBank file(s)")
        if self.undeclared:
            left.append(f"{len(self.undeclared)} in directories the run does not declare (--only)")
        if self.duplicates:
            left.append(f"{len(self.duplicates)} byte-identical copy(ies) of a selected file")
        return (
            f"BiG-SCAPE input: {len(self.files)} GenBank file(s) under {self.root}"
            + (f"; left out: {', '.join(left)}" if left else "")
        )


#: antiSMASH's per-region GenBank file, ``<record id>.region<NNN>.gbk``
#: (``common/secmet/features/region/structures.py``, ``Region.write_to_genbank``, read in 8.0.4).
_ANTISMASH_REGION_FILE = re.compile(r"(?P<record>.+)\.region\d+\.gbk")
#: The delimiters of the ``antiSMASH-Data`` structured comment and the key that only a region file
#: carries (``region/helpers.py``, ``_build_annotations``: ``NOTE``, ``Orig. start`` and ``Orig. end``
#: are added to the extract of one region; ``main.py`` writes the combined file from the unextracted
#: records, so it has ``Version`` and ``Run date`` only). ``parsers/antismash.py`` reads the same block.
_ANTISMASH_DATA_START = "##antiSMASH-Data-START##"
_ANTISMASH_DATA_END = "##antiSMASH-Data-END##"
_REGION_EXTRACT_KEY = re.compile(r"\s*Orig\. start\s*::")


def _is_antismash_annotated_input(path: Path) -> bool:
    """Whether ``path`` was written by antiSMASH and is not the extract of a single region (T147).

    Reads the header of the first record only, up to ``FEATURES``: the file carries antiSMASH's
    ``antiSMASH-Data`` comment block and that block has no ``Orig. start`` (which antiSMASH adds to
    the ``<record>.region<NNN>.gbk`` extracts only). That is antiSMASH's combined GenBank, the
    annotated input with every record and every region, whatever the file is called: antiSMASH names
    it after the input file (or ``--output-basename``), not after a record. An unreadable file
    raises: it is not a file to skip in silence.
    """
    in_block = written_by_antismash = False
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(("FEATURES", "ORIGIN", "//")):
                break
            if _ANTISMASH_DATA_START in line:
                in_block = written_by_antismash = True
            elif _ANTISMASH_DATA_END in line:
                in_block = False
            elif in_block and _REGION_EXTRACT_KEY.match(line):
                return False
    return written_by_antismash


def _antismash_whole_records(files: Iterable[Path]) -> set[Path]:
    """antiSMASH's combined GenBank among ``files``: the annotated input, left out (T108, T147).

    It is looked for in a directory that holds antiSMASH region files (``<record>.region<NNN>.gbk``),
    where its records and regions are the region files' own. A ``.gbk`` there that is not a region
    file is left out when it is

    * ``<record>.gbk`` beside a ``<record>.region<NNN>.gbk`` (T108: the file of a single-record input
      named after its record; decided by name, so it needs no content), or
    * a file that antiSMASH wrote and that is not a region extract (:func:`_is_antismash_annotated_input`):
      the combined file of any input, named after the input file, whatever the number of records and
      regions it holds.

    BiG-SCAPE 2.0.3 cannot use that file, and ``--include-gbk '*'`` (which the wrapper needs, for the
    files of other tools) selects it. It reads the first record of a file only (``big_scape/genbank/
    gbk.py`` ``GBK.parse``, "Only the first will be considered") and then stops the whole run when
    that record has more than one ``region`` feature (``parse_as5up``: ``GBK file contains more than
    one region``) or none (``GBK file does not contain an antiSMASH region feature``); a first record
    with one region is read as a second copy of the region file's region. Its default
    ``--include-gbk cluster,region`` matches file names and skips it only when the input file's name
    lacks both words. A file that holds several ``region`` features and sits in a directory without
    region files is not touched: BiG-SCAPE's refusal is then the right message.
    """
    listed = list(files)
    region_files = {
        (path.parent, match["record"])
        for path in listed
        if (match := _ANTISMASH_REGION_FILE.fullmatch(path.name))
    }
    with_region_files = {directory for directory, _ in region_files}
    return {
        path
        for path in listed
        if path.parent in with_region_files
        and not _ANTISMASH_REGION_FILE.fullmatch(path.name)
        and ((path.parent, path.stem) in region_files or _is_antismash_annotated_input(path))
    }


def select_bigscape_inputs(
    input_dir: Path, exclude: Iterable[Path] = (), only: Iterable[str | Path] | None = None
) -> BigscapeSelection:
    """The ``.gbk`` files under ``input_dir`` that ``funsuite bigscape`` gives BiG-SCAPE (T108).

    Every ``.gbk`` below ``input_dir`` (BiG-SCAPE's recursive mode) except:

    * files below a directory named in ``base.NON_MINING_RESULT_DIRS`` (``consolidated/``,
      ``bigscape/``, ``predicted_bgcs/``, ``mibig_blast/``, ``corefinder/``, ``logs/``, ``bgc_annotate/``,
      ``chemical_structure/``, ``chemical_classification/``, ``bioactivity_properties/``, and the last three's names before
      the five-step renumbering; matched by lower-cased name at any
      depth below ``input_dir``) or below a path in ``exclude`` (the output directory): they are
      the results of other steps and of consolidation, so the selection is the same before and
      after the sample was consolidated, and never includes this run's own staged copies;
    * files outside the directories ``only`` names (``funsuite bigscape --only``, T133), when it
      is given: the ``bigscape_clustering`` rule reads the mining directories it declares, so the
      ``.gbk`` files of a tool that is no longer active but whose directory an earlier run left
      on disk are not read as current results. ``None`` (the default) restricts nothing;
    * antiSMASH's combined GenBank (the annotated input) in a directory of its region files, whatever it
      is named (:func:`_antismash_whole_records`, T108, T147);
    * a file whose bytes equal those of a file already selected (the first in sorted path
      order is kept, T133). BiG-SCAPE 2.0.3 drops them itself (``load_files.remove_duplicate_gbk``
      compares the SHA-256 of the file's content, ``GBK.parse``), so the results are the same
      either way; dropping them here keeps the staged copy, the cache key and the run manifest
      to the files BiG-SCAPE reads, each once. FunBGCeX writes every BGC GenBank twice, under
      ``all_clusters/`` and under ``results/<stem>_results/BGCs/``; no directory is named for that.

    ``consolidation`` stages its own directory of candidate records and does not use this: it gives
    :func:`run_bigscape` that directory, whose files are all read.
    """
    root = Path(input_dir).expanduser().resolve()
    skipped_roots = [Path(p).expanduser().resolve() for p in exclude]
    declared = declared_directories(root, only, "BiG-SCAPE --only") if only is not None else None
    selection = BigscapeSelection(root=root)
    candidates: list[Path] = []
    for path in bigscape_input_files(root):
        below = path.relative_to(root).parts[:-1]
        if any(part.lower() in NON_MINING_RESULT_DIRS for part in below) or outside_mining_tools(below) or any(
            path.resolve().is_relative_to(skipped) for skipped in skipped_roots
        ):
            selection.elsewhere.append(path)
        elif declared is not None and not any(path.is_relative_to(directory) for directory in declared):
            selection.undeclared.append(path)
        else:
            candidates.append(path)
    whole_records = _antismash_whole_records(candidates)
    first_with_content: dict[str, Path] = {}
    for path in candidates:
        if path in whole_records:
            selection.whole_record.append(path)
        elif (digest := _sha256_file(path)) in first_with_content:
            selection.duplicates.append(path)
        else:
            first_with_content[digest] = path
            selection.files.append(path)
    return selection


def stage_sample_inputs(
    input_dir: Path,
    output_dir: Path,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    only: Iterable[str | Path] | None = None,
) -> Path:
    """Copy the files :func:`select_bigscape_inputs` selects into ``<output_dir>/funsuite_input/``.

    BiG-SCAPE reads every ``.gbk`` below the directory it is given and cannot skip a directory,
    so a sample directory is never handed to it: the selected files are copied there, keeping
    their path relative to ``input_dir``, and that directory is the run's input. The staged list
    is what :func:`run_bigscape` hashes into its cache key and records as ``input_files`` in its
    manifest. ``.gbk`` files an earlier staging left there are removed first (that directory is
    FunSuite's; nothing else is touched). ``only`` limits the selection to those directories below
    ``input_dir`` (:func:`select_bigscape_inputs`, T133). Returns the staging directory.

    Raises:
        FileNotFoundError: If ``input_dir`` does not exist, or a directory ``only`` names does not.
        ValueError: If ``only`` names nothing or a directory outside ``input_dir``.
        RuntimeError: If no file is selected (the message says what was left out).
    """
    root = Path(input_dir).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"BiG-SCAPE input directory not found: {root}")
    staging = Path(output_dir).expanduser().resolve() / INPUT_DIR
    selection = select_bigscape_inputs(root, exclude=[Path(output_dir)], only=only)
    if not selection.files:
        raise RuntimeError(f"No .gbk input for BiG-SCAPE under {root}. {selection.summary()}.")
    if staging.is_dir():
        for stale in staging.rglob("*.gbk"):
            stale.unlink()
        for directory in sorted((p for p in staging.rglob("*") if p.is_dir()), reverse=True):
            if not any(directory.iterdir()):
                directory.rmdir()  # children sort first; a directory holding another file stays
    for source in selection.files:
        target = staging / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    if reporter:
        reporter.progress(selection.summary(), log_file=log_file)
    return staging


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bigscape_cache_key(
    input_dir: Path,
    input_files: list[Path],
    *,
    label: str,
    cutoff: float,
    classify: str,
    mix: bool,
    include_singletons: bool,
    pfam_path: Path,
    reference_dir: Path | None,
    version: str,
    mibig_version: str | None = None,
    mibig_manifest_sha256: str | None = None,
) -> str:
    """Hash of the run label, cutoff, other result-changing options, the seeds and every input file.

    The MIBiG release and the sha256 of the manifest of the installed set (T451) are part of it: a run compared with another
    reference set is another run.
    """
    digest = hashlib.sha256()
    params = {
        "label": label,
        "cutoff": float(cutoff),
        "classify": classify,
        "mix": mix,
        "include_singletons": include_singletons,
        "pfam_path": str(pfam_path),
        "reference_dir": str(reference_dir) if reference_dir else None,
        "version": version,
        "mibig_version": mibig_version,
        "mibig_manifest_sha256": mibig_manifest_sha256,
        "hash_seed": BIGSCAPE_HASH_SEED,
        "numpy_seed": BIGSCAPE_NUMPY_SEED,
    }
    digest.update(json.dumps(params, sort_keys=True).encode())
    for f in input_files:
        digest.update(f"\0{f.relative_to(input_dir).as_posix()}\0{_sha256_file(f)}".encode())
    return digest.hexdigest()


def _reusable_manifest(output_dir: Path, manifest_path: Path) -> dict[str, Any] | None:
    """The manifest of a finished run with the same cache key, if its output is intact."""
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        run_label = manifest["run_label"]
        cutoff = float(manifest["cutoff"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if run_cutoff_dir(output_dir, run_label, cutoff).is_dir() and bigscape_run_completed(output_dir, run_label):
        return manifest
    return None


def run_bigscape(
    input_dir: str | Path,
    output_dir: str | Path,
    pfam_path: Path | None = None,
    reference_dir: Path | None = None,
    cores: int | None = None,
    cutoff: float = TOOL_DEFAULTS["bigscape"]["cutoff"],
    classify: str = TOOL_DEFAULTS["bigscape"]["classify"],
    label: str = DEFAULT_LABEL,
    mix: bool = False,
    include_singletons: bool = False,
    force_gbk: bool = True,
    no_trees: bool = True,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    timeout_min: float | None = None,
    time_limit: TimeLimit | None = None,
    mibig_version: str | None = MIBIG_VERSION,
) -> BigscapeRun:
    """Execute ``big_scape``'s ``cluster`` over the ``.gbk`` files of ``input_dir``.

    The command is ``<python> -c <launcher> cluster ...`` (:func:`bigscape_launcher_command`): the
    launcher seeds numpy's global generator and runs upstream's ``big_scape.__main__`` unchanged, so
    the arguments and the exit code are the ones of ``python -m big_scape cluster ...``.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["bigscape"]``) stops the run
    past that many minutes, killing BiG-SCAPE and its workers (T88); ``time_limit`` is a budget
    already running (consolidation's), used instead.

    A completed run is reused only when a FunSuite manifest in
    ``<output_dir>/funsuite_runs/`` has the same cache key (label, cutoff, classify, mix,
    singletons, Pfam/reference paths, BiG-SCAPE version, ``BIGSCAPE_HASH_SEED``,
    ``BIGSCAPE_NUMPY_SEED`` and the content of every input file) and BiG-SCAPE's database records
    that run as finished.

    BiG-SCAPE runs with ``PYTHONHASHSEED=BIGSCAPE_HASH_SEED`` whatever the caller's environment
    holds and whatever ``cores`` is (T111): with it the distances and edges of a run over the same
    files, listed in the same order by the file system, are identical at any core count. Its
    families, which BiG-SCAPE calls with an Affinity Propagation that has no ``random_state``, are
    reproducible because the launcher seeds numpy's global generator with ``BIGSCAPE_NUMPY_SEED``
    (T135): one reproducible tie-breaking outcome, FunSuite's choice, not a better one (see
    ``docs/bgc_mining.md``, *Reproducibility*).

    ``pfam_path`` and ``reference_dir`` are used alone when given, like ``FUNSUITE_PFAM_PATH``
    and ``FUNSUITE_BIGSCAPE_REFERENCE_DIR`` (:func:`find_pfam_database`,
    :func:`find_bigscape_reference_dir`).

    ``mibig_version`` (default :data:`MIBIG_VERSION`, T451) passes BiG-SCAPE's own ``--mibig-version``: the run compares
    the input with the antiSMASH-processed MIBiG entries that ``funsuite setup`` installed
    (:func:`mibig_references_problem`), so that a family can hold a reference and the genome's BGCs report a
    ``reference_family``. ``None`` runs without references (only a caller that reads no reference family: the pre-flight
    still checks the set).

    Raises:
        ValueError: On an invalid label or classify mode, or ``classify="none"`` without
            ``mix`` (BiG-SCAPE would refuse: no bin to compare).
        FileNotFoundError: If ``input_dir`` does not exist.
        RuntimeError: If there is no ``.gbk`` input, BiG-SCAPE is not installed, the Pfam-A.hmm
            is missing, an explicit reference directory holds no ``.gbk`` file, the retired
            ``FUNSUITE_BIGSCAPE_MIBIG`` is set, BiG-SCAPE exits non-zero, or finishes without the
            run's cutoff directory.
    """
    if not _LABEL_PATTERN.fullmatch(label or ""):
        raise ValueError(f"Invalid BiG-SCAPE label {label!r}: use letters, digits, '_', '.', '-'.")
    if classify not in CLASSIFY_MODES:
        raise ValueError(f"Invalid BiG-SCAPE --classify {classify!r}: expected one of {', '.join(CLASSIFY_MODES)}.")
    if classify == "none" and not mix:
        raise ValueError("BiG-SCAPE --classify none needs mix=True; otherwise no bin is compared.")

    in_p = Path(input_dir).expanduser().resolve()
    out_p = Path(output_dir).expanduser().resolve()
    if not in_p.is_dir():
        raise FileNotFoundError(f"BiG-SCAPE input directory not found: {in_p}")
    input_files = bigscape_input_files(in_p)
    if not input_files:
        raise RuntimeError(f"No .gbk input for BiG-SCAPE under {in_p}.")

    verify_bigscape_dependencies(pfam_path=pfam_path, reference_dir=reference_dir)
    version = bigscape_version()
    python = bigscape_python() or Path(sys.executable)
    # An explicit Pfam file or reference directory is used alone (T99); an unusable one has
    # already failed the verification above instead of being replaced or dropped.
    resolved_pfam = find_pfam_database(pfam_path)
    resolved_reference = find_bigscape_reference_dir(reference_dir)
    cutoff = float(cutoff)

    out_p.mkdir(parents=True, exist_ok=True)
    cache_key = bigscape_cache_key(
        in_p,
        input_files,
        label=label,
        cutoff=cutoff,
        classify=classify,
        mix=mix,
        include_singletons=include_singletons,
        pfam_path=resolved_pfam,
        reference_dir=resolved_reference,
        version=version,
        mibig_version=mibig_version,
        mibig_manifest_sha256=_mibig_manifest_sha256() if mibig_version else None,
    )
    manifest_path = out_p / MANIFEST_DIR / f"{cache_key}.json"

    # 1. Reuse a finished run with the same label, cutoff, options and inputs
    manifest = _reusable_manifest(out_p, manifest_path)
    if manifest is not None:
        msg = f"Reused completed BiG-SCAPE run {manifest['run_label']} (cutoff {cutoff}): {out_p}"
        if reporter:
            reporter.progress(msg, log_file=log_file)
        else:
            print(f"  • {msg}")
        return BigscapeRun(
            output_dir=out_p,
            run_label=manifest["run_label"],
            label=label,
            cutoff=cutoff,
            classify=classify,
            mix=mix,
            version=version,
            reused=True,
            command=list(manifest.get("command", [])),
            mibig_version=mibig_version,
        )

    cmd: list[str] = [
        *bigscape_launcher_command(python),
        "cluster",
        "-i",
        str(in_p),
        "-o",
        str(out_p),
        "-p",
        str(resolved_pfam),
        "--label",
        label,
        "--classify",
        classify,
        "--gcf-cutoffs",
        str(cutoff),
        "--include-gbk",
        "*",
        "--quiet",
    ]

    # BiG-SCAPE's own CPU option, always stated: `cores=None` is every available CPU (T100).
    cmd.extend(["--cores", str(resolve_cpus(cores))])
    if no_trees:
        cmd.append("--no-trees")
    if force_gbk:
        cmd.append("--force-gbk")
    if mix:
        cmd.append("--mix")
    if include_singletons:
        cmd.append("--include-singletons")
    if resolved_reference is not None:
        cmd.extend(["--reference-dir", str(resolved_reference)])
    if mibig_version:
        cmd.extend(["--mibig-version", mibig_version])

    if reporter:
        reporter.progress(
            f"Executing BiG-SCAPE {version} (label={label}, classify={classify}, cutoff={cutoff}) "
            f"on {len(input_files)} GenBank file(s) in {in_p.name}...",
            log_file=log_file,
        )

    restore_bigscape_database(out_p)
    earlier_runs = set(find_run_labels(out_p, cutoff, label))
    limit = time_limit or TimeLimit.start("bigscape", timeout_min, tool=f"BiG-SCAPE {version}")
    # The caller's PYTHONHASHSEED is replaced, not honoured: reuse assumes this value (T111).
    env = {**tool_subprocess_env(python.parent), "PYTHONHASHSEED": BIGSCAPE_HASH_SEED}
    res = run_process(cmd, capture_output=True, text=True, env=env, limit=limit)
    if res.returncode != 0:
        err_msg = (res.stderr.strip() or res.stdout.strip())[-1500:]
        raise RuntimeError(
            f"BiG-SCAPE execution failed (exit {res.returncode}): {err_msg}\n"
            f"Command: {' '.join(cmd)}\n"
            f"BiG-SCAPE log: {out_p}/{label}_<timestamp>.log"
        )

    new_runs = [rl for rl in find_run_labels(out_p, cutoff, label) if rl not in earlier_runs]
    if not new_runs:
        raise RuntimeError(
            f"BiG-SCAPE exited 0 but wrote no output_files/{label}_<timestamp>_c{cutoff} directory under {out_p}."
        )
    run_label = new_runs[-1]
    if not bigscape_run_completed(out_p, run_label):
        raise RuntimeError(f"BiG-SCAPE run {run_label} is not recorded as finished in {out_p.name}.db.")
    stash_bigscape_working_files(out_p)  # layout 2: the database and the full network are working data (T624)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "cache_key": cache_key,
                "run_label": run_label,
                "label": label,
                "cutoff": cutoff,
                "classify": classify,
                "mix": mix,
                "include_singletons": include_singletons,
                "mibig_version": mibig_version,
                "bigscape_version": version,
                # What FunSuite fixes in the BiG-SCAPE process: the variable, and numpy's global seed
                # (`numpy.random.seed`, set by the launcher in `command`, not an environment variable).
                "environment": {"PYTHONHASHSEED": BIGSCAPE_HASH_SEED, "numpy.random.seed": BIGSCAPE_NUMPY_SEED},
                "command": cmd,
                "input_files": [f.relative_to(in_p).as_posix() for f in input_files],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return BigscapeRun(
        output_dir=out_p,
        run_label=run_label,
        label=label,
        cutoff=cutoff,
        classify=classify,
        mix=mix,
        version=version,
        reused=False,
        command=cmd,
        mibig_version=mibig_version,
    )


def parse_bigscape_results(
    bigscape_dir: str | Path,
    cutoff: float = TOOL_DEFAULTS["bigscape"]["cutoff"],
    run_label: str | None = None,
    label: str | None = None,
    mix: bool = False,
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Read the GCFs and below-cutoff edges of one BiG-SCAPE 2 run at one cutoff.

    ``run_label`` selects the run (``<label>_<timestamp>``); without it the newest run
    with a ``c<cutoff>`` directory is read (only runs labelled ``label`` when given).
    With ``mix`` only the ``mix`` bin is read, otherwise every classification bin: a
    record sits in exactly one of them (FunSuite never passes ``--hybrids-off``).

    Returns:
        ``({GBK stem: "FAM_xxxxx"}, [edge, ...])``; an edge is ``{"source", "target"}``
        (GBK stems) plus ``distance``, ``jaccard``, ``adjacency``, ``dss`` and ``bin``.
        Records culled as singletons have no family.

    Raises:
        FileNotFoundError: If the run, its cutoff directory or a bin's clustering file
            is missing.
    """
    bs_dir = Path(bigscape_dir).expanduser().resolve()
    if run_label is None:
        run_labels = find_run_labels(bs_dir, cutoff, label)
        if not run_labels:
            raise FileNotFoundError(
                f"No BiG-SCAPE run with cutoff {float(cutoff)}"
                f"{f' and label {label}' if label else ''} under {bs_dir / 'output_files'}."
            )
        run_label = run_labels[-1]
    cutoff_dir = run_cutoff_dir(bs_dir, run_label, cutoff)
    if not cutoff_dir.is_dir():
        raise FileNotFoundError(f"BiG-SCAPE run output not found: {cutoff_dir}")

    c = f"c{float(cutoff)}"
    gcf_map: dict[str, str] = {}
    edges: list[dict[str, Any]] = []
    for bin_dir in sorted(p for p in cutoff_dir.iterdir() if p.is_dir()):
        if (bin_dir.name == "mix") != mix:
            continue
        clustering = bin_dir / f"{bin_dir.name}_clustering_{c}.tsv"
        if not clustering.is_file():
            raise FileNotFoundError(f"BiG-SCAPE bin {bin_dir.name} has no {clustering.name} in {cutoff_dir}")
        with open(clustering, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                gcf_map[row["GBK"]] = row["Family"]

        network = bin_dir / f"{bin_dir.name}_{c}.network"
        if network.is_file():
            with open(network, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    edges.append(
                        {
                            "source": row["GBK_a"],
                            "target": row["GBK_b"],
                            "distance": float(row["distance"]),
                            "jaccard": float(row["jaccard"]),
                            "adjacency": float(row["adjacency"]),
                            "dss": float(row["dss"]),
                            "bin": bin_dir.name,
                        }
                    )

    return gcf_map, edges


def split_reference_edges(
    edges: list[dict[str, Any]], staged_stems: Iterable[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """``(edges with no MIBiG end, edges between a staged record and a MIBiG record)``.

    A run with ``--mibig-version`` writes the pairs of the staged candidates and the pairs of a candidate and a MIBiG entry
    to the same network files; ``metadata.bigscape.edges`` keeps the first kind (what it always held: the GCF network draws
    candidates), and the second gives a reference's distance (:func:`reference_family_members`). A pair of two MIBiG
    entries is in neither: BiG-SCAPE removes the components made of references alone.
    """
    staged = set(staged_stems)

    def is_reference(end: str) -> bool:
        return end not in staged and is_mibig_record(end)

    own: list[dict[str, Any]] = []
    reference: list[dict[str, Any]] = []
    for edge in edges:
        ends = (is_reference(edge["source"]), is_reference(edge["target"]))
        if not any(ends):
            own.append(edge)
        elif not all(ends):
            reference.append(edge)
    return own, reference


def reference_family_members(
    gcf_map: dict[str, str],
    reference_edges: list[dict[str, Any]],
    staged_stems: Iterable[str],
) -> dict[str, list[dict[str, Any]]]:
    """For each staged record, the MIBiG entries in its BiG-SCAPE family at the run's cutoff.

    ``gcf_map`` is the run's ``{GBK stem: family}`` (:func:`parse_bigscape_results`: a record BiG-SCAPE culled as a
    singleton is absent, and so is a component of references alone, which BiG-SCAPE removes). A member is a MIBiG record
    (:func:`is_mibig_record`) of the same family; its ``distance`` (with ``jaccard``, ``adjacency`` and ``dss``) is the
    pair BiG-SCAPE wrote between this record and the entry (``distance < cutoff``) and is ``None`` when the entry is in the
    family through another record: BiG-SCAPE's families are connected components grouped by Affinity Propagation, not
    cliques. Nothing is computed here: a family, a distance and a member are BiG-SCAPE's. Sorted by distance (a pair first,
    smallest first) and accession.
    """
    by_family: dict[str, list[str]] = {}
    for stem, family in gcf_map.items():
        if is_mibig_record(stem):
            by_family.setdefault(family, []).append(stem)
    pair: dict[tuple[str, str], dict[str, Any]] = {}
    for edge in reference_edges:
        a, b = edge["source"], edge["target"]
        staged_end, reference_end = (b, a) if is_mibig_record(a) else (a, b)
        key = (staged_end, reference_end)
        if key not in pair or edge["distance"] < pair[key]["distance"]:
            pair[key] = edge
    out: dict[str, list[dict[str, Any]]] = {}
    for stem in staged_stems:
        family = gcf_map.get(stem)
        if family is None or family not in by_family:
            continue
        members = []
        for accession in by_family[family]:
            edge = pair.get((stem, accession))
            members.append(
                {
                    "accession": accession,
                    "family_id": family,
                    "distance": edge["distance"] if edge else None,
                    "jaccard": edge["jaccard"] if edge else None,
                    "adjacency": edge["adjacency"] if edge else None,
                    "dss": edge["dss"] if edge else None,
                }
            )
        members.sort(key=lambda m: (m["distance"] is None, m["distance"] if m["distance"] is not None else 0.0, m["accession"]))
        out[stem] = members
    return out


def annotate_raw_bgcs_with_bigscape(
    raw_bgcs: list[Any],
    gcf_map: dict[str, str],
    *,
    report_gcf: bool = True,
    reference_members: dict[str, list[dict[str, Any]]] | None = None,
    reference_run: dict[str, Any] | None = None,
) -> int:
    """Decorate RawBGC instances with what BiG-SCAPE gave their staged record; the count placed in a family.

    ``report_gcf`` is False for one genome (:data:`GCF_MIN_GENOMES`, decision 56): the family is then not written as a
    ``gcf_id`` (it would name the same locus seen by two tools), and the MIBiG entries of the family
    (``reference_members``, :func:`reference_family_members`) are written as ``metadata["reference_family"]`` instead, each
    with the staged record it was found through. ``reference_run`` (``method``, ``mibig_version``, ``cutoff``) is kept on the
    record for the merger to build the BGC's :class:`~funsuite_bgc_np.consolidation.models.ReferenceFamily`.
    """
    annotated = 0
    for bgc in raw_bgcs:
        stem = staged_record_stem(bgc.tool_name, bgc.scaffold, bgc.original_id)
        assigned_gcf = gcf_map.get(stem)
        if assigned_gcf:
            if report_gcf:
                bgc.metadata["gcf_id"] = assigned_gcf
                bgc.metadata["bigscape_family"] = assigned_gcf
            annotated += 1
        members = (reference_members or {}).get(stem)
        if members:
            bgc.metadata["reference_family"] = [{**m, "via_record": stem, "via_tool": bgc.tool_name} for m in members]
            bgc.metadata["reference_family_run"] = dict(reference_run or {})

    return annotated
