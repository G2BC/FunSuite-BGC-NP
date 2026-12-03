"""Genome mining utilities and antiSMASH orchestration.

antiSMASH 8.0.4 lives only in its own conda environment (``workflow/envs/antismash.yaml``,
``funsuite-antismash``), never in the root environment. ``funsuite setup`` creates it and stores
its prefix in ``FUNSUITE_ANTISMASH_ENV``, through which the wrapper runs the ``antismash`` binary
from any funsuite environment (:func:`find_antismash_binaries`). The databases live outside every
environment, in :func:`antismash_database_dir`, so the named environment, Snakemake's copy of the
rule environment and the tools that read them (``mibig_blast``, ``bigscape``, ``icsbgc``)
all use one download: ``download-antismash-databases --database-dir`` fills it at
installation and every run passes it as ``--databases``. A second ``funsuite setup`` skips that
download when antiSMASH's own ``--check-prereqs`` calls the databases complete
(:func:`antismash_databases_complete`, T137); ``funsuite setup --tools antismash`` always runs it.
"""

from __future__ import annotations

import difflib
import importlib
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import (
    TOOL_RUN_ARGUMENTS,
    BaseTool,
    extract_sample_name,
    keyword_options,
    own_options,
    registry,
    resolve_tool_output_dir,
    sample_root_dir,
)
from .results_layout import (
    BGC_MINING_WORK_STEP,
    MINING_TOOL_FOLDERS,
    ResultsLayout,
    refresh_manifest,
    sample_root_of,
    work_dir,
)
from .defaults import TOOL_DEFAULTS, resolve_cpus
from .pipeline_steps import BGC_MINING
from .reporting import PipelineReporter, TimeLimit, run_installation, run_process
from .toolchain import write_tool_record
from .tool_assets import asset_dir_variable, tool_asset_root
from .tool_envs import env_bin_dir, is_current_interpreter, tool_subprocess_env, unset_variable_note

# Ordered from the preferred format to the fallback format when several files exist.
GENBANK_EXTENSIONS = (".gbff", ".gbk", ".genbank")
FASTA_EXTENSIONS = (".fna", ".fasta", ".fa")
GFF_EXTENSIONS = (".gff3", ".gff")

#: The dedicated antiSMASH environment and the variable naming its prefix (or ``bin/``).
ANTISMASH_ENV_FILE = "workflow/envs/antismash.yaml"
ANTISMASH_ENV_NAME = "funsuite-antismash"
ANTISMASH_ENV_VAR = "FUNSUITE_ANTISMASH_ENV"
#: Overrides :func:`antismash_database_dir` (antiSMASH's ``--databases`` root).
ANTISMASH_DB_DIR_VAR = asset_dir_variable("antismash")
#: The antiSMASH binaries FunSuite runs: the analysis and the installation-time downloader.
ANTISMASH_BINARIES: tuple[str, ...] = ("antismash", "download-antismash-databases")
#: Database sub-directories an antiSMASH 8 run with FunSuite's profiles reads.
REQUIRED_ANTISMASH_DATABASES: tuple[str, ...] = (
    "pfam",
    "knownclusterblast",
    "clusterblast",
    "tigrfam",
    "nrps_pks",
)
_ANTISMASH_ENV_HINT = (
    f"antiSMASH lives only in its own conda env '{ANTISMASH_ENV_NAME}' ({ANTISMASH_ENV_FILE}, "
    f"antismash=8.0.4): 'funsuite setup' creates it and stores {ANTISMASH_ENV_VAR} in the funsuite "
    "environments"
)
#: antiSMASH 8.0.4's thirteen analysis toggles (every ``add_analysis_toggle`` of its modules),
#: in the order of decision 35, each verified against ``antismash --help-showall`` of the
#: locked 8.0.4 (T258). The ``full`` profile passes all of them but the three of
#: :data:`ANTISMASH_BACTERIAL_ONLY_TOGGLES` (T379, decision 43), which no profile passes
#: (T387, decision 44); ``--clusterhmmer`` and
#: ``--fullhmmer`` are accepted together (a cluster-limited and a whole-genome Pfam scan, each
#: with its own results), as a real run of 8.0.4 showed.
ANTISMASH_ANALYSIS_TOGGLES: tuple[str, ...] = (
    "--cb-general",
    "--cb-subclusters",
    "--cb-knownclusters",
    "--cc-mibig",
    "--asf",
    "--clusterhmmer",
    "--fullhmmer",
    "--tigrfam",
    "--pfam2go",
    "--rre",
    "--smcog-trees",
    "--tfbs",
    "--cassis",
)
#: The analysis toggles whose models or data serve bacterial genomes only, read in the antiSMASH
#: 8.0.4 package of ``funsuite-antismash`` (T379): no profile passes them. ``full`` left them out in
#: T379 (decision 43, which amends decision 35), and the older ``comprehensive`` and ``standard``
#: dropped ``--cb-subclusters``, the one of the three they passed, in T387 (decision 44, which
#: extends decision 43's rule to every profile). ``--cb-subclusters``: SubClusterBlast's one reference set,
#: ``modules/clusterblast/data/sub/clusters.txt``, is 126 subclusters from 67 bacterial GenBank records
#: (Streptomyces and other actinomycetes, cyanobacteria, Pseudomonas, Bacillus, Photorhabdus), none
#: fungal. ``--rre``: RREFinder's 28 profile HMMs, ``modules/rrefinder/data/RREFam.hmm``, are the
#: RiPP recognition elements of bacterial RiPP classes (its module docstring: "found in roughly half
#: of all bacterial RiPP classes"). ``--tfbs``: the TFBS finder's 50 position weight matrices,
#: ``modules/tfbs_finder/data/PWMs.json``, are all bacterial regulators'. Every other toggle also
#: serves fungal genomes (docs/bgc_mining.md has the table, with the file each reading rests on).
#: ``--taxon fungi`` turns none of the 13 off: antiSMASH runs a module when its ``is_enabled``
#: says so, and of the 13 modules only CASSIS reads the taxon, to refuse any other.
ANTISMASH_BACTERIAL_ONLY_TOGGLES: tuple[str, ...] = ("--cb-subclusters", "--rre", "--tfbs")
#: The analysis toggles of the default profile ``full``: :data:`ANTISMASH_ANALYSIS_TOGGLES`
#: without :data:`ANTISMASH_BACTERIAL_ONLY_TOGGLES`, in the same order (10 of the 13; T379).
ANTISMASH_FULL_PROFILE_TOGGLES: tuple[str, ...] = tuple(
    toggle for toggle in ANTISMASH_ANALYSIS_TOGGLES if toggle not in ANTISMASH_BACTERIAL_ONLY_TOGGLES
)
#: The annotation profiles FunSuite runs antiSMASH with (``--annotation-profile``,
#: ``antismash.annotation_profile``): ``full`` (decisions 35 and 43, the default: the 10 toggles of
#: :data:`ANTISMASH_FULL_PROFILE_TOGGLES`) and the three older ones, which stay selectable (decision
#: 35) without the bacterial-only toggle they passed (decision 44, T387).
ANTISMASH_PROFILES: tuple[str, ...] = ("full", "comprehensive", "standard", "minimal")
#: ``--hmmdetection-strictness`` of every run. ``relaxed`` is antiSMASH 8.0.4's own default
#: (``antismash --help-showall``), written explicitly so that the run log and the command say it
#: (decision 35); the detection is the one an antiSMASH run without the option makes.
ANTISMASH_HMMDETECTION_STRICTNESS = "relaxed"
#: What ``antismash --check-prereqs`` prints on standard output, with exit status 0, when every
#: module's prerequisites (binaries, databases) are met (``antismash/main.py``,
#: ``_run_antismash``, antiSMASH 8.0.4). Its failure is status 1 with "Some module prerequisites
#: not satisfied", or a traceback when a database directory is missing altogether.
_ANTISMASH_PREREQS_OK = "All prerequisites satisfied"
#: Run in antiSMASH's interpreter with the database root as ``argv[1]``: upstream's own lookup of
#: ``antismash.js`` (``antismash/outputs/html/generator.py``, ``find_local_antismash_js_path``:
#: the copy in the package, else ``<databases>/as-js/<version>/antismash.js``), which
#: ``--check-prereqs`` never looks at.
_ANTISMASH_JS_PROBE = (
    "import sys\n"
    "from types import SimpleNamespace\n"
    "from antismash.outputs.html.generator import find_local_antismash_js_path\n"
    "path = find_local_antismash_js_path(SimpleNamespace(database_dir=sys.argv[1]))\n"
    "print('found' if path else 'missing')\n"
)
#: Run in antiSMASH's interpreter: whether ``nrpys`` imports and is the real module.
_NRPYS_PROBE = (
    "try:\n"
    "    import nrpys\n"
    "except (ImportError, OSError) as exc:\n"
    "    print('error:', exc)\n"
    "else:\n"
    "    real = getattr(nrpys, '__file__', None) is not None and hasattr(nrpys, 'run')\n"
    "    print('ok' if real else 'namespace')\n"
)


def resolve_binary(binary_name: str) -> str | None:
    """Resolve executable in PATH or sys.prefix/bin."""
    found = shutil.which(binary_name)
    if found:
        return found
    bin_dir = Path(sys.prefix) / "bin"
    candidate = bin_dir / binary_name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


def antismash_database_dir() -> Path:
    """Root of the antiSMASH databases: ``FUNSUITE_ANTISMASH_DIR``, else ``third_party/antismash/databases``.

    ``funsuite setup`` downloads into it (``download-antismash-databases --database-dir``) and
    every run reads it (``antismash --databases``), so it never depends on the environment
    antiSMASH is installed in. Point the variable at an existing antiSMASH database root to
    reuse it (:func:`tool_assets.tool_asset_root`).
    """
    return tool_asset_root("antismash", relative="antismash/databases")


