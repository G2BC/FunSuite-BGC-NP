"""InterProScan 6.0.3.0 without containers, on Linux x86_64 (card T656).

InterProScan 6 is a Nextflow pipeline whose processes name a container image each (``container 'interpro/hmmer:3.3'`` ...) and
whose documentation lists a container runtime as a requirement (``pipeline/docs/index.md``). Without ``-profile <engine>``
Nextflow ignores those directives and runs each process's script on the host, which finds its tool by name on ``PATH``. A host
with no usable container engine (the user's EBC workstation: no root, no Docker access, no Podman or Apptainer; decision of
2026-11-02, "no containers. interpro is linux native. just install it") can therefore run the SAME pipeline clone once every
member tool is installed on ``PATH`` at the version of upstream's own Dockerfile. That is FunSuite's deployment, not upstream's
documented one, so every place that records the install or a run says ``execution: native``.

**What is installed** (:data:`NATIVE_TOOLS`, one row per tool with its version, origin and the Dockerfile it comes from; the
specs ``workflow/envs/interproscan_native.yaml``, ``interproscan_signalp.yaml`` and ``interproscan_deeptmhmm2.yaml`` and the post-deploy scripts are
kept equal to it by ``tests/test_interproscan_native.py``):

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
- ``funsuite-interproscan-deeptmhmm2`` (:data:`DEEPTMHMM2_ENV_VAR`, card T657): the software of the image ``interpro/deeptmhmm2:0.1.0-ffccb76`` (python
  3.12, torch 2.10.0 as conda-forge's CPU build, the DeepTMHMM2 package at commit ``ffccb760``, its ten checkpoints and ESM-2 650M, every file
  pinned by size and sha256 by the post-deploy script; :data:`DEEPTMHMM2_SOURCE`, :data:`DEEPTMHMM2_PACKAGES`) with a FunSuite ``dtm2`` launcher that maps
  the image's ``/opt/deeptmhmm2`` to the installed checkpoints. DeepTMHMM2 is free for academic use, not a licensed tool: it is installed by default.
  The DeepTMHMM2 processes get it through a ``beforeScript`` of the run's Nextflow config (:func:`native_config_text`), as SignalP does.
- Not installed (:data:`NOT_INSTALLED_NATIVELY`, empty since card T657): TMbed and InterPro-N are not offered
  (:data:`~funsuite_bgc_np.interproscan.NOT_OFFERED`) and ``esl-translate`` is for nucleotide input only.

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
from .tool_envs import distribution_version, env_bin_dir, tool_subprocess_env, unmet_requirements, unset_variable_note

#: The ``execution`` values of an install record and of a run record. A record without one is :data:`EXECUTION_CONTAINER`.
EXECUTION_CONTAINER = "container"
EXECUTION_NATIVE = "native"
EXECUTIONS: tuple[str, ...] = (EXECUTION_NATIVE, EXECUTION_CONTAINER)
#: The engine word of a native run (``build_interproscan_command(engine=...)``): no ``-profile`` is passed.
ENGINE_NATIVE = "native"
#: ``funsuite setup --interproscan-engine``: ``auto`` is native on Linux x86_64 and a container engine elsewhere.
ENGINE_AUTO = "auto"
#: Version of the table below, recorded in the install record (``native.table_version``): a change of any pin moves it (2: card T657 added DeepTMHMM2's runtime).
NATIVE_TABLE_VERSION = "2"

NATIVE_ENV_VAR = "FUNSUITE_INTERPROSCAN_NATIVE_ENV"
NATIVE_ENV_FILE = "workflow/envs/interproscan_native.yaml"
NATIVE_ENV_NAME = "funsuite-interproscan-native"
SIGNALP_ENV_VAR = "FUNSUITE_INTERPROSCAN_SIGNALP_ENV"
SIGNALP_ENV_FILE = "workflow/envs/interproscan_signalp.yaml"
SIGNALP_ENV_NAME = "funsuite-interproscan-signalp"
DEEPTMHMM2_ENV_VAR = "FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV"
DEEPTMHMM2_ENV_FILE = "workflow/envs/interproscan_deeptmhmm2.yaml"
DEEPTMHMM2_ENV_NAME = "funsuite-interproscan-deeptmhmm2"

#: The ``withName`` selector of SignalP's processes: ``RUN_SIGNALP_CPU`` and ``RUN_SIGNALP_GPU`` of ``modules/signalp`` as ``subworkflows/signalp`` includes them
#: (``RUN_SIGNALP_CPU_EUK`` is the one that runs: the trace of the container route names it; found by the first native run of card T656).
SIGNALP_PROCESSES = "RUN_SIGNALP_.*"

#: The ``withName`` selector of DeepTMHMM2's processes (``RUN_DEEPTMHMM2_CPU`` and ``RUN_DEEPTMHMM2_GPU`` of ``modules/deeptmhmm2``; FunSuite runs the CPU one).
DEEPTMHMM2_PROCESSES = "RUN_DEEPTMHMM2_.*"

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
    f"conda environments '{NATIVE_ENV_NAME}', '{DEEPTMHMM2_ENV_NAME}' (DeepTMHMM2, free for academic use) and, for your SignalP 6 copy, '{SIGNALP_ENV_NAME}', at the versions of "
    "upstream's own Dockerfiles. "
    "InterProScan 6's documentation lists a container runtime as a requirement, so this is FunSuite's deployment, not upstream's documented one."
)
#: What a native install does not hold, with why (recorded as ``native.not_installed``). Empty since card T657 gave DeepTMHMM2 its runtime; the key stays
#: in the record so that a reader of an install made before it (which listed DeepTMHMM2 here) and one made after it read the same field.
NOT_INSTALLED_NATIVELY: dict[str, str] = {}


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


# ------------------------------------------------------------------------------------------
# DeepTMHMM2's runtime (card T657)
# ------------------------------------------------------------------------------------------

DEEPTMHMM2_DOCKERFILE = "modules/deeptmhmm2/Dockerfile"
#: The image's Dockerfile clones the fork ``matthiasblum/DeepTMHMM2`` (branch ``add-threads-option``) and checks out this commit, which the authors'
#: repository holds too (its pull request #3 merged the branch): the files are the same bytes (compared 2026-11-04), so the pins use the authors' repository.
DEEPTMHMM2_REPOSITORY = "fteufel/DeepTMHMM2"
DEEPTMHMM2_COMMIT = "ffccb760dbfd25af978cf3ee0b4955b9f590d9b6"
DEEPTMHMM2_SOURCE_URL = f"https://raw.githubusercontent.com/{DEEPTMHMM2_REPOSITORY}/{DEEPTMHMM2_COMMIT}"
#: The Python minor of the environment (the image's ``python:3.12-slim``): the directory the package is installed under.
DEEPTMHMM2_PYTHON = "3.12"
#: The package the post-deploy script installs and the distribution name its metadata states.
DEEPTMHMM2_PACKAGE = "deeptmhmm2_predictor"
#: The Python distributions of the environment and their versions: the package's own exact requirements (``torch==2.10.0``, ``biopython==1.86``,
#: ``fair-esm==2.0.0``, ``tqdm==4.67.2``, ``pandas==3.0.0``, ``lightning==2.6.1``, ``matplotlib==3.10.8``, ``omegaconf==2.3.0``) and the versions pip resolved
#: in the image for the rest that matters (numpy, pytorch-lightning, torchmetrics), read from the image on 2026-11-04.
DEEPTMHMM2_PACKAGES: dict[str, str] = {
    "torch": "2.10.0",
    "numpy": "2.5.3",
    "pandas": "3.0.0",
    "biopython": "1.86",
    "lightning": "2.6.1",
    "pytorch-lightning": "2.6.6",
    "torchmetrics": "1.9.0",
    "matplotlib": "3.10.8",
    "omegaconf": "2.3.0",
    "tqdm": "4.67.2",
    "fair-esm": "2.0.0",
    DEEPTMHMM2_PACKAGE: "0.1.0",
}
#: A line of the launcher the post-deploy script writes, which the pre-flight looks for (an upstream ``dtm2`` console script is refused).
DEEPTMHMM2_LAUNCHER_MARKER = "FunSuite-BGC-NP launcher of DeepTMHMM2"
#: The path the image keeps the checkpoints in, which the module script passes as ``--model-dir``.
CONTAINER_MODEL_DIR = "/opt/deeptmhmm2"
#: Where the post-deploy script installs the checkpoints and the ESM-2 weights, under the environment's prefix (the image's ``/opt/deeptmhmm2`` and ``TORCH_HOME``).
DEEPTMHMM2_MODEL_DIR = "opt/deeptmhmm2"
DEEPTMHMM2_TORCH_HOME = "opt/torch"
DEEPTMHMM2_HUB_DIR = f"{DEEPTMHMM2_TORCH_HOME}/hub/checkpoints"


@dataclass(frozen=True)
class SourceFile:
    """One file of DeepTMHMM2 at :data:`DEEPTMHMM2_COMMIT`: its path in the repository, its size and its sha256."""

    path: str
    size: int
    sha256: str

    @property
    def url(self) -> str:
        return f"{DEEPTMHMM2_SOURCE_URL}/{self.path}"


#: The files the post-deploy script fetches one by one from raw.githubusercontent.com at the pinned commit (``src_file`` lines): the source tree pip builds
#: the package from (``pyproject.toml`` and the README its metadata reads included) and the ten checkpoints. Read 2026-11-04 and compared with the files of
#: the image: the sources with its site-packages, the checkpoints with ``/opt/deeptmhmm2`` by sha256. A file per URL, and not the commit's archive, so that
#: a pin never depends on how GitHub compresses an archive.
DEEPTMHMM2_SOURCE: tuple[SourceFile, ...] = (
    SourceFile("README.md", 6_312, "8de34c69c4962632ae23c46c8c0c9806d6713d5fb2cc6a633fdb7cea3fac64a8"),
    SourceFile("deeptmhmm2_predictor/__init__.py", 126, "f33b1c256ca6ce66485df1ab8dc0b5b218c527457eb307024d9ecdfb061e3cb7"),
    SourceFile("deeptmhmm2_predictor/api.py", 15_276, "657c14e39f8e7d7278addc384e27430304627556aea4d10aa02a074da66d531e"),
    SourceFile("deeptmhmm2_predictor/constants.py", 6_322, "eea14247e84f78f79abc34edeb01bd36687f3da032f2f457065a793fded7d732"),
    SourceFile("deeptmhmm2_predictor/main.py", 11_852, "63d076d081b2ef1bd178dec13f5d079fe363e2588a7bcbf909b636de8c9d8d2e"),
    SourceFile("deeptmhmm2_predictor/model/__init__.py", 0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    SourceFile("deeptmhmm2_predictor/model/container.py", 2_802, "f7d909f2b3406572e10ae7b7bdc345c43477cb4d925970f943c802b5b492847e"),
    SourceFile("deeptmhmm2_predictor/model/crf.py", 44_646, "406428b3637f44f1f0378e18e67954da57470bee94c0bf93aec76283faf66efa"),
    SourceFile("deeptmhmm2_predictor/model/crf_config_with_tp_split_io.py", 19_807, "8eb63a4a335fcc41c604b9786bec0e8536813f0a8265e4aee2f999d1b3425991"),
    SourceFile("deeptmhmm2_predictor/model/lightning_deeptmhmm.py", 1_632, "1a83dcc9e318661acb0195ff8c6c7d4b5b407fb1988fb9e81a892950f2f8601d"),
    SourceFile("deeptmhmm2_predictor/model/lightning_memtype.py", 773, "883204d493683dfc8aaf3efbef3635ee109457c07c1f0078c63443c10304ff09"),
    SourceFile("deeptmhmm2_predictor/model/torch_deeptmhmm.py", 6_611, "e5b95abcd35897abf46e1452ac72c33f8150b7160ccf9c304ec0f6ff7e9212c5"),
    SourceFile("deeptmhmm2_predictor/model/torch_memtype.py", 2_584, "fb33717963ed4f2db2a4f010a49575ca0e0c005a1bc6ff6426fc7827e28919d6"),
    SourceFile("deeptmhmm2_predictor/utils/__init__.py", 0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    SourceFile("deeptmhmm2_predictor/utils/esm_embed.py", 1_809, "05c2f9464d01370553e4ebf524d615f28b61831e72db663c68394c8525e602eb"),
    SourceFile("deeptmhmm2_predictor/utils/formats.py", 1_269, "9f13c2fc3d40f03213da0abf967c8749eada3299b111f47f223750c71da6e9be"),
    SourceFile("deeptmhmm2_predictor/utils/plotting.py", 7_224, "b6fde91155fac73f5ce796aa741e0c6b29bdf97e5e45f7f7e4249f6014dcf223"),
    SourceFile("deeptmhmm2_predictor/utils/postprocessing.py", 7_318, "a89d1910aa6a61e47305cf8f7533138c7d513a3e4b904872be2e941f871ecfba"),
    SourceFile("deeptmhmm2_predictor/weights.py", 2_794, "b4eb3a40d2ecc48ff8fb2b4b57712c08f213e4b9f89c29b9abf7bfcbf6c37ca2"),
    SourceFile("pyproject.toml", 896, "9cfa1a6b8f57bc22de6c7c4726fce2156d58f6cc766512be364ec097459fda2b"),
    SourceFile("checkpoints/memtype_0.ckpt", 1_378_729, "271d08374d0cc77328eba3df279a2a7cdbaac7ac03248cd9b105fdec261510aa"),
    SourceFile("checkpoints/memtype_1.ckpt", 1_378_729, "2e758a6e7964dd5293bb9053831486c57671370f05864ae1686c81aebe5a97eb"),
    SourceFile("checkpoints/memtype_2.ckpt", 1_378_729, "f8513b413bb3f7f34f741f4ba7a71100798573e20f90fae2659fdea1af55af51"),
    SourceFile("checkpoints/memtype_3.ckpt", 1_378_729, "01738ba5a15a48c66946448cbf6728374638b3cc3ce58222cf05296c0ec61231"),
    SourceFile("checkpoints/memtype_4.ckpt", 1_378_729, "705cf7ffcb1eba6ee37e9750398241dcd5452ceeee521b5ef9772493de2ed218"),
    SourceFile("checkpoints/topology_0.ckpt", 24_840_821, "26a328dd56a2860c1de0df10bd59d2937b77ec44ed6ba87ea32c43babf0c7d4d"),
    SourceFile("checkpoints/topology_1.ckpt", 24_840_821, "76ad835b43204b7261d760706810292d927cb4dc17fc2f5555eda75ed16352fb"),
    SourceFile("checkpoints/topology_2.ckpt", 24_840_821, "51045cb02b522ff1ff1c16778b6f7a1064136f1f7de3626c0fab015ee6560cd6"),
    SourceFile("checkpoints/topology_3.ckpt", 24_840_821, "f55679c10d8e88261d044fff5b3c7133eb9503405662e40708a03ae2ed0d51a5"),
    SourceFile("checkpoints/topology_4.ckpt", 24_840_821, "ba86bade6a5da73c66bbf031d6f6ac1d01ed5cdc542ef4c2be1f8919311ec3eb"),
)

#: ESM-2 650M, the language model DeepTMHMM2 embeds each protein with: the two files ``esm.pretrained.esm2_t33_650M_UR50D()`` loads through torch's hub
#: cache (compared by sha256 with the image's ``/opt/torch/hub/checkpoints`` and equal to the pins of ``contp.ESM2_FILES``, which a test keeps).
ESM2_FILES: tuple[Download, ...] = (
    Download(
        "https://dl.fbaipublicfiles.com/fair-esm/models/esm2_t33_650M_UR50D.pt",
        2_604_537_549,
        "ea9d0522b335a8778dea6535a65301f10208dece28cd5865482b0b1fc446168c",
    ),
    Download(
        "https://dl.fbaipublicfiles.com/fair-esm/regression/esm2_t33_650M_UR50D-contact-regression.pt",
        3_687,
        "8ffe6edbd4173dc8d45c2cd5cb27d43aad77ec26b4c768200c58ae1f96693575",
    ),
)
#: fair-esm 2.0.0, installed from PyPI's wheel (conda-forge's package needs torch-scatter).
FAIR_ESM_WHEEL = Download(
    "https://files.pythonhosted.org/packages/79/26/1cc82571f507b9dae3b36d4242764edc6e4ae9f3f81f44a6382c15fad565/fair_esm-2.0.0-py3-none-any.whl",
    93_125,
    "7dcb58828a401155d1457d071a03800bd1a50331ddf24ac79ad1dd0f2ea682a2",
)

HELPER_ENV_HINT = (
    f"'funsuite setup --tools interproscan' creates {NATIVE_ENV_FILE} (conda env '{NATIVE_ENV_NAME}') and stores {NATIVE_ENV_VAR} in the "
    f"funsuite environments; otherwise point {NATIVE_ENV_VAR} at that environment's prefix; nothing is installed at run time"
)
DEEPTMHMM2_ENV_HINT = (
    f"'funsuite setup --tools interproscan' creates {DEEPTMHMM2_ENV_FILE} (conda env '{DEEPTMHMM2_ENV_NAME}') for a native install and stores "
    f"{DEEPTMHMM2_ENV_VAR}; otherwise point {DEEPTMHMM2_ENV_VAR} at that environment's prefix; nothing is installed at run time. DeepTMHMM2 is free for "
    "academic use; a run can leave it out (`funsuite bgc-annotate --no-deeptmhmm2`)"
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


def deeptmhmm2_env_bin() -> Path | None:
    """``bin/`` of ``funsuite-interproscan-deeptmhmm2`` (``FUNSUITE_INTERPROSCAN_DEEPTMHMM2_ENV``), or ``None`` when the variable is unset."""
    return env_bin_dir(DEEPTMHMM2_ENV_VAR)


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


def deeptmhmm2_pinned_files() -> tuple[PinnedFile, ...]:
    """The files of ``funsuite-interproscan-deeptmhmm2`` pinned by size and sha256, as they sit under its prefix: the ten checkpoints, the installed
    package (the sources of :data:`DEEPTMHMM2_SOURCE` that pip copies, ``<prefix>/lib/python3.12/site-packages/deeptmhmm2_predictor/``) and the two ESM-2 650M
    files (checked by size in every pre-flight, by sha256 in ``funsuite setup`` and ``--check-only``)."""
    package_dir = f"lib/python{DEEPTMHMM2_PYTHON}/site-packages"
    pinned: list[PinnedFile] = []
    for source in DEEPTMHMM2_SOURCE:
        if source.path.startswith("checkpoints/"):
            path = f"{DEEPTMHMM2_MODEL_DIR}/{source.path.removeprefix('checkpoints/')}"
        elif source.path.startswith(f"{DEEPTMHMM2_PACKAGE}/"):
            path = f"{package_dir}/{source.path}"
        else:
            continue  # pyproject.toml and the README are the build's input, not installed files
        pinned.append(PinnedFile(path, source.size, source.sha256, "DeepTMHMM2"))
    for download in ESM2_FILES:
        pinned.append(PinnedFile(f"{DEEPTMHMM2_HUB_DIR}/{download.url.rsplit('/', 1)[1]}", download.size, download.sha256, "DeepTMHMM2"))
    return tuple(pinned)


def _dtm2_help_problem(bin_dir: Path) -> str | None:
    """Why ``dtm2 --help`` does not run in the environment (``None``: it does). The launcher starts the environment's interpreter in isolated mode, whose
    imports (torch, fair-esm, lightning, pandas, Biopython, Matplotlib and the package) happen before argparse answers: this is the cheapest run that
    shows the environment works end to end, short of loading the weights (their sha256 is the deep check)."""
    try:
        result = run_process(
            [str(bin_dir / "dtm2"), "--help"],
            limit=TimeLimit.probe(f"the dtm2 --help probe of {bin_dir}"),
            capture_output=True,
            text=True,
            env=tool_subprocess_env(bin_dir),
        )
    except (OSError, ToolTimeoutError) as exc:
        return f"`dtm2 --help` could not run in {bin_dir}: {exc}"
    if result.returncode != 0 or "DeepTMHMM 2 Prediction Tool" not in result.stdout:
        tail = " | ".join(line.strip() for line in (result.stderr or result.stdout).strip().splitlines()[-3:]) or "no output"
        return f"`dtm2 --help` failed in {bin_dir} (exit status {result.returncode}): {tail}"
    return None


def deeptmhmm2_env_problems(*, deep: bool = False) -> list[str]:
    """Why ``funsuite-interproscan-deeptmhmm2`` cannot run DeepTMHMM2 (``[]``: it can): the variable, its ``python``, the pinned versions of
    the packages the image holds (read from their metadata; the DeepTMHMM2 package's own exact requirements too), the pinned files by size (and by sha256
    with ``deep``: ``funsuite setup`` / ``--check-only``), the ``dtm2`` launcher and ``dtm2 --help``, which imports everything the run imports."""
    bin_dir = deeptmhmm2_env_bin()
    if bin_dir is None:
        return [f"The DeepTMHMM2 runtime is not configured: {DEEPTMHMM2_ENV_HINT}.{unset_variable_note(DEEPTMHMM2_ENV_VAR)}"]
    python = bin_dir / "python"
    if not python.is_file():
        return [f"{DEEPTMHMM2_ENV_VAR} names {bin_dir}, which has no python: {DEEPTMHMM2_ENV_HINT}."]
    prefix = bin_dir.parent
    problems = [
        f"{name} in {prefix} is {found or 'not installed'}, not {version} (upstream's {DEEPTMHMM2_DOCKERFILE}); {DEEPTMHMM2_ENV_HINT}."
        for name, version in DEEPTMHMM2_PACKAGES.items()
        if (found := distribution_version(python, name)) != version
    ]
    if not problems:
        unmet = unmet_requirements(python, DEEPTMHMM2_PACKAGE)
        if unmet:
            problems.append(f"{DEEPTMHMM2_PACKAGE} in {prefix} has unmet requirements ({'; '.join(unmet)}); {DEEPTMHMM2_ENV_HINT}.")
    for pinned in deeptmhmm2_pinned_files():
        path = prefix / pinned.path
        if not path.is_file():
            problems.append(f"{pinned.tool}: {path} not found; {DEEPTMHMM2_ENV_HINT}.")
        elif path.stat().st_size != pinned.size:
            problems.append(f"{pinned.tool}: {path} is {path.stat().st_size} bytes, not the pinned {pinned.size}; {DEEPTMHMM2_ENV_HINT}.")
        elif deep and _file_sha256(path) != pinned.sha256:
            problems.append(f"{pinned.tool}: {path} does not have the pinned sha256 {pinned.sha256}; {DEEPTMHMM2_ENV_HINT}.")
    launcher_file = bin_dir / "dtm2"
    try:
        launcher = launcher_file.read_text(encoding="utf-8", errors="replace") if launcher_file.is_file() else None
    except OSError:
        launcher = None
    if launcher is None or not os.access(launcher_file, os.X_OK):
        problems.append(f"{launcher_file} not found or not executable; {DEEPTMHMM2_ENV_HINT}.")
    elif DEEPTMHMM2_LAUNCHER_MARKER not in launcher:
        problems.append(
            f"{launcher_file} is not the FunSuite launcher: the module script of InterProScan 6 passes the container path {CONTAINER_MODEL_DIR} as "
            f"--model-dir, which only that launcher maps to the checkpoints installed in the environment; {DEEPTMHMM2_ENV_HINT}."
        )
    elif not problems and (probe := _dtm2_help_problem(bin_dir)) is not None:
        problems.append(f"{probe}; {DEEPTMHMM2_ENV_HINT}.")
    return problems


def launcher_problem(install_dir: str | Path) -> str | None:
    """Why the run's ``FUNSUITE_INTERPROSCAN_LIB`` would not exist: the clone has no ``pipeline/lib``."""
    lib = Path(install_dir) / "pipeline" / "lib"
    return None if lib.is_dir() else f"{lib} is missing: the groovy launcher maps {CONTAINER_LIB} to it."


