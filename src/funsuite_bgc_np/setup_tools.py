"""Comprehensive dependency verification and automated setup for FunSuite-BGC-NP.

Rule:
All downloads and configurations must occur during installation and NOT during initialization.
At initialization/runtime, tools are only verified; no network downloads occur.
"""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path
from typing import Any

from .cassis import (
    MEME_BINARIES,
    MEME_SUPPORTED_VERSION,
    SMIPS_PERL_MAX_VERSION,
    SMIPS_PERL_MODULES,
    bootstrap_cassis,
    bootstrap_interproscan,
    check_cassis_perl_modules,
    check_interproscan,
    detect_container_engine,
    find_meme_binaries,
    smips_pl_compile_error,
    upstream_cassis_meme_script,
    upstream_cassis_script,
    upstream_smips_script,
)
from .corefinder import (
    bootstrap_corefinder,
    corefinder_assets_dir,
    missing_esm_files,
    missing_model_files,
    transformers_pin_error,
)
from .fbgm import bootstrap_fbgm, fbgm_asset_problems
from .funbgcex import (
    FUNBGCEX_DATA_FILES,
    FUNBGCEX_RUNTIME_BINARIES,
    FUNBGCEX_RUNTIME_MODULES,
    bootstrap_funbgcex,
    check_funbgcex_assets,
    funbgcex_package_problem,
)
from .icsbgc import bootstrap_icsbgc, check_icsbgc_assets, icsbgc_assets_dir
from .maspr import bootstrap_maspr, check_maspr_health
from .mining import (
    check_antismash_databases,
    check_nrpys_import,
    setup_antismash,
)
from .reporting import PipelineReporter
from .starfish import (
    REQUIRED_STARFISH_ASSETS,
    REQUIRED_STARFISH_BINARIES,
    STARFISH_ENV_VAR,
    STARFISH_TOOLKIT_ENV_FILE,
    STARFISH_TOOLKIT_ENV_NAME,
    bootstrap_starfish,
    check_starfish_assets,
    find_starfish_binaries,
    get_starfish_db_dir,
    starfish_binaries_problem,
)
from .toucan import bootstrap_toucan, check_toucan_assets, toucan_assets_dir

# ---------------------------------------------------------------------------
# Readiness gates (AGENTS.md Mandatory Rule: a missing binary, package or model
# weight is a pre-flight failure, never a silent fallback).
# ---------------------------------------------------------------------------

#: Binaries a tool cannot run without. Each is recorded in ``status["binaries"]``
#: and a missing one sets ``ready=False``.
REQUIRED_BINARIES: dict[str, tuple[str, ...]] = {
    "admet_ai": ("admet_predict",),
    "cassis": ("perl", "meme", "fimo"),
    "smips": ("perl", "nextflow"),
    "mibig_blast": ("diamond",),
}

#: Binaries recorded for information only; their absence never changes readiness.
OPTIONAL_BINARIES: dict[str, tuple[str, ...]] = {
    "icsbgc": ("hmmpress",),
    "mibig_blast": ("blastp",),
}

_BINARY_INSTALL_HINTS: dict[str, str] = {
    "admet_predict": "ADMET-AI (pip package admet-ai==2.0.1, installed only by workflow/envs/admet_ai.yaml)",
    "meme": "the MEME Suite 4.12.0 (workflow/envs/meme.yaml, conda env 'funsuite-meme'; set FUNSUITE_MEME_DIR to its bin/)",
    "fimo": "the MEME Suite 4.12.0 (workflow/envs/meme.yaml, conda env 'funsuite-meme'; set FUNSUITE_MEME_DIR to its bin/)",
    "perl": "perl >= 5.30 with the cassis.pl modules (workflow/envs/cassis.yaml + cassis.post-deploy.sh)",
    "diamond": "DIAMOND (conda install -c bioconda diamond)",
    "nextflow": (
        "Nextflow >= 25.10.4 on Java 17, which runs the InterProScan 6 pipeline (nextflow 26.04.3 + "
        "openjdk 17 in workflow/envs/smips.yaml, conda env 'funsuite-smips')"
    ),
}

#: Root environment spec (repository root). Every tool not listed in
#: ``DEDICATED_ENV_TOOLS`` gets its Python packages from it when the env is created.
ROOT_ENV_FILE = "environment.yml"
ROOT_ENV_NAME = "funsuite-bgc-np"

#: Tools whose Python packages never enter the root environment: their pins are mutually
#: exclusive with antiSMASH's ``biopython==1.81`` (raichu 1.0.2 pins ``==1.76``; funbgcex
#: 1.0.1 pins ``>=1.85`` and needs tensorflow) or they carry their own heavy stack
#: (CoreFinder: transformers; ADMET-AI: torch>=2.8, chemprop, lightning, PyPI rdkit).
#: ``funsuite setup`` downloads their assets from any environment but never pip-installs a
#: package: the packages come from the listed env file when that environment is created
#: (``*.post-deploy.sh`` pins and hash-checks the conflicting ones) and are verified with
#: ``funsuite setup --check-only`` inside it.
DEDICATED_ENV_TOOLS: dict[str, tuple[str, str]] = {
    "admet_ai": ("workflow/envs/admet_ai.yaml", "funsuite-admet-ai"),
    "corefinder": ("workflow/envs/corefinder.yaml", "funsuite-corefinder"),
    "funbgcex": ("workflow/envs/funbgcex.yaml", "funsuite-funbgcex"),
    "raichu": ("workflow/envs/raichu.yaml", "funsuite-raichu"),
}

