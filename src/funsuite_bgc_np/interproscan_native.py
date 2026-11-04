"""InterProScan 6.0.3.0 without containers, on Linux x86_64 (card T656).

InterProScan 6 is a Nextflow pipeline whose processes name a container image each (``container 'interpro/hmmer:3.3'`` ...) and
whose documentation lists a container runtime as a requirement (``pipeline/docs/index.md``). Without ``-profile <engine>``
Nextflow ignores those directives and runs each process's script on the host, which finds its tool by name on ``PATH``. A host
with no usable container engine (the user's EBC workstation: no root, no Docker access, no Podman or Apptainer; decision of
2026-11-02, "no containers. interpro is linux native. just install it") can therefore run the SAME pipeline clone once every
member tool is installed on ``PATH`` at the version of upstream's own Dockerfile. That is FunSuite's deployment, not upstream's
documented one, so every place that records the install or a run says ``execution: native``.

**What is installed** (:data:`NATIVE_TOOLS`, one row per tool with its version, origin and the Dockerfile it comes from; the
specs ``workflow/envs/interproscan_native.yaml`` and ``interproscan_signalp.yaml`` and the post-deploy script are kept equal to
it by ``tests/test_interproscan_native.py``):

- ``funsuite-interproscan-native`` (:data:`NATIVE_ENV_VAR`): HMMER 3.3, HMMER 2.3.2 (``hmmpfam``), EPA-ng 0.3.8, Biopython 1.83,
  BLAST+ 2.15.0 (``rpsblast``), pftools 3.2.12 (``pfsearchV3``, ``pfscanV3``), perl, Python 3.12, OpenJDK 17, zip and unzip and
  procps from conda; and, pinned by size and sha256 by the post-deploy script, the files the images download: cath-resolve-hits
  v0.16.10, RpsbProc, fingerPRINTScan, sfld_postprocess, ncoils 2.2.1 (built with its own Makefile), idrpred 1.0.3 and Apache Groovy
  4.0.27 with a FunSuite launcher (below). Every unversioned download was compared byte for byte with the file inside the pinned
  image on 2026-11-02.
- ``funsuite-interproscan-signalp`` (:data:`SIGNALP_ENV_VAR`), only when the user's licensed SignalP 6 copy is installed: the
  runtime of its image (torch 1.13.1, numpy 1.21.6, matplotlib 3.5.3, tqdm 4.67.1, on Python 3.8 because conda-forge builds no
  torch 1.13.1 for the image's Python 3.7). The SignalP processes get it through a ``beforeScript`` of the run's Nextflow config
  (:func:`native_config_text`), so no other process sees its ``python``.
- Phobius 1.01 (card T306, the user's licensed copy installed by ``funsuite setup --tools phobius``): no environment of its own and no
  conda package. InterProScan's ``SEARCH_PHOBIUS`` copies the installed directory, rewrites the copy's ``phobius.pl`` to call the
  archive's static x86-64 ``decodeanhmm.64bit`` and runs it, so the host supplies ``/usr/bin/perl`` (the script's interpreter) and an
  executable directory; :func:`~funsuite_bgc_np.phobius.native_runtime_problems` is the pre-flight of both.
- Not installed (:data:`NOT_INSTALLED_NATIVELY`): DeepTMHMM2 (card T657), TMbed and InterPro-N (not offered:
  :data:`~funsuite_bgc_np.interproscan.NOT_OFFERED`) and ``esl-translate`` (nucleotide input only).

**The path the images fix.** ``ADD_XREFS`` and ``REPRESENTATIVE_LOCATIONS`` run ``bin/*.groovy`` with the classpath
``/opt/interproscan6/lib``, where the groovy image keeps the pipeline's ``lib/``. Upstream's files are not edited (the clone is
shared with the container route): the post-deploy script installs a FunSuite ``groovy`` launcher in the environment that maps that
path to the ``lib/`` of the clone the run uses (``FUNSUITE_INTERPROSCAN_LIB``, set by :func:`native_run_environment`) and starts
Apache's own groovy with the environment's JDK 17.

**What a run changes** (container runs are untouched): no ``-profile``, ``PATH`` led by the native environment's ``bin/``,
``FUNSUITE_INTERPROSCAN_LIB``, and Nextflow's home (``NXF_HOME``) and temporary directory (``TMPDIR``) inside the run's own scratch
directory, never in the user's ``HOME`` or ``/tmp`` (the EBC home disk is full). Nothing downloads at run time: the pipeline has no
plugins, ``NXF_OFFLINE`` is set, and the data was installed by ``funsuite setup``.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .reporting import TimeLimit, ToolTimeoutError, run_process
from .tool_envs import distribution_version, env_bin_dir, tool_subprocess_env, unset_variable_note

#: The ``execution`` values of an install record and of a run record. A record without one is :data:`EXECUTION_CONTAINER`.
EXECUTION_CONTAINER = "container"
EXECUTION_NATIVE = "native"
EXECUTIONS: tuple[str, ...] = (EXECUTION_NATIVE, EXECUTION_CONTAINER)
#: The engine word of a native run (``build_interproscan_command(engine=...)``): no ``-profile`` is passed.
ENGINE_NATIVE = "native"
#: ``funsuite setup --interproscan-engine``: ``auto`` is native on Linux x86_64 and a container engine elsewhere.
ENGINE_AUTO = "auto"
#: Version of the table below, recorded in the install record (``native.table_version``): a change of any pin moves it.
NATIVE_TABLE_VERSION = "1"

NATIVE_ENV_VAR = "FUNSUITE_INTERPROSCAN_NATIVE_ENV"
NATIVE_ENV_FILE = "workflow/envs/interproscan_native.yaml"
NATIVE_ENV_NAME = "funsuite-interproscan-native"
SIGNALP_ENV_VAR = "FUNSUITE_INTERPROSCAN_SIGNALP_ENV"
SIGNALP_ENV_FILE = "workflow/envs/interproscan_signalp.yaml"
SIGNALP_ENV_NAME = "funsuite-interproscan-signalp"

#: The ``withName`` selector of SignalP's processes: ``RUN_SIGNALP_CPU`` and ``RUN_SIGNALP_GPU`` of ``modules/signalp`` as ``subworkflows/signalp`` includes them
#: (``RUN_SIGNALP_CPU_EUK`` is the one that runs: the trace of the container route names it; found by the first native run of card T656).
SIGNALP_PROCESSES = "RUN_SIGNALP_.*"

#: The run's scratch directory inside its output directory: Nextflow's home and temporary directory (removed after the run).
NATIVE_SCRATCH_DIR = ".funsuite_native"
#: The variable the ``groovy`` launcher reads: the ``lib/`` of the pipeline clone the run uses.
LIB_VARIABLE = "FUNSUITE_INTERPROSCAN_LIB"
#: The path the groovy image keeps the pipeline's ``lib/`` in, which the module scripts pass as the classpath.
CONTAINER_LIB = "/opt/interproscan6/lib"
#: A line of the launcher the post-deploy script writes, which the pre-flight looks for (an upstream ``groovy`` is refused).
LAUNCHER_MARKER = "FunSuite-BGC-NP launcher of Apache Groovy"

#: ``members`` of a tool every run needs.
EVERY_RUN = "*"

NATIVE_NOTICE = (
    "InterProScan 6 runs without containers here (execution: native): its member tools are installed by 'funsuite setup' in the "
    f"conda environments '{NATIVE_ENV_NAME}' (and '{SIGNALP_ENV_NAME}' for SignalP 6) at the versions of upstream's own Dockerfiles. "
    "InterProScan 6's documentation lists a container runtime as a requirement, so this is FunSuite's deployment, not upstream's documented one."
)
#: What a native install does not hold, with why (recorded as ``native.not_installed``).
NOT_INSTALLED_NATIVELY: dict[str, str] = {
    "DeepTMHMM2": (
        "not installed natively (card T657): its image is 16.7 GB of torch and checkpoints; leave it out "
        "(`funsuite bgc-annotate --no-deeptmhmm2`, `bgc_annotate.deeptmhmm2.enabled: false`, a web job's `deeptmhmm2: false`, "
        "`funsuite interproscan --applications <members>`)"
    ),
}


@dataclass(frozen=True)
class NativeTool:
    """One tool of the native install: what upstream's Dockerfile installs for a member, at its version."""

    name: str
    version: str
    #: ``conda`` (a package of the spec), ``download`` (a file the post-deploy script fetches, pinned by size and sha256),
    #: ``build`` (built there from a pinned archive) or ``package`` (a Python package the post-deploy script installs).
    origin: str
    #: The members that run it (:class:`~funsuite_bgc_np.interproscan.Member` names), or :data:`EVERY_RUN`.
    members: tuple[str, ...]
    #: The Dockerfile it comes from, under the pipeline clone (``modules/<member>/Dockerfile``, ``docker/groovy.Dockerfile``).
    dockerfile: str
    #: The executables the environment's ``bin/`` must hold.
    programs: tuple[str, ...] = ()
    #: The command whose output states the version (the first word is a program of ``bin/``) and the regex whose group 1 is it.
    probe: tuple[str, ...] = ()
    pattern: str = ""
    #: A Python distribution whose installed version is the probe (read from the environment's interpreter, nothing imported).
    distribution: str = ""
    #: A conda package whose record in ``conda-meta/`` must state ``version`` (for a program that prints none).
    package: str = ""


