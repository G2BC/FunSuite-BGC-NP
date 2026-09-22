"""CASSIS and SMIPS: promoter-based fungal SM cluster prediction — pre-flight and bootstrap shell.

Upstream tools: CASSIS (Cluster Assignment by Islands of Sites) and SMIPS (Secondary
Metabolites from InterProScan); Wolf et al., *Bioinformatics* 2016, 32(8):1138–1143,
DOI 10.1093/bioinformatics/btv713; https://sbi.hki-jena.de/cassis;
https://github.com/lu-p-us/cassis and https://github.com/lu-p-us/smips (GPL-3.0).

**Status: disabled.** Neither upstream program is wrapped yet:

* ``cassis.pl`` (MEME + FIMO promoter-motif islands around one anchor gene) —
  ``docs/remediation/tasks/T32`` (wrapper) and ``T33`` (output parser);
* ``smips.pl`` (anchor-gene classification of InterProScan domain annotations) —
  ``docs/remediation/tasks/T35`` (wrapper + parser), which depends on the InterProScan
  environment (``T34``).

The Python reimplementation that used to live in this module was deleted in T18: a PyHMMER
scan of 18 Pfam-A profiles standing in for InterProScan, a consensus k-mer "motif" standing
in for MEME, plain substring counting standing in for FIMO, a syntenic fallback window, a
pseudo-score ``1 - frequency``, a synthetic position-weight-matrix writer and the
GenBank/GFF3/TSV/JSON exporter. None of the anchors or clusters it emitted were produced by
SMIPS or CASSIS. ``run_cassis`` and ``run_smips`` therefore perform the pre-flight checks and
then raise ``RuntimeError``; nothing in this module can emit an anchor or a cluster call.

What remains is installation and pre-flight plumbing only:

* ``bootstrap_cassis`` (``funsuite setup`` / ``funsuite bootstrap-cassis``) clones the two
  upstream repositories into ``third_party/cassis`` and ``third_party/smips``. Downloads
  happen here and only here.
* ``verify_cassis_dependencies`` / ``prepare_cassis`` are the zero-download pre-flight
  (Biopython + the two upstream scripts); ``check_tool_health`` in ``setup_tools.py`` adds
  the ``meme`` / ``fimo`` binaries.
* ``classify_smips_anchor`` is a transliteration of the anchor-type decision chain of
  ``smips.pl`` (lines 544–712 of clone ``cfbd7fc``), kept in the upstream branch order as
  reference for the T35 parser tests. Nothing here calls it.
* ``data/cassis/smips_domains.json`` keeps only the InterPro → domain table of
  ``smips.pl`` (``%iprs``, lines 72–142); see the ``README.md`` next to it.

Mandatory Rule: all downloads and configurations occur during installation and NOT during
initialization or pipeline execution.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from .base import BaseTool, registry
from .reporting import PipelineReporter

logger = logging.getLogger(__name__)

# Upstream source repositories (cloned by ``bootstrap_cassis``)
CASSIS_REPO_URL = "https://github.com/lu-p-us/cassis.git"
SMIPS_REPO_URL = "https://github.com/lu-p-us/smips.git"

#: Raised by :func:`run_cassis` after the pre-flight succeeds.
CASSIS_NOT_WRAPPED_MESSAGE = (
    "CASSIS wrapper not yet implemented; see docs/remediation/tasks/T32. "
    "The upstream cassis.pl (MEME/FIMO promoter-motif islands per anchor gene) is not "
    "wired into FunSuite yet, and the former Python reimplementation was removed because "
    "it was not CASSIS. Remove 'cassis' from the requested tools."
)

#: Raised by :func:`run_smips` after the pre-flight succeeds.
SMIPS_NOT_WRAPPED_MESSAGE = (
    "SMIPS wrapper not yet implemented; see docs/remediation/tasks/T35. "
    "The upstream smips.pl (anchor genes from InterProScan domain annotations) is not "
    "wired into FunSuite yet, and the former PyHMMER/Pfam substitute was removed because "
    "it was not SMIPS. Remove 'smips' from the requested tools."
)

#: Domain labels ``smips.pl`` counts as PKS-type when it decides hybrids (``MT`` is
#: commented out upstream and therefore excluded here too).
SMIPS_PKS_DOMAINS: frozenset[str] = frozenset({"KS", "AT", "Cyc", "KR", "DH", "ER"})

#: Domain labels ``smips.pl`` counts as NRPS-type when it decides hybrids.
SMIPS_NRPS_DOMAINS: frozenset[str] = frozenset({"A", "C"})

__all__ = [
    "CASSIS_NOT_WRAPPED_MESSAGE",
    "CASSIS_REPO_URL",
    "SMIPS_NOT_WRAPPED_MESSAGE",
    "SMIPS_NRPS_DOMAINS",
    "SMIPS_PKS_DOMAINS",
    "SMIPS_REPO_URL",
    "CASSISTool",
    "SMIPSTool",
    "bootstrap_cassis",
    "cassis_assets_dir",
    "check_cassis_assets",
    "classify_smips_anchor",
    "get_packaged_cassis_dir",
    "prepare_cassis",
    "run_cassis",
    "run_smips",
    "third_party_dir",
    "upstream_cassis_script",
    "upstream_smips_script",
    "verify_cassis_dependencies",
]


# ==============================================================================
# Asset Paths & Verification (Strict Zero-Download Rules)
# ==============================================================================


def cassis_assets_dir() -> Path:
    """Directory where managed CASSIS/SMIPS assets are stored (``FUNSUITE_CASSIS_DIR``)."""
    override = os.environ.get("FUNSUITE_CASSIS_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".funsuite" / "cassis"


def get_packaged_cassis_dir() -> Path | None:
    """Directory of the bundled ``data/cassis`` reference files, if present."""
    pkg_dir = Path(__file__).parent / "data" / "cassis"
    if pkg_dir.is_dir():
        return pkg_dir
    return None


def third_party_dir() -> Path:
    """Repository-level ``third_party/`` directory holding the upstream clones."""
    return Path(__file__).resolve().parents[2] / "third_party"


def upstream_cassis_script() -> Path | None:
    """Path to the upstream ``cassis.pl`` (``third_party/cassis``), or ``None``."""
    script = third_party_dir() / "cassis" / "cassis.pl"
    return script if script.is_file() else None


def upstream_smips_script() -> Path | None:
    """Path to the upstream ``smips.pl`` (``third_party/smips``), or ``None``."""
    script = third_party_dir() / "smips" / "smips.pl"
    return script if script.is_file() else None


def check_cassis_assets() -> bool:
    """True when both upstream clones (``cassis.pl`` and ``smips.pl``) are present."""
    return upstream_cassis_script() is not None and upstream_smips_script() is not None


def verify_cassis_dependencies() -> list[str]:
    """Inspect the environment for the packages and upstream scripts the wrappers need.

    Returns the list of human-readable problems (empty when everything is present). The
    ``meme`` / ``fimo`` binaries are gated separately by ``check_tool_health`` in
    ``setup_tools.py``. Nothing is downloaded here.
    """
    missing: list[str] = []

    if importlib.util.find_spec("Bio") is None:
        missing.append(
            "Missing Python package 'biopython' (installed when the environment is created "
            "from environment.yml or workflow/envs/cassis.yaml; nothing is installed at run time)"
        )

    for label, script in (
        ("CASSIS", upstream_cassis_script()),
        ("SMIPS", upstream_smips_script()),
    ):
        if script is None:
            missing.append(
                f"Upstream {label} clone missing ({third_party_dir() / label.lower()}). "
                "Run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
            )

    return missing


def prepare_cassis(reporter: PipelineReporter | None = None) -> None:
    """Pre-flight verification enforcing the Zero-Download rule before analysis.

    All downloads and configurations must occur during installation and NOT during initialization.
    """
    missing = verify_cassis_dependencies()
    if missing:
        err_str = "\n  - ".join(missing)
        raise RuntimeError(
            f"CASSIS/SMIPS failed pre-flight verification:\n  - {err_str}\n\n"
            "Rule: All downloads and configurations must occur during installation and NOT during initialization.\n"
            "Please run 'funsuite setup' or 'funsuite bootstrap-cassis' during installation."
        )

    if reporter:
        reporter.initialization(
            "CASSIS/SMIPS pre-flight verified: "
            f"cassis.pl={upstream_cassis_script()}, smips.pl={upstream_smips_script()}. "
            "Both tools are disabled until their wrappers land (T32, T35)."
        )


def bootstrap_cassis(
    reporter: PipelineReporter | None = None,
    assets_dir: str | Path | None = None,
) -> Path:
    """Clone the upstream CASSIS and SMIPS repositories during installation.

    Guarantees that after completion the pre-flight runs completely offline. The managed
    assets directory is created for the future wrappers; nothing is copied into it.
    """
    target_dir = (
        Path(assets_dir).expanduser().resolve() if assets_dir else cassis_assets_dir()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.initialization(
            f"Bootstrapping CASSIS & SMIPS upstream sources (managed dir: {target_dir})"
        )

    tp_dir = third_party_dir()
    tp_dir.mkdir(exist_ok=True)

    for label, repo_url, clone_dir in (
        ("CASSIS", CASSIS_REPO_URL, tp_dir / "cassis"),
        ("SMIPS", SMIPS_REPO_URL, tp_dir / "smips"),
    ):
        if clone_dir.is_dir():
            continue
        if reporter:
            reporter.initialization(
                f"Cloning {label} upstream repository from {repo_url}..."
            )
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", repo_url, str(clone_dir)],
                check=True,
                capture_output=True,
                text=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning("Could not clone %s repository: %s", label, e)

    if reporter:
        reporter.initialization(
            f"CASSIS/SMIPS bootstrap complete: cassis.pl={upstream_cassis_script()}, "
            f"smips.pl={upstream_smips_script()}"
        )

    return target_dir


# ==============================================================================
# SMIPS anchor-type decision (reference transliteration of smips.pl:544-712)
# ==============================================================================


def classify_smips_anchor(domains: set[str]) -> str | None:
    """Return the SMIPS anchor type for a gene's domain labels, or ``None``.

    Transliteration of the decision chain of ``smips.pl`` lines 544–712 (clone
    ``cfbd7fc``) in the **upstream branch order**, with the upstream labels (including the
    ``*`` suffix of the SMURF-like classes). Domain labels are those of the upstream
    InterPro table (``KS``, ``AT``, ``PP``, ``A``, ``C``, ``Cyc``, ``KR``, ``DH``, ``ER``,
    ``MT``, ``TE``, ``Prenyltransferase``, ``xPKS``, ``xNRPS``).

    Two consequences of the upstream order are reproduced deliberately: a gene with a KS or
    C domain is settled by the KS / C branches (3, 4) before the DMATS branch (7) is reached,
    and any gene with two or more domains is settled by the SMURF-like branch (5) first, so
    ``DMATS`` is only assigned to a gene whose sole domain is ``Prenyltransferase`` and the
    ``DMATS-… hybrid`` labels of branch 7 are unreachable — exactly as in ``smips.pl``.
    This function is reference code for the T35 parser tests; the anchor types consumed by
    the pipeline will come from ``<input>.anchor_genes.csv`` written by ``smips.pl`` itself.
    """
    doms = set(domains)
    has_pks = bool(doms & SMIPS_PKS_DOMAINS)
    has_nrps = bool(doms & SMIPS_NRPS_DOMAINS)

    # (1) pure PKS, or NRPS-PKS hybrid                               smips.pl:547-562
    if {"KS", "AT", "PP"} <= doms:
        return "NRPS-PKS hybrid" if has_nrps else "PKS"

    # (2) pure NRPS, or NRPS-PKS hybrid                              smips.pl:564-585
    if {"A", "PP", "C"} <= doms:
        return "NRPS-PKS hybrid" if has_pks else "NRPS"

    # (3) KS present: KS-only, PKS-like or NRPS-PKS hybrid-like      smips.pl:587-608
    if "KS" in doms:
        if doms - {"KS"}:
            return "NRPS-PKS hybrid-like" if has_nrps else "PKS-like"
        return "KS-only"

    # (4) C present: C-only, NRPS-like or NRPS-PKS hybrid-like       smips.pl:610-637
    if "C" in doms:
        if doms - {"C"}:
            return "NRPS-PKS hybrid-like" if has_pks else "NRPS-like"
        return "C-only"

    # (5) SMURF-like classes: at least two domains                   smips.pl:639-659
    if len(doms) >= 2:
        if has_pks and has_nrps:
            return "NRPS-PKS hybrid-like*"
        if len(doms & (SMIPS_PKS_DOMAINS | {"PP"})) >= 2:
            return "PKS-like*"
        if len(doms & (SMIPS_NRPS_DOMAINS | {"PP"})) >= 2:
            return "NRPS-like*"
        return None

    # (6) trans-AT: exactly one domain, and it is AT                 smips.pl:662-666
    if doms == {"AT"}:
        return "trans-AT"

    # (7) pure DMATS and its hybrids (hybrids unreachable, see above) smips.pl:668-711
    if "Prenyltransferase" in doms:
        if has_pks and has_nrps:
            return "DMATS-NRPS-PKS hybrid"
        if has_pks:
            return "DMATS-PKS hybrid"
        if has_nrps:
            return "DMATS-NRPS hybrid"
        return "DMATS"

    return None


# ==============================================================================
# Pipeline Runners (disabled until the upstream Perl tools are wrapped)
# ==============================================================================


def run_smips(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run the pre-flight, then fail: the upstream ``smips.pl`` is not wrapped yet (T35).

    No output directory is created and no file is written. The legacy keyword arguments of
    the deleted substitute scan (``evalue`` / ``evalue_threshold`` / ``cassis_evalue``) are
    accepted and ignored so that ``funsuite smips``, ``funsuite mine`` and the Snakemake
    adapter keep parsing until T35 replaces them with the real InterProScan/SMIPS options.
    """
    prepare_cassis(reporter=None)
    raise RuntimeError(
        f"{SMIPS_NOT_WRAPPED_MESSAGE} Input {Path(input_path)} was not processed; "
        f"no output was written under {Path(output_dir)}."
    )