#: Helper environments (T32 MEME, T37 MASPR, T79 starfish): a tool's runtime that lives in a
#: conda env *without* the funsuite package, reached through an environment variable that
#: names it. ``funsuite setup`` configures the tool's assets from any environment and defers
#: the runtime check to that env, exactly as for ``DEDICATED_ENV_TOOLS``.
HELPER_ENV_TOOLS: dict[str, tuple[str, str, str]] = {
    "maspr": ("workflow/envs/maspr.yaml", "funsuite-maspr", "FUNSUITE_MASPR_ENV"),
    "starfish": (STARFISH_TOOLKIT_ENV_FILE, STARFISH_TOOLKIT_ENV_NAME, STARFISH_ENV_VAR),
}

#: Health keys a helper environment provides that are not Python packages: the binaries of
#: the starfish toolkit. MASPR's helper env provides packages only (``PACKAGE_BINARIES``).
HELPER_ENV_BINARIES: dict[str, frozenset[str]] = {
    "starfish": frozenset(REQUIRED_STARFISH_BINARIES),
}

#: Rule environments (T34, T36) that carry the funsuite package plus a non-Python runtime: that
#: runtime in words and the ``check_tool_health`` keys that environment provides (``smips``:
#: perl < 5.24 with the ``smips.pl`` modules, and the Nextflow + Java 17 that run InterProScan 6;
#: ``cassis`` and ``icsbgc``: perl with the ``cassis.pl`` modules, four of them from CPAN in the
#: env's post-deploy script). ``funsuite setup`` defers those keys to
#: ``conda run -n <env> funsuite setup --check-only``, exactly as for ``DEDICATED_ENV_TOOLS``;
#: any other missing key still aborts.
RULE_ENV_TOOLS: dict[str, tuple[str, str, str, frozenset[str]]] = {
    "cassis": (
        "workflow/envs/cassis.yaml",
        "funsuite-cassis",
        "perl and the cassis.pl modules",
        frozenset({"perl", "perl_modules"}),
    ),
    "icsbgc": (
        "workflow/envs/icsbgc.yaml",
        "funsuite-icsbgc",
        "perl and the cassis.pl modules",
        frozenset({"perl", "perl_modules"}),
    ),
    "smips": (
        "workflow/envs/smips.yaml",
        "funsuite-smips",
        "perl and Nextflow",
        frozenset({"perl", "perl_modules", "smips_pl_compiles", "nextflow"}),
    ),
}

#: The MEME Suite 4.12.0 that ``cassis.pl`` calls (T32): a helper environment without the
#: funsuite package that no rule environment contains, reached through ``FUNSUITE_MEME_DIR``.
#: ``funsuite setup`` defers the ``meme`` / ``fimo`` keys of the tools that run ``cassis.pl``.
MEME_HELPER_ENV: tuple[str, str, str] = (
    "workflow/envs/meme.yaml",
    "funsuite-meme",
    "FUNSUITE_MEME_DIR",
)
MEME_HELPER_ENV_TOOLS = frozenset({"cassis", "icsbgc"})
MEME_HEALTH_KEYS = frozenset(MEME_BINARIES)

#: ``smips`` keys only an InterProScan install provides. InterProScan 6 runs its member tools in
#: containers: on a host without a usable container engine ``funsuite setup`` installs nothing
#: and reports them instead of aborting (T80).
INTERPROSCAN_HEALTH_KEYS = frozenset(
    {"interproscan_pipeline", "interproscan_data", "interproscan_containers"}
)

#: Console scripts that a pip package installs: when that package is absent the binary is
#: absent too, and ``setup_all_tools`` defers both to the tool's dedicated environment
#: instead of reporting a separately missing binary. ``maspr_env_python`` is the helper
#: environment's interpreter, absent exactly when its packages are.
PACKAGE_BINARIES: dict[str, str] = {"admet_predict": "admet-ai", "maspr_env_python": "uvicorn"}


def package_env_hint(tool: str) -> str:
    """Environment spec that provides a tool's Python packages (at creation time only)."""
    env_file, env_name = DEDICATED_ENV_TOOLS.get(tool, (ROOT_ENV_FILE, ROOT_ENV_NAME))
    return f"{env_file} (conda env '{env_name}')"


#: Every name ``check_tool_health`` / ``preflight_check_tools`` accept. Pipeline steps
#: (``structure``, ``classify``, ``bioactivity``, ``consolidate``) are composite entries
#: that expand to the real tools the step calls.
KNOWN_TOOLS: frozenset[str] = frozenset(
    {
        "antismash",
        "corefinder",
        "fbgm",
        "funbgcex",
        "icsbgc",
        "toucan",
        "cassis",
        "smips",
        "starfish",
        "bigscape",
        "mibig_blast",
        "stachelhaus_nn",
        "maspr",
        "raichu",
        "structure",
        "classify",
        "bioactivity",
        "predict",
        "consolidate",
        "consolidation",
        "bgc_mac_map",
        "bgc_mac",
        "bgc_map",
        "bgc_annotation",
        "npclassifier",
        "classyfire",
        "admet_ai",
    }
)