@dataclass(frozen=True)
class PinnedFile:
    """A file of the environment that is not a package: its path under the prefix, its size and its sha256."""

    path: str
    size: int
    sha256: str
    tool: str


@dataclass(frozen=True)
class Download:
    """One download of the post-deploy script (``fetch URL FILE SIZE SHA256``)."""

    url: str
    size: int
    sha256: str


_HMMER_MEMBERS = (
    "AntiFam",
    "CATH-Gene3D",
    "CATH-FunFam",
    "NCBIFAM",
    "PANTHER",
    "Pfam",
    "PIRSF",
    "PIRSR",
    "SFLD",
    "SMART",
    "SUPERFAMILY",
)
_GROOVY_DOCKERFILE = "docker/groovy.Dockerfile"

#: The tools of ``funsuite-interproscan-native``, from the Dockerfiles of InterProScan 6.0.3.0 (read at its tag, 2026-11-02).
NATIVE_TOOLS: tuple[NativeTool, ...] = (
    NativeTool("HMMER", "3.3", "conda", _HMMER_MEMBERS, "modules/hmmer/Dockerfile", ("hmmsearch", "hmmscan"), ("hmmsearch", "-h"), r"# HMMER (\S+)", package="hmmer"),
    NativeTool("HMMER2", "2.3.2", "conda", ("SMART",), "modules/smart/Dockerfile", ("hmmpfam2", "hmmpfam"), ("hmmpfam", "-h"), r"HMMER (\S+) \(", package="hmmer2"),
    NativeTool("EPA-ng", "0.3.8", "conda", ("PANTHER",), "modules/panther/Dockerfile", ("epa-ng",), ("epa-ng", "--version"), r"v(\d+\.\d+\.\d+)", package="epa-ng"),
    NativeTool("Biopython", "1.83", "conda", ("PANTHER",), "modules/panther/Dockerfile", distribution="biopython"),
    NativeTool(
        "cath-resolve-hits",
        "0.16.10",
        "download",
        ("CATH-Gene3D", "CATH-FunFam"),
        "modules/cath/Dockerfile",
        ("cath-resolve-hits",),
        ("cath-resolve-hits", "--version"),
        r"cath-resolve-hits v(\d+\.\d+\.\d+)",
    ),
    NativeTool("BLAST+ rpsblast", "2.15.0", "conda", ("CDD",), "modules/cdd/Dockerfile", ("rpsblast",), ("rpsblast", "-version"), r"rpsblast: (\S+?)\+", package="blast"),
    NativeTool("RpsbProc", "0.5.0", "download", ("CDD",), "modules/cdd/Dockerfile", ("rpsbproc",), ("rpsbproc", "-version"), r"rpsbproc:\s*(\S+)"),
    NativeTool("pftools", "3.2.12", "conda", ("HAMAP", "PROSITE-patterns", "PROSITE-profiles"), "modules/pftools/Dockerfile", ("pfsearchV3", "pfscanV3"), package="pftools"),
    NativeTool("perl", "", "conda", ("PROSITE-patterns", "SUPERFAMILY"), "modules/pftools/Dockerfile", ("perl",)),
    NativeTool("fingerPRINTScan", "3.597", "download", ("PRINTS",), "modules/prints/Dockerfile", ("fingerPRINTScan",)),
    NativeTool("sfld_postprocess", "ebiftp", "download", ("SFLD",), "modules/sfld/Dockerfile", ("sfld_postprocess",)),
    NativeTool("ncoils", "2.2.1", "build", ("COILS",), "modules/coils/Dockerfile", ("ncoils",)),
    NativeTool("idrpred", "1.0.3", "package", ("MobiDB-lite",), "modules/mobidblite/Dockerfile", ("idrpred",), distribution="idrpred"),
    NativeTool("zip", "", "conda", ("SMART",), "modules/smart/Dockerfile", ("zip", "unzip")),
    NativeTool("Python", "3.12", "conda", ("PANTHER", "CATH-Gene3D", "CATH-FunFam", "MobiDB-lite"), "modules/panther/Dockerfile", ("python3",), ("python3", "-V"), r"Python (3\.\d+)"),
    NativeTool("OpenJDK", "17", "conda", (EVERY_RUN,), _GROOVY_DOCKERFILE, ("java",), ("java", "-version"), r'version "(\d+)'),
    NativeTool("Apache Groovy", "4.0.27", "download", (EVERY_RUN,), _GROOVY_DOCKERFILE, ("groovy",)),
    NativeTool("procps", "", "conda", (EVERY_RUN,), _GROOVY_DOCKERFILE, ("ps",)),
)

