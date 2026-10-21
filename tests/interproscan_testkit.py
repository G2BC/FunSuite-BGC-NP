"""Fake InterProScan 6.0.3.0 installs and container engines for the unit tests (T255).

Used by ``tests/test_interproscan.py`` (the install, the pre-flight, the command) and
``tests/test_cassis.py`` (SMIPS runs on an install). Nothing here reaches the network or a real
engine: the engines are shell scripts made of builtins on a ``PATH`` of their own.

PANTHER's TreeGrafter script (card T343): a fake install holds a stand-in for upstream's fixed
``bin/treegrafter.py`` (:data:`STAND_IN_FIXED_TREEGRAFTER`), never the upstream file itself, and
:func:`stand_in_treegrafter_pins` makes the module's pins those of the stand-ins for a test; the real pins
are kept in :data:`PINNED_TREEGRAFTER` (read when this module is imported, before any test patches them).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from funsuite_bgc_np import interproscan
from funsuite_bgc_np.interproscan import (
    DEFAULT_APPLICATIONS,
    INSTALL_RECORD_FORMAT,
    INTERPRO_DATA_VERSION,
    INTERPROSCAN_COMMIT,
    INTERPROSCAN_IMAGE_DIGESTS,
    INTERPROSCAN_VERSION,
    MEMBERS,
    data_archives,
    interproscan_images,
)

#: Stand-ins for the release's ``bin/treegrafter.py`` (card T326) and for upstream's fix of it (card T343).
STAND_IN_RELEASE_TREEGRAFTER = b"#!/usr/bin/env python3\n# stand-in for InterProScan 6.0.3.0's own bin/treegrafter.py\n"
STAND_IN_FIXED_TREEGRAFTER = b"#!/usr/bin/env python3\n# stand-in for upstream's fixed bin/treegrafter.py (3c7942b)\n"
STAND_IN_RELEASE_SHA256 = hashlib.sha256(STAND_IN_RELEASE_TREEGRAFTER).hexdigest()
STAND_IN_FIXED_SHA256 = hashlib.sha256(STAND_IN_FIXED_TREEGRAFTER).hexdigest()
#: The module's real TreeGrafter pins, as imported (a test that patches them can still compare with these).
PINNED_TREEGRAFTER = {
    "TREEGRAFTER_DEFECT_SHA256": interproscan.TREEGRAFTER_DEFECT_SHA256,
    "TREEGRAFTER_FIX_SHA256": interproscan.TREEGRAFTER_FIX_SHA256,
    "TREEGRAFTER_FIX_BYTES": interproscan.TREEGRAFTER_FIX_BYTES,
}


def stand_in_treegrafter_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the module's TreeGrafter pins those of the stand-ins: a fake install's script is then upstream's fix, and
    the release's stand-in is the script setup replaces (card T343)."""
    monkeypatch.setattr(interproscan, "TREEGRAFTER_DEFECT_SHA256", STAND_IN_RELEASE_SHA256)
    monkeypatch.setattr(interproscan, "TREEGRAFTER_FIX_SHA256", STAND_IN_FIXED_SHA256)
    monkeypatch.setattr(interproscan, "TREEGRAFTER_FIX_BYTES", len(STAND_IN_FIXED_TREEGRAFTER))


def write_treegrafter(install: Path, content: bytes | None) -> Path:
    """Write ``content`` as the install's ``pipeline/bin/treegrafter.py`` (mode 755), or remove it (``None``)."""
    script = install / "pipeline" / interproscan.TREEGRAFTER_SCRIPT
    if content is None:
        script.unlink(missing_ok=True)
        return script
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_bytes(content)
    script.chmod(0o755)
    return script

#: ``databases.json`` of InterPro 110.0 as the EBI archive ships it (verbatim, read 2026-09-24 and
#: 2026-10-19 in third_party/interproscan-6.0.2.2/data/interpro/110.0/).
IPR_DATABASES_JSON = {
    "SFLD": "4", "PRINTS": "42.0", "Pfam": "38.2", "InterPro": "110.0", "CDD": "3.21",
    "PROSITE profiles": "2026_01", "NCBIFAM": "20.0", "PROSITE patterns": "2026_01",
    "HAMAP": "2026_01", "SMART": "9.0", "PIRSF": "3.10", "PANTHER": "19.0",
    "CATH-Gene3D": "4.3.0", "SUPERFAMILY": "1.75", "AntiFam": "8.0", "CATH-FunFam": "4.3.0",
    "MobiDB Lite": "4.0", "InterPro-N": "105.0", "Phobius": "1.01", "SignalP_Euk": "6.0i",
    "TMbed": "1.0.2", "SignalP_Prok": "6.0i", "COILS": "2.2.1", "PIRSR": "2025_05",
}
#: The same, normalised as ``FIND_DATABASES`` does (spaces and hyphens dropped, lower case).
IPR_VERSIONS = {key.replace(" ", "").replace("-", "").lower(): value for key, value in IPR_DATABASES_JSON.items()}

