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

from .cassis import bootstrap_cassis, cassis_assets_dir, check_cassis_assets
from .corefinder import bootstrap_corefinder, corefinder_assets_dir
from .fbgm import bootstrap_fbgm, fbgm_assets_dir
from .funbgcex import (
    FUNBGCEX_RUNTIME_BINARIES,
    FUNBGCEX_RUNTIME_MODULES,
    bootstrap_funbgcex,
    check_funbgcex_assets,
    funbgcex_assets_dir,
)
from .icsbgc import bootstrap_icsbgc, check_icsbgc_assets, icsbgc_assets_dir
from .mining import (
    check_antismash_databases,
    check_nrpys_import,
    setup_antismash,
)
from .reporting import PipelineReporter
from .starfish import bootstrap_starfish, check_starfish_assets, starfish_assets_dir
from .toucan import bootstrap_toucan, check_toucan_assets, toucan_assets_dir

# ---------------------------------------------------------------------------
# Readiness gates (AGENTS.md Mandatory Rule: a missing binary, package or model
# weight is a pre-flight failure, never a silent fallback).
# ---------------------------------------------------------------------------

#: Binaries a tool cannot run without. Each is recorded in ``status["binaries"]``
#: and a missing one sets ``ready=False``.
REQUIRED_BINARIES: dict[str, tuple[str, ...]] = {
    "starfish": ("starfish", "cnef"),
    "cassis": ("meme", "fimo"),
    "smips": ("meme", "fimo"),
    "icsbgc": ("meme", "fimo"),
    "mibig_blast": ("diamond",),
}

#: Binaries recorded for information only; their absence never changes readiness.
OPTIONAL_BINARIES: dict[str, tuple[str, ...]] = {
    "starfish": ("metaeuk", "blastn", "bedtools"),
    "icsbgc": ("hmmpress",),
    "mibig_blast": ("blastp",),
}

_BINARY_INSTALL_HINTS: dict[str, str] = {
    "starfish": "the starfish toolkit (https://github.com/egluckthaler/starfish)",
    "cnef": "the starfish toolkit (https://github.com/egluckthaler/starfish)",
    "meme": "the MEME Suite (conda install -c bioconda meme)",
    "fimo": "the MEME Suite (conda install -c bioconda meme)",
    "diamond": "DIAMOND (conda install -c bioconda diamond)",
}

#: Root environment spec (repository root). Every tool not listed in
#: ``DEDICATED_ENV_TOOLS`` gets its Python packages from it when the env is created.
ROOT_ENV_FILE = "environment.yml"
ROOT_ENV_NAME = "funsuite-bgc-np"

#: Tools whose Python packages never enter the root environment: their pins are mutually
#: exclusive with antiSMASH's ``biopython==1.81`` (raichu 1.0.2 pins ``==1.76``; funbgcex
#: 1.0.1 pins ``>=1.85`` and needs tensorflow) or they carry their own heavy stack
#: (CoreFinder: transformers). ``funsuite setup`` downloads their assets from any
#: environment but never pip-installs a package: the packages come from the listed env
#: file when that environment is created (``*.post-deploy.sh`` pins and hash-checks the
#: conflicting ones) and are verified with ``funsuite setup --check-only`` inside it.
DEDICATED_ENV_TOOLS: dict[str, tuple[str, str]] = {
    "corefinder": ("workflow/envs/corefinder.yaml", "funsuite-corefinder"),
    "funbgcex": ("workflow/envs/funbgcex.yaml", "funsuite-funbgcex"),
    "raichu": ("workflow/envs/raichu.yaml", "funsuite-raichu"),
}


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
    }
)

#: fair-esm model name of the ESM-2 checkpoint MASPR embeds A-domains with.
MASPR_ESM_MODEL = "esm2_t30_150M_UR50D"
#: Download roots used by fair-esm 2.0.0 (``esm.pretrained._download_model_and_regression_data``
#: and ``esm.pretrained.load_regression_hub``).
_ESM_MODELS_URL = "https://dl.fbaipublicfiles.com/fair-esm/models"
_ESM_REGRESSION_URL = "https://dl.fbaipublicfiles.com/fair-esm/regression"
MASPR_REFERENCE_TSV = Path(__file__).parent / "data" / "maspr" / "adomain_reference_data.tsv"


def maspr_esm_checkpoint_candidates() -> tuple[Path, ...]:
    """Locations MASPR accepts for its ESM-2 checkpoint, in lookup order.

    Must stay in sync with ``MasprDeepLearningEngine._resolve_checkpoint`` in
    ``step2_structure_predictor.py``. ``bootstrap_maspr`` downloads to the first entry.
    """
    hub_checkpoints = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
    return (
        hub_checkpoints / f"{MASPR_ESM_MODEL}.pt",
        hub_checkpoints / "esm2_t33_650M_UR50D.pt",
        Path.home() / ".funsuite" / "maspr" / f"{MASPR_ESM_MODEL}.pt",
    )