#: Bundled A-domain reference table of the Stachelhaus-NN matcher (Step 2). It is the only
#: asset behind the ``stachelhaus_nn`` tool id (docs/step_02_structure_prediction.md §4.2);
#: ``maspr`` is the upstream MASPR predictor (§4.3, T37).
STACHELHAUS_REFERENCE_TSV = Path(__file__).parent / "data" / "maspr" / "adomain_reference_data.tsv"


def required_tools_for_step(
    step: int,
    *,
    engine: str = "ensemble",
    skip_raichu: bool = False,
    skip_bgc_map: bool = False,
    skip_bgc_mac: bool = False,
    skip_npclassifier: bool = False,
    skip_classyfire: bool = False,
    skip_admet_ai: bool = False,
) -> list[str]:
    """Names of the tools a pipeline step will call with the given options.

    Shared by the CLI (``funsuite structure|classify|bioactivity``), the web runner and the
    composite ``structure`` / ``classify`` health checks used by the Snakemake pre-flight, so
    every execution path gates on the same real tools. Each name must pass ``ensure_tool_ready``.
    """
    if step == 2:
        if engine == "maspr":
            # MASPR alone relabels the A domains: no RAIChU synthesis runs, so there is no
            # SMILES for BGC-MAP to score and neither is gated.
            return ["maspr"]
        tools: list[str] = []
        if engine == "ensemble":
            tools.append("stachelhaus_nn")
        if engine in ("ensemble", "raichu") and not skip_raichu:
            tools.append("raichu")
        if not skip_bgc_map:
            tools.append("bgc_mac_map")
        return tools
    if step == 3:
        tools = [] if skip_bgc_mac else ["bgc_mac_map"]
        if not skip_npclassifier:
            tools.append("npclassifier")
        if not skip_classyfire:
            tools.append("classyfire")
        return tools
    if step == 4:
        # PIKAChU (molecular weight) always; ADMET-AI (T40) unless --skip-admet-ai.
        tools = ["bioactivity"]
        if not skip_admet_ai:
            tools.append("admet_ai")
        return tools
    raise ValueError(f"required_tools_for_step: step must be 2, 3 or 4, got {step!r}")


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
                f"created from {package_env_hint(status['name'])}; create that environment "
                "and rerun inside it (nothing is pip-installed by 'funsuite setup' or at run time)."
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


def _check_cassis_stack(status: dict[str, Any]) -> None:
    """Record what the upstream ``cassis.pl`` needs (``cassis`` and, since T36, ``icsbgc``).

    The clone must hold ``cassis.pl`` and ``cassis_meme.pl``, ``perl`` must load the modules
    they import, and the MEME Suite binaries must resolve (PATH or ``FUNSUITE_MEME_DIR``).
    Nothing is downloaded; a missing piece sets ``ready`` to False with the install hint.
    """
    assets_ready = (
        upstream_cassis_script() is not None and upstream_cassis_meme_script() is not None
    )
    status["assets"]["models_and_databases"] = assets_ready
    if not assets_ready:
        status["ready"] = False
        status["errors"].append(
            "Upstream CASSIS clone missing or incomplete (third_party/cassis/cassis.pl and "
            "cassis_meme.pl). Run 'funsuite setup' or 'funsuite bootstrap-cassis'."
        )

    perl = shutil.which("perl")
    status["binaries"]["perl"] = perl is not None
    if perl is None:
        status["ready"] = False
        status["errors"].append(
            "Required binary 'perl' not found on PATH: create workflow/envs/cassis.yaml "
            "(conda env 'funsuite-cassis') or workflow/envs/icsbgc.yaml (conda env "
            "'funsuite-icsbgc') during installation and rerun inside it."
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
                "cassis.post-deploy.sh / icsbgc.post-deploy.sh for the CPAN-only ones); "
                "nothing is installed at run time."
            )

    # MEME/FIMO motif discovery is the CASSIS algorithm: required, not optional.
    for binary, found in find_meme_binaries().items():
        status["binaries"][binary] = found is not None
        if found is None:
            status["ready"] = False
            status["errors"].append(
                f"Required binary '{binary}' (MEME Suite {MEME_SUPPORTED_VERSION}) not found "
                "on PATH or in FUNSUITE_MEME_DIR: create workflow/envs/meme.yaml (conda env "
                "'funsuite-meme') during installation and point FUNSUITE_MEME_DIR at its "
                "bin/ directory. cassis.pl needs MEME < 5 (FIMO must write fimo.txt)."
            )


