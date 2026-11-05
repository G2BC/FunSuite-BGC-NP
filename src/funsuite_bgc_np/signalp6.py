"""SignalP 6.0 (fast) from the user's own licensed copy (board decision 40, T293).

SignalP 6.0 (Teufel et al., *Nat. Biotechnol.* 2022, doi:10.1038/s41587-021-01156-3; DTU Health Tech,
https://services.healthtech.dtu.dk/services/SignalP-6.0/) predicts signal peptides. Its academic licence
forbids redistribution, so FunSuite only installs the copy the user downloaded
(:mod:`funsuite_bgc_np.licensed_tools`): ``funsuite setup --tools signalp6 --licensed-package
signalp6=<dir>`` copies the extracted directory, the one that holds ``signalp-6-package/signalp/`` (the
code) and ``signalp-6-package/models/distilled_model_signalp6.pt`` (the fast, distilled model), into
``third_party/signalp6`` (``FUNSUITE_SIGNALP6_DIR``) with a manifest.

**Who runs it.** Not FunSuite and no environment of its own: InterProScan 6.0.3.0 runs it as its
``signalp_euk`` member, in its own container ``interpro/signalp:6.0i``, which copies
``<dir>/signalp-6-package/signalp`` and runs ``python -m signalp.predict ... --mode fast --model_dir
<dir>/signalp-6-package/models`` (``modules/signalp/main.nf`` at tag 6.0.3.0). InterProScan is told where
the copy is by a Nextflow file, ``params { appsConfig { signalp_euk { dir = "<dir>"; mode = "fast" } } }``
(``docs/licensed_applications.md`` at 6.0.3.0), which ``funsuite setup --tools interproscan`` writes from
:func:`interproscan_app_config` into the install's ``licensed.conf`` (:mod:`funsuite_bgc_np.interproscan`, T255).
The installed directory keeps the layout that file expects. Note: InterProScan labels its SignalP matches
with the library release ``6.0i`` whatever version the copy states (``PARSE_SIGNALP`` at 6.0.3.0); the
version of the copy is the one the manifest records.

**The mode (T482).** InterProScan runs the model its ``licensed.conf`` names: ``fast`` (the distilled model) or, when
the copy holds the full model (``ensemble_model_signalp6.pt``), ``slow-sequential`` (the full model run sequentially: the
RAM of ``fast``, about six times slower; SignalP 6's README). The mode is the constant
``TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"]`` (:func:`signalp6_mode`), written into ``licensed.conf`` by
``funsuite setup``, compared with it by the InterProScan pre-flight, recorded in every run and named by the
``interproscan_ingest`` cache key (its ``licensed`` entry), so a run never mixes two modes. ``slow`` (the full model in
parallel, more than 14 GB of RAM) is not offered.

SignalP 6 is the user's choice at ``funsuite setup`` (T668, decisions 77 and 78): a tool the user did not choose is
"not chosen at setup" and nothing that runs by default needs it; one the user chose is required, and its copy missing or
broken fails the pre-flight naming ``funsuite setup``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import licensed_tools
from .defaults import TOOL_DEFAULTS
from .licensed_tools import SIGNALP6, package_health

#: The InterProScan 6 application that runs SignalP 6 in its eukaryotic mode.
SIGNALP6_IPS_APPLICATION = "signalp_euk"
#: The modes ``TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"]`` may name (``--mode`` of ``signalp.predict`` also takes ``slow``,
#: the full model in parallel with more than 14 GB of RAM: not offered).
SIGNALP6_MODES: tuple[str, ...] = ("fast", "slow-sequential")
#: The organism group of ``signalp_euk`` (SignalP's ``--organism eukarya``: Sec/SPI only).
SIGNALP6_ORGANISM = "eukarya"
#: The container InterProScan 6.0.3.0 runs it in (``modules/signalp/main.nf``).
SIGNALP6_IPS_CONTAINER = "interpro/signalp:6.0i"
#: The model file of the fast mode, relative to the installed directory.
SIGNALP6_MODEL_FILE = "signalp-6-package/models/distilled_model_signalp6.pt"
#: The model file of the full model (``slow_model_path`` of ``signalp/predict.py``), which ``slow-sequential`` needs.
SIGNALP6_SLOW_MODEL_FILE = "signalp-6-package/models/ensemble_model_signalp6.pt"


def signalp6_mode() -> str:
    """The model mode a run uses (``TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"]``, T482): ``fast`` or ``slow-sequential``.
    Anything else is a ``ValueError`` naming the modes, never a silent ``fast``."""
    mode = TOOL_DEFAULTS["bgc_annotate"]["signalp6_mode"]
    if mode not in SIGNALP6_MODES:
        raise ValueError(
            f"bgc_annotate.signalp6_mode is {mode!r}; FunSuite runs SignalP 6 in {' or '.join(map(repr, SIGNALP6_MODES))} "
            "('slow', the full model in parallel, needs more than 14 GB of RAM and is not offered)"
        )
    return str(mode)


def mode_problem(mode: str | None = None) -> str | None:
    """Why the installed copy cannot run ``mode`` (default: :func:`signalp6_mode`), or ``None``: ``slow-sequential`` needs the
    full model file in the copy, which a copy installed for ``fast`` (the distilled model alone) does not hold. The caller
    is the InterProScan pre-flight, so a missing model is a loud refusal and never a quiet return to ``fast``."""
    chosen = mode or signalp6_mode()
    if chosen == "fast":
        return None
    model = signalp6_dir() / SIGNALP6_SLOW_MODEL_FILE
    if model.is_file():
        return None
    return (
        f"SignalP 6 is set to the {chosen!r} mode (bgc_annotate.signalp6_mode) but the installed copy in {signalp6_dir()} holds no "
        f"{SIGNALP6_SLOW_MODEL_FILE} (the full model; a 'fast' package carries only the distilled one). Install a copy that has "
        "it (funsuite setup --tools signalp6 --licensed-package signalp6=<dir>) or set the mode back to 'fast'."
    )


def signalp6_dir() -> Path:
    """The installed copy: the directory InterProScan's ``appsConfig.signalp_euk.dir`` must name
    (``FUNSUITE_SIGNALP6_DIR`` or ``third_party/signalp6``). It may not exist: check
    :func:`check_signalp6_health` first."""
    return licensed_tools.package_root(SIGNALP6.tool)


def interproscan_app_config() -> dict[str, dict[str, str]]:
    """``{"signalp_euk": {"dir": <installed copy>, "mode": <signalp6_mode()>}}``: the ``params.appsConfig`` entry of
    InterProScan's ``licensed.conf`` for this copy (``interproscan.bootstrap_interproscan`` writes the file,
    T255; nothing is written here)."""
    return {SIGNALP6_IPS_APPLICATION: {"dir": str(signalp6_dir()), "mode": signalp6_mode()}}


def check_signalp6_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of ``signalp6`` (the ``check_tool_health`` shape).

    The installed copy: its manifest, the files InterProScan reads (the ``signalp`` package and the fast
    model) and the size of every file the manifest lists; ``deep`` (``funsuite setup``, ``--check-only``)
    also compares every sha256. A tool the user did not choose at setup (T668): ``optional`` and "not chosen at setup"; one the user
    chose that is not installed is a failure. Nothing runs and nothing is downloaded; the container that runs it
    is InterProScan's and is verified with InterProScan.
    """
    status = package_health(SIGNALP6.tool, deep=deep)
    if status["installed"] and not status["optional"]:
        status["assets"]["fast_model"] = (signalp6_dir() / SIGNALP6_MODEL_FILE).is_file()
        status["mode"] = signalp6_mode()
        if status["mode"] != "fast":
            # Informational: whether the copy can run the configured mode. It does not decide `ready`; the InterProScan
            # pre-flight refuses the run (`mode_problem`).
            status["assets"]["slow_model"] = (signalp6_dir() / SIGNALP6_SLOW_MODEL_FILE).is_file()
    return status