def esm_contact_regression_path(checkpoint: Path) -> Path:
    """Co-located ``<model>-contact-regression.pt`` that ``esm.pretrained.load_model_and_alphabet_local`` requires."""
    return checkpoint.with_name(f"{checkpoint.stem}-contact-regression.pt")


def find_maspr_esm_checkpoint() -> Path | None:
    """First candidate checkpoint whose model and contact-regression files both exist."""
    for candidate in maspr_esm_checkpoint_candidates():
        if candidate.is_file() and esm_contact_regression_path(candidate).is_file():
            return candidate
    return None


def required_tools_for_step(
    step: int,
    *,
    engine: str = "ensemble",
    skip_raichu: bool = False,
    skip_bgc_map: bool = False,
    skip_bgc_mac: bool = False,
) -> list[str]:
    """Names of the tools a pipeline step will call with the given options.

    Shared by the CLI (``funsuite structure|classify|bioactivity``), the web runner and the
    composite ``structure`` / ``classify`` health checks used by the Snakemake pre-flight, so
    every execution path gates on the same real tools. Each name must pass ``ensure_tool_ready``.
    """
    if step == 2:
        tools: list[str] = []
        if engine in ("ensemble", "maspr"):
            tools.append("maspr")
        if engine in ("ensemble", "raichu") and not skip_raichu:
            tools.append("raichu")
        if not skip_bgc_map:
            tools.append("bgc_mac_map")
        return tools
    if step == 3:
        return [] if skip_bgc_mac else ["bgc_mac_map"]
    if step == 4:
        return ["bioactivity"]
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
        }
        _check_packages(status, cf_modules)

        assets = corefinder_assets_dir()
        source_ready = (assets / "source" / "main.py").is_file()
        model_dir = assets / "model" / "corefinder_model"
        model_ready = model_dir.is_dir() and any(model_dir.iterdir())
        status["assets"]["source"] = source_ready
        status["assets"]["model"] = model_ready
        if not source_ready or not model_ready:
            status["ready"] = False
            status["errors"].append(
                f"CoreFinder source code or model weights missing in {assets}. Run 'funsuite setup' during installation."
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

        assets = fbgm_assets_dir()
        source_ready = (assets / "source" / "f-bgm.py").is_file()
        model_ready = (assets / "model").is_dir() and any((assets / "model").iterdir())
        external_ready = (assets / "external_file").is_dir() and any(
            (assets / "external_file").iterdir()
        )
        status["assets"]["source"] = source_ready
        status["assets"]["model"] = model_ready
        status["assets"]["external_file"] = external_ready
        if not source_ready or not model_ready or not external_ready:
            status["ready"] = False
            status["errors"].append(
                f"f-BGM source repository or Figshare model/Pfam files missing in {assets}. Run 'funsuite setup' during installation."
            )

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

        funbgcex_pkg = importlib.util.find_spec("funbgcex") is not None
        funbgcex_bin = shutil.which("funbgcex") is not None
        assets = funbgcex_assets_dir()
        managed_source = (assets / "source" / "funbgcex" / "main.py").is_file()
        status["packages"]["funbgcex"] = funbgcex_pkg or funbgcex_bin or managed_source
        if not (funbgcex_pkg or funbgcex_bin or managed_source):
            status["ready"] = False
            status["errors"].append(
                "FunBGCeX package or source not found. Run 'funsuite setup' (clones the upstream "
                "source) or create workflow/envs/funbgcex.yaml, which installs the funbgcex package."
            )

        assets_ready = check_funbgcex_assets()
        status["assets"]["databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"FunBGCeX database assets missing. Run 'funsuite setup' or 'funsuite bootstrap-funbgcex' to clone to {assets}."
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

        # MEME/FIMO delimit the cluster boundaries: required, not optional.
        _check_binaries(status, "icsbgc")

    elif name == "toucan":
        toucan_modules = {
            "sklearn": "scikit-learn",
            "joblib": "joblib",
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        _check_packages(status, toucan_modules)

        assets = toucan_assets_dir()
        assets_ready = check_toucan_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"TOUCAN assets (models/vocab/Pfam HMM) missing in {assets} or package data. "
                "Run 'funsuite setup' or 'funsuite bootstrap-toucan'."
            )

    elif name in ("cassis", "smips"):
        cassis_modules = {
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        _check_packages(status, cassis_modules)

        assets = cassis_assets_dir()
        assets_ready = check_cassis_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"CASSIS/SMIPS assets (smips_domains.json / smips_pfam.hmm) missing in {assets} or package data. "
                "Run 'funsuite setup' or 'funsuite bootstrap-cassis'."
            )

        # MEME/FIMO motif discovery is the CASSIS algorithm: required, not optional.
        _check_binaries(status, name)

    elif name == "starfish":
        starfish_modules = {
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        _check_packages(status, starfish_modules)

        assets = starfish_assets_dir()
        assets_ready = check_starfish_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"Starfish assets (YRsuperfams.p1-512.hmm and accessory HMMs) missing in {assets} or package data. "
                "Run 'funsuite setup' or 'funsuite bootstrap-starfish'."
            )

        # The upstream starfish toolkit (starfish + cnef) is the tool: required.
        _check_binaries(status, "starfish")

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
        _check_packages(status, {"torch": "torch", "esm": "fair-esm"})
        checkpoint = find_maspr_esm_checkpoint()
        status["assets"]["reference_tsv"] = MASPR_REFERENCE_TSV.is_file()
        status["assets"]["esm2_weights"] = checkpoint is not None
        if not MASPR_REFERENCE_TSV.is_file():
            status["ready"] = False
            status["errors"].append(
                f"MASPR A-domain reference dataset missing at {MASPR_REFERENCE_TSV}"
            )
        if checkpoint is None:
            looked_in = ", ".join(str(p) for p in maspr_esm_checkpoint_candidates())
            status["ready"] = False
            status["errors"].append(
                f"ESM-2 checkpoint ({MASPR_ESM_MODEL}.pt with its -contact-regression.pt) "
                f"not found in: {looked_in}. Run 'funsuite setup' during installation."
            )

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
        # Step 2 (ensemble engine): MASPR + RAIChU + BGC-MAP.
        return _composite_health(name, required_tools_for_step(2))

    elif name == "classify":
        # Step 3 (bgc_mac method): BGC-MAC checkpoints and ESM-2 650M weights.
        return _composite_health(name, required_tools_for_step(3))

    elif name in ("bioactivity", "predict"):
        # Step 4 computes exact physicochemical properties from SMILES with PIKAChU.
        _check_packages(status, {"pikachu": "pikachu-chem"})

    elif name in ("consolidate", "consolidation"):
        _check_packages(status, {"Bio": "biopython", "pydantic": "pydantic"})

    elif name in ("bgc_mac_map", "bgc_mac", "bgc_map", "bgc_annotation"):
        from .bgc_mac_map import check_bgc_annotation_assets

        return check_bgc_annotation_assets()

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
        bootstrap_icsbgc(reporter=reporter)
        return True
    elif name == "toucan":
        bootstrap_toucan(reporter=reporter)
        return True
    elif name in ("cassis", "smips"):
        bootstrap_cassis(reporter=reporter)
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
    elif name == "raichu":
        bootstrap_raichu(reporter=reporter)
        return True
    elif name in ("structure", "classify"):
        for component in required_tools_for_step(2 if name == "structure" else 3):
            bootstrap_tool(component, reporter=reporter)
        return True
    elif name in ("bioactivity", "predict", "consolidate", "consolidation"):
        # Pure-Python pipeline steps: nothing to download; packages come from environment.yml.
        _report_no_assets(name, reporter=reporter)
        return True
    raise ValueError(
        f"Cannot bootstrap unknown tool '{tool_name}'. Known tools: {', '.join(sorted(KNOWN_TOOLS))}"
    )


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


def bootstrap_maspr(reporter: PipelineReporter | None = None) -> Path:
    """Download MASPR's ESM-2 checkpoint and its contact-regression head. Installation only.

    Uses the same download roots as fair-esm 2.0.0 (``esm.pretrained``) so the files land
    where ``MasprDeepLearningEngine`` and ``esm.pretrained.load_model_and_alphabet_local``
    look for them. Never called at runtime: ``check_tool_health("maspr")`` only verifies.
    """
    existing = find_maspr_esm_checkpoint()
    if existing is not None:
        msg = f"MASPR ESM-2 checkpoint already present: {existing}"
        if reporter:
            reporter.initialization(msg)
        else:
            print(f"  ➜ {msg}")
        return existing

    import torch  # fair-esm depends on torch; if absent, check_tool_health("maspr") reports it

    checkpoint = maspr_esm_checkpoint_candidates()[0]
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    downloads = (
        (f"{_ESM_MODELS_URL}/{MASPR_ESM_MODEL}.pt", checkpoint),
        (
            f"{_ESM_REGRESSION_URL}/{MASPR_ESM_MODEL}-contact-regression.pt",
            esm_contact_regression_path(checkpoint),
        ),
    )
    for url, destination in downloads:
        if destination.is_file():
            continue
        msg = f"Downloading {url} -> {destination}"
        if reporter:
            reporter.initialization(msg)
        else:
            print(f"  ➜ {msg}")
        torch.hub.download_url_to_file(url, str(destination), progress=reporter is None)
    return checkpoint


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
    """True when a tool's binaries and assets are present and only Python packages are absent."""
    missing_packages = [k for k, v in health.get("packages", {}).items() if not v]
    missing_other = [
        k
        for section in ("binaries", "assets")
        for k, v in health.get(section, {}).items()
        if not v
    ]
    return bool(missing_packages) and not missing_other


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
        "starfish",
        "bigscape",
        "mibig_blast",
        "maspr",
        "raichu",
        "bgc_mac_map",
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
                + " (their packages live in their own workflow/envs/ environment; "
                "verify there)."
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
