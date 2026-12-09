"""Comprehensive dependency verification and automated setup for FunSuite-BGC-NP.

Rule:
All downloads and configurations must occur during installation and NOT during initialization.
At initialization/runtime, tools are only verified; no network downloads occur.

``funsuite setup`` (:func:`setup_all_tools`) is the installation. It follows the dependency graph
in :data:`SETUP_STEPS` and runs four phases: the named conda environments the tools run in
(``setup_envs.TOOL_ENVS``), the tool assets in dependency order (``bootstrap_tool``), Snakemake's
copy of every rule environment, and a verification of every tool in the environment it runs in.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shlex
import shutil
import sys
import textwrap
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cassis import (
    CASSIS_ENV_FILE,
    CASSIS_ENV_NAME,
    CASSIS_ENV_VAR,
    MEME_DIR_VAR,
    MEME_ENV_FILE,
    MEME_ENV_NAME,
    MEME_SUPPORTED_VERSION,
    SMIPS_ENV_FILE,
    SMIPS_ENV_NAME,
    SMIPS_ENV_VAR,
    SMIPS_PERL_MAX_VERSION,
    SMIPS_APPLICATIONS,
    SMIPS_PERL_MODULES,
    bootstrap_cassis,
    check_cassis_perl_modules,
    find_meme_binaries,
    meme_suite_version_problems,
    meme_suite_versions,
    perl_env_hint,
    perl_executable,
    retired_cassis_dir_problem,
    smips_pl_compile_error,
    upstream_cassis_dir,
    upstream_cassis_meme_script,
    upstream_cassis_script,
    upstream_smips_dir,
    upstream_smips_script,
)
from .corefinder import (
    bootstrap_corefinder,
    corefinder_assets_dir,
    corefinder_env_hint,
    corefinder_package_status,
    corefinder_python,
    missing_esm_files,
    missing_model_files,
    transformers_pin_error,
)
from .fbgm import (
    bootstrap_fbgm,
    fbgm_asset_problems,
    fbgm_package_status,
    fbgm_packages_problem,
)
from .funbgcex import (
    FUNBGCEX_DATA_FILES,
    check_funbgcex_assets,
    funbgcex_binaries,
    funbgcex_binaries_problem,
    funbgcex_env_hint,
    funbgcex_package_problem,
    funbgcex_package_status,
    funbgcex_python,
)
from .deeploc2 import bootstrap_deeploc2, check_deeploc2_health, esm1b_problems
from .icsbgc import bootstrap_icsbgc, check_icsbgc_assets, flank_pfam_problem, icsbgc_assets_dir
from .interproscan import (
    bootstrap_interproscan,
    check_interproscan,
    check_interproscan_health,
    find_interproscan,
    interproscan_deep_problems,
    interproscan_install_record,
    licensed_member_settings,
    resolve_install_engine,
)
from .interproscan_native import EXECUTION_NATIVE, install_execution
from .licensed_tools import (
    BASIS_CHOSEN,
    BASIS_DECLINED,
    LICENSED_TOOLS,
    NOT_CHOSEN,
    PACKAGES,
    LicensedPackageError,
    LicensedUse,
    install_or_verify,
    installed_problems,
    is_installed,
    licensed_use,
    not_chosen_note,
    package_root,
    package_variable,
    record_choice,
    resolve_source,
    source_from,
)
from .maspr import bootstrap_maspr, check_maspr_health
from .npclassifier import bootstrap_npclassifier, check_npclassifier_health
from .baktfold import baktfold_deep_problems, bootstrap_baktfold, check_baktfold_health
from .baktfold_labels import bootstrap_baktfold_labels, check_baktfold_labels_health
from .baktfold_labels import deep_problems as baktfold_labels_deep_problems
from .hitec import bootstrap_hitec, check_hitec_health
from .effectorp import bootstrap_effectorp, check_effectorp_health, effectorp_deep_problems
from .localizer import bootstrap_localizer, check_localizer_health, localizer_deep_problems
from .funvfpred import bootstrap_funvfpred, check_funvfpred_health, funvfpred_deep_problems
from .contp import bootstrap_contp, check_contp_health
from .gene_prediction.annevo import (
    annevo_deep_problems,
    annevo_opted_out,
    bootstrap_annevo,
    check_annevo_health,
    clear_opt_out,
    record_opt_out,
)
from .gene_prediction.geneml import bootstrap_geneml, check_geneml_health, geneml_deep_problems
from .gene_prediction.helixer import bootstrap_helixer, check_helixer_health, helixer_deep_problems
from .gene_prediction.tiberius import bootstrap_tiberius, check_tiberius_health, tiberius_deep_problems
from .gene_prediction.vipsania import bootstrap_vipsania, check_vipsania_health, vipsania_deep_problems
from .gene_prediction.evidence_sets import (
    bootstrap_gene_evidence,
    bootstrap_orthodb_pezizomycotina,
    check_gene_evidence_health,
    check_orthodb_health,
    evidence_deep_problems,
    orthodb_deep_problems,
)
from .gene_prediction.combine_evm import check_evm_health
from .gene_prediction.combine_tsebra import check_tsebra_health
from .gene_prediction.metaeuk import check_metaeuk_health
from .gene_prediction.minimap2 import check_minimap2_health
from .gene_prediction.miniprot import check_miniprot_health
from .busco_lineages import deep_problems as busco_lineages_deep_problems
from .paras import PARAS_DEFAULT_MODEL, bootstrap_paras, check_paras_health
from .phibase_db import phibase_deep_problems
from .phobius import check_phobius_health
from .signalp6 import check_signalp6_health
from .targetp import bootstrap_targetp, check_targetp_health
from .mining import (
    REQUIRED_ANTISMASH_DATABASES,
    antismash_binaries_problem,
    antismash_database_dir,
    antismash_meme_binaries,
    antismash_meme_problems,
    antismash_profile,
    antismash_python,
    antismash_runs_cassis,
    check_antismash_databases,
    check_nrpys_import,
    find_antismash_binaries,
    setup_antismash,
)
from . import toolchain
from .defaults import PROBE_TIMEOUT_S
from .pipeline_steps import BGC_ANNOTATE, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, GENE_PREDICTION
from .reporting import PipelineReporter, TimeLimit, ToolTimeoutError, run_process
from .setup_envs import (
    RAICHU_ENV_FILE,
    RAICHU_ENV_NAME,
    RAICHU_ENV_VAR,
    TOOL_ENVS,
    CondaEnvSpec,
    check_tool_health_in_env,
    check_tools_health_with,
    conda_env_prefixes,
    ensure_tool_env,
    find_env_prefix,
    missing_env_variables,
    prebuild_snakemake_env,
    rule_env_file,
    running_in,
    store_env_variables,
)
from .starfish import (
    REQUIRED_STARFISH_ASSETS,
    REQUIRED_STARFISH_BINARIES,
    STARFISH_ENV_VAR,
    STARFISH_TOOLKIT_VERSIONS,
    STARFISH_VERSION_PROBES,
    bootstrap_starfish,
    check_starfish_assets,
    find_starfish_binaries,
    get_starfish_db_dir,
    starfish_binaries_problem,
)
from .tool_assets import asset_root_hint
from .tool_envs import (
    conda_stored_variables,
    env_bin_dir,
    env_python,
    is_current_interpreter,
    reactivation_clause,
    reactivation_step,
    unset_variable_note,
)

# ---------------------------------------------------------------------------
# Readiness gates (AGENTS.md Mandatory Rule: a missing binary, package or model
# weight is a pre-flight failure, never a silent fallback).
# ---------------------------------------------------------------------------

#: Binaries a tool cannot run without. Each is recorded in ``status["binaries"]``
#: and a missing one sets ``ready=False``.
REQUIRED_BINARIES: dict[str, tuple[str, ...]] = {
    "cassis": ("perl", "meme", "fimo"),
    "smips": ("perl", "nextflow"),
}

#: Binaries recorded for information only; their absence never changes readiness.
OPTIONAL_BINARIES: dict[str, tuple[str, ...]] = {
    "icsbgc": ("hmmpress",),
}

_BINARY_INSTALL_HINTS: dict[str, str] = {
    "meme": (
        f"the MEME Suite {MEME_SUPPORTED_VERSION} ({MEME_ENV_FILE}, conda env '{MEME_ENV_NAME}'; "
        f"set {MEME_DIR_VAR} to its bin/)"
    ),
    "fimo": (
        f"the MEME Suite {MEME_SUPPORTED_VERSION} ({MEME_ENV_FILE}, conda env '{MEME_ENV_NAME}'; "
        f"set {MEME_DIR_VAR} to its bin/)"
    ),
    "perl": (
        "perl >= 5.30 with the cassis.pl modules (workflow/envs/cassis.yaml + cassis.post-deploy.sh, "
        "conda env 'funsuite-cassis', reached through FUNSUITE_CASSIS_ENV)"
    ),
    "nextflow": (
        "Nextflow >= 25.10.4 on Java 17, which runs the InterProScan 6 pipeline (nextflow 26.04.3 + "
        "openjdk 17 in workflow/envs/smips.yaml, conda env 'funsuite-smips', reached through "
        "FUNSUITE_SMIPS_ENV)"
    ),
}

#: Root environment spec (repository root): ``funsuite setup`` runs in it, and every tool
#: without its own ``SetupStep.env`` gets its Python packages from it.
ROOT_ENV_FILE = "environment.yml"
ROOT_ENV_NAME = "funsuite-bgc-np"


# ---------------------------------------------------------------------------
# Installation plan: what `funsuite setup` installs, in which order, and where each tool runs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SetupStep:
    """One tool of ``funsuite setup``.

    ``requires``: tools whose installation must succeed first, because this tool's installation
    or runtime reads what they install; a failure there blocks this tool. ``after``: tools
    installed first when both are selected, because this one reuses a download of theirs instead
    of fetching its own; not a requirement. ``env``: the ``setup_envs.TOOL_ENVS`` environment
    the tool runs, and is verified, in (``None``: the root environment). ``helpers``: the
    environments its runtime reaches through a variable from the environment it runs in: the
    tool's own dedicated environment (antiSMASH, DIAMOND, BiG-SCAPE, f-BGM) or a helper such as
    MEME. ``rule_envs``: the ``workflow/envs/`` specs of the Snakemake rules that run it.
    ``licensed``: a tool installed only from the user's own licensed copy (decision 40,
    :mod:`~funsuite_bgc_np.licensed_tools`) and only when the user chose it at ``funsuite setup`` (T668, decision 77); one the user did not
    choose is "not chosen at setup", which no run needs, and its environment and assets are not set up.
    ``explicit_only`` (T287, the user's decision of 2026-11-12): a tool that a plain ``funsuite setup`` (and a plain ``--check-only``) leaves out: it is planned, installed and audited
    only when ``--tools`` names it, or when a tool that is named ``requires`` it. For a tool no pipeline step needs yet (:func:`explicit_only_tools`).
    """

    tool: str
    requires: tuple[str, ...] = ()
    after: tuple[str, ...] = ()
    env: str | None = None
    helpers: tuple[str, ...] = ()
    rule_envs: tuple[str, ...] = ()
    licensed: bool = False
    explicit_only: bool = False


#: Every tool ``funsuite setup`` installs. Where ``requires`` / ``after`` leave the order free,
#: this order is the installation order (:func:`setup_plan`).
SETUP_STEPS: tuple[SetupStep, ...] = (
    # download-antismash-databases fetches the pressed Pfam-A.hmm and the KnownClusterBlast
    # MIBiG data that the next tools read, into the database root outside every environment.
    # antiSMASH, DIAMOND, BiG-SCAPE and f-BGM each live in their own environment, which the
    # wrappers reach through its FUNSUITE_<TOOL>_ENV variable from any funsuite environment.
    # Its default profile (`full`, T258) runs antiSMASH's CASSIS with the one MEME Suite 4.11.2
    # (T257), given through --executable-paths: the MEME env is one of its helpers.
    SetupStep("antismash", helpers=("antismash", "meme"), rule_envs=("antismash.yaml",)),
    # The MIBiG search reads antiSMASH's newest KnownClusterBlast data, which since T536 must be the MIBiG 5.0rc1 build of the
    # `kcb_mibig5` step (its pre-flight refuses antiSMASH's own 4.0 by default): when both are selected (every default setup) that
    # step is installed first (`after`); `--tools mibig_blast` alone does not build it and is reported not ready until it is.
    SetupStep(
        "mibig_blast",
        requires=("antismash",),
        after=("kcb_mibig5",),
        helpers=("mibig_blast",),
        rule_envs=("mibig_blast.yaml",),
    ),
    # The KnownClusterBlast data of MIBiG 5.0rc1 (T536): antiSMASH's own generate_knownclusterblast.py (pinned commit) run in its
    # helper environment funsuite-kcb (FUNSUITE_KCB_ENV, python-mibig at its pinned commit) on the 5.0rc1 entries, with the
    # GenBank files of MIBiG 4.0 and NCBI nuccore, and proteins.dmnd made by the DIAMOND of funsuite-antismash. It installs
    # <antiSMASH databases>/knownclusterblast/5.0 (FUNSUITE_ANTISMASH_DIR) beside antiSMASH's own 4.0, which antiSMASH, the MIBiG
    # search and the label rule then read as the newest. It requires antismash (the database root and the DIAMOND) and fetches the
    # nuccore records of the entries MIBiG 4.0 has no GenBank file for (at most 3 requests a second): setup only.
    SetupStep("kcb_mibig5", requires=("antismash",), helpers=("kcb", "antismash")),
    SetupStep("bigscape", requires=("antismash",), helpers=("bigscape",), rule_envs=("bigscape.yaml",)),
    SetupStep("fbgm", helpers=("fbgm",), rule_envs=("fbgm.yaml",)),
    # The FunBGCeX launcher and the CoreFinder driver run with their environment's interpreter
    # (FUNSUITE_FUNBGCEX_ENV / FUNSUITE_COREFINDER_ENV), so both run, and are verified, from any
    # funsuite environment (T86).
    SetupStep("funbgcex", helpers=("funbgcex",), rule_envs=("funbgcex.yaml",)),
    SetupStep("corefinder", helpers=("corefinder",), rule_envs=("corefinder.yaml",)),
    # cassis.pl and smips.pl only need their perl (and SMIPS Nextflow), which the wrappers reach
    # through FUNSUITE_CASSIS_ENV / FUNSUITE_SMIPS_ENV: both run, and are verified, from any
    # funsuite environment, as the web runner and the Snakemake gate run them.
    SetupStep("cassis", helpers=("cassis", "meme"), rule_envs=("cassis.yaml",)),
    # cassis.pl delimits every PF05141 anchor (T36), so the CASSIS clone, its perl and MEME are
    # icsbgc inputs. PF05141.hmm is cut from antiSMASH's Pfam-A.hmm, else fetched from InterPro. The
    # flanking genes of a delimited locus are flagged from upstream's own Pfam-A search (T309), which
    # reads the pressed Pfam-A.hmm download-antismash-databases puts in the antiSMASH databases.
    SetupStep(
        "icsbgc",
        requires=("cassis", "antismash"),
        env="icsbgc",
        helpers=("cassis", "meme"),
        rule_envs=("icsbgc.yaml",),
    ),
    # InterProScan 6.0.3.0 (T255): every free member's data and images, and the licensed members whose
    # copy the user installed (SignalP 6 fast, T293, and Phobius 1.01, T306: installed first when selected together, so that
    # licensed.conf names them), with upstream's fixed bin/treegrafter.py (commit 3c7942b, sha256-pinned) in place of
    # the release's, which assigns no PANTHER subfamily (T326, T343). Nextflow and its Java come from funsuite-smips (FUNSUITE_SMIPS_ENV). BGC Annotate runs
    # InterProScan on the BGC proteins and SMIPS on that run (decision 41, T316) from the root env's bgc_annotate rule, so
    # neither has a Snakemake rule env of its own any more (the rules `interproscan` and `smips_mining` went with T316).
    # Without containers (T656, Linux x86_64: the default there): the member tools of upstream's Dockerfiles are conda environments, created by phase 1 only for a native
    # install (`--interproscan-engine`); SignalP 6's runtime is a helper of the licensed `signalp6` step, created only when that copy is installed.
    SetupStep("interproscan", after=("signalp6", "phobius"), helpers=("smips", "interproscan_native", "interproscan_deeptmhmm2")),
    SetupStep("smips", requires=("interproscan",), helpers=("smips",)),
    SetupStep("starfish", helpers=("starfish_toolkit",), rule_envs=("starfish.yaml",)),
    # Chemical Structure runs in the raichu rule env, Chemical Classification in bgc_mac_map.yaml. The web runner runs Chemical Structure
    # in funsuite-raichu too, through FUNSUITE_RAICHU_ENV (T87), and checks all three Chemical Structure tools
    # with that environment's interpreter. stachelhaus_nn downloads one file of the MASPR
    # repository (T72) and needs nothing of the `maspr` step. BGC-MAC/BGC-MAP runs in its own env through
    # FUNSUITE_BGC_MAC_MAP_ENV (T85): its batch driver. BGC-MAP is a Chemical Structure tool; BGC-MAC is opt-in in Chemical Classification since
    # decision 55 (T455: `--bgc-mac`, the web never runs it). Opt-in governs running, never installing: setup installs
    # and verifies the shared env and assets either way.
    SetupStep("stachelhaus_nn", rule_envs=("raichu.yaml",)),
    SetupStep("raichu", env="raichu", rule_envs=("raichu.yaml",)),
    SetupStep(
        "bgc_mac_map", helpers=("bgc_mac_map",), rule_envs=("raichu.yaml", "bgc_mac_map.yaml")
    ),
    # MASPR reads the ESM-2 650M files that bgc_mac_map puts in the torch hub cache.
    SetupStep("maspr", after=("bgc_mac_map",), helpers=("maspr",), rule_envs=("raichu.yaml",)),
    # NP-Classifier (T191): upstream's classifier runs in the helper environment
    # funsuite-npclassifier (FUNSUITE_NPCLASSIFIER_ENV) from any funsuite environment, from the
    # clone and the three Zenodo models setup installs in third_party/npclassifier; the Chemical Classification
    # rule (bgc_mac_map.yaml) only launches its driver.
    SetupStep("npclassifier", helpers=("npclassifier",), rule_envs=("bgc_mac_map.yaml",)),
    # PARAS / PARASECT (T232): upstream's A-domain predictors run in the helper environment
    # funsuite-paras (FUNSUITE_PARAS_ENV) from any funsuite environment, on the four Zenodo models
    # (and their metadata file) setup installs in third_party/paras. Chemical Structure calls them unless told not to
    # (`--no-paras`, `chemical_structure.paras.enabled: false`; on by default since T453, opt-in at T243): its rule runs in
    # raichu.yaml and only launches the driver. Turning it off governs running, never installing: setup installs and verifies it.
    SetupStep("paras", helpers=("paras",), rule_envs=("raichu.yaml",)),
    SetupStep("classyfire", rule_envs=("bgc_mac_map.yaml",)),
    # CHAMOIS (T51) runs from FUNSUITE_CHAMOIS_ENV, from any funsuite environment (the Chemical Classification
    # rule runs in bgc_mac_map.yaml); its model and HMMs ship inside the conda package. It is
    # opt-in at run time (T101) but still installed and verified offline here: opt-in governs
    # running, never installing (nothing is configured at run time).
    SetupStep("chamois", helpers=("chamois",), rule_envs=("bgc_mac_map.yaml",)),
    # `admet_predict` comes from FUNSUITE_ADMET_AI_ENV (T86).
    SetupStep("admet_ai", helpers=("admet_ai",), rule_envs=("admet_ai.yaml",)),
    # Deep-PK (T91) is a web service: nothing to install; the Bioactivity & Properties rule env is admet_ai.yaml.
    # It is opt-in at run time (T95) but still set up and verified offline here: `funsuite setup`
    # never contacts the service, and opt-in governs running, never installing.
    SetupStep("deeppk", rule_envs=("admet_ai.yaml",)),
    # Licensed tools from the user's own copies (T293, decision 40), used only when the user chooses them (T668, decision 77: setup asks, or
    # `--licensed`) and gives the files (`--licensed-package <tool>=<dir>`, FUNSUITE_<TOOL>_PACKAGE or the prompt), else reported
    # "not chosen at setup". SignalP 6 (fast) has no env: InterProScan 6.0.3.0 runs it in its
    # own container, from the licensed.conf the `interproscan` step writes (T255). DeepLoc 2.1 runs in
    # funsuite-deeploc2 (FUNSUITE_DEEPLOC2_ENV) with ESM-1b in torch's hub cache; no Snakemake rule runs either
    # yet (T275 wires DeepLoc 2.1).
    SetupStep("signalp6", licensed=True, helpers=("interproscan_signalp",)),
    # Phobius 1.01 (T306, decision 77): like SignalP 6 it has no env and no Snakemake rule: InterProScan runs it, in its own image
    # (container route) or on the host with /usr/bin/perl (native route), from the licensed.conf the `interproscan` step writes.
    SetupStep("phobius", licensed=True),
    SetupStep("deeploc2", helpers=("deeploc2",), licensed=True),
    # TargetP 2.0 (T681, decision 79): DTU's program, run as its own process by BGC Annotate's `localization` annotator (`targetp -fasta ... -org non-pl`);
    # no env, no helper, no Snakemake rule of its own and no download: the user's extracted copy is installed like the other licensed tools.
    SetupStep("targetp", licensed=True),
    # BGC Annotate's transcription-factor annotator (T276): the known regulators of the PI's pack, pinned UniProtKB entries
    # downloaded from UniSave and made into a DIAMOND database with the DIAMOND of funsuite-mibig-blast
    # (FUNSUITE_MIBIG_BLAST_ENV, its helper), in third_party/tf_known_regulators (FUNSUITE_TF_KNOWN_REGULATORS_DIR). The
    # bgc_annotate rule runs in the root environment and reaches DIAMOND the same way.
    SetupStep("tf_known_regulators", helpers=("mibig_blast",)),
    # BGC Annotate's characterized-reference annotator (T270): MIBiG 5.0rc1 (a pre-release; its fungal entries, T491), MITE 1.32,
    # Swiss-Prot Fungi 2026_03 and FunBGCs, each pinned by sha256, downloaded and made into one DIAMOND database per source (and a
    # benchmark copy without the gold set's leakage proteins and their >= 95 % neighbours) with the DIAMOND of
    # funsuite-mibig-blast (FUNSUITE_MIBIG_BLAST_ENV, its helper), in third_party/refhits (FUNSUITE_REFHITS_DIR). It requires
    # the taxdump tool: the MIBiG fungal scope (NCBI taxid 4751 in the lineage of the entry's taxon) is resolved with the pinned
    # NCBI Taxonomy at build time, so setup installs taxdump first (a run reads only the finished databases and their manifest).
    # The build also fetches, from NCBI's E-utilities, the nuccore records of the few dozen MIBiG entries that MIBiG 4.0's
    # protein FASTA does not cover (at most 3 requests a second).
    SetupStep("refhits", requires=("taxdump",), helpers=("mibig_blast",)),
    # BGC Annotate's eggNOG-mapper annotator (T271, decision 33): eggNOG-mapper 3.0.0-beta6 in its helper environment
    # funsuite-eggnog (FUNSUITE_EGGNOG_ENV), and the eggNOG 7 data (about 46 GB) its own download_eggnog_data.py fetches
    # into third_party/eggnog (FUNSUITE_EGGNOG_DIR), each file checked against its pinned size and sha256, then derives from them the
    # Fungi-only DIAMOND database eggNOG-mapper searches (T594: about 3 minutes; an installation made before T594 gets only
    # that step) and deletes the whole protein database it was derived from (23 GB that no run reads: about 27 GB stay installed).
    # The bgc_annotate rule runs in the root environment and reaches it through the variable.
    SetupStep("eggnog", helpers=("eggnog",)),
    # BGC Annotate's KofamScan annotator (T492, decision 58): KofamScan 1.3.0 with HMMER 3.4, Ruby and GNU parallel in its
    # helper environment funsuite-kofamscan (FUNSUITE_KOFAMSCAN_ENV), and the KOfam profile HMMs and ko_list of the pinned
    # release 2026-09-01 (1.5 GB downloaded, 7.2 GB unpacked) into third_party/kofamscan (FUNSUITE_KOFAMSCAN_DIR), each archive
    # checked against its pinned size and sha256. The bgc_annotate rule runs in the root environment and reaches it through
    # the variable. KEGG data: commercial users need KEGG's authorization (docs/third_party_licenses.md).
    SetupStep("kofamscan", helpers=("kofamscan",)),
    # BGC Annotate's dbCAN annotator (T272): run_dbcan 5.2.9 in its helper environment funsuite-dbcan
    # (FUNSUITE_DBCAN_ENV), and the four CAZyme databases of its pinned release db_v5-2-9_5-5-2026 (about 7.4 GB) its own
    # `run_dbcan database --aws_s3 --no-cgc` fetches into third_party/dbcan (FUNSUITE_DBCAN_DIR), each file checked against
    # its pinned size and sha256. The bgc_annotate rule runs in the root environment and reaches it through the variable.
    SetupStep("dbcan", helpers=("dbcan",)),
    # BGC Annotate's opt-in CUPP annotator (T339, decision 42): the CUPP 2023 release of Zenodo record 23248714 (CC BY 4.0;
    # its archive pinned by size, Zenodo's md5 and sha256), whose two Unix binaries (x86_64: macOS, run under Rosetta 2 on
    # Apple silicon, and Linux), library and meta files (2023.1, about 1.8 GB) are installed into third_party/cupp
    # (FUNSUITE_CUPP_DIR), each checked against its pinned size and sha256. No environment: the binary is self-contained.
    # Opt-in governs running, never installing, as for Deep-PK and PARAS.
    SetupStep("cupp"),
    # BGC Annotate's MEROPS annotator (T273): MEROPS 12.5's peptidase and inhibitor units (meropsscan.lib) and its family
    # table (family.sql), each pinned by size and sha256 (about 2 MB), made into one DIAMOND database with the DIAMOND of
    # funsuite-mibig-blast (FUNSUITE_MIBIG_BLAST_ENV, its helper), in third_party/merops (FUNSUITE_MEROPS_DIR).
    SetupStep("merops", helpers=("mibig_blast",)),
    # BGC Annotate's TCDB annotator (T274): TCDB's FASTA of every protein and its family, substrate and TC-System tables,
    # as TCDB served them on the pinned date (TCDB has no numbered release; each pinned by size and sha256, about 15 MB),
    # made into one DIAMOND database and its benchmark copy with the DIAMOND of funsuite-mibig-blast (FUNSUITE_MIBIG_BLAST_ENV,
    # its helper), in third_party/tcdb (FUNSUITE_TCDB_DIR).
    SetupStep("tcdb", helpers=("mibig_blast",)),
    # The PHI-base 4.19 pathogen-host interaction database of the virulence submodule (T678, board decision 79; the annotator that searches it is T679's): the
    # release CSV, PHI-base's protein FASTA and the repository's licence, each pinned by size and sha256 (git tag PHIbase_release_v4.19, 46 MB from GitHub), the sequences the
    # FASTA lacks read from UniProt at setup only (the raw answers kept in cache/uniprot/, so a rebuild is offline), and three DIAMOND databases (the whole set and its
    # plant-host and animal-host partitions) built with the DIAMOND of funsuite-mibig-blast (FUNSUITE_MIBIG_BLAST_ENV, its helper), in third_party/phibase (FUNSUITE_PHIBASE_DIR).
    # The pathogen and host groups are read from the pinned NCBI Taxonomy, so the taxdump step is installed first. No environment of its own. No annotator lists it in
    # required_tools_for_step yet.
    SetupStep("phibase", requires=("taxdump",), helpers=("mibig_blast",)),
    # BGC Annotate's effector annotator (T682, board decision 79, T677 D4: installed unconditionally, small and CPU-only): EffectorP 3.0 (the source archive of the
    # pinned commit, 67 MB, checked by size and sha256, of which 14 MB are kept: EffectorP.py, functions.py, its 90 WEKA models and the licences) with WEKA 3.8.4
    # (weka.jar out of the WEKA zip the repository ships, pinned by size and sha256), in third_party/effectorp (FUNSUITE_EFFECTORP_DIR), and its helper environment
    # funsuite-effectorp (FUNSUITE_EFFECTORP_ENV: python 3.12 and OpenJDK 17, nothing else). GPL-3.0 (CSIRO's licence agreement); run only as its own process.
    SetupStep("effectorp", helpers=("effectorp",)),
    # BGC Annotate's host-localization annotator (T831): LOCALIZER (the source archive of the pinned commit, 123 MB, checked by size and sha256, of which 8 MB are
    # kept: its five python modules, nlstradamus.pl, the two WEKA models, the licences and the two test FASTA files) with WEKA 3.6.12 (weka.jar and COPYING out of
    # the WEKA zip the repository ships, pinned by size and sha256), in third_party/localizer (FUNSUITE_LOCALIZER_DIR), and its helper environment
    # funsuite-localizer (FUNSUITE_LOCALIZER_ENV: python 3.12, OpenJDK 17, perl and EMBOSS 6.6.0, whose pepstats replaces the 95 MB EMBOSS tarball upstream ships).
    # GPL-3.0 (CSIRO's licence agreement); run only as its own process. It predicts where a secreted protein goes inside the PLANT cell, never in the fungal cell.
    SetupStep("localizer", helpers=("localizer",)),
    # BGC Annotate's animal-track virulence classifier (T683, board decision 79, T677 D4: installed unconditionally, small and CPU-only): FunVFPred's code (two files at the pinned
    # commit of its repository, MIT), its trained random forest (the authors' FunVFPred-GUI repository, no licence stated), TAPE's UniRep babbler-1900 configuration and weights (73 MB, the
    # files TAPE would download at run time), each checked by size and sha256, in third_party/funvfpred (FUNSUITE_FUNVFPRED_DIR), and its helper environment funsuite-funvfpred
    # (FUNSUITE_FUNVFPRED_ENV: python 3.12, PyTorch 2.7.0 CPU, scikit-learn 1.6.1, numpy 2.0.2, tape-proteins 0.5). Run only as FunSuite's own driver process.
    SetupStep("funvfpred", helpers=("funvfpred",)),
    # The structure search (T287 split (a); run by BGC Annotate's opt-in structure_search annotator, split (b)): Baktfold 0.4.0 with pholdlib 0.1.2 (ProstT5) and Foldseek 10.941cd33 in its helper environment funsuite-baktfold
    # (FUNSUITE_BAKTFOLD_ENV: python 3.13, CPU PyTorch 2.14.1, transformers 5.22.2), and exactly two pinned downloads, never `baktfold install`: the database tarball of Zenodo record 23966802 (8.7 GB, md5 on the
    # stream, streamed through tarfile and never stored: 52 files, 11.5 GB, each pinned by size and sha256) and ProstT5's pytorch_model.bin (5.6 GB, sha256) with its five small files, in a
    # Hugging Face cache layout inside the one asset root third_party/baktfold (FUNSUITE_BAKTFOLD_DIR), manifest last. `--baktfold-from-dir` registers an existing copy. ProstT5 runs on the CPU only.
    # EXPLICIT ONLY (the user, 2026-11-12): a plain `funsuite setup` and a plain `--check-only` leave it out (17 GB for a tool only the opt-in structure_search annotator runs); `funsuite setup --tools baktfold`,
    # `funsuite bootstrap-baktfold` and `--baktfold-from-dir` install it. It STAYS explicit-only now that the annotator exists (the user, 2026-11-12): a run that asks for the annotator verifies it and fails naming the setup command.
    SetupStep("baktfold", helpers=("baktfold",), explicit_only=True),
    # The label tables for the hits of that structure search (T786, split of T287; read by BGC Annotate's opt-in structure_search annotator, split (b)): the Pfam, InterPro, CATH and SCOP identifiers (family and
    # superfamily units) of each target of Baktfold's four databases, built from InterPro 110.0's protein2ipr.dat.gz (13.3 GB, md5 pinned, CC0), which is streamed once in ranges over 8 connections
    # and filtered to the 3.66 million UniProt accessions the installed Baktfold database names, never stored; with InterPro 110.0's entry.list and Pfam 38.2's Pfam-A.clans.tsv.gz (3.5 MB, sha256
    # pinned), in the one asset root third_party/baktfold_labels (FUNSUITE_BAKTFOLD_LABELS_DIR), manifest last, the result checked against resources/baktfold_labels/expected_output.json. It requires
    # `baktfold` (it reads baktfold.db) and no environment of its own. EXPLICIT ONLY like baktfold (the user, 2026-11-12): a plain `funsuite setup` and a plain `--check-only` leave it out, and so does a run that does not ask for the annotator.
    SetupStep("baktfold_labels", requires=("baktfold",), explicit_only=True),
    # The annotator of BGC Annotate's integrity check (T277, T820; id catalytic_integrity): the Pfam models its cited residue rules are written on
    # (resources/catalytic_rules.yaml), copied byte for byte from the installed InterProScan's Pfam release
    # (data/pfam/<release>/pfam_a.hmm; nothing is downloaded) and checked against the pinned sha256 of each model, into
    # third_party/catalytic_integrity (FUNSUITE_CATALYTIC_INTEGRITY_DIR). It needs the InterProScan install; pyhmmer is in
    # the root environment, where the bgc_annotate rule runs.
    SetupStep("catalytic_integrity", requires=("interproscan",)),
    # BGC Annotate's P450 annotator (T278): MMseqs2 18.8cc5c in its helper environment funsuite-mmseqs2
    # (FUNSUITE_MMSEQS2_ENV), which groups the P450s of a sample. Nothing is downloaded: the housekeeping classes are package
    # data (resources/p450/housekeeping.yaml). The bgc_annotate rule runs in the root environment and reaches it through
    # the variable.
    SetupStep("mmseqs2", helpers=("mmseqs2",)),
    # BGC Annotate's EC-predictor annotator (T471, board decision 58): HIT-EC v2.0.0 in its helper environment funsuite-hitec
    # (FUNSUITE_HITEC_ENV: python 3.12, torch 2.14.1, pytorch-lightning 2.6.6), on the release asset model.ckpt (445,155,959 bytes) and
    # four files of the tag's code archive (upstream's model class, its tokenizer and label encoder, the licence), each pinned by
    # size and sha256, in third_party/hitec (FUNSUITE_HITEC_DIR). The bgc_annotate rule runs in the root environment and reaches it
    # through the variable.
    SetupStep("hitec", helpers=("hitec",)),
    # BGC Annotate's transporter annotator (T540, the user's answers of 2026-10-29): ConTP v1.0.0 (a non-commercial licence: setup prints the notice; the KOfam
    # precedent, T492 / T500) in its helper environment funsuite-contp (FUNSUITE_CONTP_ENV: python 3.12, torch 2.5.1, fair-esm 2.0.0), on ten files of the
    # pinned commit (two 5.7 MB checkpoints, the class prototypes, the label maps, upstream's model class and the licence), each pinned by size and sha256, in
    # third_party/contp (FUNSUITE_CONTP_DIR), and ESM-2 650M in torch's hub cache (the file MASPR and BGC-MAC/BGC-MAP read, 2.6 GB, installed first when they
    # are selected). The bgc_annotate rule runs in the root environment and reaches it through the variable.
    SetupStep("contp", after=("bgc_mac_map", "maspr"), helpers=("contp",)),
    # The NCBI Taxonomy of the taxon relation of reference hits (T458, a prerequisite of T437 and T444): one dated monthly archive of
    # NCBI's taxdump archive (taxdmp_2026-10-01.zip, 76 MB, pinned by size and sha256), built into a compact lineage and name index
    # (taxonomy.sqlite, about 300 MB; funsuite_bgc_np.taxonomy reads it) in third_party/taxdump (FUNSUITE_TAXDUMP_DIR). No
    # environment and no helper: the standard library reads it. The refhits setup step requires it (T491: it scopes MIBiG to Fungi
    # while it builds); BGC Annotate's reference_homology reads it at run time since T437 (the taxon relation of each reference hit), so
    # required_tools_for_step lists it for that annotator; T444 will read it for the MIBiG search.
    SetupStep("taxdump"),
    # The EC nomenclature of BGC Annotate's EC checks (T489, lane EC of the annotation pack of 2026-10-28): ExPASy ENZYME's
    # enzyme.dat and enzclass.txt (9.6 MB, CC BY 4.0), pinned by size and sha256 and installed byte for byte in third_party/enzyme
    # (FUNSUITE_ENZYME_DIR); funsuite_bgc_np.ec_nomenclature reads them. No environment and no helper: the standard library
    # reads them. The annotators that carry EC numbers (eggnog_mapper, dbcan, cupp, reference_homology) require it.
    SetupStep("enzyme"),
    # The Gene Ontology of BGC Annotate's GO checks (T483, lane Orthology of the annotation pack of 2026-10-28): the go-basic.obo
    # of release 2026-08-05 (32 MB, CC BY 4.0), pinned by size and sha256 and installed byte for byte in third_party/go
    # (FUNSUITE_GO_DIR); funsuite_bgc_np.go_ontology reads it. No environment and no helper: the standard library reads it. The
    # annotators that carry GO terms (eggnog_mapper, interproscan_ingest) require it.
    SetupStep("go"),
    # The BUSCO odb12.2 lineage datasets of the resistance submodule's duplicated-core-gene criterion (T691; the annotator is T692; decision 80, T701): eight datasets, the
    # kingdom Fungi (the fallback), the phyla Ascomycota and Basidiomycota, the four Pezizomycotina classes of FunSuite's declared scope (Eurotiomycetes, Sordariomycetes,
    # Dothideomycetes, Leotiomycetes) and the order Agaricales, each pinned by the dated version and md5 of the BUSCO data server's file_versions.tsv and by its size and
    # sha256 (6.06 GB downloaded, each archive checked whole). Only the members the package reads are kept on disk, unchanged (CC BY-ND 4.0), in third_party/busco_lineages
    # (FUNSUITE_BUSCO_LINEAGES_DIR). No environment and no helper: the profiles are HMMER 3.4 files that pyhmmer, already in the root environment, reads in process.
    SetupStep("busco_lineages"),
    # The curated BGC reference tables of the curated-retrieval pack (T596, board decision 68; lane Curated): MIBiG 5.0rc1's entries with everything MIBiG
    # curated (compounds, loci and their evidence, modules, gene functions; retired entries with their reasons, never donors), the FunBGCs entries with
    # their genes and positions (from `ydmatsd/funbgcex-data` at the pinned commit, 800 GenBank files and the spreadsheet, each pinned by size and sha256,
    # MIT) and the crosswalk between the two, in third_party/curated_bgc (FUNSUITE_CURATED_BGC_DIR), built from the files setup downloads once (kept in
    # its cache/) and from what the refhits and taxdump steps installed: it requires both, and DIAMOND from funsuite-mibig-blast (its helper) searches
    # the FunBGCs proteins against the MIBiG ones. Since T597 it also builds the compound structure table (MIBiG's and PubChem's structures of every
    # compound name, RDKit's formula, mass and InChIKey) and, the one network use of this step with no pinned checksum, asks PubChem's PUG-REST for
    # them at setup only, keeping every raw answer in cache/pubchem/. No environment of its own (RDKit comes from the root env). Since T598 BGC Annotate's `reference_homology` reads the FunBGCs table (its pre-flight lists `curated_bgc`); no other step does yet. Since T625 it also requires `kcb_mibig5`: the positions of the MIBiG entries' genes are a pinned column read from the KnownClusterBlast 5.0 build.
    SetupStep("curated_bgc", requires=("refhits", "taxdump", "kcb_mibig5"), helpers=("mibig_blast",)),
    # Gene Prediction (T548, board decision 65; opt-in at run time, installed and verified here as Deep-PK, PARAS and CUPP are: opt-in
    # governs running, never installing). geneML 1.3.2 (GPL-3.0, run only as its own process) in its helper environment funsuite-geneml
    # (FUNSUITE_GENEML_ENV: python 3.13, conda-forge's TensorFlow 2.21.0 CPU build); its wheel, with the trained model inside it, is
    # pinned by size and sha256 in geneml.post-deploy.sh, and the model's sha256 is verified here. No asset directory: nothing to download.
    SetupStep("geneml", helpers=("geneml",)),
    # Tiberius v2.0.9 (MIT) in funsuite-tiberius (FUNSUITE_TIBERIUS_ENV: python 3.12, conda-forge's TensorFlow 2.19.1 CPU build; the tag's archive,
    # bricks2marble and hidten are hash-checked by tiberius.post-deploy.sh), and the weights of its `fungi` model (29.8 MB; the authors' licence
    # for the weight file is not stated: setup prints the notice) with the tag's model configuration and licence, each pinned by size and
    # sha256, in third_party/tiberius (FUNSUITE_TIBERIUS_DIR). Every run names those local weights, so Tiberius never downloads.
    SetupStep("tiberius", helpers=("tiberius",)),
    # Vipsania 1.1.0 (MIT) in funsuite-vipsania (FUNSUITE_VIPSANIA_ENV: python 3.12, conda-forge's TensorFlow 2.19.1 CPU build; its wheel, bricks2marble and
    # hidten are hash-checked by vipsania.post-deploy.sh), and the weights of its `fh1kg88z` model (100.8 MB; the authors state no licence for them: setup
    # prints the notice), pinned by size and sha256, in third_party/vipsania (FUNSUITE_VIPSANIA_DIR). Every run names that directory (--model_dir), so Vipsania
    # never downloads (T555).
    SetupStep("vipsania", helpers=("vipsania",)),
    # Helixer v0.3.7 and HelixerPost v0.3.0 (GPL-3.0, run only as their own processes) in funsuite-helixer (FUNSUITE_HELIXER_ENV: python 3.10, conda-forge's TensorFlow 2.15.0
    # CPU build, HDF5 1.12.1; the sources are hash-checked and HelixerPost is built by helixer.post-deploy.sh), and the model `fungi_v0.3_a_0100` (25.1 MB, CC-BY-4.0), pinned by
    # size and sha256, in third_party/helixer (FUNSUITE_HELIXER_DIR). Every run names that file (--model-filepath, never --lineage, which downloads), so Helixer never downloads (T556).
    SetupStep("helixer", helpers=("helixer",)),
    # ANNEVO v2.3.2 (ANNEVO Non-Commercial License v1.0: academic institutions and non-profit organizations, non-commercial research) in funsuite-annevo (FUNSUITE_ANNEVO_ENV: python 3.10,
    # conda-forge's CPU pytorch 2.1.0) and its code and Fungi model, 13 files fetched one by one from the pinned commit (59 MB), each pinned by size and sha256, in third_party/annevo
    # (FUNSUITE_ANNEVO_DIR). Installed BY DEFAULT, after the licence's grant and commercial-use sentences are printed and before anything is downloaded (the KOfam pattern, decision 61);
    # `funsuite setup --skip annevo` opts out, recorded (OPT_OUT_TOOLS), and `--tools annevo` opts back in (T557).
    SetupStep("annevo", helpers=("annevo",)),
    # Gene Prediction's protein evidence (T562, T561 N4 and N5): MetaEuk 7.bba0d80 (GPL-3.0, run only as its own process) in its helper environment
    # funsuite-metaeuk (FUNSUITE_METAEUK_ENV), which holds no database; the OrthoDB v13.0 Pezizomycotina partition (8.27 GB, CC-BY-4.0), selected
    # in ONE streamed pass from the official odb13v0_aa_fasta.gz (39.2 GB, never stored unless `--keep-source`) with the pinned organism list, or
    # registered from an existing file (`--from-file`), in third_party/orthodb (FUNSUITE_ORTHODB_DIR); and the light set (Swiss-Prot Fungi +
    # the MIBiG 5.0rc1 proteins of Ascomycota, exported from the refhits databases) with the MetaEuk database over it and the partition, in
    # third_party/gene_evidence (FUNSUITE_GENE_EVIDENCE_DIR). Opt-in governs running, never installing.
    SetupStep("metaeuk", helpers=("metaeuk",)),
    # Gene Prediction's host-genome models (T564, U14): minimap2 2.31 (MIT) and GenomeTools 1.6.6 in their helper environment funsuite-minimap2
    # (FUNSUITE_MINIMAP2_ENV), which holds no database. The models themselves are fetched from NCBI at run time (the decided exception, cached and
    # recorded: gene_prediction/ncbi_fetch.py); setup installs only the two programs. Opt-in governs running, never installing.
    SetupStep("minimap2", helpers=("minimap2",)),
    # Gene Prediction's protein-to-genome alignment (T558): miniprot 0.18-r281 (MIT, run only as its own process) in its helper environment funsuite-miniprot (FUNSUITE_MINIPROT_ENV), which holds
    # no database. `funsuite miniprot` aligns the light set and the OrthoDB proteins MetaEuk selected, which it extracts from the partition (`orthodb_pezizomycotina`); a run verifies
    # `miniprot`, `orthodb_pezizomycotina` and `gene_evidence` (gene_prediction.MINIPROT_TOOLS). Opt-in governs running, never installing.
    SetupStep("miniprot", helpers=("miniprot",)),
    # Gene Prediction's consensus tools (T559): TSEBRA 1.1.2.5 (the strategy `combined`) and EVidenceModeler 2.1.0 (`combined_evm`), each from bioconda in its helper environment
    # (funsuite-tsebra, funsuite-evm; FUNSUITE_TSEBRA_ENV, FUNSUITE_EVM_ENV), run only as their own processes. Nothing to download. Opt-in governs running, never installing.
    SetupStep("tsebra", helpers=("tsebra",)),
    SetupStep("evm", helpers=("evm",)),
    # Gene Prediction's Pfam domain scan (T567, board decision 65): the HMMER3 profile HMMs of Pfam-A 38.2 (30,134 families, 2.2 GB, CC0), pinned by size and sha256, in third_party/pfam
    # (FUNSUITE_PFAM_DIR). InterProScan 6.0.3.0 ships the very same file (data/pfam/38.2/pfam_a.hmm): when it is installed and has the pinned sha256 setup links it (no second copy),
    # which is why this step comes after interproscan when both are selected; otherwise it downloads the official Pfam-A.hmm.gz (418 MB). No environment and no helper: pyhmmer, in
    # the root environment, reads it. antiSMASH's Pfam-A 35.0 is never used for this step. The combining strategies verify it.
    SetupStep("pfam", after=("interproscan",)),
    SetupStep("orthodb_pezizomycotina"),
    SetupStep("gene_evidence", requires=("orthodb_pezizomycotina", "refhits", "taxdump", "metaeuk")),
)

#: The tools a user may opt out of with ``funsuite setup --skip <tool>`` (T557): installed by default, but under a licence that limits who may use them. The opt-out is recorded in the
#: tool's asset root, so a later plain ``funsuite setup`` keeps it and the tool's strategies report it ``opted_out``.
OPT_OUT_TOOLS: tuple[str, ...] = ("annevo",)
SETUP_STEP_BY_TOOL: dict[str, SetupStep] = {step.tool: step for step in SETUP_STEPS}


def package_env_hint(tool: str) -> str:
    """Environment spec that provides a tool's Python packages (at creation time only)."""
    step = SETUP_STEP_BY_TOOL.get(tool)
    if step is not None and step.env is not None:
        spec = TOOL_ENVS[step.env]
        return f"{spec.file} (conda env '{spec.name}')"
    return f"{ROOT_ENV_FILE} (conda env '{ROOT_ENV_NAME}')"


#: Every name ``check_tool_health`` / ``preflight_check_tools`` accept. The pipeline steps are entries
#: named by their step id (``chemical_structure``, ``chemical_classification``,
#: ``bioactivity_properties``) plus ``consolidate``: the first two expand to the real tools the step
#: calls, ``bioactivity_properties`` is the step's own PIKAChU check (T251; the old command names
#: ``structure``, ``classify``, ``bioactivity`` and ``predict`` are gone, decision 30).
KNOWN_TOOLS: frozenset[str] = frozenset(
    {
        "antismash",
        "corefinder",
        "fbgm",
        "funbgcex",
        "icsbgc",
        "cassis",
        "smips",
        "interproscan",
        "starfish",
        "bigscape",
        "mibig_blast",
        "kcb_mibig5",
        "stachelhaus_nn",
        "maspr",
        "paras",
        "raichu",
        "chemical_structure",
        "chemical_classification",
        "bioactivity_properties",
        "consolidate",
        "consolidation",
        "bgc_mac_map",
        "bgc_mac",
        "bgc_map",
        "npclassifier",
        "classyfire",
        "chamois",
        "admet_ai",
        "deeppk",
        "signalp6",
        "phobius",
        "deeploc2",
        "targetp",
        "tf_known_regulators",
        "catalytic_integrity",
        "mmseqs2",
        "hitec",
        "contp",
        "geneml",
        "tiberius",
        "vipsania",
        "helixer",
        "annevo",
        "metaeuk",
        "minimap2",
        "miniprot",
        "tsebra",
        "evm",
        "orthodb_pezizomycotina",
        "gene_evidence",
        "refhits",
        "eggnog",
        "kofamscan",
        "dbcan",
        "cupp",
        "merops",
        "tcdb",
        "phibase",
        "effectorp",
        "localizer",
        "funvfpred",
        "baktfold",
        "baktfold_labels",
        "taxdump",
        "enzyme",
        "go",
        "busco_lineages",
        "pfam",
        "curated_bgc",
    }
)

#: The REST services whose health check reads the settings the run will use (T119): the workflow
#: config sections ``classyfire`` and ``deeppk``. Their endpoint, parameters and cache directory
#: are the run's own, so the gate that verifies them takes them as ``settings``. NP-Classifier left
#: the list in T191: it runs locally and reads no setting.
REST_SETTINGS_TOOLS: tuple[str, ...] = ("classyfire", "deeppk")


def required_tools_for_step(
    step: str,
    *,
    engine: str = "ensemble",
    skip_raichu: bool = False,
    skip_bgc_map: bool = False,
    bgc_mac: bool = False,
    skip_npclassifier: bool = False,
    skip_classyfire: bool = False,
    chamois: bool = False,
    skip_admet_ai: bool = False,
    deeppk: bool = False,
    paras: bool = False,
    annotators: Sequence[str] | None = None,
    strategy: str | None = None,
    host_models: bool = False,
    starfish: bool = True,
    input_from_step: str | None = None,
    host_context: str | None = None,
) -> list[str]:
    """Names of the tools a pipeline step will call with the given options.

    ``step`` is a step id of :mod:`~funsuite_bgc_np.pipeline_steps`: ``gene_prediction``, ``bgc_annotate``,
    ``chemical_structure``, ``chemical_classification`` or ``bioactivity_properties``. Shared by the CLI (``funsuite
    bgc-annotate|chemical-structure|chemical-classification|bioactivity-properties``), the web runner and the
    composite ``chemical_structure`` / ``chemical_classification`` health checks used by the
    Snakemake pre-flight, so every execution path gates on the same real tools. Each name must pass
    ``ensure_tool_ready``.

    ``gene_prediction`` (T548) lists the predictors of ``strategy`` (``geneml``, ``tiberius``, ``vipsania``, ``helixer``, ``annevo`` or ``combined``; ``None``: none; ``combined`` leaves ANNEVO out for a user who opted out of it) and, with
    ``host_models`` (T564: the run asks for the host-genome models; T587 adds ``taxdump``, which decides whether an assembly is of the input's species), ``minimap2`` (minimap2 and GenomeTools in their helper environment) and, with
    ``starfish`` (``True`` by default since T628, board decision 72: Gene Prediction ALWAYS runs starfish's six gene families, so a run that names a strategy verifies it; only the standalone single-predictor commands,
    which run no step, pass ``False``), ``starfish`` (the toolkit and the YR pair; the other families' files are checked by Gene Prediction's own pre-flight, ``starfish.verify_starfish_dependencies(families=True)``).

    ``bgc_annotate`` (T265) lists the tools of the annotators the run will use (``annotators``: the
    ``tools.bgc_annotate`` list, ``--annotators``; ``None``: the default annotators), each once: ``[]``
    while no annotator is built, so a run with none verifies nothing. A name that is not a built
    annotator is a ``ValueError`` saying why. ``reference_homology`` lists ``refhits`` alone (T491): its
    pre-flight (``check_refhits_health``) verifies DIAMOND (its version must be the one that built the databases, T487), the four databases at their recorded sizes, the committed
    MIBiG 5.0rc1 content manifest the MIBiG database was built against and the sha256 of the NCBI Taxonomy archive its
    fungal scope was resolved with. ``taxdump`` is a setup requirement of ``refhits`` (``SetupStep.requires``) and, since T437, a tool of the
    step too: ``reference_homology`` reads the installed taxonomy index at run time (the taxon relation of each hit), so the pre-flight verifies
    it (``refhits``, ``enzyme``, ``taxdump``). ``input_from_step`` (T701, decision 80) is where BGC Mining's input came from: ``gene_prediction`` for a Gene
    Prediction single-sequence input, ``None`` for a genome. The one function every path asks (the CLI from the consolidated report's
    ``metadata.input_from_step``, the web job from its Gene Prediction request, the Snakemake gate from ``gene_prediction.enabled``, which decides the input
    kind of the whole run): an annotator that reads no asset for a Gene Prediction input leaves its tools out (``self_resistance``: ``busco_lineages`` and ``taxdump``).
    ``host_context`` (T683, decision 79) is the sample's host (``plant``, ``animal``, ``both`` or ``unknown``): the one function every path asks too (the CLI's
    ``--host-context``, the web job's, the Snakemake gate's ``bgc_annotate.host_context``), so a host-gated annotator that does not run under it leaves its tools out
    (``effector_predict`` under animal and unknown: ``effectorp``; ``funvfpred`` under plant and unknown: ``funvfpred``); ``None``, the default, names no host and leaves nothing out.
    """
    if step == GENE_PREDICTION:
        # Opt-in Gene Prediction (T546, T548): the predictors of the strategy the run names (`gene_prediction.STRATEGY_TOOLS`: `geneml`,
        # `tiberius`, `vipsania`, `helixer`, `annevo`, and `combined`, which lists the members wrapped so far, ANNEVO unless the user opted out), each verified by its own `check_tool_health`. `None`: the
        # caller names no strategy (a guard-only `--check-input` run), so there is nothing to verify; an unknown strategy is a ValueError.
        from .gene_prediction import strategy_tools

        chosen = strategy_tools(strategy)
        # T587: the host check (same species AND same strain as the input) resolves both taxa in the pinned NCBI Taxonomy; `combined` lists it already (the related-species projection)
        host = [*(["minimap2"] if host_models else []), *(["taxdump"] if host_models and "taxdump" not in chosen else [])]
        return [*chosen, *host, *(["starfish"] if starfish and strategy is not None else [])]
    if step == BGC_ANNOTATE:
        from .bgc_annotate.annotator import annotator_tools

        return annotator_tools(annotators, input_from_step, host_context)
    if step == CHEMICAL_STRUCTURE:
        # PARAS / PARASECT (T243) when the run asks for it, which is the default since T453 (callers pass `paras=False` for
        # `--no-paras`, `chemical_structure.paras.enabled: false`, the launcher's box unticked): an A-domain predictor, under any engine.
        extra = ["paras"] if paras else []
        if engine == "maspr":
            # MASPR alone relabels the A domains: no RAIChU synthesis runs, so there is no
            # SMILES for BGC-MAP to score and neither is gated.
            return ["maspr", *extra]
        tools: list[str] = []
        if engine == "ensemble":
            tools.append("stachelhaus_nn")
        tools.extend(extra)
        if engine in ("ensemble", "raichu") and not skip_raichu:
            tools.append("raichu")
        if not skip_bgc_map:
            tools.append("bgc_mac_map")
        return tools
    if step == CHEMICAL_CLASSIFICATION:
        # BGC-MAC (decision 55, T455) only when the run asks for it (`--bgc-mac`, `chemical_classification.bgc_mac.enabled:
        # true`; opt-in; the web never asks): a run that does not use it has nothing to verify. Chemical Structure's
        # BGC-MAP verifies the same `bgc_mac_map` assets above, so that is not changed.
        tools = ["bgc_mac_map"] if bgc_mac else []
        if not skip_npclassifier:
            tools.append("npclassifier")
        if not skip_classyfire:
            tools.append("classyfire")
        # CHAMOIS (T51) only when the run asks for it (`--chamois`, `chemical_classification.chamois.enabled: true`,
        # the launcher's box; opt-in, T101): a run that does not use it has nothing to verify.
        if chamois:
            tools.append("chamois")
        return tools
    if step == BIOACTIVITY_PROPERTIES:
        # PIKAChU (molecular weight) always; ADMET-AI (T40) unless --skip-admet-ai; the Deep-PK
        # REST adapter (T91) only when the run asks for it (`--deeppk`, `deeppk.enabled: true`,
        # the launcher's box; opt-in, T95): a run that sends nothing has nothing to verify.
        tools = [BIOACTIVITY_PROPERTIES]
        if not skip_admet_ai:
            tools.append("admet_ai")
        if deeppk:
            tools.append("deeppk")
        return tools
    raise ValueError(
        "required_tools_for_step: step must be one of "
        f"{GENE_PREDICTION!r}, {BGC_ANNOTATE!r}, {CHEMICAL_STRUCTURE!r}, {CHEMICAL_CLASSIFICATION!r} or {BIOACTIVITY_PROPERTIES!r}, got {step!r}"
    )


def required_tools_for_consolidation(
    *,
    skip_mibig_blast: bool = False,
    skip_bigscape: bool = False,
    run_corefinder: bool = False,
    from_gene_prediction: bool = False,
) -> list[str]:
    """Names of the tools the consolidation of one sample will call with the given options (T118).

    Consolidation runs the MIBiG DIAMOND search and then BiG-SCAPE over the candidate BGCs, each
    unless its ``skip_*`` switch is set, and CoreFinder only when asked (``--run-corefinder``), in
    that order (``consolidation/etl.py``). A search that is skipped is not verified: it does not
    run. With ``from_gene_prediction`` (the input is Gene Prediction's output) BiG-SCAPE is never run, so it is never listed,
    whatever ``skip_bigscape`` says (T616, decided 2026-10-31: a host without BiG-SCAPE's MIBiG set can run a Gene Prediction sample). Shared by ``funsuite consolidate``, ``funsuite bgc-mining``, the web runner and the Snakemake
    ``onstart`` gate, so every execution path verifies the same searches before the first tool
    runs; the BiG-SCAPE checks would otherwise fail after the MIBiG search (T73).

    The ``consolidate`` composite (Biopython, pydantic) is not part of the answer: the callers that
    list it do so themselves.
    """
    tools: list[str] = []
    if not skip_mibig_blast:
        tools.append("mibig_blast")
    if not skip_bigscape and not from_gene_prediction:
        tools.append("bigscape")
    if run_corefinder:
        tools.append("corefinder")
    return tools


def _setting_is_true(value: Any) -> bool:
    """An opt-in switch as the adapters read it: ``true`` or one of ``"1"``, ``"true"``, ``"yes"``, ``"on"``.

    Snakemake's ``--config 'k={enabled: true}'`` hands the rule the *string* ``"true"``, so the
    adapters' ``chamois_enabled`` / ``deeppk_enabled`` accept the string spellings (case and
    surrounding space ignored); every other value (``1``, ``null``, ``[]``, ...) is off. The package
    never imports the adapters: ``tests/test_workflow_patterns.py`` keeps this equal to them.
    """
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value is True


def _setting_is_false(value: Any) -> bool:
    """An opt-out switch as the adapter reads it: ``false`` or one of ``"0"``, ``"false"``, ``"no"``, ``"off"``.

    The mirror of :func:`_setting_is_true`, equal to ``_is_false`` of
    ``workflow/scripts/adapters/admet_ai.py`` (ADMET-AI's ``enabled: false`` becomes ``--skip-admet-ai``).
    """
    if isinstance(value, str):
        return value.strip().lower() in ("0", "false", "no", "off")
    return value is False


def chemical_classification_options_from_config(config: Mapping[str, Any]) -> dict[str, bool]:
    """Keyword arguments of ``required_tools_for_step("chemical_classification", ...)`` that a Snakemake config asks for (T118).

    The same settings the Chemical Classification strategy turns into ``funsuite chemical-classification`` flags
    (``workflow/scripts/strategies/classification_strategies.py``): ``npclassifier.enabled: false``
    becomes ``--skip-npclassifier`` and ``classyfire.enabled: false`` ``--skip-classyfire`` (only a
    literal ``false`` counts), and ``chemical_classification.chamois.enabled`` becomes ``--chamois`` (opt-in, T101:
    ``true``, ``"true"``, ``"yes"``, ``"on"`` or ``"1"``, as ``chamois_enabled`` of the adapter reads
    it); ``chemical_classification.bgc_mac.enabled`` becomes ``--bgc-mac`` the same way (opt-in since decision 55, T455;
    ``bgc_mac_enabled`` of the adapter). The ``onstart`` gate therefore verifies the services the rule will use and no
    other one.
    ``tests/test_workflow_patterns.py`` fails when the two read different flags.
    """
    chamois_setting = ((config.get("chemical_classification") or {}).get("chamois") or {}).get("enabled", False)
    bgc_mac_setting = ((config.get("chemical_classification") or {}).get("bgc_mac") or {}).get("enabled", False)
    return {
        "skip_npclassifier": (config.get("npclassifier") or {}).get("enabled", True) is False,
        "skip_classyfire": (config.get("classyfire") or {}).get("enabled", True) is False,
        "chamois": _setting_is_true(chamois_setting),
        "bgc_mac": _setting_is_true(bgc_mac_setting),
    }


def chemical_structure_paras_from_config(config: Mapping[str, Any]) -> tuple[bool, str]:
    """``(asked, model)``: whether a Snakemake config asks Chemical Structure for PARAS and which model (T243).

    The ``chemical_structure.paras`` section the Chemical Structure strategy turns into ``funsuite chemical-structure --paras --paras-model <model>``
    or ``--no-paras``: **on by default** (T453, board decision 56), off only for ``enabled`` of ``false``, ``"false"``, ``"no"``, ``"off"``
    or ``"0"`` (as ADMET-AI's switch: ``snakemake --config`` gives the rule a string); ``model`` defaults to the standard PARAS model.
    The ``onstart`` gate verifies PARAS exactly when the rule will ask for it; ``tests/test_workflow_patterns.py`` keeps the
    strategy and this equal.
    """
    section = (config.get("chemical_structure") or {}).get("paras") or {}
    if not isinstance(section, Mapping):
        raise ValueError(f"chemical_structure.paras must be a mapping (enabled, model), got {type(section).__name__}")
    return not _setting_is_false(section.get("enabled")), str(section.get("model") or PARAS_DEFAULT_MODEL)


def bioactivity_properties_options_from_config(config: Mapping[str, Any]) -> dict[str, bool]:
    """Keyword arguments of ``required_tools_for_step("bioactivity_properties", ...)`` that a Snakemake config asks for (T152).

    The same two switches the Bioactivity & Properties rule's adapters turn into ``funsuite bioactivity-properties`` flags
    (``workflow/scripts/adapters/admet_ai.py`` and ``deeppk.py``, run by the strategy in
    ``bioactivity_strategies.py``), with their spellings: ``bioactivity_properties.admet_ai.enabled`` of ``false``,
    ``"false"``, ``"no"``, ``"off"`` or ``"0"`` becomes ``--skip-admet-ai`` (``_is_false``), and
    ``deeppk.enabled`` of ``true``, ``"true"``, ``"yes"``, ``"on"`` or ``"1"`` becomes ``--deeppk``
    (opt-in, T95: ``deeppk_enabled``). That matters because ``snakemake --config 'deeppk={enabled:
    true}'`` gives the rule the *string* ``"true"``, which sends the SMILES out: the ``onstart`` gate
    must verify Deep-PK then, as it does for a boolean ``true``. ``tests/test_workflow_patterns.py``
    fails when this and the adapters read a value differently.
    """
    admet_ai_setting = ((config.get("bioactivity_properties") or {}).get("admet_ai") or {}).get("enabled")
    return {
        "skip_admet_ai": _setting_is_false(admet_ai_setting),
        "deeppk": _setting_is_true((config.get("deeppk") or {}).get("enabled")),
    }


def rest_settings_from_config(config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The settings of the REST services as the workflow rules read them (T119).

    ``classyfire:`` and ``deeppk:`` of the workflow config: the sections
    ``chemical_classification.smk`` and ``bioactivity_properties.smk`` hand to
    the strategies, which turn them into ``--classyfire-*`` and ``--deeppk-*`` flags, so the
    ``onstart`` gate verifies the endpoint, parameters and cache directory the job will use instead
    of the package defaults. Only the tools the gate lists are verified; this reads both, as the
    rules do. (``npclassifier:`` is not one of them since T191: it runs locally and has only
    ``enabled``.) ``tests/test_workflow_patterns.py`` fails when
    the settings the flags build and these differ.
    """
    sections: dict[str, dict[str, Any]] = {}
    for tool in REST_SETTINGS_TOOLS:
        section = config.get(tool) or {}
        if not isinstance(section, Mapping):
            raise ValueError(
                f"the `{tool}:` section of the workflow configuration must be a mapping of settings, "
                f"got {type(section).__name__}"
            )
        sections[tool] = dict(section)
    return sections


def _new_status(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }


def _check_packages(status: dict[str, Any], modules: dict[str, str]) -> None:
    """Record importability of ``{module: pip_name}``; a missing module sets ``ready=False``."""
    for mod, pkg in modules.items():
        present = importlib.util.find_spec(mod) is not None
        status["packages"][pkg] = present
        if not present:
            status["ready"] = False
            status["errors"].append(
                f"Missing Python package: {pkg}. It is installed when the environment is "
                f"created from {package_env_hint(status['name'])}, which 'funsuite setup' does; "
                "run the tool inside that environment (nothing is pip-installed at run time)."
            )


def _check_binaries(status: dict[str, Any], tool: str) -> None:
    """Record the tool's binaries; a missing *required* binary sets ``ready=False``."""
    for binary in REQUIRED_BINARIES.get(tool, ()):
        found = shutil.which(binary) is not None
        status["binaries"][binary] = found
        if not found:
            status["ready"] = False
            hint = _BINARY_INSTALL_HINTS.get(binary, "the upstream tool")
            status["errors"].append(
                f"Required binary '{binary}' not found on PATH: install {hint} "
                "during installation, then re-run 'funsuite setup'."
            )
    for binary in OPTIONAL_BINARIES.get(tool, ()):
        status["binaries"][binary] = shutil.which(binary) is not None


def _composite_health(name: str, components: list[str]) -> dict[str, Any]:
    """Health of a pipeline step: ready only when every component tool is ready."""
    status = _new_status(name)
    status["components"] = {}
    for component in components:
        part = check_tool_health(component)
        status["components"][component] = bool(part.get("ready"))
        for section in ("binaries", "packages", "assets"):
            status[section].update(part.get(section, {}))
        if not part.get("ready"):
            status["ready"] = False
            status["errors"].extend(f"[{component}] {err}" for err in part.get("errors", []))
    return status


def _env_location(variable: str) -> str:
    """Where a program of the environment ``variable`` names was looked up, for messages."""
    value = os.environ.get(variable)
    return f"${variable} ({value})" if value else "PATH"


def _check_cassis_stack(status: dict[str, Any]) -> None:
    """Record what the upstream ``cassis.pl`` needs (``cassis`` and, since T36, ``icsbgc``).

    The clone must hold ``cassis.pl`` and ``cassis_meme.pl``, ``perl`` must load the modules
    they import, and the MEME Suite binaries must resolve (PATH or ``FUNSUITE_MEME_DIR``).
    Nothing is downloaded; a missing piece sets ``ready`` to False with the install hint.
    """
    retired = retired_cassis_dir_problem()
    if retired:
        status["ready"] = False
        status["errors"].append(retired)

    assets_ready = (
        upstream_cassis_script() is not None and upstream_cassis_meme_script() is not None
    )
    status["assets"]["models_and_databases"] = assets_ready
    if not assets_ready:
        status["ready"] = False
        status["errors"].append(
            f"Upstream CASSIS clone missing or incomplete ({upstream_cassis_dir()}: cassis.pl and "
            "cassis_meme.pl). Run 'funsuite setup' or 'funsuite bootstrap-cassis'."
            + asset_root_hint("cassis_clone")
        )

    # The perl of FUNSUITE_CASSIS_ENV when set (strict), else the one on PATH (inside
    # funsuite-cassis / funsuite-icsbgc or their Snakemake rule environments).
    perl = perl_executable(CASSIS_ENV_VAR)
    status["binaries"]["perl"] = perl is not None
    if perl is None:
        where = _env_location(CASSIS_ENV_VAR)
        status["ready"] = False
        status["errors"].append(
            f"Required binary 'perl' not found on {where}: it comes from {CASSIS_ENV_FILE} "
            f"(conda env '{CASSIS_ENV_NAME}'), which 'funsuite setup' creates and stores as "
            f"{CASSIS_ENV_VAR} in every funsuite environment.{unset_variable_note(CASSIS_ENV_VAR)}"
        )
    else:
        missing_modules = check_cassis_perl_modules(perl)
        status["assets"]["perl_modules"] = not missing_modules
        if missing_modules:
            status["ready"] = False
            status["errors"].append(
                "Perl modules required by cassis.pl are missing: "
                f"{', '.join(missing_modules)}. They are installed when "
                "workflow/envs/cassis.yaml or workflow/envs/icsbgc.yaml is created (plus "
                "cassis.post-deploy.sh / icsbgc.post-deploy.sh for the CPAN-only ones), which "
                "'funsuite setup' does; nothing is installed at run time."
                + perl_env_hint(CASSIS_ENV_VAR, CASSIS_ENV_NAME)
            )

    # MEME/FIMO motif discovery is the CASSIS algorithm: required, not optional. One MEME
    # Suite, 4.11.2, serves every CASSIS run (T257): its versions are verified and recorded.
    binaries = find_meme_binaries()
    for binary, found in binaries.items():
        status["binaries"][binary] = found is not None
        if found is None:
            status["ready"] = False
            status["errors"].append(
                f"Required binary '{binary}' (MEME Suite {MEME_SUPPORTED_VERSION}) not found "
                f"on PATH or in {MEME_DIR_VAR}: 'funsuite setup' creates {MEME_ENV_FILE} "
                f"(conda env '{MEME_ENV_NAME}'; osx-64 under Rosetta 2 on Apple silicon) and stores "
                f"{MEME_DIR_VAR}; or point {MEME_DIR_VAR} at the bin/ of a MEME Suite "
                f"{MEME_SUPPORTED_VERSION}."
                + unset_variable_note(MEME_DIR_VAR)
            )
    versions = meme_suite_versions(binaries)
    status["versions"] = {binary: version for binary, version in versions.items() if version}
    version_problems = meme_suite_version_problems(binaries, versions)
    if version_problems:
        status["ready"] = False
        status["errors"].extend(version_problems)


def _rest_health(
    name: str,
    config_class: Any,
    check: Any,
    settings: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """``check`` of a REST adapter with the settings a run gives it, or with its defaults (T119).

    ``settings`` is a workflow config section (``classyfire:``, ``deeppk:``): the
    config object is built from it by the class's own ``from_mapping``, the reader the CLI flags
    end in, so the gate and the rule's own pre-flight verify the same endpoint and cache
    directory. A section that does not build (a value that is not a number, a ``pred_type`` the
    service does not accept) is not ready, and says so.
    """
    if settings is None:
        return check()
    try:
        config = config_class.from_mapping(dict(settings))
    except (ValueError, TypeError) as exc:
        status = _new_status(name)
        status["ready"] = False
        status["errors"].append(f"Invalid {name} configuration: {exc}")
        return status
    return check(config)


def check_tool_health(
    tool_name: str,
    *,
    host_only: bool = False,
    settings: Mapping[str, Any] | None = None,
    annotation_profile: str | None = None,
    deeptmhmm2: bool = True,
) -> dict[str, Any]:
    """Inspect dependencies, binaries, and asset files for a given tool.

    ``host_only`` (T81) applies to the tools whose Snakemake rule runs in an image
    (:data:`CONTAINER_DEFINITIONS`, starfish since T103): only the host part is checked, the
    assets and clones the job reads from the host and the packages of the running environment.
    The binaries the image carries are the image part, checked by :func:`check_image_health`.

    ``settings`` (T119) applies to the REST services (:data:`REST_SETTINGS_TOOLS`): the workflow
    config section the run will use, so the endpoint, the parameters and the cache directory that
    are verified are the run's own. Without it their defaults are checked, which is what
    ``funsuite setup`` and the web launcher (no such options yet) run with.

    ``annotation_profile`` (T258) applies to antiSMASH only: the profile the run will use
    (``--annotation-profile``, ``antismash.annotation_profile``; ``None``: ``TOOL_DEFAULTS``,
    ``full``, which ``funsuite setup``, ``--check-only`` and a web job run). A profile that runs
    antiSMASH's CASSIS (``full``) needs the MEME Suite 4.11.2 too, which is then verified
    (:func:`mining.antismash_meme_problems`) and its versions recorded.

    ``deeptmhmm2`` (T655) applies to ``interproscan`` only: false verifies the InterProScan run that leaves DeepTMHMM2 out (BGC Annotate's
    ``--no-deeptmhmm2``, ``bgc_annotate.deeptmhmm2.enabled: false``, a web job's ``deeptmhmm2: false``), so that member's data, image and
    engine-memory floor are not demanded. ``True``, the default, is the full installed set, which ``funsuite setup`` and ``--check-only`` run.
    """
    name = tool_name.lower().strip()
    status = _new_status(name)
    if host_only and name not in CONTAINER_DEFINITIONS:
        raise ValueError(
            f"check_tool_health: '{tool_name}' has no image part, so host_only does not apply "
            f"(containerized tools: {', '.join(sorted(CONTAINER_DEFINITIONS))})"
        )
    if settings is not None and name not in REST_SETTINGS_TOOLS:
        raise ValueError(
            f"check_tool_health: '{tool_name}' reads no settings, so settings does not apply "
            f"(REST services: {', '.join(REST_SETTINGS_TOOLS)})"
        )
    if annotation_profile is not None and name != "antismash":
        raise ValueError(
            f"check_tool_health: '{tool_name}' has no annotation profile, so annotation_profile does not "
            "apply (antismash only)"
        )
    if not deeptmhmm2 and name != "interproscan":
        raise ValueError(
            f"check_tool_health: '{tool_name}' runs no DeepTMHMM2, so deeptmhmm2=False does not apply (interproscan only)"
        )

    if name == "antismash":
        # antiSMASH runs from its own environment (FUNSUITE_ANTISMASH_ENV, else this one).
        found = find_antismash_binaries()
        status["binaries"].update({binary: path is not None for binary, path in found.items()})
        problem = antismash_binaries_problem(found)
        if problem:
            status["ready"] = False
            status["errors"].append(problem)
        if found["antismash"] is not None:
            # nrpys is antiSMASH's NRPS/PKS predictor, probed in antiSMASH's interpreter; a
            # broken build (e.g. the bioconda noarch wheel on macOS arm64) is an installation
            # problem reported here, never repaired.
            nrpys_error = check_nrpys_import(antismash_python(found))
            status["packages"]["nrpys"] = nrpys_error is None
            if nrpys_error:
                status["ready"] = False
                status["errors"].append(nrpys_error)

        db_ready = check_antismash_databases()
        status["assets"]["databases"] = db_ready
        if not db_ready:
            status["ready"] = False
            status["errors"].append(
                f"antiSMASH databases ({', '.join(REQUIRED_ANTISMASH_DATABASES)}) not found in "
                f"{antismash_database_dir()}. Run 'funsuite setup' during installation to download "
                "them, or point FUNSUITE_ANTISMASH_DIR at an existing antiSMASH database root."
                + asset_root_hint("antismash")
            )
        else:
            # T536: antiSMASH reads the newest KnownClusterBlast directory; it must be the MIBiG 5.0rc1 build, never antiSMASH's
            # own 4.0 by default.
            from .kcb_mibig5 import newest_database_problem

            kcb_problem = newest_database_problem()
            status["assets"]["knownclusterblast_mibig5"] = kcb_problem is None
            if kcb_problem:
                status["ready"] = False
                status["errors"].append(kcb_problem)

        # The default profile (`full`, T258) runs antiSMASH's CASSIS with the one MEME Suite 4.11.2
        # (T257), given to antiSMASH through --executable-paths: verified, and its versions recorded.
        try:
            runs_cassis = antismash_runs_cassis(antismash_profile(annotation_profile))
        except ValueError as exc:
            status["ready"] = False
            status["errors"].append(str(exc))
            runs_cassis = False
        if runs_cassis:
            meme = antismash_meme_binaries()
            status["binaries"].update({binary: path is not None for binary, path in meme.items()})
            versions = meme_suite_versions(meme)
            status["versions"] = {binary: version for binary, version in versions.items() if version}
            meme_problems = antismash_meme_problems(meme, versions)
            if meme_problems:
                status["ready"] = False
                status["errors"].extend(meme_problems)

    elif name == "corefinder":
        # The driver's runtime, probed in the interpreter of FUNSUITE_COREFINDER_ENV (the
        # funsuite-corefinder env; else this one), with the transformers<5 pin (T86).
        packages = corefinder_package_status()
        status["packages"].update(packages)
        missing = [pkg for pkg, present in packages.items() if not present]
        if missing:
            status["ready"] = False
            status["errors"].append(
                f"CoreFinder packages missing for {corefinder_python()}: {', '.join(missing)}. "
                + corefinder_env_hint()
            )
        if status["packages"]["transformers"]:
            pin_error = transformers_pin_error()
            status["packages"]["transformers<5"] = pin_error is None
            if pin_error:
                status["ready"] = False
                status["errors"].append(pin_error)

        assets = corefinder_assets_dir()
        source_ready = (assets / "source" / "main.py").is_file()
        model_missing = missing_model_files(assets / "model")
        esm_missing = missing_esm_files(assets)
        status["assets"]["source"] = source_ready
        status["assets"]["model"] = not model_missing
        status["assets"]["esm2"] = not esm_missing
        if not source_ready or model_missing:
            status["ready"] = False
            status["errors"].append(
                f"CoreFinder source code or model weights missing in {assets}. Run 'funsuite setup' during installation."
                + asset_root_hint("corefinder")
            )
        if esm_missing:
            status["ready"] = False
            status["errors"].append(
                f"ESM-2 embedder snapshot missing in {assets / 'huggingface'} "
                f"({', '.join(esm_missing)}). Run 'funsuite setup' during installation; "
                "CoreFinder runs offline and never downloads it."
                + asset_root_hint("corefinder")
            )

    elif name == "fbgm":
        # Probed in the f-BGM environment's interpreter (FUNSUITE_FBGM_ENV, else this one).
        packages = fbgm_package_status(
            {
                "torch": "torch",
                "Bio": "biopython",
                "pandas": "pandas",
                "numpy": "numpy",
                "pygustus": "pygustus",
                "pkg_resources": "setuptools<81 (pkg_resources, which pygustus imports)",  # T666
                "pyhmmer": "pyhmmer",
                "esm": "fair-esm",
                "bokeh": "bokeh",
                "plotly": "plotly",
            }
        )
        status["packages"].update(packages)
        packages_problem = fbgm_packages_problem(packages)
        if packages_problem:
            status["ready"] = False
            status["errors"].append(packages_problem)

        # Clone at the pinned commit with its edits, Figshare files, AUGUSTUS config.
        for key, problems in fbgm_asset_problems().items():
            status["assets"][key] = not problems
            if problems:
                status["ready"] = False
                status["errors"].extend(problems)

    elif name == "funbgcex":
        # Binaries in the bin/ of FUNSUITE_FUNBGCEX_ENV (the funsuite-funbgcex env; else on
        # PATH) and packages probed in its interpreter (T86).
        found = funbgcex_binaries()
        status["binaries"].update({binary: path is not None for binary, path in found.items()})
        binaries_problem = funbgcex_binaries_problem(found)
        if binaries_problem:
            status["ready"] = False
            status["errors"].append(binaries_problem)

        packages = funbgcex_package_status()
        status["packages"].update(packages)
        missing = [pkg for pkg, present in packages.items() if not present]
        if missing:
            status["ready"] = False
            status["errors"].append(
                f"FunBGCeX packages missing for {funbgcex_python()}: {', '.join(missing)}."
            )

        # Only the pinned package runs (T47); its wheel ships the databases, so they are
        # checked only where the package is installed.
        package_problem = funbgcex_package_problem()
        status["packages"]["funbgcex"] = package_problem is None
        if package_problem:
            status["ready"] = False
            status["errors"].append(package_problem)
        else:
            assets_ready = check_funbgcex_assets()
            status["assets"]["databases"] = assets_ready
            if not assets_ready:
                status["ready"] = False
                status["errors"].append(
                    "FunBGCeX package data incomplete (funbgcex/data lacks one of "
                    f"{', '.join(FUNBGCEX_DATA_FILES)}). Recreate workflow/envs/funbgcex.yaml."
                )
        if not status["ready"]:
            status["errors"].append(funbgcex_env_hint())

    elif name == "icsbgc":
        ics_modules = {
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        _check_packages(status, ics_modules)

        assets = icsbgc_assets_dir()
        assets_ready = check_icsbgc_assets()
        status["assets"]["databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"ICS BGC assets (PF05141.hmm / pfam_biosynthetic.txt) missing in {assets}. Run 'funsuite setup' or 'funsuite bootstrap-icsbgc'."
                + asset_root_hint("icsbgc")
            )

        # cassis.pl delimits every anchor (T36): the CASSIS stack (clone, perl with its
        # modules, meme/fimo) is required, and so is the antiSMASH databases' pressed Pfam-A.hmm,
        # whose search flags the flanking genes of a delimited locus (T309); `funsuite icsbgc
        # --skip-cassis` verifies without either through prepare_icsbgc. `hmmpress` is recorded
        # for information.
        pfam_problem = flank_pfam_problem()
        status["assets"]["antismash_pfam"] = pfam_problem is None
        if pfam_problem:
            status["ready"] = False
            status["errors"].append(pfam_problem)
        _check_cassis_stack(status)
        _check_binaries(status, "icsbgc")

    elif name == "cassis":
        # Upstream cassis.pl (T32): biopython prepares its two input files; the clone must
        # hold cassis.pl and cassis_meme.pl; perl must load the modules they import; and the
        # MEME Suite binaries must resolve (PATH or FUNSUITE_MEME_DIR). Nothing is downloaded.
        _check_packages(status, {"Bio": "biopython"})
        _check_cassis_stack(status)

    elif name == "smips":
        # The wrapper (T35) runs InterProScan on the proteome and the upstream smips.pl on its
        # TSV: ready only with biopython, the smips.pl clone, a perl that loads the modules
        # smips.pl imports and compiles it (perl < 5.24, workflow/envs/smips.yaml), and
        # InterProScan 6 (T80, T255): the install of FUNSUITE_INTERPROSCAN_DIR or funsuite setup at
        # release 6.0.3.0, every data directory and image a run of SMIPS's five members would
        # otherwise download, and Nextflow >= 25.10.4 on a Java its launcher accepts. A TSV computed
        # elsewhere (--interproscan-tsv) is verified by prepare_smips instead.
        _check_packages(status, {"Bio": "biopython"})

        retired = retired_cassis_dir_problem()
        if retired:
            status["ready"] = False
            status["errors"].append(retired)

        smips_script = upstream_smips_script()
        status["assets"]["models_and_databases"] = smips_script is not None
        if smips_script is None:
            status["ready"] = False
            status["errors"].append(
                f"Upstream SMIPS clone missing ({upstream_smips_dir() / 'smips.pl'}). Run "
                "'funsuite setup' or 'funsuite bootstrap-cassis'."
                + asset_root_hint("smips_clone")
            )

        # The perl of FUNSUITE_SMIPS_ENV when set (strict), else the one on PATH.
        perl = perl_executable(SMIPS_ENV_VAR)
        status["binaries"]["perl"] = perl is not None
        if perl is None:
            status["ready"] = False
            status["errors"].append(
                f"Required binary 'perl' not found on {_env_location(SMIPS_ENV_VAR)}: it comes "
                f"from {SMIPS_ENV_FILE} (conda env '{SMIPS_ENV_NAME}', perl < "
                f"{SMIPS_PERL_MAX_VERSION}), which 'funsuite setup' creates and stores as "
                f"{SMIPS_ENV_VAR} in every funsuite environment."
            )
        else:
            missing_modules = check_cassis_perl_modules(perl, SMIPS_PERL_MODULES)
            status["assets"]["perl_modules"] = not missing_modules
            if missing_modules:
                status["ready"] = False
                status["errors"].append(
                    "Perl modules required by smips.pl are missing: "
                    f"{', '.join(missing_modules)}. They are installed when "
                    "workflow/envs/smips.yaml is created (plus smips.post-deploy.sh for "
                    "Text::Autoformat); nothing is installed at run time."
                    + perl_env_hint(SMIPS_ENV_VAR, SMIPS_ENV_NAME)
                )
            elif smips_script is not None:
                compile_error = smips_pl_compile_error(perl, smips_script)
                status["assets"]["smips_pl_compiles"] = compile_error is None
                if compile_error:
                    status["ready"] = False
                    status["errors"].append(
                        f"smips.pl does not compile with {perl}: {compile_error}. smips.pl "
                        f"uses 'keys $hashref', which perl {SMIPS_PERL_MAX_VERSION}+ rejects; "
                        f"use the perl < {SMIPS_PERL_MAX_VERSION} of {SMIPS_ENV_FILE} "
                        f"(conda env '{SMIPS_ENV_NAME}', {SMIPS_ENV_VAR})."
                        + perl_env_hint(SMIPS_ENV_VAR, SMIPS_ENV_NAME)
                    )

        interproscan = check_interproscan(applications=SMIPS_APPLICATIONS)
        status["binaries"]["nextflow"] = not interproscan["nextflow"]
        status["assets"]["interproscan_pipeline"] = not interproscan["interproscan_pipeline"]
        for key in ("interproscan_data", "interproscan_containers", "interproscan_native"):
            # evaluated only when an install was found; a reported problem always counts (SMIPS runs
            # no licensed member, so the licensed configuration is the `interproscan` tool's check). A native
            # install's item (T656) is part of a container install's record only when it reports a problem.
            problems_of_key = interproscan.get(key, [])
            if key == "interproscan_native" and not problems_of_key:
                continue
            if not interproscan["interproscan_pipeline"] or problems_of_key:
                status["assets"][key] = not problems_of_key
        for problems in interproscan.values():
            if problems:
                status["ready"] = False
                status["errors"].extend(problems)

    elif name == "starfish":
        # biopython reads the gene models through consolidation/genome_io.py.
        _check_packages(status, {"Bio": "biopython"})

        # BGC Mining reads the YR pair. Gene Prediction's six gene families (T569) read every pinned file of db/: `bootstrap_starfish` pins and checks them all at
        # setup, and Gene Prediction's `--starfish` pre-flight (`verify_starfish_dependencies(families=True)`) names a missing one.
        assets_ready = check_starfish_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"starfish assets ({', '.join(REQUIRED_STARFISH_ASSETS)}) missing in "
                f"{get_starfish_db_dir()}. Run 'funsuite setup' or 'funsuite bootstrap-starfish'."
                + asset_root_hint("starfish")
            )

        # The single-genome chain (annotate -> consolidate -> sketch + family hmmsearch): what
        # `starfish annotate` checks for (main/annotate:85) plus the dispatcher, all in the
        # FUNSUITE_STARFISH_ENV toolkit when it is set, else on PATH (T79). `cnef` (only
        # `flank`) and `blastn` (only `insert`/`extend`) are out of the single-genome scope.
        # In an image (host_only, T81) they are the image part.
        if not host_only:
            found = find_starfish_binaries()
            status["binaries"].update({binary: path is not None for binary, path in found.items()})
            problem = starfish_binaries_problem(found)
            if problem:
                status["ready"] = False
                status["errors"].append(problem)

    elif name == "bigscape":
        # What the run needs: `big_scape` 2.x importable by the BiG-SCAPE environment's interpreter
        # (FUNSUITE_BIGSCAPE_ENV, else this one), which runs it through the seeding launcher (T135);
        # a `bigscape` executable elsewhere does not count.
        from .bigscape import bigscape_runtime_problem

        runtime_problem = bigscape_runtime_problem()
        status["packages"]["big_scape"] = runtime_problem is None
        if runtime_problem:
            status["ready"] = False
            status["errors"].append(runtime_problem)

        from .bigscape import (
            RetiredVariableError,
            find_bigscape_reference_dir,
            find_pfam_database,
            pfam_is_pressed,
        )

        # An explicit FUNSUITE_PFAM_PATH / PFAM_PATH or FUNSUITE_BIGSCAPE_REFERENCE_DIR is used alone:
        # a wrong one fails here, naming the variable, instead of being replaced (T99). The retired
        # FUNSUITE_BIGSCAPE_MIBIG (T130) fails here too, naming its replacement.
        try:
            pfam_path = find_pfam_database()
            status["assets"]["pfam"] = pfam_path.is_file()
            # BiG-SCAPE presses an unpressed Pfam-A.hmm at the start of a run (~1.5 GB).
            status["assets"]["pfam_pressed"] = pfam_is_pressed(pfam_path)
            if not status["assets"]["pfam_pressed"]:
                status["ready"] = False
                status["errors"].append(
                    f"{pfam_path} is not pressed (no .h3f/.h3i/.h3m/.h3p next to it), so "
                    "BiG-SCAPE would press it at run time. Run 'funsuite setup' or "
                    "'funsuite bootstrap-bigscape' during installation."
                )
        except FileNotFoundError as err:
            status["assets"]["pfam"] = False
            status["ready"] = False
            status["errors"].append(str(err))
        # The reference set is optional: only a named directory that holds no .gbk fails.
        try:
            reference_dir = find_bigscape_reference_dir()
            if reference_dir is not None:
                status["assets"]["reference_dir"] = True
        except (FileNotFoundError, RetiredVariableError) as err:
            status["assets"]["reference_dir"] = False
            status["ready"] = False
            status["errors"].append(str(err))
        # The MIBiG set every run compares with (T451): the pinned release, every file at its recorded size (`funsuite setup`
        # compares each file's sha256 when it installs the set) and BiG-SCAPE's own package directory linked to it.
        from .bigscape import mibig_references_problem

        mibig_problem = mibig_references_problem()
        status["assets"]["mibig_references"] = mibig_problem is None
        if mibig_problem:
            status["ready"] = False
            status["errors"].append(mibig_problem)

    elif name == "mibig_blast":
        # KnownClusterBlast runs DIAMOND (FUNSUITE_MIBIG_BLAST_ENV, else this environment)
        # against proteins.dmnd; blastp is only reported.
        from .mibig_blast import diamond_binary_problem, resolve_binary

        diamond_problem = diamond_binary_problem()
        status["binaries"]["diamond"] = diamond_problem is None
        status["binaries"]["blastp"] = resolve_binary("blastp") is not None
        if diamond_problem:
            status["ready"] = False
            status["errors"].append(diamond_problem)

        try:
            from .mibig_blast import find_mibig_database

            dmnd, _, clusters = find_mibig_database()
            status["assets"]["mibig_dmnd"] = dmnd.is_file()
            status["assets"]["clusters_txt"] = clusters.is_file()
            if not (os.environ.get("FUNSUITE_MIBIG_DIR") or os.environ.get("MIBIG_DB_DIR")):
                # T536: without a directory named by the user, the search reads antiSMASH's newest KnownClusterBlast data, which must
                # be the MIBiG 5.0rc1 build (an explicit directory is the user's own data and is used alone).
                from .kcb_mibig5 import resolved_database_problem

                kcb_problem = resolved_database_problem(clusters)
                status["assets"]["knownclusterblast_mibig5"] = kcb_problem is None
                if kcb_problem:
                    status["ready"] = False
                    status["errors"].append(kcb_problem)
        except FileNotFoundError as err:
            # The lookup's own message names what was searched, including an explicit
            # --mibig-dir / FUNSUITE_MIBIG_DIR / mibig_blast.database_dir that lacks it (T73).
            status["assets"]["mibig_dmnd"] = False
            status["ready"] = False
            status["errors"].append(str(err))

    elif name == "maspr":
        # Upstream MASPR (T37): pinned clone, model, platform aden_predict, ESM-2 650M in the
        # torch hub cache, and the helper environment's packages (probed in its interpreter).
        return check_maspr_health()

    elif name == "paras":
        # Upstream PARAS / PARASECT (T232): the four Zenodo models and their metadata file (size and
        # sha256), the helper environment's programs (hmmpfam2, hmmscan, muscle), packages and pinned
        # versions (paras, scikit-learn), probed in its interpreter; nothing runs.
        return check_paras_health()

    elif name == "interproscan":
        # InterProScan 6.0.3.0 (T255): the release, every free member's data and images at their pinned
        # digests, licensed.conf matching the licensed copies installed, and Nextflow. A licensed member
        # that is not installed is a note, never a failure (decision 39).
        return check_interproscan_health() if deeptmhmm2 else check_interproscan_health(deeptmhmm2=False)
    elif name == "signalp6":
        # SignalP 6.0 fast from the user's licensed copy (T293): the installed copy's manifest, layout and
        # file sizes. Not installed: "not installed (licensed, optional)" (`optional` in the record).
        return check_signalp6_health()

    elif name == "phobius":
        # Phobius 1.01 from the user's licensed copy (T306): the installed copy's manifest, layout (phobius.pl unedited, the 64-bit
        # decoder, the model) and file sizes. Not installed: "not installed (licensed, optional)" (`optional` in the record).
        return check_phobius_health()

    elif name == "deeploc2":
        # DeepLoc 2.1 from the user's licensed copy (T293): the copy, funsuite-deeploc2's packages and
        # pinned versions (probed in its interpreter) and the ESM-1b files in torch's hub cache (sizes).
        return check_deeploc2_health()

    elif name == "targetp":
        # TargetP 2.0 from the user's licensed copy (T681): the installed copy's manifest, layout (bin/targetp, executable, not the macOS build) and
        # file sizes, then (T706) the program is loaded: `targetp -version` natively on Linux x86-64, in the pinned container elsewhere.
        # Not chosen at setup: "not chosen at setup" (`optional` in the record). Nothing else is run.
        return check_targetp_health()

    elif name == "catalytic_integrity":
        # The integrity check's annotator (T277, T820): the rules parse, pyhmmer imports and the installed Pfam models are
        # exactly the pinned ones (version, checksum, sha256); nothing runs.
        from .catalytic_rules import check_catalytic_integrity_health

        return check_catalytic_integrity_health()

    elif name == "kcb_mibig5":
        # The KnownClusterBlast data of MIBiG 5.0rc1 (T536): the newest directory of the antiSMASH database root is the 5.0 build
        # these pins make, with its manifest and every file intact; nothing is downloaded or run.
        from .kcb_mibig5 import check_kcb_mibig5_health

        return check_kcb_mibig5_health()

    elif name == "mmseqs2":
        # MMseqs2 of BGC Annotate's p450 annotator (T278): its helper env, `mmseqs` in its bin/ and the pinned version
        # (`mmseqs version`); nothing is downloaded.
        from .mmseqs2 import check_mmseqs2_health

        return check_mmseqs2_health()

    elif name == "effectorp":
        # EffectorP 3.0 and WEKA 3.8.4 of BGC Annotate's effector_predict annotator (T682): the pinned files (size; sha256 in setup and --check-only), the
        # helper environment's interpreter and its OpenJDK (`java -version`); nothing else runs and nothing is downloaded.
        return check_effectorp_health()

    elif name == "localizer":
        # LOCALIZER and WEKA 3.6.12 of BGC Annotate's host_localization annotator (T831): the pinned files (size; sha256 in setup and --check-only), the pepstats
        # launcher FunSuite writes, and the helper environment's interpreter, OpenJDK, perl and EMBOSS at their pinned versions; nothing else runs and nothing is
        # downloaded.
        return check_localizer_health()

    elif name == "funvfpred":
        # FunVFPred of BGC Annotate's funvfpred annotator (T683): the pinned files (size; the sha256 of the executed ones, and every one in setup and --check-only), the helper
        # environment's interpreter, its packages at their pinned versions and the requirements of tape-proteins; nothing runs and nothing is downloaded.
        return check_funvfpred_health()

    elif name == "baktfold":
        # Baktfold of the structure search (T287): the 52 database files and the ProstT5 cache layout (size; sha256 in setup and --check-only), the helper environment's baktfold and foldseek programs
        # and the versions of Baktfold, pholdlib, PyTorch, transformers and Foldseek (read from the packages' metadata); nothing runs and nothing is downloaded.
        return check_baktfold_health()

    elif name == "baktfold_labels":
        # The label tables for Baktfold's hits (T786): the manifest written by this package's builder (the pinned InterPro and Pfam inputs, the rule version, the Baktfold database it was made from and
        # the pinned expected result) and the two tables at the sizes it records (setup and --check-only add their content hashes); nothing runs and nothing is downloaded.
        return check_baktfold_labels_health()

    elif name == "hitec":
        # HIT-EC of BGC Annotate's ec_predictor_hitec annotator (T471): the pinned checkpoint and code files (size and sha256),
        # the helper environment's interpreter, packages and pinned versions (probed in its interpreter); nothing runs.
        return check_hitec_health()

    elif name == "geneml":
        # geneML of Gene Prediction (T548): its helper environment's interpreter and `geneml` command, the packages at their pinned versions and the
        # trained model of the wheel (size; setup and --check-only compare the sha256 too, verify_tool); nothing runs.
        return check_geneml_health()

    elif name == "tiberius":
        # Tiberius of Gene Prediction (T548): its helper environment, the packages at their pinned versions (Tiberius' version string among them)
        # and the `fungi` weights, model files and tag files (size; setup and --check-only compare the sha256 too, verify_tool); nothing runs.
        return check_tiberius_health()

    elif name == "vipsania":
        # Vipsania of Gene Prediction (T555): its helper environment, the packages at their pinned versions (Vipsania's own among them) and the `fh1kg88z` weights
        # and configuration (size; setup and --check-only compare the sha256 too, verify_tool); nothing runs.
        return check_vipsania_health()

    elif name == "helixer":
        # Helixer + HelixerPost of Gene Prediction (T556): the helper environment, the packages at their pinned versions (Helixer's own among them), the HDF5 HelixerPost shares with h5py,
        # the programs Helixer.py runs by name (helixer_post_bin must print its usage) and the model (size; setup and --check-only compare the sha256 too, verify_tool); nothing runs.
        return check_helixer_health()

    elif name == "annevo":
        # ANNEVO of Gene Prediction (T557): an opted-out user gets `ready: False` with the opt-out message; otherwise the helper environment, the packages at their pinned versions and the 13 pinned files
        # (size; setup and --check-only compare the sha256 too, verify_tool); nothing runs.
        return check_annevo_health()
    elif name == "metaeuk":
        # MetaEuk of Gene Prediction (T562): its helper environment, `metaeuk` in its bin/ and the pinned version; nothing runs but `metaeuk version`.
        return check_metaeuk_health()

    elif name == "minimap2":
        # minimap2 and GenomeTools of Gene Prediction's host models (T564): their helper environment, both programs in its bin/ and the pinned versions;
        # nothing runs but the two version probes.
        return check_minimap2_health()

    elif name == "miniprot":
        # miniprot of Gene Prediction's protein alignment (T558): its helper environment, `miniprot` in its bin/ and the pinned version; nothing runs but `miniprot --version`.
        return check_miniprot_health()

    elif name == "tsebra":
        # TSEBRA of Gene Prediction's strategy `combined` (T559): its helper environment, `tsebra.py` in its bin/, the pinned version of the conda package and an answer to `--help`.
        return check_tsebra_health()

    elif name == "evm":
        # EVidenceModeler of Gene Prediction's strategy `combined_evm` (T559): its helper environment, the driver, EvmUtils/ and perl, the pinned version of the package and `--version`.
        return check_evm_health()

    elif name == "orthodb_pezizomycotina":
        # The OrthoDB v13.0 Pezizomycotina partition of Gene Prediction (T562): its manifest, the organism list it was selected with and the file's size
        # (setup and --check-only compare the md5 and sha256 too, verify_tool); nothing is read but those and nothing is downloaded.
        return check_orthodb_health()

    elif name == "gene_evidence":
        # The light set and the MetaEuk target database of Gene Prediction (T562): sizes of the files, the manifest against the installed partition,
        # refhits databases and MetaEuk version (setup and --check-only compare every sha256 too, verify_tool).
        return check_gene_evidence_health()

    elif name == "contp":
        # ConTP of BGC Annotate's contp annotator (T540): the ten pinned files (size and sha256), ESM-2 650M in torch's hub cache (size), the
        # helper environment's interpreter, packages and pinned versions (probed in its interpreter); nothing runs.
        return check_contp_health()

    elif name == "refhits":
        # The characterized references of BGC Annotate's reference_homology annotator (T270): DIAMOND (funsuite-mibig-blast, at the
        # version that built the databases, T487) and the four databases and their benchmark copies built from the pinned sources (the manifest's pins, every file
        # at its recorded size; T491: the MIBiG 5.0rc1 content manifest and the sha256 of the NCBI Taxonomy archive its fungal
        # scope was resolved with); nothing runs. That is all the pre-flight asks of the taxonomy: the installed taxdump index
        # is read by setup only, so required_tools_for_step does not list "taxdump" for the annotator.
        from .refhits_db import check_refhits_health

        return check_refhits_health()

    elif name == "eggnog":
        # eggNOG-mapper 3.0.0-beta6 of BGC Annotate's eggnog_mapper annotator (T271): its helper env (the package and
        # DIAMOND 2.1.24, their versions probed there) and the eggNOG 7 data (the manifest's pins, every file at its pinned
        # size, the Fungi-only DIAMOND database of T594 among them; the sha256 are checked by setup); nothing is downloaded.
        from .eggnog import check_eggnog_health

        return check_eggnog_health()

    elif name == "kofamscan":
        # KofamScan 1.3.0 of BGC Annotate's kofamscan annotator (T492): its helper env (exec_annotation, hmmsearch, ruby and
        # parallel, their versions probed there) and the KOfam files (the manifest's pins, ko_list's sha256 and the profile
        # directory's names and sizes); nothing is downloaded.
        from .kofamscan import check_kofamscan_health

        return check_kofamscan_health()

    elif name == "dbcan":
        # run_dbcan 5.2.9 of BGC Annotate's dbcan annotator (T272): its helper env (dbcan, pyhmmer and DIAMOND, their
        # versions probed there) and the dbCAN databases (the manifest's pins, every file at its pinned size; the sha256 are
        # checked by setup); nothing is downloaded.
        from .dbcan import check_dbcan_health

        return check_dbcan_health()

    elif name == "cupp":
        # CUPP 4.0.0 of BGC Annotate's opt-in cupp annotator (T339): the installation's pins, every file at its pinned size
        # (the sha256 are checked by setup) and this platform's binary, which must state the pinned version; nothing is
        # downloaded.
        from .cupp import check_cupp_health

        return check_cupp_health()

    elif name == "merops":
        # The MEROPS peptidase units of BGC Annotate's merops annotator (T273): DIAMOND (funsuite-mibig-blast) and the
        # database built from the pinned library and family table (the manifest's pins, every file at its recorded size);
        # nothing runs.
        from .merops_db import check_merops_health

        return check_merops_health()

    elif name == "tcdb":
        # The TCDB proteins of BGC Annotate's tcdb annotator (T274): DIAMOND (funsuite-mibig-blast) and the database built
        # from the pinned snapshot (the manifest's pins, every file at its recorded size, the leakage list of the benchmark
        # copy); nothing runs.
        from .tcdb_db import check_tcdb_health

        return check_tcdb_health()

    elif name == "phibase":
        # The PHI-base 4.19 database of the virulence submodule (T678): DIAMOND (funsuite-mibig-blast) and the three databases built from the pinned release files (the
        # manifest's pins, every file at its recorded size, the NCBI Taxonomy snapshot the groups were read from); funsuite setup and --check-only add every sha256.
        # Nothing runs and nothing is downloaded. BGC Annotate's phibase annotator lists it, with taxdump, in required_tools_for_step (T679).
        from .phibase_db import check_phibase_health

        return check_phibase_health()

    elif name == "taxdump":
        # The NCBI Taxonomy index (T458): the manifest written by this package's builder from the pinned archive, the index file at
        # the size it records and whose meta table names that archive; nothing runs and nothing is downloaded. No step lists it
        # in required_tools_for_step for reference_homology since T437; the refhits setup step requires it too (T491).
        from .taxdump_db import check_taxdump_health

        return check_taxdump_health()

    elif name == "enzyme":
        # The ENZYME nomenclature (T489): the manifest written by this package's builder for the pinned release and both files
        # at their pinned size and sha256; nothing runs and nothing is downloaded. The annotators that carry EC numbers list it
        # in required_tools.
        from .enzyme_db import check_enzyme_health

        return check_enzyme_health()

    elif name == "curated_bgc":
        # The curated BGC reference tables (T596, T597): the manifest written by this package's builder for these pins, the five tables at their recorded
        # size and sha256, the pinned NCBI Taxonomy and the refhits databases they were built from; nothing runs and nothing is downloaded. Since T598
        # BGC Annotate's reference_homology lists it (required_tools_for_step), so a run without the tables stops here naming `funsuite setup --tools curated_bgc`.
        from .curated_bgc import check_curated_bgc_health

        return check_curated_bgc_health()

    elif name == "pfam":
        # The Pfam-A release of Gene Prediction's domain scan (T567): the manifest written by this package's builder for the pinned release and Pfam-A.hmm there (a link to InterProScan's
        # copy is followed) at its pinned size with the HMMER3 header; nothing runs and nothing is downloaded. The combining strategies list it.
        from .pfam_db import check_pfam_health

        return check_pfam_health()

    elif name == "go":
        # The Gene Ontology (T483): the manifest written by this package's builder for the pinned release and go-basic.obo at its
        # pinned size and sha256; nothing runs and nothing is downloaded. The annotators that carry GO terms list it in
        # required_tools.
        from .go_db import check_go_health

        return check_go_health()

    elif name == "busco_lineages":
        # The BUSCO odb12.2 lineage datasets (T691, T701): pyhmmer at HMMER 3.4's version, the manifest written by this package's builder for the pinned
        # datasets and each dataset's kept files (count, bytes, names and sizes, dataset.cfg); nothing runs and nothing is downloaded. funsuite setup
        # and --check-only add the sha256 of every kept file (DEEP_SHA256_CHECKS).
        from .busco_lineages import check_busco_lineages_health

        return check_busco_lineages_health()

    elif name == "tf_known_regulators":
        # The known regulators of the transcription-factor annotator (T276): DIAMOND (funsuite-mibig-blast) and the database
        # built from the package's pinned list (its manifest, the pinned sequence keys); nothing runs.
        from .tf_known_regulators import check_tf_known_regulators_health

        return check_tf_known_regulators_health()

    elif name == "stachelhaus_nn":
        # The FunSuite Stachelhaus-NN matcher: its only asset is the A-domain reference table
        # `funsuite setup` downloads from MASPR (T72; no packages, no weights). It must carry
        # the pinned sha256 and 21 fields per row.
        from .chemical_structure import stachelhaus_reference_problem

        problem = stachelhaus_reference_problem()
        status["assets"]["reference_tsv"] = problem is None
        if problem:
            status["ready"] = False
            status["errors"].append(problem)

    elif name == "raichu":
        _check_packages(
            status,
            {
                "raichu": "raichu",
                "pikachu": "pikachu-chem",
                "timeout_decorator": "timeout-decorator",
            },
        )

    elif name == CHEMICAL_STRUCTURE:
        # Chemical Structure (ensemble engine): Stachelhaus-NN matcher + RAIChU + BGC-MAP. The Snakemake
        # gate substitutes `required_tools_for_step("chemical_structure", engine=...)` for another engine.
        return _composite_health(name, required_tools_for_step(CHEMICAL_STRUCTURE))

    elif name == CHEMICAL_CLASSIFICATION:
        # Chemical Classification: the NP-Classifier clone, models and helper environment (FUNSUITE_NPCLASSIFIER_ENV's
        # interpreter, T191) and the ClassyFire REST adapter (endpoint URLs, cache directory and the
        # rdkit package of the running environment; no local assets). BGC-MAC (checkpoints and ESM-2
        # 650M weights, packages probed in FUNSUITE_BGC_MAC_MAP_ENV's interpreter; opt-in since
        # decision 55, T455) and CHAMOIS (FUNSUITE_CHAMOIS_ENV, opt-in since T101) are not part of
        # this gate; a run that asks for either verifies `bgc_mac_map` / `chamois` too, and
        # `funsuite setup` installs and checks each as its own step.
        return _composite_health(name, required_tools_for_step(CHEMICAL_CLASSIFICATION))

    elif name == BIOACTIVITY_PROPERTIES:
        # Bioactivity & Properties' PIKAChU molecular weight and its RDKit check for a SMILES with a wildcard atom
        # (T113: such a fragment is withheld from every scorer); ADMET-AI is the separate
        # "admet_ai" gate that ``required_tools_for_step("bioactivity_properties")`` adds unless --skip-admet-ai.
        _check_packages(status, {"pikachu": "pikachu-chem", "rdkit": "rdkit"})

    elif name == "admet_ai":
        # ADMET-AI (T40): the upstream `admet_predict` console script and the packages it imports.
        # The Chemprop ensembles and the DrugBank reference set ship inside the admet-ai wheel
        # (nothing is downloaded), so the asset check only confirms the installed package is
        # complete. All of it lives in workflow/envs/admet_ai.yaml, reached through
        # FUNSUITE_ADMET_AI_ENV: the binary is looked up in its bin/ and the packages are probed
        # in its interpreter (T86); unset, in the running environment.
        from .admet_ai import (
            admet_ai_env_hint,
            admet_ai_package_status,
            admet_ai_python,
            admet_ai_version,
            admet_predict_path,
            missing_admet_ai_assets,
        )

        found = admet_predict_path() is not None
        status["binaries"]["admet_predict"] = found
        if not found:
            status["ready"] = False
            status["errors"].append(
                f"Required binary 'admet_predict' not found: {admet_ai_env_hint()}."
            )
        packages = admet_ai_package_status()
        status["packages"].update(packages)
        absent = [pkg for pkg, present in packages.items() if not present]
        if absent:
            status["ready"] = False
            status["errors"].append(
                f"ADMET-AI packages missing for {admet_ai_python()}: {', '.join(absent)}. "
                f"{admet_ai_env_hint()}."
            )
        if status["packages"]["admet-ai"]:
            missing = missing_admet_ai_assets()
            status["assets"]["bundled_models_and_data"] = not missing
            status["version"] = admet_ai_version()
            if missing:
                status["ready"] = False
                status["errors"].append(
                    f"ADMET-AI package incomplete ({', '.join(missing)}): recreate the environment "
                    "from workflow/envs/admet_ai.yaml (the weights ship inside the admet-ai wheel; "
                    "nothing is downloaded at run time)."
                )

    elif name in ("consolidate", "consolidation"):
        _check_packages(status, {"Bio": "biopython", "pydantic": "pydantic"})

    elif name in ("bgc_mac_map", "bgc_mac", "bgc_map"):
        # The clone and the published weights here; the packages in the interpreter of
        # FUNSUITE_BGC_MAC_MAP_ENV (the funsuite-bgc-mac-map env; unset, this one), T85.
        from .bgc_mac_map import check_bgc_mac_map_assets

        return check_bgc_mac_map_assets()

    elif name == "npclassifier":
        # Upstream NP-Classifier (T191): pinned clone, the three Zenodo models (size and sha256),
        # and the helper environment's packages (probed in its interpreter); nothing runs.
        return check_npclassifier_health()

    elif name == "classyfire":
        # REST service (T39): nothing is installed locally beyond rdkit (InChIKeys). The check
        # validates the package, the host URLs and the cache directory without touching the
        # network; reachability is probed once by `funsuite setup` and known at run time.
        from .classyfire import ClassyFireConfig, check_classyfire_health

        return _rest_health(name, ClassyFireConfig, check_classyfire_health, settings)

    elif name == "deeppk":
        # REST service (T91): nothing is installed locally beyond rdkit (cache keys). The check
        # validates the package, the endpoint URL, pred_type and the cache directory without
        # touching the network; an unreachable service stops Bioactivity & Properties at run time.
        from .deeppk import DeepPKConfig, check_deeppk_health

        return _rest_health(name, DeepPKConfig, check_deeppk_health, settings)

    elif name == "chamois":
        # CHAMOIS (T51): the upstream `chamois` command, the packages it and the AnnData export
        # import, and the model and Pfam HMMs bundled in the package (nothing is downloaded).
        # All of it lives in workflow/envs/chamois.yaml, reached through FUNSUITE_CHAMOIS_ENV:
        # the binary is looked up in its bin/ and the packages are probed in its interpreter;
        # unset, in the running environment.
        from .chamois import check_chamois_health

        return check_chamois_health()

    else:
        status["ready"] = False
        status["errors"].append(
            f"Unknown tool '{tool_name}'. Known tools: {', '.join(sorted(KNOWN_TOOLS))}"
        )

    return status


def _run_setup_instruction() -> str:
    """The last line of a pre-flight failure: what to do about it.

    ``Please run 'funsuite setup'`` is right when the tool is not installed, and wrong, even
    harmful, when setup already ran and this shell merely predates it: the variables setup stored
    are missing from this process. Then the instruction is the re-activation, not another setup.
    """
    stale = missing_env_variables()["stored_not_set"]
    if stale:
        return (
            f"This shell lacks {len(stale)} variable(s) that 'funsuite setup' already stored in this "
            f"environment ({', '.join(stale)}). Do not run setup again: {reactivation_clause()}."
        )
    return "Please run 'funsuite setup' during installation before starting the pipeline."


def _health_for(
    tool_name: str, settings: Mapping[str, Any] | None, annotation_profile: str | None = None, deeptmhmm2: bool = True
) -> dict[str, Any]:
    """``check_tool_health`` of ``tool_name``, given ``settings`` (T119), antiSMASH's
    ``annotation_profile`` (T258) and InterProScan's ``deeptmhmm2`` (T655, only when false) only when there are some."""
    options: dict[str, Any] = {}
    if not deeptmhmm2:
        options["deeptmhmm2"] = False
    if settings is not None:
        options["settings"] = settings
    if annotation_profile is not None:
        options["annotation_profile"] = annotation_profile
    return check_tool_health(tool_name, **options)


def ensure_tool_ready(
    tool_name: str,
    reporter: PipelineReporter | None = None,
    auto_download: bool = False,
    settings: Mapping[str, Any] | None = None,
    annotation_profile: str | None = None,
    deeptmhmm2: bool = True,
) -> None:
    """Pre-flight check: guarantee that a tool's dependencies and assets are 100% set.

    By default, auto_download is FALSE: all downloads and configurations must occur
    during installation and NOT during initialization. If any dependency or asset
    is missing, halts immediately with instructions to run 'funsuite setup'.

    ``settings`` (T119, the REST services only) are the workflow config section the run will use;
    the failure then also says that a value of that section may be the cause.

    ``annotation_profile`` (T258, antiSMASH only) is the profile the run will use: the MEME Suite of
    antiSMASH's CASSIS is verified only for one that runs it (``None``: the default, ``full``).

    ``deeptmhmm2`` (T655, ``interproscan`` only) false verifies BGC Annotate's InterProScan run without DeepTMHMM2.
    """
    health = _health_for(tool_name, settings, annotation_profile, deeptmhmm2)
    if health["ready"]:
        toolchain.note_verified(tool_name, health)  # T745: the environments and databases this pre-flight verified, for the report of the step that runs the tool
    else:
        errors_str = "\n  - ".join(health["errors"])
        if auto_download:
            # Only used during explicit installation/setup commands; the tools this one
            # requires are installed first, as `funsuite setup` would.
            name = tool_name.lower().strip()
            order = (
                [step.tool for step in setup_plan([name])] if name in SETUP_STEP_BY_TOOL else [name]
            )
            for tool in order:
                bootstrap_tool(tool, reporter=reporter)
            health_after = _health_for(tool_name, settings, annotation_profile, deeptmhmm2)
            if not health_after["ready"]:
                err_after = "\n  - ".join(health_after["errors"])
                raise RuntimeError(f"Tool '{tool_name}' setup failed:\n  - {err_after}")
            toolchain.note_verified(tool_name, health_after)
            return

        configured = (
            f"The `{tool_name.lower().strip()}:` section of the workflow configuration (config/config.yaml, --configfile or "
            "--config) was verified as the rule will use it: if an error above names one of its values "
            "(endpoint, pred_type, a timeout, cache_dir), fix that section.\n\n"
            if settings is not None
            else ""
        )
        raise RuntimeError(
            f"Tool '{tool_name}' failed pre-flight verification:\n  - {errors_str}\n\n"
            + configured
            + "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            + _run_setup_instruction()
        )


def chemical_structure_python() -> Path:
    """Interpreter that runs Chemical Structure (``funsuite chemical-structure``) for the web runner (T87).

    Chemical Structure imports RAIChU in-process, and RAIChU exists only in conda env ``funsuite-raichu``
    (BGC-MAP runs from there in ``funsuite-bgc-mac-map``, T85): the interpreter of the environment ``FUNSUITE_RAICHU_ENV`` names when it
    is set (strict: a missing interpreter there fails the pre-flight), else this one, as inside
    that environment. The path may not exist; :func:`ensure_tools_ready_with` reports it.
    """
    return env_python(RAICHU_ENV_VAR) or Path(sys.executable)


def raichu_env_hint() -> str:
    """Where the Chemical Structure pre-flight looked and where RAIChU lives: the line it adds to a failure."""
    bin_dir = env_bin_dir(RAICHU_ENV_VAR)
    where = (
        f"{RAICHU_ENV_VAR} names {bin_dir}"
        if bin_dir is not None
        else f"{RAICHU_ENV_VAR} is not set, so this environment ({sys.prefix}) was checked"
    )
    return (
        f"{where}. Chemical Structure runs where RAIChU is installed, only in conda env '{RAICHU_ENV_NAME}' "
        f"({RAICHU_ENV_FILE} + raichu.post-deploy.sh), which 'funsuite setup --tools raichu' "
        f"creates and stores in {RAICHU_ENV_VAR}.{unset_variable_note(RAICHU_ENV_VAR)}"
    )


def ensure_tools_ready_with(python: Path, tools: Sequence[str], hint: str | None = None) -> None:
    """Pre-flight of a step that runs with the interpreter ``python``: ``ensure_tool_ready`` for
    each of ``tools``, evaluated where the step will run (T87: Chemical Structure in ``funsuite-raichu``).

    In this interpreter the checks run here; with another one they run in a subprocess of it
    (``setup_envs.check_tools_health_with``). Nothing is downloaded: a tool that is not ready
    raises ``RuntimeError`` naming the interpreter, every error, ``hint`` and the ``funsuite
    setup`` instruction.
    """
    if is_current_interpreter(python):
        healths = {tool: check_tool_health(tool) for tool in tools}
    else:
        healths = check_tools_health_with(python, tools)
    failed = [tool for tool in tools if not healths[tool].get("ready")]
    if not failed:
        for tool in tools:
            toolchain.note_verified(tool, healths[tool])  # T745: verified where the step will run
        return
    blocks = []
    for tool in failed:
        errors = healths[tool].get("errors") or ["not ready (no detail reported)"]
        blocks.append(
            f"Tool '{tool}' failed pre-flight verification with {python}:\n  - "
            + "\n  - ".join(errors)
        )
    raise RuntimeError(
        "\n".join(blocks)
        + (f"\n{hint}" if hint else "")
        + "\n\nRule: All downloads and configurations must occur during installation and NOT "
        "during initialization.\n" + _run_setup_instruction()
    )


def bootstrap_tool(
    tool_name: str,
    reporter: PipelineReporter | None = None,
    force: bool = False,
    package: str | Path | None = None,
    orthodb_from_file: str | Path | None = None,
    keep_source: bool = False,
    interproscan_engine: str | None = None,
    baktfold_from_dir: str | Path | None = None,
) -> bool:
    """Bootstrap assets and databases for a tool during installation.

    ``force`` is read by :data:`FORCEABLE_TOOLS` only: ``antismash`` skips its downloader when
    antiSMASH's own check calls the databases complete, unless it is forced (T137).

    ``package`` is read by the licensed tools only (:data:`~funsuite_bgc_np.licensed_tools.LICENSED_TOOLS`,
    T293): the directory of the user's own copy (``--licensed-package``; else ``FUNSUITE_<TOOL>_PACKAGE``),
    copied into the tool's asset root. Without one the copy already installed is verified.

    ``orthodb_from_file`` and ``keep_source`` are read by ``orthodb_pezizomycotina`` only (T562): ``--from-file`` registers an existing
    partition after its md5 check and downloads nothing; ``--keep-source`` stores the 39.2 GB archive (resumable) instead of streaming it.

    ``baktfold_from_dir`` is read by ``baktfold`` only (T287): ``--baktfold-from-dir`` registers an existing Baktfold database directory (a ``baktfold install`` directory or another asset
    root) after every file matches its pinned size and sha256, and downloads nothing.
    """
    name = tool_name.lower().strip().replace("-", "_")
    if reporter:
        reporter.initialization(f"Installing and configuring tool assets: {name}")

    if name == "antismash":
        setup_antismash(reporter=reporter, force=force)
        return True
    elif name == "corefinder":
        bootstrap_corefinder(reporter=reporter)
        return True
    elif name == "fbgm":
        bootstrap_fbgm(reporter=reporter, download_models=True)
        return True
    elif name == "funbgcex":
        bootstrap_funbgcex(reporter=reporter)
        return True
    elif name == "icsbgc":
        # PF05141.hmm and the biosynthetic Pfam list. The CASSIS clone that delimits every
        # anchor (T36) comes from the `cassis` step, which SETUP_STEPS makes a requirement.
        bootstrap_icsbgc(reporter=reporter)
        return True
    elif name == "cassis":
        bootstrap_cassis(reporter=reporter, clones=("cassis",))
        return True
    elif name == "smips":
        # The smips.pl clone; InterProScan 6 is the `interproscan` step, which SETUP_STEPS makes a
        # requirement (T255).
        bootstrap_cassis(reporter=reporter, clones=("smips",))
        return True
    elif name == "interproscan":
        # InterProScan 6.0.3.0 with every free member's data and its member tools (images in a container engine, or on Linux x86_64 the native
        # conda environments: T656) and the licensed members installed (T80, T255; with neither, nothing is downloaded).
        bootstrap_interproscan(reporter=reporter, engine_choice=interproscan_engine)
        return True
    elif name == "starfish":
        bootstrap_starfish(reporter=reporter)
        return True
    elif name == "bigscape":
        bootstrap_bigscape(reporter=reporter)
        return True
    elif name == "kcb_mibig5":
        from .kcb_mibig5 import bootstrap_kcb_mibig5

        bootstrap_kcb_mibig5(reporter=reporter)
        return True
    elif name == "mibig_blast":
        # KnownClusterBlast's proteins.dmnd and clusters.txt are antiSMASH database files: the MIBiG 5.0rc1 build of the
        # `kcb_mibig5` step (installed before this one when both are selected, T536) over antiSMASH's own 4.0 of the `antismash` step.
        # Nothing else to fetch.
        _say(
            "mibig_blast: the KnownClusterBlast data is the MIBiG 5.0rc1 build of the kcb_mibig5 step "
            "(over antiSMASH's own 4.0, from the antismash step); nothing else to download",
            reporter,
        )
        return True
    elif name in ("bgc_mac_map", "bgc_mac", "bgc_map"):
        from .bgc_mac_map import bootstrap_bgc_mac_map

        bootstrap_bgc_mac_map(reporter=reporter)
        return True
    elif name == "maspr":
        bootstrap_maspr(reporter=reporter)
        return True
    elif name == "npclassifier":
        bootstrap_npclassifier(reporter=reporter)
        return True
    elif name == "paras":
        bootstrap_paras(reporter=reporter)
        return True
    elif name == "hitec":
        bootstrap_hitec(reporter=reporter)
        return True
    elif name == "effectorp":
        bootstrap_effectorp(reporter=reporter)
        return True
    elif name == "localizer":
        bootstrap_localizer(reporter=reporter)
        return True
    elif name == "funvfpred":
        bootstrap_funvfpred(reporter=reporter)
        return True
    elif name == "baktfold":
        bootstrap_baktfold(reporter=reporter, from_dir=baktfold_from_dir)
        return True
    elif name == "baktfold_labels":
        bootstrap_baktfold_labels(reporter=reporter)
        return True
    elif name == "contp":
        bootstrap_contp(reporter=reporter)
        return True
    elif name == "geneml":
        bootstrap_geneml(reporter=reporter)
        return True
    elif name == "tiberius":
        bootstrap_tiberius(reporter=reporter)
        return True
    elif name == "vipsania":
        bootstrap_vipsania(reporter=reporter)
        return True
    elif name == "helixer":
        bootstrap_helixer(reporter=reporter)
        return True
    elif name == "annevo":
        bootstrap_annevo(reporter=reporter)
        return True
    elif name == "metaeuk":
        # MetaEuk (T562): nothing to download, the helper environment holds the program and no database.
        return True
    elif name == "minimap2":
        # minimap2 and GenomeTools (T564): nothing to download, the helper environment holds both programs and no database.
        return True
    elif name == "miniprot":
        # miniprot (T558): nothing to download, the helper environment holds the program and no database.
        return True
    elif name in ("tsebra", "evm"):
        # TSEBRA and EVidenceModeler (T559): nothing to download, the helper environment holds the program and no database.
        return True
    elif name == "orthodb_pezizomycotina":
        bootstrap_orthodb_pezizomycotina(reporter=reporter, from_file=orthodb_from_file, keep_source=keep_source)
        return True
    elif name == "gene_evidence":
        bootstrap_gene_evidence(reporter=reporter)
        return True
    elif name in ("signalp6", "phobius"):
        install_or_verify(name, source_from(name, package), say=lambda message: _say(message, reporter))
        return True
    elif name == "targetp":
        # TargetP 2.0 (T681, T706): the user's Linux build, and on a host that runs it in a container (macOS) the pinned image.
        bootstrap_targetp(source_from(name, package), say=lambda message: _say(message, reporter))
        return True
    elif name == "deeploc2":
        bootstrap_deeploc2(source_from(name, package), reporter=reporter)
        return True
    elif name == "stachelhaus_nn":
        bootstrap_stachelhaus_nn(reporter=reporter)
        return True
    elif name == "tf_known_regulators":
        from .tf_known_regulators import bootstrap_tf_known_regulators

        bootstrap_tf_known_regulators(reporter=reporter)
        return True
    elif name == "refhits":
        from .refhits_db import bootstrap_refhits

        bootstrap_refhits(reporter=reporter)
        return True
    elif name == "eggnog":
        from .eggnog import bootstrap_eggnog

        bootstrap_eggnog(reporter=reporter)
        return True
    elif name == "kofamscan":
        from .kofamscan import bootstrap_kofamscan

        bootstrap_kofamscan(reporter=reporter)
        return True
    elif name == "dbcan":
        from .dbcan import bootstrap_dbcan

        bootstrap_dbcan(reporter=reporter)
        return True
    elif name == "cupp":
        from .cupp import bootstrap_cupp

        bootstrap_cupp(reporter=reporter)
        return True
    elif name == "merops":
        from .merops_db import bootstrap_merops

        bootstrap_merops(reporter=reporter)
        return True
    elif name == "tcdb":
        from .tcdb_db import bootstrap_tcdb

        bootstrap_tcdb(reporter=reporter)
        return True
    elif name == "phibase":
        from .phibase_db import bootstrap_phibase

        bootstrap_phibase(reporter=reporter)
        return True
    elif name == "taxdump":
        from .taxdump_db import bootstrap_taxdump

        bootstrap_taxdump(reporter=reporter)
        return True
    elif name == "enzyme":
        from .enzyme_db import bootstrap_enzyme

        bootstrap_enzyme(reporter=reporter)
        return True
    elif name == "curated_bgc":
        from .curated_bgc import bootstrap_curated_bgc

        bootstrap_curated_bgc(reporter=reporter)
        return True
    elif name == "pfam":
        from .pfam_db import bootstrap_pfam

        bootstrap_pfam(reporter=reporter)
        return True
    elif name == "go":
        from .go_db import bootstrap_go

        bootstrap_go(reporter=reporter)
        return True
    elif name == "busco_lineages":
        from .busco_lineages import bootstrap_busco_lineages

        bootstrap_busco_lineages(reporter=reporter)
        return True
    elif name == "catalytic_integrity":
        from .catalytic_rules import bootstrap_catalytic_integrity

        bootstrap_catalytic_integrity(reporter=reporter)
        return True
    elif name == "raichu":
        bootstrap_raichu(reporter=reporter)
        return True
    elif name in (CHEMICAL_STRUCTURE, CHEMICAL_CLASSIFICATION):
        # Chemical Classification's setup covers CHAMOIS although a run only verifies it when asked (opt-in, T101).
        components = (
            required_tools_for_step(CHEMICAL_STRUCTURE)
            if name == CHEMICAL_STRUCTURE
            else required_tools_for_step(CHEMICAL_CLASSIFICATION, chamois=True)
        )
        for component in components:
            bootstrap_tool(component, reporter=reporter)
        return True
    elif name in (BIOACTIVITY_PROPERTIES, "consolidate", "consolidation", "deeppk"):
        # Pure-Python pipeline steps and the Deep-PK REST adapter: nothing to download; packages
        # come from environment.yml (the client uses the stdlib; its cache keys use rdkit).
        _report_no_assets(name, reporter=reporter)
        return True
    elif name == "admet_ai":
        # ADMET-AI (T40): nothing to download, the Chemprop ensembles and the DrugBank reference
        # set ship inside the admet-ai wheel that workflow/envs/admet_ai.yaml installs.
        _report_no_assets(name, reporter=reporter)
        return True
    elif name == "mmseqs2":
        # MMseqs2 (T278): nothing to download, the helper environment holds the program and no database.
        _report_no_assets(name, reporter=reporter)
        return True
    elif name == "chamois":
        # CHAMOIS (T51): nothing to download, the trained model and the Pfam 38.0 HMMs of its
        # features ship inside the bioconda package that workflow/envs/chamois.yaml installs.
        _report_no_assets(name, reporter=reporter)
        return True
    elif name == "classyfire":
        # REST adapter (T39): nothing to download (rdkit comes from environment.yml). Installation
        # is the one moment network access is allowed, so both hosts are probed once with a
        # known InChIKey and the answer is reported; check_tool_health never touches the network.
        _report_no_assets(name, reporter=reporter)
        _report_classyfire_reachability(reporter=reporter)
        return True
    raise ValueError(
        f"Cannot bootstrap unknown tool '{tool_name}'. Known tools: {', '.join(sorted(KNOWN_TOOLS))}"
    )


def _report_classyfire_reachability(reporter: PipelineReporter | None = None) -> None:
    """Setup-time probe of the ClassyFire hosts (one entity GET each); informational only.

    An unreachable host is reported, not treated as an installation failure: the run-time
    call leaves the ``classyfire_*`` fields ``null`` with the reason in the report, and
    ``--skip-classyfire`` / ``classyfire.enabled: false`` avoid the requests on offline hosts.
    """
    from .classyfire import check_classyfire_reachability

    for host, info in check_classyfire_reachability().items():
        state = "reachable" if info["reachable"] else "UNREACHABLE"
        msg = f"classyfire: {host} {state}: {info['message']}"
        if reporter:
            reporter.initialization(msg)
        else:
            print(f"  ➜ {msg}")


def _say(message: str, reporter: PipelineReporter | None = None) -> None:
    if reporter:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def _report_no_assets(name: str, reporter: PipelineReporter | None = None) -> None:
    """Installation step for tools made of Python packages only: nothing to download.

    Nothing is pip-installed here (T05): the packages come from the environment spec when
    the environment is created, and ``check_tool_health`` reports any that are missing.
    """
    step = SETUP_STEP_BY_TOOL.get(name)
    if step is not None and step.env is None and name in step.helpers:
        # The tool's own environment, reached through its variable (FunBGCeX, ADMET-AI).
        spec = TOOL_ENVS[name]
        source = f"{spec.file} (conda env '{spec.name}', reached through {spec.variable})"
    else:
        source = package_env_hint(name)
    _say(f"{name}: no assets to download; Python packages come from {source}", reporter)


def bootstrap_raichu(reporter: PipelineReporter | None = None) -> None:
    """RAIChU has no downloadable assets; its packages come from workflow/envs/raichu.yaml."""
    _report_no_assets("raichu", reporter=reporter)


def bootstrap_funbgcex(reporter: PipelineReporter | None = None) -> None:
    """FunBGCeX has no downloadable assets (T74).

    Its DIAMOND databases, HMMs and signal-peptide model ship in the pinned ``funbgcex``
    wheel that ``workflow/envs/funbgcex.post-deploy.sh`` installs when phase 1 creates the
    ``funsuite-funbgcex`` environment; ``check_tool_health`` verifies them there, through
    ``FUNSUITE_FUNBGCEX_ENV`` (T86). No source clone is made: a ``third_party/funbgcex/`` left
    by an older setup is unused.
    """
    _report_no_assets("funbgcex", reporter=reporter)


def bootstrap_stachelhaus_nn(reporter: PipelineReporter | None = None) -> Path:
    """Download the Stachelhaus-NN A-domain reference table (T72, decision 8).

    The table is MASPR's ``adomain_context_training_data.tsv`` at the pinned commit
    (``chemical_structure.STACHELHAUS_REFERENCE_URL``, 2293 records). The MASPR
    repository declares no licence, so FunSuite downloads it for the user instead of shipping
    it. It goes to ``third_party/stachelhaus_nn/`` (``FUNSUITE_STACHELHAUS_NN_DIR``). A table
    already there with the pinned sha256 is kept; otherwise it is fetched through a ``.part``
    file, and a download with any other sha256 is deleted and fails the installation.
    Nothing of the ``maspr`` step (clone, model, helper environment) is needed.
    """
    from .chemical_structure import (
        STACHELHAUS_REFERENCE_SHA256,
        file_sha256,
        load_stachelhaus_reference,
        stachelhaus_reference_tsv,
    )

    target = stachelhaus_reference_tsv()
    if target.is_file() and file_sha256(target) == STACHELHAUS_REFERENCE_SHA256:
        state = "present"
    else:
        if target.exists():
            _say(f"{target} does not have the pinned sha256: downloading it again", reporter)
        _download_stachelhaus_reference(target, reporter)
        state = "downloaded"
    records = load_stachelhaus_reference(target)
    _say(
        f"Stachelhaus-NN reference table {state}: {target} ({len(records)} records, "
        f"sha256 {STACHELHAUS_REFERENCE_SHA256[:12]}...)",
        reporter,
    )
    return target


def _download_stachelhaus_reference(target: Path, reporter: PipelineReporter | None) -> None:
    """Fetch the pinned table into ``target`` through a ``.part`` file; refuse any other sha256."""
    from .chemical_structure import (
        STACHELHAUS_REFERENCE_SHA256,
        STACHELHAUS_REFERENCE_URL,
        file_sha256,
    )

    manual = (
        f"Download {STACHELHAUS_REFERENCE_URL} (sha256 {STACHELHAUS_REFERENCE_SHA256}) by hand "
        f"into {target.parent}, or rerun 'funsuite setup --tools stachelhaus_nn'."
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _say(f"Downloading {STACHELHAUS_REFERENCE_URL} -> {target}", reporter)
    try:
        request = urllib.request.Request(
            STACHELHAUS_REFERENCE_URL, headers={"User-Agent": "FunSuite-BGC-NP"}
        )
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
            shutil.copyfileobj(response, out)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {STACHELHAUS_REFERENCE_URL}: {exc}. {manual}") from exc
    actual = file_sha256(part)
    if actual != STACHELHAUS_REFERENCE_SHA256:
        part.unlink()
        raise RuntimeError(
            f"{STACHELHAUS_REFERENCE_URL} has sha256 {actual}, not the pinned "
            f"{STACHELHAUS_REFERENCE_SHA256}; the download was deleted and nothing was installed. "
            "Review the pin in src/funsuite_bgc_np/chemical_structure.py."
        )
    os.replace(part, target)


def bootstrap_bigscape(reporter: PipelineReporter | None = None) -> bool:
    """Verify BiG-SCAPE 2 and the Pfam-A.hmm it reads, pressing that file when needed, and install its MIBiG set (T451).

    The Pfam-A.hmm is antiSMASH's (``download-antismash-databases`` presses it) unless
    ``FUNSUITE_PFAM_PATH`` / ``PFAM_PATH`` names another, which is then the only one considered
    (T99). An unpressed one is pressed here, because BiG-SCAPE would otherwise press it at the
    start of a run. Raises when BiG-SCAPE or that Pfam is missing, or when
    ``FUNSUITE_BIGSCAPE_REFERENCE_DIR`` names a directory without ``.gbk`` files, or when the
    retired ``FUNSUITE_BIGSCAPE_MIBIG`` is set (T130).
    """
    from .bigscape import (
        bigscape_runtime_problem,
        find_pfam_database,
        install_mibig_references,
        pfam_is_pressed,
        press_pfam,
        verify_bigscape_dependencies,
    )

    # The MIBiG set is installed before the verification that requires it: BiG-SCAPE and its runtime come first.
    runtime_problem = bigscape_runtime_problem()
    if runtime_problem:
        raise RuntimeError(runtime_problem)
    install_mibig_references(reporter=reporter)
    verify_bigscape_dependencies()
    pfam = find_pfam_database()
    if not pfam_is_pressed(pfam):
        _say(f"Pressing {pfam} for BiG-SCAPE (hmmpress, once, at installation)", reporter)
        press_pfam(pfam)
    _say(f"BiG-SCAPE 2 and its pressed Pfam database verified: {pfam}", reporter)
    return True


# ---------------------------------------------------------------------------
# funsuite setup: plan, environments, assets, Snakemake rule environments, verification
# ---------------------------------------------------------------------------

READY = "ready"
NOT_READY = "not ready"
FAILED = "installation failed"
BLOCKED = "blocked"
#: A licensed tool the user did not choose at setup (T668, decision 77; it replaces decision 39's "not installed (licensed, optional)"): reported, never a failure.
OPTIONAL = NOT_CHOSEN
#: A tool the user opted out of (``funsuite setup --skip <tool>``, :data:`OPT_OUT_TOOLS`): reported, never a failure.
OPTED_OUT = "opted out (--skip)"


def _expand_setup_name(name: str) -> list[str]:
    """``--tools`` names besides SETUP_STEPS: the BGC-MAC/BGC-MAP aliases and pipeline steps. A dash is an underscore
    (``orthodb-pezizomycotina``, the spelling of T562's card, is ``orthodb_pezizomycotina``)."""
    name = name.replace("-", "_")
    if name in ("bgc_mac", "bgc_map"):
        return ["bgc_mac_map"]
    if name == CHEMICAL_STRUCTURE:
        return required_tools_for_step(CHEMICAL_STRUCTURE)
    if name == CHEMICAL_CLASSIFICATION:
        # CHAMOIS (T101) and BGC-MAC (decision 55, T455) are opt-in when running, but Chemical Classification's setup still
        # installs and checks them: opt-in governs running, never installing.
        return required_tools_for_step(CHEMICAL_CLASSIFICATION, bgc_mac=True, chamois=True)
    if name == BIOACTIVITY_PROPERTIES:
        # Deep-PK is opt-in when running (T95), but Bioactivity & Properties' setup still verifies it (offline).
        return ["admet_ai", "deeppk"]
    return [name]


#: Tools whose installation is skipped when their assets are already complete, unless
#: ``funsuite setup --tools`` names them (T137): naming a tool asks for its full installation,
#: here upstream's checksum pass. Only ``antismash``: the downloader of its 9 GB of databases
#: always fetches ``antismash.js`` and checksums every file, which an offline or repeated
#: ``funsuite setup`` should not need.
FORCEABLE_TOOLS: frozenset[str] = frozenset({"antismash"})


def _forced_tools(tools: Iterable[str] | None) -> frozenset[str]:
    """The :data:`FORCEABLE_TOOLS` that ``--tools`` names itself; a tool that is only pulled in
    as a requirement (``--tools bigscape`` installs ``antismash`` first), and ``tools=None``
    (every tool), force nothing."""
    if tools is None:
        return frozenset()
    named = {name for raw in tools for name in _expand_setup_name(raw.lower().strip())}
    return FORCEABLE_TOOLS & named


def explicit_only_tools() -> list[str]:
    """The tools a plain ``funsuite setup`` leaves out (``SetupStep.explicit_only``), in installation order: installed only when ``--tools`` names them."""
    return [step.tool for step in SETUP_STEPS if step.explicit_only]


def setup_plan(tools: Iterable[str] | None = None) -> list[SetupStep]:
    """The selected tools and every tool they require, in installation order.

    ``None`` selects every tool of :data:`SETUP_STEPS` but the ``explicit_only`` ones (:func:`explicit_only_tools`), which ``--tools`` names (or a named tool requires) to be planned. The order satisfies every ``requires``
    and, among the selected tools, every ``after``; elsewhere it keeps the order of
    :data:`SETUP_STEPS`. Raises ``ValueError`` for an unknown name.
    """
    selected: set[str] = set()
    if tools is None:
        selected.update(step.tool for step in SETUP_STEPS if not step.explicit_only)
    else:
        unknown: list[str] = []
        for raw in tools:
            for name in _expand_setup_name(raw.lower().strip()):
                if name in SETUP_STEP_BY_TOOL:
                    selected.add(name)
                else:
                    unknown.append(raw)
        if unknown:
            raise ValueError(
                f"Unknown tool name(s) for 'funsuite setup --tools': {', '.join(unknown)}. "
                f"Known: {', '.join(step.tool for step in SETUP_STEPS)}"
            )
        pending = list(selected)
        while pending:
            for required in SETUP_STEP_BY_TOOL[pending.pop()].requires:
                if required not in selected:
                    selected.add(required)
                    pending.append(required)

    ordered: list[SetupStep] = []
    remaining = [step for step in SETUP_STEPS if step.tool in selected]
    while remaining:
        placed = {step.tool for step in ordered}
        nxt = next(
            (
                step
                for step in remaining
                if all(dep in placed for dep in (*step.requires, *step.after) if dep in selected)
            ),
            None,
        )
        if nxt is None:
            raise RuntimeError(
                "SETUP_STEPS has a dependency cycle among: "
                + ", ".join(step.tool for step in remaining)
            )
        ordered.append(nxt)
        remaining.remove(nxt)
    return ordered


@dataclass
class ToolOutcome:
    """What ``funsuite setup`` achieved for one tool: its state and why it is not ready."""

    tool: str
    state: str = NOT_READY
    errors: list[str] = field(default_factory=list)
    environment: str | None = None

    @property
    def ready(self) -> bool:
        return self.state == READY


@dataclass
class SetupReport:
    """Result of :func:`setup_all_tools`: one outcome per planned tool (installation order), the
    tool environments that could not be created and the Snakemake rule environments that could
    not be built (key or spec file -> reason)."""

    outcomes: dict[str, ToolOutcome]
    env_problems: dict[str, str] = field(default_factory=dict)
    rule_env_problems: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """Every tool ready, a licensed tool the user did not choose aside (T668)."""
        return (
            all(o.ready or o.state in (OPTIONAL, OPTED_OUT) for o in self.outcomes.values()) and not self.rule_env_problems
        )


#: The tools whose model files the run-time pre-flight only sizes and ``funsuite setup`` / ``--check-only`` also compare by sha256
#: (the licensed tools' own check is :func:`deep_licensed_problems`): each entry returns the problems found (T548).
DEEP_SHA256_CHECKS: dict[str, Callable[[], list[str]]] = {
    "geneml": geneml_deep_problems,
    "tiberius": tiberius_deep_problems,
    "vipsania": vipsania_deep_problems,
    "helixer": helixer_deep_problems,
    "annevo": annevo_deep_problems,
    "orthodb_pezizomycotina": orthodb_deep_problems,
    "gene_evidence": evidence_deep_problems,
    "phibase": phibase_deep_problems,
    "effectorp": effectorp_deep_problems,
    "localizer": localizer_deep_problems,
    "funvfpred": funvfpred_deep_problems,
    "baktfold": baktfold_deep_problems,
    "baktfold_labels": baktfold_labels_deep_problems,
    "interproscan": interproscan_deep_problems,
    "busco_lineages": busco_lineages_deep_problems,
}


def verify_tool(step: SetupStep, env_problems: Mapping[str, str] | None = None) -> dict[str, Any]:
    """``check_tool_health`` of ``step`` where the tool runs.

    Inside its ``TOOL_ENVS`` environment when it has one (unless this interpreter is that
    environment), else here. A tool whose environment or helper environment could not be
    created is not ready, with that reason, without probing further.
    """
    problems = [
        env_problems[key]
        for key in (step.env, *step.helpers)
        if key is not None and env_problems and key in env_problems
    ]
    if problems:
        status = _new_status(step.tool)
        status["ready"] = False
        status["errors"].extend(problems)
        return status
    if step.env is not None and not running_in(TOOL_ENVS[step.env]):
        return check_tool_health_in_env(step.tool, TOOL_ENVS[step.env])
    health = check_tool_health(step.tool)
    if health.get("ready"):
        # Setup and --check-only compare every sha256 the run-time pre-flight only sizes (T293; the Gene Prediction predictors' models, T548).
        deep = deep_licensed_problems(step.tool) if step.licensed else DEEP_SHA256_CHECKS.get(step.tool, lambda: [])()
        if deep:
            health = {**health, "ready": False, "errors": [*health.get("errors", []), *deep]}
    return health


def deep_licensed_problems(tool: str) -> list[str]:
    """The sha256 checks of a licensed tool's installed files (every file of the manifest; DeepLoc 2.1's
    ESM-1b weights too): what ``funsuite setup`` and ``--check-only`` add to the sizes a run checks."""
    problems = installed_problems(tool, deep=True)
    if tool == "deeploc2":
        problems += esm1b_problems(deep=True)
    return problems


def _print_health(step: SetupStep, health: Mapping[str, Any]) -> None:
    where = f" (checked in conda env '{health['environment']}')" if health.get("environment") else ""
    if health.get("ready"):
        version = f" {health['version']}" if step.licensed and health.get("version") else ""
        # The versions a check verified of the programs a tool calls (MEME / FIMO of cassis.pl, T257).
        programs = health.get("versions") or {}
        verified = f" ({', '.join(f'{name} {value}' for name, value in programs.items())})" if programs else ""
        print(f"  ✓ {step.tool}{version}: ready{verified}{where}")
        for note in health.get("notes", []):
            # what is optional and absent (a licensed InterProScan member, T255): never a failure
            print(f"    - {note}")
        return
    if health.get("optional"):
        print(f"  - {step.tool}: {not_chosen_note(step.tool)}")
        return
    print(f"  ✗ {step.tool}: NOT ready{where}")
    for err in health.get("errors", []):
        print(f"    - {err}")
    for note in health.get("notes", []):
        print(f"    - {note}")
    if step.env is not None:
        spec = TOOL_ENVS[step.env]
        print(
            f"    ({step.tool} runs in conda env '{spec.name}', which 'funsuite setup' creates "
            f"from {spec.file})"
        )


def _phase(label: str, title: str) -> None:
    print(f"\n--- Phase {label}: {title}")


def _store_helper_variables(variables: Mapping[str, str], reporter: PipelineReporter | None) -> None:
    """Record the helper variables in this environment and in every existing tool environment
    that carries the funsuite package, so each activation sets them (no manual ``export``)."""
    prefixes = conda_env_prefixes()
    targets: list[Path] = []
    here = Path(sys.prefix)
    if (here / "conda-meta").is_dir():
        targets.append(here)
    for spec in TOOL_ENVS.values():
        prefix = find_env_prefix(spec, prefixes) if spec.carries_funsuite else None
        if prefix is not None and prefix.resolve() != here.resolve():
            targets.append(prefix)
    for key, value in sorted(variables.items()):
        print(f"  {key}={value}")
    exports = "    export " + " ".join(f"{k}={v}" for k, v in sorted(variables.items()))
    if not targets:
        print("  ! this interpreter is not a conda environment: export them yourself:")
        print(exports)
        return
    stored: list[Path] = []
    for prefix in targets:
        try:
            store_env_variables(prefix, variables, reporter)
        except RuntimeError as exc:
            print(f"  ! could not store them in {prefix}: {exc}")
            print(exports)
            continue
        stored.append(prefix)
    if stored:
        print(
            f"  ✓ stored in {len(stored)} environment(s) (conda env config vars): "
            + ", ".join(prefix.name for prefix in stored)
        )
    if here in stored:
        # conda sets stored variables on activation only, not in the shell that ran setup, and
        # `conda activate` of the environment that is already active changes nothing.
        print(
            f"  ➜ this shell does not have them yet: run '{reactivation_step(here)}' "
            "(repeated at the end of this run)"
        )


def _names_managed_env(spec: CondaEnvSpec, value: str) -> bool:
    """True when ``value`` (a helper variable) names the environment ``funsuite setup`` manages
    for ``spec``: its prefix or its ``bin/``.

    A value naming ``<...>/envs/<spec.name>`` (or its ``bin/``) where no environment exists is the managed environment too: an earlier
    setup stored it, and the environment is gone since (a rebuild whose post-deploy script failed removes it). Read as an installation
    of the user's own, it would make every later run skip the environment and leave its tools without it."""
    path = Path(value).expanduser()
    prefix = path.parent if path.name == "bin" else path
    if prefix.name == spec.name and prefix.parent.name == "envs" and not (prefix / "conda-meta").is_dir():
        return True
    managed = find_env_prefix(spec)
    if managed is None:
        return False
    return path.resolve() in (managed.resolve(), (managed / "bin").resolve())


def _setup_tool_envs(
    plan: Sequence[SetupStep], reporter: PipelineReporter | None, interproscan_execution: str | None = None
) -> dict[str, str]:
    """Phase 1: create the named environments the planned tools run in, helpers first, and
    store the helper variables. Returns ``{TOOL_ENVS key: reason}`` for every environment that
    could not be created. The environments of a native InterProScan install (``CondaEnvSpec.native_only``, T656) are created only
    when ``interproscan_execution`` is ``native``."""
    needed = {key for step in plan for key in (step.env, *step.helpers) if key is not None}
    if interproscan_execution != EXECUTION_NATIVE:
        needed -= {key for key, spec in TOOL_ENVS.items() if spec.native_only}
    elif any(step.tool == "interproscan" for step in plan) and licensed_member_settings():
        # SignalP's runtime also serves an InterProScan install made with a copy that is already installed (the `signalp6` step brings it otherwise)
        needed.add("interproscan_signalp")
    problems: dict[str, str] = {}
    variables: dict[str, str] = {}
    for key, spec in TOOL_ENVS.items():
        if key not in needed:
            continue
        print(f"\n[Environment: {spec.name}] {spec.file}")
        preset = os.environ.get(spec.variable) if spec.variable else None
        if spec.variable and preset and not _names_managed_env(spec, preset):
            # Set by the user to an installation of their own, e.g. a MEME 4.11.2 built from
            # source. One stored by an earlier `funsuite setup` names the managed env, which is
            # checked (and rebuilt if needed) below like any other.
            variables[spec.variable] = preset
            print(f"  ✓ {spec.variable}={preset} is set: used as '{spec.name}'")
            continue
        try:
            prefix = ensure_tool_env(spec, reporter)
        except RuntimeError as exc:
            # The full output once here; the tools that need the env carry the first line.
            print(f"  ✗ conda env '{spec.name}' could not be created from {spec.file}:")
            print("    " + str(exc).replace("\n", "\n    "))
            problems[key] = (
                f"conda env '{spec.name}' could not be created from {spec.file} "
                f"(see phase 1): {_first_line(str(exc), 300).rstrip(':')}"
            )
            continue
        print(f"  ✓ {spec.name}: {prefix}")
        if spec.variable:
            variables[spec.variable] = spec.variable_value(prefix)
            os.environ[spec.variable] = variables[spec.variable]
    if variables:
        print("\n[Helper variables]")
        _store_helper_variables(variables, reporter)
    return problems


def _install_assets(
    plan: Sequence[SetupStep],
    report: SetupReport,
    reporter: PipelineReporter | None,
    forced: frozenset[str] = frozenset(),
    packages: Mapping[str, Path] | None = None,
    orthodb: Mapping[str, Any] | None = None,
    interproscan_engine: str | None = None,
    baktfold_from_dir: str | Path | None = None,
) -> None:
    """Phase 2: every tool's assets in plan order. A failure is recorded and blocks the tools
    that require the failed one; the others go on. A tool of ``forced`` (the ``FORCEABLE_TOOLS``
    that ``--tools`` names) is installed even when its assets are complete; a licensed tool of
    ``packages`` is installed from the user's copy that names (T293); ``orthodb`` (``from_file``,
    ``keep_source``) is what the OrthoDB partition's installation reads (T562); ``baktfold_from_dir`` registers an existing Baktfold directory (T287)."""
    for step in plan:
        outcome = report.outcomes[step.tool]
        print(f"\n[Install: {step.tool}]")
        blockers = [req for req in step.requires if report.outcomes[req].state in (FAILED, BLOCKED)]
        if blockers:
            outcome.state = BLOCKED
            outcome.errors = [
                f"not installed: it requires {', '.join(blockers)}, whose installation failed"
            ]
            print(f"  ✗ {step.tool}: {outcome.errors[0]}")
            continue
        try:
            if step.tool in forced:
                bootstrap_tool(step.tool, reporter=reporter, force=True)
            elif packages and step.tool in packages:
                bootstrap_tool(step.tool, reporter=reporter, package=packages[step.tool])
            elif step.tool == "orthodb_pezizomycotina" and orthodb and (orthodb.get("from_file") or orthodb.get("keep_source")):
                bootstrap_tool(
                    step.tool,
                    reporter=reporter,
                    orthodb_from_file=orthodb.get("from_file"),
                    keep_source=bool(orthodb.get("keep_source")),
                )
            elif step.tool == "interproscan" and interproscan_engine:
                bootstrap_tool(step.tool, reporter=reporter, interproscan_engine=interproscan_engine)
            elif step.tool == "baktfold" and baktfold_from_dir:
                bootstrap_tool(step.tool, reporter=reporter, baktfold_from_dir=baktfold_from_dir)
            else:
                bootstrap_tool(step.tool, reporter=reporter)
        except Exception as exc:  # noqa: BLE001  (reported per tool; setup fails at the end)
            outcome.state = FAILED
            outcome.errors = [f"installation failed: {exc}"]
            print(f"  ✗ {step.tool}: {outcome.errors[0]}")
            # A failed command (reporter.run_command) carries the end of its output: the cause.
            output = getattr(exc, "output", None)
            if isinstance(output, str) and output.strip():
                print("    " + output.strip().replace("\n", "\n    "))
                if reporter is not None:
                    print(f"    (full log: {reporter.initialization_log})")
            continue
        print(f"  ✓ {step.tool}: assets installed")


def _prebuild_rule_envs(
    plan: Sequence[SetupStep], reporter: PipelineReporter | None
) -> dict[str, str]:
    """Phase 3: Snakemake's copy of each rule environment the planned tools use."""
    users: dict[str, list[str]] = {}
    for step in plan:
        for env_file in step.rule_envs:
            users.setdefault(env_file, []).append(step.tool)
    problems: dict[str, str] = {}
    for env_file, tools in users.items():
        print(f"\n[Snakemake env: workflow/envs/{rule_env_file(env_file)}] ({', '.join(tools)})")
        try:
            prebuild_snakemake_env(env_file, reporter)
        except RuntimeError as exc:
            problems[env_file] = str(exc)
            print(f"  ✗ not built: {exc}")
            continue
        print("  ✓ built (or already present) under .snakemake/conda")
    return problems


def _verify_plan(plan: Sequence[SetupStep], report: SetupReport) -> None:
    """Phase 4 (and ``--check-only``): every tool checked where it runs."""
    for step in plan:
        outcome = report.outcomes[step.tool]
        print(f"\n[Tool: {step.tool}]")
        if outcome.state in (FAILED, BLOCKED):
            print(f"  ✗ {step.tool}: {outcome.errors[0]}")
            continue
        if outcome.state in (OPTIONAL, OPTED_OUT):
            print(f"  - {step.tool}: {outcome.errors[0]}")
            continue
        health = verify_tool(step, report.env_problems)
        outcome.environment = health.get("environment")
        outcome.state = READY if health.get("ready") else OPTIONAL if health.get("optional") else NOT_READY
        outcome.errors = list(health.get("errors", []))
        _print_health(step, health)


def _first_line(text: str, width: int = 160) -> str:
    """First line of ``text``, cut to ``width`` characters (the details are printed above)."""
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= width else line[: width - 3] + "..."


def _unset_stored_variables(before: Mapping[str, str]) -> list[str]:
    """The ``FUNSUITE_*`` variables stored in this conda environment that the shell which started
    this run (``before``: its environment at the start) did not have."""
    return sorted(
        name for name in conda_stored_variables() if name.startswith("FUNSUITE_") and not before.get(name)
    )


def _print_reactivation(unset: Sequence[str]) -> None:
    """The step that makes a shell see the stored variables, as the last thing a run prints.

    Phase 4 and ``--check-only`` verify every tool inside its own activated environment, so both
    pass while the shell that ran them has none of the variables: a web server or Snakemake
    started from it then reports the tools as missing.
    """
    if not unset:
        return
    step = reactivation_step()
    print(
        f"\nACTION NEEDED: this shell lacks {len(unset)} variable(s) stored in conda env "
        f"'{Path(sys.prefix).name}' ({', '.join(unset)}). conda sets stored variables on activation "
        f"only, and 'conda activate {Path(sys.prefix).name}' in a shell where it is already active "
        "changes nothing. Run:"
    )
    print(f"    {step}")
    print(
        "then start 'funsuite view' (or 'snakemake') from that shell: until then the web server "
        "and Snakemake report tools as missing even where the checks above say ready."
    )


def _print_summary(report: SetupReport, check_only: bool) -> None:
    print("\n" + "=" * 70)
    ready = [tool for tool, outcome in report.outcomes.items() if outcome.ready]
    optional = [tool for tool, outcome in report.outcomes.items() if outcome.state == OPTIONAL]
    opted_out = [tool for tool, outcome in report.outcomes.items() if outcome.state == OPTED_OUT]
    print(f"Ready ({len(ready)}/{len(report.outcomes) - len(optional) - len(opted_out)}): {', '.join(ready) or 'none'}")
    if opted_out:
        print(f"Opted out: {', '.join(opted_out)}. Gene Prediction's default strategy runs without them and its report says so; to use one, check its licence and run 'funsuite setup --tools <tool>'.")
    if optional:
        print(
            f"{NOT_CHOSEN.capitalize()}: {', '.join(optional)}. Nothing needs them or runs them; to use one, give your own copy: "
            "'funsuite setup --tools <tool> --licensed-package <tool>=<dir>' (add 'interproscan' to --tools for SignalP 6 and Phobius)."
        )
    for tool, outcome in report.outcomes.items():
        if not outcome.ready and outcome.state not in (OPTIONAL, OPTED_OUT):
            reason = outcome.errors[0] if outcome.errors else "no detail"
            print(f"  ✗ {tool} ({outcome.state}): {_first_line(reason)}")
    for env_file, problem in report.rule_env_problems.items():
        print(f"  ✗ Snakemake env workflow/envs/{rule_env_file(env_file)} not built: {_first_line(problem)}")
    if report.ok:
        aside = f" (the licensed tools above were not chosen: {', '.join(optional)})" if optional else ""
        aside += f" ({', '.join(opted_out)}: opted out)" if opted_out else ""
        print(
            f"Pre-flight audit passed: every tool is ready{aside}."
            if check_only
            else f"All tools are installed and verified{aside}; the pipeline runs offline from here."
        )
    elif check_only:
        print("Pre-flight audit failed: run 'funsuite setup' to install what is missing.")
    else:
        print(
            "Installation incomplete: fix the problems above and rerun 'funsuite setup' "
            "(completed downloads and environments are reused)."
        )
    print("=" * 70)


def licensed_sources(
    plan: Sequence[SetupStep], packages: Mapping[str, str | Path] | None = None
) -> dict[str, Path]:
    """The user's copy of each planned licensed tool: ``packages`` (``--licensed-package``), else
    ``FUNSUITE_<TOOL>_PACKAGE``. Raises ``ValueError`` for a name that is not a licensed tool or that
    the plan does not select (``--tools`` left it out)."""
    given = {name.lower().strip(): value for name, value in (packages or {}).items()}
    unknown = sorted(set(given) - set(LICENSED_TOOLS))
    if unknown:
        raise ValueError(
            f"--licensed-package names {', '.join(unknown)}, which is not a licensed tool "
            f"(licensed tools: {', '.join(LICENSED_TOOLS)})"
        )
    planned = {step.tool for step in plan if step.licensed}
    left_out = sorted(set(given) - planned)
    if left_out:
        raise ValueError(
            f"--licensed-package names {', '.join(left_out)}, which --tools does not select: add it to --tools"
        )
    sources: dict[str, Path] = {}
    for tool in sorted(planned):
        source = source_from(tool, given.get(tool))
        if source is not None:
            sources[tool] = source
    return sources


#: The words of ``--licensed`` that are not a tool (T668): the whole answer in one word, or ask again at the terminal.
LICENSED_NONE = "none"
LICENSED_ALL = "all"
LICENSED_ASK = "ask"
_LICENSED_ATTEMPTS = 3


@dataclass
class LicensedChoices:
    """What a setup decided for its licensed tools (:func:`resolve_licensed_choices`, T668)."""

    #: ``tool -> (use, how it was decided)``: the answers this run records. A recorded choice that is kept is not listed.
    answers: dict[str, tuple[bool, str]] = field(default_factory=dict)
    #: ``tool -> the user's package directory`` for each chosen tool whose copy this run installs.
    sources: dict[str, Path] = field(default_factory=dict)
    #: ``tool -> why`` for each chosen tool that cannot be installed; setup then stops before it installs or records anything.
    failures: dict[str, str] = field(default_factory=dict)


def terminal_ask() -> Callable[[str], str] | None:
    """``input`` when setup runs at a terminal (stdin and stdout are ttys), else ``None``: there is nobody to ask (T668)."""
    return input if sys.stdin.isatty() and sys.stdout.isatty() else None


def licensed_prompt_lines(tools: Sequence[str]) -> list[str]:
    """The question of the prompt: what a licensed tool is for the user, one numbered line per tool with its licensor, licence and where to
    get it, and a note when a copy is installed here already."""
    lines = [
        "Licensed tools. FunSuite never ships or downloads them: each is licensed to you by its licensor, and a tool you choose is one you",
        "give FunSuite your own copy of. A tool you choose is required (setup stops if its files are missing, a run stops if they break);",
        "a tool you do not choose is not run and not checked. You can change this later with 'funsuite setup --licensed ...'.",
    ]
    for number, tool in enumerate(tools, start=1):
        spec = PACKAGES[tool]
        installed = "  [a copy is installed here]" if is_installed(tool) else ""
        entry = f"  [{number}] {tool}: {spec.label}, {spec.licensor}: {spec.licence_terms}. {spec.url}{installed}"
        lines.extend(textwrap.wrap(entry, width=118, subsequent_indent="      ", break_long_words=False, break_on_hyphens=False))
    return lines


def _ask_licensed_tools(tools: Sequence[str], ask: Callable[[str], str], say: Callable[[str], None]) -> dict[str, bool]:
    """The prompt (T668): which of ``tools`` to use. Numbers or tool ids separated by commas, ``all`` or ``none``; no default (an empty
    answer asks again) because setup never assumes one. Three bad answers raise ``ValueError``."""
    for line in licensed_prompt_lines(tools):
        say(line)
    for _attempt in range(_LICENSED_ATTEMPTS):
        try:
            answer = ask("Which of these do you want to use? (numbers or names separated by commas, 'all' or 'none'): ")
        except EOFError as exc:
            raise ValueError("funsuite setup was asking which licensed tools to use and its input ended; name them with --licensed") from exc
        words = [word for word in re.split(r"[,\s]+", answer.strip().lower()) if word]
        chosen: set[str] = set()
        bad: list[str] = []
        for word in words:
            if word == LICENSED_ALL:
                chosen.update(tools)
            elif word == LICENSED_NONE:
                pass
            elif word.isdigit() and 1 <= int(word) <= len(tools):
                chosen.add(tools[int(word) - 1])
            elif word in tools:
                chosen.add(word)
            else:
                bad.append(word)
        if words and not bad:
            return {tool: tool in chosen for tool in tools}
        say(
            f"'{', '.join(bad)}' is not one of the tools above. Answer with their numbers or names, 'all' or 'none'."
            if bad
            else "No answer: setup does not assume one. Answer with the numbers or names of the tools, 'all' or 'none'."
        )
    raise ValueError(f"no valid answer after {_LICENSED_ATTEMPTS} tries; name the licensed tools with --licensed ({', '.join(LICENSED_TOOLS)}, 'all' or 'none')")


def _ask_licensed_directory(tool: str, ask: Callable[[str], str], say: Callable[[str], None]) -> tuple[Path | None, str]:
    """The prompt for the files of a chosen tool (T668): the directory the user extracted from the licensor's archive, checked with
    :func:`~funsuite_bgc_np.licensed_tools.resolve_source`. A blank answer stops asking. Returns ``(directory, "")`` or ``(None, why)``."""
    spec = PACKAGES[tool]
    why = "no directory was given"
    for _attempt in range(_LICENSED_ATTEMPTS):
        try:
            answer = ask(f"{spec.label}: the directory you extracted from the archive of {spec.url} (blank: stop): ").strip()
        except EOFError:
            return None, "the input ended before a directory was given"
        if not answer:
            return None, why
        try:
            return resolve_source(tool, answer), ""
        except LicensedPackageError as exc:
            why = str(exc)
            say(f"  {exc}")
    return None, why


def _chosen_tool_problem(tool: str, why: str) -> str:
    """The failure of a chosen tool that has no usable files: what is wrong and the commands that fix it."""
    spec = PACKAGES[tool]
    return (
        f"you chose {spec.label}, which needs your own licensed copy, and {why}. Give its files: 'funsuite setup --tools {tool} "
        f"--licensed-package {tool}=<the directory you extracted from the archive of {spec.url}>' (or set {package_variable(tool)}); "
        "to leave it out: 'funsuite setup --licensed none'."
    )


def _parse_licensed_option(option: Sequence[str] | None, planned: Sequence[str]) -> tuple[str | None, set[str]]:
    """``--licensed`` as ``(mode, tools)``: ``mode`` is ``None`` (not given), ``none``, ``ask`` or ``list`` (``all`` is the whole planned
    list). ``ValueError`` for a word that is not a tool, ``none``/``ask`` mixed with others, or a tool the plan does not hold."""
    words = [word.lower().strip() for word in (option or ()) if word.strip()]
    if not words:
        return None, set()
    if LICENSED_NONE in words or LICENSED_ASK in words:
        if len(words) > 1:
            raise ValueError(f"--licensed {LICENSED_NONE!r} and {LICENSED_ASK!r} stand alone; got {', '.join(words)}")
        return words[0], set()
    unknown = sorted({word for word in words if word != LICENSED_ALL and word not in LICENSED_TOOLS})
    if unknown:
        raise ValueError(
            f"--licensed names {', '.join(unknown)}, which is not a licensed tool (licensed tools: {', '.join(LICENSED_TOOLS)}; "
            f"or '{LICENSED_ALL}', '{LICENSED_NONE}', '{LICENSED_ASK}')"
        )
    if LICENSED_ALL in words:
        return "list", set(planned)
    left_out = sorted(set(words) - set(planned))
    if left_out:
        raise ValueError(f"--licensed names {', '.join(left_out)}, which --tools does not select: add it to --tools")
    return "list", set(words)


def resolve_licensed_choices(
    plan: Sequence[SetupStep],
    option: Sequence[str] | None = None,
    packages: Mapping[str, str | Path] | None = None,
    ask: Callable[[str], str] | None = None,
    say: Callable[[str], None] = print,
) -> LicensedChoices:
    """Decide which licensed tools of ``plan`` this setup uses, and where their files come from (T668, board decisions 77 and 78). Nothing is
    installed or recorded here.

    A tool's answer, in this order: ``--licensed`` (``option``: tool ids, ``all``, ``none`` or ``ask``; a list is the whole answer, so a planned tool it
    leaves out is declined); a package given for it (``--licensed-package`` in ``packages``, else ``FUNSUITE_<TOOL>_PACKAGE``: giving the files
    is choosing the tool); else the choice recorded by an earlier setup, which is kept. A tool with none of these (a first setup, or an
    installation made before T668) is asked at the terminal (``ask``), once for all of them; with no terminal this is a ``ValueError`` that names
    ``--licensed``. A chosen tool needs files: the package given (checked now with ``resolve_source``), else an installed copy that passes
    ``installed_problems``, else the directory asked for at the terminal; with none, the tool is in ``failures`` and the caller stops.
    ``ValueError`` too for a contradiction (``--licensed-package`` for a tool ``--licensed`` leaves out) and for an unknown name.
    """
    planned = [step.tool for step in plan if step.licensed]
    available = licensed_sources(plan, packages)  # the validated names; the package given, else the variable
    given = {name.lower().strip() for name in (packages or {})}
    mode, listed = _parse_licensed_option(option, planned)
    if mode == LICENSED_ASK and ask is None:
        raise ValueError("--licensed ask needs a terminal to ask on; name the tools with --licensed instead")
    choices = LicensedChoices()
    if not planned:
        return choices
    how = f"--licensed {','.join(sorted(listed)) or mode}" if mode in ("list", LICENSED_NONE) else ""
    if mode == LICENSED_NONE:
        choices.answers.update({tool: (False, how) for tool in planned})
    elif mode == "list":
        choices.answers.update({tool: (tool in listed, how) for tool in planned})
    for tool in sorted(given):
        if tool in choices.answers and not choices.answers[tool][0]:
            raise ValueError(f"--licensed-package {tool} contradicts --licensed: the option leaves {tool} out; choose one")
        choices.answers[tool] = (True, "--licensed-package")
    for tool in planned:
        if tool not in choices.answers and tool in available:
            choices.answers[tool] = (True, package_variable(tool))
    undecided = [
        tool
        for tool in planned
        if tool not in choices.answers
        and (mode == LICENSED_ASK or licensed_use(tool).basis not in (BASIS_CHOSEN, BASIS_DECLINED))
    ]
    if undecided:
        if ask is None:
            names = "; ".join(
                f"{tool} ({PACKAGES[tool].label}, {PACKAGES[tool].licensor}"
                + (", a copy is installed here, which counts as chosen for runs until you answer" if is_installed(tool) else "")
                + ")"
                for tool in undecided
            )
            raise ValueError(
                "funsuite setup asks which licensed tools to use before it installs anything, and there is no terminal to ask on, so it "
                f"stops and never assumes an answer. Name them: --licensed {','.join(LICENSED_TOOLS)} (or --licensed all), or --licensed none. "
                f"Tools with no recorded choice: {names}."
            )
        for tool, use in _ask_licensed_tools(undecided, ask, say).items():
            choices.answers[tool] = (use, "prompt")
    for tool in planned:
        if not (choices.answers[tool][0] if tool in choices.answers else licensed_use(tool).requested):
            continue
        source = available.get(tool)
        if source is not None:
            try:
                choices.sources[tool] = resolve_source(tool, source)
            except LicensedPackageError as exc:
                choices.failures[tool] = _chosen_tool_problem(tool, f"the directory it was given is not usable ({exc})")
            continue
        if is_installed(tool):
            problems = installed_problems(tool)
            if problems:
                choices.failures[tool] = _chosen_tool_problem(tool, "the copy installed in " + f"{package_root(tool)} is not usable ({problems[0]})")
            continue
        if ask is None:
            choices.failures[tool] = _chosen_tool_problem(tool, f"none is installed in {package_root(tool)} and no directory was given")
            continue
        directory, why = _ask_licensed_directory(tool, ask, say)
        if directory is None:
            choices.failures[tool] = _chosen_tool_problem(tool, why)
        else:
            choices.sources[tool] = directory
    return choices


def record_licensed_choices(choices: LicensedChoices) -> list[str]:
    """Write the answers of ``choices`` (:func:`~funsuite_bgc_np.licensed_tools.record_choice`); returns the tools whose record changed. An
    answer equal to the record already there is not written again: the first decision's date and source stand."""
    changed: list[str] = []
    for tool, (use, by) in sorted(choices.answers.items()):
        previous = licensed_use(tool)
        if previous.basis in (BASIS_CHOSEN, BASIS_DECLINED) and previous.requested == use:
            continue
        record_choice(tool, use, decided_by=by)
        changed.append(tool)
    return changed


def _licensed_failure_report(choices: LicensedChoices) -> SetupReport:
    """The report of a setup that stopped because a licensed tool the user chose has no usable files (T668): one ``installation failed``
    outcome per such tool, naming what is wrong and the command that fixes it. Nothing was installed or recorded."""
    print("=" * 70)
    print("FunSuite-BGC-NP: installation stopped before it began (nothing was installed, nothing was recorded)")
    print("=" * 70)
    report = SetupReport(outcomes={tool: ToolOutcome(tool, state=FAILED, errors=[why]) for tool, why in sorted(choices.failures.items())})
    for tool, outcome in report.outcomes.items():
        print(f"  ✗ {tool}: {outcome.errors[0]}")
    print("A licensed tool you choose is required, so setup does not go on without its files.")
    return report


def licensed_report_lines(plan: Sequence[SetupStep]) -> list[str]:
    """The block ``funsuite setup`` and ``--check-only`` print of the licensed tools in ``plan``: for each, whether it is used and how that is known."""
    lines = []
    for step in plan:
        if step.licensed:
            use: LicensedUse = licensed_use(step.tool)
            lines.append(f"  {step.tool} ({PACKAGES[step.tool].label}): {use.words}")
    return ["Licensed tools (your choice, recorded in funsuite_licensed_choice.json beside each tool's assets):", *lines] if lines else []


def validate_opt_outs(
    tools: Sequence[str] | None, skip: Sequence[str] | None, check_only: bool
) -> tuple[set[str], set[str]]:
    """``(skipped, named)`` of ``--skip`` and ``--tools``, or a ``ValueError``: nothing is recorded here, so a setup checks it before it asks
    anything (:func:`resolve_opt_outs` records)."""
    skipped = {name.lower().strip() for name in (skip or ()) if name.strip()}
    unknown = sorted(skipped - set(OPT_OUT_TOOLS))
    if unknown:
        raise ValueError(f"--skip names {', '.join(unknown)}, which cannot be opted out of (only {', '.join(OPT_OUT_TOOLS)}: the tools whose licence limits who may use them)")
    if skipped and check_only:
        raise ValueError("--skip records a choice: it cannot be combined with --check-only")
    named = {name.lower().strip() for name in (tools or ())}
    contradicting = sorted(skipped & named)
    if contradicting:
        raise ValueError(f"--skip {', '.join(contradicting)} contradicts --tools {', '.join(contradicting)}: choose one")
    return skipped, named


def resolve_opt_outs(
    plan: Sequence[SetupStep], tools: Sequence[str] | None, skip: Sequence[str] | None, check_only: bool
) -> set[str]:
    """The planned tools the user has opted out of (T557): ``skip`` (``funsuite setup --skip annevo``, recorded now), plus a tool opted out earlier that ``tools`` does not name.

    A tool named in ``tools`` (``--tools annevo``) is asked for: its recorded opt-out is cleared and it is installed. A plain ``funsuite setup`` (``tools`` ``None``) keeps a recorded
    opt-out. ``ValueError``: ``skip`` names a tool that cannot be opted out of (:data:`OPT_OUT_TOOLS`), contradicts ``tools``, or comes with ``check_only`` (an audit records
    nothing). A tool the plan does not hold is neither recorded nor cleared.
    """
    skipped, named = validate_opt_outs(tools, skip, check_only)
    planned = {step.tool for step in plan}
    opted_out: set[str] = set()
    for tool in OPT_OUT_TOOLS:
        if tool not in planned:
            continue
        if tool in skipped:
            opted_out.add(tool)
            if not check_only:
                record_opt_out()
        elif tool in named:
            if not check_only:
                clear_opt_out()
        elif annevo_opted_out():
            opted_out.add(tool)
    return opted_out


def setup_all_tools(
    reporter: PipelineReporter | None = None,
    check_only: bool = False,
    tools: Sequence[str] | None = None,
    snakemake_envs: bool = True,
    licensed_packages: Mapping[str, str | Path] | None = None,
    skip: Sequence[str] | None = None,
    orthodb_from_file: str | Path | None = None,
    keep_source: bool = False,
    interproscan_engine: str | None = None,
    licensed: Sequence[str] | None = None,
    ask: Callable[[str], str] | None = None,
    baktfold_from_dir: str | Path | None = None,
) -> SetupReport:
    """Install (or, with ``check_only``, only verify) the selected tools and their requirements.

    This is the INSTALLATION step (``funsuite setup``), in four phases:

    1. the named conda environments the tools run in (``setup_envs.TOOL_ENVS``), created from
       ``workflow/envs/`` with their post-deploy scripts; the variables that locate them
       (``FUNSUITE_ANTISMASH_ENV``, ``FUNSUITE_MIBIG_BLAST_ENV``, ``FUNSUITE_BIGSCAPE_ENV``,
       ``FUNSUITE_FBGM_ENV``, ``FUNSUITE_CASSIS_ENV``, ``FUNSUITE_SMIPS_ENV``,
       ``FUNSUITE_FUNBGCEX_ENV``, ``FUNSUITE_COREFINDER_ENV``, ``FUNSUITE_ADMET_AI_ENV``,
       ``FUNSUITE_BGC_MAC_MAP_ENV``, ``FUNSUITE_RAICHU_ENV``, ``FUNSUITE_MEME_DIR``,
       ``FUNSUITE_MASPR_ENV``, ``FUNSUITE_STARFISH_ENV``,
       ``FUNSUITE_CHAMOIS_ENV``) are stored in the environments so every activation sets them;
    2. the tool assets (databases, models, upstream clones) in dependency order
       (:func:`setup_plan`); the antiSMASH databases are downloaded only when antiSMASH's own
       ``--check-prereqs`` does not call them complete, or when ``tools`` names ``antismash``
       (:data:`FORCEABLE_TOOLS`, T137);
    3. Snakemake's copy of every rule environment, so ``snakemake --use-conda`` creates nothing
       (skipped with ``snakemake_envs=False``);
    4. every tool verified in the environment it runs in.

    A failure does not stop the other tools: it is reported, the tools that require the failed
    one are blocked, and the returned report is not ``ok``. Python packages come only from the
    environment specs. After a complete run the pipeline runs offline.

    Licensed tools (T293, decision 40: SignalP 6 fast, DeepLoc 2.1; T306, decision 77: Phobius 1.01) are the user's choice (T668, decisions 77
    and 78): before it installs anything setup asks which to use (``ask``: a function that puts a question and returns the answer, ``input`` at a
    terminal; ``licensed``: ``--licensed``, tool ids, ``all``, ``none`` or ``ask``, the answer without a terminal), records the answer for each
    tool beside its assets (:func:`resolve_licensed_choices`, :func:`record_licensed_choices`: a later plain run keeps it) and installs each tool
    chosen from the user's own copy, ``licensed_packages`` (``--licensed-package <tool>=<dir>``, which also chooses the tool),
    ``FUNSUITE_<TOOL>_PACKAGE`` or the directory asked for. A tool chosen that has no usable files stops setup before anything is installed
    or recorded (an ``installation failed`` outcome for it, so the exit status is 1); with no recorded choice, no ``licensed`` and no terminal it is a
    ``ValueError`` naming ``--licensed``. A tool not chosen is "not chosen at setup", skipped in every phase, its environment included; the
    report stays ``ok``. ``licensed`` and ``licensed_packages`` with ``check_only`` are a ``ValueError``: an audit installs and records nothing, and
    prints the choices recorded.

    ANNEVO (T557, Gene Prediction) is installed by default, under a licence that limits who may use it: its installer prints the licence's grant and commercial-use sentences before it
    downloads anything, and ``skip`` (``--skip annevo``) opts out. The opt-out is recorded (:func:`resolve_opt_outs`): the tool is skipped in every phase, its environment
    included, the report stays ``ok``, and a later plain run keeps it; ``--tools annevo`` opts back in.
    ``interproscan_engine`` (``--interproscan-engine``, T656) says how InterProScan 6's member tools are installed: ``native`` (conda environments, no
    containers: Linux x86_64 only, a ``ValueError`` elsewhere), a container engine (it must answer) or ``auto``/``None``, the default: what the install
    record says, else native on Linux x86_64 and the first usable container engine elsewhere (:func:`interproscan.resolve_install_engine`). Read by the
    ``interproscan`` step and its helper environments only; a ``ValueError`` with ``check_only``.
    ``orthodb_from_file`` (``--from-file``) registers an existing OrthoDB Pezizomycotina partition after its md5 check, downloading
    nothing; ``keep_source`` (``--keep-source``) stores the 39.2 GB OrthoDB archive instead of streaming it (T562). Both are read by the
    ``orthodb_pezizomycotina`` step only, and both are a ``ValueError`` with ``check_only``.
    ``baktfold_from_dir`` (``--baktfold-from-dir``, T287) registers an existing Baktfold database directory after every file matches its pinned size and sha256, downloading
    nothing; read by the ``baktfold`` step only, a ``ValueError`` with ``check_only`` and when ``--tools`` does not select it.
    """
    plan = setup_plan(tools)
    if check_only and interproscan_engine:
        raise ValueError("--interproscan-engine chooses how InterProScan is installed: it cannot be combined with --check-only")
    interproscan_execution: str | None = None
    if check_only:
        pass  # an audit installs nothing: no environment is created and no engine is chosen
    elif any(step.tool == "interproscan" for step in plan):
        # Refused before anything is installed: native on a host that cannot run it, a container engine that does not answer.
        install = find_interproscan()
        interproscan_execution = resolve_install_engine(interproscan_engine, interproscan_install_record(install) if install else None)[0]
    elif interproscan_engine:
        raise ValueError("--interproscan-engine belongs to the 'interproscan' tool, which --tools does not select")
    elif any(step.tool == "signalp6" for step in plan):
        # SignalP's runtime for a native install made before: created with the licensed copy
        install = find_interproscan()
        interproscan_execution = install_execution(interproscan_install_record(install)) if install else None
    if check_only and licensed_packages:
        raise ValueError("--licensed-package installs a copy: it cannot be combined with --check-only")
    if check_only and licensed:
        raise ValueError("--licensed records a choice: it cannot be combined with --check-only")
    validate_opt_outs(tools, skip, check_only)
    if check_only and (orthodb_from_file or keep_source):
        raise ValueError("--from-file and --keep-source install the OrthoDB partition: they cannot be combined with --check-only")
    if (orthodb_from_file or keep_source) and "orthodb_pezizomycotina" not in {step.tool for step in plan}:
        raise ValueError("--from-file and --keep-source belong to the 'orthodb_pezizomycotina' tool, which --tools does not select")
    if orthodb_from_file and keep_source:
        raise ValueError("--from-file downloads nothing, so --keep-source has nothing to keep: use one of them")
    if check_only and baktfold_from_dir:
        raise ValueError("--baktfold-from-dir installs the Baktfold database: it cannot be combined with --check-only")
    if baktfold_from_dir and "baktfold" not in {step.tool for step in plan}:
        raise ValueError("--baktfold-from-dir belongs to the 'baktfold' tool, which --tools does not select")
    choices = LicensedChoices()
    if not check_only:
        # Asked before anything is installed (T668): the answers, the files of each tool chosen, and the stop when a tool chosen has none. Every
        # check that can refuse the run has passed by now, and nothing is recorded until the opt-outs below are too.
        choices = resolve_licensed_choices(plan, licensed, licensed_packages, ask if ask is not None else terminal_ask())
        if choices.failures:
            return _licensed_failure_report(choices)
    opted_out = resolve_opt_outs(plan, tools, skip, check_only)
    for tool in record_licensed_choices(choices):
        print(f"Recorded: {tool}: {'used' if choices.answers[tool][0] else NOT_CHOSEN} ({choices.answers[tool][1]})")
    sources = choices.sources
    report = SetupReport(outcomes={step.tool: ToolOutcome(step.tool) for step in plan})
    for step in plan:
        if step.tool in opted_out:
            report.outcomes[step.tool].state = OPTED_OUT
            report.outcomes[step.tool].errors = [
                f"opted out ('funsuite setup --skip {step.tool}'): not installed, not verified; Gene Prediction's default strategy runs without it. "
                f"To use it, check its licence and run 'funsuite setup --tools {step.tool}'."
            ]
        elif step.licensed and not licensed_use(step.tool).requested:
            report.outcomes[step.tool].state = OPTIONAL
            report.outcomes[step.tool].errors = [not_chosen_note(step.tool)]
    active = [step for step in plan if report.outcomes[step.tool].state not in (OPTIONAL, OPTED_OUT)]
    # Phase 1 exports the variables it stores into this process, so remember what the shell had.
    environment_at_start = dict(os.environ)
    print("=" * 70)
    print(
        "FunSuite-BGC-NP: "
        + ("pre-flight audit (nothing is downloaded or installed)" if check_only else "installation")
    )
    print("=" * 70)
    print("Installation order: " + " -> ".join(step.tool for step in plan))
    for line in licensed_report_lines(plan):
        print(line)
    skipped = [step.tool for step in plan if step not in active and step.tool not in opted_out]
    if skipped:
        print(f"{NOT_CHOSEN.capitalize()}, skipped: {', '.join(skipped)}")
    if opted_out:
        print(f"Opted out, skipped: {', '.join(sorted(opted_out))}")
    if tools is None and explicit_only_tools():
        left_out = explicit_only_tools()
        print(
            f"Left out unless named, skipped: {', '.join(left_out)} "
            f"({'not audited' if check_only else 'not installed'} by a plain run; "
            f"'funsuite setup --tools {','.join(left_out)}' {'audits' if check_only else 'installs'} {'it' if len(left_out) == 1 else 'them'})"
        )
    if not check_only:
        _phase("1/4", "tool environments (workflow/envs/, created with conda)")
        # the execution of the InterProScan install decides only the native environments (T656): the call of every other setup is what it was
        env_options = {"interproscan_execution": interproscan_execution} if interproscan_execution else {}
        report.env_problems = _setup_tool_envs(active, reporter, **env_options)
        _phase("2/4", "tool assets: databases, models, upstream code (dependency order)")
        _install_assets(
            active,
            report,
            reporter,
            forced=_forced_tools(tools),
            packages=sources,
            orthodb={"from_file": orthodb_from_file, "keep_source": keep_source},
            interproscan_engine=interproscan_engine,
            baktfold_from_dir=baktfold_from_dir,
        )
        if snakemake_envs:
            _phase("3/4", "Snakemake rule environments (<repo>/.snakemake/conda)")
            report.rule_env_problems = _prebuild_rule_envs(active, reporter)
        else:
            _phase(
                "3/4",
                "Snakemake rule environments: skipped (--skip-snakemake-envs); "
                "'snakemake --use-conda' would build them on its first run",
            )
        _phase("4/4", "verification, in the environment each tool runs in")
    _verify_plan(plan, report)
    _print_summary(report, check_only)
    _print_reactivation(_unset_stored_variables(environment_at_start))
    return report


# ---------------------------------------------------------------------------
# Containerized rules (T81): with `use_container: true` the Snakemake rules of the tools below run
# inside a local Apptainer image, so their pre-flight has two parts. The host part
# (`check_tool_health(tool, host_only=True)`) is what the job reads from the host; the image part
# (`check_image_health`) is what the image must carry, verified by running the image once.
# ---------------------------------------------------------------------------

#: Image definition of every tool whose rule can run in a container (``CONTAINERIZED_TOOLS`` in
#: workflow/rules/common.smk, T06); a missing image's diagnostic names its build command. Only
#: starfish since T103: CASSIS and icsbgc run from their conda envs (board decision 18).
CONTAINER_DEFINITIONS: dict[str, str] = {
    "starfish": "workflow/containers/starfish.def",
}

#: Prefix of every finding the image probe prints, so nothing else the image writes counts as one;
#: the probe's last line is ``_PROBE_DONE``, so a probe that stopped early never passes.
_PROBE_MARK = "FUNSUITE-PROBE"
_PROBE_DONE = "FUNSUITE-PROBE-DONE"


def container_engine() -> str | None:
    """The engine ``snakemake --use-apptainer`` runs images with: ``apptainer`` on PATH, else
    ``singularity`` (``Singularity.check`` in snakemake/deployment/singularity.py); None without."""
    return shutil.which("apptainer") or shutil.which("singularity")


def container_image_problem(tool: str, image: str) -> str | None:
    """Why ``image``, the ``containers.<tool>`` entry, cannot be used without a download, or None.

    Only an existing local file qualifies. A URI (``docker://``, ``library://``, ``oras://``, ...)
    would be pulled by Snakemake when the run starts, before ``onstart``, and by ``apptainer
    exec`` in the probe, while images are built during installation and never fetched by a run
    (AGENTS.md Mandatory Rule). A relative path is read from the working directory, as Snakemake
    reads it.
    """
    definition = CONTAINER_DEFINITIONS.get(tool, "workflow/containers/<tool>.def")
    if "://" in image:
        local = f"containers/{Path(definition).stem}.sif"
        return (
            f"containers.{tool} is the URI '{image}', which Snakemake and apptainer would pull at "
            "run time; images are built during installation and never downloaded by a run. Build "
            f"a local image with 'apptainer build {local} {definition}' and set containers.{tool} "
            f"to '{local}'."
        )
    if not Path(image).is_file():
        return (
            f"containers.{tool} names '{image}', which does not exist (relative paths are read "
            f"from {Path.cwd()}). Build it during installation with 'apptainer build {image} "
            f"{definition}', or set use_container: false to run the rule on its conda env."
        )
    return None


def _image_probe_script() -> str:
    """POSIX shell run inside the starfish image by :func:`check_image_health`.

    It resolves the four toolkit binaries as the wrapper resolves them in the job: from the
    environment ``$FUNSUITE_STARFISH_ENV`` names (strictly, its ``bin/`` as
    ``tool_envs.env_bin_dir`` finds it) and runs each one that is there for its version (T583:
    the first lines of what it prints, ``STARFISH_VERSION_PROBES``, with that ``bin/`` first on
    ``PATH`` as the chain runs). It runs no funsuite code and prints one ``FUNSUITE-PROBE <kind>
    ...`` line per missing piece or version.
    """
    mark = _PROBE_MARK
    # find_starfish_binaries(): the four binaries in $FUNSUITE_STARFISH_ENV. The rule's adapter
    # rebuilds PATH from the rule env, so inside an image the variable is required (T79).
    lines = [
        f'if [ -z "${{{STARFISH_ENV_VAR}:-}}" ]; then echo "{mark} unset {STARFISH_ENV_VAR}"; else',
        f'  d="${STARFISH_ENV_VAR}"; [ -d "$d/bin" ] && d="$d/bin"',
        f"  for b in {' '.join(REQUIRED_STARFISH_BINARIES)}; do",
        f'    {{ [ -f "$d/$b" ] && [ -x "$d/$b" ]; }} || echo "{mark} binary $b $d"',
        "  done",
    ]
    for binary, (arguments, _pattern) in STARFISH_VERSION_PROBES.items():
        lines += [
            f'  if [ -x "$d/{binary}" ]; then',
            f'    v=$(PATH="$d:$PATH" "$d/{binary}" {" ".join(arguments)} 2>&1 | head -n 5 | tr "\\n" " ")',
            f'    echo "{mark} version {binary} $v"',
            "  fi",
        ]
    lines.append("fi")
    return "\n".join([*lines, f"echo {_PROBE_DONE}"])


def check_image_health(tool: str, image: str, apptainer_args: str = "") -> dict[str, Any]:
    """The image part of ``tool``'s pre-flight (T81): what its rule's job needs from ``image``.

    The local image is run once, the way Snakemake runs the job (``<engine> exec --home <working
    directory> <--apptainer-args> <image> sh -c ...``, ``shellcmd`` in
    snakemake/deployment/singularity.py) and with this process's environment, which the job
    inherits too: a host ``FUNSUITE_*`` value the image's ``%environment`` does not replace is
    seen exactly as the job would see it. starfish needs ``starfish``, ``metaeuk``, ``hmmsearch``
    and ``bedtools`` in the ``bin/`` of ``$FUNSUITE_STARFISH_ENV``. Only starfish has an image
    part (:data:`CONTAINER_DEFINITIONS`); CASSIS and icsbgc have none since T103.

    Nothing is pulled, built or downloaded: a URI or a missing file fails before any engine is
    looked up, and a host without ``apptainer`` or ``singularity`` fails too, never falling back
    to the host's own toolkit. The probe runs under the fixed :data:`PROBE_TIMEOUT_S` limit.

    Since T583 each program is also run for its version and one that is not the host toolkit's pin
    (:data:`STARFISH_TOOLKIT_VERSIONS`) is refused: an image on the package's older MetaEuk, HMMER or
    bedtools would mix versions with the host toolkit of the other step (board decision 65, U28).

    Verified on 2026-09-29 through ``snakemake --use-apptainer`` with Apptainer 1.5.4 in a
    privileged Docker linux/amd64 container, against trivial stand-in images, and on 2026-10-30
    (T583) in the same kind of container against the image built from
    ``workflow/containers/starfish.def`` (accepted; refused against the older pins). Unverified: a
    gated Snakemake run against that image and a native Linux host.
    """
    if tool not in CONTAINER_DEFINITIONS:
        raise ValueError(
            f"check_image_health: '{tool}' has no image part (containerized tools: "
            f"{', '.join(sorted(CONTAINER_DEFINITIONS))})"
        )
    status = _new_status(tool)
    status["image"] = image
    definition = CONTAINER_DEFINITIONS[tool]
    problem = container_image_problem(tool, image)
    engine = None if problem else container_engine()
    if problem is None and engine is None:
        problem = (
            f"use_container is true and containers.{tool} names {image}, but neither 'apptainer' "
            "nor 'singularity' is on PATH, so the image can neither run nor be verified; the "
            "host's own toolkit is not checked in its place. Install Apptainer, or set "
            "use_container: false to run the rule on its conda env."
        )
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status

    command = [
        str(engine),
        "exec",
        "--home",
        str(Path.cwd()),
        *shlex.split(apptainer_args),
        image,
        "sh",
        "-c",
        _image_probe_script(),
    ]
    limit = TimeLimit.fixed(
        f"the probe of {image} ({tool})",
        PROBE_TIMEOUT_S,
        "nothing: probes have a fixed limit (PROBE_TIMEOUT_S in funsuite_bgc_np/defaults.py); "
        f"check that the image starts with '{Path(str(engine)).name} exec {image} true'",
    )
    try:
        proc = run_process(command, limit=limit, capture_output=True, text=True)
    except (OSError, ToolTimeoutError) as exc:
        status["ready"] = False
        status["errors"].append(f"{Path(str(engine)).name} exec {image} could not run: {exc}")
        return status
    stdout_lines = (proc.stdout or "").splitlines()
    if proc.returncode != 0 or _PROBE_DONE not in stdout_lines:
        tail = " | ".join(line for line in (proc.stderr or "").strip().splitlines()[-3:])
        status["ready"] = False
        status["errors"].append(
            f"{Path(str(engine)).name} exec {image} failed (exit {proc.returncode}) before the "
            f"probe finished: {tail or 'no error output'}. The image may be corrupt or built for "
            f"another platform: rebuild it during installation with 'apptainer build {image} "
            f"{definition}'."
        )
        return status

    missing: dict[str, str] = {}
    unset = None
    versions: dict[str, str | None] = {}
    for line in stdout_lines:
        if not line.startswith(_PROBE_MARK + " "):
            continue
        kind, _, rest = line[len(_PROBE_MARK) + 1 :].partition(" ")
        if kind == "binary":
            binary, _, where = rest.partition(" ")
            missing[binary] = where
        elif kind == "unset":
            unset = rest.strip()
        elif kind == "version":
            binary, _, text = rest.partition(" ")
            found = re.search(STARFISH_VERSION_PROBES[binary][1], text.strip()) if binary in STARFISH_VERSION_PROBES else None
            versions[binary] = found.group(1) if found else None

    for binary in REQUIRED_STARFISH_BINARIES:
        status["binaries"][binary] = unset is None and binary not in missing
    if unset:
        status["errors"].append(
            f"{unset} is not set inside {image}. The rule's adapter rebuilds PATH from the "
            "rule environment, so the image must export the toolkit's prefix in its "
            f"%environment, as {definition} does ({STARFISH_ENV_VAR}=/opt/conda/envs/starfish)."
        )
    elif missing:
        where = next(iter(missing.values()))
        status["errors"].append(
            f"{', '.join(missing)} not found in {where} ({STARFISH_ENV_VAR}) inside {image}: "
            "the image must carry the starfish toolkit (starfish, metaeuk, hmmsearch, "
            f"bedtools) there, as {definition} installs it from workflow/envs/starfish_toolkit.yaml."
        )
    wrong = {
        binary: found
        for binary, found in versions.items()
        if binary not in missing and found != STARFISH_TOOLKIT_VERSIONS[binary]
    }
    for binary, found in wrong.items():
        status["binaries"][binary] = False
        status["errors"].append(
            f"{binary} inside {image} is {found or 'a version FunSuite could not read'}, but the toolkit "
            f"pins {STARFISH_TOOLKIT_VERSIONS[binary]} (starfish {STARFISH_TOOLKIT_VERSIONS['starfish']}, "
            f"MetaEuk {STARFISH_TOOLKIT_VERSIONS['metaeuk']}, HMMER {STARFISH_TOOLKIT_VERSIONS['hmmsearch']}, "
            f"bedtools {STARFISH_TOOLKIT_VERSIONS['bedtools']}: workflow/envs/starfish_toolkit.yaml). An image "
            "with other versions would mix them with the host toolkit of the other step."
        )
    if status["errors"]:
        status["ready"] = False
        status["errors"].append(
            f"The image must carry these itself: build it during installation ('apptainer build "
            f"{image} {definition}'); nothing is pulled or built at run time."
        )
    return status


def ensure_containerized_tool_ready(tool: str, image: str, apptainer_args: str = "") -> None:
    """Pre-flight of a tool whose Snakemake rule runs in the local ``image`` (T81).

    The host part is checked here (``check_tool_health(tool, host_only=True)``: assets, clones,
    packages of this environment) and the image part inside the image
    (:func:`check_image_health`). Like :func:`ensure_tool_ready`, a failure raises
    ``RuntimeError`` with every error; nothing is downloaded, pulled or built.
    """
    host = check_tool_health(tool, host_only=True)
    inside = check_image_health(tool, image, apptainer_args)
    errors = [*host["errors"], *inside["errors"]]
    if errors:
        raise RuntimeError(
            f"Tool '{tool}' failed pre-flight verification. Its rule runs in the image {image} "
            f"(containers.{tool}): the host holds its assets, the image its programs.\n  - "
            + "\n  - ".join(errors)
            + "\n\nRule: All downloads and configurations must occur during installation and NOT "
            "during initialization.\nPlease run 'funsuite setup' and build the images during "
            "installation before starting the pipeline."
        )


def preflight_check_tools(
    tools: dict[str, list[str]] | None = None,
    reporter: PipelineReporter | None = None,
    auto_download: bool = False,
    *,
    container_images: Mapping[str, str] | None = None,
    apptainer_args: str = "",
    tool_settings: Mapping[str, Mapping[str, Any]] | None = None,
    antismash_annotation_profile: str | None = None,
    deeptmhmm2: bool = True,
) -> None:
    """Validate all tools requested by the pipeline before any job execution.

    By default, auto_download is False: guarantees no downloading occurs during
    initialization/runtime.

    ``tool_settings`` (T119: the Snakemake ``onstart`` gate, from
    :func:`rest_settings_from_config`) maps a REST service (:data:`REST_SETTINGS_TOOLS`) to the
    workflow config section its rule will run with. Each of them that ``tools`` lists is verified
    with those settings, so a configured endpoint or cache directory is the one checked, not the
    package default; a service ``tools`` does not list is not checked. Any other key is a
    ``ValueError``.

    ``container_images`` (T81: the Snakemake ``onstart`` gate with ``use_container: true``) maps
    the tools whose rule runs in an image to that local image. Each of them that ``tools`` lists
    is verified by :func:`ensure_containerized_tool_ready`, its image part inside the image with
    ``apptainer_args`` (Snakemake's ``--apptainer-args``), instead of on the host. Every image
    must be a local file, which is checked before any probe runs; the image of a tool ``tools``
    does not list is not probed. Every other tool is verified by :func:`ensure_tool_ready`, as
    without it.

    ``antismash_annotation_profile`` (T258: the gate, from ``antismash.annotation_profile``) is the
    profile the antiSMASH rule will run; antiSMASH, when ``tools`` lists it, is verified for it
    (the MEME Suite of its CASSIS only for ``full``). ``None``: the default profile.

    ``deeptmhmm2`` (T655: the gate, from ``bgc_annotate.deeptmhmm2.enabled``) false verifies InterProScan, when ``tools`` lists it, for the run
    that leaves DeepTMHMM2 out: its data, image and engine-memory floor are not demanded.
    """
    tool_set: set[str] = set()
    if tools:
        for stage_tools in tools.values():
            tool_set.update(stage_tools)
    else:
        tool_set = {"antismash", "corefinder"}

    unknown = sorted(t for t in tool_set if t.lower() not in KNOWN_TOOLS)
    if unknown:
        raise RuntimeError(
            f"Unknown tool name(s) in the pipeline configuration: {', '.join(unknown)}. "
            f"Known tools: {', '.join(sorted(KNOWN_TOOLS))}"
        )
    settings = {tool.lower(): section for tool, section in (tool_settings or {}).items()}
    if set(settings) - set(REST_SETTINGS_TOOLS):
        raise ValueError(
            f"preflight_check_tools: settings for {', '.join(sorted(set(settings) - set(REST_SETTINGS_TOOLS)))} "
            f"do not apply (REST services: {', '.join(REST_SETTINGS_TOOLS)})"
        )
    images = {tool.lower(): str(image) for tool, image in (container_images or {}).items()}
    unsupported = sorted(set(images) - set(CONTAINER_DEFINITIONS))
    if unsupported:
        raise RuntimeError(
            f"No image part is defined for: {', '.join(unsupported)}. Only "
            f"{', '.join(sorted(CONTAINER_DEFINITIONS))} can run in an image (containers:)."
        )
    image_problems = [
        problem
        for tool, image in sorted(images.items())
        if (problem := container_image_problem(tool, image))
    ]
    if image_problems:
        raise RuntimeError(
            "Container image pre-flight failed:\n  - "
            + "\n  - ".join(image_problems)
            + "\n\nRule: All downloads and configurations must occur during installation and NOT "
            "during initialization."
        )
    for tool in sorted(tool_set):
        name = tool.lower()
        if name in images:
            ensure_containerized_tool_ready(name, images[name], apptainer_args)
        elif name in settings:
            ensure_tool_ready(name, reporter=reporter, auto_download=auto_download, settings=settings[name])
        elif name == "antismash":
            ensure_tool_ready(
                name,
                reporter=reporter,
                auto_download=auto_download,
                annotation_profile=antismash_annotation_profile,
            )
        elif name == "interproscan" and not deeptmhmm2:
            ensure_tool_ready(name, reporter=reporter, auto_download=auto_download, deeptmhmm2=False)
        else:
            ensure_tool_ready(name, reporter=reporter, auto_download=auto_download)