def run_cassis(
    input_path: str | Path,
    output_dir: str | Path = "results",
    reporter: PipelineReporter | None = None,
    log_file: Path | None = None,
    tool_idx: int = 1,
    total_tools: int = 1,
    **kwargs: Any,
) -> Path:
    """Run the pre-flight, then fail: the upstream ``cassis.pl`` is not wrapped yet (T32).

    No output directory is created and no file is written. The legacy keyword arguments of
    the deleted engine (``gap_length``, ``max_frequency``, ``evalue_threshold`` and their
    ``cassis_*`` spellings) are accepted and ignored so that ``funsuite cassis``,
    ``funsuite mine`` and the Snakemake adapter keep parsing until T32 maps them onto the
    real ``cassis.pl --gap-length`` / ``--frequency`` options.
    """
    prepare_cassis(reporter=None)
    raise RuntimeError(
        f"{CASSIS_NOT_WRAPPED_MESSAGE} Input {Path(input_path)} was not processed; "
        f"no output was written under {Path(output_dir)}."
    )


# ==============================================================================
# BaseTool Registrations
# ==============================================================================


class CASSISTool(BaseTool):
    """Promoter-motif BGC border prediction with the upstream ``cassis.pl``.

    Disabled: ``run`` raises after the pre-flight because the real CLI is not yet wrapped
    (``docs/remediation/tasks/T32``). ``is_complete`` is always ``False`` so that output
    directories left behind by the deleted reimplementation are never reused.
    """

    name = "cassis"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Promoter-motif & island-gap BGC border prediction with the upstream cassis.pl "
        "— disabled: the real CLI is not yet wrapped (docs/remediation/tasks/T32)"
    )

    def check_dependencies(self) -> bool:
        missing = verify_cassis_dependencies()
        if missing:
            raise RuntimeError(
                "CASSIS dependencies or upstream sources are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_cassis(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_cassis(reporter=reporter)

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
        return run_cassis(
            input_path=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        # Never reuse: any existing results/<sample>/cassis/ directory was written by the
        # deleted heuristic engine, not by cassis.pl.
        return False


class SMIPSTool(BaseTool):
    """Secondary metabolite anchor-gene prediction with the upstream ``smips.pl``.

    Disabled: ``run`` raises after the pre-flight because the real CLI is not yet wrapped
    (``docs/remediation/tasks/T35``). ``is_complete`` is always ``False`` so that output
    directories left behind by the deleted PyHMMER/Pfam substitute are never reused.
    """

    name = "smips"
    step = 1
    step_name = "BGC Identification"
    description = (
        "Secondary metabolite anchor-gene prediction from InterProScan domains with the "
        "upstream smips.pl — disabled: the real CLI is not yet wrapped "
        "(docs/remediation/tasks/T35)"
    )

    def check_dependencies(self) -> bool:
        missing = verify_cassis_dependencies()
        if missing:
            raise RuntimeError(
                "SMIPS dependencies or upstream sources are missing:\n  - "
                + "\n  - ".join(missing)
            )
        return True

    def bootstrap(self, reporter: PipelineReporter | None = None) -> Any:
        return bootstrap_cassis(reporter=reporter)

    def prepare(self, reporter: PipelineReporter | None = None) -> None:
        prepare_cassis(reporter=reporter)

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
        return run_smips(
            input_path=input_path,
            output_dir=output_dir,
            reporter=reporter,
            log_file=log_file,
            tool_idx=tool_idx,
            total_tools=total_tools,
            **kwargs,
        )

    def is_complete(self, result_dir: str | Path) -> bool:
        # Never reuse: any existing results/<sample>/smips/ directory was written by the
        # deleted PyHMMER/Pfam substitute, not by smips.pl.
        return False


# Register tools automatically with ToolRegistry
registry.register(CASSISTool())
registry.register(SMIPSTool())