def native_problems(
    install_dir: str | Path, applications: Sequence[str], *, signalp: bool, deep: bool = False
) -> list[str]:
    """Everything that keeps a native run of ``applications`` from starting: the platform, the native environment, the pipeline's ``lib/``,
    with ``signalp`` (SignalP-Euk is among the applications) the SignalP runtime, with DeepTMHMM2 among them its runtime (card T657,
    :func:`deeptmhmm2_env_problems`) and, when Phobius is among them, the host's Perl and Phobius's decoder (:func:`~funsuite_bgc_np.phobius.native_runtime_problems`, card T306)."""
    platform_problem = native_platform_problem()
    if platform_problem:
        return [platform_problem]
    problems: list[str] = []
    problems += native_env_problems(applications, deep=deep)
    if (problem := launcher_problem(install_dir)) is not None:
        problems.append(problem)
    if signalp:
        problems += signalp_env_problems()
    if "DeepTMHMM2" in applications:
        problems += deeptmhmm2_env_problems(deep=deep)
    if "Phobius" in applications:
        from .phobius import native_runtime_problems as phobius_runtime_problems

        problems += phobius_runtime_problems()
    return problems


# ==============================================================================
# The memory of the host (card T657)
# ==============================================================================

#: A cgroup limit at or above this is "no limit" (cgroup v1 writes 9223372036854771712 for none; v2 writes ``max``).
_NO_CGROUP_LIMIT = 1 << 60