def check_tool_health(tool_name: str) -> dict[str, Any]:
    """Inspect dependencies, binaries, and asset files for a given tool."""
    name = tool_name.lower().strip()
    status = _new_status(name)

    if name == "antismash":
        # nrpys is antiSMASH's NRPS/PKS predictor; a broken build (e.g. the bioconda noarch
        # wheel on macOS arm64) is an installation problem reported here, never repaired.
        nrpys_error = check_nrpys_import()
        status["packages"]["nrpys"] = nrpys_error is None
        if nrpys_error:
            status["ready"] = False
            status["errors"].append(nrpys_error)
        antismash_bin = shutil.which("antismash")
        downloader_bin = shutil.which("download-antismash-databases")
        status["binaries"]["antismash"] = antismash_bin is not None
        status["binaries"]["download-antismash-databases"] = downloader_bin is not None
        if not antismash_bin:
            status["ready"] = False
            status["errors"].append(
                "antiSMASH binary not found on PATH. Install via conda: conda install -c bioconda antismash"
            )
        if not downloader_bin:
            status["ready"] = False
            status["errors"].append(
                "download-antismash-databases binary not found on PATH."
            )

        db_ready = check_antismash_databases()
        status["assets"]["databases"] = db_ready
        if not db_ready:
            status["ready"] = False
            status["errors"].append(
                "antiSMASH databases not found on disk. Run 'funsuite setup' during installation to download them."
            )

    elif name == "corefinder":
        cf_modules = {
            "torch": "torch",
            "transformers": "transformers",
            "huggingface_hub": "huggingface_hub",
            "tqdm": "tqdm",
            "Bio": "biopython",
            "pandas": "pandas",
            "pkg_resources": "setuptools<81",
        }
        _check_packages(status, cf_modules)
        # The pin is a package requirement: in the root environment (transformers 5) it is
        # deferred to the funsuite-corefinder env like any other missing package.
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
            )
        if esm_missing:
            status["ready"] = False
            status["errors"].append(
                f"ESM-2 embedder snapshot missing in {assets / 'huggingface'} "
                f"({', '.join(esm_missing)}). Run 'funsuite setup' during installation; "
                "CoreFinder runs offline and never downloads it."
            )

    elif name == "fbgm":
        fbgm_modules = {
            "torch": "torch",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
            "pygustus": "pygustus",
            "pyhmmer": "pyhmmer",
            "esm": "fair-esm",
            "bokeh": "bokeh",
            "plotly": "plotly",
        }
        _check_packages(status, fbgm_modules)

        # Clone at the pinned commit with its edits, Figshare files, AUGUSTUS config.
        for key, problems in fbgm_asset_problems().items():
            status["assets"][key] = not problems
            if problems:
                status["ready"] = False
                status["errors"].extend(problems)

    elif name == "funbgcex":
        for binary in FUNBGCEX_RUNTIME_BINARIES:
            found = shutil.which(binary) is not None
            status["binaries"][binary] = found
            if not found:
                status["ready"] = False
                status["errors"].append(
                    f"Binary '{binary}' not found on PATH. Install via conda: conda install -c bioconda {binary}"
                )

        _check_packages(status, FUNBGCEX_RUNTIME_MODULES)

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
            )

        # cassis.pl delimits every anchor (T36): the CASSIS stack (clone, perl with its
        # modules, meme/fimo) is required; `funsuite icsbgc --skip-cassis` verifies without
        # it through prepare_icsbgc. `hmmpress` is recorded for information.
        _check_cassis_stack(status)
        _check_binaries(status, "icsbgc")

    elif name == "toucan":
        toucan_modules = {
            "sklearn": "scikit-learn",
            "joblib": "joblib",
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "numpy": "numpy",
        }
        _check_packages(status, toucan_modules)

        assets = toucan_assets_dir()
        assets_ready = check_toucan_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"Pfam-window classifier (funsuite-pfamwin) assets missing or incomplete in {assets}: "
                "the models, the model card with held-out metrics and the Pfam subset are built by "
                "'funsuite setup' or 'funsuite bootstrap-toucan'."
            )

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
        # InterProScan 6 (T80): the install of FUNSUITE_INTERPROSCAN_DIR or funsuite setup at
        # release 6.0.2.2, every data directory and image a run would otherwise download, and
        # Nextflow >= 25.10.4 on a Java its launcher accepts. A TSV computed elsewhere
        # (--interproscan-tsv) is verified by prepare_smips instead.
        _check_packages(status, {"Bio": "biopython"})

        smips_script = upstream_smips_script()
        status["assets"]["models_and_databases"] = smips_script is not None
        if smips_script is None:
            status["ready"] = False
            status["errors"].append(
                "Upstream SMIPS clone missing (third_party/smips/smips.pl). Run 'funsuite setup' "
                "or 'funsuite bootstrap-cassis'."
            )

        perl = shutil.which("perl")
        status["binaries"]["perl"] = perl is not None
        if perl is None:
            status["ready"] = False
            status["errors"].append(
                "Required binary 'perl' not found on PATH: create workflow/envs/smips.yaml "
                f"(conda env 'funsuite-smips', perl < {SMIPS_PERL_MAX_VERSION}) during "
                "installation and rerun inside it."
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
                )
            elif smips_script is not None:
                compile_error = smips_pl_compile_error(perl, smips_script)
                status["assets"]["smips_pl_compiles"] = compile_error is None
                if compile_error:
                    status["ready"] = False
                    status["errors"].append(
                        f"smips.pl does not compile with {perl}: {compile_error}. smips.pl "
                        f"uses 'keys $hashref', which perl {SMIPS_PERL_MAX_VERSION}+ rejects; "
                        f"use the perl < {SMIPS_PERL_MAX_VERSION} of workflow/envs/smips.yaml "
                        "(conda env 'funsuite-smips')."
                    )

        interproscan = check_interproscan()
        status["binaries"]["nextflow"] = not interproscan["nextflow"]
        status["assets"]["interproscan_pipeline"] = not interproscan["interproscan_pipeline"]
        for key in ("interproscan_data", "interproscan_containers"):
            # evaluated only when an install was found; a reported problem always counts
            if not interproscan["interproscan_pipeline"] or interproscan[key]:
                status["assets"][key] = not interproscan[key]
        for problems in interproscan.values():
            if problems:
                status["ready"] = False
                status["errors"].extend(problems)

    elif name == "starfish":
        # biopython reads the gene models through consolidation/genome_io.py.
        _check_packages(status, {"Bio": "biopython"})

        assets_ready = check_starfish_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"starfish assets ({', '.join(REQUIRED_STARFISH_ASSETS)}) missing in "
                f"{get_starfish_db_dir()}. Run 'funsuite setup' or 'funsuite bootstrap-starfish'."
            )

        # The single-genome chain (annotate -> consolidate -> sketch + family hmmsearch): what
        # `starfish annotate` checks for (main/annotate:85) plus the dispatcher, all in the
        # FUNSUITE_STARFISH_ENV toolkit when it is set, else on PATH (T79). `cnef` (only
        # `flank`) and `blastn` (only `insert`/`extend`) are out of the single-genome scope.
        found = find_starfish_binaries()
        status["binaries"].update({binary: path is not None for binary, path in found.items()})
        problem = starfish_binaries_problem(found)
        if problem:
            status["ready"] = False
            status["errors"].append(problem)

    elif name == "bigscape":
        has_module = importlib.util.find_spec("big_scape") is not None
        bigscape_bin = shutil.which("bigscape")
        status["packages"]["big_scape"] = has_module
        status["binaries"]["bigscape"] = bigscape_bin is not None
        if not has_module and not bigscape_bin:
            status["ready"] = False
            status["errors"].append(
                "BiG-SCAPE is not installed. Install via conda: conda install -c bioconda bigscape>=2.0.3"
            )

        try:
            from .bigscape import find_pfam_database

            pfam_path = find_pfam_database()
            status["assets"]["pfam"] = pfam_path.is_file()
        except FileNotFoundError:
            status["assets"]["pfam"] = False
            status["ready"] = False
            status["errors"].append(
                "Pfam-A.hmm not found on disk. Run 'funsuite setup' or 'download-antismash-databases'."
            )

    elif name == "mibig_blast":
        # KnownClusterBlast runs DIAMOND against proteins.dmnd; blastp is only reported.
        _check_binaries(status, "mibig_blast")

        try:
            from .mibig_blast import find_mibig_database

            dmnd, _, clusters = find_mibig_database()
            status["assets"]["mibig_dmnd"] = dmnd.is_file()
            status["assets"]["clusters_txt"] = clusters.is_file()
        except FileNotFoundError:
            status["assets"]["mibig_dmnd"] = False
            status["ready"] = False
            status["errors"].append(
                "MIBiG database (proteins.dmnd, clusters.txt) not found. Run 'funsuite setup' or 'download-antismash-databases'."
            )

    elif name == "maspr":
        # Upstream MASPR (T37): pinned clone, model, platform aden_predict, ESM-2 650M in the
        # torch hub cache, and the helper environment's packages (probed in its interpreter).
        return check_maspr_health()

    elif name == "stachelhaus_nn":
        # The FunSuite Stachelhaus-NN matcher: its only asset is the bundled reference table
        # (no packages, no weights). Every row must have 21 fields.
        from .step2_structure_predictor import load_stachelhaus_reference

        try:
            load_stachelhaus_reference(STACHELHAUS_REFERENCE_TSV)
        except ValueError as exc:
            status["assets"]["reference_tsv"] = False
            status["ready"] = False
            status["errors"].append(f"Stachelhaus-NN A-domain reference table unusable: {exc}")
        else:
            status["assets"]["reference_tsv"] = True

    elif name == "raichu":
        _check_packages(
            status,
            {
                "raichu": "raichu",
                "pikachu": "pikachu-chem",
                "timeout_decorator": "timeout-decorator",
            },
        )

    elif name == "structure":
        # Step 2 (ensemble engine): Stachelhaus-NN matcher + RAIChU + BGC-MAP. The Snakemake
        # gate substitutes `required_tools_for_step(2, engine=...)` for another engine.
        return _composite_health(name, required_tools_for_step(2))

    elif name == "classify":
        # Step 3 (bgc_mac method): BGC-MAC checkpoints and ESM-2 650M weights, plus the
        # NPClassifier and ClassyFire REST adapters (endpoint URLs, cache directories and, for
        # ClassyFire, the rdkit package; no local assets).
        return _composite_health(name, required_tools_for_step(3))

    elif name in ("bioactivity", "predict"):
        # Step 4's PIKAChU molecular weight; ADMET-AI is the separate "admet_ai" gate that
        # ``required_tools_for_step(4)`` adds unless --skip-admet-ai.
        _check_packages(status, {"pikachu": "pikachu-chem"})

    elif name == "admet_ai":
        # ADMET-AI (T40): the upstream `admet_predict` console script and the packages it imports.
        # The Chemprop ensembles and the DrugBank reference set ship inside the admet-ai wheel
        # (nothing is downloaded), so the asset check only confirms the installed package is
        # complete. All of it lives in workflow/envs/admet_ai.yaml.
        _check_binaries(status, "admet_ai")
        _check_packages(
            status,
            {
                "admet_ai": "admet-ai",
                "chemprop": "chemprop",
                "rdkit": "rdkit",
                "torch": "torch",
                "lightning": "lightning",
            },
        )
        if status["packages"]["admet-ai"]:
            from .admet_ai import admet_ai_version, missing_admet_ai_assets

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

    elif name in ("bgc_mac_map", "bgc_mac", "bgc_map", "bgc_annotation"):
        from .bgc_mac_map import check_bgc_annotation_assets

        return check_bgc_annotation_assets()

    elif name == "npclassifier":
        # REST service (T38): nothing is installed locally. The check validates the endpoint
        # URL and the cache directory without touching the network; reachability is only
        # known at run time, where a failed call leaves the fields null with a warning.
        from .npclassifier import check_npclassifier_health

        return check_npclassifier_health()

    elif name == "classyfire":
        # REST service (T39): nothing is installed locally beyond rdkit (InChIKeys). The check
        # validates the package, the host URLs and the cache directory without touching the
        # network; reachability is probed once by `funsuite setup` and known at run time.
        from .classyfire import check_classyfire_health

        return check_classyfire_health()

    else:
        status["ready"] = False
        status["errors"].append(
            f"Unknown tool '{tool_name}'. Known tools: {', '.join(sorted(KNOWN_TOOLS))}"
        )

    return status


