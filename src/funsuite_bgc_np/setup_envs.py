"""Conda environments that ``funsuite setup`` creates during installation, never at run time.

AGENTS.md Mandatory Rule: everything a run needs is installed by ``funsuite setup``. Besides the
tool assets (``setup_tools.bootstrap_tool``), that means two kinds of environment, both built
here from the pinned specs in ``workflow/envs/``:

- the named tool environments of the CLI and web paths (:data:`TOOL_ENVS`): every third-party
  tool is installed in one of them, never in the root environment. The tools whose wrapper runs
  inside them (RAIChU, icsbgc; the web runner reaches RAIChU's through ``FUNSUITE_RAICHU_ENV``
  and runs Chemical Structure there), and the environments a wrapper reaches through a
  ``FUNSUITE_<TOOL>_ENV`` variable from any funsuite environment: antiSMASH, DIAMOND
  (KnownClusterBlast), BiG-SCAPE, f-BGM, the perl of ``cassis.pl`` and that of ``smips.pl``
  with Nextflow, FunBGCeX, CoreFinder, ADMET-AI and BGC-MAC/BGC-MAP, plus the helper
  environments without the funsuite package (MEME 4.11.2, the MASPR driver's runtime, the NP-Classifier
  driver's runtime, the PARAS / PARASECT driver's runtime, eggNOG-mapper's, KofamScan's, run_dbcan's, MMseqs2's, HIT-EC's, ConTP's, geneML's, Tiberius',
  Vipsania's, Helixer's and ANNEVO's (Gene Prediction, T548, T555-T557), MetaEuk's (Gene Prediction, T562), the runtime of the
  user's own DeepLoc 2.1 copy, the starfish toolkit, CHAMOIS). Each is created with
  ``conda env create`` (mamba when available), its ``<name>.post-deploy.sh`` runs inside it as
  Snakemake runs it, and the variables are stored with ``conda env config vars`` so every
  later activation sets them;
- Snakemake's own copy of every rule environment (``<repo>/.snakemake/conda/<hash>``), built with
  ``snakemake --use-conda --conda-create-envs-only`` so that a workflow run creates nothing.

Platforms. Some pinned packages have no working osx-arm64 build: MEME 4.11.2, perl < 5.24
(``smips.pl``) and antiSMASH's ``nrpys`` (its noarch build wraps a Linux wheel). On Apple silicon
those environments (``CondaEnvSpec.rosetta``) are built for osx-64 and run under Rosetta 2, the
route bioconda documents for Apple silicon, and so is Snakemake's copy of the rule environments
among them. ``egluckthaler::starfish`` has no macOS build at all: on macOS its environment comes
from ``CondaEnvSpec.macos_file``, which installs the package's pinned run requirements and whose
post-deploy script builds the tool from the commit the package recipe builds. The HIT-EC helper
environment uses the same field for a different reason (T497): on macOS it is created from
``hitec_macos.yaml``, the same pins with Apple's Accelerate as the BLAS, which scores a window several
times faster than conda-forge's default OpenBLAS torch with the same probabilities.

Linux (T658, checked in a linux/amd64 container, ``docs/linux_host.md``): every environment solves for linux-64. Two differences from macOS:
``CondaEnvSpec.linux_file`` makes ``funsuite-helixer`` come from ``helixer_linux.yaml`` (rust 1.99.1 and HDF5 1.12.1 cannot share an environment there, and HelixerPost needs a
private HDF5 root: ``helixer_linux.post-deploy.sh``), and :func:`perl_xs_build_environment` lets the post-deploy scripts of ``funsuite-cassis`` and ``funsuite-icsbgc`` compile perl modules.
Snakemake's own copy of those two rule environments cannot be given the same variables (it starts the script itself), so on Linux the rules take a twin spec with a twin script that sets
them (T662, :func:`rule_env_file`, ``cassis_linux.yaml`` and ``icsbgc_linux.yaml``); the macOS specs and every Mac's Snakemake environment hash are untouched.

Locked environments: beside a spec, ``<spec stem>.<platform>.pin.txt`` is the explicit package list (``conda list --explicit --md5``) of an
environment that passed ``funsuite setup --check-only``. Snakemake reads that file itself (``snakemake/deployment/conda.py``: the platform is conda's, so
``osx-64`` for the Rosetta environments, whose rule copies are built under ``CONDA_SUBDIR=osx-64``; the pin's bytes enter ``Env._get_hash``, and a failed
install from it falls back to the yaml with a warning), and so does :func:`ensure_tool_env`: a named environment is created with ``conda create --file`` from
the pin of its platform when one exists (a pin it cannot install stops setup, never a yaml fallback), the post-deploy script follows, and the pin is part of
:func:`spec_fingerprint`. An explicit list carries conda packages only, and Snakemake builds an environment from the pin alone, so **no spec has a ``pip:``
section**: ``<spec stem>.post-deploy.sh`` installs the PyPI packages (each ``name==version`` with the sha256 of its files, installed with pip's
``--no-deps --require-hashes``) and the funsuite package, editable, from the repository root two directories above the script, which is ``workflow/envs/`` when
:func:`run_post_deploy` runs it and ``<workdir>/.snakemake/conda/`` when Snakemake runs its copy. ``scripts/pip_pins.py`` writes and checks those lists, and
``tests/test_env_pins.py`` fails a pin beside a spec with a ``pip:`` section and a spec that is neither pinned nor listed with the reason it is not.
``scripts/linux_host/export_env_pins.sh`` writes the pins from the environments of a host, reading them only.

Python packages still come only from those specs and their post-deploy scripts: nothing here pip-installs a package itself.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .admet_ai import ADMET_AI_ENV_FILE, ADMET_AI_ENV_NAME, ADMET_AI_ENV_VAR
from .bgc_mac_map import BGC_MAC_MAP_ENV_FILE, BGC_MAC_MAP_ENV_NAME, BGC_MAC_MAP_ENV_VAR
from .bigscape import BIGSCAPE_ENV_FILE, BIGSCAPE_ENV_NAME, BIGSCAPE_ENV_VAR
from .cassis import (
    CASSIS_ENV_FILE,
    CASSIS_ENV_NAME,
    CASSIS_ENV_VAR,
    SMIPS_ENV_FILE,
    SMIPS_ENV_NAME,
    SMIPS_ENV_VAR,
)
from .baktfold import BAKTFOLD_ENV_FILE, BAKTFOLD_ENV_NAME, BAKTFOLD_ENV_VAR
from .chamois import CHAMOIS_ENV_FILE, CHAMOIS_ENV_NAME, CHAMOIS_ENV_VAR
from .corefinder import COREFINDER_ENV_FILE, COREFINDER_ENV_NAME, COREFINDER_ENV_VAR
from .defaults import HEALTH_CHECK_TIMEOUT_S, PROBE_TIMEOUT_S
from .dbcan import DBCAN_ENV_FILE, DBCAN_ENV_NAME, DBCAN_ENV_VAR
from .deeploc2 import DEEPLOC2_ENV_FILE, DEEPLOC2_ENV_NAME, DEEPLOC2_ENV_VAR
from .eggnog import EGGNOG_ENV_FILE, EGGNOG_ENV_NAME, EGGNOG_ENV_VAR
from .fbgm import FBGM_ENV_FILE, FBGM_ENV_NAME, FBGM_ENV_VAR
from .contp import CONTP_ENV_FILE, CONTP_ENV_NAME, CONTP_ENV_VAR
from .effectorp import EFFECTORP_ENV_FILE, EFFECTORP_ENV_NAME, EFFECTORP_ENV_VAR
from .localizer import LOCALIZER_ENV_FILE, LOCALIZER_ENV_NAME, LOCALIZER_ENV_VAR
from .funvfpred import FUNVFPRED_ENV_FILE, FUNVFPRED_ENV_NAME, FUNVFPRED_ENV_VAR
from .hitec import HITEC_ENV_FILE, HITEC_ENV_NAME, HITEC_ENV_VAR, HITEC_MACOS_ENV_FILE
from .funbgcex import FUNBGCEX_ENV_FILE, FUNBGCEX_ENV_NAME, FUNBGCEX_ENV_VAR
from .interproscan_native import (
    DEEPTMHMM2_ENV_FILE,
    DEEPTMHMM2_ENV_NAME,
    DEEPTMHMM2_ENV_VAR,
    NATIVE_ENV_FILE,
    NATIVE_ENV_NAME,
    NATIVE_ENV_VAR,
    SIGNALP_ENV_FILE,
    SIGNALP_ENV_NAME,
    SIGNALP_ENV_VAR,
)
from .gene_prediction.annevo import ANNEVO_ENV_FILE, ANNEVO_ENV_NAME, ANNEVO_ENV_VAR
from .gene_prediction.geneml import GENEML_ENV_FILE, GENEML_ENV_NAME, GENEML_ENV_VAR
from .gene_prediction.helixer import HELIXER_ENV_FILE, HELIXER_ENV_NAME, HELIXER_ENV_VAR, HELIXER_LINUX_ENV_FILE
from .gene_prediction.metaeuk import METAEUK_ENV_FILE, METAEUK_ENV_NAME, METAEUK_ENV_VAR
from .gene_prediction.minimap2 import MINIMAP2_ENV_FILE, MINIMAP2_ENV_NAME, MINIMAP2_ENV_VAR
from .gene_prediction.combine_evm import EVM_ENV_FILE, EVM_ENV_NAME, EVM_ENV_VAR
from .gene_prediction.combine_tsebra import TSEBRA_ENV_FILE, TSEBRA_ENV_NAME, TSEBRA_ENV_VAR
from .gene_prediction.miniprot import MINIPROT_ENV_FILE, MINIPROT_ENV_NAME, MINIPROT_ENV_VAR
from .gene_prediction.tiberius import TIBERIUS_ENV_FILE, TIBERIUS_ENV_NAME, TIBERIUS_ENV_VAR
from .gene_prediction.vipsania import VIPSANIA_ENV_FILE, VIPSANIA_ENV_NAME, VIPSANIA_ENV_VAR
from .kcb_mibig5 import KCB_ENV_FILE, KCB_ENV_NAME, KCB_ENV_VAR
from .kofamscan import KOFAMSCAN_ENV_FILE, KOFAMSCAN_ENV_NAME, KOFAMSCAN_ENV_VAR
from .maspr import MASPR_ENV_VAR
from .mibig_blast import MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, MIBIG_BLAST_ENV_VAR
from .mmseqs2 import MMSEQS2_ENV_FILE, MMSEQS2_ENV_NAME, MMSEQS2_ENV_VAR
from .mining import ANTISMASH_ENV_FILE, ANTISMASH_ENV_NAME, ANTISMASH_ENV_VAR
from .npclassifier import NPCLASSIFIER_ENV_FILE, NPCLASSIFIER_ENV_NAME, NPCLASSIFIER_ENV_VAR
from .paras import PARAS_ENV_FILE, PARAS_ENV_NAME, PARAS_ENV_VAR
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_installation, run_process
from .starfish import (
    STARFISH_ENV_VAR,
    STARFISH_TOOLKIT_ENV_FILE,
    STARFISH_TOOLKIT_ENV_NAME,
    STARFISH_TOOLKIT_MACOS_ENV_FILE,
)
from .tool_envs import conda_stored_variables, reactivation_step, tool_subprocess_env

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The variable the CASSIS wrappers read for the MEME Suite ``bin/`` (``cassis.meme_bin_dir``).
MEME_DIR_VAR = "FUNSUITE_MEME_DIR"

#: RAIChU's environment, where Chemical Structure runs (T87): the web runner, which runs in the root
#: environment, launches ``funsuite chemical-structure`` with its interpreter (``setup_tools.chemical_structure_python``).
RAICHU_ENV_FILE = "workflow/envs/raichu.yaml"
RAICHU_ENV_NAME = "funsuite-raichu"
RAICHU_ENV_VAR = "FUNSUITE_RAICHU_ENV"

#: conda platform of the ``rosetta`` environments on Apple silicon (x86-64, run by Rosetta 2).
ROSETTA_PLATFORM = "osx-64"

#: ``<spec stem>.<platform>.pin.txt`` is the explicit package list Snakemake and ``funsuite setup`` create an environment from.
PIN_SUFFIX = "pin.txt"


@dataclass(frozen=True)
class CondaEnvSpec:
    """A named conda environment ``funsuite setup`` creates from a spec in ``workflow/envs/``."""

    key: str
    file: str
    name: str
    #: ``True`` when the spec's post-deploy script installs the funsuite package (editable, from the repository root), so the tools that
    #: run in it are verified inside it with ``check_tool_health``.
    carries_funsuite: bool = True
    #: Environments reached from elsewhere (the dedicated tool environments and the helpers):
    #: the variable the wrappers read to reach the environment, and whether it names the
    #: ``bin/`` directory (``FUNSUITE_MEME_DIR``) or the prefix.
    variable: str | None = None
    variable_names_bin: bool = False
    #: Built for osx-64 on Apple silicon (Rosetta 2): a pinned package has no working
    #: osx-arm64 build.
    rosetta: bool = False
    #: The spec used instead of ``file`` on macOS: for a tool whose package has no macOS build (starfish) or whose macOS build needs
    #: another pin to run well (HIT-EC's torch, T497: Accelerate as the BLAS).
    macos_file: str | None = None
    #: The spec used instead of ``file`` on Linux, for a tool whose pins cannot all be met on linux-64 (T658): Helixer's ``rust=1.99.1``
    #: and ``hdf5=1.12.1`` exclude each other there (every rust build since 1.78 wants libzlib >= 1.3, hdf5 1.12.1 wants zlib < 1.3).
    linux_file: str | None = None
    #: The runtime of a licensed tool installed from the user's own copy (decision 40): created only when
    #: that copy is installed, so its variable is not missing where the tool is not installed.
    licensed: bool = False
    #: The member tools of InterProScan 6 run WITHOUT containers (card T656; Linux x86_64 only): created only when the install is native (``funsuite setup
    #: --interproscan-engine``), so its variable is not missing where the install runs in containers.
    native_only: bool = False

    @property
    def path(self) -> Path:
        return REPO_ROOT / self.file

    @property
    def post_deploy(self) -> Path | None:
        """``<spec>.post-deploy.sh`` next to the spec, which Snakemake also runs after creation."""
        script = self.path.with_name(f"{self.path.stem}.post-deploy.sh")
        return script if script.is_file() else None

    def variable_value(self, prefix: Path) -> str:
        return str(prefix / "bin" if self.variable_names_bin else prefix)


def for_host(spec: CondaEnvSpec, system: str = sys.platform) -> CondaEnvSpec:
    """``spec`` with the spec file this host creates it from (``macos_file`` on macOS, ``linux_file`` on Linux)."""
    if system == "darwin" and spec.macos_file:
        return replace(spec, file=spec.macos_file)
    if system.startswith("linux") and spec.linux_file:
        return replace(spec, file=spec.linux_file)
    return spec


#: The Snakemake rule environments that have a Linux twin spec (T662): ``workflow/envs/<key>`` is built from ``workflow/envs/<value>`` on Linux. Snakemake runs an environment's
#: post-deploy script itself (``sh <spec stem>.post-deploy.sh`` in the activated environment, ``snakemake/deployment/conda.py``), so the variables conda-forge's perl 5.32.1 needs
#: to compile XS modules there (:func:`perl_xs_build_environment`, which the named environments get from ``run_post_deploy``) can only come from a script of its own, and Snakemake
#: finds that script by the spec's name. The macOS specs, their scripts and every Mac's Snakemake environment hash stay as they were.
RULE_ENV_LINUX_TWINS: dict[str, str] = {
    "cassis.yaml": "cassis_linux.yaml",
    "icsbgc.yaml": "icsbgc_linux.yaml",
}


def rule_env_file(env_file: str, system: str = sys.platform) -> str:
    """The spec Snakemake builds the rule environment ``env_file`` from on ``system``: its Linux twin (:data:`RULE_ENV_LINUX_TWINS`) on Linux, ``env_file`` itself everywhere else.

    ``env_file`` is a path or a bare name (``"../envs/cassis.yaml"``, ``"cassis.yaml"``); the directory is kept, so the ``conda:`` directive of a rule
    (``conda: rule_env_file("../envs/cassis.yaml")``) and :func:`prebuild_snakemake_env` (phase 3 of ``funsuite setup``) pick the same file.
    """
    head, _, name = env_file.rpartition("/")
    twin = RULE_ENV_LINUX_TWINS.get(name) if system.startswith("linux") else None
    return env_file if twin is None else f"{head}/{twin}" if head else twin


#: Every named environment of the CLI and web paths, those reached through a variable first
#: (the helpers, then the dedicated environments of the wrapped tools), then the environments
#: whose tools run inside them. All the variables are stored at the end of phase 1.
TOOL_ENV_SPECS: tuple[CondaEnvSpec, ...] = (
    # MEME Suite 4.11.2, the one MEME of every CASSIS run (T32, T257): cassis.pl, and antiSMASH's
    # CASSIS through --executable-paths. bioconda builds it for linux-64 and osx-64, not osx-arm64.
    CondaEnvSpec(
        "meme",
        "workflow/envs/meme.yaml",
        "funsuite-meme",
        carries_funsuite=False,
        variable=MEME_DIR_VAR,
        variable_names_bin=True,
        rosetta=True,
    ),
    # The runtime of upstream's maspr_server.py, which the MASPR batch driver imports (T37, T190).
    CondaEnvSpec(
        "maspr",
        "workflow/envs/maspr.yaml",
        "funsuite-maspr",
        carries_funsuite=False,
        variable=MASPR_ENV_VAR,
    ),
    # The runtime of upstream NP-Classifier (T191): TensorFlow 2.10 and the RDKit 2021.03.5 its
    # models' fingerprints need, which the batch driver of Chemical Classification imports upstream's app.py in.
    CondaEnvSpec(
        "npclassifier",
        NPCLASSIFIER_ENV_FILE,
        NPCLASSIFIER_ENV_NAME,
        carries_funsuite=False,
        variable=NPCLASSIFIER_ENV_VAR,
    ),
    # The runtime of upstream PARAS / PARASECT (T232): scikit-learn 1.8.0 (the version the published
    # models were pickled with) on Python 3.12, hmmer, hmmer2 and muscle, which the batch driver of
    # `funsuite paras` imports upstream's parasect.api in. All three programs build natively on
    # osx-arm64, so no Rosetta.
    CondaEnvSpec(
        "paras",
        PARAS_ENV_FILE,
        PARAS_ENV_NAME,
        carries_funsuite=False,
        variable=PARAS_ENV_VAR,
    ),
    # eggNOG-mapper 3.0.0-beta6 (T271, decision 33): Python 3.12.15 and DIAMOND 2.1.24 (its own image's pair); the
    # tag's source archive is installed hash-checked by eggnog.post-deploy.sh (v3 is on neither PyPI nor bioconda).
    # BGC Annotate's eggnog_mapper annotator and `funsuite eggnog` start its emapper.py from any funsuite environment.
    # Every package has an osx-arm64 build, so no Rosetta.
    CondaEnvSpec(
        "eggnog",
        EGGNOG_ENV_FILE,
        EGGNOG_ENV_NAME,
        carries_funsuite=False,
        variable=EGGNOG_ENV_VAR,
    ),
    # KofamScan 1.3.0 (T492): bioconda's noarch kofamscan with HMMER 3.4, Ruby 3.4.8 and GNU parallel. BGC Annotate's
    # kofamscan annotator and `funsuite kofamscan` start its exec_annotation from any funsuite environment. Every package
    # has an osx-arm64 build, so no Rosetta.
    CondaEnvSpec(
        "kofamscan",
        KOFAMSCAN_ENV_FILE,
        KOFAMSCAN_ENV_NAME,
        carries_funsuite=False,
        variable=KOFAMSCAN_ENV_VAR,
    ),
    # run_dbcan 5.2.9 (T272): bioconda's dbcan with the versions its pyproject.toml pins and DIAMOND 2.2.6. BGC Annotate's
    # dbcan annotator and `funsuite cazy` start its run_dbcan from any funsuite environment. Every package has an osx-arm64
    # build (dbcan is noarch), so no Rosetta.
    CondaEnvSpec(
        "dbcan",
        DBCAN_ENV_FILE,
        DBCAN_ENV_NAME,
        carries_funsuite=False,
        variable=DBCAN_ENV_VAR,
    ),
    # The runtime of antiSMASH's own KnownClusterBlast builder (T536): python 3.11, biopython, helperlibs and python-mibig (installed
    # from its pinned commit by kcb.post-deploy.sh). `funsuite setup --tools kcb_mibig5` runs generate_knownclusterblast.py with its
    # interpreter on the MIBiG 5.0rc1 entries. No funsuite package, no database; every package is noarch or built for osx-arm64.
    CondaEnvSpec(
        "kcb",
        KCB_ENV_FILE,
        KCB_ENV_NAME,
        carries_funsuite=False,
        variable=KCB_ENV_VAR,
    ),
    # MMseqs2 18.8cc5c (T278): bioconda's mmseqs2, nothing else. BGC Annotate's p450 annotator starts its `mmseqs` from any
    # funsuite environment to group the P450s of a sample. bioconda builds it for osx-arm64, so no Rosetta.
    CondaEnvSpec(
        "mmseqs2",
        MMSEQS2_ENV_FILE,
        MMSEQS2_ENV_NAME,
        carries_funsuite=False,
        variable=MMSEQS2_ENV_VAR,
    ),
    # The runtime of the HIT-EC wrapper (T471, decision 58): python 3.12, torch 2.14.1 and pytorch-lightning 2.6.6, which the HIT-EC
    # batch driver imports upstream's model.model in. BGC Annotate's ec_predictor_hitec annotator and `funsuite hitec` run it from any
    # funsuite environment. Every package has a conda-forge build for osx-arm64, linux-64 and osx-64, so no Rosetta. On macOS the
    # environment comes from hitec_macos.yaml (T497, board decision 61): the same pins with `libblas=*=*accelerate`, because
    # conda-forge's osx-arm64 torch otherwise links OpenBLAS and scores a window about 4.7 times slower, with the same probabilities.
    CondaEnvSpec(
        "hitec",
        HITEC_ENV_FILE,
        HITEC_ENV_NAME,
        carries_funsuite=False,
        variable=HITEC_ENV_VAR,
        macos_file=HITEC_MACOS_ENV_FILE,
    ),
    # The runtime of the ConTP wrapper (T540): python 3.12, torch 2.5.1 and fair-esm 2.0.0 (PyPI, as in funsuite-deeploc2), numpy 2.1.3, which the ConTP batch
    # driver imports upstream's model/ConTP.py in. BGC Annotate's contp annotator and `funsuite contp` run it from any funsuite environment. Every package has a
    # native osx-arm64 build (torch's MPS backend is the Apple GPU), so no Rosetta.
    CondaEnvSpec(
        "contp",
        CONTP_ENV_FILE,
        CONTP_ENV_NAME,
        carries_funsuite=False,
        variable=CONTP_ENV_VAR,
    ),
    # The runtime of the EffectorP wrapper (T682, board decision 79): python 3.12 and conda-forge's OpenJDK 17, which EffectorP.py (python, standard library only)
    # and the WEKA 3.8.4 it starts need; BGC Annotate's effector_predict annotator and `funsuite effectorp` run `python EffectorP.py` with this interpreter and the
    # JVM's bin/ on PATH, from any funsuite environment. Both packages have a native osx-arm64, osx-64, linux-64 and linux-aarch64 build, so no Rosetta.
    CondaEnvSpec(
        "effectorp",
        EFFECTORP_ENV_FILE,
        EFFECTORP_ENV_NAME,
        carries_funsuite=False,
        variable=EFFECTORP_ENV_VAR,
    ),
    # The runtime of the LOCALIZER wrapper (T831): python 3.12, conda-forge's OpenJDK 17 (the WEKA 3.6.12 support vector machines), perl (the NLStradamus script the
    # distribution ships) and bioconda's EMBOSS 6.6.0, whose `pepstats` LOCALIZER starts by name; the 95 MB EMBOSS source tarball upstream ships is not built, so the
    # one launcher `funsuite setup` writes points at this environment's pepstats. BGC Annotate's host_localization annotator and `funsuite localizer` run
    # `python Scripts/LOCALIZER.py` with this interpreter and the JVM's bin/ on PATH, from any funsuite environment. Biopython is deliberately absent (see the spec).
    # Every package has a native osx-arm64, osx-64 and linux-64 build, so no Rosetta.
    CondaEnvSpec(
        "localizer",
        LOCALIZER_ENV_FILE,
        LOCALIZER_ENV_NAME,
        carries_funsuite=False,
        variable=LOCALIZER_ENV_VAR,
    ),
    # The runtime of the FunVFPred wrapper (T683, board decision 79): python 3.12, conda-forge's CPU PyTorch 2.7.0, scikit-learn 1.6.1, numpy 2.0.2 and the rest of the authors'
    # Docker image's versions, and TAPE (tape-proteins 0.5, PyPI only, installed hash-checked by funvfpred.post-deploy.sh): the batch driver imports upstream's predict_virulence.py in
    # it. BGC Annotate's funvfpred annotator and `funsuite funvfpred` run it from any funsuite environment. Every package has a conda-forge build for osx-arm64 and linux-64 (and
    # linux-aarch64), so no Rosetta.
    CondaEnvSpec(
        "funvfpred",
        FUNVFPRED_ENV_FILE,
        FUNVFPRED_ENV_NAME,
        carries_funsuite=False,
        variable=FUNVFPRED_ENV_VAR,
    ),
    # The runtime of the Baktfold wrapper (T287 split (a)): Baktfold 0.4.0 with pholdlib 0.1.2 (ProstT5), Foldseek 10.941cd33, CPU PyTorch 2.14.1 and transformers 5.22.2 on python 3.13, all from
    # bioconda and conda-forge (no pip, so the explicit list is pinned). `funsuite baktfold` runs `baktfold proteins-predict --cpu` and `baktfold proteins-compare` as their own processes from
    # any funsuite environment, offline, on the database and weights `funsuite setup --tools baktfold` installs. Every package has a native osx-arm64 build, so no Rosetta.
    CondaEnvSpec(
        "baktfold",
        BAKTFOLD_ENV_FILE,
        BAKTFOLD_ENV_NAME,
        carries_funsuite=False,
        variable=BAKTFOLD_ENV_VAR,
    ),
    # The runtime of the geneML wrapper (T548, Gene Prediction): geneML 1.3.2 (GPL-3.0, run only as its own process) on conda-forge's
    # TensorFlow 2.21.0 CPU build, python 3.13; its wheel and trained model are installed hash-checked by geneml.post-deploy.sh. Gene Prediction's
    # geneML runner (T549) starts its `geneml` command from any funsuite environment. Every package has a native osx-arm64 and linux-64
    # build, so no Rosetta; there is no Intel-macOS TensorFlow (osx-64), so the environment is not created there.
    CondaEnvSpec(
        "geneml",
        GENEML_ENV_FILE,
        GENEML_ENV_NAME,
        carries_funsuite=False,
        variable=GENEML_ENV_VAR,
    ),
    # The runtime of the Tiberius wrapper (T548, Gene Prediction): Tiberius v2.0.9 (MIT) on conda-forge's TensorFlow 2.19.1 CPU build,
    # python 3.12; the tag's archive, bricks2marble and hidten are installed hash-checked by tiberius.post-deploy.sh, the `fungi` weights by
    # `funsuite setup --tools tiberius` into third_party/tiberius. Gene Prediction's Tiberius runner (T550) starts it from any funsuite environment.
    # Native osx-arm64 and linux-64 builds, so no Rosetta; no Intel-macOS TensorFlow (osx-64).
    CondaEnvSpec(
        "tiberius",
        TIBERIUS_ENV_FILE,
        TIBERIUS_ENV_NAME,
        carries_funsuite=False,
        variable=TIBERIUS_ENV_VAR,
    ),
    # The runtime of the Vipsania wrapper (T555, Gene Prediction): Vipsania 1.1.0 (MIT) on conda-forge's TensorFlow 2.19.1 CPU build, python 3.12;
    # its wheel, bricks2marble and hidten are installed hash-checked by vipsania.post-deploy.sh, the `fh1kg88z` weights by `funsuite setup --tools vipsania`
    # into third_party/vipsania. Gene Prediction's Vipsania runner starts it from any funsuite environment. Native osx-arm64 and linux-64 builds, so no Rosetta;
    # no Intel-macOS TensorFlow (osx-64).
    CondaEnvSpec(
        "vipsania",
        VIPSANIA_ENV_FILE,
        VIPSANIA_ENV_NAME,
        carries_funsuite=False,
        variable=VIPSANIA_ENV_VAR,
    ),
    # The runtime of the Helixer wrapper (T556, Gene Prediction): Helixer v0.3.7 and HelixerPost v0.3.0 (GPL-3.0, run only as their own processes) on
    # conda-forge's TensorFlow 2.15.0 CPU build and HDF5 1.12.1 (the newest hdf5-sys 0.8.1 accepts), python 3.10, with rustc and cargo to build HelixerPost; Helixer, GeenuFF,
    # dustdas, tensorflow-addons, keras-layer-normalization and SQLAlchemy 1.3.22 are installed hash-checked and HelixerPost is built from its checked archive and a pinned
    # Cargo.lock by helixer.post-deploy.sh. Gene Prediction's Helixer runner starts `Helixer.py` from any funsuite environment. Native osx-arm64 and linux-64 builds, so no Rosetta;
    # no Intel-macOS TensorFlow (osx-64).
    CondaEnvSpec(
        "helixer",
        HELIXER_ENV_FILE,
        HELIXER_ENV_NAME,
        carries_funsuite=False,
        variable=HELIXER_ENV_VAR,
        linux_file=HELIXER_LINUX_ENV_FILE,
    ),
    # The runtime of the ANNEVO wrapper (T557, Gene Prediction): ANNEVO v2.3.2 (ANNEVO Non-Commercial License v1.0, installed by default after a printed notice; opt out with
    # `funsuite setup --skip annevo`) on conda-forge's CPU pytorch 2.1.0, python 3.10; no post-deploy script (ANNEVO is not a package: its pinned files are fetched into
    # third_party/annevo by `funsuite setup --tools annevo`). Gene Prediction's ANNEVO runner starts it from any funsuite environment. Native osx-arm64 and linux-64 builds, so no Rosetta.
    CondaEnvSpec(
        "annevo",
        ANNEVO_ENV_FILE,
        ANNEVO_ENV_NAME,
        carries_funsuite=False,
        variable=ANNEVO_ENV_VAR,
    ),
    # The runtime of Gene Prediction's protein search (T562, U28: the latest MetaEuk): bioconda's `metaeuk` 7.bba0d80 (GPL-3.0, run only as its own
    # process) and nothing else; no funsuite package and no database. `funsuite setup --tools gene_evidence` runs its `createdb` over the
    # light set and the OrthoDB partition, and Gene Prediction's MetaEuk search (T563) starts its modules (`predictexons`, `reduceredundancy`, `unitesetstofasta`, `groupstoacc`). Every platform has a bioconda build
    # (linux-64, linux-aarch64, osx-64, osx-arm64), so no Rosetta.
    CondaEnvSpec(
        "metaeuk",
        METAEUK_ENV_FILE,
        METAEUK_ENV_NAME,
        carries_funsuite=False,
        variable=METAEUK_ENV_VAR,
    ),
    # The tools of Gene Prediction's host-model placement and validation (T564, U14): minimap2 2.31 (MIT) places the input sequence on the host assembly
    # and GenomeTools 1.6.6 checks the lifted models' GFF3 (`gt gff3validator`), both from bioconda, run only as their own processes. No funsuite
    # package, no database. Every platform has bioconda builds (linux-64, linux-aarch64, osx-64, osx-arm64), so no Rosetta.
    CondaEnvSpec(
        "minimap2",
        MINIMAP2_ENV_FILE,
        MINIMAP2_ENV_NAME,
        carries_funsuite=False,
        variable=MINIMAP2_ENV_VAR,
    ),
    # The runtime of Gene Prediction's protein-to-genome alignment (T558): miniprot 0.18 (r281; MIT) from bioconda and nothing else, run only as its own process by `funsuite miniprot`
    # (and the strategy `combined`, T559). No funsuite package and no database. Every platform has a bioconda build (linux-64, linux-aarch64, osx-64, osx-arm64), so no Rosetta.
    CondaEnvSpec(
        "miniprot",
        MINIPROT_ENV_FILE,
        MINIPROT_ENV_NAME,
        carries_funsuite=False,
        variable=MINIPROT_ENV_VAR,
    ),
    # The consensus tools of Gene Prediction's strategies (T559): TSEBRA 1.1.2.5 (Artistic-2.0; the strategy `combined`, the default) and EVidenceModeler 2.1.0 (BSD-3-Clause; `combined_evm`), each from
    # bioconda alone, run only as their own processes. No funsuite package and no database. TSEBRA is noarch; EVidenceModeler has builds for linux-64, osx-64 and osx-arm64, so no Rosetta.
    CondaEnvSpec(
        "tsebra",
        TSEBRA_ENV_FILE,
        TSEBRA_ENV_NAME,
        carries_funsuite=False,
        variable=TSEBRA_ENV_VAR,
    ),
    CondaEnvSpec(
        "evm",
        EVM_ENV_FILE,
        EVM_ENV_NAME,
        carries_funsuite=False,
        variable=EVM_ENV_VAR,
    ),
    # The member tools of InterProScan 6.0.3.0 without containers (T656, the user's decision of 2026-11-02 for the EBC workstation): HMMER 3.3, HMMER 2.3.2,
    # EPA-ng, BLAST+ rpsblast 2.15.0, pftools 3.2.12, Python 3.12, OpenJDK 17 ... from conda, and the files upstream's Dockerfiles download (cath-resolve-hits,
    # RpsbProc, fingerPRINTScan, sfld_postprocess, ncoils, idrpred, Apache Groovy 4.0.27), pinned by interproscan_native.post-deploy.sh. Created only for a native
    # install, on Linux x86_64 (several of those files are Linux x86-64 executables).
    CondaEnvSpec(
        "interproscan_native",
        NATIVE_ENV_FILE,
        NATIVE_ENV_NAME,
        carries_funsuite=False,
        variable=NATIVE_ENV_VAR,
        native_only=True,
    ),
    # The runtime of SignalP 6 (fast) for the native install: the pip lines of the SignalP image (torch 1.13.1, numpy 1.21.6, matplotlib 3.5.3, tqdm 4.67.1) on
    # Python 3.8, from conda-forge. The SignalP program itself is the user's own licensed copy (decision 40) and is never in it. Created only for a native
    # install whose SignalP copy is installed.
    CondaEnvSpec(
        "interproscan_signalp",
        SIGNALP_ENV_FILE,
        SIGNALP_ENV_NAME,
        carries_funsuite=False,
        variable=SIGNALP_ENV_VAR,
        native_only=True,
    ),
    # The runtime of DeepTMHMM2 for the native install (T657): torch 2.10.0 (conda-forge's CPU build), numpy, pandas, Biopython, Lightning and the rest the image
    # interpro/deeptmhmm2:0.1.0-ffccb76 holds, from conda-forge; fair-esm 2.0.0, the package at its pinned commit, its checkpoints and ESM-2 650M by the post-deploy
    # script, each pinned by size and sha256, and a `dtm2` launcher. DeepTMHMM2 is free for academic use, not a licensed tool: created for every native install.
    CondaEnvSpec(
        "interproscan_deeptmhmm2",
        DEEPTMHMM2_ENV_FILE,
        DEEPTMHMM2_ENV_NAME,
        carries_funsuite=False,
        variable=DEEPTMHMM2_ENV_VAR,
        native_only=True,
    ),
    # The runtime of the user's own DeepLoc 2.1 copy (T293, decision 40): torch 2.5.1, fair-esm 2.0.0 and
    # pytorch-lightning 2.4.0, which the DeepLoc 2.1 batch driver imports upstream's DeepLoc2.deeploc2 in.
    # Every package has an osx-arm64 build, so no Rosetta. Licensed: created only when the copy is installed.
    CondaEnvSpec(
        "deeploc2",
        DEEPLOC2_ENV_FILE,
        DEEPLOC2_ENV_NAME,
        carries_funsuite=False,
        variable=DEEPLOC2_ENV_VAR,
        licensed=True,
    ),
    # egluckthaler::starfish 1.1.0 with metaeuk, hmmsearch and bedtools (T79). The package
    # is built for linux-64 only; on macOS the recipe is replayed from the same commit, with
    # osx-64 builds of its pinned requirements.
    CondaEnvSpec(
        "starfish_toolkit",
        STARFISH_TOOLKIT_ENV_FILE,
        STARFISH_TOOLKIT_ENV_NAME,
        carries_funsuite=False,
        variable=STARFISH_ENV_VAR,
        rosetta=True,
        macos_file=STARFISH_TOOLKIT_MACOS_ENV_FILE,
    ),
    # CHAMOIS 0.2.2 (T51): bioconda's noarch package with its model and Pfam HMMs. The
    # wrapper runs `chamois predict` from this bin/ and reads its AnnData output with this
    # interpreter; FunSuite never imports chamois (GPL-3.0-or-later), so no funsuite package.
    CondaEnvSpec(
        "chamois",
        CHAMOIS_ENV_FILE,
        CHAMOIS_ENV_NAME,
        carries_funsuite=False,
        variable=CHAMOIS_ENV_VAR,
    ),
    # The dedicated environments of the tools the root environment no longer carries; each
    # also serves its Snakemake rule and carries the funsuite package. bioconda's nrpys
    # (antiSMASH's NRPS/PKS predictor) has no osx-arm64 build; its noarch one wraps a Linux wheel.
    CondaEnvSpec(
        "antismash",
        ANTISMASH_ENV_FILE,
        ANTISMASH_ENV_NAME,
        variable=ANTISMASH_ENV_VAR,
        rosetta=True,
    ),
    CondaEnvSpec(
        "mibig_blast", MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, variable=MIBIG_BLAST_ENV_VAR
    ),
    CondaEnvSpec("bigscape", BIGSCAPE_ENV_FILE, BIGSCAPE_ENV_NAME, variable=BIGSCAPE_ENV_VAR),
    CondaEnvSpec("fbgm", FBGM_ENV_FILE, FBGM_ENV_NAME, variable=FBGM_ENV_VAR),
    # The perl of cassis.pl (>= 5.30) and that of smips.pl (< 5.24, conda-forge builds it for
    # linux-64 and osx-64) with Nextflow: two environments the wrappers launch programs from.
    CondaEnvSpec("cassis", CASSIS_ENV_FILE, CASSIS_ENV_NAME, variable=CASSIS_ENV_VAR),
    CondaEnvSpec("smips", SMIPS_ENV_FILE, SMIPS_ENV_NAME, variable=SMIPS_ENV_VAR, rosetta=True),
    # Three tools the wrappers already ran in a subprocess (T86): the FunBGCeX launcher and the
    # CoreFinder driver with the environment's interpreter, ADMET-AI's `admet_predict`.
    CondaEnvSpec("funbgcex", FUNBGCEX_ENV_FILE, FUNBGCEX_ENV_NAME, variable=FUNBGCEX_ENV_VAR),
    CondaEnvSpec(
        "corefinder", COREFINDER_ENV_FILE, COREFINDER_ENV_NAME, variable=COREFINDER_ENV_VAR
    ),
    CondaEnvSpec("admet_ai", ADMET_AI_ENV_FILE, ADMET_AI_ENV_NAME, variable=ADMET_AI_ENV_VAR),
    # BGC-MAC / BGC-MAP (T85): Chemical Structure and Chemical Classification run their batch driver with this interpreter, so
    # torch stays out of the root environment and of funsuite-raichu.
    CondaEnvSpec(
        "bgc_mac_map", BGC_MAC_MAP_ENV_FILE, BGC_MAC_MAP_ENV_NAME, variable=BGC_MAC_MAP_ENV_VAR
    ),
    # RAIChU runs inside its environment (imported in-process by Chemical Structure); the variable lets the
    # web runner launch `funsuite chemical-structure` there from the root environment (T87).
    CondaEnvSpec("raichu", RAICHU_ENV_FILE, RAICHU_ENV_NAME, variable=RAICHU_ENV_VAR),
    CondaEnvSpec("icsbgc", "workflow/envs/icsbgc.yaml", "funsuite-icsbgc"),
)
#: :data:`TOOL_ENV_SPECS` by key, each with the spec file this host creates it from.
TOOL_ENVS: dict[str, CondaEnvSpec] = {spec.key: for_host(spec) for spec in TOOL_ENV_SPECS}

def managed_variables() -> tuple[str, ...]:
    """Every variable ``funsuite setup`` stores in the funsuite environments (:data:`TOOL_ENV_SPECS`)."""
    return tuple(spec.variable for spec in TOOL_ENV_SPECS if spec.variable)


def missing_env_variables(environ: Mapping[str, str] | None = None) -> dict[str, list[str]]:
    """The managed variables this process lacks, split by why.

    ``stored_not_set``: ``funsuite setup`` stored them in the running conda environment (its
    ``conda-meta/state``) but the shell was activated before that: conda sets stored variables on
    activation only, so the environment must be deactivated and activated again.
    ``not_stored``: nothing stored them here, so setup has not run in this environment. Every
    tool that needs one fails its pre-flight (nothing is looked up elsewhere). The variable of a licensed
    tool's environment (``CondaEnvSpec.licensed``, decision 40) is listed only when it was stored: setup
    creates that environment only for a user who installed their own copy of the tool; so are the variables of the
    environments of a native InterProScan install (``CondaEnvSpec.native_only``, T656), created only for that install.
    """
    env = os.environ if environ is None else environ
    stored = conda_stored_variables()
    licensed = {spec.variable for spec in TOOL_ENV_SPECS if spec.licensed or spec.native_only}
    missing: dict[str, list[str]] = {"stored_not_set": [], "not_stored": []}
    for name in managed_variables():
        if not env.get(name):
            if name in stored:
                missing["stored_not_set"].append(name)
            elif name not in licensed:
                missing["not_stored"].append(name)
    return missing


def env_variables_warning(environ: Mapping[str, str] | None = None) -> str | None:
    """One line naming the managed variables this process lacks and the exact remedy, or ``None``.

    Printed by ``funsuite view`` at startup, reported by ``GET /api/health`` and shown by the web
    launcher, because a server started from a shell that predates ``funsuite setup`` reports its
    tools as missing although setup finished with every tool ready.
    """
    missing = missing_env_variables(environ)
    step = reactivation_step()
    if missing["stored_not_set"]:
        names = ", ".join(missing["stored_not_set"])
        return (
            f"{len(missing['stored_not_set'])} variable(s) that 'funsuite setup' stored in this conda "
            f"environment are not set in this shell ({names}): the shell was activated before setup "
            "stored them (conda sets stored variables on activation only, and 'conda activate' of the "
            f"environment that is already active changes nothing), so the tools that need them fail "
            f"their pre-flight. Run '{step}' and start the command again; do not run setup again."
        )
    if missing["not_stored"]:
        names = ", ".join(missing["not_stored"])
        return (
            f"{len(missing['not_stored'])} variable(s) that 'funsuite setup' stores are neither set nor "
            f"stored in this conda environment ({names}), so the tools that need them fail their "
            f"pre-flight. Run 'funsuite setup' from this environment, then '{step}' and start the "
            "command again."
        )
    return None


#: Marker of the JSON lines the in-environment health probe prints, one per tool named.
_HEALTH_MARKER = "FUNSUITE_HEALTH "
_HEALTH_PROBE = (
    "import json, sys\n"
    "from funsuite_bgc_np.setup_tools import check_tool_health\n"
    "for tool in sys.argv[1:]:\n"
    f"    print({_HEALTH_MARKER!r} + json.dumps(check_tool_health(tool)), flush=True)\n"
)

#: One throwaway rule whose only purpose is its ``conda:`` directive. Snakemake names a rule
#: environment after the conda prefix directory and the contents of the env file and its
#: post-deploy script (``snakemake.deployment.conda.Env._get_hash``), not after the Snakefile,
#: so the environment built from this rule is the one the real rule uses.
_PREBUILD_SNAKEFILE = """\
rule funsuite_setup_rule_env:
    output:
        {marker!r},
    conda:
        {env_file!r}
    shell:
        "touch {{output}}"