#: Every data directory ``FIND_DATABASES`` looks for, for the default set under InterPro 110.0.
IPR_DATA_DIRS: tuple[str, ...] = tuple(
    dict.fromkeys(
        f"{m.archive}/{IPR_VERSIONS[m.key]}" + (f"/{m.subdir}" if m.subdir else "") for m in MEMBERS if m.archive
    )
)

#: Excerpt of the pipeline's ``nextflow.config``: a params block, then the manifest.
IPR_NEXTFLOW_CONFIG = """\
params {
    input                     = null
    interpro                  = "latest"
}

manifest {
    contributors = [
        [
            name: "Matthias Blum",
            affiliation: "EMBL-EBI",
        ]
    ]
    name                   = "InterProScan"
    nextflowVersion        = "!>=25.10.4"
    version                = "{version}"
}
"""


def install_record(
    applications: Sequence[str] = DEFAULT_APPLICATIONS,
    engine: str = "docker",
    licensed: Mapping[str, Mapping[str, str]] | None = None,
    version: str = INTERPROSCAN_VERSION,
) -> dict:
    """A ``funsuite_install.json`` of ``applications`` as ``bootstrap_interproscan`` writes it."""
    archives = [("interpro", INTERPRO_DATA_VERSION), *data_archives(list(applications), IPR_VERSIONS)]
    return {
        "format": INSTALL_RECORD_FORMAT,
        "interproscan": version,
        "commit": INTERPROSCAN_COMMIT,
        "interpro": INTERPRO_DATA_VERSION,
        "applications": list(applications),
        "licensed": dict(licensed or {}),
        "licensed_config": "licensed.conf" if licensed else None,
        "data_archives": [{"archive": a, "version": v} for a, v in archives],
        "container_engine": engine,
        "images": [
            {"image": image, "digest": INTERPROSCAN_IMAGE_DIGESTS[image]} for image in interproscan_images(applications)
        ],
        "treegrafter_script": {"sha256": STAND_IN_FIXED_SHA256, "commit": interproscan.TREEGRAFTER_FIX_COMMIT},
    }


def fake_interproscan_install(
    root: Path,
    version: str = INTERPROSCAN_VERSION,
    data: bool = True,
    engine: str | None = "docker",
    applications: Sequence[str] = DEFAULT_APPLICATIONS,
    treegrafter: bytes | None = STAND_IN_FIXED_TREEGRAFTER,
) -> Path:
    """An install in the layout ``bootstrap_interproscan`` leaves (data directories are empty; ``treegrafter`` the
    content of ``pipeline/bin/treegrafter.py``, by default the stand-in of upstream's fix, card T343)."""
    install = root / f"interproscan-{INTERPROSCAN_VERSION}"
    pipeline = install / "pipeline"
    pipeline.mkdir(parents=True, exist_ok=True)
    (pipeline / ".git").mkdir(exist_ok=True)  # a clone is a checkout: only one with its own .git has a commit
    (pipeline / "main.nf").write_text("workflow {}\n", encoding="utf-8")
    (pipeline / "nextflow.config").write_text(IPR_NEXTFLOW_CONFIG.replace("{version}", version), encoding="utf-8")
    write_treegrafter(install, treegrafter)
    if data:
        interpro = install / "data" / "interpro" / INTERPRO_DATA_VERSION
        interpro.mkdir(parents=True)
        (interpro / "databases.json").write_text(json.dumps(IPR_DATABASES_JSON), encoding="utf-8")
        for rel in IPR_DATA_DIRS:
            (install / "data" / rel).mkdir(parents=True, exist_ok=True)
    if engine is not None:
        record = install_record(applications, engine, version=version)
        (install / "funsuite_install.json").write_text(json.dumps(record), encoding="utf-8")
    return install


def executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


def fake_docker(bin_dir: Path, present: Sequence[str], digests: Mapping[str, str] | None = None) -> Path:
    """A docker that answers ``info``, ``image inspect --format <fmt> <image>`` for ``present`` (its
    repository digest: the pin unless ``digests`` names another; its size: 1000) and ``pull`` (shell
    builtins only: PATH holds nothing else, so a real docker on the host is never reached)."""
    names = "|".join(present) or "__none__"
    lines = []
    for image in present:
        digest = (digests or {}).get(image, INTERPROSCAN_IMAGE_DIGESTS.get(image, "sha256:" + "0" * 64))
        repository = image.split(":", 1)[0]
        lines.append(f"      {image}) echo '[\"{repository}@{digest}\"]';;")
    body = (
        'case "$1" in\n'
        "  info) exit 0;;\n"
        '  pull) exit 0;;\n'
        '  image) case "$5" in ' + names + ") ;; *) exit 1;; esac\n"
        '    case "$4" in *RepoDigests*) case "$5" in\n' + "\n".join(lines) + "\n    esac;;\n"
        "    *) echo 1000;; esac; exit 0;;\n"
        "esac\n"
    )
    return executable(bin_dir / "docker", body)