def ensure_tool_ready(
    tool_name: str,
    reporter: PipelineReporter | None = None,
    auto_download: bool = False,
) -> None:
    """Pre-flight check: guarantee that a tool's dependencies and assets are 100% set.

    By default, auto_download is FALSE: all downloads and configurations must occur
    during installation and NOT during initialization. If any dependency or asset
    is missing, halts immediately with instructions to run 'funsuite setup'.
    """
    health = check_tool_health(tool_name)
    if not health["ready"]:
        errors_str = "\n  - ".join(health["errors"])
        if auto_download:
            # Only used during explicit installation/setup commands
            bootstrap_tool(tool_name, reporter=reporter)
            health_after = check_tool_health(tool_name)
            if not health_after["ready"]:
                err_after = "\n  - ".join(health_after["errors"])
                raise RuntimeError(f"Tool '{tool_name}' setup failed:\n  - {err_after}")
            return

        raise RuntimeError(
            f"Tool '{tool_name}' failed pre-flight verification:\n  - {errors_str}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' during installation before starting the pipeline."
        )


def bootstrap_tool(tool_name: str, reporter: PipelineReporter | None = None) -> bool:
    """Bootstrap assets and databases for a tool during installation."""
    name = tool_name.lower().strip()
    if reporter:
        reporter.initialization(f"Installing and configuring tool assets: {name}")

    if name == "antismash":
        setup_antismash(reporter=reporter)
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
        # cassis.pl delimits every anchor (T36): its clone is an icsbgc asset too, and
        # `cassis` comes after `icsbgc` in setup_all_tools.
        bootstrap_icsbgc(reporter=reporter)
        bootstrap_cassis(reporter=reporter)
        return True
    elif name == "toucan":
        bootstrap_toucan(reporter=reporter)
        return True
    elif name == "cassis":
        bootstrap_cassis(reporter=reporter)
        return True
    elif name == "smips":
        # The smips.pl clone, then InterProScan 6 with its data and images (T80; needs a
        # container engine, otherwise nothing is downloaded).
        bootstrap_cassis(reporter=reporter)
        bootstrap_interproscan(reporter=reporter)
        return True
    elif name == "starfish":
        bootstrap_starfish(reporter=reporter)
        return True
    elif name == "bigscape":
        bootstrap_bigscape(reporter=reporter)
        return True
    elif name == "mibig_blast":
        setup_antismash(reporter=reporter)
        return True
    elif name in ("bgc_mac_map", "bgc_mac", "bgc_map", "bgc_annotation"):
        from .bgc_mac_map import bootstrap_bgc_annotation

        bootstrap_bgc_annotation(reporter=reporter)
        return True
    elif name == "maspr":
        bootstrap_maspr(reporter=reporter)
        return True
    elif name == "stachelhaus_nn":
        bootstrap_stachelhaus_nn(reporter=reporter)
        return True
    elif name == "raichu":
        bootstrap_raichu(reporter=reporter)
        return True
    elif name in ("structure", "classify"):
        for component in required_tools_for_step(2 if name == "structure" else 3):
            bootstrap_tool(component, reporter=reporter)
        return True
    elif name in ("bioactivity", "predict", "consolidate", "consolidation", "npclassifier"):
        # Pure-Python pipeline steps and the NPClassifier REST adapter: nothing to download;
        # packages come from environment.yml (NPClassifier uses only the stdlib).
        _report_no_assets(name, reporter=reporter)
        return True
    elif name == "admet_ai":
        # ADMET-AI (T40): nothing to download, the Chemprop ensembles and the DrugBank reference
        # set ship inside the admet-ai wheel that workflow/envs/admet_ai.yaml installs.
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