"""


# ---------------------------------------------------------------------------
# conda itself
# ---------------------------------------------------------------------------


def conda_executable() -> str | None:
    """The ``conda`` of the running installation (``$CONDA_EXE``), else the one on PATH."""
    exe = os.environ.get("CONDA_EXE")
    if exe and Path(exe).is_file():
        return exe
    return shutil.which("conda")


def env_creator() -> str | None:
    """``mamba`` when available (the README installs with it), else ``conda``."""
    return shutil.which("mamba") or conda_executable()


def conda_env_prefixes() -> dict[str, Path]:
    """Name -> prefix of every environment conda knows (``conda env list --json``)."""
    conda = conda_executable()
    if conda is None:
        return {}
    # A plain subprocess.run is enough for this probe and the two below (T117): each is one
    # program that answers and exits (conda itself, sysctl, /usr/bin/arch running /usr/bin/true)
    # and starts no worker that could outlive the timeout, so no process group needs killing.
    try:
        proc = subprocess.run(
            [conda, "env", "list", "--json"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
            timeout=PROBE_TIMEOUT_S,
        )
        envs = json.loads(proc.stdout).get("envs", []) if proc.returncode == 0 else []
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        return {}
    return {Path(prefix).name: Path(prefix) for prefix in envs}


def find_env_prefix(spec: CondaEnvSpec, prefixes: Mapping[str, Path] | None = None) -> Path | None:
    """Prefix of the named environment ``spec``, or ``None`` when it does not exist."""
    prefix = (conda_env_prefixes() if prefixes is None else prefixes).get(spec.name)
    return prefix if prefix is not None and (prefix / "conda-meta").is_dir() else None


def running_in(spec: CondaEnvSpec) -> bool:
    """True when this interpreter belongs to the named environment ``spec``."""
    return Path(sys.prefix).name == spec.name


# ---------------------------------------------------------------------------
# Platforms: osx-64 environments on Apple silicon
# ---------------------------------------------------------------------------


def apple_silicon() -> bool:
    """True on an Apple silicon Mac, also from an x86-64 interpreter running under Rosetta 2."""
    if sys.platform != "darwin":
        return False
    if platform.machine() == "arm64":
        return True
    try:
        proc = subprocess.run(
            ["sysctl", "-n", "hw.optional.arm64"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
            timeout=PROBE_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.stdout.strip() == "1"


def build_platform(spec: CondaEnvSpec) -> str | None:
    """The conda platform ``spec`` is built for when it is not the host's: ``osx-64`` for a
    ``rosetta`` environment on Apple silicon, else ``None``."""
    return ROSETTA_PLATFORM if spec.rosetta and apple_silicon() else None


def native_subdir(system: str = sys.platform, machine: str | None = None) -> str:
    """The conda platform (subdir) of this host, as ``conda info`` reports it: ``CONDA_SUBDIR`` when set, else ``osx-arm64`` / ``osx-64`` (an
    Apple silicon Mac whose interpreter runs under Rosetta 2 included), ``linux-64`` or ``linux-aarch64``. It names the pin of a spec (T450)."""
    if override := os.environ.get("CONDA_SUBDIR"):
        return override
    machine = (machine or platform.machine()).lower()
    if system == "darwin":
        return "osx-arm64" if apple_silicon() else "osx-64"
    if system.startswith("linux"):
        return "linux-aarch64" if machine in ("aarch64", "arm64") else "linux-64"
    return f"{system}-{machine}"


def target_subdir(spec: CondaEnvSpec) -> str:
    """The conda platform ``spec``'s environment is built for here: ``osx-64`` for a Rosetta environment on Apple silicon, else the host's."""
    return build_platform(spec) or native_subdir()


def pin_file(spec: CondaEnvSpec) -> Path | None:
    """``<spec stem>.<platform>.pin.txt`` beside the spec for the platform it is built for here (the file Snakemake looks for), or ``None``."""
    path = spec.path.with_name(f"{spec.path.stem}.{target_subdir(spec)}.{PIN_SUFFIX}")
    return path if path.is_file() else None


def pin_packages(pin: Path) -> frozenset[str]:
    """The ``<url>#<md5>`` lines of an explicit pin: what ``conda list --explicit --md5`` wrote, without its comments and ``@EXPLICIT``."""
    lines = (line.strip() for line in pin.read_text(encoding="utf-8").splitlines())
    return frozenset(line for line in lines if line and not line.startswith("#") and line != "@EXPLICIT")


