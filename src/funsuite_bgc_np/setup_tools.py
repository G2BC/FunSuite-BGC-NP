"""Comprehensive dependency verification and automated setup for FunSuite-BGC-NP.

Rule:
All downloads and configurations must occur during installation and NOT during initialization.
At initialization/runtime, tools are only verified; no network downloads occur.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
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
    ensure_nrpys_ready,
    setup_antismash,
)
from .reporting import PipelineReporter
from .starfish import bootstrap_starfish, check_starfish_assets, starfish_assets_dir
from .toucan import bootstrap_toucan, check_toucan_assets, toucan_assets_dir


def install_missing_packages(
    packages: list[str], reporter: PipelineReporter | None = None
) -> None:
    """Install missing Python packages via pip into the current environment during setup."""
    if not packages:
        return
    msg = f"Installing missing Python packages via pip: {' '.join(packages)}"
    if reporter:
        reporter.initialization(msg)
    else:
        print(f"  ➜ {msg}")
    general_pkgs = [p for p in packages if p.lower() not in {"funbgcex", "raichu"}]
    if general_pkgs:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", *general_pkgs], check=True
        )
    if any(p.lower() == "funbgcex" for p in packages):
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-deps", "funbgcex"],
            check=True,
        )
    if any(p.lower() == "raichu" for p in packages):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "pikachu-chem>=1.1.6",
                "timeout-decorator>=0.5.0",
            ],
            check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-deps", "raichu"],
            check=True,
        )


def check_tool_health(tool_name: str) -> dict[str, Any]:
    """Inspect dependencies, binaries, and asset files for a given tool."""
    name = tool_name.lower().strip()
    status: dict[str, Any] = {
        "name": name,
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }

    if name == "antismash":
        ensure_nrpys_ready()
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
        for mod, pkg in cf_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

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
        for mod, pkg in fbgm_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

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

        for mod, pkg in FUNBGCEX_RUNTIME_MODULES.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

        funbgcex_pkg = importlib.util.find_spec("funbgcex") is not None
        funbgcex_bin = shutil.which("funbgcex") is not None
        assets = funbgcex_assets_dir()
        managed_source = (assets / "source" / "funbgcex" / "main.py").is_file()
        status["packages"]["funbgcex"] = funbgcex_pkg or funbgcex_bin or managed_source
        if not (funbgcex_pkg or funbgcex_bin or managed_source):
            status["ready"] = False
            status["errors"].append(
                "FunBGCeX package or source not found. Run 'funsuite setup' or 'pip install funbgcex'"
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
        for mod, pkg in ics_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

        assets = icsbgc_assets_dir()
        assets_ready = check_icsbgc_assets()
        status["assets"]["databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"ICS BGC assets (PF05141.hmm / pfam_biosynthetic.txt) missing in {assets}. Run 'funsuite setup' or 'funsuite bootstrap-icsbgc'."
            )

        # Optional binaries
        for binary in ["meme", "fimo", "hmmer"]:
            found = shutil.which(binary) is not None
            status["binaries"][binary] = found

    elif name == "toucan":
        toucan_modules = {
            "sklearn": "scikit-learn",
            "joblib": "joblib",
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        for mod, pkg in toucan_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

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
        for mod, pkg in cassis_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

        assets = cassis_assets_dir()
        assets_ready = check_cassis_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"CASSIS/SMIPS assets (smips_domains.json / smips_pfam.hmm) missing in {assets} or package data. "
                "Run 'funsuite setup' or 'funsuite bootstrap-cassis'."
            )

        # Optional external motif binaries (MEME suite)
        for binary in ["meme", "fimo"]:
            status["binaries"][binary] = shutil.which(binary) is not None

    elif name == "starfish":
        starfish_modules = {
            "pyhmmer": "pyhmmer",
            "Bio": "biopython",
            "pandas": "pandas",
            "numpy": "numpy",
        }
        for mod, pkg in starfish_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run: pip install {pkg})"
                )

        assets = starfish_assets_dir()
        assets_ready = check_starfish_assets()
        status["assets"]["models_and_databases"] = assets_ready
        if not assets_ready:
            status["ready"] = False
            status["errors"].append(
                f"Starfish assets (YRsuperfams.p1-512.hmm and accessory HMMs) missing in {assets} or package data. "
                "Run 'funsuite setup' or 'funsuite bootstrap-starfish'."
            )

        # Optional binaries
        for binary in ["starfish", "cnef", "metaeuk", "blastn", "bedtools"]:
            status["binaries"][binary] = shutil.which(binary) is not None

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
        has_diamond = shutil.which("diamond") is not None
        has_blastp = shutil.which("blastp") is not None
        status["binaries"]["diamond"] = has_diamond
        status["binaries"]["blastp"] = has_blastp
        if not has_diamond and not has_blastp:
            status["ready"] = False
            status["errors"].append("Neither 'diamond' nor 'blastp' binary was found on PATH.")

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
        ref_tsv = Path(__file__).parent / "data" / "maspr" / "adomain_reference_data.tsv"
        esm2_pt = Path.home() / ".cache" / "torch" / "hub" / "checkpoints" / "esm2_t30_150M_UR50D.pt"
        status["assets"]["reference_tsv"] = ref_tsv.is_file()
        status["assets"]["esm2_weights"] = esm2_pt.is_file()
        if not ref_tsv.is_file():
            status["ready"] = False
            status["errors"].append(f"MASPR A-domain reference dataset missing at {ref_tsv}")
        if not esm2_pt.is_file():
            status["ready"] = False
            status["errors"].append(f"ESM-2 model weights missing at {esm2_pt}. Run 'funsuite setup' during installation.")

    elif name in ("raichu", "structure"):
        raichu_modules = {
            "raichu": "raichu",
            "pikachu": "pikachu-chem",
            "timeout_decorator": "timeout-decorator",
        }
        for mod, pkg in raichu_modules.items():
            present = importlib.util.find_spec(mod) is not None
            status["packages"][pkg] = present
            if not present:
                status["ready"] = False
                status["errors"].append(
                    f"Missing Python package: {pkg} (run 'funsuite setup' or pip install {pkg})"
                )

    elif name in ("bgc_mac_map", "bgc_mac", "bgc_map", "bgc_annotation"):
        from .bgc_mac_map import check_bgc_annotation_assets

        return check_bgc_annotation_assets()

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
    return True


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


def setup_all_tools(
    reporter: PipelineReporter | None = None,
    auto_install_deps: bool = True,
    check_only: bool = False,
) -> None:
    """Download and configure all dependencies, models, and databases during installation.

    This function represents the INSTALLATION step. It guarantees that after completion,
    the pipeline will run completely offline without requiring downloads at initialization.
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

    # 1. Check and optionally install missing Python packages
    if auto_install_deps and not check_only:
        missing_pkgs: list[str] = []
        for tool in tools:
            health = check_tool_health(tool)
            for pkg, present in health["packages"].items():
                if not present and pkg not in missing_pkgs:
                    missing_pkgs.append(pkg)
        if missing_pkgs:
            print(f"\nMissing Python packages detected: {', '.join(missing_pkgs)}")
            install_missing_packages(missing_pkgs, reporter=reporter)

    # 2. Configure tool assets (databases, models, code)
    for tool in tools:
        print(f"\n[Tool: {tool}]")
        if check_only:
            health = check_tool_health(tool)
            if health["ready"]:
                print(f"  ✓ {tool}: ready")
            else:
                print(f"  ✗ {tool}: NOT ready")
                for err in health["errors"]:
                    print(f"    - {err}")
            continue

        try:
            print(f"  Configuring assets for {tool}...")
            bootstrap_tool(tool, reporter=reporter)
            health = check_tool_health(tool)
            if health["ready"]:
                print(f"  ✓ {tool}: fully configured and verified")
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

    # Filter to known tools
    known = {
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
        "bgc_mac_map",
        "bgc_mac",
        "bgc_map",
        "bgc_annotation",
    }
    for tool in sorted(tool_set):
        if tool.lower() in known:
            ensure_tool_ready(
                tool.lower(), reporter=reporter, auto_download=auto_download
            )