def _report_no_assets(name: str, reporter: PipelineReporter | None = None) -> None:
    """Installation step for tools made of Python packages only: nothing to download.

    Nothing is pip-installed here (T05): the packages come from the environment spec when
    the environment is created, and ``check_tool_health`` reports any that are missing.
    """
    msg = f"{name}: no assets to download; Python packages come from {package_env_hint(name)}"
    if reporter:
        reporter.initialization(msg)
    else:
        print(f"  ➜ {msg}")


def bootstrap_raichu(reporter: PipelineReporter | None = None) -> None:
    """RAIChU has no downloadable assets; its packages come from workflow/envs/raichu.yaml."""
    _report_no_assets("raichu", reporter=reporter)


def bootstrap_stachelhaus_nn(reporter: PipelineReporter | None = None) -> Path:
    """Nothing to download: the Stachelhaus-NN matcher ships its reference table in the package.

    Validates the bundled table (21 fields per row) so a corrupt checkout fails at
    installation rather than at run time; ``check_tool_health("maspr")`` repeats the check.
    """
    records = _load_stachelhaus_reference_for_setup()
    msg = (
        f"Stachelhaus-NN reference table present: {STACHELHAUS_REFERENCE_TSV} "
        f"({len(records)} records)"
    )
    if reporter:
        reporter.initialization(msg)
    else:
        print(f"  ➜ {msg}")
    return STACHELHAUS_REFERENCE_TSV