def _cgroup_limits(proc_root: Path, cgroup_root: Path) -> list[tuple[int, str]]:
    """The memory limits of the cgroups this process is in and of their ancestors, each with where it was read: cgroup v2's ``memory.max`` and
    cgroup v1's ``memory.limit_in_bytes`` (the ``memory`` controller), read along the paths ``<proc_root>/self/cgroup`` names under ``cgroup_root``."""
    try:
        lines = (proc_root / "self" / "cgroup").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    limits: list[tuple[int, str]] = []
    for line in lines:
        hierarchy, _, rest = line.partition(":")
        controllers, _, path = rest.partition(":")
        if hierarchy == "0" and not controllers:
            base, name = cgroup_root, "memory.max"  # cgroup v2
        elif "memory" in controllers.split(","):
            base, name = cgroup_root / "memory", "memory.limit_in_bytes"  # cgroup v1
        else:
            continue
        parts = [part for part in path.split("/") if part]
        for depth in range(len(parts) + 1):
            directory = base
            for part in parts[:depth]:
                directory = directory / part
            limit_file = directory / name
            try:
                text = limit_file.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if text.isdigit() and int(text) < _NO_CGROUP_LIMIT:
                limits.append((int(text), f"cgroup limit {limit_file}"))
    return limits


def host_memory(proc_root: str | Path = "/proc", cgroup_root: str | Path = "/sys/fs/cgroup") -> tuple[int, str] | None:
    """The memory this process can use on the host, in bytes, with where the number comes from, or ``None`` (not Linux, or unreadable): the smaller of
    ``MemTotal`` of ``/proc/meminfo`` and the lowest cgroup limit above the process (a systemd slice or a container's ``--memory``), which is also what
    the JVM that runs Nextflow reports as the machine's memory. It is a limit, not what is free at this moment: a shared host's other users are not
    predictable, and the run-time pre-flight must give the same answer when it is repeated (card T657: the native counterpart of ``docker info``'s
    ``MemTotal``, which T482 compares with DeepTMHMM2's measured peak)."""
    proc_root, cgroup_root = Path(proc_root), Path(cgroup_root)
    try:
        meminfo = (proc_root / "meminfo").read_text(encoding="utf-8")
    except OSError:
        return None
    found = re.search(r"^MemTotal:\s+(\d+)\s*kB", meminfo, re.MULTILINE)
    if found is None:
        return None
    candidates = [(int(found.group(1)) * 1024, "MemTotal of /proc/meminfo"), *_cgroup_limits(proc_root, cgroup_root)]
    return min(candidates, key=lambda candidate: candidate[0])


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