#: The files of the environment pinned by size and sha256 (checked by size in every pre-flight, by sha256 in ``funsuite setup`` and
#: ``--check-only``): what the post-deploy script installs, byte for byte the files inside the pinned images.
PINNED_FILES: tuple[PinnedFile, ...] = (
    PinnedFile("bin/cath-resolve-hits", 6_417_184, "538a43d60df049a4959cb8a2ca8d704a21b6dbd10c439384aedbdb18bd02b5b7", "cath-resolve-hits"),
    PinnedFile("opt/rpsbproc/rpsbproc", 15_739_416, "0f584244ebb92121ed91764e55847fb9a6dd49a997eac23f13c9aad1de5c497d", "RpsbProc"),
    PinnedFile("bin/fingerPRINTScan", 1_031_783, "88518e206d94a6c282058703e98cddd7a9b8219a98ec111e4382bedb10a470cf", "fingerPRINTScan"),
    PinnedFile("bin/sfld_postprocess", 271_024, "a8f002fb826eab6a8053379ed2d687819dd237c133ddbabd59825670a295dc59", "sfld_postprocess"),
    PinnedFile("opt/groovy-4.0.27/lib/groovy-4.0.27.jar", 7_713_283, "c9103813240be47a6c48bcdda7c5ed2e5fc9ecba3251c6ab8122258230a97f9d", "Apache Groovy"),
)