def _load_stachelhaus_reference_for_setup() -> list[dict[str, str]]:
    from .step2_structure_predictor import load_stachelhaus_reference

    return load_stachelhaus_reference(STACHELHAUS_REFERENCE_TSV)

def bootstrap_bigscape(reporter: PipelineReporter | None = None) -> bool:
    """Verify BiG-SCAPE dependencies, Pfam-A.hmm, and set up MIBiG references."""
    from .bigscape import verify_bigscape_dependencies

    try:
        verify_bigscape_dependencies()
        if reporter:
            reporter.initialization("BiG-SCAPE binary and Pfam database verified.")
    except RuntimeError as err:
        if reporter:
            reporter.warning(f"BiG-SCAPE verification notice: {err}")
        print(f"  ➜ {err}")

    # Ensure ~/.funsuite/bigscape/mibig directory exists for reference BGCs
    bs_mibig_dir = Path.home() / ".funsuite" / "bigscape" / "mibig"
    bs_mibig_dir.mkdir(parents=True, exist_ok=True)
    return True


def _only_packages_missing(health: dict[str, Any]) -> bool:
    """True when a tool's binaries and assets are present and only Python packages are absent.

    A console script of a missing pip package (``PACKAGE_BINARIES``) counts as that package.
    """
    missing_packages = [k for k, v in health.get("packages", {}).items() if not v]
    missing_other = [
        k
        for section in ("binaries", "assets")
        for k, v in health.get(section, {}).items()
        if not v and not (section == "binaries" and PACKAGE_BINARIES.get(k) in missing_packages)
    ]
    return bool(missing_packages) and not missing_other


def _missing_health_keys(health: dict[str, Any]) -> set[str]:
    return {
        key
        for section in ("binaries", "packages", "assets")
        for key, present in health.get(section, {}).items()
        if not present
    }


def _only_helper_env_parts_missing(tool: str, health: dict[str, Any]) -> bool:
    """True when every missing key of a ``HELPER_ENV_TOOLS`` tool is one its helper env provides."""
    binaries = HELPER_ENV_BINARIES.get(tool)
    if binaries is None:
        return _only_packages_missing(health)
    missing = _missing_health_keys(health)
    return bool(missing) and missing <= binaries


def _only_rule_env_parts_missing(tool: str, health: dict[str, Any]) -> bool:
    """True when every missing key of a ``RULE_ENV_TOOLS`` tool is one its rule env provides,
    one the MEME helper env provides (``MEME_HELPER_ENV_TOOLS``) or, on a host without a
    container engine for InterProScan, one only InterProScan provides."""
    allowed = set(RULE_ENV_TOOLS[tool][3])
    if tool in MEME_HELPER_ENV_TOOLS:
        allowed |= MEME_HEALTH_KEYS
    missing = _missing_health_keys(health)
    if missing & INTERPROSCAN_HEALTH_KEYS and detect_container_engine() is None:
        allowed |= INTERPROSCAN_HEALTH_KEYS
    return bool(missing) and missing <= allowed


def _print_health(tool: str, health: dict[str, Any]) -> None:
    if health["ready"]:
        print(f"  ✓ {tool}: ready")
        return
    print(f"  ✗ {tool}: NOT ready")
    for err in health["errors"]:
        print(f"    - {err}")
    if tool in DEDICATED_ENV_TOOLS:
        env_file, env_name = DEDICATED_ENV_TOOLS[tool]
        print(
            f"    (its Python packages live only in {env_file}; run this check inside "
            f"conda env '{env_name}')"
        )
    elif tool in HELPER_ENV_TOOLS:
        env_file, env_name, env_var = HELPER_ENV_TOOLS[tool]
        print(
            f"    (its runtime is the helper environment {env_file}, conda env '{env_name}'; "
            f"point {env_var} at it)"
        )
    elif tool in RULE_ENV_TOOLS:
        env_file, env_name, runtime, _ = RULE_ENV_TOOLS[tool]
        print(
            f"    (its {runtime} come from {env_file}; run this check inside conda env "
            f"'{env_name}')"
        )