def installed_packages(prefix: Path) -> frozenset[str]:
    """The conda packages installed in ``prefix`` as explicit-list lines (``<url>#<md5>``, from ``conda-meta``): the pip packages have no record there,
    exactly as ``conda list --explicit`` leaves them out. A record without a url or md5 (a package linked from a local file) is left out."""
    found: set[str] = set()
    for record in sorted((prefix / "conda-meta").glob("*.json")):
        try:
            data = json.loads(record.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("url") and data.get("md5"):
            found.add(f"{data['url']}#{data['md5']}")
    return frozenset(found)


def rosetta_problem() -> str | None:
    """``None`` when Rosetta 2 runs x86-64 programs here, else how to install it."""
    try:
        proc = subprocess.run(
            ["/usr/bin/arch", "-x86_64", "/usr/bin/true"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=PROBE_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired):
        proc = None
    if proc is not None and proc.returncode == 0:
        return None
    return (
        "Rosetta 2 is not installed: on Apple silicon this environment is built for osx-64 "
        "because a pinned package has no osx-arm64 build. Install it with "
        "'softwareupdate --install-rosetta --agree-to-license', then rerun 'funsuite setup'."
    )


def env_platform(prefix: Path) -> str | None:
    """The platform the packages of the environment ``prefix`` were built for (its
    ``conda-meta`` records), or ``None`` when it holds only noarch packages."""
    for record in sorted((prefix / "conda-meta").glob("*.json")):
        try:
            subdir = json.loads(record.read_text(encoding="utf-8")).get("subdir")
        except (OSError, ValueError, AttributeError):
            continue
        if subdir and subdir != "noarch":
            return subdir
    return None


def rule_env_spec(env_file: str) -> CondaEnvSpec | None:
    """The named environment built from the same ``workflow/envs/`` spec as a rule environment."""
    return next((spec for spec in TOOL_ENVS.values() if Path(spec.file).name == env_file), None)


# ---------------------------------------------------------------------------
# Which spec an environment was built from
# ---------------------------------------------------------------------------


def spec_fingerprint(spec: CondaEnvSpec, *, with_pin: bool = True) -> str:
    """sha256 of what the spec and its post-deploy script install: a change to either means the
    environment is rebuilt. The spec counts as parsed (name, channels, dependencies) and the
    script without its comment lines, so the notes both files carry can change freely.

    The pin of the spec's platform (T450) counts byte for byte when there is one; a spec with no pin has the fingerprint it always had, so adding pins
    rebuilds only the environments they describe. ``with_pin=False`` is the fingerprint the spec had before its pin (:func:`_rebuild_reason`)."""
    import yaml

    data = yaml.safe_load(spec.path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8"))
    if spec.post_deploy is not None:
        lines = spec.post_deploy.read_text(encoding="utf-8").splitlines()
        code = [line for line in lines if not line.lstrip().startswith("#")]
        digest.update("\n".join(code).encode("utf-8"))
    if with_pin and (pin := pin_file(spec)) is not None:
        digest.update(b"\npin:" + hashlib.sha256(pin.read_bytes()).hexdigest().encode("ascii"))
    return digest.hexdigest()


def fingerprint_file(prefix: Path) -> Path:
    """Where ``funsuite setup`` records the :func:`spec_fingerprint` an environment was built from."""
    return prefix / "share" / "funsuite" / "env-spec.sha256"


def _rebuild_reason(spec: CondaEnvSpec, prefix: Path, target: str | None) -> str | None:
    """Why the existing environment ``prefix`` cannot be reused for ``spec``, or ``None``.

    An environment without a recorded fingerprint (created before ``funsuite setup`` recorded
    one, or by hand) is reused and adopted.
    """
    built_for = env_platform(prefix) if target is not None else None
    if built_for not in (None, target):
        return (
            f"was built for {built_for}, but on Apple silicon {spec.file} is built for {target} "
            "(Rosetta 2)"
        )
    try:
        recorded = fingerprint_file(prefix).read_text(encoding="utf-8").split()
    except OSError:
        return None
    if recorded and recorded[0] != spec_fingerprint(spec):
        if _is_the_pinned_environment(spec, prefix, recorded[0]):
            return None
        return f"was created from an earlier version of {spec.file} (or of its post-deploy script)"
    return None


def _is_the_pinned_environment(spec: CondaEnvSpec, prefix: Path, recorded: str) -> bool:
    """True when the only thing that changed since ``prefix`` was built is that the spec gained a pin and the environment already holds exactly the
    packages of that pin (T450): it is reused and its fingerprint recorded again, instead of being rebuilt to the same state. The pins of a host come
    from its own environments (``scripts/linux_host/export_env_pins.sh``), so on that host this keeps the first ``funsuite setup`` after the release
    from re-creating environments that are already the pinned ones. Any other difference (a changed spec or script, another package) rebuilds."""
    pin = pin_file(spec)
    if pin is None or recorded != spec_fingerprint(spec, with_pin=False):
        return False
    return installed_packages(prefix) == pin_packages(pin)


def _record_fingerprint(spec: CondaEnvSpec, prefix: Path) -> None:
    path = fingerprint_file(prefix)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{spec_fingerprint(spec)}  {spec.file}\n", encoding="utf-8")


def _activated(prefix: Path, command: Sequence[str]) -> list[str]:
    """``command`` run in ``prefix`` activated exactly as a user activates it.

    ``conda activate`` sets what a plain ``PATH`` prefix misses: the ``activate.d`` scripts
    (``JAVA_HOME`` of openjdk, which Nextflow needs) and the variables stored with
    ``conda env config vars``. ``conda activate`` swaps the new ``bin/`` into the PATH slot of
    the environment it replaces, which on some shells sits after ``/usr/bin`` (the system perl
    then wins), so the prefix's ``bin/`` is put first explicitly afterwards. ``conda run`` is
    not used: it does not put an osx-64 prefix's ``bin/`` first under Rosetta (T80).
    """
    conda = conda_executable()
    if conda is None:
        raise RuntimeError(
            "conda not found ($CONDA_EXE unset and no conda on PATH): 'funsuite setup' must run "
            "from a conda installation (see docs/installation.md)."
        )
    script = (
        'eval "$("$1" shell.bash hook)" && conda activate "$2" '
        '&& export PATH="$CONDA_PREFIX/bin:$PATH" && shift 2 && exec "$@"'
    )
    return ["bash", "-c", script, "funsuite-setup", conda, str(prefix), *command]


def conda_prefix_first(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """A copy of the environment whose PATH starts with the active environment's ``bin/``.

    Snakemake activates a rule environment with ``source <conda>/bin/activate <env>``, which
    swaps the env's ``bin/`` into the PATH slot of the active one. With that slot first, the
    rule environment's binaries win over the system ones (``/usr/bin/perl`` in the post-deploy
    scripts), as they do in a shell set up by ``conda init``.
    """
    env = dict(os.environ if base is None else base)
    prefix = env.get("CONDA_PREFIX")
    if prefix:
        bin_dir = str(Path(prefix) / "bin")
        rest = [part for part in env.get("PATH", "").split(os.pathsep) if part and part != bin_dir]
        env["PATH"] = os.pathsep.join([bin_dir, *rest])
    return env


# ---------------------------------------------------------------------------
# Running installation commands with their output in a log
# ---------------------------------------------------------------------------


def _log_file(reporter: PipelineReporter | None, stem: str) -> Path | None:
    return reporter.run_dir / f"{stem}.log" if reporter is not None else None


def _tail(text: str, lines: int = 15) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def run_logged(
    command: Sequence[str],
    *,
    log_file: Path | None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> None:
    """Run an installation command, its output kept in ``log_file`` (or captured).

    Raises ``RuntimeError`` naming the command, its exit code and the last lines of its output,
    or, past the fixed installation limit (``INSTALL_TIMEOUT_S``), that it was stopped (T88).
    """
    what = f"'{' '.join(command[:4])} ...'"
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("a", encoding="utf-8") as handle:
            handle.write("$ " + " ".join(command) + "\n")
            handle.flush()
            try:
                proc = run_installation(
                    command, what=what, cwd=cwd, env=env, stdout=handle, stderr=subprocess.STDOUT, check=False
                )
            except OSError as exc:
                raise RuntimeError(f"cannot run {command[0]}: {exc}") from exc
        if proc.returncode:
            output = log_file.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(
                f"'{' '.join(command[:4])} ...' exited with {proc.returncode} "
                f"(full log: {log_file}):\n{_tail(output)}"
            )
        return
    try:
        proc = run_installation(command, what=what, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise RuntimeError(f"cannot run {command[0]}: {exc}") from exc
    if proc.returncode:
        raise RuntimeError(
            f"'{' '.join(command[:4])} ...' exited with {proc.returncode}:\n"
            f"{_tail((proc.stdout or '') + (proc.stderr or ''))}"
        )


# ---------------------------------------------------------------------------
# Named tool environments
# ---------------------------------------------------------------------------


@contextmanager
def perl_xs_build_environment(prefix: Path, system: str = sys.platform) -> Iterator[dict[str, str]]:
    """The two variables that let ``cpanm`` compile perl XS modules in the environment ``prefix`` on Linux; ``{}`` elsewhere (T658).

    The perl 5.32.1 of ``cassis.yaml`` and ``icsbgc.yaml`` (the bioperl packages pin it) fails to compile ``List::Util`` and ``Sys::CpuAffinity`` there,
    twice over (found building the environments in a linux/amd64 container):

    * its ``Config.pm`` finds conda's compiler root in ``$CC``, else ``$PREFIX``, else the directory of ``$_`` (the path of the last command, which bash
      exports and dash, the ``/bin/sh`` of Debian and Ubuntu that runs the ``#!/bin/sh`` post-deploy scripts, does not); with none of the three it
      passes ``--sysroot=/x86_64-conda-linux-gnu/sysroot`` (``fatal error: sys/types.h: No such file or directory``): ``PREFIX`` names the environment;
    * its ``perl.h`` includes ``<xlocale.h>``, which glibc dropped in 2.26 and conda-forge's sysroot (2.34) no longer has
      (``fatal error: xlocale.h: No such file or directory``): a header that includes ``<locale.h>``, in a directory on ``CPATH`` (which gcc reads), is the usual fix.

    The directory lives only while the script runs and nothing it compiled refers to it. macOS has the header and runs the scripts with a ``sh`` that
    exports ``$_``, so nothing is set there and the macOS environments are built exactly as before.
    """
    if not system.startswith("linux"):
        yield {}
        return
    with tempfile.TemporaryDirectory(prefix="funsuite-headers-") as shim:
        (Path(shim) / "xlocale.h").write_text("#include <locale.h>\n", encoding="utf-8")
        existing = os.environ.get("CPATH")
        yield {"PREFIX": str(prefix), "CPATH": f"{shim}{os.pathsep}{existing}" if existing else shim}


def run_post_deploy(spec: CondaEnvSpec, prefix: Path, log_file: Path | None) -> None:
    """Run ``spec``'s post-deploy script inside ``prefix``, as Snakemake does after creating it
    (the shebang's interpreter, else ``sh``). The scripts are pinned and idempotent."""
    script = spec.post_deploy
    if script is None:
        return
    text = script.read_text(encoding="utf-8")
    first = text.splitlines()[:1]
    interpreter = first[0][2:].strip() if first and first[0].startswith("#!") else "sh"
    # Only a script that compiles perl modules (cpanm) gets the variables above: the others (pip, cargo, make) must run exactly as they did.
    with perl_xs_build_environment(prefix) if "cpanm" in text else nullcontext({}) as extra:
        run_logged(
            _activated(prefix, [*interpreter.split(), str(script)]),
            log_file=log_file,
            cwd=script.parent,
            env={**os.environ, **extra} if extra else None,
        )


def _record_subdir(prefix: Path, target: str) -> None:
    """Keep later installs into ``prefix`` on ``target``: the ``subdir`` line of its own
    ``.condarc``, which bioconda's ``conda config --env --set subdir osx-64`` writes. The file
    is written directly: ``conda config --file`` seeds a new file with the base channels."""
    condarc = prefix / ".condarc"
    text = condarc.read_text(encoding="utf-8") if condarc.is_file() else ""
    if not any(line.startswith("subdir:") for line in text.splitlines()):
        condarc.write_text(f"{text}subdir: {target}\n", encoding="utf-8")


def _relative(path: Path) -> Path:
    """``path`` relative to the repository for a message (itself when it is elsewhere)."""
    return path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path


def _remove_env(spec: CondaEnvSpec) -> None:
    conda = conda_executable()
    if conda is not None:
        run_installation(
            [conda, "env", "remove", "--yes", "--name", spec.name],
            what=f"Removing conda env '{spec.name}'",
            capture_output=True,
            check=False,
        )


def ensure_tool_env(spec: CondaEnvSpec, reporter: PipelineReporter | None = None) -> Path:
    """Create the named environment ``spec`` unless it exists, then run its post-deploy script.

    A new environment is created from the pin of its platform when the spec has one (:func:`pin_file`: ``conda create --file``, as Snakemake does; if that
    fails, from the spec, said in the output), else from the spec with ``env create``. An existing environment is reused; its post-deploy script runs again, so an environment
    created by hand without it is completed. It is rebuilt instead when it cannot be what the
    spec describes: it was created from another version of the spec or of its post-deploy
    script (:func:`spec_fingerprint`, recorded in the environment after every successful
    run; the one exception is an environment that differs from the spec only in that the spec
    gained a pin it already matches package for package, which is kept: :func:`_is_the_pinned_environment`), or, on Apple silicon, built for another platform than a ``rosetta`` environment's
    osx-64 (``CONDA_SUBDIR``, also recorded in its ``.condarc`` as bioconda advises). A
    post-deploy failure removes an environment created by this call, so a rerun starts clean.
    """
    log_file = _log_file(reporter, f"env-{spec.name}")
    target = build_platform(spec)
    if target is not None and (problem := rosetta_problem()):
        raise RuntimeError(problem)
    prefix = find_env_prefix(spec)
    if prefix is not None and (reason := _rebuild_reason(spec, prefix, target)):
        _say(reporter, f"conda env '{spec.name}' {reason}: rebuilding it")
        _remove_env(spec)
        prefix = None
    created = False
    if prefix is None:
        creator = env_creator()
        if creator is None:
            raise RuntimeError(
                "neither mamba nor conda was found: 'funsuite setup' creates the tool "
                "environments with them (see docs/installation.md)."
            )
        platform_note = f" for {target} (Rosetta 2)" if target else ""
        create_env = {**os.environ, "CONDA_SUBDIR": target} if target else None
        pin = pin_file(spec)
        pinned = False
        if pin is not None:
            _say(
                reporter,
                f"Creating conda env '{spec.name}' from its pinned packages {_relative(pin)}{platform_note} (log: {log_file or 'captured'})",
            )
            try:
                # Like Snakemake: `conda create --file <explicit list>` (no solver, the packages as the pin names them); the post-deploy script follows as for any spec.
                run_logged(
                    [conda_executable() or creator, "create", "--yes", "--name", spec.name, "--file", str(pin)],
                    log_file=log_file,
                    cwd=REPO_ROOT,
                    env=create_env,
                )
                pinned = True
            except RuntimeError as exc:
                _remove_env(spec)  # nothing of a partly installed environment stays
                why = next((line.strip() for line in reversed(str(exc).splitlines()) if line.strip()), "no message")
                # The user, 2026-11-07 (board decision 84): a pin that cannot be installed stops setup. Solving the
                # environment from the yaml instead would give this host an environment that is not the locked one.
                raise RuntimeError(
                    f"conda env '{spec.name}' could not be created from its pin {_relative(pin)} ({why}). "
                    f"Setup does not solve it from {spec.file} instead: that would not be the locked environment. "
                    "Write a new pin from a host where the environment passes 'funsuite setup --check-only' "
                    "(conda list -n <env> --explicit --md5, or scripts/linux_host/export_env_pins.sh on Linux; docs/linux_host.md section 4.11)."
                ) from exc
        if not pinned:
            _say(
                reporter,
                f"Creating conda env '{spec.name}' from {spec.file}{platform_note} "
                f"(log: {log_file or 'captured'})",
            )
            run_logged(
                [creator, "env", "create", "--yes", "--name", spec.name, "--file", str(spec.path)],
                log_file=log_file,
                cwd=REPO_ROOT,
                env=create_env,
            )
        prefix = find_env_prefix(spec)
        if prefix is None:
            raise RuntimeError(f"{creator} reported success but conda does not list '{spec.name}'.")
        created = True
        if target is not None:
            _record_subdir(prefix, target)
    else:
        _say(reporter, f"Reusing conda env '{spec.name}' ({prefix})")
    if spec.post_deploy is not None:
        _say(reporter, f"Running {_relative(spec.post_deploy)} in '{spec.name}'")
        try:
            run_post_deploy(spec, prefix, log_file)
        except RuntimeError:
            if created:
                _remove_env(spec)
            raise
    _record_fingerprint(spec, prefix)
    return prefix


def store_env_variables(
    prefix: Path, variables: Mapping[str, str], reporter: PipelineReporter | None = None
) -> None:
    """Record ``variables`` in ``prefix`` (``conda env config vars set``): every later
    ``conda activate`` / ``conda run`` of it sets them, so no manual ``export`` is needed."""
    if not variables:
        return
    conda = conda_executable()
    if conda is None:
        raise RuntimeError("conda not found: cannot store the helper variables in the environments.")
    pairs = [f"{key}={value}" for key, value in sorted(variables.items())]
    run_logged(
        [conda, "env", "config", "vars", "set", "--prefix", str(prefix), *pairs],
        log_file=_log_file(reporter, "env-variables"),
    )
    if reporter is not None:
        # The caller prints one summary for every environment; the log keeps each one.
        reporter.record(reporter.initialization_log, f"Stored {', '.join(pairs)} in {prefix}")


def check_tool_health_in_env(tool: str, spec: CondaEnvSpec) -> dict[str, Any]:
    """``check_tool_health(tool)`` evaluated inside the named environment ``spec``.

    The environment is activated (its perl, Nextflow, ``JAVA_HOME`` and stored variables), and
    the current variables are passed on, so the helper variables set by ``funsuite setup`` in
    this process reach the check. A missing environment or a failing probe is not ready.
    """
    prefix = find_env_prefix(spec)
    if prefix is None:
        return _not_ready(
            tool,
            f"conda env '{spec.name}' does not exist: 'funsuite setup' creates it from {spec.file}.",
        )
    # Through run_process (T117): the check runs under bash and conda's activation and starts each
    # binary's `--version`, so past the limit the whole process group dies with the probe.
    try:
        proc = run_process(
            _activated(prefix, ["python", "-c", _HEALTH_PROBE, tool]),
            limit=TimeLimit.probe(f"the health check of {tool} in conda env '{spec.name}'", HEALTH_CHECK_TIMEOUT_S),
            capture_output=True,
            text=True,
        )
    except (OSError, RuntimeError) as exc:  # RuntimeError: no conda, or ToolTimeoutError
        return _not_ready(tool, f"cannot run the check inside conda env '{spec.name}': {exc}")
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(_HEALTH_MARKER):
            try:
                health = json.loads(line[len(_HEALTH_MARKER) :])
            except ValueError:
                break
            health["environment"] = spec.name
            return health
    return _not_ready(
        tool,
        f"the check inside conda env '{spec.name}' failed (exit {proc.returncode}); recreate it "
        f"from {spec.file}:\n{_tail(proc.stderr or proc.stdout)}",
    )


def check_tools_health_with(python: Path, tools: Sequence[str]) -> dict[str, dict[str, Any]]:
    """``check_tool_health`` of each of ``tools`` evaluated by the interpreter ``python``, in one
    subprocess: with the funsuite package, the Python packages and the assets that interpreter
    sees, as a step it runs would see them (T87: the web runner's Chemical Structure in ``funsuite-raichu``).

    The probe runs with ``python``'s ``bin/`` first on ``PATH`` and without ``PYTHONPATH``
    (:func:`tool_envs.tool_subprocess_env`), like the tool commands; the current variables (the
    other ``FUNSUITE_<TOOL>_ENV``) are passed on. A missing interpreter, a probe that cannot run
    or a tool it did not report is not ready, with the reason; nothing is skipped. Each result
    records the interpreter as ``interpreter``.
    """
    if not python.is_file():
        return {
            tool: _not_ready(
                tool,
                f"interpreter {python} does not exist: the environment is missing or incomplete.",
            )
            for tool in tools
        }
    # Through run_process (T117), as in check_tool_health_in_env: the probe starts each tool's
    # binaries, so its process group dies with it past the limit.
    try:
        proc = run_process(
            [str(python), "-c", _HEALTH_PROBE, *tools],
            limit=TimeLimit.probe(f"the health check with {python}", HEALTH_CHECK_TIMEOUT_S),
            capture_output=True,
            text=True,
            env=tool_subprocess_env(python.parent),
        )
    except (OSError, ToolTimeoutError) as exc:
        return {tool: _not_ready(tool, f"cannot run the check with {python}: {exc}") for tool in tools}
    reported = [
        line[len(_HEALTH_MARKER) :]
        for line in proc.stdout.splitlines()
        if line.startswith(_HEALTH_MARKER)
    ]
    healths: dict[str, dict[str, Any]] = {}
    for tool, raw in zip(tools, reported, strict=False):
        try:
            health = json.loads(raw)
        except ValueError:
            break
        health["interpreter"] = str(python)
        healths[tool] = health
    failure = (
        f"the check with {python} failed (exit {proc.returncode}):\n"
        f"{_tail(proc.stderr or proc.stdout)}"
    )
    return {tool: healths.get(tool) or _not_ready(tool, failure) for tool in tools}


def _not_ready(tool: str, error: str) -> dict[str, Any]:
    return {
        "name": tool,
        "ready": False,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [error],
    }


# ---------------------------------------------------------------------------
# Snakemake rule environments
# ---------------------------------------------------------------------------


def prebuild_snakemake_env(env_file: str, reporter: PipelineReporter | None = None) -> None:
    """Build Snakemake's copy of the rule environment ``workflow/envs/<env_file>`` now.

    ``snakemake --use-conda`` creates rule environments (and runs their post-deploy scripts)
    before the ``onstart`` pre-flight, so they have to exist before the first run. They are
    built under ``<repo>/.snakemake/conda``, where a run from the repository root with the
    default ``--conda-prefix`` finds them (docs/snakemake.md: run Snakemake from the repository root).
    A rule environment whose named twin is a ``rosetta`` environment is built for osx-64 on
    Apple silicon too (``CONDA_SUBDIR``, which conda and mamba read when Snakemake runs them);
    Snakemake names it after the spec's contents only, so the run reuses it as built.
    ``env_file`` names the environment the rules use; on Linux the cassis and icsbgc ones are built
    from their Linux twin (:func:`rule_env_file`), the file the rules resolve to on that host.
    """
    snakemake = shutil.which("snakemake")
    if snakemake is None:
        raise RuntimeError(
            "snakemake not found on PATH: it comes with environment.yml (snakemake-minimal)."
        )
    host_file = rule_env_file(env_file)
    spec = REPO_ROOT / "workflow" / "envs" / host_file
    if not spec.is_file():
        raise RuntimeError(f"rule environment spec {spec} does not exist.")
    env = conda_prefix_first()
    twin = rule_env_spec(env_file)
    target = build_platform(twin) if twin is not None else None
    if target is not None:
        if problem := rosetta_problem():
            raise RuntimeError(problem)
        env["CONDA_SUBDIR"] = target
        _say(reporter, f"Building workflow/envs/{env_file} for {target} (Rosetta 2)")
    if host_file != env_file:
        _say(reporter, f"Building workflow/envs/{host_file}, the Linux twin of {env_file} (its post-deploy script sets what perl needs to compile there)")
    pin = spec.with_name(f"{spec.stem}.{target or native_subdir()}.{PIN_SUFFIX}")
    if pin.is_file():
        _say(reporter, f"Snakemake creates it from its pinned packages {pin.name} (the file it looks for beside the spec)")
    with tempfile.TemporaryDirectory(prefix="funsuite-setup-") as tmp:
        snakefile = Path(tmp) / "Snakefile"
        snakefile.write_text(
            _PREBUILD_SNAKEFILE.format(marker=str(Path(tmp) / "built"), env_file=str(spec)),
            encoding="utf-8",
        )
        run_logged(
            [
                snakemake,
                "--snakefile",
                str(snakefile),
                "--directory",
                str(REPO_ROOT),
                "--use-conda",
                "--conda-create-envs-only",
                "--cores",
                "1",
            ],
            log_file=_log_file(reporter, "snakemake-envs"),
            cwd=REPO_ROOT,
            env=env,
        )


def _say(reporter: PipelineReporter | None, message: str) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")