#: The downloads of ``interproscan_native.post-deploy.sh`` (a test keeps the script equal to this table).
DOWNLOADS: tuple[Download, ...] = (
    Download(
        "https://github.com/UCLOrengoGroup/cath-tools/releases/download/v0.16.10/cath-resolve-hits.ubuntu-20.04",
        6_417_184,
        "538a43d60df049a4959cb8a2ca8d704a21b6dbd10c439384aedbdb18bd02b5b7",
    ),
    Download(
        "https://ftp.ncbi.nih.gov/pub/mmdb/cdd/rpsbproc/RpsbProc-x64-linux.tar.gz",
        5_368_365,
        "eebcffcb629704241f0d8787f7eaf52998d4edc3fc646a2c4544d60892a265b8",
    ),
    Download(
        "https://ftp.ebi.ac.uk/pub/databases/interpro/databases/prints/fingerPRINTScan",
        1_031_783,
        "88518e206d94a6c282058703e98cddd7a9b8219a98ec111e4382bedb10a470cf",
    ),
    Download(
        "https://ftp.ebi.ac.uk/pub/databases/interpro/databases/sfld/sfld_postprocess",
        271_024,
        "a8f002fb826eab6a8053379ed2d687819dd237c133ddbabd59825670a295dc59",
    ),
    Download(
        "https://github.com/ebi-pf-team/ncoils/archive/refs/tags/2.2.1.tar.gz",
        17_248,
        "bdb794fdd0136e97e80899e29372d177671fa76420a333d959cbaf575e2389bb",
    ),
    Download(
        "https://github.com/matthiasblum/idrpred/archive/refs/tags/1.0.3.zip",
        7_487_683,
        "e479cedd0914ef330e072717d9f440d9da61263358ca519e6126408230cd0da9",
    ),
    Download(
        "https://archive.apache.org/dist/groovy/4.0.27/distribution/apache-groovy-binary-4.0.27.zip",
        30_200_400,
        "bc917c8bb01b2832f124a7bd63a3c72ba5e83ef7f056650dfd9a2f7944960685",
    ),
)