def native_config_text(signalp_bin: str | Path | None, deeptmhmm2_bin: str | Path | None = None) -> str:
    """The lines a native run adds to its Nextflow config (``run_config_text``): SignalP's processes put the SignalP runtime's ``bin/`` first
    on their ``PATH`` (``python -m signalp.predict`` is run as ``python``) and DeepTMHMM2's put the DeepTMHMM2 runtime's first (they start ``dtm2``,
    the FunSuite launcher), through ``beforeScript``, so no other process sees either; empty without either. The selectors are
    :data:`SIGNALP_PROCESSES` (the pipeline includes the module's two processes under aliases, ``RUN_SIGNALP_CPU_EUK``, ``RUN_SIGNALP_GPU_EUK``,
    ``..._PROK``: ``subworkflows/signalp/main.nf``, which ``withName`` matches by their alias) and :data:`DEEPTMHMM2_PROCESSES`."""
    selectors = [(SIGNALP_PROCESSES, signalp_bin), (DEEPTMHMM2_PROCESSES, deeptmhmm2_bin)]
    lines = [
        f"    withName: '{name}' {{ beforeScript = 'export PATH={Path(bin_dir)}:$PATH' }}" for name, bin_dir in selectors if bin_dir is not None
    ]
    return "process {\n" + "\n".join(lines) + "\n}\n" if lines else ""