def find_antismash_binaries() -> dict[str, str | None]:
    """Resolve :data:`ANTISMASH_BINARIES` in ``FUNSUITE_ANTISMASH_ENV`` only when it is set,
    else on ``PATH`` or in this interpreter's ``bin/`` (inside the antiSMASH environment)."""
    env_bin = env_bin_dir(ANTISMASH_ENV_VAR)
    if env_bin is None:
        return {binary: resolve_binary(binary) for binary in ANTISMASH_BINARIES}
    return {binary: shutil.which(binary, path=str(env_bin)) for binary in ANTISMASH_BINARIES}


def antismash_binaries_problem(found: dict[str, str | None] | None = None) -> str | None:
    """Pre-flight diagnostic for :func:`find_antismash_binaries`, or ``None`` when all resolve."""
    found = find_antismash_binaries() if found is None else found
    missing = [binary for binary, path in found.items() if path is None]
    if not missing:
        return None
    env_bin = env_bin_dir(ANTISMASH_ENV_VAR)
    if env_bin is not None:
        return (
            f"{ANTISMASH_ENV_VAR} names {env_bin}, which lacks {', '.join(missing)}. Point it at "
            f"the prefix (or bin/) of the conda env '{ANTISMASH_ENV_NAME}' created from "
            f"{ANTISMASH_ENV_FILE}, or unset it inside that environment. Nothing is installed "
            "at run time."
        )
    return (
        f"antiSMASH ({', '.join(missing)}) is not installed in this environment and "
        f"{ANTISMASH_ENV_VAR} is not set: {_ANTISMASH_ENV_HINT}.{unset_variable_note(ANTISMASH_ENV_VAR)} "
        "Nothing is installed at run time."
    )


def antismash_python(found: dict[str, str | None] | None = None) -> Path | None:
    """Interpreter of the environment whose ``antismash`` binary runs, or ``None``."""
    binary = (find_antismash_binaries() if found is None else found).get("antismash")
    if binary is None:
        return None
    python = Path(binary).parent / "python"
    return python if python.is_file() else None


def _nrpys_import_error(detail: object) -> str:
    return (
        f"nrpys (antiSMASH NRPS/PKS predictor) cannot be imported: {detail}. Reinstall a "
        f"native nrpys build for this platform while creating {ANTISMASH_ENV_FILE} (conda env "
        f"'{ANTISMASH_ENV_NAME}'); nothing is installed at run time."
    )


_NRPYS_NAMESPACE_ERROR = (
    "nrpys resolved to an empty namespace package: an empty 'nrpys/' directory on "
    "sys.path shadows the real module. Remove that directory or reinstall nrpys in "
    "the environment; nothing is installed at run time."
)


