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

Without a copy the pre-flight reports ``signalp6`` as "not installed (licensed, optional)" and nothing
that runs by default needs it (decision 39).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import licensed_tools
from .licensed_tools import SIGNALP6, package_health

#: The InterProScan 6 application that runs SignalP 6 in its eukaryotic mode, and the model mode installed.
SIGNALP6_IPS_APPLICATION = "signalp_euk"
SIGNALP6_MODE = "fast"
#: The organism group of ``signalp_euk`` (SignalP's ``--organism eukarya``: Sec/SPI only).
SIGNALP6_ORGANISM = "eukarya"
#: The container InterProScan 6.0.3.0 runs it in (``modules/signalp/main.nf``).
SIGNALP6_IPS_CONTAINER = "interpro/signalp:6.0i"
#: The model file of the fast mode, relative to the installed directory.
SIGNALP6_MODEL_FILE = "signalp-6-package/models/distilled_model_signalp6.pt"


def signalp6_dir() -> Path:
    """The installed copy: the directory InterProScan's ``appsConfig.signalp_euk.dir`` must name
    (``FUNSUITE_SIGNALP6_DIR`` or ``third_party/signalp6``). It may not exist: check
    :func:`check_signalp6_health` first."""
    return licensed_tools.package_root(SIGNALP6.tool)


def interproscan_app_config() -> dict[str, dict[str, str]]:
    """``{"signalp_euk": {"dir": <installed copy>, "mode": "fast"}}``: the ``params.appsConfig`` entry of
    InterProScan's ``licensed.conf`` for this copy (``interproscan.bootstrap_interproscan`` writes the file,
    T255; nothing is written here)."""
    return {SIGNALP6_IPS_APPLICATION: {"dir": str(signalp6_dir()), "mode": SIGNALP6_MODE}}


def check_signalp6_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of ``signalp6`` (the ``check_tool_health`` shape).

    The installed copy: its manifest, the files InterProScan reads (the ``signalp`` package and the fast
    model) and the size of every file the manifest lists; ``deep`` (``funsuite setup``, ``--check-only``)
    also compares every sha256. Not installed in its default location: ``optional`` and
    "not installed (licensed, optional)". Nothing runs and nothing is downloaded; the container that runs it
    is InterProScan's and is verified with InterProScan.
    """
    status = package_health(SIGNALP6.tool, deep=deep)
    if status["installed"] and not status["optional"]:
        status["assets"]["fast_model"] = (signalp6_dir() / SIGNALP6_MODEL_FILE).is_file()
    return status