def setup_all_tools(
    reporter: PipelineReporter | None = None,
    check_only: bool = False,
) -> None:
    """Download and configure all tool assets, models and databases during installation.

    This is the INSTALLATION step. Python packages are never pip-installed here: they come
    from ``environment.yml`` or, for ``DEDICATED_ENV_TOOLS``, from the tool's own
    ``workflow/envs/<tool>.yaml`` when that environment is created. After completion the
    pipeline runs offline; a tool whose packages live in a dedicated environment has its
    assets configured here and is verified inside that environment.
    """
    print("=" * 70)
    print("FunSuite-BGC-NP: Automated Installation & Dependency Configuration")
    print("=" * 70)

    tools = [
        "antismash",
        "corefinder",
        "fbgm",
        "funbgcex",
        "icsbgc",
        "toucan",
        "cassis",
        "smips",
        "starfish",
        "bigscape",
        "mibig_blast",
        "stachelhaus_nn",
        "maspr",
        "raichu",
        "bgc_mac_map",
        "npclassifier",
        "classyfire",
        "admet_ai",
    ]

    # Configure tool assets (databases, models, code); packages are never installed here.
    deferred: list[str] = []
    for tool in tools:
        print(f"\n[Tool: {tool}]")
        if check_only:
            _print_health(tool, check_tool_health(tool))
            continue

        try:
            print(f"  Configuring assets for {tool}...")
            bootstrap_tool(tool, reporter=reporter)
            health = check_tool_health(tool)
            if health["ready"]:
                print(f"  ✓ {tool}: fully configured and verified")
            elif tool in DEDICATED_ENV_TOOLS and _only_packages_missing(health):
                env_file, env_name = DEDICATED_ENV_TOOLS[tool]
                deferred.append(tool)
                print(
                    f"  ○ {tool}: assets configured; its Python packages are not part of "
                    "this environment."
                )
                print(
                    f"    They are installed when {env_file} is created "
                    f"(mamba env create -f {env_file});"
                )
                print(f"    verify with: conda run -n {env_name} funsuite setup --check-only")
            elif tool in HELPER_ENV_TOOLS and _only_helper_env_parts_missing(tool, health):
                env_file, env_name, env_var = HELPER_ENV_TOOLS[tool]
                deferred.append(tool)
                print(
                    f"  ○ {tool}: assets configured; its runtime is the helper environment "
                    f"{env_file} (conda env '{env_name}'), which is not configured here."
                )
                print(
                    f"    Create it (conda env create -f {env_file}), point {env_var} at it "
                    "and rerun 'funsuite setup --check-only'."
                )
            elif tool in RULE_ENV_TOOLS and _only_rule_env_parts_missing(tool, health):
                env_file, env_name, runtime, env_keys = RULE_ENV_TOOLS[tool]
                missing = _missing_health_keys(health)
                deferred.append(tool)
                if missing & INTERPROSCAN_HEALTH_KEYS:
                    print(
                        f"  ○ {tool}: stays not ready on this host: InterProScan 6 needs a "
                        "container engine (routes above)."
                    )
                if missing & env_keys:
                    print(
                        f"  ○ {tool}: its {runtime} are not part of this environment; they "
                        f"are installed when {env_file} is created (mamba env create -f {env_file})."
                    )
                if missing & MEME_HEALTH_KEYS:
                    meme_file, meme_name, meme_var = MEME_HELPER_ENV
                    print(
                        f"  ○ {tool}: MEME Suite {MEME_SUPPORTED_VERSION} is the helper "
                        f"environment {meme_file} (conda env '{meme_name}'), which is not "
                        f"configured here; create it and point {meme_var} at its bin/."
                    )
                print(f"    verify with: conda run -n {env_name} funsuite setup --check-only")
            else:
                print(f"  ✗ {tool}: verification incomplete")
                for err in health["errors"]:
                    print(f"    - {err}")
                raise RuntimeError(f"Tool '{tool}' installation incomplete.")
        except Exception as exc:
            print(f"  ✗ {tool} error: {exc}")
            raise

    print("\n" + "=" * 70)
    if check_only:
        print("Pre-flight audit completed.")
    else:
        print("All downloads and configurations completed successfully.")
        if deferred:
            print(
                "Verified in this environment except: "
                + ", ".join(deferred)
                + " (their packages or runtimes live in their own workflow/envs/ environment, "
                "or cannot be installed on this host; see the notes above)."
            )
        else:
            print("The pipeline is now fully configured and ready to run.")
    print("=" * 70)


def preflight_check_tools(
    tools: dict[str, list[str]] | None = None,
    reporter: PipelineReporter | None = None,
    auto_download: bool = False,
) -> None:
    """Validate all tools requested by the pipeline before any job execution.

    By default, auto_download is False: guarantees no downloading occurs during
    initialization/runtime.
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
    for tool in sorted(tool_set):
        ensure_tool_ready(tool.lower(), reporter=reporter, auto_download=auto_download)