def check_nrpys_import(python: Path | None = None) -> str | None:
    """Return an actionable error when ``nrpys`` (antiSMASH's NRPS/PKS predictor) is unusable.

    ``python`` is antiSMASH's interpreter (:func:`antismash_python`); the import is probed in a
    subprocess of it unless it is this interpreter. Verification only, nothing is installed
    (AGENTS.md Mandatory Rule). Two known installation problems are reported: bioconda's
    noarch ``nrpys`` build ships a Linux x86_64 binary, so on macOS arm64 the import fails
    with a dlopen error; and an empty ``nrpys/`` directory on ``sys.path`` shadows the package
    with an empty namespace module. Both are fixed while creating the environment (a native
    ``nrpys`` build for the platform, or removing the stray directory), never at run time.
    """
    if python is not None and not is_current_interpreter(python):
        try:
            res = subprocess.run(
                [str(python), "-c", _NRPYS_PROBE],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"cannot probe nrpys with antiSMASH's interpreter {python}: {exc}"
        answer = res.stdout.strip()
        if answer.startswith("error:"):
            return _nrpys_import_error(answer.removeprefix("error:").strip())
        if answer == "namespace":
            return _NRPYS_NAMESPACE_ERROR
        if answer != "ok":
            detail = (res.stderr or res.stdout or "").strip()[-300:]
            return f"the nrpys probe failed in {python} (exit {res.returncode}): {detail}"
        return None
    try:
        import nrpys
    except (ImportError, OSError) as exc:
        return _nrpys_import_error(exc)
    if getattr(nrpys, "__file__", None) is None or not hasattr(nrpys, "run"):
        return _NRPYS_NAMESPACE_ERROR
    return None


def antismash_profile(profile: str | None = None) -> str:
    """``profile`` normalised (``None`` or empty: ``TOOL_DEFAULTS``); an unknown one is a ``ValueError``."""
    name = (profile or TOOL_DEFAULTS["antismash"]["annotation_profile"]).lower().strip()
    if name not in ANTISMASH_PROFILES:
        raise ValueError(
            f"Unknown antiSMASH annotation profile: {profile}. Choose from: "
            + ", ".join(f"'{choice}'" for choice in ANTISMASH_PROFILES)
            + "."
        )
    return name


def antismash_profile_flags(
    profile: str | None = None,
    *,
    fullhmmer: bool = False,
    clusterblast: bool = True,
    knownclusters: bool = True,
    smcog_trees: bool = True,
    asf: bool = True,
    tigrfam: bool = True,
    pfam2go: bool = True,
    cc_mibig: bool = True,
) -> list[str]:
    """The antiSMASH options of an annotation ``profile``, ``--hmmdetection-strictness`` included.

    - ``full`` (the default, decisions 35 and 43): the 10 analysis toggles of
      :data:`ANTISMASH_FULL_PROFILE_TOGGLES` (every toggle of antiSMASH 8.0.4 but the bacterial-only
      ``--cb-subclusters``, ``--rre`` and ``--tfbs``, T379), ``--cassis`` included, whose MEME Suite
      the caller adds (:func:`antismash_executable_paths`).
    - ``comprehensive``: ``--clusterhmmer`` (``--fullhmmer`` in its place with ``fullhmmer``),
      ``--asf``, ``--cb-knownclusters``, ``--cb-general``, ``--pfam2go``, ``--smcog-trees``,
      ``--tigrfam``, ``--cc-mibig``: the toggles FunSuite ran by default before T258, 8 since the
      bacterial-only ``--cb-subclusters`` left them (T387, decision 44).
    - ``standard``: ``comprehensive`` without ``--cb-general`` (the 4.7 GB ClusterBlast search).
    - ``minimal``: detection only (``--fullhmmer`` with ``fullhmmer``).

    No profile passes a toggle of :data:`ANTISMASH_BACTERIAL_ONLY_TOGGLES` (decisions 43 and 44),
    so there is no switch for one: the ``subclusters`` switch went in T387, when it no longer
    changed any profile. A switch set to ``False`` leaves its toggle out of ``full``,
    ``comprehensive`` and ``standard`` alike (``clusterblast`` is ``--cb-general``); ``fullhmmer``
    changes nothing in ``full``, which runs both HMMer modes. Every profile ends with
    ``--hmmdetection-strictness relaxed`` (:data:`ANTISMASH_HMMDETECTION_STRICTNESS`).
    """
    name = antismash_profile(profile)
    switched_off = {
        "--cb-general": not clusterblast,
        "--cb-knownclusters": not knownclusters,
        "--smcog-trees": not smcog_trees,
        "--asf": not asf,
        "--tigrfam": not tigrfam,
        "--pfam2go": not pfam2go,
        "--cc-mibig": not cc_mibig,
    }
    flags: list[str] = []
    if name == "full":
        flags = [toggle for toggle in ANTISMASH_FULL_PROFILE_TOGGLES if not switched_off.get(toggle, False)]
    elif name in ("comprehensive", "standard"):
        flags.append("--fullhmmer" if fullhmmer else "--clusterhmmer")
        for toggle in (
            "--asf",
            "--cb-knownclusters",
            "--cb-general",
            "--pfam2go",
            "--smcog-trees",
            "--tigrfam",
            "--cc-mibig",
        ):
            if toggle == "--cb-general" and name == "standard":
                continue
            if not switched_off[toggle]:
                flags.append(toggle)
    elif fullhmmer:
        flags.append("--fullhmmer")
    return [*flags, "--hmmdetection-strictness", ANTISMASH_HMMDETECTION_STRICTNESS]


def antismash_runs_cassis(profile: str | None = None) -> bool:
    """Whether a run with ``profile`` runs antiSMASH's CASSIS (``--cassis``), so needs MEME 4.11.2."""
    return "--cassis" in antismash_profile_flags(profile)


def antismash_meme_binaries() -> dict[str, str | None]:
    """The ``meme`` and ``fimo`` antiSMASH's CASSIS is given: the one MEME Suite of every CASSIS
    run (T257), ``FUNSUITE_MEME_DIR`` first, then ``PATH`` (:func:`cassis.find_meme_binaries`)."""
    from .cassis import find_meme_binaries

    return find_meme_binaries()


def antismash_meme_problems(
    binaries: Mapping[str, str | None] | None = None,
    versions: Mapping[str, str | None] | None = None,
) -> list[str]:
    """Why antiSMASH's CASSIS cannot run with the MEME Suite found, or ``[]`` (T258).

    The same rule ``cassis.pl`` is held to (T257: :func:`cassis.meme_suite_version_problems`,
    which is antiSMASH 8.0.4's own: ``meme -version`` exactly 4.11.2, FIMO 4.11.2 or later, and
    before 5 for ``cassis.pl``), on the binaries :func:`antismash_meme_binaries` finds and the
    versions they print (``versions``, probed here when not given). Verification only: nothing is
    installed. A path that ``--executable-paths`` cannot carry (a ``,`` or ``=`` in it,
    antiSMASH's separators) is refused too.
    """
    from .cassis import (
        MEME_DIR_VAR,
        MEME_ENV_FILE,
        MEME_ENV_NAME,
        MEME_SUPPORTED_VERSION,
        meme_suite_version_problems,
        meme_suite_versions,
    )

    found = dict(antismash_meme_binaries() if binaries is None else binaries)
    problems: list[str] = []
    for binary, path in found.items():
        if path is None:
            problems.append(
                f"antiSMASH's CASSIS (--cassis, annotation profile 'full') needs '{binary}' of the MEME "
                f"Suite {MEME_SUPPORTED_VERSION}, which is not on PATH or in {MEME_DIR_VAR}: 'funsuite setup' "
                f"creates {MEME_ENV_FILE} (conda env '{MEME_ENV_NAME}'; osx-64 under Rosetta 2 on Apple "
                f"silicon) and stores {MEME_DIR_VAR}, its bin/; or point {MEME_DIR_VAR} at the bin/ of a "
                f"MEME Suite {MEME_SUPPORTED_VERSION}. The profiles comprehensive, standard and minimal "
                "do not run CASSIS."
                + unset_variable_note(MEME_DIR_VAR)
            )
        elif "," in path or "=" in path:
            problems.append(
                f"antiSMASH is given MEME through --executable-paths <name>=<path>,..., which cannot "
                f"carry the path {path!r} (it holds ',' or '='): put the MEME Suite "
                f"{MEME_SUPPORTED_VERSION} in a directory whose path has neither and point "
                f"{MEME_DIR_VAR} at its bin/."
            )
    printed = meme_suite_versions(found) if versions is None else versions
    problems.extend(meme_suite_version_problems(found, printed))
    return problems


def antismash_executable_paths(binaries: Mapping[str, str | None] | None = None) -> list[str]:
    """``--executable-paths meme=<bin>/meme,fimo=<bin>/fimo``: the MEME Suite antiSMASH's CASSIS
    runs (T258), the ``bin/`` ``cassis.pl`` uses too.

    antiSMASH reads the option as ``<name>=<path>`` pairs separated by commas
    (``antismash/config/executables.py``, ``get_executable_paths``, 8.0.4) and runs these two
    paths for its MEME and FIMO version check and for every ``meme`` / ``fimo`` it starts
    (``antismash/common/subprocessing/base.py``, ``execute``); every other program stays the
    one on antiSMASH's own ``PATH``. Raises ``RuntimeError`` when a binary is not found or its
    path cannot be written that way (the pre-flight, :func:`antismash_meme_problems`, says so first).
    """
    found = dict(antismash_meme_binaries() if binaries is None else binaries)
    unusable = [
        f"{binary}: {path}" if path else f"{binary}: not found"
        for binary, path in found.items()
        if not path or "," in path or "=" in path
    ]
    if unusable:
        raise RuntimeError(
            "antiSMASH's CASSIS (--cassis) cannot be given the MEME Suite ("
            + "; ".join(unusable)
            + "). Run 'funsuite setup' (it creates workflow/envs/meme.yaml and stores "
            "FUNSUITE_MEME_DIR) or choose an annotation profile without CASSIS "
            "(comprehensive, standard, minimal). Nothing is installed at run time."
        )
    pairs = ",".join(f"{binary}={found[binary]}" for binary in ("meme", "fimo"))
    return ["--executable-paths", pairs]


def check_antismash_databases(required_dbs: tuple[str, ...] | None = None) -> bool:
    """True when :func:`antismash_database_dir` holds every required database directory."""
    db_dir = antismash_database_dir()
    try:
        return all((db_dir / db).is_dir() for db in required_dbs or REQUIRED_ANTISMASH_DATABASES)
    except OSError:
        return False


def _missing_databases_error() -> str:
    return (
        f"antiSMASH databases are not configured in {antismash_database_dir()} (needs "
        f"{', '.join(REQUIRED_ANTISMASH_DATABASES)}).\n"
        "All downloads and configurations must occur during installation and not during initialization.\n"
        "Please run 'funsuite setup' during installation to download and configure antiSMASH databases"
        f" (or point {ANTISMASH_DB_DIR_VAR} at an existing antiSMASH database root)."
    )


def _setup_note(message: str, reporter: PipelineReporter | None) -> None:
    """One line of the installation's progress: the reporter's log and console, else the console."""
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _last_lines(text: str | None, count: int) -> list[str]:
    """The last ``count`` non-blank lines of ``text``, each cut at 300 characters."""
    return [line.strip()[:300] for line in (text or "").splitlines() if line.strip()][-count:]


def antismash_check_prereqs_options() -> tuple[list[str], str]:
    """The options setup's ``antismash --check-prereqs`` runs with (T258), and what they cover.

    The options of a default run (``--taxon fungi`` and :func:`antismash_profile_flags` of the
    default profile, ``full``: its 10 toggles and ``--hmmdetection-strictness relaxed``) with the
    MEME Suite of its CASSIS (:func:`antismash_executable_paths`), so that antiSMASH checks every
    module a default run starts. Every module but CASSIS checks its binaries and databases whatever
    the toggles (``check_prereqs`` of each module, 8.0.4); CASSIS checks MEME and FIMO only with
    ``--cassis``. When FunSuite's own check finds the MEME Suite unusable
    (:func:`antismash_meme_problems`), ``--cassis`` is left out, so that a wrong MEME never sends
    setup to the database downloader, which cannot repair it: the antiSMASH health check reports it.
    """
    flags = antismash_profile_flags()
    note = "the options of a default run"
    if "--cassis" in flags:
        meme = antismash_meme_binaries()
        if antismash_meme_problems(meme):
            flags = [flag for flag in flags if flag != "--cassis"]
            note = (
                "the options of a default run without --cassis: its MEME Suite is not usable here, which the "
                "antiSMASH health check reports"
            )
        else:
            flags.extend(antismash_executable_paths(meme))
            note = "the options of a default run, CASSIS with MEME " + str(meme["meme"])
    return ["--taxon", "fungi", *flags], note


def antismash_databases_complete(found: dict[str, str | None]) -> tuple[bool, str]:
    """Whether antiSMASH itself accepts the databases in :func:`antismash_database_dir` (T137).

    Installation only. It asks upstream, it does not look at the directory layout: the completeness
    test is ``antismash --check-prereqs --databases <dir>`` (``antismash/main.py``,
    ``_run_antismash``, antiSMASH 8.0.4) with the options of a default run
    (:func:`antismash_check_prereqs_options`, T258), which checks every module's binaries and
    database files, so that one of them missing, or a download interrupted before the last of them,
    fails it. Complete means exit status 0 with "All prerequisites satisfied", and
    ``antismash.js`` found by upstream's own lookup, which ``--check-prereqs`` does not check
    (:data:`_ANTISMASH_JS_PROBE`).

    ``--check-prereqs`` is not read-only: upstream's "preparing data files where possible" rebuilds a
    missing or outdated derived file (a DIAMOND or BLAST index, a pressed HMM). That is what the
    downloader's last step does too, but it is why this runs at installation and never in the
    pre-flight (:func:`prepare_antismash`, ``funsuite setup --check-only``). It is weaker than the
    downloader in two ways, which is why ``funsuite setup --tools antismash`` (``force``) stays:
    it compares no checksum, and a CompaRiPPson database missing altogether is not noticed
    (upstream enumerates the ones found, ``comparippson/databases.py``, ``get_databases``; a run
    shares that blind spot). Measured with 8.0.4 on a copy of a complete tree: removing pfam,
    tigrfam, resfam, clusterblast, knownclusterblast, clustercompare, mite, nrps_pks/svm,
    nrps_pks/stachelhaus or nrps_pks/transATor fails the check; removing comparippson/asdb does not.

    Returns ``(complete, detail)``, ``detail`` being the reason it is not, or what was verified.
    Every answer but "complete" sends :func:`setup_antismash` to the downloader, as before: an
    empty or absent directory, a check that fails, crashes or cannot be started (``detail`` says
    which, with antiSMASH's own last lines). Only a check that runs past the installation time
    limit raises (``ToolTimeoutError``).
    """
    db_dir = antismash_database_dir()
    if not db_dir.is_dir() or not any(db_dir.iterdir()):
        return False, f"no antiSMASH database in {db_dir}"
    antismash_path = str(found["antismash"])
    env = tool_subprocess_env(Path(antismash_path).parent)
    options, covered = antismash_check_prereqs_options()
    command = [antismash_path, "--check-prereqs", "--databases", str(db_dir), *options]
    limit = TimeLimit.installation("the antiSMASH database check (antismash --check-prereqs)")
    try:
        result = run_process(
            command, env=env, limit=limit, capture_output=True, text=True, errors="replace"
        )
    except OSError as exc:
        return False, f"'antismash --check-prereqs' could not be started: {exc}"
    if result.returncode != 0 or _ANTISMASH_PREREQS_OK not in (result.stdout or ""):
        lines = [*_last_lines(result.stderr, 3), *_last_lines(result.stdout, 1)]
        return False, f"'antismash --check-prereqs' ({covered}) exited {result.returncode}" + (
            f": {' | '.join(lines)}" if lines else ""
        )
    python = antismash_python(found)
    if python is None:
        return False, f"no Python interpreter next to {antismash_path}, so antismash.js was not looked for"
    try:
        probe = run_process(
            [str(python), "-c", _ANTISMASH_JS_PROBE, str(db_dir)],
            env=env,
            limit=TimeLimit.probe("the antismash.js lookup"),
            capture_output=True,
            text=True,
            errors="replace",
        )
    except OSError as exc:
        return False, f"the antismash.js lookup could not be started: {exc}"
    if probe.returncode != 0 or (probe.stdout or "").strip() != "found":
        lines = _last_lines(probe.stderr, 1)
        status = f"; the lookup exited {probe.returncode}: {lines[0]}" if probe.returncode != 0 and lines else ""
        return False, (
            f"'antismash --check-prereqs' passed, but antiSMASH's own lookup finds no antismash.js "
            f"under {db_dir}/as-js{status}"
        )
    return True, f"antismash --check-prereqs ({covered}): {_ANTISMASH_PREREQS_OK}; antismash.js present"


def setup_antismash(reporter: PipelineReporter | None = None, force: bool = False) -> None:
    """Download the antiSMASH databases into :func:`antismash_database_dir` (installation only).

    The downloader is skipped when antiSMASH's own check calls the databases complete
    (:func:`antismash_databases_complete`): ``download-antismash-databases`` always fetches
    ``antismash.js`` first (an unconditional request, which fails offline) and then checksums
    every database file, so a second ``funsuite setup`` on a complete host needs neither the
    network nor that pass, and an offline one no longer blocks ``mibig_blast`` and ``bigscape``,
    which require this step. An absent, empty or incomplete directory, or a check that could not
    say, runs the downloader exactly as before, with the reason printed. ``force`` (the tool is
    named in ``funsuite setup --tools``) always runs it: that asks for the checksum pass.
    """
    found = find_antismash_binaries()
    problem = antismash_binaries_problem(found)
    if problem:
        raise RuntimeError(problem)
    downloader_path = str(found["download-antismash-databases"])
    db_dir = antismash_database_dir()
    if force:
        _setup_note(
            f"antiSMASH is named in --tools: running download-antismash-databases on {db_dir} "
            "even if it is complete (it checksums every database file)",
            reporter,
        )
    else:
        complete, detail = antismash_databases_complete(found)
        if complete:
            _setup_note(
                f"antiSMASH databases complete in {db_dir} ({detail}); nothing to download",
                reporter,
            )
            return
        _setup_note(
            f"antiSMASH databases not confirmed complete in {db_dir} ({detail}); "
            "running download-antismash-databases",
            reporter,
        )
    db_dir.mkdir(parents=True, exist_ok=True)
    command = [downloader_path, "--database-dir", str(db_dir)]
    env = tool_subprocess_env(Path(downloader_path).parent)
    limit = TimeLimit.installation("the antiSMASH database download")
    if reporter:
        reporter.initialization(f"antiSMASH database setup: {found['antismash']} -> {db_dir}")
        reporter.run_command(command, log_file=reporter.initialization_log, env=env, limit=limit)
    else:
        run_installation(command, what="The antiSMASH database download", env=env, check=True)


def prepare_antismash(
    reporter: PipelineReporter | None = None,
    download_databases: bool = False,
    annotation_profile: str = TOOL_DEFAULTS["antismash"]["annotation_profile"],
) -> None:
    """Verify antiSMASH and its databases before analysis, and the MEME Suite of its CASSIS
    when ``annotation_profile`` (default ``TOOL_DEFAULTS``: ``full``) runs it (T258).

    All downloads and configurations must occur during installation and not during initialization.
    During initialization, this function only verifies that antiSMASH and its databases exist.
    """
    found = find_antismash_binaries()
    problem = antismash_binaries_problem(found)
    if problem:
        raise RuntimeError(problem)

    if download_databases:
        setup_antismash(reporter=reporter)
        return

    if not check_antismash_databases():
        raise RuntimeError(_missing_databases_error())

    meme: dict[str, str | None] = {}
    versions: dict[str, str | None] = {}
    if antismash_runs_cassis(annotation_profile):
        from .cassis import meme_suite_versions

        meme = antismash_meme_binaries()
        versions = meme_suite_versions(meme)
        meme_problems = antismash_meme_problems(meme, versions)
        if meme_problems:
            raise RuntimeError(
                "antiSMASH failed pre-flight verification:\n  - "
                + "\n  - ".join(meme_problems)
                + "\n\nRule: All downloads and configurations must occur during installation and NOT "
                "during initialization."
            )

    if reporter:
        antismash_path = str(found["antismash"])
        reporter.initialization(f"antiSMASH: {antismash_path} (databases: {antismash_database_dir()})")
        reporter.version("antiSMASH", [antismash_path, "--version"])
        if meme:
            reporter.initialization(
                f"antiSMASH CASSIS: MEME {versions.get('meme')} ({meme['meme']}), FIMO {versions.get('fimo')} "
                f"({meme['fimo']}), given as --executable-paths"
            )


@dataclass(frozen=True)
class GenomeInputs:
    """Files selected from one genome folder for antiSMASH."""

    genome: Path
    annotation: Path | None = None


def _choose_best_file(paths: list[Path], preferred: tuple[str, ...]) -> Path:
    if not paths:
        raise FileNotFoundError("No matching input files were found.")

    for ext in preferred:
        matches = [path for path in paths if path.suffix.lower() == ext]
        if matches:
            return min(matches, key=lambda path: path.name.lower())

    return min(paths, key=lambda path: path.name.lower())


def resolve_genome_inputs(input_path: str | Path) -> GenomeInputs:
    """Resolve one genome folder into an antiSMASH-compatible input pair.

    A GenBank-family file is authoritative because it contains both sequence and
    annotations. FASTA and GFF files are selected only when no GenBank file exists.
    """
    path = Path(input_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"Input genome folder does not exist: {path}")
    if not path.is_dir():
        raise ValueError(f"The antiSMASH input must be a folder: {path}")

    files = [item for item in path.iterdir() if item.is_file()]
    genbank_files = [
        item for item in files if item.suffix.lower() in GENBANK_EXTENSIONS
    ]
    if genbank_files:
        # Never mix a lower-priority FASTA/GFF pair with an annotated GenBank input.
        return GenomeInputs(genome=_choose_best_file(genbank_files, GENBANK_EXTENSIONS))

    fasta_files = [item for item in files if item.suffix.lower() in FASTA_EXTENSIONS]
    gff_files = [item for item in files if item.suffix.lower() in GFF_EXTENSIONS]
    if not fasta_files or not gff_files:
        raise FileNotFoundError(
            f"{path} must contain either a GenBank/GBFF/GBK file or one FASTA/FNA file and one GFF/GFF3 file."
        )
    return GenomeInputs(
        genome=_choose_best_file(fasta_files, FASTA_EXTENSIONS),
        annotation=_choose_best_file(gff_files, GFF_EXTENSIONS),
    )


#: The file of an antiSMASH output directory that names the records FunSuite left out of antiSMASH's input
#: (:func:`stage_antismash_input`), one ``record<TAB>length_bp<TAB>reason`` row each under a header. It is written
#: after antiSMASH finished (antiSMASH refuses a directory that is not empty) and only when a record was left out.
#: Not ``*.json`` (the antiSMASH parsers read every JSON file of the directory as a run report) and not ``*.gbk``.
ANTISMASH_LEFT_OUT_RECORDS = "funsuite_antismash_left_out_records.tsv"

#: Why a circular record is left out of antiSMASH's input when the run passes ``--cassis``: antiSMASH 8.0.4's
#: ``antismash/detection/cassis/__init__.py`` (``run_on_record``) raises ``AntismashInputError("CASSIS cannot be
#: used on circular genomes")`` for a record whose topology is circular, which stops the whole run, and antiSMASH
#: has no option to skip CASSIS for one record. The user's decision of 2026-11-18: leave the record out of
#: antiSMASH's input, keep CASSIS for the others; every other BGC Mining tool still reads the whole input.
CIRCULAR_RECORD_REASON = (
    "circular record: antiSMASH's CASSIS (--cassis) refuses a circular record and would stop the whole run, so "
    "FunSuite left it out of antiSMASH's input; the other BGC Mining tools read it"
)


@dataclass(frozen=True)
class LeftOutRecord:
    """A record of the input that antiSMASH was not given (:func:`stage_antismash_input`)."""

    name: str
    length_bp: int | None
    reason: str


def _locus_fields(line: bytes) -> tuple[str, int | None, bool]:
    """The name, length and whether the topology is circular of a GenBank ``LOCUS`` line.

    Biopython (which antiSMASH reads the record with) takes the topology from the LOCUS line: a token ``circular``
    after the name is the circular topology; everything else is linear (antiSMASH's ``Record.is_circular``).
    """
    tokens = line.decode("utf-8", "replace").split()
    name = tokens[1] if len(tokens) > 1 else ""
    length: int | None = None
    if len(tokens) > 2 and tokens[2].isdigit():
        length = int(tokens[2])
    return name, length, any(token.lower() == "circular" for token in tokens[2:])


def genbank_circular_records(genbank: str | Path) -> list[LeftOutRecord]:
    """The records of a GenBank file whose ``LOCUS`` line declares a circular topology, in file order."""
    found: list[LeftOutRecord] = []
    with Path(genbank).open("rb") as handle:
        for line in handle:
            if line.startswith(b"LOCUS"):
                name, length, circular = _locus_fields(line)
                if circular:
                    found.append(LeftOutRecord(name, length, CIRCULAR_RECORD_REASON))
    return found


def stage_antismash_input(genbank: str | Path, staging_dir: str | Path) -> tuple[Path, list[LeftOutRecord]]:
    """The GenBank antiSMASH reads when it runs CASSIS, and the records left out of it.

    A file with no circular record is antiSMASH's input as it is (nothing is written). Otherwise
    ``<staging_dir>/<the input's file name>`` is written with every record but the circular ones, each
    ``LOCUS`` ... ``//`` block copied byte for byte (and anything before the first ``LOCUS`` line), so the
    records antiSMASH reads are the user's own; the name is kept because antiSMASH names its report
    after its input. A file whose every record is circular is refused: antiSMASH would be given nothing.
    """
    source = Path(genbank)
    left_out = genbank_circular_records(source)
    if not left_out:
        return source, []
    staging = Path(staging_dir)
    staging.mkdir(parents=True, exist_ok=True)
    target = staging / source.name
    kept = 0
    with source.open("rb") as handle, target.open("wb") as out:
        keep = True
        for line in handle:
            if line.startswith(b"LOCUS"):
                keep = not _locus_fields(line)[2]
                kept += keep
            if keep:
                out.write(line)
    if not kept:
        target.unlink()
        names = ", ".join(record.name for record in left_out)
        raise RuntimeError(
            f"antiSMASH cannot run CASSIS on {source.name}: every record of it is circular ({names}), and "
            "antiSMASH 8.0.4's CASSIS refuses a circular record. Run antiSMASH with a profile that does not "
            "run CASSIS (--antismash-profile comprehensive, standard or minimal), or give the records a "
            "linear topology if they are linear."
        )
    return target, left_out


def write_left_out_records(output_dir: str | Path, left_out: list[LeftOutRecord]) -> Path | None:
    """Write :data:`ANTISMASH_LEFT_OUT_RECORDS` in an antiSMASH output directory; ``None`` (nothing written) for none."""
    if not left_out:
        return None
    path = Path(output_dir) / ANTISMASH_LEFT_OUT_RECORDS
    rows = ["record\tlength_bp\treason"] + [
        f"{record.name}\t{'' if record.length_bp is None else record.length_bp}\t{record.reason}" for record in left_out
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def read_left_out_records(output_dir: str | Path) -> list[LeftOutRecord]:
    """The records an antiSMASH run was not given (:data:`ANTISMASH_LEFT_OUT_RECORDS`); ``[]`` when none was."""
    path = Path(output_dir) / ANTISMASH_LEFT_OUT_RECORDS
    if not path.is_file():
        return []
    records: list[LeftOutRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        if not line.strip():
            continue
        name, length, reason = (line.split("\t", 2) + ["", ""])[:3]
        records.append(LeftOutRecord(name, int(length) if length.isdigit() else None, reason))
    return records


def is_antismash_complete(output_dir: str | Path) -> bool:
    """Check whether antiSMASH output directory contains complete results."""
    out = Path(output_dir)
    return out.is_dir() and (out / "index.html").is_file() and any(out.glob("*.region*.gbk"))


def run_antismash(
    input_path: str | Path,
    output_dir: str | Path = "results",
    cpus: int | None = None,
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    annotation_profile: str = TOOL_DEFAULTS["antismash"]["annotation_profile"],
    fullhmmer: bool = False,
    clusterblast: bool = True,
    knownclusters: bool = True,
    smcog_trees: bool = True,
    asf: bool = True,
    tigrfam: bool = True,
    pfam2go: bool = True,
    cc_mibig: bool = True,
    extra_args: list[str] | None = None,
    timeout_min: float | None = None,
    **kwargs: Any,
) -> Path:
    """Run antiSMASH from its dedicated environment with automated annotation.

    ``timeout_min`` (``--timeout-min``; default ``TOOL_TIMEOUTS_MIN["antismash"]``) stops the run
    past that many minutes, killing antiSMASH and every worker it started (T88).

    The binary comes from :func:`find_antismash_binaries` (``FUNSUITE_ANTISMASH_ENV``) and the
    databases from :func:`antismash_database_dir` (``--databases``). The input folder contains
    either a GenBank-family file or a FASTA/FNA plus GFF/GFF3 pair.

    Annotation profiles (:func:`antismash_profile_flags`; every one with
    ``--hmmdetection-strictness relaxed``):
    - full (default, decisions 35 and 43): 10 of the 13 analysis toggles of antiSMASH 8.0.4
      (``--cb-general --cb-knownclusters --cc-mibig --asf --clusterhmmer --fullhmmer --tigrfam
      --pfam2go --smcog-trees --cassis``; the bacterial-only ``--cb-subclusters``, ``--rre`` and
      ``--tfbs`` are left out, T379), CASSIS with the MEME Suite 4.11.2 of ``FUNSUITE_MEME_DIR``
      (``--executable-paths``, :func:`antismash_executable_paths`).
    - comprehensive: --clusterhmmer, --asf, --cb-knownclusters, --cb-general, --pfam2go,
      --smcog-trees, --tigrfam, --cc-mibig (the bacterial-only --cb-subclusters left out since
      T387, decision 44).
    - standard: same as comprehensive but omits --cb-general (skips 4.7 GB clusterblast
      search while retaining all gene-level, domain-level, and MIBiG annotations).
    - minimal: basic cluster detection only without automated annotation flags.
    """
    resolved_input = Path(input_path).expanduser().resolve()
    genome_info = resolve_genome_inputs(resolved_input)
    genome_file = genome_info.genome
    annotation_file = genome_info.annotation

    sample_name = kwargs.get("sample_name") or extract_sample_name(resolved_input)
    sample_output = resolve_tool_output_dir(resolved_input, output_dir, "antismash", sample_name=sample_name)
    display_name = f"antiSMASH ({sample_name})"

    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(BGC_MINING, tool_idx, total_tools, display_name)
        own_tool_lifecycle = True

    # antiSMASH refuses to overwrite non-empty result directories, so completed
    # results are reused to make repeated pipeline commands idempotent, whatever options they
    # ran with (a `full` run made before T379 keeps its --cb-subclusters, --rre and --tfbs results,
    # and a `comprehensive` or `standard` run made before T387 its --cb-subclusters results).
    if is_antismash_complete(sample_output):
        if reporter and log_file:
            reporter.progress(
                f"Reused completed antiSMASH output: {sample_output}",
                log_file=log_file,
            )
            if own_tool_lifecycle:
                reporter.complete_tool(
                    BGC_MINING,
                    tool_idx,
                    total_tools,
                    display_name,
                    details=str(sample_output),
                )
        return sample_output
    if sample_output.exists() and any(sample_output.iterdir()):
        raise RuntimeError(
            f"antiSMASH output directory is not empty but does not contain a complete result: {sample_output}. "
            "Remove the incomplete directory before retrying."
        )

    antismash_path = find_antismash_binaries()["antismash"]
    if not antismash_path:
        raise RuntimeError(f"antiSMASH is required: {_ANTISMASH_ENV_HINT}.")

    # The analysis toggles of the profile and --hmmdetection-strictness (antismash_profile_flags),
    # and the MEME Suite of its CASSIS: resolved before antiSMASH runs, so a profile or a MEME
    # that cannot run writes nothing (the empty directory above does not stop a later run).
    profile = antismash_profile(annotation_profile)
    profile_flags = antismash_profile_flags(
        profile,
        fullhmmer=fullhmmer,
        clusterblast=clusterblast,
        knownclusters=knownclusters,
        smcog_trees=smcog_trees,
        asf=asf,
        tigrfam=tigrfam,
        pfam2go=pfam2go,
        cc_mibig=cc_mibig,
    )
    if "--cassis" in profile_flags:
        # antiSMASH's CASSIS runs the one MEME Suite 4.11.2 cassis.pl runs too (T257, T258).
        profile_flags.extend(antismash_executable_paths())

    # antiSMASH 8.0.4's CASSIS stops the whole run on a circular record (CIRCULAR_RECORD_REASON), hours in: such a
    # record (a mitochondrial genome) is left out of the GenBank antiSMASH reads, before it starts. A FASTA input has
    # no topology, so nothing to leave out; the staged copy lives in z_work/ and is removed once antiSMASH ended.
    antismash_input, left_out = genome_file, []
    staging_dir = work_dir(sample_root_of(sample_output), BGC_MINING_WORK_STEP, "antismash") / "input"
    if annotation_file is None and "--cassis" in profile_flags:
        antismash_input, left_out = stage_antismash_input(genome_file, staging_dir)

    sample_output.mkdir(parents=True, exist_ok=True)
    command = [
        antismash_path,
        str(antismash_input),
        "--taxon",
        "fungi",
        "--output-dir",
        str(sample_output),
        # One copy of each file (T620, T612 b): antiSMASH's own <sample>.zip repackages its output folder (21 MB on a chromosome).
        # The option is antiSMASH 8.0.4's `--zip-output, --no-zip-output` (default True), read from its `--help-showall`.
        "--no-zip-output",
        "--cpus",
        str(resolve_cpus(cpus)),
        # The databases live outside every environment (antismash_database_dir).
        "--databases",
        str(antismash_database_dir()),
        *profile_flags,
    ]

    if extra_args:
        command.extend(extra_args)

    if annotation_file is None:
        # GenBank already contains the annotations, so antiSMASH must not rerun gene finding.
        command.extend(["--genefinding-tool", "none"])
    else:
        # Keep FASTA and GFF3 separate; antiSMASH reads the native GFF3 annotations directly.
        command.extend(["--genefinding-gff3", str(annotation_file)])

    # antiSMASH calls hmmscan, diamond, prodigal, ... from its own environment's bin/. It runs as
    # the leader of its own process group, not of its own session (new_session=False, T258): its
    # CASSIS calls os.setpgid(0, 0) before it starts MEME and FIMO, which a session leader may not do.
    env = tool_subprocess_env(Path(antismash_path).parent)
    limit = TimeLimit.start("antismash", timeout_min, tool=f"antiSMASH ({sample_name})")
    try:
        _run_antismash_command(
            command, env, limit, reporter, log_file, profile, profile_flags, genome_file, left_out,
            sample_output, display_name, tool_idx, total_tools, own_tool_lifecycle,
        )
    finally:
        if antismash_input != genome_file:
            antismash_input.unlink(missing_ok=True)
    # The records antiSMASH was not given, for the consolidation's run notes (written after the run: antiSMASH
    # refuses a non-empty directory).
    write_left_out_records(sample_output, left_out)
    # T748: what this run's pre-flight verified, for the consolidation to record (written after the run: antiSMASH refuses a non-empty directory)
    write_tool_record(sample_output, "antismash")
    return sample_output


#: What antiSMASH 8.0.4 says when it refuses the annotation of a GenBank record: two CDS features at one location (``common/secmet/record.py``) and a /translation longer than its
#: location allows (``common/secmet/features/cds_feature.py``). Both are met in NCBI RefSeq files (the former when each alternative transcript is a CDS feature of its own, the latter for
#: a CDS with the exception "reasons given in citation"); antiSMASH stops at the first it finds.
ANTISMASH_REPEATED_LOCATION = re.compile(r"Multiple CDS features have the same location: (?P<location>.+)")
ANTISMASH_LONG_TRANSLATION = re.compile(r"translation longer than location allows: (?P<needed>\d+) > (?P<held>\d+)(?:: (?P<gene>\S+))?")
#: The script of the repository that makes the copy antiSMASH accepts, named in the message (it is not installed with the package).
ANTISMASH_INPUT_SCRIPT = "tests/benchmark/derive_antismash_input.py"


class AntismashInputError(RuntimeError):
    """antiSMASH refused the GenBank file for a fault of its annotation, and the message says which and what to do (:func:`antismash_input_problem`)."""


def antismash_input_problem(output: str, genbank: Path | str) -> str | None:
    """The plain-words reason antiSMASH refused ``genbank``, from the last lines it wrote (``CalledProcessError.output``), or ``None`` when they are none of the two annotation faults that
    antiSMASH names: the caller then keeps the failure as it was. It says which record fault antiSMASH met first, that there may be more, that FunSuite never changes an input, and what to
    give it instead."""
    name = Path(genbank).name
    advice = (
        f"FunSuite does not change an input. Give it a copy without those CDS features ({ANTISMASH_INPUT_SCRIPT} of the FunSuite repository makes the copy and writes a record of "
        "every feature it leaves out), or correct the annotation, then run the step on the folder that holds the copy."
    )
    found = ANTISMASH_REPEATED_LOCATION.search(output)
    if found:
        return (
            f"antiSMASH refused {name}: two or more CDS features of one record sit at exactly the same location ({found.group('location').strip()}). It stops at the first it meets, "
            "so the file may hold more. NCBI RefSeq annotations that list each alternative transcript as a CDS feature of its own are like this. "
            f"{advice} The copy keeps the first CDS feature of each location, which loses no protein when the features share their translation."
        )
    found = ANTISMASH_LONG_TRANSLATION.search(output)
    if found:
        gene = found.group("gene")
        return (
            f"antiSMASH refused {name}: the CDS feature{f' of {gene}' if gene else ''} has a /translation that needs {found.group('needed')} bases but its location holds "
            f"{found.group('held')}. It stops at the first it meets, so the file may hold more. NCBI RefSeq writes such a CDS (with the exception \"reasons given in citation\") "
            f"for a protein that is not the translation of its coordinates. {advice} The copy loses those genes; the record names them."
        )
    return None


def _run_antismash_command(
    command: list[str],
    env: dict[str, str],
    limit: TimeLimit,
    reporter: PipelineReporter | None,
    log_file: Path | None,
    profile: str,
    profile_flags: list[str],
    genome_file: Path,
    left_out: list[LeftOutRecord],
    sample_output: Path,
    display_name: str,
    tool_idx: int,
    total_tools: int,
    own_tool_lifecycle: bool,
) -> None:
    """Run antiSMASH's command and say what it did (:func:`run_antismash`)."""
    if reporter and log_file:
        reporter.progress(
            f"Profile: {profile} ({len(set(profile_flags) & set(ANTISMASH_ANALYSIS_TOGGLES))} of "
            f"{len(ANTISMASH_ANALYSIS_TOGGLES)} analysis toggles, --hmmdetection-strictness "
            f"{ANTISMASH_HMMDETECTION_STRICTNESS}) | Input: {genome_file.name}",
            log_file=log_file,
        )
        for record in left_out:
            reporter.progress(f"Left out of antiSMASH's input: {record.name} ({record.reason})", log_file=log_file)
        try:
            reporter.run_command(command, log_file=log_file, env=env, limit=limit, new_session=False)
        except subprocess.CalledProcessError as exc:
            # antiSMASH's own message is in its tool log; the failure says it in plain words when it is a fault of the annotation (the other failures stay as they were)
            problem = antismash_input_problem(str(exc.output or ""), genome_file)
            if problem is None:
                raise
            reporter.record(log_file, problem)
            raise AntismashInputError(problem) from exc

        region_files = sorted(sample_output.glob("*.region*.gbk"))
        reporter.progress(
            f"Identified {len(region_files)} BGC region(s) with automated annotations",
            log_file=log_file,
        )
        if own_tool_lifecycle:
            reporter.complete_tool(
                BGC_MINING,
                tool_idx,
                total_tools,
                display_name,
                details=str(sample_output),
            )
    else:
        run_process(command, env=env, check=True, limit=limit, new_session=False)


class AntiSMASHTool(BaseTool):
    """antiSMASH BGC identification tool."""

    name = "antismash"
    step = BGC_MINING
    step_name = "BGC Identification"
    description = (
        "Fungal BGC identification using rule-based profile HMMs and ClusterBlast"
    )

    def check_dependencies(self) -> bool:
        problem = antismash_binaries_problem()
        if problem:
            raise RuntimeError(problem)
        if not check_antismash_databases():
            raise RuntimeError(_missing_databases_error())
        # The default profile (``full``) runs CASSIS, which needs the MEME Suite 4.11.2 (T258).
        meme_problems = antismash_meme_problems() if antismash_runs_cassis() else []
        if meme_problems:
            raise RuntimeError("\n".join(meme_problems))
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> None:
        setup_antismash(reporter=reporter)

    # run_antismash reads ``sample_name`` from its **kwargs.
    run_options = keyword_options(run_antismash) | {"sample_name"}

    def run(
        self,
        input_path: str | Path,
        output_dir: str | Path = "results",
        reporter: PipelineReporter | None = None,
        log_file: Path | None = None,
        tool_idx: int = 1,
        total_tools: int = 1,
        **kwargs: Any,
    ) -> Path:
        options = own_options(kwargs, self.run_options)
        cpus = options.pop("cpus", None)
        return run_antismash(
            input_path,
            output_dir=output_dir,
            cpus=cpus,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **options,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        return is_antismash_complete(result_dir)


registry.register(AntiSMASHTool())

#: BGC Mining tool modules that register themselves with ``registry`` when imported.
BGC_MINING_TOOL_MODULES: tuple[str, ...] = (
    "corefinder",
    "fbgm",
    "funbgcex",
    "icsbgc",
    "cassis",
    "starfish",
)

#: The BGC Mining tools that run ``cassis.pl`` and read the sample's antiSMASH output to skip the anchors antiSMASH's own
#: CASSIS already delimited (T260, decision 35). ``discover_bgcs`` names ``<sample>/antismash`` to them when antiSMASH
#: is part of the run (``STEP_TOOL_ORDER`` runs it first); the Snakemake rules of the two declare it as an input.
ANTISMASH_CASSIS_READERS: tuple[str, ...] = ("cassis", "icsbgc")

#: The BGC Mining tools that read the sample's standalone CASSIS run, to take the anchors it already gave to ``cassis.pl``
#: instead of running it on them a second time (T321, decision 42). ``discover_bgcs`` names that run's directory to
#: them when ``cassis`` is part of the run (``STEP_TOOL_ORDER`` runs it before ``icsbgc``); the Snakemake rule declares
#: it as an input.
STANDALONE_CASSIS_READERS: tuple[str, ...] = ("icsbgc",)

#: ``tool_unavailable`` status: tool name -> why its module could not be imported.
#: A tool listed here is never run; ``discover_bgcs`` refuses ``tools="all"`` and any
#: explicit request for it instead of silently dropping it.
TOOL_UNAVAILABLE: dict[str, str] = {}


def register_bgc_mining_tools() -> dict[str, str]:
    """Import every BGC Mining tool module so it registers itself; record import failures.

    Returns a copy of ``TOOL_UNAVAILABLE``. Import errors are recorded, never swallowed:
    a missing dependency is a pre-flight failure, not a silently shorter tool list.
    """
    for mod_name in BGC_MINING_TOOL_MODULES:
        try:
            importlib.import_module(f".{mod_name}", package=__package__)
        except ImportError as exc:
            TOOL_UNAVAILABLE[mod_name] = f"{type(exc).__name__}: {exc}"
        else:
            TOOL_UNAVAILABLE.pop(mod_name, None)
    return dict(TOOL_UNAVAILABLE)


def _tool_unavailable_error(unavailable: dict[str, str]) -> RuntimeError:
    lines = "\n  - ".join(f"{name}: {reason}" for name, reason in sorted(unavailable.items()))
    return RuntimeError(
        f"BGC Mining tool(s) unavailable in this environment (tool_unavailable):\n  - {lines}\n\n"
        "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
        "Run 'funsuite setup' or install the missing dependencies, or request only available tools."
    )


#: The consolidation keywords ``discover_bgcs`` sets itself for each genome: never an option.
#: ``tools_before`` (T168) is the number of mining tools it ran, so the consolidation's ``Tool i/n``
#: lines continue theirs; `funsuite bgc-mining` takes no option for it. ``asked_tools`` (T452) is the names of the mining
#: tools it ran, which the report's ``step_status`` needs to say that an asked tool left no output. ``input_from_step`` (T552) is
#: what the report records of an input that is Gene Prediction's GenBank, set from ``discover_bgcs(from_gene_prediction=True)``. ``starfish_dir`` (T569) is Gene Prediction's starfish run
#: directory, named to the consolidation when BGC Mining skipped starfish because Gene Prediction ran it on the same input.
CONSOLIDATION_ARGUMENTS: frozenset[str] = frozenset(
    {"sample_dir", "output_dir", "assembly_path", "reporter", "log_file", "tools_before", "asked_tools", "input_from_step", "starfish_dir"}
)
#: The tool keywords ``discover_bgcs`` sets itself for each genome beyond ``TOOL_RUN_ARGUMENTS``: never an option.
#: ``antismash_dir`` (T260) is the sample's own antiSMASH output, named to ``ANTISMASH_CASSIS_READERS`` when antiSMASH is
#: part of the run; one directory given for every genome would be another sample's for all but one. So is
#: ``standalone_cassis_dir`` (T321), the sample's standalone CASSIS output named to ``STANDALONE_CASSIS_READERS``.
DISCOVER_BGCS_TOOL_ARGUMENTS: frozenset[str] = frozenset({"antismash_dir", "standalone_cassis_dir"})

def _consolidation_switch(options: dict[str, Any], stage: str, default: bool) -> bool:
    """Pop ``run_<stage>`` and ``skip_<stage>`` out of ``options``: whether the stage runs.

    Either spelling, or both when they agree (``funsuite bgc-mining`` used to pass both for
    CoreFinder); values that contradict each other are a ``ValueError``. Neither: ``default``.
    """
    run = options.pop(f"run_{stage}", None)
    skip = options.pop(f"skip_{stage}", None)
    if run is not None and skip is not None and bool(run) == bool(skip):
        raise ValueError(f"discover_bgcs(): run_{stage}={run!r} contradicts skip_{stage}={skip!r}")
    if run is not None:
        return bool(run)
    if skip is not None:
        return not bool(skip)
    return default


def bgc_mining_option_names() -> frozenset[str]:
    """Every option ``discover_bgcs`` accepts in its ``**kwargs``.

    The ``run_options`` of the BGC Mining tools it runs (CoreFinder runs only inside the
    consolidation) and the options of ``consolidate_sample``, less what ``discover_bgcs`` sets
    itself.
    """
    from .consolidation.etl import CONSOLIDATE_SAMPLE_OPTIONS

    accepted = set(CONSOLIDATE_SAMPLE_OPTIONS - CONSOLIDATION_ARGUMENTS)
    for tool in registry.list_tools(step=BGC_MINING):
        if tool.name != "corefinder":
            accepted |= tool.run_options
    return frozenset(accepted - TOOL_RUN_ARGUMENTS - DISCOVER_BGCS_TOOL_ARGUMENTS)


def check_bgc_mining_options(options: Mapping[str, Any]) -> None:
    """Refuse an option that no BGC Mining tool and not the consolidation takes (T104).

    ``discover_bgcs`` hands one bag of every tool's options to every ``Tool.run``, and each
    picks its own (``BaseTool.run_options``), so a misspelt key would otherwise be dropped by
    all of them and the tool would run on its default. Raises ``TypeError`` naming the key.
    """
    reserved = sorted(options.keys() & (TOOL_RUN_ARGUMENTS | CONSOLIDATION_ARGUMENTS | DISCOVER_BGCS_TOOL_ARGUMENTS))
    if reserved:
        raise TypeError(
            f"discover_bgcs() sets {', '.join(reserved)} itself for each tool and genome; "
            "it is not an option"
        )
    accepted = bgc_mining_option_names()
    unknown = sorted(set(options) - accepted)
    if not unknown:
        return
    named = []
    for key in unknown:
        close = difflib.get_close_matches(key, sorted(accepted), n=1)
        named.append(f"{key!r} (did you mean {close[0]!r}?)" if close else repr(key))
    message = (
        f"discover_bgcs() got option(s) that no BGC Mining tool and not the consolidation takes: "
        f"{', '.join(named)}"
    )
    if TOOL_UNAVAILABLE:
        message += (
            "; tool module(s) not importable here, whose options are unknown: "
            + ", ".join(sorted(TOOL_UNAVAILABLE))
        )
    raise TypeError(message)


def discover_bgcs(
    genomes: list[str] | list[Path],
    output_dir: str | Path = "results",
    cpus: int | None = None,
    tools: list[str] | str | None = None,
    reporter: PipelineReporter | None = None,
    consolidate: bool = True,
    sample_name: str | None = None,
    from_gene_prediction: bool = False,
    **kwargs: Any,
) -> list[Path] | dict[str, list[Path]]:
    """Run BGC Mining BGC mining tools for a collection of genome folders.

    InterProScan and SMIPS are no BGC Mining tools (decision 41, T316): BGC Annotate runs them on the proteins of
    the consolidated BGCs.

    Outputs are organized in a sample-centric hierarchy:
    <output_dir>/<sample>/<tool>/

    ``cpus`` is the CPU count every tool and the consolidation searches use (``None``: every
    available CPU, T100); the tools run one after another, so each one gets all of them.

    With ``consolidate=True`` a consolidation error (BiG-SCAPE, MIBiG BLAST, a parser)
    for any genome raises ``RuntimeError`` naming every failed sample. The consolidation reports each
    stage it runs as one more tool of BGC Mining, numbered after the mining tools (``Tool 1/1:
    ANTISMASH``, then ``Tool 2/4: MIBiG DIAMOND search``, T168).

    ``from_gene_prediction`` (T552, ``funsuite bgc-mining --from-gene-prediction``) gives the consolidation Gene Prediction's annotated GenBank of the
    sample, ``<output_dir>/<sample>/gene_prediction/<sample>.gbk`` (named, never found), and every tool Gene Prediction's folder, which holds only that
    file (the tools take a genome folder), instead of the genome as given. A Gene Prediction output that is missing, failed, edited or made from another
    input than the genome given is refused before any tool runs (:func:`~funsuite_bgc_np.gene_prediction.hand_off.resolve_hand_off`, naming ``funsuite gene-prediction``). The consolidated report
    records it as ``metadata.input_from_step``. The sample keeps the name of the genome given.

    With ``from_gene_prediction`` BiG-SCAPE is never run (T616, decided 2026-10-31: "when execute step 0, always skip big-scape"): the consolidation records
    ``metadata.bigscape`` as ``skipped`` with the rule's reason, and asking for BiG-SCAPE (``run_bigscape=True``, or ``bigscape`` in ``tools``) is a
    ``ValueError`` naming the rule. ``skip_bigscape`` is accepted, as the default every caller passes. CoreFinder is switched on and off as for a genome (T823: it runs only over the
    cluster GenBank of a BGC a detector called, never over a whole sequence, and is not forced on).

    ``kwargs`` holds every BGC Mining tool's options and the consolidation's at once; each tool
    picks its own (``BaseTool.run_options``) and the consolidation the ones
    ``consolidate_sample`` names. A key that none of them takes is a ``TypeError`` raised
    before any tool runs (T104), and ``run_<stage>`` / ``skip_<stage>`` for ``mibig_blast``,
    ``bigscape`` and ``corefinder`` may be given in either spelling, or both when they agree.
    """
    # Register BGC Mining tools; an import failure is recorded, not hidden.
    unavailable = register_bgc_mining_tools()
    # Every option is checked before any tool runs or anything is written (T104).
    check_bgc_mining_options(kwargs)

    corefinder_requested = False
    bigscape_requested = False
    if tools == "all" or (isinstance(tools, list) and "all" in tools):
        # "all" means every BGC Mining tool: refuse to run a silently shorter list.
        if unavailable:
            raise _tool_unavailable_error(unavailable)
        # Initial pre-consolidation mining runs cluster detection tools;
        # CoreFinder is an optional post-consolidation token classifier (not run by default).
        requested_tools = [
            t.name for t in registry.list_tools(step=BGC_MINING) if t.name != "corefinder"
        ]
    elif tools is not None:
        raw_requested = [t.strip() for t in tools.split(",")] if isinstance(tools, str) else list(tools)
        # Normalize iscbgc alias to icsbgc
        raw_requested = ["icsbgc" if t.lower() == "iscbgc" else t for t in raw_requested]
        blocked = {t: unavailable[t.lower()] for t in raw_requested if t.lower() in unavailable}
        if blocked:
            raise _tool_unavailable_error(blocked)
        if "corefinder" in raw_requested:
            corefinder_requested = True
            if reporter:
                reporter.initialization(
                    "Notice: CoreFinder is an optional post-consolidation token classifier. "
                    "It will execute post-consolidation across all consolidated BGCs."
                )
            raw_requested = [t for t in raw_requested if t != "corefinder"]

        # Filter out post-consensus and consolidation tools that are not candidate mining tools
        bigscape_requested = any(t.lower() == "bigscape" for t in raw_requested)
        non_mining_tools = {"bigscape", "consensus", "consolidate", "consolidation", "mibig_blast"}
        raw_requested = [t for t in raw_requested if t.lower() not in non_mining_tools]

        requested_tools = raw_requested or ["antismash"]
    else:
        requested_tools = ["antismash"]

    tool_objects = registry.resolve_tools_for_step(
        step=BGC_MINING, requested=requested_tools, default=["antismash"]
    )
    # The consolidation's options, resolved once for every genome: each switch from either of
    # its spellings, so consolidate_sample gets each keyword exactly once (T104; `funsuite
    # mine` passed both run_corefinder and skip_corefinder, and the second one reached it twice).
    from .consolidation.etl import BIGSCAPE_STEP_0_REFUSAL, CONSOLIDATE_SAMPLE_OPTIONS, EVERY_GENE_STEP_0_REFUSAL

    consolidation_options = dict(kwargs)
    run_mibig = _consolidation_switch(consolidation_options, "mibig_blast", True)
    bigscape_requested = bigscape_requested or bool(consolidation_options.get("run_bigscape"))
    run_bs = _consolidation_switch(consolidation_options, "bigscape", True)
    if from_gene_prediction:
        # BiG-SCAPE is never run on Gene Prediction's output (T616, decided 2026-10-31); asking for it is refused naming the rule. skip_bigscape=False is no request:
        # every caller passes it as the default, and the consolidation records the skip itself (BIGSCAPE_STEP_0_REASON).
        if bigscape_requested:
            raise ValueError(f"discover_bgcs(): {BIGSCAPE_STEP_0_REFUSAL}")
        run_bs = False
        if consolidation_options.get("every_gene"):
            raise ValueError(f"discover_bgcs(): {EVERY_GENE_STEP_0_REFUSAL}")  # before any mining tool runs, not after hours of them
    # CoreFinder is optional, not run by default unless explicitly requested, with or without Gene Prediction (T823: the T614 rule that forced it on is gone)
    run_cf = _consolidation_switch(consolidation_options, "corefinder", corefinder_requested)
    # `kwargs` holds every BGC Mining tool's options at once; consolidate_sample takes only its own
    # named ones (no **kwargs since T97), so the others (f-BGM, FunBGCeX, CASSIS, ... options)
    # stay with the tools.
    consolidation_options = own_options(consolidation_options, CONSOLIDATE_SAMPLE_OPTIONS)
    # The run's CPU count (`mine --cpus`, the web job's cpus) also sizes the DIAMOND, BiG-SCAPE
    # and CoreFinder runs made inside consolidation (T88, T100).
    cpus = resolve_cpus(cpus)
    consolidation_options.setdefault("mibig_threads", cpus)
    consolidation_options.setdefault("bigscape_cores", cpus)
    consolidation_options.setdefault("corefinder_threads", cpus)

    output_path = Path(output_dir).expanduser().resolve()

    def sample_of(genome: str | Path) -> str:
        return sample_name if (sample_name and len(genomes) == 1) else extract_sample_name(genome)

    # Gene Prediction's GenBank in place of each genome, when asked (T552): resolved, and so checked, before anything is made or run.
    hand_offs: dict[str, Any] = {}
    if from_gene_prediction:
        from .gene_prediction.hand_off import resolve_for_genome

        for genome in genomes:
            hand_off = resolve_for_genome(genome, output_path, sample_name=sample_of(genome))
            hand_offs[hand_off.sample] = hand_off
            if reporter:
                reporter.initialization(
                    f"Reading Gene Prediction's annotated GenBank {hand_off.genbank} for sample {hand_off.sample} ({hand_off.gene_count} gene model(s) "
                    f"kept by the {hand_off.strategy} strategy; original input sha256 {hand_off.original_input_sha256[:12]}...)."
                )
                if not hand_off.gene_count:
                    reporter.warn(
                        f"Gene Prediction kept no gene model for sample {hand_off.sample} (its report is flagged no_gene_predicted): the mining tools "
                        "have no gene to read in this GenBank."
                    )

    def tool_input(genome: str | Path, s_name: str) -> Path:
        """What a mining tool reads for ``genome``: Gene Prediction's folder (the tools take a genome folder; it holds the one GenBank, checked), else the genome as given."""
        return hand_offs[s_name].directory if s_name in hand_offs else Path(genome).expanduser()

    def step_0_starfish(s_name: str) -> Any:
        """Gene Prediction's starfish run for the sample (``HandOff.starfish``), when BGC Mining skips starfish and reads it instead (T569): Gene Prediction ran starfish on this very input."""
        hand_off = hand_offs.get(s_name)
        return hand_off.starfish if hand_off is not None else None

    for s_name, hand_off in hand_offs.items():
        if reporter and hand_off.starfish is not None:
            reporter.initialization(
                f"starfish ran in Gene Prediction for sample {s_name} ({hand_off.starfish.captains} candidate captain(s), run directory {hand_off.starfish.directory}, "
                f"manifest sha256 {hand_off.starfish.manifest_sha256[:12]}...): BGC Mining does not run it again and reads that run."
            )
        elif reporter and hand_off.starfish_not_reused and any(t.name == "starfish" for t in tool_objects):
            reporter.initialization(f"starfish runs in BGC Mining for sample {s_name}: Gene Prediction's result is not reused ({hand_off.starfish_not_reused}).")

    output_path.mkdir(parents=True, exist_ok=True)
    skipped_starfish = sum(1 for genome in genomes if step_0_starfish(sample_of(genome)) is not None and any(t.name == "starfish" for t in tool_objects))
    total_tools = len(tool_objects) * len(genomes) - skipped_starfish
    tool_counter = 0
    results: dict[str, list[Path]] = {tool.name: [] for tool in tool_objects}
    # The standalone CASSIS output of each sample, once that tool has run on it in this run (T321).
    standalone_cassis_dirs: dict[str, Path] = {}

    for tool in tool_objects:
        for genome in genomes:
            if tool.name == "starfish" and step_0_starfish(sample_of(genome)) is not None:
                continue  # Gene Prediction ran starfish on this input (T569): its run is read by the consolidation below, and the report says so
            tool_counter += 1
            s_name = sample_of(genome)
            display_name = (
                f"{tool.name.upper()} ({s_name})"
                if len(genomes) > 1 or len(tool_objects) > 1
                else tool.name.upper()
            )

            # Sample-centric output directory: <output_root>/<sample>/<tool>
            sample_root = sample_root_dir(output_path, s_name)
            tool_out = ResultsLayout(sample_root).write_path(Path(tool.name)) if tool.name in MINING_TOOL_FOLDERS else sample_root / tool.name
            tool_out.mkdir(parents=True, exist_ok=True)

            log_file = None
            if reporter:
                log_file = reporter.start_tool(
                    step=BGC_MINING,
                    tool=tool_counter,
                    tool_count=total_tools,
                    name=display_name,
                )

            tool_kwargs = dict(kwargs)
            if tool.name in ANTISMASH_CASSIS_READERS and "antismash" in results:
                # CASSIS once per anchor gene (T260, decision 35): antiSMASH ran first in this run, so cassis.pl
                # skips the anchors its CASSIS already delimited (its core genes).
                tool_kwargs["antismash_dir"] = ResultsLayout(sample_root).tool_dir("bgc_mining", "antismash")
            if tool.name in STANDALONE_CASSIS_READERS and "cassis" in results:
                # CASSIS once per anchor gene (T321, decision 42): standalone CASSIS ran first in this run, so icsbgc
                # reads the anchors it already gave to cassis.pl instead of running cassis.pl on them again.
                if s_name not in standalone_cassis_dirs:
                    raise RuntimeError(
                        f"standalone CASSIS is part of this run but has not run on sample {s_name} before "
                        f"{tool.name}: STEP_TOOL_ORDER must run 'cassis' first (CASSIS once per anchor gene)"
                    )
                tool_kwargs["standalone_cassis_dir"] = standalone_cassis_dirs[s_name]
            result_dir = tool.run(
                tool_input(genome, s_name),
                output_dir=tool_out,
                reporter=reporter,
                log_file=log_file,
                tool_idx=tool_counter,
                total_tools=total_tools,
                cpus=cpus,
                **tool_kwargs,
            )
            results[tool.name].append(result_dir)
            if tool.name == "cassis":
                standalone_cassis_dirs[s_name] = Path(result_dir)

            if reporter and log_file:
                reporter.complete_tool(
                    step=BGC_MINING,
                    tool=tool_counter,
                    tool_count=total_tools,
                    name=display_name,
                    details=str(result_dir),
                )

    # Automatic BGC Mining Consensus Merging (Consolidate Stage)
    if consolidate:
        from .consolidation import consolidate_sample

        # A failed consolidation fails the run: every genome is still attempted, then all
        # failures are raised together, so no caller can carry on with a stale dataset.
        failures: list[tuple[str, Exception]] = []
        for genome in genomes:
            s_name = sample_of(genome)
            sample_root = sample_root_dir(output_path, s_name)
            if sample_root.is_dir():
                try:
                    consolidate_sample(
                        sample_dir=sample_root,
                        assembly_path=hand_offs[s_name].genbank if s_name in hand_offs else genome,
                        input_from_step=hand_offs[s_name].metadata() if s_name in hand_offs else None,
                        reporter=reporter,
                        tools_before=total_tools,
                        asked_tools=[tool.name for tool in tool_objects if not (tool.name == "starfish" and step_0_starfish(s_name) is not None)],
                        starfish_dir=step_0_starfish(s_name).directory if step_0_starfish(s_name) is not None else None,
                        run_mibig_blast=run_mibig,
                        skip_mibig_blast=not run_mibig,
                        run_bigscape=run_bs,
                        skip_bigscape=not run_bs,
                        run_corefinder=run_cf,
                        skip_corefinder=not run_cf,
                        **consolidation_options,
                    )
                except (RuntimeError, ValueError, KeyError, OSError) as exc:
                    if reporter:
                        reporter.warn(f"Consolidation failed for sample {s_name}: {exc}")
                    failures.append((s_name, exc))
                refresh_manifest(sample_root)  # the end of BGC Mining: the tree's manifest (a layout-2 tree only)

        if failures:
            raise RuntimeError(
                "Consolidation failed for "
                + "; ".join(f"sample {name}: {exc}" for name, exc in failures)
            ) from failures[0][1]

    if len(tool_objects) == 1:
        return results[tool_objects[0].name]
    return results
