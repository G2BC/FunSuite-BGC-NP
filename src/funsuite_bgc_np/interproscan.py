"""InterProScan 6: the extended member set, installed and checksummed at setup (T255).

InterProScan 6 (Blum M, Hobbs E, Florentino L, Bateman A. *InterProScan 6: a modern large-scale
protein function annotation pipeline.* Bioinform Adv 2026;6(1):vbag141, DOI 10.1093/bioadv/vbag141;
https://github.com/ebi-pf-team/interproscan6, Apache-2.0) is a Nextflow pipeline that runs every member
tool in a linux/amd64 container. FunSuite pins release **6.0.3.0** (2026-10-15, board decision 39) on
the InterPro **110.0** data and installs, in :func:`bootstrap_interproscan` (``funsuite setup --tools
interproscan``), everything a run would otherwise fetch at run time, because the pipeline downloads
missing data and Nextflow pulls missing images on first use and neither has an offline or
download-only mode:

- ``pipeline/``: ``git clone --depth 1 --branch 6.0.3.0`` of ebi-pf-team/interproscan6, refused unless
  at :data:`INTERPROSCAN_COMMIT`; runs use it as a local script, so Nextflow never contacts GitHub. Its
  ``bin/treegrafter.py`` is then replaced by upstream's fix of it (commit 3c7942b, not in a release:
  :data:`TREEGRAFTER_FIX_COMMIT`, sha256-pinned; card T343, board decision 42), the one file of the release
  FunSuite changes;
- ``data/``: the InterPro 110.0 archive (its ``databases.json`` names each member's data release, and
  its ``goterms*.json`` / ``pathways*.json`` are what ``--goterms`` / ``--pathways`` read) and one
  archive per member database, md5-checked against :data:`INTERPROSCAN_DATA_ARCHIVES` and the
  published ``.md5``, sha256 recorded, unpacked as the pipeline's ``DOWNLOAD`` does (``tar -C data
  -zxf``) through a staging directory, so a directory that exists is complete;
- the member-tool images (:func:`interproscan_images`), pulled with the host's container engine and
  refused unless at the digest :data:`INTERPROSCAN_IMAGE_DIGESTS` pins;
- ``licensed.conf`` (:data:`LICENSED_CONFIG`), the Nextflow file InterProScan reads with ``-c`` for a
  licensed member (``docs/licensed_applications.md`` at 6.0.3.0), written only for a member whose
  copy the user installed (SignalP 6 fast, :mod:`funsuite_bgc_np.signalp6`, T293; Phobius 1.01, :mod:`funsuite_bgc_np.phobius`, T306);
- ``funsuite_install.json``: the applications, every archive (md5, sha256, size, unpacked size, setup
  time), every image (digest, size, pull time), the licensed members, the container engine and the
  TreeGrafter script put in place (``treegrafter_script``: its commit, URL, sha256 and the release's it replaced).

**The member set (decisions 32, 39, 40 and 41).** The default set is every free member the release offers
but TMbed (:data:`DEFAULT_APPLICATIONS`): the 18 database and sequence-feature members InterProScan runs by
default, plus its free deep-learning member DeepTMHMM2 (``interpro/deeptmhmm2:0.1.0-ffccb76``, free for
academic use, decision 40), which InterProScan runs only when ``--applications`` names it. GO terms and
pathways come from the InterPro archive (``--goterms --pathways``). The licensed members
(:data:`LICENSED_MEMBERS`) run only when the user chose them at ``funsuite setup`` and gave their own copy: SignalP 6 (eukaryotic,
``fast``) through T293's copy and Phobius 1.01 through T306's (board decisions 77 and 78, card T668: setup asks which to use; a member
the user chose is required, one the user did not choose is not requested). Not used (:data:`NOT_OFFERED`): SignalP-Prok (the
prokaryotic model; FunSuite annotates fungi), DeepTMHMM 1.0 (decision 40), TMbed (decision 41, card
T329: measured against DeepTMHMM2 on Af293 chromosome 6, its output is a near subset of DeepTMHMM2's at
1.4 to 1.5 times the run time, so DeepTMHMM2 is kept; ``docs/bgc_annotate.md`` §14.8) and InterPro-N
(listed by the pipeline as licensed software, absent from its analyses table, image not published).

**What a run checks** (:func:`check_interproscan`, nothing downloaded): the pipeline release and, when
PANTHER runs, upstream's fixed TreeGrafter script in it (card T343); for each
application asked for, that ``funsuite setup`` installed it, its data directory as ``FIND_DATABASES``
looks for it (``<dir>/<version>/<subdir>``) and its images present at the pinned digest in the
recorded engine; that ``licensed.conf`` matches the licensed copies installed and that every licensed member the user chose has its copy
(:func:`licensed_member_problems`); and Nextflow >=
25.10.4, which comes from ``workflow/envs/smips.yaml`` (conda env ``funsuite-smips``, reached through
``FUNSUITE_SMIPS_ENV``). :func:`build_interproscan_command` writes the command line of a run.

**The runs (T256; decision 41, T316).** :func:`run_interproscan_on_proteins` runs the installed set once over a list
of proteins, with GO terms and pathways, JSON and TSV, and records the members that ran and the ones left out. In the
pipeline it runs inside BGC Annotate, on the proteins of the consolidated BGCs (``bgc_annotate.interproscan_ingest``,
through the runner's cache and chunks; decision 41: there is no genome-wide run in the pipeline any more), and SMIPS
reads that run (``cassis.run_smips_on_interproscan_run``). :func:`run_interproscan` (``funsuite interproscan``) is the
standalone command over the whole proteome of a genome (``results/<sample>/interproscan/``), which ``funsuite smips
--interproscan-run`` can read. BGC Annotate's readers stream a run's JSON with :class:`RunJsonStream`. Nextflow stays
in ``funsuite-smips``: the env already holds Nextflow 26.04.3 and the Java 17 it needs, ``smips`` requires the
``interproscan`` setup step, so both are always installed together, and a separate env would make every host create
one more environment for the same two packages. Measured in ``docs/bgc_mining.md`` section 2.1.2 (the genome-wide run
of Af293 chromosome 6) and ``docs/bgc_annotate.md`` section 12 (the run of its BGC proteins).

**PANTHER subfamilies (cards T326, T343).** The release's TreeGrafter step assigns none: its ``bin/treegrafter.py``
pads each query to the summed length of every sequence of the family's reference alignment, so EPA-ng refuses every
query and the task still ends with exit status 0 (:data:`TREEGRAFTER_DEFECT`, card T326). Upstream's fix (commit 3c7942b,
pull request #360) is in no release, so ``funsuite setup`` puts that one file in place of the release's (card T343, board
decision 42: :func:`_install_treegrafter_fix`, downloaded once and refused unless at :data:`TREEGRAFTER_FIX_SHA256`), and
the pre-flight of any run with PANTHER refuses every other script (:func:`treegrafter_script_problem`). Every run
records the script it used (``tool_version.treegrafter_script_sha256`` / ``treegrafter_script_commit``) and what
TreeGrafter gave its PANTHER matches (``results.panther``, :class:`PantherSubfamilies`), and says so when it gave none.
``docs/bgc_mining.md`` section 2.1.2 has the diagnosis and the measurement.

**Without containers (card T656, the user's decision of 2026-11-02: "no containers. interpro is linux native. just install it").** On Linux
x86_64 ``funsuite setup`` installs the member tools natively by default (``--interproscan-engine``, :mod:`funsuite_bgc_np.interproscan_native`):
the SAME pipeline clone runs with no ``-profile <engine>``, so Nextflow runs each process's script on the host, which finds its tool by name
on ``PATH``; the tools are the versions of upstream's own Dockerfiles, installed in the conda environments ``funsuite-interproscan-native``
(``funsuite-interproscan-signalp`` for the user's SignalP 6 copy and, since card T657, ``funsuite-interproscan-deeptmhmm2``: the software of
the DeepTMHMM2 image, free for academic use, so installed by default, with a ``dtm2`` launcher). The install record says ``execution: native`` (a
record without the key is ``container``); its pre-flight checks the host's memory against DeepTMHMM2's measured peak where the container route checks
the engine's (:func:`native_memory_problem`). InterProScan 6's documentation lists a container runtime as a requirement, so this is FunSuite's deployment, not upstream's documented one;
macOS keeps the container route and refuses the native one.

**Verified on the macOS/arm64 development host** with Docker Desktop (amd64 emulation), 2026-10-20:
the installer, the pre-flight and a run of every installed member on proteins of NC_007199.1 with
the containers' network switched off (card T255's Outcome has the sizes and times). The Apptainer,
Singularity and Podman routes are **unverified** (none is installed there).
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .base import resolve_tool_output_dir
from .results_layout import sample_root_of
from .defaults import TOOL_DEFAULTS, resolve_cpus
from .interproscan_native import (
    ENGINE_AUTO,
    ENGINE_NATIVE,
    EXECUTION_CONTAINER,
    EXECUTION_NATIVE,
    NATIVE_NOTICE,
    deeptmhmm2_env_bin,
    host_memory,
    install_execution,
    native_config_text,
    native_platform_problem,
    native_problems,
    native_record,
    native_run_environment,
    remove_native_scratch,
    run_engine,
    signalp_env_bin,
)
from .reporting import PipelineReporter, TimeLimit, run_installation, run_process
from .tool_assets import asset_root_hint, default_asset_root, tool_asset_root
from .tool_envs import env_bin_dir, env_prefix, tool_subprocess_env, unset_variable_note

# ==============================================================================
# The pinned release
# ==============================================================================

#: The release pinned (``manifest.version`` of its ``nextflow.config``) and its tag's commit.
INTERPROSCAN_VERSION = "6.0.3.0"
INTERPROSCAN_COMMIT = "f3dd58b038afaccf6bbe7969f2c22ac10be592b4"
INTERPROSCAN_REPO_URL = "https://github.com/ebi-pf-team/interproscan6.git"
INTERPROSCAN_CITATION = (
    "Blum M, Hobbs E, Florentino L, Bateman A. InterProScan 6: a modern large-scale protein "
    "function annotation pipeline. Bioinform Adv. 2026;6(1):vbag141. doi:10.1093/bioadv/vbag141"
)

#: InterPro data release passed as ``--interpro``. The upstream docs: "A pinned version such as
#: ``108.0`` is better for reproducibility"; 110.0 is the last entry of ``6.0/versions.json``
#: (read 2026-10-19), which 6.0.3.0 reads too (it uses the release's major.minor).
INTERPRO_DATA_VERSION = "110.0"

#: Where the pipeline's DOWNLOAD process fetches data (``FTP_URL`` of
#: ``lib/uk/ac/ebi/interpro/InterProScan.groovy`` plus the release's major.minor):
#: ``<url>/<archive>/<archive>-<version>.tar.gz`` and its ``.md5`` (``modules/download/main.nf``).
INTERPROSCAN_DATA_URL = "https://ftp.ebi.ac.uk/pub/software/unix/iprscan/6/6.0"

#: md5 and ``Content-Length`` (read 2026-10-19) of every archive the default set needs under InterPro
#: 110.0, keyed by (archive, version) as DOWNLOAD names them. Pinned so that a replaced archive is
#: refused even when its published ``.md5`` changed with it.
INTERPROSCAN_DATA_ARCHIVES: dict[tuple[str, str], tuple[str, int]] = {
    ("interpro", INTERPRO_DATA_VERSION): ("2e68b544b93c88fac63d9a0fc0ddb401", 11_276_884),
    ("antifam", "8.0"): ("c777bad377fe767b74de4de4fe4416b9", 2_649_928),
    ("cath", "4.3.0"): ("15f818aa88ee7f7701073e1f0b7aa5d2", 2_730_864_383),
    ("cdd", "3.21"): ("eca31b76f7c4e84587ab80324ebcca38", 503_910_855),
    ("hamap", "2026_01"): ("5064bac991a5645ade41cc8914155a97", 18_408_857),
    ("ncbifam", "20.0"): ("9bf387e1765319519d65c29b3a0cdefc", 432_152_420),
    ("panther", "19.0"): ("f82b9d3c4f427d55499e85a6b123ee7c", 1_095_038_688),
    ("pfam", "38.2"): ("fac570f0b7ec961e0f1fb9e7b7175ab1", 410_171_863),
    ("pirsf", "3.10"): ("b09e8cbbdb0ce01e14eee83674447d6b", 99_806_602),
    ("pirsr", "2025_05"): ("bfd14884ae239c8ccc499badf2e60dec", 66_502_980),
    ("prints", "42.0"): ("c516a030d4d3d982f8c31b3d2bf22b27", 7_744_516),
    ("prosite", "2026_01"): ("5cde09bd09072f9456f2debea5de8015", 7_833_644),
    ("sfld", "4"): ("74d0c2fe6ccaa4f3a8a254c6421a9036", 8_797_747),
    ("smart", "9.0"): ("d6398fe91c79d713e0025b9bc8a96378", 31_852_573),
    ("superfamily", "1.75"): ("fb7fd0761f9943872dc7271c23707519", 992_928_467),
}

#: The images the pipeline's processes run in (``container`` lines of ``modules/*/main.nf`` at
#: 6.0.3.0) and the digest of each on Docker Hub (read 2026-10-19; each is published for linux/amd64
#: only, as a single manifest, so the digest is also what ``docker image inspect`` reports). A pull
#: whose digest differs is refused: the tag moved upstream. ``interpro/download:1.0`` (DOWNLOAD,
#: only when data is missing, which the pre-flight rules out), ``interpro/esl-translate:0.46``
#: (``--nucleic`` only) and ``interpro/tmbed:1.0.2`` (TMbed, not run since card T329: :data:`NOT_OFFERED`;
#: an image a host pulled before stays where it is, nothing deletes it) are not installed.
INTERPROSCAN_IMAGE_DIGESTS: dict[str, str] = {
    "interpro/groovy:4.0.27-1": "sha256:b10b3167199dffae6f22728557268af82ccd51624711332983a1e8d41d653c4c",
    "interpro/hmmer:3.3": "sha256:666b5537cabbbecd59d970553411e7a4960239b8f7f8c10c07310ddfffee1ea0",
    "interpro/cath:0.16.10": "sha256:30a6a9152b056d9a095065fe61b7cadb12eca40847db2beb7fb18c03214924ea",
    "interpro/cdd:1.0": "sha256:f1f2ee3a5485c02bdcf33b6a9b1ea3388fbd9b9596d9f2e8143e13486ce7e2d9",
    "interpro/ncoils:2.2.1": "sha256:d7b70cd1e1ad381c99d37faa27a704cd57c4c56a8f86c64b0e1f25de6b57ccd5",
    "interpro/pftools:3.2.12": "sha256:8b71d6c932e0e4ef99a5e4f608231452fb363dbd4d580dee825864cba04a9588",
    "interpro/idrpred:1.0.3": "sha256:8616cecd6e1cabd652ca70928aa78cb10e6954e601856c1e092ca38a0e15f00e",
    "interpro/panther:1.0": "sha256:a486b8bcbbc26979d379b1909b793d83aeb7c044c722674546009ad7ef673127",
    "interpro/fingerprintscan:3.597.ebiftp": "sha256:b33442561fcdd3d4b0f3118a2ad7bc7f999f9fef9bc9d95a268f2cdef7b0fe35",
    "interpro/sfld:ebiftp": "sha256:b21429397d3ed8d24645ad05fd946cd576ca9a616234b466e51e4aa59fd59d0c",
    "interpro/smart:1.0": "sha256:766a97a03c556bc7cb42417ef033fb94d4768e6982169f98028b37c9b5f8c4a0",
    "interpro/deeptmhmm2:0.1.0-ffccb76": "sha256:597eb21b598514a5c277c313e3df340581264f2a15b6fcf7a37c11d4096b1c70",
    "interpro/signalp:6.0i": "sha256:63398e8184ca2642d4c8114f8ba4c1b6db08a22b1b3725b29112c937d73c2d5f",
    "interpro/phobius:1.01": "sha256:968adcf1ed3848cf9193e323150fcc9b059f4bd68cffcbf5ece35a38c51914ee",
}
#: The image every run needs: ``ADD_XREFS`` and ``REPRESENTATIVE_LOCATIONS`` (``modules/add_xrefs``,
#: ``modules/representative_locations``).
INTERPROSCAN_COMMON_IMAGES: tuple[str, ...] = ("interpro/groovy:4.0.27-1",)
INTERPROSCAN_IMAGE_PLATFORM = "linux/amd64"

#: Container engines the pipeline has a profile for, in the order ``funsuite setup`` picks the first
#: usable one. InterProScan 6 can also run "bare metal" with every member tool on PATH, which upstream
#: does not document (it lists a container runtime as a requirement): since card T656 FunSuite supports it on
#: Linux x86_64 as the ``native`` execution (:mod:`funsuite_bgc_np.interproscan_native`), not as an engine.
INTERPROSCAN_CONTAINER_ENGINES: tuple[str, ...] = ("docker", "podman", "apptainer", "singularity")

#: ``nextflowVersion = "!>=25.10.4"`` in the pipeline's ``nextflow.config``. Nextflow itself "requires
#: Bash 3.2 (or later) and Java 17 (or later, up to 26)", which its launcher checks.
NEXTFLOW_MIN_VERSION: tuple[int, int, int] = (25, 10, 4)
#: Nextflow and its Java come from the SMIPS environment (``cassis.SMIPS_ENV_*``, the same values: a
#: test keeps them equal), reached through its variable from any funsuite environment.
NEXTFLOW_ENV_FILE = "workflow/envs/smips.yaml"
NEXTFLOW_ENV_NAME = "funsuite-smips"
NEXTFLOW_ENV_VAR = "FUNSUITE_SMIPS_ENV"

#: Inside an install (:func:`interproscan_dir`): the pipeline clone, the ``--datadir``, the
#: Apptainer/Singularity images (``NXF_<ENGINE>_LIBRARYDIR``), the Nextflow file of the licensed
#: members and the record ``funsuite setup`` writes of what it installed.
INTERPROSCAN_PIPELINE_DIR = "pipeline"
INTERPROSCAN_DATA_DIR = "data"
INTERPROSCAN_IMAGES_DIR = "containers"
LICENSED_CONFIG = "licensed.conf"
INTERPROSCAN_INSTALL_RECORD = "funsuite_install.json"
INSTALL_RECORD_FORMAT = 2


# ==============================================================================
# The members
# ==============================================================================


@dataclass(frozen=True)
class Member:
    """One InterProScan 6.0.3.0 application (``conf/applications.config``, ``docs/analyses.md``)."""

    #: The name of the analyses table (``docs/analyses.md``), the spelling FunSuite passes.
    name: str
    #: Its ``appsConfig`` key; also its ``databases.json`` key after upstream normalisation.
    key: str
    #: Its ``appsConfig`` ``dir`` (``cath/funfam``: archive ``cath``, subdirectory ``funfam``), or
    #: ``None`` for a member without data files (``has_data = false``).
    data: str | None
    #: The images its processes run in.
    images: tuple[str, ...]
    #: A deep-learning member (``enabled`` in ``appsConfig``): run only when ``--applications`` names it.
    ml: bool = False
    #: The ``appsConfig`` aliases upstream accepts (``cathgene3d`` also answers to ``gene3d``).
    aliases: tuple[str, ...] = ()
    #: A licensed member: the FunSuite tool that installs the user's own copy (:mod:`funsuite_bgc_np.licensed_tools`).
    licensed_tool: str | None = None
    licensed: bool = False

    @property
    def archive(self) -> str | None:
        """The data archive (the first part of :attr:`data`), or ``None``."""
        return self.data.split("/", 1)[0] if self.data else None

    @property
    def subdir(self) -> str:
        """The part of :attr:`data` below ``<archive>/<version>/`` (``FIND_DATABASES``)."""
        parts = (self.data or "").split("/", 1)
        return parts[1] if len(parts) > 1 else ""


_HMMER = "interpro/hmmer:3.3"
_PFTOOLS = "interpro/pftools:3.2.12"
_CATH = "interpro/cath:0.16.10"

#: Every free member of the release FunSuite runs, in the order of its analyses table: the default set. TMbed, the
#: release's other free deep-learning member, is not one (:data:`NOT_OFFERED`, decision 41, card T329).
MEMBERS: tuple[Member, ...] = (
    Member("AntiFam", "antifam", "antifam", (_HMMER,)),
    Member("CATH-Gene3D", "cathgene3d", "cath/gene3d", (_CATH,), aliases=("gene3d",)),
    Member("CATH-FunFam", "cathfunfam", "cath/funfam", (_CATH,), aliases=("funfam",)),
    Member("CDD", "cdd", "cdd", ("interpro/cdd:1.0",)),
    Member("COILS", "coils", None, ("interpro/ncoils:2.2.1",)),
    Member("DeepTMHMM2", "deeptmhmm2", None, ("interpro/deeptmhmm2:0.1.0-ffccb76",), ml=True),
    Member("HAMAP", "hamap", "hamap", (_PFTOOLS,)),
    Member("MobiDB-lite", "mobidblite", None, ("interpro/idrpred:1.0.3",)),
    Member("NCBIFAM", "ncbifam", "ncbifam", (_HMMER,)),
    Member("PANTHER", "panther", "panther", ("interpro/panther:1.0",)),
    Member("Pfam", "pfam", "pfam", (_HMMER,)),
    Member("PIRSF", "pirsf", "pirsf", (_HMMER,)),
    Member("PIRSR", "pirsr", "pirsr", (_HMMER,)),
    Member("PRINTS", "prints", "prints", ("interpro/fingerprintscan:3.597.ebiftp",)),
    Member("PROSITE-patterns", "prositepatterns", "prosite", (_PFTOOLS,)),
    Member("PROSITE-profiles", "prositeprofiles", "prosite", (_PFTOOLS,)),
    Member("SFLD", "sfld", "sfld", ("interpro/sfld:ebiftp",)),
    Member("SMART", "smart", "smart", ("interpro/smart:1.0",)),
    Member("SUPERFAMILY", "superfamily", "superfamily", (_HMMER,)),
)

#: The licensed members (``LICENSED_SOFTWARE`` of ``InterProScan.groovy``) FunSuite wires: they run
#: only when the user's own copy is installed (decisions 39 and 40), never downloaded or committed.
LICENSED_MEMBERS: tuple[Member, ...] = (
    Member(
        "SignalP-Euk",
        "signalp_euk",
        None,
        ("interpro/signalp:6.0i",),
        ml=True,
        licensed_tool="signalp6",
        licensed=True,
    ),
    Member("Phobius", "phobius", None, ("interpro/phobius:1.01",), licensed_tool="phobius", licensed=True),
)

#: Applications of the release FunSuite does not run, and why (recorded, never selected).
NOT_OFFERED: dict[str, str] = {
    "SignalP-Prok": (
        "SignalP 6's prokaryotic model; FunSuite annotates fungal genomes, which SignalP-Euk covers "
        "(upstream: run only the model that matches the dataset)"
    ),
    "DeepTMHMM": "DeepTMHMM 1.0, obtained by email from BioLib; DeepTMHMM2 replaces it",
    "TMbed": (
        "TMbed 1.0.2 predicts the same kinds of segments as DeepTMHMM2 (helices and beta strands with their orientation, "
        "signal peptides) and, measured on Af293 chromosome 6, adds nothing material to "
        "DeepTMHMM2's predictions (2 of 1,245 proteins with a transmembrane segment DeepTMHMM2 does not call, neither "
        "supported by DeepLoc 2.1) for 1.4 to 1.5 times its run time, so DeepTMHMM2 is kept and TMbed is not run"
    ),
    "InterPro-N": (
        "listed by the pipeline as licensed software (``LICENSED_SOFTWARE``) with an empty ``dir``, "
        "absent from the 6.0.3.0 analyses table, and its image interpro/interpro-n:1.0 is not "
        "published on Docker Hub"
    ),
}

#: The default set: every free member of the release (decision 39).
DEFAULT_APPLICATIONS: tuple[str, ...] = tuple(member.name for member in MEMBERS)

#: DeepTMHMM2's member name, the one BGC Annotate can leave out of its run (T655).
DEEPTMHMM2 = "DeepTMHMM2"
#: Why the run does not hold it, as its record says it (``members.not_run``) and ``localization``'s tool run quotes it (T655): measured in the
#: six-Starship pilot of 2026-11-01, DeepTMHMM2 (``RUN_DEEPTMHMM2_CPU``, an amd64-only image, one CPU a task) was the critical path of every run.
DEEPTMHMM2_LEFT_OUT_REASON = (
    "left out of this run at the user's request (funsuite bgc-annotate --no-deeptmhmm2, bgc_annotate.deeptmhmm2.enabled: false or a web "
    "job's deeptmhmm2: false); no DeepTMHMM2 topology is made, so the transmembrane count of a gene is not assessed unless Phobius ran"
)


def left_out_members(deeptmhmm2: bool = True) -> dict[str, str]:
    """The members a caller left out on purpose, with why (T655): none by default, DeepTMHMM2 when ``deeptmhmm2`` is false.
    A run records it in its parameters (``left_out``, only when there is one, so a run that leaves nothing out records what it always did)."""
    return {} if deeptmhmm2 else {DEEPTMHMM2: DEEPTMHMM2_LEFT_OUT_REASON}

_ALL_MEMBERS: tuple[Member, ...] = (*MEMBERS, *LICENSED_MEMBERS)


def _application_key(name: str) -> str:
    """InterProScan 6's own normalisation of an ``--applications`` name (``normalizeName`` of
    ``InterProScan.groovy``: lower case, hyphens, underscores and whitespace dropped)."""
    return re.sub(r"[-_\s]", "", name.lower())


def member(name: str) -> Member | None:
    """The member ``name`` resolves to (its name, ``appsConfig`` key or an alias), or ``None``."""
    key = _application_key(name)
    for candidate in _ALL_MEMBERS:
        names = (candidate.name, candidate.key, *candidate.aliases)
        if key in {_application_key(spelling) for spelling in names}:
            return candidate
    return None


def canonical_interproscan_application(name: str) -> str | None:
    """The member name ``name`` resolves to (:data:`MEMBERS` or :data:`LICENSED_MEMBERS`), or ``None``."""
    found = member(name)
    return found.name if found else None


def normalise_applications(
    applications: Sequence[str] | str | None, default: Sequence[str] = DEFAULT_APPLICATIONS
) -> list[str]:
    """Application names as a clean list (a comma-separated string is accepted), each known name in
    its member spelling; unknown names are kept as given for the pre-flight to refuse. ``None`` is
    ``default``."""
    if applications is None:
        return list(default)
    items = applications.split(",") if isinstance(applications, str) else list(applications)
    apps = [str(item).strip() for item in items if str(item).strip()]
    if not apps:
        raise ValueError("The InterProScan application list (--applications) must not be empty")
    return list(dict.fromkeys(canonical_interproscan_application(app) or app for app in apps))


def interproscan_images(applications: Sequence[str] = DEFAULT_APPLICATIONS) -> list[str]:
    """Container images a run of ``applications`` uses (unknown names contribute none)."""
    images: dict[str, None] = {}
    for application in applications:
        found = member(application)
        for image in found.images if found else ():
            images.setdefault(image, None)
    for image in INTERPROSCAN_COMMON_IMAGES:
        images.setdefault(image, None)
    return list(images)


def data_archives(applications: Sequence[str], versions: Mapping[str, str]) -> list[tuple[str, str]]:
    """The (archive, version) pairs the data members of ``applications`` need, given the normalised
    ``databases.json`` ``versions``; the InterPro archive is not included."""
    archives: dict[tuple[str, str], None] = {}
    for application in applications:
        found = member(application)
        if found and found.archive and found.key in versions:
            archives.setdefault((found.archive, versions[found.key]), None)
    return list(archives)


# ==============================================================================
# The licensed members
# ==============================================================================


def licensed_member_settings() -> dict[str, dict[str, str]]:
    """The licensed members whose copy is installed and usable, with their ``appsConfig`` settings:
    ``{"SignalP-Euk": {"key": "signalp_euk", "dir": ..., "mode": "fast", "tool": "signalp6"},
    "Phobius": {"key": "phobius", "dir": ..., "tool": "phobius"}}``.

    A member counts when its tool's health check (:func:`~funsuite_bgc_np.signalp6.check_signalp6_health`,
    :func:`~funsuite_bgc_np.phobius.check_phobius_health`) calls the copy ready (T293's manifest, layout and sizes).
    """
    from .phobius import check_phobius_health
    from .phobius import interproscan_app_config as phobius_app_config
    from .signalp6 import check_signalp6_health
    from .signalp6 import interproscan_app_config as signalp6_app_config

    tools = {
        "signalp6": (check_signalp6_health, signalp6_app_config),
        "phobius": (check_phobius_health, phobius_app_config),
    }
    settings: dict[str, dict[str, str]] = {}
    for candidate in LICENSED_MEMBERS:
        health, app_config = tools[candidate.licensed_tool or ""]
        if health().get("ready"):
            settings[candidate.name] = {"key": candidate.key, "tool": candidate.licensed_tool or "", **app_config()[candidate.key]}
    return settings


def licensed_member_notes(installed: Mapping[str, Any] | None = None) -> dict[str, str]:
    """One line per licensed member that the run does not use because the user did not choose it at ``funsuite setup`` (T668, decision
    77: reported, never a failure; "not chosen at setup", never "not installed"). A member the user chose whose copy is not ready is
    no note: it is a pre-flight failure (:func:`licensed_member_problems`)."""
    from .licensed_tools import not_chosen_note

    present = licensed_member_settings() if installed is None else installed
    notes: dict[str, str] = {}
    for candidate in LICENSED_MEMBERS:
        tool = candidate.licensed_tool or ""
        if candidate.name in present or _member_chosen(tool):
            continue
        reason = not_chosen_note(tool).rstrip(".")
        notes[candidate.name] = (
            f"{candidate.name}: {reason}; name interproscan in --tools too (--tools {tool},interproscan) so that licensed.conf "
            "names the copy and its image is pulled; InterProScan runs without it."
        )
    return notes


def _member_chosen(tool: str) -> bool:
    from .licensed_tools import is_requested

    return is_requested(tool)


def licensed_member_problems(
    licensed: Mapping[str, Any] | None = None, names: Sequence[str] | None = None
) -> list[str]:
    """Why a licensed member the user chose at setup cannot run (T668: a tool the user chose is required, so its copy missing or broken
    stops the run's pre-flight): one line per member of ``names`` (default: every licensed member) that is requested and not in
    ``licensed`` (:func:`licensed_member_settings`), with the first error of its tool's check."""
    from .phobius import check_phobius_health
    from .signalp6 import check_signalp6_health

    checks = {"signalp6": check_signalp6_health, "phobius": check_phobius_health}
    present = licensed_member_settings() if licensed is None else licensed
    problems: list[str] = []
    for candidate in LICENSED_MEMBERS:
        tool = candidate.licensed_tool or ""
        if candidate.name in present or (names is not None and candidate.name not in names) or not _member_chosen(tool):
            continue
        errors = checks[tool]().get("errors") or ["no detail"]
        problems.append(
            f"{candidate.name} was chosen at setup but its copy is not ready: {errors[0]} "
            f"Run 'funsuite setup --tools {tool},interproscan' ({tool}'s install hint is in that message)."
        )
    return problems


def _groovy_string(value: str) -> str:
    """A single-quoted Groovy string (no ``$`` interpolation) holding ``value``."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def licensed_config_settings(text: str) -> str:
    """``text`` without its ``//`` comment lines: what a ``licensed.conf`` configures. The header comment names the
    program that wrote the file and its wording may differ between versions of FunSuite, so an installation is
    compared on its settings and an earlier header does not ask for ``funsuite setup`` again."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))


def licensed_config_text(settings: Mapping[str, Mapping[str, str]]) -> str:
    """The ``licensed.conf`` of ``settings`` (:func:`licensed_member_settings`), in the layout of
    ``docs/licensed_applications.md``: ``params { appsConfig { <key> { dir = ...; mode = ... } } }``."""
    lines = [
        "// Written by 'funsuite setup' (FunSuite-BGC-NP): the licensed InterProScan members",
        "// installed from the user's own copies. Passed to InterProScan with -c; never edit by hand.",
        "params {",
        "  appsConfig {",
    ]
    for name in sorted(settings):
        entry = settings[name]
        lines.append(f"    {entry['key']} {{")
        lines.append(f"      dir = {_groovy_string(entry['dir'])}")
        if entry.get("mode"):
            lines.append(f"      mode = {_groovy_string(entry['mode'])}")
        lines.append("    }")
    lines += ["  }", "}", ""]
    return "\n".join(lines)


# ==============================================================================
# Locations and the install record
# ==============================================================================


def managed_interproscan_dir() -> Path:
    """Default install of :func:`bootstrap_interproscan` (``third_party/interproscan-<v>/``)."""
    return default_asset_root("interproscan", relative=f"interproscan-{INTERPROSCAN_VERSION}")


def interproscan_dir() -> Path:
    """The InterProScan install: ``FUNSUITE_INTERPROSCAN_DIR``, else the install of ``funsuite setup``
    (:func:`managed_interproscan_dir`; :func:`tool_assets.tool_asset_root`). Setup installs into it."""
    return tool_asset_root("interproscan", relative=f"interproscan-{INTERPROSCAN_VERSION}")


def find_interproscan(explicit: str | Path | None = None) -> str | None:
    """Resolve the InterProScan install: an explicit directory, else :func:`interproscan_dir`.

    An install is a directory holding the pipeline clone (``pipeline/main.nf``), its data and the record
    of ``funsuite setup``. InterProScan 6 has no executable of its own (Nextflow runs it), so there is
    no PATH lookup. Nothing is installed here: :func:`bootstrap_interproscan` does it.
    """
    directory = Path(explicit).expanduser().resolve() if explicit else interproscan_dir()
    if (directory / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return str(directory)
    return None


def interproscan_install_record(install_dir: str | Path) -> dict[str, Any] | None:
    """The ``funsuite_install.json`` ``funsuite setup`` wrote into an install, or ``None``."""
    try:
        data = json.loads((Path(install_dir) / INTERPROSCAN_INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def interproscan_pipeline_version(install_dir: str | Path) -> str | None:
    """``manifest.version`` of the clone's ``nextflow.config`` (e.g. ``6.0.3.0``), or ``None``."""
    try:
        text = (Path(install_dir) / INTERPROSCAN_PIPELINE_DIR / "nextflow.config").read_text(
            encoding="utf-8", errors="replace"
        )
    except OSError:
        return None
    block = re.search(r"^manifest\s*\{(.*?)^\}", text, re.DOTALL | re.MULTILINE)
    match = re.search(r'^\s*version\s*=\s*"([^"]+)"', block.group(1), re.MULTILINE) if block else None
    return match.group(1) if match else None


def installed_applications(install_dir: str | Path) -> list[str]:
    """The applications ``funsuite setup`` recorded as installed (empty without a record)."""
    record = interproscan_install_record(install_dir) or {}
    apps = record.get("applications")
    return [str(app) for app in apps] if isinstance(apps, list) else []


def expected_applications(licensed: Mapping[str, Any] | None = None, *, deeptmhmm2: bool = True) -> list[str]:
    """What an install must hold: :data:`DEFAULT_APPLICATIONS` plus the licensed members installed.

    ``deeptmhmm2`` false (T655, the user's decision of 2026-11-01: BGC Annotate's ``--no-deeptmhmm2``) leaves DeepTMHMM2 out of the
    set a run asks for, and out of what its pre-flight verifies: the other members, the licensed ones included, are unchanged."""
    present = licensed_member_settings() if licensed is None else licensed
    apps = [*DEFAULT_APPLICATIONS, *(m.name for m in LICENSED_MEMBERS if m.name in present)]
    return apps if deeptmhmm2 else [app for app in apps if app != DEEPTMHMM2]


def install_applications(execution: str, licensed: Mapping[str, Any] | None = None) -> list[str]:
    """What an install of ``execution`` must hold: :func:`expected_applications` for either execution. A native install held no DeepTMHMM2 before card
    T657 gave it a runtime (``funsuite-interproscan-deeptmhmm2``), so an install record written then lists one application fewer and the pre-flight asks
    for ``funsuite setup`` again, which adds the environment and rewrites the record; the pipeline and the data are kept."""
    return expected_applications(licensed)


def interproscan_setup_hint() -> str:
    """The installation step that provides InterProScan (nothing is downloaded at run time)."""
    where = asset_root_hint("interproscan") or " FUNSUITE_INTERPROSCAN_DIR can name another location."
    return (
        f"Run 'funsuite setup --tools interproscan' during installation: it installs InterProScan "
        f"{INTERPROSCAN_VERSION} into {interproscan_dir()} with the InterPro {INTERPRO_DATA_VERSION} data of "
        "every free member (about 6.4 GB to download), the member tools (their container images, or on Linux x86_64 their native conda "
        "environments: --interproscan-engine) and the licensed members "
        "whose copy you installed, which InterProScan 6 would otherwise download at run time. A TSV "
        f"computed elsewhere (--interproscan-tsv / smips.interproscan_tsv) needs no InterProScan.{where}"
    )


def _databases_versions(install_dir: str | Path) -> tuple[dict[str, str] | None, str | None]:
    """The normalised ``databases.json`` of the pinned InterPro release (``FIND_DATABASES``: spaces
    and hyphens dropped, lower case), or ``(None, why)``."""
    databases_json = Path(install_dir) / INTERPROSCAN_DATA_DIR / "interpro" / INTERPRO_DATA_VERSION / "databases.json"
    if not databases_json.is_file():
        return None, (
            f"InterPro {INTERPRO_DATA_VERSION} data missing ({databases_json}). {interproscan_setup_hint()}"
        )
    try:
        raw = json.loads(databases_json.read_text(encoding="utf-8"))
        return {re.sub(r"[\s\-]+", "", str(k)).lower(): str(v) for k, v in raw.items()}, None
    except (OSError, ValueError, AttributeError) as exc:
        return None, f"Unreadable {databases_json}: {exc}. {interproscan_setup_hint()}"


def member_data_dir(install_dir: str | Path, found: Member, versions: Mapping[str, str]) -> Path | None:
    """Where ``FIND_DATABASES`` looks for ``found``'s data (``<datadir>/<archive>/<version>/<subdir>``),
    or ``None`` for a member without data or one ``databases.json`` does not list."""
    if not found.archive or found.key not in versions:
        return None
    path = Path(install_dir) / INTERPROSCAN_DATA_DIR / found.archive / versions[found.key]
    return path / found.subdir if found.subdir else path


# ==============================================================================
# Pre-flight (verify only: nothing is downloaded)
# ==============================================================================


def interproscan_data_problems(
    install_dir: str | Path, applications: Sequence[str] = DEFAULT_APPLICATIONS
) -> list[str]:
    """What InterProScan would download for ``applications`` from the data of ``install_dir``, and the
    applications ``funsuite setup`` did not install.

    Mirrors the pipeline (``subworkflows/init/databases`` and ``FIND_DATABASES``): the InterPro release is
    present when ``interpro/<release>/databases.json`` exists, and a member when
    ``<archive>/<version>/<subdir>`` is a directory, ``<version>`` being its ``databases.json`` entry.
    """
    problems: list[str] = []
    not_offered = {_application_key(name): name for name in NOT_OFFERED}
    for app in applications:
        if member(app) is None and (name := not_offered.get(_application_key(app))) is not None:
            problems.append(
                f"{name}: an application of InterProScan {INTERPROSCAN_VERSION} that FunSuite does not run: "
                f"{NOT_OFFERED[name]}. Remove it from --applications / smips.applications."
            )
    unknown = [app for app in applications if member(app) is None and _application_key(app) not in not_offered]
    if unknown:
        problems.append(
            f"{', '.join(unknown)}: not an application of InterProScan {INTERPROSCAN_VERSION} (its analyses: "
            f"{', '.join(m.name for m in _ALL_MEMBERS)}, plus {', '.join(NOT_OFFERED)}, which FunSuite does "
            "not run). Correct --applications / smips.applications."
        )
    record = interproscan_install_record(install_dir)
    installed = set(installed_applications(install_dir)) if record is not None else None
    not_installed: list[str] = []
    for application in applications:
        found = member(application)
        if found is None:
            continue
        if found.licensed and (installed is None or found.name not in installed):
            not_installed.append(f"{found.name} ({licensed_member_notes({}).get(found.name, 'licensed')})")
        elif installed is not None and found.name not in installed:
            not_installed.append(found.name)
    if not_installed:
        problems.append(
            f"InterProScan application(s) not installed by 'funsuite setup' in {install_dir}: "
            f"{'; '.join(not_installed)}. InterProScan 6 would download their data at run time or "
            f"cannot run them. {interproscan_setup_hint()}"
        )
    versions, problem = _databases_versions(install_dir)
    if versions is None:
        return [*problems, problem or ""]
    missing: list[str] = []
    for application in applications:
        found = member(application)
        if found is None or not found.archive:
            continue
        if found.key not in versions:
            missing.append(f"{found.name}: no entry in databases.json")
            continue
        path = member_data_dir(install_dir, found, versions)
        if path is not None and not path.is_dir():
            missing.append(f"{found.name}: {path}")
    if missing:
        problems.append(
            f"InterProScan data incomplete in {Path(install_dir) / INTERPROSCAN_DATA_DIR}: "
            f"{'; '.join(missing)}. {interproscan_setup_hint()}"
        )
    return problems


def nextflow_image_file(image: str) -> str:
    """File name Nextflow looks up in ``NXF_<ENGINE>_LIBRARYDIR`` for ``image``
    (``SingularityCache.simpleName``, Nextflow 26.04.3: ``:`` and ``/`` become ``-``, plus ``.img``)."""
    return image.replace(":", "-").replace("/", "-") + ".img"


def _engine_image_reference(engine: str, image: str) -> str:
    # The pipeline's podman profile sets `podman.registry = 'docker.io'`.
    return f"docker.io/{image}" if engine == "podman" else image


#: The same reference under a public name: TargetP's container route (T706, ``targetp.py``) pulls, inspects and runs its pinned image with it.
engine_image_reference = _engine_image_reference


def _pinned_reference(image: str) -> str:
    """``repository@digest`` of the pinned ``image`` (``interpro/hmmer@sha256:...``)."""
    return f"{image.split(':', 1)[0]}@{INTERPROSCAN_IMAGE_DIGESTS[image]}"


def container_engine_problem(engine: str) -> str | None:
    """Why ``engine`` cannot run containers here, or ``None``. Docker and Podman must reach their
    daemon/service (``<engine> info``); Apptainer and Singularity only need to run."""
    executable = shutil.which(engine)
    if executable is None:
        return f"'{engine}' not found on PATH"
    probe = [executable, "info"] if engine in ("docker", "podman") else [executable, "--version"]
    try:
        proc = subprocess.run(probe, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"'{engine} {probe[1]}' could not run: {exc}"
    if proc.returncode != 0:
        lines = [line.strip() for line in (proc.stderr or proc.stdout).splitlines() if line.strip()]
        detail = lines[-1] if lines else f"exit status {proc.returncode}"
        return f"'{engine} {probe[1]}' failed: {detail}"
    return None


def container_engine_problems() -> dict[str, str | None]:
    """Every engine of :data:`INTERPROSCAN_CONTAINER_ENGINES` with its own
    :func:`container_engine_problem` (``None``: usable), in preference order."""
    return {engine: container_engine_problem(engine) for engine in INTERPROSCAN_CONTAINER_ENGINES}


def detect_container_engine() -> str | None:
    """The first usable engine of :data:`INTERPROSCAN_CONTAINER_ENGINES` (installation time)."""
    for engine in INTERPROSCAN_CONTAINER_ENGINES:
        if container_engine_problem(engine) is None:
            return engine
    return None


def container_engine_remedy(engine: str) -> str:
    """What makes ``engine`` usable again on this platform, as a sentence fragment.

    It tells an engine that is not installed (not on this shell's ``PATH``) from one that is installed
    but does not answer: Docker's daemon (Docker Desktop on macOS), Podman's machine (macOS) or service
    (Linux). Apptainer and SingularityCE have no daemon: they only need to run.
    """
    if shutil.which(engine) is None:
        return f"install {engine} or put it on the PATH of this shell"
    if engine == "docker":
        if sys.platform == "darwin":
            start = "start Docker Desktop (`open -a Docker`)"
        elif sys.platform.startswith("linux"):
            start = "start the Docker daemon (`sudo systemctl start docker`)"
        else:
            start = "start the Docker daemon"
        remedy = f"{start} and wait until `docker info` answers"
        host = os.environ.get("DOCKER_HOST")
        if host:
            remedy += f" (this shell sets DOCKER_HOST={host}: unset it if that is not the daemon to use)"
        return remedy
    if engine == "podman":
        if sys.platform == "darwin":
            return "start the Podman machine (`podman machine start`) and wait until `podman info` answers"
        return (
            "start the Podman service and wait until `podman info` answers "
            "(`systemctl --user start podman.socket` starts the rootless API socket)"
        )
    return f"fix {engine}: `{engine} --version` must run"


def _interproscan_files_problems(install_dir: str | Path) -> list[str]:
    """The part of :func:`interproscan_install_problems` that needs no engine: the pipeline clone (its release, and
    upstream's fixed TreeGrafter script in it, card T343) and its data directories (the images live in the engine and
    cannot be checked without it)."""
    install = Path(install_dir)
    if not (install / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return [f"{install / INTERPROSCAN_PIPELINE_DIR / 'main.nf'} missing"]
    problems: list[str] = []
    version = interproscan_pipeline_version(install)
    if version != INTERPROSCAN_VERSION:
        problems.append(f"pipeline release {version}, not {INTERPROSCAN_VERSION}")
    elif (treegrafter := treegrafter_script_problem(install)) is not None:
        problems.append(treegrafter)
    versions, problem = _databases_versions(install)
    if versions is None:
        return [*problems, problem or ""]
    missing = [
        f"{m.name}: {path}"
        for m in MEMBERS
        if (path := member_data_dir(install, m, versions)) is not None and not path.is_dir()
    ]
    if missing:
        problems.append(f"InterProScan data incomplete: {'; '.join(missing)}")
    return problems


def _interproscan_install_state(install_dir: str | Path) -> str:
    """One sentence on what is on disk when no engine answers (empty: no InterProScan clone yet)."""
    install = Path(install_dir)
    if not (install / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return ""
    problems = _interproscan_files_problems(install)
    if problems:
        return f"The InterProScan install in {install} is also incomplete: {' '.join(problems)} "
    recorded = (interproscan_install_record(install) or {}).get("container_engine")
    pulled = f"; 'funsuite setup' pulled its images with {recorded}" if recorded in INTERPROSCAN_CONTAINER_ENGINES else ""
    return (
        f"InterProScan {INTERPROSCAN_VERSION} is installed in {install} (its pipeline and data are intact"
        f"{pulled}): only a working container engine is missing, and the images cannot be checked until "
        "one answers. "
    )


def interproscan_no_engine_hint(
    install_dir: str | Path | None = None, problems: Mapping[str, str | None] | None = None
) -> str:
    """What remains on a host without a usable container engine: nothing is downloaded there.

    Every engine is named with its own reason (``problems``, else :func:`container_engine_problems`), so
    "not on PATH" is told from "installed but not answering"; when ``install_dir`` holds an InterProScan
    clone the message says whether it is intact, and the remedy of the engine ``funsuite setup`` recorded
    (else of each installed one that does not answer) closes it.
    """
    found = dict(problems) if problems is not None else container_engine_problems()
    reasons = "; ".join(f"{engine}: {problem or 'usable'}" for engine, problem in found.items())
    record = interproscan_install_record(install_dir) if install_dir else None
    recorded = (record or {}).get("container_engine")
    failing = [engine for engine, problem in found.items() if problem]
    candidates = [recorded] if recorded in failing else []
    candidates += [engine for engine in failing if engine != recorded and shutil.which(engine)]
    if candidates:
        remedy = "; or ".join(container_engine_remedy(engine) for engine in candidates)
    else:
        remedy = "install Docker (Docker Desktop on macOS), Podman, Apptainer or SingularityCE"
    state = _interproscan_install_state(install_dir) if install_dir else ""
    native = (
        ""
        if native_platform_problem()
        else (
            " On this host InterProScan also runs WITHOUT containers: 'funsuite setup --tools interproscan --interproscan-engine native' "
            "installs its member tools in conda environments (the default here when no container engine is asked for)."
        )
    )
    return (
        "InterProScan 6 runs its member tools in linux/amd64 containers and needs Docker, Podman, "
        f"Apptainer or SingularityCE; none is usable here ({reasons}). {state}Nothing was downloaded. "
        f"To fix it, {remedy}, then rerun 'funsuite setup'; or run SMIPS on an InterProScan TSV computed "
        f"elsewhere (smips.interproscan_tsv / --interproscan-tsv).{native}"
    )


def image_digests(engine: str, image: str) -> list[str] | None:
    """The repository digests ``engine`` holds for ``image`` (``sha256:...``), or ``None`` when the
    image is not there. Apptainer/Singularity keep a file, which has none: ``[]`` when it exists."""
    if engine in ("apptainer", "singularity"):
        return None
    try:
        proc = subprocess.run(
            [engine, "image", "inspect", "--format", "{{json .RepoDigests}}", _engine_image_reference(engine, image)],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        listed = json.loads(proc.stdout.strip() or "[]")
    except ValueError:
        return []
    return [str(entry).rsplit("@", 1)[-1] for entry in listed or [] if "@" in str(entry)]


def interproscan_image_problem(engine: str, image: str, install_dir: str | Path) -> str | None:
    """Why ``engine`` would pull ``image`` (absent, or at another digest than the pin), or ``None``."""
    if engine in ("apptainer", "singularity"):
        path = Path(install_dir) / INTERPROSCAN_IMAGES_DIR / nextflow_image_file(image)
        return None if path.is_file() else f"{image} (no {path})"
    digests = image_digests(engine, image)
    if digests is None:
        return f"{image} (not in the local {engine} images)"
    pinned = INTERPROSCAN_IMAGE_DIGESTS.get(image)
    if pinned is not None and pinned not in digests:
        found = ", ".join(digests) or "no repository digest"
        return f"{image} (local image is {found}, not the pinned {pinned})"
    return None


def interproscan_image_present(engine: str, image: str, install_dir: str | Path) -> bool:
    """True when ``engine`` can start ``image`` at its pinned digest without pulling it."""
    return interproscan_image_problem(engine, image, install_dir) is None


def interproscan_container_problems(
    install_dir: str | Path, applications: Sequence[str] = DEFAULT_APPLICATIONS
) -> list[str]:
    """Why the member-tool containers of ``applications`` cannot start offline, or ``[]``.

    The engine is the one ``funsuite setup`` pulled the images with (its install record); an image missing
    from it, or at another digest than the pin, would be pulled by Nextflow at run time.
    """
    record = interproscan_install_record(install_dir) or {}
    if install_execution(record) == EXECUTION_NATIVE:
        return []
    engine = record.get("container_engine")
    if engine not in INTERPROSCAN_CONTAINER_ENGINES:
        return [
            f"No container engine recorded in {Path(install_dir) / INTERPROSCAN_INSTALL_RECORD}: the install "
            f"was not completed by 'funsuite setup'. {interproscan_setup_hint()}"
        ]
    problem = container_engine_problem(engine)
    if problem:
        remedy = container_engine_remedy(engine)
        return [
            f"InterProScan runs its member tools in {engine} containers ('funsuite setup' pulled them with "
            f"{engine}), but {problem}. {remedy[:1].upper()}{remedy[1:]}, or rerun 'funsuite setup' with "
            "another engine available."
        ]
    missing = [
        found
        for image in interproscan_images(applications)
        if (found := interproscan_image_problem(engine, image, install_dir)) is not None
    ]
    if missing:
        return [
            f"InterProScan images not usable offline: {'; '.join(missing)}. Nextflow would pull them at run "
            f"time. {interproscan_setup_hint()}"
        ]
    return []


def interproscan_native_problems(install_dir: str | Path, applications: Sequence[str], *, deep: bool = False) -> list[str]:
    """Why a native run of ``applications`` cannot start from the install in ``install_dir`` (``[]``: it can, or the install is a container
    install): :func:`funsuite_bgc_np.interproscan_native.native_problems`, with SignalP's runtime when SignalP-Euk is among the applications and
    DeepTMHMM2's when DeepTMHMM2 is."""
    if install_execution(interproscan_install_record(install_dir)) != EXECUTION_NATIVE:
        return []
    return native_problems(install_dir, applications, signalp="SignalP-Euk" in applications, deep=deep)


def interproscan_deep_problems() -> list[str]:
    """What ``funsuite setup`` and ``--check-only`` add to the run-time pre-flight of an InterProScan install (the ``DEEP_SHA256_CHECKS`` entry): the
    sha256 of every pinned file of a native install's environment (the run only sizes them). A container install, or none: nothing."""
    install = find_interproscan()
    if install is None or install_execution(interproscan_install_record(install)) != EXECUTION_NATIVE:
        return []
    return interproscan_native_problems(install, install_applications(EXECUTION_NATIVE, licensed_member_settings()), deep=True)


def licensed_config_problems(install_dir: str | Path, licensed: Mapping[str, Mapping[str, str]] | None = None) -> list[str]:
    """Why the licensed members configured in ``install_dir`` differ from the copies installed (``[]``:
    the same). ``licensed.conf`` must configure exactly what :func:`licensed_config_text` of the installed copies does
    (its settings, :func:`licensed_config_settings`; comment lines are not compared),
    and none when no copy is installed: otherwise a run would skip a copy the user installed, or name one
    that is gone."""
    present = licensed_member_settings() if licensed is None else dict(licensed)
    record = interproscan_install_record(install_dir) or {}
    recorded = record.get("licensed") if isinstance(record.get("licensed"), dict) else {}
    config = Path(install_dir) / LICENSED_CONFIG
    problems: list[str] = []
    rerun = f"Rerun 'funsuite setup --tools interproscan' (it writes {LICENSED_CONFIG} and pulls the member's image)."
    for name in sorted(set(present) - set(recorded)):
        problems.append(
            f"{name}: your copy is installed ({present[name]['dir']}) but the InterProScan install in "
            f"{install_dir} was set up without it, so a run would not use it. {rerun}"
        )
    for name in sorted(set(recorded) - set(present)):
        problems.append(
            f"{name}: the InterProScan install in {install_dir} runs it from {recorded[name].get('dir')}, "
            f"which no longer holds a usable installed copy. Reinstall the copy, or {rerun[0].lower()}{rerun[1:]}"
        )
    for name in sorted(set(present) & set(recorded)):
        if dict(recorded[name]) != dict(present[name]):
            problems.append(
                f"{name}: the InterProScan install runs it with {recorded[name]}, not with the installed copy "
                f"{present[name]}. {rerun}"
            )
    if present:
        expected = licensed_config_text(present)
        try:
            written = config.read_text(encoding="utf-8")
        except OSError:
            written = None
        same = written is not None and licensed_config_settings(written) == licensed_config_settings(expected)
        if not same and not problems:
            problems.append(f"{config} is missing or was changed by hand. {rerun}")
    elif config.exists():
        problems.append(f"{config} exists although no licensed member is installed. {rerun}")
    return problems


def interproscan_install_problems(
    install_dir: str | Path, licensed: Mapping[str, Mapping[str, str]] | None = None, *, deep: bool = False
) -> list[str]:
    """Why the install in ``install_dir`` would still download something for its full set, or differs from
    the pinned set (empty: complete). Nextflow is not part of the install: it comes with the SMIPS env. A native install
    (``execution: native``, card T656) holds no images and no DeepTMHMM2: its tools are checked instead
    (:func:`interproscan_native_problems`; ``deep`` compares every pinned file's sha256, which ``funsuite setup`` does)."""
    install = Path(install_dir)
    if not (install / INTERPROSCAN_PIPELINE_DIR / "main.nf").is_file():
        return [f"{install / INTERPROSCAN_PIPELINE_DIR / 'main.nf'} missing"]
    present = licensed_member_settings() if licensed is None else dict(licensed)
    problems = _interproscan_files_problems(install)
    record = interproscan_install_record(install)
    if record is None:
        return [*problems, f"{install / INTERPROSCAN_INSTALL_RECORD} missing"]
    if record.get("format") != INSTALL_RECORD_FORMAT or record.get("interproscan") != INTERPROSCAN_VERSION:
        problems.append(
            f"{INTERPROSCAN_INSTALL_RECORD} records release {record.get('interproscan')} (format "
            f"{record.get('format')}), not {INTERPROSCAN_VERSION} (format {INSTALL_RECORD_FORMAT})"
        )
    execution = install_execution(record)
    expected = install_applications(execution, present)
    if installed_applications(install) != expected:
        problems.append(
            f"{INTERPROSCAN_INSTALL_RECORD} records the applications {installed_applications(install)}, not "
            f"{expected}"
        )
    archives = {(a.get("archive"), a.get("version")) for a in record.get("data_archives") or [] if isinstance(a, dict)}
    versions, _ = _databases_versions(install)
    needed = {("interpro", INTERPRO_DATA_VERSION), *data_archives(expected, versions or {})}
    if needed - archives:
        problems.append(
            f"{INTERPROSCAN_INSTALL_RECORD} lacks the archive(s) "
            f"{', '.join(f'{a}-{v}' for a, v in sorted(needed - archives))}"
        )
    images = {i.get("image"): i.get("digest") for i in record.get("images") or [] if isinstance(i, dict)}
    wrong = (
        []
        if execution == EXECUTION_NATIVE
        else [image for image in interproscan_images(expected) if images.get(image) != INTERPROSCAN_IMAGE_DIGESTS[image]]
    )
    if wrong:
        problems.append(f"{INTERPROSCAN_INSTALL_RECORD} lacks the pinned digest of {', '.join(wrong)}")
    treegrafter = record.get("treegrafter_script")
    if not isinstance(treegrafter, dict) or treegrafter.get("sha256") != TREEGRAFTER_FIX_SHA256:
        problems.append(
            f"{INTERPROSCAN_INSTALL_RECORD} does not record upstream's fixed TreeGrafter script (commit "
            f"{TREEGRAFTER_FIX_COMMIT[:7]})"
        )
    problems += licensed_config_problems(install, present)
    return [
        *problems,
        *interproscan_container_problems(install, expected),
        *interproscan_native_problems(install, expected, deep=deep),
    ]


# ==============================================================================
# Nextflow
# ==============================================================================


def find_nextflow() -> str | None:
    """``nextflow`` in the ``bin/`` of the environment :data:`NEXTFLOW_ENV_VAR` names (strict: no ``PATH``
    fallback when it is set), else on ``PATH``."""
    bin_dir = env_bin_dir(NEXTFLOW_ENV_VAR)
    if bin_dir is None:
        return shutil.which("nextflow")
    candidate = bin_dir / "nextflow"
    return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None


def nextflow_run_environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environment of a Nextflow run from :data:`NEXTFLOW_ENV_VAR`: its ``bin/`` first on ``PATH``
    (``tool_envs.tool_subprocess_env``) and, when it holds the conda openjdk (``lib/jvm``), ``JAVA_HOME``
    on it so the launcher starts that Java. Unset, ``base`` (default: the current environment)."""
    env = dict(os.environ if base is None else base)
    bin_dir = env_bin_dir(NEXTFLOW_ENV_VAR)
    if bin_dir is None:
        return env
    env = tool_subprocess_env(bin_dir, env)
    prefix = env_prefix(NEXTFLOW_ENV_VAR)
    if prefix is not None and (prefix / "lib" / "jvm" / "bin" / "java").is_file():
        env["JAVA_HOME"] = str(prefix / "lib" / "jvm")
    return env


def _nextflow_location() -> str:
    bin_dir = env_bin_dir(NEXTFLOW_ENV_VAR)
    return f"{bin_dir} (${NEXTFLOW_ENV_VAR})" if bin_dir is not None else "PATH"


def _nextflow_probe(nextflow: str) -> tuple[int, str]:
    """Exit status and output of ``nextflow -version`` run offline (-1 when it cannot start), in the
    environment of a run (:func:`nextflow_run_environment`: the SMIPS env's Java)."""
    install = find_interproscan()
    native = install is not None and install_execution(interproscan_install_record(install)) == EXECUTION_NATIVE
    try:
        with tempfile.TemporaryDirectory(prefix="funsuite-nxf-") as nxf_home:
            # A native install is for a host whose home disk may be full (T656): the probe's Nextflow home is a temporary directory, not ~/.nextflow
            env = {**nextflow_run_environment(), "NXF_OFFLINE": "true", **({"NXF_HOME": nxf_home} if native else {})}
            proc = subprocess.run(
                [nextflow, "-version"], capture_output=True, text=True, check=False, timeout=300, env=env
            )
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, str(exc)
    return proc.returncode, proc.stdout + proc.stderr


def nextflow_version(nextflow: str | None = None) -> str | None:
    """Version of :func:`find_nextflow` as ``major.minor.patch``, or ``None``."""
    nextflow = nextflow or find_nextflow()
    if nextflow is None:
        return None
    returncode, output = _nextflow_probe(nextflow)
    match = re.search(r"version (\d+\.\d+\.\d+)", output)
    return match.group(1) if returncode == 0 and match else None


def nextflow_problem() -> str | None:
    """Why Nextflow cannot run the pipeline here, or ``None``.

    Runs ``nextflow -version`` offline: the launcher resolves and checks Java itself (17 to 26), so a
    missing or unsupported Java is reported in its own words. The pipeline requires Nextflow >= 25.10.4
    (``nextflowVersion = "!>=25.10.4"``).
    """
    provider = (
        f"Nextflow and the Java 17 it runs on come from {NEXTFLOW_ENV_FILE} (conda env "
        f"'{NEXTFLOW_ENV_NAME}', reached through {NEXTFLOW_ENV_VAR}) when that environment is created; "
        f"nothing is installed at run time.{unset_variable_note(NEXTFLOW_ENV_VAR)}"
    )
    minimum = ".".join(map(str, NEXTFLOW_MIN_VERSION))
    nextflow = find_nextflow()
    if nextflow is None:
        return (
            f"Required binary 'nextflow' (>= {minimum}) not found on {_nextflow_location()}: InterProScan 6 "
            f"is a Nextflow pipeline. {provider}"
        )
    returncode, output = _nextflow_probe(nextflow)
    match = re.search(r"version (\d+)\.(\d+)\.(\d+)", output)
    if returncode != 0 or match is None:
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        return (
            f"'{nextflow} -version' failed (exit status {returncode}): "
            f"{'; '.join(lines[-4:]) or 'no output'}. Nextflow needs Java 17 to 26. {provider}"
        )
    if tuple(int(part) for part in match.groups()) < NEXTFLOW_MIN_VERSION:
        return (
            f"'{nextflow}' is Nextflow {'.'.join(match.groups())}; InterProScan {INTERPROSCAN_VERSION} "
            f"requires >= {minimum}. {provider}"
        )
    return None


def check_interproscan(
    explicit: str | Path | None = None,
    applications: Sequence[str] | None = None,
    *,
    deeptmhmm2: bool = True,
) -> dict[str, list[str]]:
    """InterProScan pre-flight of a run of ``applications``, one problem list per item (all empty: ready).

    ``applications`` ``None`` is the full installed set (:func:`expected_applications`; without DeepTMHMM2 when ``deeptmhmm2`` is false, T655:
    a run of BGC Annotate that leaves it out needs neither its data, its image nor the engine memory it asks for). Items:
    ``interproscan_pipeline`` (the install of :func:`find_interproscan` holds the pinned release and, when
    ``applications`` hold PANTHER, upstream's fixed TreeGrafter script: :func:`treegrafter_script_problem`, card T343),
    ``interproscan_data`` and ``interproscan_containers`` (everything the pipeline would otherwise
    download for ``applications``: :func:`interproscan_data_problems`,
    :func:`interproscan_container_problems`), ``interproscan_native`` (card T656: a native install's member tools, launchers and, for SignalP,
    its runtime and, with DeepTMHMM2, its runtime too, :func:`interproscan_native_problems`), ``interproscan_engine_memory``
    (:func:`engine_memory_problem`, T482: the engine's memory against what DeepTMHMM2 needs, when ``applications`` hold it; for a native install
    :func:`native_memory_problem`, the host's memory against the same floor, card T657), ``interproscan_licensed``
    (:func:`licensed_config_problems`, and, for SignalP, :func:`funsuite_bgc_np.signalp6.mode_problem`, when the full
    set or a licensed member is asked for) and ``nextflow`` (:func:`nextflow_problem`). The
    data and images of a missing install are not evaluated. Nothing is downloaded.
    """
    checks: dict[str, list[str]] = {
        "interproscan_pipeline": [],
        "interproscan_data": [],
        "interproscan_containers": [],
        "interproscan_native": [],
        "interproscan_engine_memory": [],
        "interproscan_licensed": [],
        "nextflow": [],
    }
    install = find_interproscan(explicit)
    expected = Path(explicit).expanduser() if explicit else interproscan_dir()
    if install is None:
        checks["interproscan_pipeline"].append(
            f"InterProScan {INTERPROSCAN_VERSION} not installed in {expected} (no {INTERPROSCAN_PIPELINE_DIR}/main.nf), "
            f"so its data and images cannot be checked either. {interproscan_setup_hint()}"
        )
    else:
        version = interproscan_pipeline_version(install)
        if version != INTERPROSCAN_VERSION:
            found = f"release {version}" if version else "no readable manifest.version"
            checks["interproscan_pipeline"].append(
                f"The InterProScan pipeline in {Path(install) / INTERPROSCAN_PIPELINE_DIR} has {found}; FunSuite "
                f"requires {INTERPROSCAN_VERSION}, the release its application names, data layout and images are "
                f"pinned to. {interproscan_setup_hint()}"
            )
        licensed = licensed_member_settings()
        apps = expected_applications(licensed, deeptmhmm2=deeptmhmm2) if applications is None else list(applications)
        if version == INTERPROSCAN_VERSION and panther_ran(apps) and (treegrafter := treegrafter_script_problem(install)):
            checks["interproscan_pipeline"].append(treegrafter)
        checks["interproscan_data"] = interproscan_data_problems(install, apps)
        checks["interproscan_containers"] = interproscan_container_problems(install, apps)
        checks["interproscan_native"] = interproscan_native_problems(install, apps)
        record = interproscan_install_record(install) or {}
        engine = record.get("container_engine")
        if engine in INTERPROSCAN_CONTAINER_ENGINES and (memory := engine_memory_problem(str(engine), apps)):
            checks["interproscan_engine_memory"].append(memory)
        elif install_execution(record) == EXECUTION_NATIVE and (memory := native_memory_problem(apps)):
            checks["interproscan_engine_memory"].append(memory)
        if applications is None or any((m := member(app)) is not None and m.licensed for app in apps):
            checks["interproscan_licensed"] = licensed_config_problems(install, licensed)
            # a licensed member the user chose at setup is required (T668): its copy missing or broken stops the run
            checks["interproscan_licensed"] += licensed_member_problems(licensed, None if applications is None else apps)
            if "SignalP-Euk" in licensed:
                from .signalp6 import mode_problem  # a lazy import, as licensed_member_settings makes

                if mode := mode_problem():
                    checks["interproscan_licensed"].append(mode)
    nextflow = nextflow_problem()
    if nextflow:
        checks["nextflow"].append(nextflow)
    return checks


def check_interproscan_health(*, deeptmhmm2: bool = True) -> dict[str, Any]:
    """Health record of ``interproscan`` (the ``check_tool_health`` shape, plus ``notes``: the licensed
    members the user did not choose at setup, which never make it not ready, T668; a member the user chose whose copy is not ready does;
    and ``applications``). The
    release's TreeGrafter script, a note until card T343, is now a problem of ``interproscan_pipeline``:
    ``funsuite setup`` installs upstream's fix in its place. ``deeptmhmm2`` false (T655) verifies the run without DeepTMHMM2."""
    checks = check_interproscan(deeptmhmm2=deeptmhmm2)
    licensed = licensed_member_settings()
    install = find_interproscan()
    native = install is not None and install_execution(interproscan_install_record(install)) == EXECUTION_NATIVE
    status: dict[str, Any] = {
        "name": "interproscan",
        "ready": True,
        "version": INTERPROSCAN_VERSION,
        "binaries": {"nextflow": not checks["nextflow"]},
        "packages": {},
        "assets": {"interproscan_pipeline": not checks["interproscan_pipeline"]},
        "errors": [],
        "applications": expected_applications(licensed, deeptmhmm2=deeptmhmm2),
        "notes": list(licensed_member_notes(licensed).values()),
        "execution": EXECUTION_NATIVE if native else EXECUTION_CONTAINER,
    }
    for key in (
        "interproscan_data",
        "interproscan_containers",
        "interproscan_native",
        "interproscan_engine_memory",
        "interproscan_licensed",
    ):
        if key == "interproscan_native" and not native and not checks[key]:
            continue  # a container install's record is what it was before card T656
        # evaluated only when an install was found; a reported problem always counts
        if not checks["interproscan_pipeline"] or checks[key]:
            status["assets"][key] = not checks[key]
    for problems in checks.values():
        if problems:
            status["ready"] = False
            status["errors"].extend(problems)
    return status


# ==============================================================================
# The command line of a run
# ==============================================================================


def interproscan_run_environment(
    install_dir: str | Path,
    engine: str,
    base: Mapping[str, str] | None = None,
    *,
    scratch: str | Path | None = None,
) -> dict[str, str]:
    """Environment of a run (``base``, default :func:`nextflow_run_environment`): ``NXF_OFFLINE`` stops
    Nextflow from contacting remote repositories, and Apptainer/Singularity find the images ``funsuite
    setup`` pulled in their library dir. A native run (:data:`ENGINE_NATIVE`, card T656) leads ``PATH`` with the native environment's
    ``bin/`` and puts Nextflow's home and temporary directory under ``scratch`` (:func:`native_run_environment`; the caller removes them
    with :func:`remove_native_scratch`)."""
    env = {**(nextflow_run_environment() if base is None else base), "NXF_OFFLINE": "true"}
    if engine == ENGINE_NATIVE:
        return {**native_run_environment(install_dir, env, scratch=scratch), "NXF_OFFLINE": "true"}
    if engine in ("apptainer", "singularity"):
        env[f"NXF_{engine.upper()}_LIBRARYDIR"] = str(Path(install_dir) / INTERPROSCAN_IMAGES_DIR)
    return env


def build_interproscan_command(
    install_dir: str | Path,
    proteins_fasta: str | Path,
    output_dir: str | Path,
    *,
    engine: str,
    cpus: int | None = None,
    applications: Sequence[str] | str | None = None,
    work_dir: str | Path | None = None,
    log_file: str | Path | None = None,
    precalc_lookup: bool = False,
    nextflow: str = "nextflow",
    formats: Sequence[str] = ("tsv",),
    outprefix: str | None = None,
    goterms: bool = False,
    pathways: bool = False,
    max_workers: int | None = None,
    sub_batch_size: int | None = None,
    config_files: Sequence[str | Path] = (),
) -> list[str]:
    """InterProScan 6 command line (the options of ``docs/options.md`` at 6.0.3.0).

    The local clone runs as a script (no GitHub access); ``-profile <engine>`` starts each member tool in
    its container; ``-c <file>`` adds a Nextflow config (``licensed.conf`` for the licensed members, as
    ``docs/licensed_applications.md`` passes it); ``--interpro`` pins the data release and
    ``--skip-interpro-version-check`` skips the compatibility download ``funsuite setup`` already made;
    ``--applications`` names every member to run (the deep-learning ones run only when named: it cannot be
    combined with ``--run-ml``, which FunSuite never passes); ``--formats`` with ``--outprefix`` (default
    the FASTA name, as ``smips.pl`` names its TSV) writes ``<output_dir>/<prefix>.<format>``;
    ``--goterms`` / ``--pathways`` add the InterPro GO terms and pathways; ``--cpus`` is the threads per
    task and ``--max-workers`` the parallel tasks (the docs' mapping of InterProScan 5 ``-cpu``; default
    ``cpus``); ``sub_batch_size`` is ``--subBatchSize``, the sequences per task of the members that split their input
    (``params.subBatchSize``; None: the pipeline's 500); ``--no-matches-api`` keeps every analysis local unless
    ``precalc_lookup`` is set. ``engine`` is the container engine, or :data:`ENGINE_NATIVE` (card T656: a native install; no ``-profile``, so
    Nextflow runs each process on the host, which finds its tool on ``PATH``).
    """
    apps = normalise_applications(applications)
    threads = resolve_cpus(cpus)
    cmd = [str(nextflow)]
    if log_file is not None:
        cmd += ["-log", str(log_file)]
    cmd += ["run", str(Path(install_dir) / INTERPROSCAN_PIPELINE_DIR / "main.nf")]
    if engine != ENGINE_NATIVE:
        cmd += ["-profile", engine]
    for config in config_files:
        cmd += ["-c", str(config)]
    if work_dir is not None:
        cmd += ["-work-dir", str(work_dir)]
    cmd += [
        "--input",
        str(proteins_fasta),
        "--datadir",
        str(Path(install_dir) / INTERPROSCAN_DATA_DIR),
        "--interpro",
        INTERPRO_DATA_VERSION,
        "--skip-interpro-version-check",
        "--applications",
        ",".join(apps),
        "--formats",
        ",".join(formats),
        "--outdir",
        str(output_dir),
        "--outprefix",
        outprefix or Path(proteins_fasta).name,
    ]
    if goterms:
        cmd.append("--goterms")
    if pathways:
        cmd.append("--pathways")
    if max_workers is not None:
        cmd += ["--cpus", str(threads), "--max-workers", str(max_workers)]
    else:
        cmd += ["--max-workers", str(threads)]
    if sub_batch_size is not None:
        cmd += ["--subBatchSize", str(int(sub_batch_size))]
    if not precalc_lookup:
        cmd.append("--no-matches-api")
    return cmd


def licensed_config_files(install_dir: str | Path, applications: Sequence[str]) -> list[Path]:
    """The ``-c`` files a run of ``applications`` needs: ``licensed.conf`` when a licensed member is
    among them (the pre-flight checked it matches the installed copies)."""
    wants_licensed = any((m := member(app)) is not None and m.licensed for app in applications)
    config = Path(install_dir) / LICENSED_CONFIG
    return [config] if wants_licensed and config.is_file() else []


# ==============================================================================
# Installation (funsuite setup only)
# ==============================================================================


def _announce(reporter: PipelineReporter | None, message: str) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _file_digests(path: Path, chunk_size: int = 8 * 1024 * 1024) -> tuple[str, str]:
    """``(md5, sha256)`` of ``path`` in one read (md5: integrity against the published EBI md5)."""
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            md5.update(chunk)
            sha256.update(chunk)
    return md5.hexdigest(), sha256.hexdigest()


def _download_verified(url: str, target: Path, md5: str) -> str:
    """Fetch ``url`` through a ``.part`` file, refusing any md5 but the pinned one; the published
    ``<url>.md5`` must name it too (the check ``modules/download`` makes with ``md5sum -c``). Returns the
    sha256 of the file."""
    manual = f"Download {url} (md5 {md5}) by hand into {target.parent} and rerun 'funsuite setup'."
    headers = {"User-Agent": "FunSuite-BGC-NP"}
    try:
        request = urllib.request.Request(f"{url}.md5", headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            published = response.read().decode("utf-8", errors="replace").split()
    except OSError as exc:
        raise RuntimeError(f"Failed to fetch {url}.md5: {exc}. {manual}") from exc
    if not published or published[0] != md5:
        raise RuntimeError(
            f"{url}.md5 publishes {published[:1]}, not the pinned md5 {md5}: the file changed upstream, so "
            "nothing was downloaded. Review the pins in src/funsuite_bgc_np/interproscan.py."
        )
    part = target.with_name(target.name + ".part")
    md5_hash = hashlib.md5()
    sha256_hash = hashlib.sha256()
    try:
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            for chunk in iter(lambda: response.read(8 * 1024 * 1024), b""):
                md5_hash.update(chunk)
                sha256_hash.update(chunk)
                out.write(chunk)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}. {manual}") from exc
    if md5_hash.hexdigest() != md5:
        part.unlink()
        raise RuntimeError(
            f"{target.name} has md5 {md5_hash.hexdigest()}, expected {md5}; the download was deleted. {manual}"
        )
    os.replace(part, target)
    return sha256_hash.hexdigest()


def _install_interproscan_pipeline(install_dir: Path, reporter: PipelineReporter | None) -> None:
    """Clone the pipeline at its release tag and refuse any commit but the pinned one."""
    from .provenance import git_commit_or_reason  # the git reader the CASSIS/SMIPS clones use (T139; T645: it lives in provenance)

    pipeline = install_dir / INTERPROSCAN_PIPELINE_DIR
    if not (pipeline / "main.nf").is_file():
        if pipeline.exists():
            raise RuntimeError(f"{pipeline} exists but holds no main.nf; remove it and rerun 'funsuite setup'.")
        _announce(reporter, f"Cloning InterProScan {INTERPROSCAN_VERSION} from {INTERPROSCAN_REPO_URL} into {pipeline}")
        run_installation(
            ["git", "clone", "--depth", "1", "--branch", INTERPROSCAN_VERSION, INTERPROSCAN_REPO_URL, str(pipeline)],
            what=f"The InterProScan {INTERPROSCAN_VERSION} clone",
            check=True,
            capture_output=True,
            text=True,
        )
    commit, reason = git_commit_or_reason(pipeline)
    if commit != INTERPROSCAN_COMMIT:
        found = f"is at commit {commit}" if commit else f"has no readable commit ({reason})"
        raise RuntimeError(
            f"{pipeline} {found}, not {INTERPROSCAN_COMMIT} (tag {INTERPROSCAN_VERSION}): the tag moved upstream "
            "or the clone was changed. Nothing else was installed; remove the clone or review the pin in "
            "src/funsuite_bgc_np/interproscan.py."
        )


def _check_interpro_data_release() -> None:
    """Refuse a data release the pipeline does not list as compatible (``6.0/versions.json``, the check
    ``--skip-interpro-version-check`` skips at run time because it needs the network)."""
    url = f"{INTERPROSCAN_DATA_URL}/versions.json"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response:
            listed = [str(v) for v in json.loads(response.read().decode("utf-8"))["interpro"]]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"Failed to read {url}: {exc}. Rerun 'funsuite setup' later.") from exc
    if INTERPRO_DATA_VERSION not in listed:
        raise RuntimeError(
            f"{url} lists InterPro {', '.join(listed)}, not the pinned {INTERPRO_DATA_VERSION}: InterProScan "
            f"{INTERPROSCAN_VERSION} no longer supports it, so nothing was downloaded. Review the pins in "
            "src/funsuite_bgc_np/interproscan.py."
        )


def _tree_size(path: Path) -> tuple[int, int]:
    """``(bytes, files)`` of the regular files under ``path`` (links not followed)."""
    total = files = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            entry = Path(root) / name
            if entry.is_file() and not entry.is_symlink():
                total += entry.stat().st_size
                files += 1
    return total, files


def _install_data_archive(
    data_dir: Path, archive: str, version: str, reporter: PipelineReporter | None
) -> dict[str, Any]:
    """Download one pinned data archive and unpack it as ``DOWNLOAD`` does (``tar -C <datadir>``), through
    a staging directory that is moved into place only once complete. Returns its record entry."""
    pinned = INTERPROSCAN_DATA_ARCHIVES.get((archive, version))
    if pinned is None:
        raise RuntimeError(
            f"InterPro {INTERPRO_DATA_VERSION} lists {archive} {version}, which is not pinned in "
            "INTERPROSCAN_DATA_ARCHIVES (src/funsuite_bgc_np/interproscan.py): the data release changed "
            "upstream, so it was not downloaded. Review the pins."
        )
    md5, size = pinned
    name = f"{archive}-{version}.tar.gz"
    url = f"{INTERPROSCAN_DATA_URL}/{archive}/{name}"
    tarball = data_dir / name
    started = time.monotonic()
    if tarball.is_file() and _file_digests(tarball)[0] == md5:
        _announce(reporter, f"Reusing the verified {tarball}")
        sha256 = _file_digests(tarball)[1]
    else:
        _announce(reporter, f"Downloading {name} ({size / 1e6:,.0f} MB) from {url}")
        sha256 = _download_verified(url, tarball, md5)
    downloaded = time.monotonic()
    staging = data_dir / f".staging-{archive}-{version}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()
    run_installation(
        ["tar", "-C", str(staging), "-zxf", str(tarball)], what=f"The extraction of {tarball.name}", check=True
    )
    unpacked = staging / archive / version
    others = sorted(
        str(entry.relative_to(staging))
        for entry in [*staging.iterdir(), *((staging / archive).iterdir() if (staging / archive).is_dir() else [])]
        if entry not in (staging / archive, unpacked)
    )
    if not unpacked.is_dir() or others:
        raise RuntimeError(
            f"{tarball.name} unpacked into {', '.join(others) or 'nothing'} besides {archive}/{version}/, not the "
            f"layout the pipeline's DOWNLOAD expects; nothing was installed (staging kept in {staging})."
        )
    target = data_dir / archive / version
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(unpacked, target)
    shutil.rmtree(staging)
    tarball.unlink()
    unpacked_bytes, files = _tree_size(target)
    return {
        "archive": archive,
        "version": version,
        "file": name,
        "url": url,
        "md5": md5,
        "sha256": sha256,
        "bytes": size,
        "unpacked_bytes": unpacked_bytes,
        "files": files,
        "download_seconds": round(downloaded - started, 1),
        "extract_seconds": round(time.monotonic() - downloaded, 1),
    }


def _image_size(engine: str, image: str) -> int | None:
    if engine in ("apptainer", "singularity"):
        return None
    try:
        proc = subprocess.run(
            [engine, "image", "inspect", "--format", "{{.Size}}", _engine_image_reference(engine, image)],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return int(proc.stdout.strip()) if proc.returncode == 0 and proc.stdout.strip().isdigit() else None


def _pull_interproscan_image(
    engine: str, image: str, install_dir: Path, reporter: PipelineReporter | None
) -> dict[str, Any]:
    """Pull ``image`` where Nextflow will look for it without pulling at run time, and refuse it unless
    it is at its pinned digest. Returns its record entry."""
    digest = INTERPROSCAN_IMAGE_DIGESTS[image]
    started = time.monotonic()
    pulled = False
    if not interproscan_image_present(engine, image, install_dir):
        if engine in ("apptainer", "singularity"):
            target = install_dir / INTERPROSCAN_IMAGES_DIR / nextflow_image_file(image)
            target.parent.mkdir(parents=True, exist_ok=True)
            # The file Nextflow looks up by tag, built from the pinned digest.
            cmd = [engine, "pull", "--force", str(target), f"docker://{_pinned_reference(image)}"]
        else:
            cmd = [engine, "pull", "--platform", INTERPROSCAN_IMAGE_PLATFORM, _engine_image_reference(engine, image)]
        _announce(reporter, f"Pulling {image} ({' '.join(cmd)})")
        run_installation(cmd, what=f"The {engine} pull of {image}", check=True)
        pulled = True
    problem = interproscan_image_problem(engine, image, install_dir)
    if problem:
        raise RuntimeError(
            f"{problem}: the tag moved upstream or the pull failed. Nothing else was pulled; review the pin "
            "in INTERPROSCAN_IMAGE_DIGESTS (src/funsuite_bgc_np/interproscan.py)."
        )
    return {
        "image": image,
        "digest": digest,
        "bytes": _image_size(engine, image),
        "pull_seconds": round(time.monotonic() - started, 1) if pulled else None,
    }


INTERPROSCAN_ENGINE_CHOICES: tuple[str, ...] = (ENGINE_AUTO, ENGINE_NATIVE, *INTERPROSCAN_CONTAINER_ENGINES)


def validate_engine_choice(choice: str | None) -> str:
    """``--interproscan-engine`` as one of :data:`INTERPROSCAN_ENGINE_CHOICES` (``None``: ``auto``); native on a host that cannot run it is
    refused with the reason (card T656: macOS keeps the container route)."""
    value = (choice or ENGINE_AUTO).strip().lower()
    if value not in INTERPROSCAN_ENGINE_CHOICES:
        raise ValueError(f"--interproscan-engine takes one of {', '.join(INTERPROSCAN_ENGINE_CHOICES)}, got {choice!r}")
    if value == ENGINE_NATIVE and (problem := native_platform_problem()) is not None:
        raise ValueError(f"--interproscan-engine native: {problem}")
    return value


def resolve_install_engine(choice: str | None, previous: Mapping[str, Any] | None = None) -> tuple[str | None, str | None]:
    """``(execution, container engine)`` ``funsuite setup`` installs InterProScan for, or ``(None, None)`` when nothing can run it.

    ``choice`` is ``--interproscan-engine``: ``native`` (Linux x86_64 only), a container engine (it must answer: nothing is substituted for an
    engine that was asked for) or ``auto`` (the default). ``auto`` keeps what ``previous`` (the install record) says while it still works, so a
    plain ``funsuite setup`` never changes an install; else it is native on Linux x86_64 (no engine is needed there: the user's decision of
    2026-11-02, "no containers. interpro is linux native. just install it") and the first usable container engine elsewhere.
    """
    value = validate_engine_choice(choice)
    if value == ENGINE_NATIVE:
        return EXECUTION_NATIVE, None
    if value in INTERPROSCAN_CONTAINER_ENGINES:
        if (problem := container_engine_problem(value)) is not None:
            raise ValueError(f"--interproscan-engine {value}: {problem}; {container_engine_remedy(value)}.")
        return EXECUTION_CONTAINER, value
    recorded = (previous or {}).get("container_engine")
    if previous and install_execution(previous) == EXECUTION_NATIVE and native_platform_problem() is None:
        return EXECUTION_NATIVE, None
    if recorded in INTERPROSCAN_CONTAINER_ENGINES and container_engine_problem(recorded) is None:
        return EXECUTION_CONTAINER, str(recorded)
    if native_platform_problem() is None:
        return EXECUTION_NATIVE, None
    engine = detect_container_engine()
    return (EXECUTION_CONTAINER, engine) if engine else (None, None)


def bootstrap_interproscan(reporter: PipelineReporter | None = None, engine_choice: str | None = None) -> Path | None:
    """Install InterProScan :data:`INTERPROSCAN_VERSION` with every free member and the licensed members
    whose copy is installed, into :func:`interproscan_dir` (the module docstring lists what).

    ``engine_choice`` is ``funsuite setup --interproscan-engine`` (:func:`resolve_install_engine`): ``native`` installs no images and pins the
    member tools of the native conda environments instead (card T656; the environments are created by setup's phase 1, which this reads),
    with DeepTMHMM2's own environment (card T657); a container engine pulls the images; ``auto`` is native on Linux x86_64. Choosing another execution than the
    one recorded reinstalls the member tools (the pipeline and the data are kept).
    Without a usable way to run it nothing is downloaded, the routes that remain are reported and
    ``None`` is returned. A complete install of the same set is left untouched; a data directory or an
    image already present is kept (and its record entry carried over). An install made before card T343
    gets upstream's fixed TreeGrafter script (:func:`_install_treegrafter_fix`, one 5 kB download besides the
    ``versions.json`` every setup reads) and a new record; no archive or image is fetched again.
    """
    target = interproscan_dir()
    previous = interproscan_install_record(target) or {}
    execution, engine = resolve_install_engine(engine_choice, previous)
    if execution is None:
        _announce(reporter, interproscan_no_engine_hint(target))
        return None
    native = execution == EXECUTION_NATIVE
    licensed = licensed_member_settings()
    applications = install_applications(execution, licensed)
    switching = bool(previous) and (
        install_execution(previous) != execution or (not native and previous.get("container_engine") != engine)
    )
    if not switching and not interproscan_install_problems(target, licensed, deep=native):
        how = ", natively, without containers" if native else ""
        _announce(reporter, f"InterProScan {INTERPROSCAN_VERSION} already installed in {target} ({len(applications)} members{how})")
        return target
    if native:
        _announce(reporter, NATIVE_NOTICE)

    target.mkdir(parents=True, exist_ok=True)
    _install_interproscan_pipeline(target, reporter)
    treegrafter = _install_treegrafter_fix(target, previous.get("treegrafter_script"), reporter)
    _check_interpro_data_release()
    data_dir = target / INTERPROSCAN_DATA_DIR
    data_dir.mkdir(exist_ok=True)
    kept = {
        (entry.get("archive"), entry.get("version")): entry
        for entry in previous.get("data_archives") or []
        if isinstance(entry, dict)
    }
    archives: list[dict[str, Any]] = []
    databases_json = data_dir / "interpro" / INTERPRO_DATA_VERSION / "databases.json"
    for archive, version in [("interpro", INTERPRO_DATA_VERSION)]:
        if databases_json.is_file():
            archives.append(kept.get((archive, version)) or {"archive": archive, "version": version, "present": True})
        else:
            archives.append(_install_data_archive(data_dir, archive, version, reporter))
    versions, problem = _databases_versions(target)
    if versions is None:
        raise RuntimeError(problem or f"{databases_json} unreadable")
    absent = [m.name for m in MEMBERS if m.archive and m.key not in versions]
    if absent:
        raise RuntimeError(f"{databases_json} has no entry for {', '.join(absent)}: the data release changed upstream.")
    for archive, version in data_archives(applications, versions):
        if (data_dir / archive / version).is_dir():
            archives.append(kept.get((archive, version)) or {"archive": archive, "version": version, "present": True})
        else:
            archives.append(_install_data_archive(data_dir, archive, version, reporter))

    images: list[dict[str, Any]] = []
    native_section: dict[str, Any] | None = None
    if native:
        if problems := native_problems(target, applications, signalp="SignalP-Euk" in applications, deep=True):
            raise RuntimeError(
                "The native environments of InterProScan are not complete, so nothing was recorded as installed: " + " ".join(problems)
            )
        native_section = native_record(applications, signalp="SignalP-Euk" in applications)
    else:
        previous_images = {i.get("image"): i for i in previous.get("images") or [] if isinstance(i, dict)}
        for image in interproscan_images(applications):
            entry = _pull_interproscan_image(str(engine), image, target, reporter)
            if entry["pull_seconds"] is None and image in previous_images:
                entry["pull_seconds"] = previous_images[image].get("pull_seconds")
            images.append(entry)

    config = target / LICENSED_CONFIG
    if licensed:
        config.write_text(licensed_config_text(licensed), encoding="utf-8")
    elif config.exists():
        config.unlink()
    record = {
        "format": INSTALL_RECORD_FORMAT,
        "interproscan": INTERPROSCAN_VERSION,
        "commit": INTERPROSCAN_COMMIT,
        "interpro": INTERPRO_DATA_VERSION,
        "applications": applications,
        "member_data": {m.name: versions.get(m.key) for m in MEMBERS if m.archive},
        "licensed": licensed,
        "licensed_config": LICENSED_CONFIG if licensed else None,
        "not_requested": licensed_member_notes(licensed),
        "not_offered": NOT_OFFERED,
        "data_archives": archives,
        "execution": execution,
        "container_engine": engine,
        "images": images,
        **({"native": native_section} if native_section is not None else {}),
        "treegrafter_script": treegrafter,
        "installed": datetime.now(timezone.utc).isoformat(),
        "citation": INTERPROSCAN_CITATION,
    }
    (target / INTERPROSCAN_INSTALL_RECORD).write_text(json.dumps(record, indent=2), encoding="utf-8")

    problems = interproscan_install_problems(target, licensed, deep=native)
    if problems:
        raise RuntimeError(f"InterProScan install in {target} incomplete after setup: " + " ".join(problems))
    size, _files = _tree_size(data_dir)
    where = (
        "member tools in the native conda environments (no containers)"
        if native
        else f"{len(images)} images in {engine}"
    )
    _announce(
        reporter,
        f"InterProScan {INTERPROSCAN_VERSION} installed in {target}: {len(applications)} members "
        f"({', '.join(applications)}), data {size / 1e9:.1f} GB on disk, {where}, "
        f"TreeGrafter script of upstream's fix (commit {TREEGRAFTER_FIX_COMMIT[:7]})",
    )
    return target



# ==============================================================================
# A run over a list of proteins: BGC Annotate's on the BGC proteins, or a genome's (T256, T316; decisions 35, 41)
# ==============================================================================
#
# One InterProScan run over a list of proteins (:func:`run_interproscan_on_proteins`), with the installed member set
# (:func:`expected_applications`), GO terms and pathways, JSON and TSV. In the pipeline BGC Annotate runs it on the
# proteins of the consolidated BGCs, chunk by chunk (``bgc_annotate.interproscan_ingest``, decision 41), and SMIPS reads
# each chunk's TSV (``cassis.run_smips_on_interproscan_run``); nothing else starts InterProScan in the pipeline.
# ``funsuite interproscan`` (:func:`run_interproscan`) runs it standalone over the proteome of a genome: every CDS
# translation of the input (the ``/translation`` qualifier, else ``genome_io.derive_cds_translation``), one protein
# per gene identifier (the CDS's ``locus_tag``, else ``gene``, ``ID``, ``Name`` or ``protein_id``: the rule SMIPS and
# CASSIS use, so a SMIPS anchor is a CASSIS anchor).

#: ``results/<sample>/<this>/``: the run's directory, also the tool's name.
INTERPROSCAN_TOOL = "interproscan"
#: The run's provenance label (an upstream tool, not a heuristic).
INTERPROSCAN_METHOD = f"upstream:interproscan@{INTERPROSCAN_VERSION}"
#: Files of a run directory: the proteome sent, InterProScan's outputs (``--outprefix``), the logs, the
#: Nextflow trace (one row per task: the time and memory of every member's processes), the Nextflow
#: config FunSuite adds and the manifest. Nextflow's task directories are removed after a successful run.
RUN_PROTEOME = "proteins.fasta"
RUN_OUTPREFIX = "interproscan"
RUN_FORMATS: tuple[str, ...] = ("json", "tsv")
RUN_TSV = f"{RUN_OUTPREFIX}.tsv"
RUN_JSON = f"{RUN_OUTPREFIX}.json"
RUN_LOG = "interproscan.log"
RUN_NEXTFLOW_LOG = "interproscan_nextflow.log"
RUN_TRACE = "interproscan_trace.txt"
RUN_CONFIG = "funsuite_run.config"
RUN_WORK_DIR = "interproscan_work"
RUN_MANIFEST_SUFFIX = "_interproscan_run.json"
#: DeepTMHMM2's own output (T482): its ``RUN_DEEPTMHMM2_CPU`` process writes ``predictions.json`` and moves it to
#: ``deeptmhmm2.json`` in its task directory (``modules/deeptmhmm2/main.nf``); the pipeline's parser reads it, keeps the
#: segments of the membrane proteins and leaves no record of the other proteins. A run keeps the predictions of all its
#: tasks in one file beside its outputs, so that a missing or truncated protein can be told from a protein that is no
#: membrane protein, after Nextflow's task directories are removed.
DEEPTMHMM2_TASK_OUTPUT = "deeptmhmm2.json"
DEEPTMHMM2_PREDICTIONS = "deeptmhmm2_predictions.json"
#: The proteins a run's record names when they have no full-length topology (the count is always complete).
_TOPOLOGY_LISTED = 200
#: How a gene's identifier is chosen for the proteome (``cassis.read_smips_proteins``).
RUN_IDENTIFIERS = (
    "the CDS's locus_tag, else its gene, ID, Name or protein_id qualifier (the rule of SMIPS and CASSIS); "
    "the longest translation per identifier; a terminal '*' stripped"
)

#: The largest memory one task of the members FunSuite runs asks Nextflow for: the ``mem_high`` label
#: (8 GB) of DeepTMHMM2's ``RUN_DEEPTMHMM2_CPU`` process (``conf/profiles/base.config`` and
#: ``modules/deeptmhmm2/main.nf`` at 6.0.3.0). The local executor never starts a task larger
#: than its own ``memory``, so that is the floor of :func:`executor_memory_mb`.
LARGEST_TASK_MEMORY_MB = 8 * 1024
#: Engines that run each container through a daemon or service whose memory is the limit, and whose
#: ``runOptions`` FunSuite sets to ``--network none``.
_NETWORKED_ENGINES = ("docker", "podman")


def deep_learning_members() -> list[str]:
    """The deep-learning members of the release FunSuite runs (``Member.ml``: DeepTMHMM2 and, when
    installed, SignalP-Euk), the ones ``--skip-deep-learning`` leaves out."""
    return [m.name for m in _ALL_MEMBERS if m.ml]


def run_applications(
    applications: Sequence[str] | str | None = None,
    *,
    skip_deep_learning: bool = False,
    licensed: Mapping[str, Any] | None = None,
    deeptmhmm2: bool = True,
) -> list[str]:
    """The members a run asks for: ``applications`` (unknown names kept for the pre-flight
    to refuse), else every member installed (:func:`expected_applications`: the free ones and the
    licensed copies the user installed); ``skip_deep_learning`` leaves the deep-learning ones out. ``deeptmhmm2`` false (T655) leaves
    DeepTMHMM2 out of the installed set only: a list names its members itself."""
    apps = expected_applications(licensed, deeptmhmm2=deeptmhmm2) if applications is None else normalise_applications(applications)
    if skip_deep_learning:
        apps = [app for app in apps if not ((found := member(app)) is not None and found.ml)]
        if not apps:
            raise ValueError("--skip-deep-learning leaves no InterProScan member to run")
    return apps


def members_not_run(
    applications: Sequence[str],
    *,
    skip_deep_learning: bool = False,
    licensed: Mapping[str, Any] | None = None,
    left_out: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Every application of the release that a run of ``applications`` leaves out, with why. ``left_out`` (T655: the run's parameter of
    that name, :func:`left_out_members`) gives the reason of a member the caller left out on purpose, in place of the generic one."""
    present = licensed_member_settings() if licensed is None else licensed
    notes = licensed_member_notes(present)
    asked = {canonical_interproscan_application(app) or app for app in applications}
    reasons: dict[str, str] = {}
    for candidate in _ALL_MEMBERS:
        if candidate.name in asked:
            continue
        if candidate.licensed and candidate.name not in present:
            reasons[candidate.name] = notes.get(candidate.name, "licensed copy chosen at setup but not ready")
        elif left_out and candidate.name in left_out:
            reasons[candidate.name] = str(left_out[candidate.name])
        elif skip_deep_learning and candidate.ml:
            reasons[candidate.name] = "deep-learning member left out (--skip-deep-learning / interproscan.skip_deep_learning)"
        else:
            reasons[candidate.name] = "not in the applications asked for (--applications / interproscan.applications)"
    reasons.update({name: f"not run by FunSuite: {why}" for name, why in NOT_OFFERED.items()})
    return reasons


def engine_memory_bytes(engine: str) -> int | None:
    """The memory of the VM or host the engine's containers run in (``docker info``'s ``MemTotal``,
    ``podman info``'s ``host.memTotal``), or ``None`` (Apptainer and Singularity run on the host, or the
    value could not be read)."""
    if engine not in _NETWORKED_ENGINES:
        return None
    template = "{{.MemTotal}}" if engine == "docker" else "{{.Host.MemTotal}}"
    try:
        proc = subprocess.run(
            [engine, "info", "--format", template], capture_output=True, text=True, check=False, timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return None
    try:
        value = int(proc.stdout.strip())
    except ValueError:
        return None
    return value if proc.returncode == 0 and value > 0 else None


def engine_cpus(engine: str) -> int | None:
    """The CPUs of the VM or host the engine's containers run in (``docker info``'s ``NCPU``, ``podman info``'s ``host.cpus``), or ``None`` (Apptainer and
    Singularity run on the host, or the value could not be read). An engine refuses ``--cpus`` above it (TargetP's container route, T706, clamps to it)."""
    if engine not in _NETWORKED_ENGINES:
        return None
    template = "{{.NCPU}}" if engine == "docker" else "{{.Host.CPUs}}"
    try:
        proc = subprocess.run(
            [engine, "info", "--format", template], capture_output=True, text=True, check=False, timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return None
    try:
        value = int(proc.stdout.strip())
    except ValueError:
        return None
    return value if proc.returncode == 0 and value > 0 else None


def executor_memory_mb(engine_memory: int | None) -> int | None:
    """The local executor's ``memory`` (MB) of a run in an engine with ``engine_memory`` bytes.

    Nextflow schedules tasks against the host's memory by default and passes each task's memory to the
    container as a limit (``--memory``), not a reservation, so on Docker Desktop (a VM of 8.3 GB on the
    author's host, against 32 GB of host memory) it would start DeepTMHMM2 and SignalP at once and the VM
    would kill them. The executor is therefore given the engine's memory, but never less than the largest
    task asks (:data:`LARGEST_TASK_MEMORY_MB`), which it could not start otherwise (DeepTMHMM2 peaked at
    7.4 GB in its 8 GB, T256's run). ``None`` (memory not known): Nextflow's own default.

    That floor is a scheduling budget, not memory the engine has: it is never silent (T482). A run whose engine
    holds less than the budget records it (:func:`executor_memory_floored`, ``scheduling.executor_memory_floored``)
    and says so in its progress, and an engine too small for DeepTMHMM2's measured peak is refused by the pre-flight
    (:func:`engine_memory_problem`) before a run gets here.
    """
    if engine_memory is None:
        return None
    return max(engine_memory // (1024 * 1024), LARGEST_TASK_MEMORY_MB)


def executor_memory_floored(engine_memory: int | None) -> bool | None:
    """Whether :func:`executor_memory_mb` raised the executor's memory above the engine's own (T482): ``True`` for an
    engine with less than :data:`LARGEST_TASK_MEMORY_MB`, ``None`` when the engine's memory is not known."""
    if engine_memory is None:
        return None
    return engine_memory // (1024 * 1024) < LARGEST_TASK_MEMORY_MB


def includes_deeptmhmm2(applications: Sequence[str]) -> bool:
    """Whether ``applications`` (any spelling :func:`member` resolves) hold DeepTMHMM2."""
    return any((found := member(app)) is not None and found.name == "DeepTMHMM2" for app in applications)


def includes_phobius(applications: Sequence[str]) -> bool:
    """Whether ``applications`` (any spelling :func:`member` resolves) hold Phobius."""
    return any((found := member(app)) is not None and found.name == "Phobius" for app in applications)


def record_phobius_proteins(proteins: Sequence[Any], *, ran: bool) -> dict[str, Any] | None:
    """The ``results.phobius`` entry of a run's record (card T306): ``None`` when Phobius is not in the run; else the proteins InterProScan
    did not give Phobius (a residue outside its protein alphabet: :func:`funsuite_bgc_np.phobius.skipped_proteins`), at most
    :data:`_TOPOLOGY_LISTED` named. Such a protein has no Phobius match, as one with neither a signal peptide nor a helix has, so the
    record is the only way to tell the two apart; ``proteins_not_given`` is always the full count."""
    if not ran:
        return None
    from .phobius import PHOBIUS_FORBIDDEN_RESIDUES, skipped_proteins

    skipped = skipped_proteins(proteins)
    return {
        "ran": True,
        "proteins": len(proteins),
        "proteins_not_given": len(skipped),
        "protein_ids": skipped[:_TOPOLOGY_LISTED],
        "protein_ids_listed": min(len(skipped), _TOPOLOGY_LISTED),
        "reason": (
            "InterProScan writes Phobius's input without a sequence that holds "
            f"{', '.join(PHOBIUS_FORBIDDEN_RESIDUES)} or a character outside its protein alphabet (modules/phobius/main.nf, "
            "FastaFile.groovy at 6.0.3.0): such a protein has no Phobius match, which is not 'no helix and no signal peptide'"
        ),
    }


#: What DeepTMHMM2's memory was measured at, as the two memory refusals say it (T482, T760): the number they refuse below is
#: :func:`deeptmhmm2_min_engine_memory_mb`, twice T482's 7,680 MiB since the user's decision of 2026-11-08.
DEEPTMHMM2_MEASURED_MEMORY = (
    "peaked at 7.4 GB (6.9 GiB) on the BGC proteins of Af293 chromosome 6 and passed 8.3 GiB (7.36 GiB resident and 0.93 GiB "
    "swapped, still growing when the kernel killed it) on the 514 BGC proteins of Rickiella edulis, the longest 5,677 residues"
)


def deeptmhmm2_min_engine_memory_mb() -> int:
    """The engine memory (MiB) a run with DeepTMHMM2 needs (``TOOL_DEFAULTS["bgc_annotate"]["deeptmhmm2_min_engine_memory_mb"]``:
    T482's measured peak plus the engine's own processes, doubled by T760)."""
    return int(TOOL_DEFAULTS["bgc_annotate"]["deeptmhmm2_min_engine_memory_mb"])


#: The Nextflow processes of DeepTMHMM2's prediction (``RUN_DEEPTMHMM2_CPU``, ``RUN_DEEPTMHMM2_GPU``; not ``PARSE_DEEPTMHMM2``, ``mem_low``).
DEEPTMHMM2_PROCESSES = "RUN_DEEPTMHMM2_.*"


def deeptmhmm2_task_memory_mb(applications: Sequence[str], executor_memory: int | None) -> int | None:
    """The memory (MiB) FunSuite gives each DeepTMHMM2 task in its run config (T762), or ``None`` (no DeepTMHMM2, or the engine's memory
    not known: upstream's label then stands).

    Upstream asks ``8.GB * task.attempt`` (label ``mem_high``), and Nextflow passes a task's memory to Docker and Podman as the container's
    limit (``--memory``, checked on 26.04.3), so a DeepTMHMM2 task that needs more than 8 GiB is killed at 8 GiB, and its retry (16 GiB)
    cannot start on an executor of less than 16,384 MiB. The task is given the floor the pre-flight demands of the engine,
    :func:`deeptmhmm2_min_engine_memory_mb`, never more than the executor holds, for every attempt; on an engine that holds more than
    the floor, other members still run beside it."""
    if executor_memory is None or not includes_deeptmhmm2(applications):
        return None
    return min(int(executor_memory), deeptmhmm2_min_engine_memory_mb())


def engine_memory_problem(
    engine: str, applications: Sequence[str], engine_memory: int | None = None
) -> str | None:
    """Why the memory of ``engine`` cannot hold a run of ``applications``, or ``None`` (T482, comparison row C03).

    Only DeepTMHMM2 asks more than the engines usually give a container (its task is the ``mem_high`` label, 8 GiB, and
    :data:`DEEPTMHMM2_MEASURED_MEMORY`), so a run without it is not concerned. The engine's memory is read from the
    engine (:func:`engine_memory_bytes`: ``docker info``, ``podman info``); ``engine_memory`` stands for a value already
    read. An engine that reports none (Apptainer and Singularity run on the host, or the value was unreadable) is not
    judged: the run records ``engine_memory_bytes: null``. Below
    :func:`deeptmhmm2_min_engine_memory_mb` the run is **refused**, never started with a silently raised executor
    (:func:`executor_memory_mb`) and never with DeepTMHMM2 left out: a member left out changes the run's cache key
    (``applications``) and the data every later step reads, so the engine's memory must not decide it.
    """
    if not includes_deeptmhmm2(applications):
        return None
    have = engine_memory_bytes(engine) if engine_memory is None else engine_memory
    if have is None:
        return None
    need = deeptmhmm2_min_engine_memory_mb()
    have_mib = have // (1024 * 1024)
    if have_mib >= need:
        return None
    raise_memory = {
        "docker": "Docker Desktop: Settings > Resources > Memory; a Linux daemon has the host's memory",
        "podman": "`podman machine set --memory <MiB>`, then `podman machine stop` and `podman machine start`",
    }.get(engine, f"the memory {engine} gives its containers")
    return (
        f"{engine} reports {have_mib} MiB ({have_mib / 1024:.2f} GiB) of memory, below the {need} MiB ({need / 1024:.2f} GiB) "
        f"a run with DeepTMHMM2 needs: its task asks Nextflow for {LARGEST_TASK_MEMORY_MB} MiB (label mem_high) and "
        f"{DEEPTMHMM2_MEASURED_MEMORY} (bgc_annotate.deeptmhmm2_min_engine_memory_mb). On a smaller engine "
        "its container is killed (exit 137) and the run fails after hours. Raise the engine's memory "
        f"({raise_memory}) until it reports at least {need} MiB and run again; BGC Annotate runs DeepTMHMM2 unless it is asked to leave it out "
        "(`funsuite bgc-annotate --no-deeptmhmm2`), and `funsuite interproscan --skip-deep-learning` leaves it out explicitly."
    )


def native_memory_problem(applications: Sequence[str], memory: tuple[int, str] | None = None) -> str | None:
    """Why the memory of this host cannot hold a native run of ``applications``, or ``None`` (card T657): :func:`engine_memory_problem` for a native
    install, which has no engine. What a container run asks of its engine, a native one asks of the host itself: the memory the process can use,
    the smaller of the machine's and its cgroup's (:func:`funsuite_bgc_np.interproscan_native.host_memory`; ``memory`` stands for a value
    already read), against the same floor, :func:`deeptmhmm2_min_engine_memory_mb`. That number comes from DeepTMHMM2's measured memory
    (:data:`DEEPTMHMM2_MEASURED_MEMORY`, T482, doubled by T760), a
    property of the task and not of how it is started, and one task asks Nextflow for 8 GiB (label ``mem_high``), which Nextflow refuses on a smaller
    executor; there is no VM or daemon on top of it here, so the floor is the more conservative of the two readings, and a host that reports no
    memory is not judged (the run records ``engine_memory_bytes: null``). Below the floor the run is **refused**, never started with DeepTMHMM2
    silently left out: that changes the run's cache key and the data every later step reads."""
    if not includes_deeptmhmm2(applications):
        return None
    have = host_memory() if memory is None else memory
    if have is None:
        return None
    need = deeptmhmm2_min_engine_memory_mb()
    have_mib = have[0] // (1024 * 1024)
    if have_mib >= need:
        return None
    return (
        f"This host can use {have_mib} MiB ({have_mib / 1024:.2f} GiB) of memory ({have[1]}), below the {need} MiB ({need / 1024:.2f} GiB) a run with "
        f"DeepTMHMM2 needs: its task asks Nextflow for {LARGEST_TASK_MEMORY_MB} MiB (label mem_high) and {DEEPTMHMM2_MEASURED_MEMORY} "
        "(bgc_annotate.deeptmhmm2_min_engine_memory_mb). On a host with less memory the kernel kills the task (exit 137) and the run fails after hours. "
        f"Run on a host, or in a cgroup (systemd MemoryMax, a container's --memory), with at least {need} MiB per DeepTMHMM2 task; BGC Annotate runs "
        "DeepTMHMM2 unless it is asked to leave it out (`funsuite bgc-annotate --no-deeptmhmm2`), and `funsuite interproscan --skip-deep-learning` "
        "leaves it out explicitly."
    )


#: Architecture names as engines and images spell them, by the OCI name this module compares (``docker info`` says
#: ``aarch64``/``x86_64``, ``podman info`` and ``image inspect`` ``arm64``/``amd64``).
_ARCHITECTURES = {"x86_64": "amd64", "x86-64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64", "armv8": "arm64"}
_PLATFORM = re.compile(r"^[a-z0-9_.-]+/[a-z0-9_.-]+(?:/[a-z0-9_.-]+)?$")


def normalise_architecture(name: object) -> str | None:
    """The OCI name (``amd64``, ``arm64``) of an architecture as an engine or image states it, or the lower-cased
    spelling when it is not one of the two FunSuite knows, ``None`` for nothing."""
    text = str(name or "").strip().lower()
    if not text or text in ("<no value>", "unknown"):
        return None
    return _ARCHITECTURES.get(text, text)


def engine_architecture(engine: str) -> str | None:
    """The architecture of the machine the engine's containers run on (``docker info``'s ``Architecture``, ``podman
    info``'s ``host.arch``): the VM of Docker Desktop, the host of a Linux engine, or the remote daemon's. ``None``
    for Apptainer and Singularity (the image's file states no platform and they run on the host) or an unreadable value."""
    if engine not in _NETWORKED_ENGINES:
        return None
    template = "{{.Architecture}}" if engine == "docker" else "{{.Host.Arch}}"
    try:
        proc = subprocess.run(
            [engine, "info", "--format", template], capture_output=True, text=True, check=False, timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return normalise_architecture(proc.stdout) if proc.returncode == 0 else None


def image_platform(engine: str, image: str) -> str | None:
    """The platform the local ``image`` was built for, ``linux/amd64`` (``image inspect``'s ``Os`` and ``Architecture``), or
    ``None`` (an Apptainer image, an image the engine does not hold, an unreadable answer)."""
    if engine not in _NETWORKED_ENGINES:
        return None
    try:
        proc = subprocess.run(
            [engine, "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", _engine_image_reference(engine, image)],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = proc.stdout.strip().lower()
    if proc.returncode != 0 or not _PLATFORM.match(text):
        return None
    operating_system, _, architecture = text.partition("/")
    return f"{operating_system}/{normalise_architecture(architecture.split('/')[0])}"


def emulation_record(
    engine: str, images: Sequence[str], architecture: str | None = None
) -> dict[str, Any]:
    """Whether the member images run emulated on this engine (T482, comparison row C03: DeepTMHMM2 took 5.4 to 6.3 s a
    protein under amd64 emulation on Apple silicon, 7 to 25 times slower still on a loaded host), read from the engine
    and the images themselves, never guessed from the host: ``engine_architecture``, ``image_platforms`` (by image),
    ``emulated`` (``True`` when an image's architecture is not the engine's, ``False`` when every image matches, ``None``
    when the engine's architecture or an image's platform is unknown and nothing mismatches) and ``emulated_images``."""
    arch = engine_architecture(engine) if architecture is None else architecture
    platforms = {image: image_platform(engine, image) for image in images}
    emulated_images = [
        image for image, platform in platforms.items() if arch is not None and platform is not None and platform.rsplit("/", 1)[-1] != arch
    ]
    known = arch is not None and all(platform is not None for platform in platforms.values())
    return {
        "engine_architecture": arch,
        "image_platforms": platforms,
        "emulated": True if emulated_images else (False if known and platforms else None),
        "emulated_images": emulated_images,
    }


def native_emulation_record() -> dict[str, Any]:
    """The ``emulated`` facts of a native run (card T656): no image, nothing emulated; the architecture is the host's."""
    return {
        "engine_architecture": normalise_architecture(platform.machine()),
        "image_platforms": {},
        "emulated": False,
        "emulated_images": [],
    }


def scheduling_settings(workers: int, overrides: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """How a run is scheduled (T591): ``workers`` parallel tasks (``--max-workers``, the run's CPUs), ``task_cpus`` threads
    for a task (``--cpus``), ``threaded_processes`` the threads of the processes that use them (a share of ``workers`` when below 1; at least one, at most ``workers``) and
    ``sub_batch_size`` (``--subBatchSize``). From ``TOOL_DEFAULTS["interproscan_schedule"]``; ``overrides`` is
    for a measurement. Speed only: none of it changes a match, so none is in a cache key."""
    defaults = TOOL_DEFAULTS["interproscan_schedule"]
    values: dict[str, Any] = {
        "task_cpus": defaults["task_cpus"],
        "threaded_processes": dict(defaults["threaded_processes"]),
        "sub_batch_size": defaults["sub_batch_size"],
        **(overrides or {}),
    }
    workers = max(1, int(workers))
    return {
        "workers": workers,
        "task_cpus": max(1, min(int(values["task_cpus"]), workers)),
        "threaded_processes": {
            name: max(1, min(int(n * workers) if n < 1 else int(n), workers)) for name, n in sorted(values["threaded_processes"].items())
        },
        "sub_batch_size": None if values["sub_batch_size"] is None else int(values["sub_batch_size"]),
    }


def run_config_text(
    engine: str,
    trace_file: str | Path,
    executor_memory: int | None,
    process_cpus: Mapping[str, int] | None = None,
    signalp_bin: str | Path | None = None,
    deeptmhmm2_bin: str | Path | None = None,
    deeptmhmm2_memory: int | None = None,
) -> str:
    """The Nextflow config FunSuite adds to a run (``-c``): the trace of every task, the
    containers started without a network for Docker and Podman (nothing downloads at run time: a task that
    tried would fail), the executor's memory (:func:`executor_memory_mb`) and ``process_cpus`` (process name: threads,
    :func:`scheduling_settings`), which a ``withName`` selector gives above the ``dynamic`` label's ``params.cpus``. ``signalp_bin`` (a native run
    with SignalP-Euk, card T656) is the ``bin/`` of the SignalP runtime, which only the SignalP processes put first on their ``PATH``; ``deeptmhmm2_bin`` (a native run with DeepTMHMM2, card T657) is the ``bin/`` of the DeepTMHMM2
    runtime, which only the DeepTMHMM2 processes put first on theirs. ``deeptmhmm2_memory`` (MiB, :func:`deeptmhmm2_task_memory_mb`, card T762)
    is the memory of the DeepTMHMM2 processes, above their label's for every attempt."""
    lines = [
        "// Written by FunSuite-BGC-NP for one InterProScan run; passed with -c.",
        "trace {",
        "    enabled = true",
        f"    file = {_groovy_string(str(trace_file))}",
        "    overwrite = true",
        "    raw = true",
        "    fields = 'task_id,name,status,exit,realtime,%cpu,peak_rss'",
        "}",
    ]
    if engine in _NETWORKED_ENGINES:
        lines.append(f"{engine}.runOptions = '--network none'")
    if executor_memory is not None:
        lines += ["executor {", f"    memory = '{executor_memory} MB'", "}"]
    process_lines = [f"    withName: {_groovy_string(name)} {{ cpus = {int(count)} }}" for name, count in sorted((process_cpus or {}).items())]
    if deeptmhmm2_memory is not None:
        process_lines.append(f"    withName: {_groovy_string(DEEPTMHMM2_PROCESSES)} {{ memory = '{int(deeptmhmm2_memory)} MB' }}")
    if process_lines:
        lines += ["process {", *process_lines, "}"]
    return "\n".join(lines) + "\n" + (native_config_text(signalp_bin, deeptmhmm2_bin) if engine == ENGINE_NATIVE else "")


def sequence_md5(sequence: str) -> str:
    """The identifier InterProScan 6 gives a protein inside its pipeline (``SeqDB.processRecord``: the upper-case hex MD5 of
    the upper-cased sequence), which is the id of every record of DeepTMHMM2's input and of its ``predictions.json``, and
    the ``md5`` of each result of the run's JSON."""
    return hashlib.md5(sequence.upper().encode("utf-8"), usedforsecurity=False).hexdigest().upper()


def deeptmhmm2_prediction_problem(prediction: Mapping[str, Any] | None, length: int) -> str | None:
    """Why ``prediction`` (a record of DeepTMHMM2's ``predictions.json``) is not a full-length topology of a protein of
    ``length`` residues, or ``None`` (T482, comparison row C21).

    DeepTMHMM2 (``deeptmhmm2_predictor`` 0.1.0, ``main.py``) writes, for each sequence it was given, ``segments``
    (``[name, start, end]``, 1-based and inclusive, one after the other from residue 1) and ``topology_string`` (one
    letter a residue); it embeds a sequence over 1,022 residues in chunks of 1,022 tokens (``utils/esm_embed.py``), so a
    long protein is predicted whole by design. The check does not rely on that: the segments must start at residue 1,
    follow each other with no gap and end at ``length``, and the topology string, when there is one, must have ``length``
    residues. A prediction that fails any of it is not read as a topology: a protein with none reads as having no
    transmembrane segment otherwise (InterProScan reports only the segments of membrane proteins)."""
    if prediction is None:
        return "DeepTMHMM2 wrote no prediction for it"
    topology = prediction.get("topology_string")
    if isinstance(topology, str) and len(topology) != length:
        return f"its topology string has {len(topology)} residues, the protein {length}"
    segments = prediction.get("segments")
    if not isinstance(segments, list) or not segments:
        return "its prediction has no segments"
    position = 1
    for segment in segments:
        try:
            _, start, end = segment
            start, end = int(start), int(end)
        except (TypeError, ValueError):
            return "a segment of its prediction is not [name, start, end]"
        if start != position or end < start:
            return f"its segments leave a gap or overlap at residue {position}"
        position = end + 1
    if position - 1 != length:
        return f"its segments cover {position - 1} of {length} residues"
    return None


def read_deeptmhmm2_predictions(work_dir: str | Path) -> dict[str, Any]:
    """DeepTMHMM2's raw predictions in a Nextflow work directory (``<work>/<xx>/<hash>/deeptmhmm2.json``): the records of
    every ``RUN_DEEPTMHMM2_CPU`` task, one per sequence, by id (a repeated id keeps its first), and the sequence counts
    their ``metadata`` records state. The pipeline's ``PARSE_DEEPTMHMM2`` task writes a file of the same name holding an
    object, not a list, which is left alone. ``files``: the task outputs read; ``unreadable``: the ones that were not JSON."""
    predictions: dict[str, dict[str, Any]] = {}
    files = duplicates = 0
    reported = 0
    unreadable: list[str] = []
    for path in sorted(Path(work_dir).glob(f"*/*/{DEEPTMHMM2_TASK_OUTPUT}")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            unreadable.append(str(path.relative_to(work_dir)))
            continue
        if not isinstance(data, list):
            continue
        files += 1
        for item in data:
            if not isinstance(item, dict):
                continue
            if isinstance(item.get("metadata"), dict):
                reported += int(item["metadata"].get("num_sequences") or 0)
            elif "id" in item:
                if str(item["id"]) in predictions:
                    duplicates += 1
                else:
                    predictions[str(item["id"])] = item
    return {
        "predictions": predictions,
        "files": files,
        "sequences_reported": reported,
        "duplicates": duplicates,
        "unreadable": unreadable,
    }


def check_deeptmhmm2_topologies(
    expected: Mapping[str, tuple[int, Sequence[str]]],
    predictions: Mapping[str, Mapping[str, Any]],
    *,
    listed: int | None = _TOPOLOGY_LISTED,
) -> dict[str, Any]:
    """Whether every protein sent to DeepTMHMM2 has a full-length topology (T482, comparison row C21).

    ``expected`` maps each distinct :func:`sequence_md5` to ``(length, the genes that carry it)``; ``predictions`` are the
    records of :func:`read_deeptmhmm2_predictions` by id. Returns the counts (``sequences``, ``predicted``,
    ``full_length``, ``unexpected_predictions``), ``not_full_length`` (the proteins that fail
    :func:`deeptmhmm2_prediction_problem`, longest first, at most ``listed`` of them, :data:`_TOPOLOGY_LISTED` by default and
    every one for ``None`` (T501: the run of the scope turns every one of them into a row), with ``not_full_length_total``
    counting all) and ``longest`` (the longest protein sent and its own verdict: a PKS or NRPS of 8,515 residues is the
    case that matters)."""
    failing: list[dict[str, Any]] = []
    longest: dict[str, Any] | None = None
    predicted = 0
    for md5, (length, genes) in expected.items():
        prediction = predictions.get(md5)
        predicted += prediction is not None
        problem = deeptmhmm2_prediction_problem(prediction, length)
        entry = {"md5": md5, "length": length, "genes": sorted(genes)[:10], "problem": problem}
        if problem is not None:
            failing.append(entry)
        if longest is None or (length, md5) > (longest["length"], longest["md5"]):
            longest = {**entry, "full_length": problem is None}
    failing.sort(key=lambda entry: (-entry["length"], entry["md5"]))
    return {
        "sequences": len(expected),
        "predicted": predicted,
        "full_length": len(expected) - len(failing),
        "unexpected_predictions": len(set(predictions) - set(expected)),
        "not_full_length_total": len(failing),
        "not_full_length": failing if listed is None else failing[:listed],
        "longest": longest,
    }


def record_deeptmhmm2_topologies(
    work_dir: str | Path, out_dir: str | Path, proteins: Sequence[Any], *, ran: bool
) -> dict[str, Any]:
    """The ``results.deeptmhmm2`` entry of a run's record (T482): called before Nextflow's task directories are removed.

    ``ran`` false: DeepTMHMM2 was not part of the run. Otherwise the raw predictions of its tasks are read from
    ``work_dir`` (:func:`read_deeptmhmm2_predictions`), kept whole as ``deeptmhmm2_predictions.json`` beside the outputs
    (DeepTMHMM2's own records, unchanged, in the order of the tasks) and checked against the proteins sent
    (:func:`check_deeptmhmm2_topologies`; ``proteins`` are objects with ``gene_id`` and ``sequence``). A run whose tasks left
    no readable predictions is ``checked: false`` with the reason, never a pass."""
    if not ran:
        return {"ran": False, "checked": False, "reason": "DeepTMHMM2 was not part of this run"}
    read = read_deeptmhmm2_predictions(work_dir)
    if not read["predictions"]:
        why = f"no readable {DEEPTMHMM2_TASK_OUTPUT} list in the Nextflow work directory of the run"
        if read["unreadable"]:
            why += f" ({len(read['unreadable'])} unreadable: {', '.join(read['unreadable'][:3])})"
        return {"ran": True, "checked": False, "reason": why}
    sent: dict[str, tuple[int, list[str]]] = {}
    for protein in proteins:
        length, genes = sent.setdefault(sequence_md5(protein.sequence), (len(protein.sequence), []))
        genes.append(protein.gene_id)
    target = Path(out_dir) / DEEPTMHMM2_PREDICTIONS
    target.write_text(json.dumps(list(read["predictions"].values()), separators=(",", ":")), encoding="utf-8")
    return {
        "ran": True,
        "checked": True,
        "predictions": DEEPTMHMM2_PREDICTIONS,
        "tasks": read["files"],
        "sequences_reported": read["sequences_reported"],
        "duplicate_predictions": read["duplicates"],
        "unreadable_task_outputs": read["unreadable"],
        **check_deeptmhmm2_topologies(sent, read["predictions"]),
    }


def trace_summary(trace_file: str | Path) -> dict[str, dict[str, Any]]:
    """Per member label of the pipeline (the third part of ``INTERPROSCAN:SCAN_SEQUENCES:<LABEL>:<PROCESS>``;
    ``CATH`` holds Gene3D and FunFam, ``SIGNALP`` SignalP-Euk; the setup and output processes are under
    their own second part), from a raw trace (:func:`run_config_text`): tasks, completed tasks, summed task
    time (s) and the largest peak RSS (bytes). ``{}`` when the trace cannot be read."""
    try:
        lines = Path(trace_file).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    if not lines:
        return {}
    header = lines[0].split("\t")
    summary: dict[str, dict[str, Any]] = {}
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t"), strict=False))
        parts = row.get("name", "").split(" (", 1)[0].split(":")
        label = parts[2] if len(parts) > 3 and parts[1] == "SCAN_SEQUENCES" else (parts[1] if len(parts) > 1 else parts[0])
        entry = summary.setdefault(label, {"tasks": 0, "completed": 0, "realtime_s": 0.0, "peak_rss_bytes": None})
        entry["tasks"] += 1
        entry["completed"] += row.get("status") in ("COMPLETED", "CACHED")
        try:
            entry["realtime_s"] = round(entry["realtime_s"] + int(row.get("realtime", "")) / 1000, 3)
        except ValueError:
            pass
        try:
            rss = int(row.get("peak_rss", ""))
        except ValueError:
            continue
        entry["peak_rss_bytes"] = max(rss, entry["peak_rss_bytes"] or 0)
    return dict(sorted(summary.items()))


def tsv_summary(tsv_file: str | Path) -> dict[str, Any]:
    """What a run's TSV holds: rows, proteins with a match, rows per analysis (column 4, the label
    InterProScan writes: ``PROSITE patterns``, ``SignalP`` ...), rows with GO terms (column 14) and with
    pathways (column 15)."""
    rows = go_rows = pathway_rows = 0
    proteins: set[str] = set()
    analyses: dict[str, int] = {}
    with open(tsv_file, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.strip() or line.startswith("#"):
                continue
            columns = line.rstrip("\n").split("\t")
            rows += 1
            proteins.add(columns[0])
            if len(columns) > 3:
                analyses[columns[3]] = analyses.get(columns[3], 0) + 1
            go_rows += len(columns) > 13 and columns[13] not in ("", "-")
            pathway_rows += len(columns) > 14 and columns[14] not in ("", "-")
    return {
        "rows": rows,
        "proteins_with_matches": len(proteins),
        "rows_by_analysis": dict(sorted(analyses.items())),
        "rows_with_go_terms": go_rows,
        "rows_with_pathways": pathway_rows,
    }


# ==============================================================================
# PANTHER subfamilies: what TreeGrafter assigned (card T326), with upstream's fixed script (card T343)
# ==============================================================================

#: The script of the pipeline's ``RUN_TREEGRAFTER`` process (``modules/panther/main.nf``:
#: ``treegrafter.py --threads N panther.json Tree_MSF > epang.tsv`` in ``interpro/panther:1.0``, run by name from the
#: pipeline's own ``bin/``, Nextflow's project ``bin/`` directory), under the pipeline dir.
TREEGRAFTER_SCRIPT = "bin/treegrafter.py"
#: sha256 of ``bin/treegrafter.py`` as the releases 6.0.1 to 6.0.3.0 ship it (the file at each tag, read 2026-10-21;
#: it came with upstream's commit fb37a01 "Consolidate PANTHER", 2026-04-10). It pads each query to the summed length of
#: every sequence of the family's reference alignment (``Tree_MSF/<family>.AN.fasta``, lines 45-49) instead of the
#: alignment's width, so EPA-ng refuses every query and the script prints no placement (card T326).
TREEGRAFTER_DEFECT_SHA256 = "bf30c68aa8782d427a827b73838452f896905136b0dd3f5db61e5bc988dbefe6"
#: Upstream's fix of that script, which ``funsuite setup`` puts in its place (card T343, board decision 42): the file
#: ``bin/treegrafter.py`` of commit 3c7942b of ebi-pf-team/interproscan6 ("Fix panther alignment width", 2026-09-28, the
#: only file the commit changes), on the branch ``fix-panther-align`` of pull request #360 ("Fix panther align", open,
#: held by upstream for the PANTHER 20.0 release; its head, 67ba715 on 2026-10-05, carries the same file byte for byte;
#: read 2026-10-21). Against the release's file it changes one thing: the expected query length is the width of the
#: alignment's first sequence (``get_alignment_width``), not the sum of every sequence. No release carries it. The
#: pipeline is Apache-2.0 (the repository's ``LICENSE``; the file has no header of its own): FunSuite ships no copy of
#: it, setup downloads it for the user (``NOTICE``, ``docs/third_party_licenses.md``).
TREEGRAFTER_FIX_COMMIT = "3c7942bd927886987d52f1dec06bf46a03521366"
TREEGRAFTER_FIX_URL = (
    f"https://raw.githubusercontent.com/ebi-pf-team/interproscan6/{TREEGRAFTER_FIX_COMMIT}/{TREEGRAFTER_SCRIPT}"
)
TREEGRAFTER_FIX_PULL_REQUEST = "https://github.com/ebi-pf-team/interproscan6/pull/360"
TREEGRAFTER_FIX_SHA256 = "660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a"
TREEGRAFTER_FIX_BYTES = 4815
TREEGRAFTER_FIX_LICENSE = "Apache-2.0"
#: Why a run with the release's script assigns no PANTHER subfamily (card T326): the ``known_cause`` of a run made with
#: it (a run made before card T343; the pre-flight now refuses that script).
TREEGRAFTER_DEFECT = (
    f"InterProScan {INTERPROSCAN_VERSION}'s TreeGrafter step assigns no PANTHER subfamily: its {TREEGRAFTER_SCRIPT} pads "
    "each query to the summed length of every sequence of the family's reference alignment (Tree_MSF/<family>.AN.fasta) "
    "instead of the alignment's width, so EPA-ng refuses every query ('The reference and query alignment files do not "
    "seem to have the same alignment width!') and the task still ends with exit status 0. Upstream's fix "
    "(commit 3c7942b of ebi-pf-team/interproscan6, pull request #360) is in no release; 'funsuite setup --tools "
    "interproscan' installs it in place of the release's script."
)
#: A PANTHER subfamily accession, the ``model-ac`` InterProScan writes for a match TreeGrafter gave one.
PANTHER_SUBFAMILY = re.compile(r"PTHR\d+:SF\d+")


def treegrafter_script_sha256(install_dir: str | Path | None) -> str | None:
    """sha256 of the install's TreeGrafter script (:data:`TREEGRAFTER_SCRIPT`), ``None`` when it cannot be read."""
    if install_dir is None:
        return None
    try:
        return _sha256(Path(install_dir) / INTERPROSCAN_PIPELINE_DIR / TREEGRAFTER_SCRIPT)
    except OSError:
        return None


def treegrafter_script_commit(sha256: str | None) -> str | None:
    """The upstream commit a TreeGrafter script of that sha256 comes from: :data:`TREEGRAFTER_FIX_COMMIT` for upstream's
    fix, :data:`INTERPROSCAN_COMMIT` for the release's own script, ``None`` for any other (or none)."""
    if sha256 == TREEGRAFTER_FIX_SHA256:
        return TREEGRAFTER_FIX_COMMIT
    if sha256 == TREEGRAFTER_DEFECT_SHA256:
        return INTERPROSCAN_COMMIT
    return None


#: What a report says of the one file that is not InterProScan 6.0.3.0's own (card T488, comparison row A01): the release is
#: named, the file and the upstream commit are, and the commit is said to be an unreleased patch, so a reader of the report
#: never takes "InterProScan 6.0.3.0" for the tagged release alone. Re-read 2026-10-29: pull request #360 is still open (7
#: commits, head 67ba715), the tag 6.0.3.0 (2026-10-15, the newest) holds the release's own script (sha256 bf30c68a...) and the
#: pull request's head holds the pinned one (660ae901...), byte for byte.
TREEGRAFTER_PATCH_STATEMENT = (
    f"InterProScan {INTERPROSCAN_VERSION} with one unreleased upstream patch: {TREEGRAFTER_SCRIPT} of commit "
    f"{TREEGRAFTER_FIX_COMMIT[:7]} of ebi-pf-team/interproscan6 (pull request #360, in no tagged release; checked against the "
    f"tags up to {INTERPROSCAN_VERSION} on 2026-10-29), put in place of the release's own script by 'funsuite setup'. "
    "Every other file is the release's."
)


def treegrafter_patch(tool_version: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The unreleased upstream patch a run was made with, for the report's text (card T488), or ``None`` when its record
    names the release's own script or none (a chunk run before card T343 or T326): read from the run's own record
    (``tool_version.treegrafter_script_sha256``), so a cached run says what the run it reuses was made with."""
    if (tool_version or {}).get("treegrafter_script_sha256") != TREEGRAFTER_FIX_SHA256:
        return None
    return {
        "base_release": INTERPROSCAN_VERSION,
        "status": "unreleased upstream patch",
        "file": TREEGRAFTER_SCRIPT,
        "commit": TREEGRAFTER_FIX_COMMIT,
        "pull_request": TREEGRAFTER_FIX_PULL_REQUEST,
        "sha256": TREEGRAFTER_FIX_SHA256,
        "license": TREEGRAFTER_FIX_LICENSE,
        "replaces_sha256": TREEGRAFTER_DEFECT_SHA256,
        "statement": TREEGRAFTER_PATCH_STATEMENT,
    }


def treegrafter_script_problem(install_dir: str | Path) -> str | None:
    """Why the install's TreeGrafter script is not upstream's fix (:data:`TREEGRAFTER_FIX_SHA256`) that ``funsuite setup``
    installs (card T343), or ``None``. A run with PANTHER refuses any other script (:func:`check_interproscan`): with
    the release's, TreeGrafter places nothing (:data:`TREEGRAFTER_DEFECT`), and an unknown one is not the pinned code."""
    script = Path(install_dir) / INTERPROSCAN_PIPELINE_DIR / TREEGRAFTER_SCRIPT
    digest = treegrafter_script_sha256(install_dir)
    if digest == TREEGRAFTER_FIX_SHA256:
        return None
    if digest is None:
        found = "is missing or unreadable"
    elif digest == TREEGRAFTER_DEFECT_SHA256:
        found = (
            f"is still the release's own (sha256 {digest}), with which TreeGrafter assigns no PANTHER subfamily"
        )
    else:
        found = f"has sha256 {digest}: it is neither upstream's fix nor the release's script, so it was changed by hand"
    return (
        f"PANTHER's TreeGrafter script {script} {found}. FunSuite runs PANTHER only with upstream's fix of it (commit "
        f"{TREEGRAFTER_FIX_COMMIT[:7]} of ebi-pf-team/interproscan6, pull request #360, sha256 {TREEGRAFTER_FIX_SHA256}), "
        "which 'funsuite setup --tools interproscan' installs in its place; nothing is downloaded at run "
        "time. Run 'funsuite setup --tools interproscan'."
    )


def _download_treegrafter_fix(target: Path) -> None:
    """Fetch :data:`TREEGRAFTER_FIX_URL` into ``target`` and refuse any size or sha256 but the pinned ones (the file
    is deleted then). ``target`` is a temporary name beside the release's script; the caller moves it into place."""
    manual = (
        f"Download {TREEGRAFTER_FIX_URL} (sha256 {TREEGRAFTER_FIX_SHA256}) by hand to {target.with_name('treegrafter.py')} "
        "and rerun 'funsuite setup --tools interproscan'."
    )
    digest = hashlib.sha256()
    data = b""
    try:
        request = urllib.request.Request(TREEGRAFTER_FIX_URL, headers={"User-Agent": "FunSuite-BGC-NP"})
        with urllib.request.urlopen(request, timeout=60) as response, target.open("wb") as out:
            # one byte past the pin is enough to refuse a file that is not the pinned one
            while len(data) <= TREEGRAFTER_FIX_BYTES and (block := response.read(TREEGRAFTER_FIX_BYTES + 1 - len(data))):
                data += block
            digest.update(data)
            out.write(data)
    except OSError as exc:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {TREEGRAFTER_FIX_URL}: {exc}. {manual}") from exc
    if len(data) != TREEGRAFTER_FIX_BYTES or digest.hexdigest() != TREEGRAFTER_FIX_SHA256:
        target.unlink(missing_ok=True)
        raise RuntimeError(
            f"{TREEGRAFTER_FIX_URL} answered {len(data)}{'+' if len(data) > TREEGRAFTER_FIX_BYTES else ''} bytes with "
            f"sha256 {digest.hexdigest()}, not the pinned {TREEGRAFTER_FIX_BYTES} bytes and {TREEGRAFTER_FIX_SHA256}; "
            f"the download was deleted and the release's script kept. {manual}"
        )


def _install_treegrafter_fix(
    install_dir: Path, previous: Any = None, reporter: PipelineReporter | None = None
) -> dict[str, Any]:
    """Put upstream's fixed TreeGrafter script (:data:`TREEGRAFTER_FIX_URL`) in place of the release's in the clone of
    ``install_dir`` (card T343, board decision 42) and return its ``treegrafter_script`` record entry.

    The release's script (:data:`TREEGRAFTER_DEFECT_SHA256`) is replaced by the downloaded file, refused unless at
    :data:`TREEGRAFTER_FIX_SHA256`, written beside it and moved into place, with the release script's mode (Nextflow runs
    it by name from ``bin/``). A script that is already the fix is kept (``previous``, the entry an earlier setup
    recorded, is carried over). Any other script is refused: the clone was changed by hand, nothing is replaced.
    """
    script = install_dir / INTERPROSCAN_PIPELINE_DIR / TREEGRAFTER_SCRIPT
    entry: dict[str, Any] = {
        "script": f"{INTERPROSCAN_PIPELINE_DIR}/{TREEGRAFTER_SCRIPT}",
        "source": "upstream's fix, in no release",
        "commit": TREEGRAFTER_FIX_COMMIT,
        "url": TREEGRAFTER_FIX_URL,
        "pull_request": TREEGRAFTER_FIX_PULL_REQUEST,
        "license": TREEGRAFTER_FIX_LICENSE,
        "sha256": TREEGRAFTER_FIX_SHA256,
        "bytes": TREEGRAFTER_FIX_BYTES,
        "replaced_sha256": TREEGRAFTER_DEFECT_SHA256,
        "installed": None,
    }
    current = treegrafter_script_sha256(install_dir)
    if current == TREEGRAFTER_FIX_SHA256:
        _announce(reporter, f"Keeping upstream's fixed TreeGrafter script {script} (commit {TREEGRAFTER_FIX_COMMIT[:7]})")
        kept = previous.get("installed") if isinstance(previous, dict) and previous.get("sha256") == current else None
        return {**entry, "installed": kept}
    if current != TREEGRAFTER_DEFECT_SHA256:
        found = f"has sha256 {current}" if current else "is missing or unreadable"
        raise RuntimeError(
            f"{script} {found}: neither the release's TreeGrafter script ({TREEGRAFTER_DEFECT_SHA256}) nor upstream's "
            f"fix ({TREEGRAFTER_FIX_SHA256}), so the clone was changed. Nothing was replaced; remove "
            f"{install_dir / INTERPROSCAN_PIPELINE_DIR} and rerun 'funsuite setup --tools interproscan'."
        )
    _announce(
        reporter,
        f"Replacing the release's {TREEGRAFTER_SCRIPT}, which assigns no PANTHER subfamily, with upstream's "
        f"fix (commit {TREEGRAFTER_FIX_COMMIT[:7]}, pull request #360) from {TREEGRAFTER_FIX_URL}",
    )
    part = script.with_name(f".{script.name}.part")
    _download_treegrafter_fix(part)
    part.chmod(script.stat().st_mode & 0o7777)
    os.replace(part, script)
    if treegrafter_script_sha256(install_dir) != TREEGRAFTER_FIX_SHA256:
        raise RuntimeError(f"{script} is not upstream's fix after it was put in place; rerun 'funsuite setup --tools interproscan'.")
    return {**entry, "installed": datetime.now(timezone.utc).isoformat()}


@dataclass
class PantherSubfamilies:
    """What the TreeGrafter step gave the PANTHER matches of a run's results (card T326), counted one InterProScan result
    object at a time (:meth:`add`; a result is one distinct sequence). A match is ``placed`` when InterProScan wrote its
    ``ancestralNode`` (the tree node TreeGrafter grafted it to) and has a subfamily when its ``model-ac`` is a
    ``PTHR<n>:SF<n>`` accession (InterProScan writes the family's accession otherwise: ``ProcessOutputJSON.writePANTHER``)."""

    matches: int = 0
    sequences: int = 0
    placed: int = 0
    with_subfamily: int = 0
    subfamilies: set[str] = field(default_factory=set)

    def add(self, result: Mapping[str, Any]) -> None:
        found = False
        for match in result.get("matches") or []:
            signature = match.get("signature") or {}
            library = (signature.get("signatureLibraryRelease") or {}).get("library") or match.get("source") or ""
            if _application_key(str(library)) != "panther":
                continue
            found = True
            self.matches += 1
            if match.get("ancestralNode"):
                self.placed += 1
            model = str(match.get("model-ac") or "")
            if PANTHER_SUBFAMILY.fullmatch(model):
                self.with_subfamily += 1
                self.subfamilies.add(model)
        self.sequences += int(found)

    def record(self, *, ran: bool, treegrafter_sha256: str | None) -> dict[str, Any]:
        """The ``panther`` entry of a run's ``results``: the counts, a ``status`` (``not_run``, ``no_match``,
        ``none_placed``, ``no_subfamily``, ``assigned``), the ``statement`` that says it in words, and ``known_cause``
        (:data:`TREEGRAFTER_DEFECT`) when nothing was placed by the script known to place nothing."""
        counts = {
            "matches": self.matches,
            "sequences": self.sequences,
            "placed_by_treegrafter": self.placed,
            "with_subfamily": self.with_subfamily,
            "distinct_subfamilies": len(self.subfamilies),
        }
        if not ran:
            status, statement = "not_run", "PANTHER was not among the members run: no family and no subfamily."
        elif not self.matches:
            status, statement = "no_match", "No PANTHER match: TreeGrafter had nothing to place."
        elif not self.placed and not self.with_subfamily:
            status = "none_placed"
            statement = (
                f"TreeGrafter placed none of the {self.matches} PANTHER match(es) ({self.sequences} sequence(s)) and "
                "assigned no subfamily: every PANTHER match carries its family only."
            )
        elif not self.with_subfamily:
            status = "no_subfamily"
            statement = (
                f"TreeGrafter placed {self.placed} of the {self.matches} PANTHER match(es), none at a node PANTHER "
                "annotates with a subfamily: every PANTHER match carries its family only."
            )
        else:
            status = "assigned"
            statement = (
                f"TreeGrafter assigned a subfamily to {self.with_subfamily} of the {self.matches} PANTHER match(es) "
                f"({len(self.subfamilies)} distinct subfamily(ies); {self.placed} placed)."
            )
        known = status == "none_placed" and treegrafter_sha256 == TREEGRAFTER_DEFECT_SHA256
        return {"ran": ran, **counts, "status": status, "statement": statement, "known_cause": TREEGRAFTER_DEFECT if known else None}


def panther_ran(applications: Sequence[str]) -> bool:
    """Whether ``applications`` (a run's members) hold PANTHER."""
    return any(_application_key(str(app)) == "panther" for app in applications)


def panther_subfamilies(json_file: str | Path) -> PantherSubfamilies:
    """:class:`PantherSubfamilies` of a run's ``interproscan.json``, streamed (:class:`RunJsonStream`)."""
    counts = PantherSubfamilies()
    for result in RunJsonStream(json_file):
        counts.add(result)
    return counts


def _sha256(path: Path) -> str:
    return _file_digests(path)[1]


def interproscan_run_manifest_path(run_dir: str | Path, sample_name: str) -> Path:
    return Path(run_dir) / f"{sample_name}{RUN_MANIFEST_SUFFIX}"


def load_interproscan_run(run_dir: str | Path) -> dict[str, Any] | None:
    """The ``<sample>_interproscan_run.json`` of a run directory, or ``None``."""
    directory = Path(run_dir)
    if not directory.is_dir():
        return None
    for candidate in sorted(directory.glob(f"*{RUN_MANIFEST_SUFFIX}")):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("tool") == INTERPROSCAN_TOOL:
            return data
    return None


#: Parameters that change how fast a run is, not what it finds: a run is reused whatever they were.
_SPEED_PARAMETERS = ("cpus", "max_workers")


def _without_speed(values: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if key not in _SPEED_PARAMETERS}


def _same_run_parameters(recorded: Any, wanted: Mapping[str, Any]) -> bool:
    return isinstance(recorded, dict) and _without_speed(recorded) == _without_speed(wanted)


def proteome_sha256(proteins: Sequence[Any]) -> str:
    """The identity of a proteome (objects with ``gene_id`` and ``sequence``): sha256 of ``>id\nsequence\n``
    per protein, in order, unwrapped. A run records it and SMIPS compares it with its own proteome, so a
    run made on another genome, or on another reading of this one, is never read."""
    digest = hashlib.sha256()
    for protein in proteins:
        digest.update(f">{protein.gene_id}\n{protein.sequence}\n".encode())
    return digest.hexdigest()


def interproscan_run_problems(
    run_dir: str | Path,
    *,
    applications: Sequence[str] = (),
    proteome_digest: str | None = None,
) -> list[str]:
    """Why the run in ``run_dir`` cannot be read (``[]``: it can): no manifest, a run that did not end with
    exit status 0 (every run of a record assembled from chunks, T316; none is needed when the record sent no
    protein), an output that is gone, a member of ``applications`` the run did not ask for, or a proteome other
    than ``proteome_digest`` (the run was made on another genome)."""
    directory = Path(run_dir)
    manifest = load_interproscan_run(directory)
    if manifest is None:
        return [
            f"No InterProScan run in {directory} (no *{RUN_MANIFEST_SUFFIX}): 'funsuite interproscan' writes one for a "
            "genome, and BGC Annotate's interproscan_ingest one for the proteins of the consolidated BGCs."
        ]
    problems: list[str] = []
    runs = manifest.get("runs") or []
    nothing_sent = (manifest.get("proteome") or {}).get("proteins") == 0
    if (not runs and not nothing_sent) or any(run.get("returncode") != 0 for run in runs):
        problems.append(f"The InterProScan run in {directory} did not finish (see {RUN_LOG} there).")
    for name in (RUN_TSV, RUN_JSON):
        if not (directory / name).is_file():
            problems.append(f"{directory / name} is missing: the run in {directory} is incomplete.")
    asked = {canonical_interproscan_application(app) or app for app in (manifest.get("parameters") or {}).get("applications") or []}
    missing = [app for app in applications if (canonical_interproscan_application(app) or app) not in asked]
    if missing:
        problems.append(
            f"The InterProScan run in {directory} did not run {', '.join(missing)} (it ran {', '.join(sorted(asked)) or 'nothing'}); "
            "run it again with them (interproscan.applications / --applications)."
        )
    recorded = (manifest.get("proteome") or {}).get("sha256")
    if proteome_digest is not None and recorded != proteome_digest:
        problems.append(
            f"The InterProScan run in {directory} was made on another proteome (sha256 {recorded}, this genome's is "
            f"{proteome_digest}): run 'funsuite interproscan' on this genome first."
        )
    return problems


def is_interproscan_run_complete(
    run_dir: str | Path, parameters: Mapping[str, Any] | None = None, proteome_digest: str | None = None
) -> bool:
    """True when ``run_dir`` holds a finished run with ``parameters`` (the CPU counts aside) on the proteome
    ``proteome_digest``, its TSV and JSON still there. A run of PANTHER must also have used the install's TreeGrafter
    script (card T343: a run made before ``funsuite setup`` put upstream's fix in place has no subfamily)."""
    if interproscan_run_problems(run_dir, proteome_digest=proteome_digest):
        return False
    manifest = load_interproscan_run(run_dir) or {}
    if parameters is None:
        return True
    if panther_ran(parameters.get("applications") or []):
        used = (manifest.get("tool_version") or {}).get("treegrafter_script_sha256")
        if used != treegrafter_script_sha256(find_interproscan()):
            return False
    return _same_run_parameters(manifest.get("parameters"), parameters)


def prepare_interproscan(
    reporter: PipelineReporter | None = None,
    applications: Sequence[str] | str | None = None,
    *,
    skip_deep_learning: bool = False,
    install_dir: str | Path | None = None,
) -> list[str]:
    """Pre-flight of a run (nothing is downloaded): :func:`check_interproscan` for the members
    it will ask for, which includes the container engine ``funsuite setup`` pulled the images with (it must
    answer: a stopped Docker Desktop is named with the command that starts it) and Nextflow. Raises
    ``RuntimeError`` listing every problem; returns the members."""
    apps = run_applications(applications, skip_deep_learning=skip_deep_learning)
    missing = [problem for problems in check_interproscan(install_dir, apps).values() for problem in problems]
    if missing:
        listed = "\n  - ".join(missing)
        raise RuntimeError(
            f"InterProScan failed pre-flight verification:\n  - {listed}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup --tools interproscan' during installation."
        )
    if reporter:
        reporter.initialization(
            f"InterProScan pre-flight verified: {find_interproscan(install_dir)} ({INTERPROSCAN_VERSION}, InterPro "
            f"{INTERPRO_DATA_VERSION}), {len(apps)} members, nextflow={find_nextflow()}."
        )
    return apps


def run_parameters(
    applications: Sequence[str],
    *,
    skip_deep_learning: bool = False,
    precalc_lookup: bool = False,
    cpus: int | None = None,
    left_out: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The ``parameters`` a run records (and is reused on, the CPU counts aside): the members, the switches, GO terms
    and pathways, JSON and TSV, and ``cpus`` both as ``--cpus`` and ``--max-workers``. ``left_out`` (T655,
    :func:`left_out_members`) is a member the caller left out on purpose with the reason: recorded as ``left_out`` only when there is
    one, so the parameters of every other run are what they were."""
    threads = resolve_cpus(cpus)
    return {
        "applications": list(applications),
        "skip_deep_learning": bool(skip_deep_learning),
        "goterms": True,
        "pathways": True,
        "formats": list(RUN_FORMATS),
        "precalc_lookup": bool(precalc_lookup),
        "cpus": threads,
        "max_workers": threads,
        **({"left_out": dict(left_out)} if left_out else {}),
    }


#: Why a run was started again (card T726): the ``reason`` of an entry of a run record's ``retries``.
BUFFER_UNDERFLOW_REASON = "nextflow_buffer_underflow"
#: Nextflow's own error line (``ERROR ~ <message>``) for a ``KryoException("Buffer underflow.")``: ``splitFasta(file: true)`` read the
#: marker file of its chunk cache while another member of the same session was still writing it (``AbstractSplitter.apply()`` ->
#: ``CacheableCollector.checkCached()`` -> ``KryoHelper.deserialize``, which ``checkCached`` guards against ``IOException`` only; card T726).
_BUFFER_UNDERFLOW_LINE = re.compile(r"^\s*ERROR ~ Buffer underflow\.?\s*$")
#: The words every report of the retry uses.
BUFFER_UNDERFLOW_WORDS = "Nextflow's Buffer underflow"
_ATTEMPT_LOG_TAIL = 15


def buffer_underflow_retries() -> int:
    """How many times a run that died of Nextflow's ``Buffer underflow`` is started again
    (``TOOL_DEFAULTS["interproscan_schedule"]["buffer_underflow_retries"]``, card T726; 0 turns the retry off)."""
    return max(0, int(TOOL_DEFAULTS["interproscan_schedule"]["buffer_underflow_retries"]))


def nextflow_buffer_underflow(log: str | Path, start: int = 0) -> dict[str, Any] | None:
    """Whether the part of ``log`` from byte ``start`` (the current attempt's) holds Nextflow's ``ERROR ~ Buffer underflow.``: the
    signature of the ``splitFasta`` cache race (card T726), and nothing else (another Nextflow error, or none, gives ``None``).

    Returns the signature line, the ``-- Check script`` line Nextflow prints after it (the member whose ``splitFasta`` read the marker
    first; ``None`` when absent), whether ``Join mismatch`` was printed (a consequence: CATH's ``join(failOnMismatch: true)`` reports the
    unpaired item when the aborted run closes its channels, so it is recorded and never required) and the last lines of the attempt's log.
    """
    tail: deque[str] = deque(maxlen=_ATTEMPT_LOG_TAIL)
    signature: str | None = None
    check_script: str | None = None
    join_mismatch = False
    try:
        with open(log, "rb") as handle:
            handle.seek(max(0, int(start)))
            for raw in handle:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                tail.append(line)
                if signature is None:
                    if _BUFFER_UNDERFLOW_LINE.match(line):
                        signature = line.strip()
                    continue
                if check_script is None and "Check script" in line:
                    check_script = line.strip()
                if "Join mismatch" in line:
                    join_mismatch = True
    except OSError:
        return None
    if signature is None:
        return None
    return {"signature": signature, "check_script": check_script, "join_mismatch": join_mismatch, "log_tail": list(tail)}


def _seconds_between(started: str, finished: str) -> float:
    return round((datetime.fromisoformat(finished) - datetime.fromisoformat(started)).total_seconds(), 1)


@dataclass
class UnderflowRetryOutcome:
    """What :func:`run_with_buffer_underflow_retry` ended with: the last attempt's exit status and times, ``retries`` (one entry
    for each attempt that was followed by another, empty when the first attempt was the only one) and ``signature``, the
    :func:`nextflow_buffer_underflow` answer for the LAST attempt (``None``: it did not die of it)."""

    returncode: int
    started: str
    finished: str
    retries: list[dict[str, Any]] = field(default_factory=list)
    signature: dict[str, Any] | None = None


def run_with_buffer_underflow_retry(
    attempt: Callable[[], tuple[int, str, str]],
    *,
    log: Path,
    out_dir: Path,
    work_dir: Path,
    nextflow_log: Path,
    stale: Sequence[Path] = (),
    progress: Callable[[str], None] | None = None,
    on_retry: Callable[[list[dict[str, Any]]], None] | None = None,
    retries: int | None = None,
) -> UnderflowRetryOutcome:
    """Run one Nextflow command of InterProScan, and run it again in a NEW Nextflow session when it died of the ``splitFasta`` cache
    race (card T726, ``docs/bgc_annotate.md`` §12 item 14).

    ``attempt()`` runs the command once, appending to ``log``, and returns ``(exit status, start, end)`` (ISO times). An attempt
    is run again only when its status is not 0 and :func:`nextflow_buffer_underflow` finds the error in its own part of the log, at most
    ``retries`` times (default :func:`buffer_underflow_retries`); every other failure, a time limit (``ToolTimeoutError``) and a cancel
    are returned or raised exactly as without this function. Before the next attempt the failed session's task directories
    (``work_dir``), ``<out_dir>/.nextflow`` and the ``stale`` outputs are removed so that nothing of it is reused, and its Nextflow log
    is kept as ``<name>.attempt<N><suffix>`` (the run log holds every attempt, in order). Each failed attempt is recorded in ``retries``
    of the outcome (``attempt``, ``reason``, ``signature``, ``check_script``, ``join_mismatch``, ``returncode``, ``started``,
    ``finished``, ``seconds``, ``log``, ``nextflow_log``, ``log_tail``), passed to ``on_retry`` as it is made and said in ``progress``.
    The attempts share the caller's one time limit."""
    allowed = buffer_underflow_retries() if retries is None else max(0, int(retries))
    records: list[dict[str, Any]] = []
    while True:
        offset = log.stat().st_size if log.is_file() else 0
        returncode, started, finished = attempt()
        found = nextflow_buffer_underflow(log, offset) if returncode != 0 else None
        if found is None or len(records) >= allowed:
            return UnderflowRetryOutcome(returncode, started, finished, records, found)
        number = len(records) + 1
        kept: str | None = None
        if nextflow_log.is_file():
            target = nextflow_log.with_name(f"{nextflow_log.stem}.attempt{number}{nextflow_log.suffix}")
            try:
                target.unlink(missing_ok=True)
                os.replace(nextflow_log, target)
                kept = target.name
            except OSError:
                kept = None  # the copy is a courtesy: the run log holds the attempt's output and the record its tail
        records.append(
            {
                "attempt": number,
                "reason": BUFFER_UNDERFLOW_REASON,
                "signature": found["signature"],
                "check_script": found["check_script"],
                "join_mismatch": found["join_mismatch"],
                "returncode": returncode,
                "started": started,
                "finished": finished,
                "seconds": _seconds_between(started, finished),
                "log": log.name,
                "nextflow_log": kept,
                "log_tail": found["log_tail"],
            }
        )
        if on_retry is not None:
            on_retry(records)
        message = (
            f"{BUFFER_UNDERFLOW_WORDS} ('{found['signature']}') stopped the run after {records[-1]['seconds']:.0f} s: "
            "InterProScan's members that call splitFasta on the same FASTA share one cache marker file, and one of them read it while "
            "another was writing it (a race inside Nextflow). Running InterProScan again, once, in a new Nextflow session "
            f"(attempt {number + 1} of {allowed + 1}); the failed attempt stays in {log.name}" + (f" and {kept}" if kept else "")
        )
        if progress is not None:
            progress(message)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(f"# FunSuite: attempt {number} died of {BUFFER_UNDERFLOW_WORDS}; attempt {number + 1} follows in a new session\n")
        shutil.rmtree(work_dir, ignore_errors=True)
        shutil.rmtree(out_dir / ".nextflow", ignore_errors=True)
        for path in stale:
            path.unlink(missing_ok=True)


def underflow_retry_words(retries: Sequence[Mapping[str, Any]]) -> str:
    """The sentence a report uses for a run (or a chunk) that was started again: one retry, or the count."""
    count = len(retries)
    return f"retried {'once' if count == 1 else f'{count} times'} after {BUFFER_UNDERFLOW_WORDS}"


def run_interproscan_on_proteins(
    proteins: Sequence[Any],
    out_dir: str | Path,
    *,
    sample: str,
    parameters: Mapping[str, Any],
    limit: TimeLimit,
    input_label: str,
    contigs: int | None = None,
    identifiers: str = RUN_IDENTIFIERS,
    notes: Sequence[str] = (),
    scope: Mapping[str, Any] | None = None,
    progress: Callable[[str], None] | None = None,
    schedule: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One InterProScan 6 run over ``proteins`` (objects with ``gene_id`` and ``sequence``) in ``out_dir``: the
    genome-wide run of ``funsuite interproscan`` (:func:`run_interproscan`) and each chunk of BGC Annotate's run on the
    proteins of the consolidated BGCs (decision 41, T316: ``bgc_annotate.interproscan_ingest``) are this one run.

    ``parameters`` is :func:`run_parameters` (the members the caller's pre-flight verified, ``prepare_interproscan``).
    Writes ``proteins.fasta`` (one record per protein, named by its ``gene_id``), ``interproscan.tsv`` and
    ``interproscan.json`` (InterProScan's own outputs, GO terms and pathways included), ``interproscan.log``
    (Nextflow's output), ``interproscan_nextflow.log``, ``interproscan_trace.txt`` (every task: time, CPU and peak
    memory), ``funsuite_run.config`` and ``<sample>_interproscan_run.json``: the release, data, images and engine, the
    members asked for and the ones left out with why, the proteins sent (``scope`` says which, when not a genome's), the
    command, its exit status and times, and what the outputs hold, the PANTHER subfamilies TreeGrafter assigned among them
    (``results.panther``, :class:`PantherSubfamilies`, card T326: a run that assigned none says so in its progress too).
    The command is :func:`build_interproscan_command`
    with ``--goterms --pathways --formats json,tsv``, ``--max-workers`` ``parameters["cpus"]`` and ``--cpus`` the threads of
    one task (:func:`scheduling_settings`, T591; ``schedule`` overrides them for a measurement), the
    licensed members' ``licensed.conf`` and :func:`run_config_text`. Nextflow's task directories are removed after a
    successful run and kept after a failed one, which raises ``RuntimeError`` with the log's tail. ``limit`` bounds the
    run (past it Nextflow is stopped with its process group). A run that Nextflow stopped with ``ERROR ~ Buffer underflow.`` (the
    ``splitFasta`` cache race of members that share one FASTA, card T726) is started again once in a new session
    (:func:`run_with_buffer_underflow_retry`): the failed attempt is the record's ``retries`` and ``runs`` is the attempt that made the
    outputs (a record without a retry has no ``retries``). Returns the record.
    """
    from .cassis import write_smips_proteins  # the one proteome writer (SMIPS's)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    def _progress(message: str) -> None:
        if progress is not None:
            progress(message)

    apps = list(parameters["applications"])
    threads = int(parameters["cpus"])
    scheduling_plan = scheduling_settings(threads, schedule)
    proteome = write_smips_proteins(proteins, out_dir / RUN_PROTEOME)
    install = find_interproscan()
    assert install is not None  # guaranteed by the caller's prepare_interproscan
    record = interproscan_install_record(install) or {}
    execution = install_execution(record)
    native = execution == EXECUTION_NATIVE
    engine = run_engine(record)
    nextflow = find_nextflow()
    assert nextflow is not None  # guaranteed by the caller's prepare_interproscan
    # a native run has no engine: the memory its process can use (the host's, or its cgroup's) is what a container run reads from the engine (card T657)
    host = host_memory() if native else None
    engine_memory = (host[0] if host is not None else None) if native else engine_memory_bytes(engine)
    # The pre-flight judged the memory when the job started, hours before a web job reaches BGC Annotate; the engine (a Docker Desktop VM
    # resized or restarted since) is read again here, and a run with DeepTMHMM2 it cannot hold is refused before Nextflow starts (T760),
    # never begun on a raised executor to be killed hours later.
    if engine_memory is not None:
        memory_problem = native_memory_problem(apps, host) if native else engine_memory_problem(str(engine), apps, engine_memory)
        if memory_problem:
            raise RuntimeError(f"InterProScan was not started: {memory_problem}")
    executor_memory = executor_memory_mb(engine_memory)
    deeptmhmm2_memory = deeptmhmm2_task_memory_mb(apps, executor_memory)
    images = [] if native else interproscan_images(apps)
    emulation = native_emulation_record() if native else emulation_record(engine, images)
    trace = out_dir / RUN_TRACE
    run_config = out_dir / RUN_CONFIG
    signalp_bin = signalp_env_bin() if native and "SignalP-Euk" in apps else None
    deeptmhmm2_bin = deeptmhmm2_env_bin() if native and includes_deeptmhmm2(apps) else None
    run_config.write_text(
        run_config_text(
            engine, trace, executor_memory, scheduling_plan["threaded_processes"], signalp_bin, deeptmhmm2_bin, deeptmhmm2_memory
        ),
        encoding="utf-8",
    )
    for stale in (out_dir / RUN_TSV, out_dir / RUN_JSON, trace):
        stale.unlink(missing_ok=True)

    licensed = licensed_member_settings()
    manifest: dict[str, Any] = {
        "tool": INTERPROSCAN_TOOL,
        "method": INTERPROSCAN_METHOD,
        "citation": INTERPROSCAN_CITATION,
        "tool_version": {
            "interproscan": interproscan_pipeline_version(install),
            "interproscan_commit": record.get("commit"),
            "interproscan_install": install,
            "interpro": INTERPRO_DATA_VERSION,
            "member_data": record.get("member_data"),
            "licensed": {name: licensed[name] for name in licensed if name in apps},
            # card T656: how the member tools ran: in containers (the engine and the pinned images) or natively (the conda environments)
            "execution": execution,
            "container_engine": None if native else engine,
            "images": {image: INTERPROSCAN_IMAGE_DIGESTS.get(image) for image in images},
            **({"native": record.get("native")} if native else {}),
            "nextflow": nextflow_version(nextflow),
            # The TreeGrafter script the run used (card T326: 6.0.3.0's assigns no PANTHER subfamily) and the upstream
            # commit it comes from (card T343: setup installs upstream's fix, 3c7942b; None for an unknown script).
            "treegrafter_script_sha256": (treegrafter_sha256 := treegrafter_script_sha256(install)),
            "treegrafter_script_commit": treegrafter_script_commit(treegrafter_sha256),
        },
        "sample": sample,
        "input": input_label,
        **({"scope": dict(scope)} if scope else {}),
        "proteome": {
            "file": proteome.name,
            "proteins": len(proteins),
            "residues": sum(len(p.sequence) for p in proteins),
            "contigs": contigs,
            "identifiers": identifiers,
            "sha256": proteome_sha256(proteins),
            "notes": list(notes),
        },
        "parameters": dict(parameters),
        "members": {
            "run": apps,
            "deep_learning": [app for app in apps if (found := member(app)) is not None and found.ml],
            "not_run": members_not_run(
                apps, skip_deep_learning=bool(parameters.get("skip_deep_learning")), licensed=licensed, left_out=parameters.get("left_out")
            ),
        },
        "scheduling": {
            "engine_memory_bytes": engine_memory,
            "executor_memory_mb": executor_memory,
            # T482: the executor's memory is a budget raised to what a DeepTMHMM2 task asks when the engine holds less (never
            # silent); the memory the pre-flight required of the engine for this run (null: DeepTMHMM2 not in the run).
            "executor_memory_floored": executor_memory_floored(engine_memory),
            "engine_memory_required_mb": deeptmhmm2_min_engine_memory_mb() if includes_deeptmhmm2(apps) else None,
            # T762: the memory FunSuite's run config gives each DeepTMHMM2 task, for every attempt (null: upstream's label, 8 GiB per attempt)
            "deeptmhmm2_task_memory_mb": deeptmhmm2_memory,
            "container_network": "none" if engine in _NETWORKED_ENGINES else None,
            # a native run (card T657): where the memory above was read from (null for a container run, whose engine reported it)
            **({"memory_source": host[1] if host is not None else None} if native else {}),
            "config": run_config.name,
            # T591: the parallel tasks, the threads of a task and of the processes that use them, the sub-batch: speed only.
            "workers": scheduling_plan["workers"],
            "task_cpus": scheduling_plan["task_cpus"],
            "threaded_processes": scheduling_plan["threaded_processes"],
            "sub_batch_size": scheduling_plan["sub_batch_size"],
            # T482: read from the engine and the images, not from the host (a remote engine is not the host).
            **emulation,
        },
        "runs": [],
        "results": None,
    }
    manifest_file = interproscan_run_manifest_path(out_dir, sample)
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    work_dir = out_dir / RUN_WORK_DIR
    cmd = build_interproscan_command(
        install,
        proteome,
        out_dir,
        engine=engine,
        cpus=scheduling_plan["task_cpus"],
        max_workers=threads,
        sub_batch_size=scheduling_plan["sub_batch_size"],
        applications=apps,
        work_dir=work_dir,
        log_file=out_dir / RUN_NEXTFLOW_LOG,
        precalc_lookup=bool(parameters.get("precalc_lookup")),
        nextflow=nextflow,
        formats=RUN_FORMATS,
        outprefix=RUN_OUTPREFIX,
        goterms=True,
        pathways=True,
        config_files=[*licensed_config_files(install, apps), run_config],
    )
    log = out_dir / RUN_LOG
    _progress(
        f"InterProScan {INTERPROSCAN_VERSION} ({'native, no containers' if native else engine}) on {len(proteins)} proteins of {sample}: "
        f"{len(apps)} members ({', '.join(apps)}), GO terms and pathways; log: {log}"
    )
    scheduling = manifest["scheduling"]
    if native:
        _progress(
            f"member tools from the native environments ({(record.get('native') or {}).get('environment') or 'not recorded'}), "
            f"{emulation['engine_architecture'] or 'architecture not reported'}, no container engine, nothing emulated, "
            + (f"{engine_memory // 1024**2} MiB of memory ({host[1]})" if host is not None else "memory not reported")
        )
    else:
        _progress(
            f"container engine {engine}: "
            + (f"{engine_memory // 1024**2} MiB of memory" if engine_memory is not None else "memory not reported")
            + f", {emulation['engine_architecture'] or 'architecture not reported'}; member images "
            + {True: "run EMULATED (their platform is not the engine's)", False: "run natively", None: "platform not determined"}[
                emulation["emulated"]
            ]
        )
    if deeptmhmm2_memory is not None:
        _progress(
            f"each DeepTMHMM2 task is given {deeptmhmm2_memory} MiB (bgc_annotate.deeptmhmm2_min_engine_memory_mb) in place of the "
            f"{LARGEST_TASK_MEMORY_MB} MiB per attempt of its label (mem_high): the container's memory limit is that, and a retry asks the same "
            "(recorded as scheduling.deeptmhmm2_task_memory_mb)"
        )
    if scheduling["executor_memory_floored"]:
        _progress(
            f"the {'host' if native else 'engine'}'s {engine_memory // 1024**2} MiB are below the {LARGEST_TASK_MEMORY_MB} MiB the largest task of the "
            f"members can ask (label mem_high): Nextflow's executor is given {executor_memory} MiB so that such a task can start, one at a time "
            "(recorded as scheduling.executor_memory_floored)"
        )
    tsv, json_file = out_dir / RUN_TSV, out_dir / RUN_JSON

    def _attempt() -> tuple[int, str, str]:
        started_at = datetime.now(timezone.utc)
        try:
            with open(log, "a", encoding="utf-8") as handle:
                handle.write(f"$ {' '.join(cmd)}\n")
                handle.flush()
                proc = run_process(
                    cmd,
                    cwd=out_dir,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    env=interproscan_run_environment(install, engine, scratch=out_dir),
                    limit=limit,
                )
        finally:
            remove_native_scratch(out_dir)
        return proc.returncode, started_at.isoformat(), datetime.now(timezone.utc).isoformat()

    def _record_retries(records: list[dict[str, Any]]) -> None:
        # written as soon as it is made: an attempt that is interrupted (a time limit, a cancel) still leaves the first failure's record
        manifest["retries"] = [dict(record) for record in records]
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Card T726: a run Nextflow stopped with `ERROR ~ Buffer underflow.` (the splitFasta cache race of members that share one FASTA) is run
    # again once, in a new session; any other failure is not retried.
    outcome = run_with_buffer_underflow_retry(
        _attempt,
        log=log,
        out_dir=out_dir,
        work_dir=work_dir,
        nextflow_log=out_dir / RUN_NEXTFLOW_LOG,
        stale=(tsv, json_file, trace),
        progress=_progress,
        on_retry=_record_retries,
    )
    manifest["runs"].append(
        {
            "command": cmd,
            "returncode": outcome.returncode,
            "started": outcome.started,
            "finished": outcome.finished,
            "seconds": _seconds_between(outcome.started, outcome.finished),
            "log": log.name,
            "nextflow_log": RUN_NEXTFLOW_LOG,
            "trace": RUN_TRACE,
            **({"attempt": len(outcome.retries) + 1} if outcome.retries else {}),
            **({"reason": BUFFER_UNDERFLOW_REASON} if outcome.signature else {}),
        }
    )
    tasks = trace_summary(trace)
    if outcome.returncode != 0 or not tsv.is_file() or not json_file.is_file():
        manifest["results"] = {"tasks_by_label": tasks}
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        retried = ""
        if outcome.retries:
            retried = (
                f"\nThis was attempt {len(outcome.retries) + 1}: the run had been started again once after {BUFFER_UNDERFLOW_WORDS} "
                f"(the first attempt's log is in {log.name}, its record in 'retries' of {manifest_file.name})"
                + (f", and this attempt died of {BUFFER_UNDERFLOW_WORDS} as well" if outcome.signature else "")
                + "."
            )
        raise RuntimeError(
            f"InterProScan failed (exit code {outcome.returncode}; {RUN_TSV} "
            f"{'written' if tsv.is_file() else 'missing'}, {RUN_JSON} {'written' if json_file.is_file() else 'missing'}).\n"
            f"Command: {' '.join(cmd)}\nLog: {log} (task directories kept in {work_dir}){retried}\n{_log_tail(log)}"
        )
    try:
        panther = panther_subfamilies(json_file)
    except (OSError, RunJsonError) as exc:
        manifest["results"] = {"tasks_by_label": tasks}
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        raise RuntimeError(
            f"InterProScan ended with exit code 0 but its {RUN_JSON} cannot be read ({exc}).\n"
            f"Command: {' '.join(cmd)}\nLog: {log} (task directories kept in {work_dir})"
        ) from exc
    topology = record_deeptmhmm2_topologies(work_dir, out_dir, proteins, ran=includes_deeptmhmm2(apps))
    if topology["ran"] and not topology["checked"]:
        _progress(f"DeepTMHMM2: the full-length check could not be made: {topology['reason']}")
    elif topology["checked"] and topology["not_full_length_total"]:
        _progress(
            f"DeepTMHMM2 gave no full-length topology for {topology['not_full_length_total']} of {topology['sequences']} "
            "sequence(s): their topology is unknown, not absent (results.deeptmhmm2 of the run's record names them)"
        )
    phobius = record_phobius_proteins(proteins, ran=includes_phobius(apps))
    if phobius is not None and phobius["proteins_not_given"]:
        _progress(
            f"Phobius was not given {phobius['proteins_not_given']} of {phobius['proteins']} sequence(s) (a residue outside its alphabet): "
            "they have no Phobius result, which is not 'no helix' (results.phobius of the run's record names them)"
        )
    manifest["results"] = {
        "tsv": RUN_TSV,
        "json": RUN_JSON,
        "tsv_sha256": _sha256(tsv),
        "tsv_bytes": tsv.stat().st_size,
        "json_bytes": json_file.stat().st_size,
        **tsv_summary(tsv),
        "tasks_by_label": tasks,
        "panther": panther.record(
            ran=panther_ran(apps), treegrafter_sha256=manifest["tool_version"]["treegrafter_script_sha256"]
        ),
        "deeptmhmm2": topology,
        **({"phobius": phobius} if phobius is not None else {}),
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # Containers may leave root-owned files behind (Docker on Linux): what cannot be removed stays.
    shutil.rmtree(work_dir, ignore_errors=True)
    shutil.rmtree(out_dir / ".nextflow", ignore_errors=True)
    if work_dir.exists():
        _progress(f"Could not remove every Nextflow task directory in {work_dir}")
    results = manifest["results"]
    _progress(
        f"InterProScan wrote {results['rows']} matches on {results['proteins_with_matches']} of "
        f"{len(proteins)} proteins ({results['rows_with_go_terms']} with GO terms, "
        f"{results['rows_with_pathways']} with pathways) in {manifest['runs'][-1]['seconds']:.0f} s"
    )
    if results["panther"]["status"] in ("none_placed", "no_subfamily"):
        # Never silent (card T326): the PANTHER matches carry their families only.
        cause = results["panther"]["known_cause"]
        _progress(f"PANTHER: {results['panther']['statement']}" + (f" {cause}" if cause else ""))
    return manifest


def run_interproscan(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    *,
    applications: Sequence[str] | str | None = None,
    skip_deep_learning: bool = False,
    precalc_lookup: bool = False,
    install_dir: str | Path | None = None,
    cpus: int | None = None,
    sample_name: str | None = None,
    timeout_min: float | None = None,
    **_: Any,
) -> Path:
    """``funsuite interproscan``: one InterProScan 6 run over the whole proteome of a genome, standalone (T256; since
    decision 41 no pipeline step runs it: BGC Annotate runs InterProScan on the proteins of the consolidated BGCs).

    Writes ``<output_dir>/<sample>/interproscan/`` (:func:`run_interproscan_on_proteins`; the proteome is the genome's,
    see :data:`RUN_IDENTIFIERS`). A directory is reused when its record shows a finished run with the same members and
    options on the same proteome and, with PANTHER, the install's TreeGrafter script (card T343). ``timeout_min`` (default ``TOOL_TIMEOUTS_MIN["interproscan"]``) bounds the run.
    """
    from .cassis import read_smips_proteins  # the one proteome reader (SMIPS's)

    if install_dir is not None:
        os.environ["FUNSUITE_INTERPROSCAN_DIR"] = str(Path(install_dir).expanduser().resolve())
    apps = prepare_interproscan(None, applications, skip_deep_learning=skip_deep_learning)
    parameters = run_parameters(apps, skip_deep_learning=skip_deep_learning, precalc_lookup=precalc_lookup, cpus=cpus)

    genome_path = Path(input_path).expanduser().resolve()
    out_dir = resolve_tool_output_dir(genome_path, output_dir, INTERPROSCAN_TOOL, sample_name=sample_name)
    sample = sample_root_of(out_dir).name
    display_name = f"InterProScan ({sample})"
    own_tool_lifecycle = False
    if log_file is None and reporter is not None:
        log_file = reporter.start_tool(None, tool_idx, total_tools, display_name)  # a standalone command (decision 41)
        own_tool_lifecycle = True

    def _progress(message: str) -> None:
        if reporter:
            reporter.progress(message, log_file=log_file)
        else:
            print(f"  ➜ {message}")

    limit = TimeLimit.start(INTERPROSCAN_TOOL, timeout_min, tool=display_name)
    inputs = read_smips_proteins(genome_path, sample_name=sample)
    if is_interproscan_run_complete(out_dir, parameters, proteome_sha256(inputs.proteins)):
        _progress(f"Reused the completed InterProScan run: {out_dir}")
    else:
        run_interproscan_on_proteins(
            inputs.proteins,
            out_dir,
            sample=sample,
            parameters=parameters,
            limit=limit,
            input_label=str(genome_path),
            contigs=inputs.contigs,
            notes=inputs.notes,
            progress=_progress,
        )
    if reporter and own_tool_lifecycle:
        reporter.complete_tool(None, tool_idx, total_tools, display_name, details=str(out_dir))
    return out_dir


def _log_tail(path: Path, lines: int = 15) -> str:
    try:
        tail = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    except OSError:
        return ""
    return "Last lines of the log:\n" + "\n".join(tail) if tail else ""


def copy_run_rows(
    tsv_file: str | Path,
    target: str | Path,
    gene_ids: set[str],
    applications: Sequence[str],
) -> dict[str, int]:
    """Copy the rows of the run's TSV that a member of ``applications`` wrote (column 4, matched with
    InterProScan's own name normalisation) for a protein of ``gene_ids`` into ``target``, in their order.
    Returns ``{"rows", "rows_other_members", "rows_other_proteins", "proteins"}``."""
    wanted = {_application_key(canonical_interproscan_application(app) or app) for app in applications}
    counts = {"rows": 0, "rows_other_members": 0, "rows_other_proteins": 0}
    proteins: set[str] = set()
    with (
        open(tsv_file, encoding="utf-8", errors="replace") as source,
        open(target, "w", encoding="utf-8", newline="") as out,
    ):
        for line in source:
            if not line.strip() or line.startswith("#"):
                continue
            columns = line.split("\t")
            label = columns[3] if len(columns) > 3 else ""
            found = member(label)
            if found is None or _application_key(found.name) not in wanted:
                counts["rows_other_members"] += 1
            elif columns[0].strip() not in gene_ids:
                counts["rows_other_proteins"] += 1
            else:
                out.write(line if line.endswith("\n") else line + "\n")
                counts["rows"] += 1
                proteins.add(columns[0].strip())
    return {**counts, "proteins": len(proteins)}


class RunJsonError(ValueError):
    """The run's JSON cannot be read as InterProScan 6 wrote it (``{"interproscan-version": ...,
    "interpro-version": ..., "results": [<one object per distinct sequence>, ...]}``)."""


_RESULTS_ARRAY = re.compile(r'"results"\s*:\s*\[')
_TOP_LEVEL_STRING = re.compile(r'"([A-Za-z0-9_-]+)"\s*:\s*"([^"\\]*)"')


class RunJsonStream:
    """The run's ``interproscan.json``, one result at a time (T268).

    InterProScan 6 writes one JSON document: the release keys, then ``"results"``, an array with one object
    per distinct sequence (``sequence``, ``md5``, ``matches``, ``xref``: every identifier that carries the
    sequence), every protein of the proteome included, a protein with no match with ``"matches": []``. A
    genome-wide run writes about 4 GB of it, so the document is never loaded whole: iterating decodes one
    result object at a time with the standard library's decoder, holding one object and one read buffer in
    memory. While it reads, it counts the bytes and computes their sha256; after the iteration ``header``
    holds the document's top-level string keys (``interproscan-version``, ``interpro-version``, read
    before and after the array), ``results`` the number of objects and ``largest_result_chars`` the size of
    the largest. A document that is not that shape, truncated or not UTF-8 is a :class:`RunJsonError`.
    """

    def __init__(self, path: str | Path, chunk_bytes: int = 1 << 20) -> None:
        self.path = Path(path)
        self.chunk_bytes = max(1024, int(chunk_bytes))
        self.header: dict[str, str] = {}
        self.bytes = 0
        self.sha256: str | None = None
        self.results = 0
        self.largest_result_chars = 0

    def __iter__(self):
        import codecs

        decoder = json.JSONDecoder()
        digest = hashlib.sha256()
        text = codecs.getincrementaldecoder("utf-8")()
        self.header, self.bytes, self.results, self.largest_result_chars = {}, 0, 0, 0
        with open(self.path, "rb") as handle:
            buffer = ""
            position = 0
            ended = False

            def read_more() -> bool:
                nonlocal buffer, position, ended
                if ended:
                    return False
                data = handle.read(self.chunk_bytes)
                self.bytes += len(data)
                digest.update(data)
                try:
                    decoded = text.decode(data, final=not data)
                except UnicodeDecodeError as exc:
                    raise RunJsonError(f"{self.path} is not UTF-8 text: {exc}") from exc
                if position > len(buffer) // 2:
                    buffer, position = buffer[position:], 0
                buffer += decoded
                ended = not data
                return bool(data)

            while (found := _RESULTS_ARRAY.search(buffer)) is None:
                if not read_more():
                    raise RunJsonError(f"{self.path} holds no \"results\" array: it is not an InterProScan 6 JSON")
            self.header.update(_TOP_LEVEL_STRING.findall(buffer[: found.start()]))
            position = found.end()
            expect_item = True
            while True:
                while True:
                    while position < len(buffer) and buffer[position] in " \t\r\n":
                        position += 1
                    if position < len(buffer) or not read_more():
                        break
                if position >= len(buffer):
                    raise RunJsonError(f"{self.path} ends inside its \"results\" array: the file is truncated")
                character = buffer[position]
                if character == "]":
                    position += 1
                    break
                if not expect_item:
                    if character != ",":
                        raise RunJsonError(f"{self.path}: expected ',' or ']' between results, found {character!r}")
                    position += 1
                    expect_item = True
                    continue
                while True:
                    try:
                        item, end = decoder.raw_decode(buffer, position)
                        break
                    except json.JSONDecodeError as exc:
                        if not read_more():
                            raise RunJsonError(f"{self.path}: a result cannot be decoded: {exc}") from exc
                if not isinstance(item, dict):
                    raise RunJsonError(f"{self.path}: a result is {type(item).__name__}, not an object")
                self.results += 1
                self.largest_result_chars = max(self.largest_result_chars, end - position)
                position = end
                expect_item = False
                yield item
            while read_more():
                pass
            trailer = buffer[position:]
            if trailer.strip()[-1:] != "}":
                raise RunJsonError(f"{self.path} does not end its top-level object after the \"results\" array")
            self.header.update(_TOP_LEVEL_STRING.findall(trailer))
        self.sha256 = digest.hexdigest()
