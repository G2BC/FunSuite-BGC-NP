"""geneML: the installation and the pre-flight of Step 0's first predictor (T548; the runner comes with T549).

geneML (Vader et al., "geneML: gene annotation across diverse fungal species using deep learning", bioRxiv 2026,
doi:10.64898/2026.05.18.725946; https://github.com/hexagonbio/geneML, tag ``v1.3.2``, GPL-3.0-only) predicts the protein-coding
genes of a fungal sequence with a residual convolutional network that scores every base for exon and CDS starts and ends, then
assembles the transcripts. It is on PyPI and on no conda channel. FunSuite runs it **only as its own process**
(``geneml <sequence> -o ... -p ...`` in the helper environment ``funsuite-geneml``) and never imports it: it is GPL-3.0 and the
package is AGPL-3.0-or-later (``NOTICE``).

The helper environment (``workflow/envs/geneml.yaml`` and ``geneml.post-deploy.sh``) holds everything, so this predictor has no
asset directory of its own: the trained model ``geneml/models/geneML_default.keras`` is a file of the wheel, byte-identical in
1.3.1 and 1.3.2 (sha256 ``a9d45118...``, checked against both wheels on 2026-10-29), and geneML takes a ``--model`` path only to
override it, which FunSuite never passes. :func:`geneml_asset_problems` finds the file in the installed package and checks its size
(a run's pre-flight) and its sha256 (``funsuite setup`` and ``--check-only``). The pre-flight verifies and downloads nothing.

The runner (T549) extends this module; the installation and the pre-flight below do not change with it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..consolidation.models import upstream_method
from ..tool_assets import asset_dir_variable
from ..tool_envs import (
    distribution_version,
    env_python,
    module_location,
    module_status,
    unmet_requirements,
    unset_variable_note,
)
from .assets import file_problem, say

# ---------------------------------------------------------------------------------------------
# Upstream pins (verified against PyPI, the GitHub API and the downloaded wheels on 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool and the pre-flight's name, the tool name rows carry and the name in the provenance label.
TOOL = "geneml"
GENEML_TOOL = "geneML"
GENEML_METHOD_TOOL = "geneml"
GENEML_VERSION = "1.3.2"
GENEML_REPO_URL = "https://github.com/hexagonbio/geneML"
GENEML_TAG = "v1.3.2"
#: The commit the tag points at (``GET /repos/hexagonbio/geneML/git/ref/tags/v1.3.2``); the release is the PyPI upload of 2026-10-27.
GENEML_COMMIT = "3026e27caa26b55139e765bada1a729a5ff83391"
GENEML_PAPER_DOI = "10.64898/2026.05.18.725946"
GENEML_LICENCE = "GPL-3.0-only"
GENEML_ENV_VAR = "FUNSUITE_GENEML_ENV"
#: geneML needs no asset directory (the model is a file of the wheel), so there is no ``FUNSUITE_GENEML_DIR``; the name is kept
#: here so that a test can state that nothing reads one.
GENEML_DIR_VAR = asset_dir_variable(TOOL)
GENEML_ENV_FILE = "workflow/envs/geneml.yaml"
GENEML_ENV_NAME = "funsuite-geneml"

#: The wheel ``geneml.post-deploy.sh`` installs: URL, size and sha256 (PyPI's, and the downloaded file's).
GENEML_WHEEL_URL = (
    "https://files.pythonhosted.org/packages/09/fc/847f45be10d5d7e7e190cc970ec9343ade27a63f302bb8b9af1850a4bd7f/"
    "geneml-1.3.2-py3-none-any.whl"
)
GENEML_WHEEL: tuple[int, str] = (2_684_228, "be7f44e37603202985844dde493e76a2ae6ca94223cb2c57e614c117f7978b21")
#: The trained model inside the package, relative to the ``geneml`` package directory: size and sha256. The same bytes are in the
#: 1.3.1 wheel (2,684,222 bytes, sha256 ``a5aab3fa...``), as the card asked to verify.
GENEML_MODEL_RELATIVE = "models/geneML_default.keras"
GENEML_MODEL: tuple[int, str] = (3_146_286, "a9d45118c7b06bbe9aea4798f59b4624dd1db142528d577a72054e9433a12fa1")

#: The packages the helper environment must provide (``{distribution: module}``) and the versions it pins
#: (``workflow/envs/geneml.yaml``; a test keeps the two equal). geneML's own requirements are all lower bounds.
GENEML_PACKAGES: dict[str, str] = {
    "geneml": "geneml",
    "tensorflow": "tensorflow",
    "keras": "keras",
    "numpy": "numpy",
    "numba": "numba",
    "biopython": "Bio",
    "enlighten": "enlighten",
    "helperlibs": "helperlibs",
    "psutil": "psutil",
}
GENEML_PINNED_VERSIONS: dict[str, str] = {
    "geneml": GENEML_VERSION,
    "tensorflow": "2.21.0",
    "keras": "3.15.1",
    "numpy": "2.5.4",
    "numba": "0.68.0",
    "biopython": "1.88",
    "enlighten": "1.14.1",
    "helperlibs": "0.2.2",
    "psutil": "7.2.2",
}

HELPER_ENV_HINT = (
    f"'funsuite setup --tools {TOOL}' creates {GENEML_ENV_FILE} (conda env '{GENEML_ENV_NAME}') and stores {GENEML_ENV_VAR} in "
    f"the funsuite environments; otherwise point {GENEML_ENV_VAR} at that environment's prefix or bin/ directory; nothing is "
    "installed at run time"
)


def geneml_method() -> str:
    """``upstream:geneml@1.3.2``: the provenance label of every value geneML gave."""
    return upstream_method(GENEML_METHOD_TOOL, GENEML_VERSION)


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def geneml_env_python() -> Path | None:
    """Interpreter of the helper environment (``FUNSUITE_GENEML_ENV``: prefix or ``bin/``), or ``None`` when unset.

    The path is returned even when it does not exist, so the pre-flight reports it as missing.
    """
    return env_python(GENEML_ENV_VAR)


def geneml_model_path(python: Path | None = None) -> Path | None:
    """The trained model in the package installed in the helper environment, or ``None`` when geneML is not importable there.

    Found with ``importlib.util.find_spec`` in the environment's interpreter: nothing is imported.
    """
    python = python or geneml_env_python()
    if python is None or not python.is_file():
        return None
    package = module_location(python, "geneml")
    return None if package is None else package / GENEML_MODEL_RELATIVE


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------


def geneml_asset_problems(python: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed model (empty: usable). ``deep`` also compares its sha256.

    A run's pre-flight sizes the model; ``funsuite setup`` and ``--check-only`` compare the sha256 too (card T548). Nothing is
    downloaded or repaired.
    """
    python = python or geneml_env_python()
    fix = f"Recreate the environment: {HELPER_ENV_HINT}."
    path = geneml_model_path(python)
    if path is None:
        return [f"geneML is not importable in the helper environment {python}, so its model cannot be checked. {fix}"]
    size, digest = GENEML_MODEL
    problem = file_problem(path, size, digest, deep=deep, what="The geneML model", fix=fix, delete_first=False)
    return [problem] if problem else []