#: The Python packages of ``funsuite-interproscan-signalp`` (the pip lines of the SignalP image's Dockerfile: ``torch~=1.13.1``,
#: ``numpy~=1.21.6``, ``matplotlib~=3.5.3``, ``tqdm~=4.67.1``) and the Python minor the environment holds.
SIGNALP_PACKAGES: dict[str, str] = {"torch": "1.13.1", "numpy": "1.21.6", "matplotlib": "3.5.3", "tqdm": "4.67.1"}
SIGNALP_PYTHON = "3.8"
SIGNALP_DOCKERFILE = "modules/signalp/Dockerfile"

HELPER_ENV_HINT = (
    f"'funsuite setup --tools interproscan' creates {NATIVE_ENV_FILE} (conda env '{NATIVE_ENV_NAME}') and stores {NATIVE_ENV_VAR} in the "
    f"funsuite environments; otherwise point {NATIVE_ENV_VAR} at that environment's prefix; nothing is installed at run time"
)
SIGNALP_ENV_HINT = (
    f"'funsuite setup --tools interproscan' creates {SIGNALP_ENV_FILE} (conda env '{SIGNALP_ENV_NAME}') when your licensed SignalP 6 copy is "
    f"installed and stores {SIGNALP_ENV_VAR}; otherwise point {SIGNALP_ENV_VAR} at that environment's prefix; nothing is installed at run time"
)


# ==============================================================================
# Where the install runs
# ==============================================================================


def native_platform_problem(system: str | None = None, machine: str | None = None) -> str | None:
    """Why InterProScan cannot run without containers on this host, or ``None`` (Linux x86_64)."""
    system = sys.platform if system is None else system
    machine = platform.machine() if machine is None else machine
    if system.startswith("linux") and machine.lower() in ("x86_64", "amd64"):
        return None
    return (
        f"InterProScan runs without containers on Linux x86_64 only (this host is {system}/{machine or 'unknown'}): several member tools "
        "are Linux x86-64 executables (cath-resolve-hits, RpsbProc, fingerPRINTScan, sfld_postprocess and the programs bundled in idrpred), so "
        "the native route has no build for this platform. Here InterProScan runs its member tools in containers: install Docker or Podman "
        "(Docker Desktop on macOS), or Apptainer or SingularityCE on Linux, and run 'funsuite setup --tools interproscan'."
    )


def default_execution() -> str:
    """What ``funsuite setup`` installs when nothing is asked: native on Linux x86_64, containers elsewhere."""
    return EXECUTION_CONTAINER if native_platform_problem() else EXECUTION_NATIVE


def install_execution(record: Mapping[str, Any] | None) -> str:
    """The execution of an install record: ``native`` when it says so, else ``container`` (a record written before T656 has no key)."""
    return EXECUTION_NATIVE if isinstance(record, Mapping) and record.get("execution") == EXECUTION_NATIVE else EXECUTION_CONTAINER


def run_engine(record: Mapping[str, Any] | None) -> str:
    """The engine word of a run on the install ``record``: :data:`ENGINE_NATIVE`, else its container engine."""
    if install_execution(record) == EXECUTION_NATIVE:
        return ENGINE_NATIVE
    return str((record or {}).get("container_engine") or "")


# ==============================================================================
# The environments
# ==============================================================================


