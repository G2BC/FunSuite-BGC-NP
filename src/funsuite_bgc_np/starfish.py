"""Starfish: giant fungal mobile element (Starship) mining — pre-flight and bootstrap shell.

Upstream tool: ``starfish`` (Gluck-Thaler & Vogan, *Nucleic Acids Research* 2024,
52(10):5496–5513, DOI 10.1093/nar/gkae327; https://github.com/egluckthaler/starfish;
AGPL-3.0).

**Status: disabled.** The upstream ``starfish`` CLI is not yet wrapped; see
``docs/remediation/tasks/T30``. The planned scope is **one genome**: only the per-genome
Gene Finder commands (``annotate → consolidate → sketch``) plus the upstream tutorial's
captain-family ``hmmsearch``, which find candidate captains and classify them by family.
Element boundaries are out of scope. ``insert``, ``flank`` and ``summarize`` delimit a
Starship against the same site left empty in *another* genome, and ``insert`` never uses
the captain's own genome for that (upstream ``main/insert:1455-1458``). FunSuite has no
comparison genomes, so those commands will never run and boundaries will stay ``null``.
The Python reimplementation that used to live in this module (pyhmmer captain/accessory
screening, k-mer direct-repeat search, product-keyword cargo classification and
GenBank/GFF3/TSV export) was deleted: it was not starfish, and the Starship calls it
emitted were never produced by the upstream tool. ``run_starfish`` therefore performs the
pre-flight checks and then raises ``RuntimeError``. Nothing in this module can emit a
Starship call.

What remains is installation and pre-flight plumbing only:

* ``bootstrap_starfish`` (``funsuite setup`` / ``funsuite bootstrap-starfish``) copies the
  bundled profile HMMs into the managed assets directory, clones the upstream repository
  into ``third_party/starfish`` and attempts to build ``cnef``. Downloads happen here and
  only here.
* ``verify_starfish_dependencies`` / ``prepare_starfish`` are the zero-download pre-flight.
* The profile HMMs bundled in ``funsuite_bgc_np/data/starfish/`` are byte-identical copies
  of the upstream ``db/`` directory (see the ``README.md`` next to them). They are
  authentic starfish assets and will be consumed by the real wrapper.

Mandatory Rule: all downloads and configurations occur during installation and NOT during
initialization or pipeline execution.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .base import BaseTool, registry
from .reporting import PipelineReporter

logger = logging.getLogger(__name__)

UPSTREAM_STARFISH_REPO = "https://github.com/egluckthaler/starfish.git"

#: Profile HMMs shipped by the upstream ``db/`` directory that the pre-flight requires.
REQUIRED_STARFISH_HMMS: tuple[str, ...] = (
    "YRsuperfams.p1-512.hmm",
    "duf3723.hmm",
    "fre.hmm",
    "nlr.hmm",
    "plp.hmm",
    "myb.hmm",
)

#: Raised by :func:`run_starfish` after the pre-flight succeeds.
STARFISH_NOT_WRAPPED_MESSAGE = (
    "starfish wrapper not yet implemented; see docs/remediation/tasks/T30. "
    "The upstream starfish CLI is not wired into FunSuite yet (planned: the single-genome "
    "Gene Finder chain annotate → consolidate → sketch, no element boundaries), and the "
    "former Python reimplementation was removed because it was not starfish. Remove "
    "'starfish' from the requested tools."
)

__all__ = [
    "REQUIRED_STARFISH_HMMS",
    "STARFISH_NOT_WRAPPED_MESSAGE",
    "StarfishTool",
    "bootstrap_starfish",
    "check_starfish_assets",
    "get_packaged_starfish_dir",
    "get_starfish_db_dir",
    "prepare_starfish",
    "run_starfish",
    "starfish_assets_dir",
    "verify_starfish_dependencies",
]


# ==============================================================================
# Asset Management & Pre-Flight Verification (Mandatory Zero-Download Rule)
# ==============================================================================


def starfish_assets_dir() -> Path:
    """Directory where managed Starfish assets (HMMs, indices) are stored."""
    override = os.environ.get("FUNSUITE_STARFISH_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "starfish"


def get_packaged_starfish_dir() -> Path | None:
    """Return the packaged Starfish data directory inside funsuite_bgc_np, if present."""
    pkg_dir = Path(__file__).parent / "data" / "starfish"
    if (pkg_dir / "YRsuperfams.p1-512.hmm").is_file():
        return pkg_dir.resolve()
    return None


def get_starfish_db_dir() -> Path:
    """Return the directory containing Starfish HMM databases.

    Checks:
    1. FUNSUITE_STARFISH_DIR environment variable
    2. Bundled package data in funsuite_bgc_np/data/starfish
    3. Managed assets directory in ~/.funsuite/starfish/db
    """
    pkg_dir = get_packaged_starfish_dir()
    if pkg_dir and (pkg_dir / "YRsuperfams.p1-512.hmm").is_file():
        return pkg_dir

    managed = starfish_assets_dir() / "db"
    if (managed / "YRsuperfams.p1-512.hmm").is_file():
        return managed

    root_managed = starfish_assets_dir()
    if (root_managed / "YRsuperfams.p1-512.hmm").is_file():
        return root_managed

    return pkg_dir or managed


def check_starfish_assets() -> bool:
    """Check whether required Starfish HMM profiles and references are present on disk."""
    db_dir = get_starfish_db_dir()
    if not db_dir.is_dir():
        return False

    for fname in REQUIRED_STARFISH_HMMS:
        fpath = db_dir / fname
        if not (fpath.is_file() and fpath.stat().st_size > 0):
            return False

    return True


def verify_starfish_dependencies() -> None:
    """Pre-flight check: ensure required Python modules and asset files are ready.

    Mandatory Rule:
    All downloads and configurations must occur during installation and NOT during initialization.
    If any dependency or asset is missing, halts immediately with instructions to run 'funsuite setup'.
    """
    required_modules = {
        "pyhmmer": "pyhmmer",
        "Bio": "biopython",
        "pandas": "pandas",
        "numpy": "numpy",
    }
    missing_pkgs: list[str] = []
    for mod, pkg in required_modules.items():
        if importlib.util.find_spec(mod) is None:
            missing_pkgs.append(pkg)

    if missing_pkgs:
        raise RuntimeError(
            f"Starfish requires the following missing Python packages: {', '.join(missing_pkgs)}\n"
            "They are installed when the environment is created from environment.yml or "
            "workflow/envs/starfish.yaml; nothing is installed at run time."
        )

    if not check_starfish_assets():
        db_dir = get_starfish_db_dir()
        raise RuntimeError(
            f"Starfish HMM database assets ({', '.join(REQUIRED_STARFISH_HMMS)}) "
            f"were not found in {db_dir}.\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-starfish' during installation."
        )


def bootstrap_starfish(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
) -> Path:
    """Download, clone, and configure Starfish assets during installation.

    Guarantees that after completion, the pipeline runs completely offline.
    """
    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else starfish_assets_dir()
    )
    db_target = target_dir / "db"
    db_target.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(f"Bootstrapping Starfish assets into {target_dir}")

    # 1. Copy bundled HMM databases if present
    pkg_dir = get_packaged_starfish_dir()
    if pkg_dir and pkg_dir.is_dir():
        for item in pkg_dir.iterdir():
            if item.is_file():
                dst = db_target / item.name
                if not dst.is_file():
                    shutil.copy2(item, dst)
        if reporter:
            reporter.initialization(
                f"Copied bundled Starfish HMM databases to {db_target}"
            )

    # 2. Clone upstream Starfish repository into third_party/ if missing
    project_root = Path(__file__).parent.parent.parent
    tp_dir = project_root / "third_party"
    tp_dir.mkdir(exist_ok=True)

    starfish_tp = tp_dir / "starfish"
    if not starfish_tp.is_dir():
        if reporter:
            reporter.initialization(
                f"Cloning Starfish upstream repository from {UPSTREAM_STARFISH_REPO}..."
            )
        try:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    UPSTREAM_STARFISH_REPO,
                    str(starfish_tp),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            if reporter:
                reporter.initialization(
                    f"Successfully cloned Starfish into {starfish_tp}"
                )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning("Could not clone Starfish repository: %s", e)

    # 3. If upstream repo has db files and db_target is missing any, copy them
    if starfish_tp.is_dir() and (starfish_tp / "db").is_dir():
        for item in (starfish_tp / "db").iterdir():
            if item.is_file():
                dst = db_target / item.name
                if not dst.is_file():
                    shutil.copy2(item, dst)

    # 4. Attempt compiling CNEFinder (cnef) if make is available and cnef not yet built
    cnef_bin = starfish_tp / "bin" / "cnef"
    cnef_src = starfish_tp / "CNEFinder"
    if (
        starfish_tp.is_dir()
        and cnef_src.is_dir()
        and not cnef_bin.is_file()
        and shutil.which("make")
    ):
        try:
            if reporter:
                reporter.initialization("Attempting to compile CNEFinder (cnef)...")
            pre_sh = cnef_src / "pre-install.sh"
            if pre_sh.is_file():
                subprocess.run(
                    ["bash", str(pre_sh)],
                    cwd=str(cnef_src),
                    check=True,
                    capture_output=True,
                )
            subprocess.run(["make"], cwd=str(cnef_src), check=True, capture_output=True)
            (starfish_tp / "bin").mkdir(exist_ok=True)
            if (cnef_src / "cnef").is_file():
                shutil.move(str(cnef_src / "cnef"), str(cnef_bin))
                if reporter:
                    reporter.initialization("Successfully compiled CNEFinder (cnef)")
        except (subprocess.CalledProcessError, OSError, shutil.Error) as exc:
            logger.debug("CNEFinder compilation skipped or failed: %s", exc)

    return target_dir


def prepare_starfish(reporter: PipelineReporter | None = None) -> None:
    """Verify that Starfish is configured and ready for offline execution."""
    verify_starfish_dependencies()
    if reporter:
        reporter.initialization(
            "Starfish pre-flight verification: verified ready (offline mode)."
        )


# ==============================================================================
# Pipeline Execution Entry Point (disabled until the upstream CLI is wrapped)
# ==============================================================================


def run_starfish(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run the pre-flight, then fail: the upstream starfish CLI is not wrapped yet (T30).

    No output directory is created and no file is written. The legacy keyword arguments
    of the deleted reimplementation (``evalue``, ``cargo_window`` / ``window_size``,
    ``min_dr``, ``max_dr``) are accepted and ignored so that ``funsuite starfish``,
    ``funsuite mine`` and the Snakemake adapter keep parsing until T30 replaces them with
    the real starfish options.
    """
    verify_starfish_dependencies()
    raise RuntimeError(
        f"{STARFISH_NOT_WRAPPED_MESSAGE} Input {Path(input_path)} was not processed; "
        f"no output was written under {Path(output_dir)}."
    )


# ==============================================================================
# BaseTool Registry Integration
# ==============================================================================


class StarfishTool(BaseTool):
    """Giant fungal mobile element (Starship) mining with the upstream starfish toolkit.

    Disabled: ``run`` raises after the pre-flight because the real CLI is not yet wrapped
    (``docs/remediation/tasks/T30``). ``is_complete`` is always ``False`` so that output
    directories left behind by the deleted reimplementation are never reused.
    """

    name = "starfish"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Giant fungal mobile element (Starship) mining with the upstream starfish toolkit "
        "— disabled: the real CLI is not yet wrapped (docs/remediation/tasks/T30)"
    )

    def check_dependencies(self) -> bool:
        verify_starfish_dependencies()
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> None:
        bootstrap_starfish(reporter=reporter)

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
        return run_starfish(
            input_path=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        # Never reuse: any existing results/<sample>/starfish/ directory was written by the
        # deleted heuristic engine, not by starfish.
        return False


registry.register(StarfishTool())