def geneml_deep_problems() -> list[str]:
    """The sha256 check ``funsuite setup`` and ``--check-only`` add to the sizes a run checks."""
    return geneml_asset_problems(deep=True)


def check_geneml_health() -> dict[str, Any]:
    """Health record of the ``geneml`` tool id (the ``check_tool_health`` shape).

    ``binaries`` the helper environment's interpreter and its ``geneml`` command; ``packages`` what that interpreter can
    import, each at its pinned version (:data:`GENEML_PINNED_VERSIONS`); ``assets`` the model's size. Nothing is downloaded or
    installed and no model is loaded.
    """
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    python = geneml_env_python()
    status["binaries"]["geneml_env_python"] = python is not None and python.is_file()
    if python is None or not python.is_file():
        status["ready"] = False
        for dist in GENEML_PACKAGES:
            status["packages"][dist] = False
        status["assets"]["model"] = False
        where = f" ({python} does not exist)" if python is not None else ""
        status["errors"].append(
            f"geneML helper environment not configured{where}: {HELPER_ENV_HINT}.{unset_variable_note(GENEML_ENV_VAR)}"
        )
        return status

    status["binaries"]["geneml"] = (python.parent / "geneml").is_file()
    if not status["binaries"]["geneml"]:
        status["ready"] = False
        status["errors"].append(f"geneML command missing: {python.parent / 'geneml'} does not exist. {HELPER_ENV_HINT}.")
    status["packages"].update(module_status(python, {module: dist for dist, module in GENEML_PACKAGES.items()}))
    missing = [dist for dist, ok in status["packages"].items() if not ok]
    if missing:
        status["ready"] = False
        status["assets"]["model"] = False
        status["errors"].append(
            f"Python packages missing from the geneML helper environment {python}: {', '.join(missing)}. They are installed when "
            f"{GENEML_ENV_FILE} is created and geneml.post-deploy.sh has run; nothing is installed at run time."
        )
        return status
    for dist, wanted in GENEML_PINNED_VERSIONS.items():
        found = distribution_version(python, dist)
        status.setdefault("versions", {})[dist] = found
        if found != wanted:
            status["ready"] = False
            status["errors"].append(
                f"{dist} {found or '(not installed)'} in the geneML helper environment {python}, but {wanted} is pinned. "
                f"Recreate the environment from {GENEML_ENV_FILE}; nothing is installed at run time."
            )
    unmet = unmet_requirements(python, "geneml")
    if unmet:
        status["ready"] = False
        status["errors"].append(
            f"The requirements of geneml are not met in {python}: {'; '.join(unmet)}. Recreate the environment from {GENEML_ENV_FILE}."
        )
    problems = geneml_asset_problems(python, deep=False)
    status["assets"]["model"] = not problems
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup / funsuite bootstrap-geneml)
# ---------------------------------------------------------------------------------------------


def bootstrap_geneml(reporter: Any = None) -> None:
    """geneML's installation step: nothing to download.

    The package and its model come from the helper environment (:data:`GENEML_ENV_FILE` and ``geneml.post-deploy.sh``, which pin
    the wheel by size and sha256), created by ``funsuite setup`` before this step. This step checks the model it carries
    (size and sha256) and raises ``RuntimeError`` when it is not the pinned file, so a damaged environment fails at setup.
    """
    say(
        f"geneML {GENEML_VERSION} (tag {GENEML_TAG}, commit {GENEML_COMMIT[:10]}, {GENEML_LICENCE}) comes with its helper "
        f"environment; nothing to download",
        reporter,
    )
    problems = geneml_asset_problems(deep=True)
    if problems:
        raise RuntimeError("geneML bootstrap incomplete:\n  - " + "\n  - ".join(problems))
    say(f"geneML model ready: {GENEML_MODEL_RELATIVE} ({GENEML_MODEL[0]} bytes, sha256 {GENEML_MODEL[1][:12]}...)", reporter)