def native_env_bin() -> Path | None:
    """``bin/`` of ``funsuite-interproscan-native`` (``FUNSUITE_INTERPROSCAN_NATIVE_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(NATIVE_ENV_VAR)


def signalp_env_bin() -> Path | None:
    """``bin/`` of ``funsuite-interproscan-signalp`` (``FUNSUITE_INTERPROSCAN_SIGNALP_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(SIGNALP_ENV_VAR)


def _file_sha256(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def needed_tools(applications: Sequence[str]) -> list[NativeTool]:
    """The tools of :data:`NATIVE_TOOLS` a run of ``applications`` (member names) uses: every run's, and those of its members."""
    asked = set(applications)
    return [tool for tool in NATIVE_TOOLS if EVERY_RUN in tool.members or asked.intersection(tool.members)]


def _probe_version(bin_dir: Path, tool: NativeTool) -> str | None:
    """What ``tool``'s probe prints as its version (run offline, in the native environment), or ``None`` when it prints none."""
    result = run_process(
        [str(bin_dir / tool.probe[0]), *tool.probe[1:]],
        limit=TimeLimit.probe(f"the {tool.name} version probe of {bin_dir}"),
        capture_output=True,
        text=True,
        env=tool_subprocess_env(bin_dir),
    )
    found = re.search(tool.pattern, f"{result.stdout}\n{result.stderr}")
    return found.group(1) if found else None


def conda_package_version(prefix: Path, package: str) -> str | None:
    """The version ``conda-meta/`` records for ``package`` in the environment ``prefix`` (``None``: not installed): what a program that
    prints no version is checked by. Read from the package record, nothing is run."""
    for record in sorted((prefix / "conda-meta").glob(f"{package}-*.json")):
        try:
            data = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("name") == package and isinstance(data.get("version"), str):
            return data["version"]
    return None


def _stated_version(bin_dir: Path, tool: NativeTool) -> str | None:
    """The version ``tool`` states in the environment: its Python distribution, its conda package record or its probe's output."""
    if tool.distribution:
        return distribution_version(bin_dir / "python", tool.distribution)
    if tool.package and not tool.probe:
        return conda_package_version(bin_dir.parent, tool.package)
    return _probe_version(bin_dir, tool)


def tool_versions(applications: Sequence[str], bin_dir: Path | None = None) -> dict[str, str | None]:
    """The version each tool a run of ``applications`` needs states in the native environment (``None``: it states none that matched).
    Tools without a version to state (a file pinned by sha256, a tool upstream does not pin) are not listed."""
    bin_dir = bin_dir or native_env_bin()
    found: dict[str, str | None] = {}
    if bin_dir is None:
        return found
    for tool in needed_tools(applications):
        if tool.distribution or tool.probe or tool.package:
            try:
                found[tool.name] = _stated_version(bin_dir, tool)
            except (OSError, ToolTimeoutError):
                found[tool.name] = None
    return found


def native_env_problems(applications: Sequence[str], *, deep: bool = False) -> list[str]:
    """Why ``funsuite-interproscan-native`` cannot run ``applications`` (``[]``: it can): the variable, each program of the tools they
    need, each at its pinned version, the pinned files by size (and by sha256 with ``deep``: ``funsuite setup`` / ``--check-only``) and the
    ``groovy`` launcher. Nothing is installed or run but the version probes."""
    bin_dir = native_env_bin()
    if bin_dir is None:
        return [
            f"The InterProScan native environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(NATIVE_ENV_VAR)}"
        ]
    problems: list[str] = []
    tools = needed_tools(applications)
    for tool in tools:
        missing = [name for name in tool.programs if not (bin_dir / name).is_file() or not os.access(bin_dir / name, os.X_OK)]
        if missing:
            problems.append(
                f"{tool.name} {tool.version}: {', '.join(missing)} not found in {bin_dir} (upstream's {tool.dockerfile}); {HELPER_ENV_HINT}."
            )
            continue
        if tool.version and (tool.probe or tool.distribution or tool.package):
            try:
                found = _stated_version(bin_dir, tool)
            except (OSError, ToolTimeoutError) as exc:
                problems.append(f"{tool.name}: the version probe of {bin_dir} failed: {exc}")
                continue
            if found != tool.version:
                problems.append(
                    f"{tool.name} in {bin_dir} is {found or 'of no readable version'}, not {tool.version} (upstream's {tool.dockerfile}); {HELPER_ENV_HINT}."
                )
    prefix = bin_dir.parent
    wanted = {tool.name for tool in tools}
    for pinned in PINNED_FILES:
        if pinned.tool not in wanted:
            continue
        path = prefix / pinned.path
        if not path.is_file():
            problems.append(f"{pinned.tool}: {path} not found; {HELPER_ENV_HINT}.")
        elif path.stat().st_size != pinned.size:
            problems.append(f"{pinned.tool}: {path} is {path.stat().st_size} bytes, not the pinned {pinned.size}; {HELPER_ENV_HINT}.")
        elif deep and _file_sha256(path) != pinned.sha256:
            problems.append(f"{pinned.tool}: {path} does not have the pinned sha256 {pinned.sha256}; {HELPER_ENV_HINT}.")
    if "Apache Groovy" in wanted and (bin_dir / "groovy").is_file():
        try:
            launcher = (bin_dir / "groovy").read_text(encoding="utf-8", errors="replace")
        except OSError:
            launcher = ""
        if LAUNCHER_MARKER not in launcher:
            problems.append(
                f"{bin_dir / 'groovy'} is not the FunSuite launcher: the module scripts of InterProScan 6 pass the container path {CONTAINER_LIB} "
                f"as their classpath, which only that launcher maps to the clone's lib/; {HELPER_ENV_HINT}."
            )
    return problems


def signalp_env_problems() -> list[str]:
    """Why ``funsuite-interproscan-signalp`` cannot run SignalP 6 (``[]``: it can): the variable, its ``python`` and the pinned versions of
    the packages the SignalP image installs, read from its metadata (nothing is imported)."""
    bin_dir = signalp_env_bin()
    if bin_dir is None:
        return [f"The SignalP 6 runtime is not configured: {SIGNALP_ENV_HINT}.{unset_variable_note(SIGNALP_ENV_VAR)}"]
    python = bin_dir / "python"
    if not python.is_file():
        return [f"{SIGNALP_ENV_VAR} names {bin_dir}, which has no python: {SIGNALP_ENV_HINT}."]
    problems = [
        f"{name} in {bin_dir.parent} is {found or 'not installed'}, not {version} (upstream's {SIGNALP_DOCKERFILE}); {SIGNALP_ENV_HINT}."
        for name, version in SIGNALP_PACKAGES.items()
        if (found := distribution_version(python, name)) != version
    ]
    return problems


def launcher_problem(install_dir: str | Path) -> str | None:
    """Why the run's ``FUNSUITE_INTERPROSCAN_LIB`` would not exist: the clone has no ``pipeline/lib``."""
    lib = Path(install_dir) / "pipeline" / "lib"
    return None if lib.is_dir() else f"{lib} is missing: the groovy launcher maps {CONTAINER_LIB} to it."


def native_problems(
    install_dir: str | Path, applications: Sequence[str], *, signalp: bool, deep: bool = False
) -> list[str]:
    """Everything that keeps a native run of ``applications`` from starting: the platform, the native environment, the pipeline's ``lib/``,
    DeepTMHMM2 (not installed natively: card T657), with ``signalp`` (SignalP-Euk is among the applications) the SignalP runtime and, when
    Phobius is among them, the host's Perl and Phobius's decoder (:func:`~funsuite_bgc_np.phobius.native_runtime_problems`, card T306)."""
    platform_problem = native_platform_problem()
    if platform_problem:
        return [platform_problem]
    problems: list[str] = []
    if "DeepTMHMM2" in applications:
        problems.append(f"DeepTMHMM2: {NOT_INSTALLED_NATIVELY['DeepTMHMM2']}.")
    problems += native_env_problems(applications, deep=deep)
    if (problem := launcher_problem(install_dir)) is not None:
        problems.append(problem)
    if signalp:
        problems += signalp_env_problems()
    if "Phobius" in applications:
        from .phobius import native_runtime_problems as phobius_runtime_problems

        problems += phobius_runtime_problems()
    return problems


# ==============================================================================
# The run
# ==============================================================================


def native_run_environment(
    install_dir: str | Path, base: Mapping[str, str] | None = None, *, scratch: str | Path | None = None
) -> dict[str, str]:
    """The environment of a native run: the native environment's ``bin/`` first on ``PATH`` (the Nextflow environment's Java stays on the
    path behind it), no ``PYTHON*`` or perl library variable of the calling shell, ``FUNSUITE_INTERPROSCAN_LIB`` for the ``groovy`` launcher
    and, with ``scratch``, Nextflow's home and temporary directory under ``<scratch>/.funsuite_native``: ``NXF_HOME``, ``NXF_TEMP`` and
    ``TMPDIR`` and the cache directories the member tools would put in ``HOME`` (``MPLCONFIGDIR`` for the SignalP runtime's Matplotlib,
    ``XDG_CACHE_HOME``) (created here; :func:`remove_native_scratch` removes them), so that nothing is written in the user's ``HOME`` or ``/tmp``."""
    bin_dir = native_env_bin()
    if bin_dir is None:
        raise RuntimeError(f"The InterProScan native environment is not configured: {HELPER_ENV_HINT}.{unset_variable_note(NATIVE_ENV_VAR)}")
    env = tool_subprocess_env(bin_dir, base)
    for key in ("PERL5LIB", "PERLLIB", "PERL_LOCAL_LIB_ROOT", "PERL_MB_OPT", "PERL_MM_OPT", "CLASSPATH", "GROOVY_HOME"):
        env.pop(key, None)
    env[LIB_VARIABLE] = str(Path(install_dir) / "pipeline" / "lib")
    if scratch is not None:
        root = Path(scratch) / NATIVE_SCRATCH_DIR
        for name in ("nxf_home", "tmp", "matplotlib", "cache"):
            (root / name).mkdir(parents=True, exist_ok=True)
        env["NXF_HOME"] = str(root / "nxf_home")
        env["NXF_TEMP"] = env["TMPDIR"] = str(root / "tmp")
        env["MPLCONFIGDIR"] = str(root / "matplotlib")
        env["XDG_CACHE_HOME"] = str(root / "cache")
    return env


def remove_native_scratch(scratch: str | Path) -> None:
    """Remove the run's :data:`NATIVE_SCRATCH_DIR` (nothing when there is none)."""
    shutil.rmtree(Path(scratch) / NATIVE_SCRATCH_DIR, ignore_errors=True)


def native_config_text(signalp_bin: str | Path | None) -> str:
    """The lines a native run adds to its Nextflow config (``run_config_text``): SignalP's processes put the SignalP runtime's ``bin/`` first
    on their ``PATH`` (``python -m signalp.predict`` is run as ``python``), through ``beforeScript``, so no other process sees that ``python``;
    empty without SignalP. The selector is :data:`SIGNALP_PROCESSES`: the pipeline includes the module's two processes under aliases
    (``RUN_SIGNALP_CPU_EUK``, ``RUN_SIGNALP_GPU_EUK``, ``..._PROK``: ``subworkflows/signalp/main.nf``), which ``withName`` matches by their alias."""
    if signalp_bin is None:
        return ""
    return (
        "process {\n"
        f"    withName: '{SIGNALP_PROCESSES}' {{ beforeScript = 'export PATH={Path(signalp_bin)}:$PATH' }}\n"
        "}\n"
    )


def _phobius_record() -> dict[str, Any]:
    """What a native Phobius run uses of the host: its interpreter and the decoder with the version it states (card T306)."""
    from .phobius import PHOBIUS_DECODER, PHOBIUS_DECODER_VERSION, PHOBIUS_PERL, phobius_program_dir

    return {"perl": PHOBIUS_PERL, "decoder": str(phobius_program_dir() / PHOBIUS_DECODER), "decoder_version": PHOBIUS_DECODER_VERSION}


def native_record(
    applications: Sequence[str], *, signalp: bool, bin_dir: Path | None = None
) -> dict[str, Any]:
    """The ``native`` section of the install record: the environments, the version each tool stated and what is not installed."""
    bin_dir = bin_dir or native_env_bin()
    signalp_bin = signalp_env_bin()
    phobius = {"phobius": _phobius_record()} if "Phobius" in applications else {}
    return {
        **phobius,
        "table_version": NATIVE_TABLE_VERSION,
        "environment": str(bin_dir.parent) if bin_dir else None,
        "environment_name": NATIVE_ENV_NAME,
        "signalp_environment": str(signalp_bin.parent) if signalp and signalp_bin else None,
        "tools": {
            tool.name: {"version": tool.version, "origin": tool.origin, "dockerfile": tool.dockerfile, "found": found}
            for tool in needed_tools(applications)
            for found in [tool_versions(applications, bin_dir).get(tool.name)]
        },
        "not_installed": dict(NOT_INSTALLED_NATIVELY),
        "notice": NATIVE_NOTICE,
    }