def _phobius_record() -> dict[str, Any]:
    """What a native Phobius run uses of the host: its interpreter and the decoder with the version it states (card T306)."""
    from .phobius import PHOBIUS_DECODER, PHOBIUS_DECODER_VERSION, PHOBIUS_PERL, phobius_program_dir

    return {"perl": PHOBIUS_PERL, "decoder": str(phobius_program_dir() / PHOBIUS_DECODER), "decoder_version": PHOBIUS_DECODER_VERSION}


def _deeptmhmm2_record() -> dict[str, Any]:
    """What a native DeepTMHMM2 run uses (card T657): its environment, the package and its commit, and the version each package of the image's list states."""
    bin_dir = deeptmhmm2_env_bin()
    python = bin_dir / "python" if bin_dir else None
    return {
        "environment": str(bin_dir.parent) if bin_dir else None,
        "environment_name": DEEPTMHMM2_ENV_NAME,
        "dockerfile": DEEPTMHMM2_DOCKERFILE,
        "repository": DEEPTMHMM2_REPOSITORY,
        "commit": DEEPTMHMM2_COMMIT,
        "packages": {name: {"version": version, "found": distribution_version(python, name) if python else None} for name, version in DEEPTMHMM2_PACKAGES.items()},
    }


def native_record(
    applications: Sequence[str], *, signalp: bool, bin_dir: Path | None = None
) -> dict[str, Any]:
    """The ``native`` section of the install record: the environments, the version each tool stated and what is not installed."""
    bin_dir = bin_dir or native_env_bin()
    signalp_bin = signalp_env_bin()
    phobius = {"phobius": _phobius_record()} if "Phobius" in applications else {}
    deeptmhmm2 = {"deeptmhmm2": _deeptmhmm2_record()} if "DeepTMHMM2" in applications else {}
    return {
        **phobius,
        **deeptmhmm2,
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
