"""Licensed tools installed from the user's own copies (board decision 40, T293; Phobius: T306, decision 77; TargetP 2.0: T681, decision 79).

SignalP 6.0 (its fast, distilled model), DeepLoc 2.1 and TargetP 2.0 are programs of DTU Health Tech. Their academic
licence lets a licensee use and copy them for internal research at one site and forbids giving them to
third parties or integrating them into software given to third parties, and modifying their source code
(TargetP 2.0's download page, https://services.healthtech.dtu.dk/cgi-bin/sw_request?software=targetp&version=2.0&packageversion=2.0&platform=Linux,
read 2026-11-04: the same terms as SignalP 6's: "personal and internal research use at one Site", no giving the program to third
parties or sublicensing, no modification of its source code without DTU's written consent, no commercialization, no publication of
benchmark results to third parties without written consent; the GitHub repository the service page links, CC BY-NC-SA, holds the code
for training and testing TargetP's network, not the distributed program).
Phobius 1.01 (Käll, Krogh and Sonnhammer 2004) is offered by Stockholm University's Stockholm Bioinformatics Centre
to "academic users only", under the agreement "to use the obtained software only for private study, education or
nonprofit research" (https://software.sbc.su.se/phobius.html, read 2026-11-04); its archive holds no licence file.
FunSuite therefore never ships, vendors, downloads, copies into an image or modifies them: each user
downloads the packages from their licensors under their own licence, and ``funsuite setup`` installs the copy the
user names into the tool's asset root, where FunSuite's runs read it.

**Where the copy comes from.** ``funsuite setup --licensed-package <tool>=<dir>`` (repeatable), else the
variable ``FUNSUITE_<TOOL>_PACKAGE`` (:func:`package_variable`), names the directory the user extracted
from the licensor's archive: for SignalP 6 the one that holds ``signalp-6-package/`` (the directory InterProScan's
``licensed.conf`` names), for DeepLoc 2.1 the one that holds ``DeepLoc2/`` (``deeploc2_package``), for Phobius the one that holds ``phobius/``
(``tar -zxf phobius101_linux.tgz`` makes it), for TargetP 2.0 the one that holds ``targetp-2.0/`` (``tar -xzf targetp-2.0.Linux.tar.gz``
makes it: ``bin/targetp`` and ``lib/`` inside). Either inner directory is accepted too and read from its parent. A
``.tar.gz`` is refused: extract it first. A package whose archive extracts into a shared directory
(:attr:`LicensedPackage.only_inner`: Phobius's ``phobius/`` and TargetP's ``targetp-2.0/`` land beside whatever else is in ``~/Downloads``) is copied
from its inner directory alone, never from the directory that holds it, plus the licence file the licensor sent apart from the archive when the user
put it beside the inner directory (T706: a file whose name holds ``licen`` and the tool's id, ``targetp-2.0_license.txt``: :func:`beside_licence_files`).
A build of the wrong platform is refused at setup and by the pre-flight (:attr:`LicensedPackage.wrong_builds`, T706: TargetP's Mach-O ``bin/targetp``).

**What setup does with it** (:func:`install_package`): checks the layout the tool needs, copies every file
(the macOS and Python droppings of :data:`EXCLUDED_NAMES` left out) into ``third_party/<tool>``
(``FUNSUITE_<TOOL>_DIR``; decision 23: tied to the checkout's installation) through a staging directory
that replaces the old copy only once it is complete, and writes :data:`MANIFEST_NAME` beside it: the
source path, the date, the version the package declares, the licence file found next to it and its
sha256, and the size and sha256 of every file. Setting up again from an identical package copies
nothing; a different package replaces the copy. Nothing is downloaded and nothing of the package is
changed. A package that ships no licence file (Phobius) is recorded as such: the manifest holds
``licence_files: []`` and ``licence_statement`` (the user named the package to setup, which states that they hold
the licence; FunSuite verifies nothing of it), and, for a package whose release FunSuite's author has read
(:class:`PackageRelease`), the archive's name and sha256 and whether every file is identical to the one in that archive.

**What a run checks** (:func:`package_health`): the manifest, the layout and the size of every file it
lists (no hashing of the 1.6 GB SignalP model at every run); ``funsuite setup`` (phase 4) and
``--check-only`` also compare every sha256 (:func:`installed_problems` with ``deep=True``).

**Which tools are used is the user's choice, made at setup (T668, board decisions 77 and 78).** ``funsuite setup`` asks
before it installs anything which of the licensed tools to use (or takes ``--licensed``), and records the answer for
each tool in :data:`CHOICE_NAME` in the tool's asset root (:func:`record_choice`; the pattern of ANNEVO's opt-out). A
tool the user chose is required: a missing or broken copy is a pre-flight failure naming ``funsuite setup``. A tool the
user did not choose is *not requested* (:data:`NOT_CHOSEN`, "not chosen at setup"): nothing verifies it, nothing runs it, and
every record of a run says ``not_requested`` with that reason, never "not installed". An installation made before
T668 has no record: a copy that is installed (or a ``FUNSUITE_<TOOL>_DIR`` that names a directory) counts as chosen,
:data:`BASIS_INSTALLED`, until the user answers at the next ``funsuite setup`` (:func:`licensed_use`). A
``FUNSUITE_<TOOL>_DIR`` that names a directory without an installation, for a tool that counts as chosen, is a failure,
as for every asset root (the variable is never worked around).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__ as FUNSUITE_VERSION
from .tool_assets import asset_dir_override, asset_dir_variable, asset_root_hint, tool_asset_root

#: The state and the first words of the message of a licensed tool the user did not choose at setup (T668, board decision 77; it
#: replaces decision 39's "not installed (licensed, optional)"): the tool is *not requested*, whether it is installed or not.
NOT_CHOSEN = "not chosen at setup"

#: The file ``funsuite setup`` writes into the installed copy.
MANIFEST_NAME = "funsuite_licensed_manifest.json"
MANIFEST_FORMAT = 1

#: The user's answer to "do you want to use this licensed tool", one file per tool in the tool's asset root (T668; ANNEVO's opt-out
#: record is the pattern). It is not part of the package: :func:`scan_files` and :func:`licence_files` leave it out, and
#: :func:`install_package` carries it over when it replaces the installed copy.
CHOICE_NAME = "funsuite_licensed_choice.json"
CHOICE_FORMAT = 1

#: How :func:`licensed_use` knows whether a tool is used: a recorded answer ``yes`` / ``no``, or, with no record (an installation made
#: before T668), the installed copy or a ``FUNSUITE_<TOOL>_DIR`` the user set (both count as chosen), or nothing at all.
BASIS_CHOSEN = "chosen"
BASIS_DECLINED = "declined"
BASIS_INSTALLED = "installed_copy"
BASIS_EXPLICIT_DIR = "explicit_dir"
BASIS_UNDECIDED = "undecided"
BASIS_UNREADABLE = "unreadable"

#: File and directory names never copied: Finder metadata, AppleDouble files (``._*``) and Python caches.
EXCLUDED_NAMES: frozenset[str] = frozenset({".DS_Store", "__pycache__", "Thumbs.db"})
EXCLUDED_SUFFIXES: tuple[str, ...] = (".pyc", ".pyo")

_CHUNK = 8 * 1024 * 1024


class LicensedPackageError(RuntimeError):
    """A licensed package cannot be installed from the directory given, or its copy is not usable."""


@dataclass(frozen=True)
class PackageRelease:
    """A release of a licensed package as FunSuite's author read it: the archive's name, size and sha256 and the sha256 of each of its
    files (hashes only; no file of the package is stored). The manifest records whether an installed copy is identical to it, so a
    package without a licence file still says which archive it is (card T306)."""

    archive: str
    archive_sha256: str
    archive_bytes: int
    #: ``(path relative to the installed directory, sha256)`` of every file of the archive.
    files: tuple[tuple[str, str], ...]
    read_on: str


@dataclass(frozen=True)
class LicensedPackage:
    """What FunSuite needs of one licensed package (the layout, never the content)."""

    tool: str
    #: The name the messages use.
    label: str
    #: Where the user obtains the package and its licence.
    url: str
    #: Files (relative to the installed directory) every run needs; a source without one is refused.
    required: tuple[str, ...]
    #: The inner directory of the package: a source given as that directory is read from its parent.
    inner_dir: str
    #: The file that states the package's version and the pattern of the version in it. ``version_file`` ``None``: the package states
    #: its version only in the name of its inner directory (TargetP's ``targetp-2.0/``; the pattern is then matched against that name,
    #: because FunSuite has not read the content of any file of the package that would state it).
    version_file: str | None
    version_pattern: str
    #: The version family FunSuite wraps: a package whose version does not start with it is refused.
    version_prefix: str
    #: Who licenses it and under what terms, as the notes and the manifest word them (``"<label>: <licensor> <terms> of the user"``).
    licensor: str = "DTU Health Tech"
    licence_terms: str = "academic licence"
    #: Copy the inner directory alone, never the directory that holds it (an archive that extracts into a shared directory).
    only_inner: bool = False
    #: Files (relative to the installed directory) that must be executable: a run starts them by name.
    executable: tuple[str, ...] = ()
    #: ``(file, text)``: the file must still hold that text. A guard on a file FunSuite never edits but whose content a wrapper's
    #: own rewrite depends on (InterProScan's ``sed`` of ``phobius.pl``).
    required_text: tuple[tuple[str, str], ...] = ()
    #: The release of the package whose files FunSuite's author has read (``None``: not recorded).
    release: PackageRelease | None = None
    #: ``(file, executable format, why)``: a file that is in that format (:func:`executable_format`: ``mach-o``, ``elf``, ``script``) is not
    #: the build FunSuite runs and is refused, with ``why`` (T706: TargetP's Darwin build, which cannot load on a current macOS; FunSuite runs
    #: the Linux build, natively on Linux and in a container on macOS).
    wrong_builds: tuple[tuple[str, str, str], ...] = ()


SIGNALP6 = LicensedPackage(
    tool="signalp6",
    label="SignalP 6.0 (fast)",
    url="https://services.healthtech.dtu.dk/services/SignalP-6.0/",
    required=(
        "signalp-6-package/signalp/__init__.py",
        "signalp-6-package/signalp/predict.py",
        "signalp-6-package/models/distilled_model_signalp6.pt",
    ),
    inner_dir="signalp-6-package",
    version_file="signalp-6-package/signalp/__init__.py",
    version_pattern=r"""__version__\s*=\s*["']([^"']+)["']""",
    version_prefix="6.0",
)

#: The checkpoints DeepLoc 2.1's Fast model loads (``model.py``: five folds of the localization, signal-type
#: and membrane-type heads on ESM-1b) and the alphabet ``deeploc2.py`` opens.
_DEEPLOC2_FAST_FILES: tuple[str, ...] = (
    "DeepLoc2/models/ESM1b_alphabet.pkl",
    *(f"DeepLoc2/models/models_esm1b/{fold}_1Layer.ckpt" for fold in range(5)),
    *(f"DeepLoc2/models/models_esm1b/{fold}_1Layer_memtype.ckpt" for fold in range(5)),
    *(f"DeepLoc2/models/models_esm1b/signaltype/{fold}.ckpt" for fold in range(5)),
)

DEEPLOC2 = LicensedPackage(
    tool="deeploc2",
    label="DeepLoc 2.1",
    url="https://services.healthtech.dtu.dk/services/DeepLoc-2.1/",
    required=(
        "DeepLoc2/__init__.py",
        "DeepLoc2/deeploc2.py",
        "DeepLoc2/model.py",
        "DeepLoc2/data.py",
        "DeepLoc2/utils.py",
        "DeepLoc2/attr_prior.py",
        *_DEEPLOC2_FAST_FILES,
    ),
    inner_dir="DeepLoc2",
    version_file="README.md",
    version_pattern=r"^DeepLoc (\d+(?:\.\d+)+)\s*$",
    version_prefix="2.1",
)

#: The line of ``phobius.pl`` that InterProScan 6.0.3.0's ``SEARCH_PHOBIUS`` rewrites in its own copy of the directory
#: (``sed -i 's|/decodeanhmm";|/decodeanhmm.64bit";|'``, ``modules/phobius/main.nf``): the 32-bit decoder the script names runs on no
#: 64-bit host without 32-bit libraries, the 64-bit one in the archive does. A ``phobius.pl`` without it was edited, and FunSuite
#: never edits the user's copy.
PHOBIUS_DECODER_TEXT = '/decodeanhmm";'

#: Phobius 1.01 as the user's archive ``phobius101_linux.tgz`` (608,972 bytes) holds it, read on 2026-11-04: the sha256 of the archive
#: and of each member (the hashes only; the user's archive and its files are never stored).
PHOBIUS_RELEASE = PackageRelease(
    archive="phobius101_linux.tgz",
    archive_sha256="caf6256d04f8977578b8f0914ee4f4a5bf7bd82af1e67af3932c7762a6627f3e",
    archive_bytes=608_972,
    files=(
        ("phobius/OPSD_SHEEP", "8211c33997d89e492a010a0e934d6392de77d49b3ae7283100bc819e1be44c45"),
        ("phobius/Q8TCT8", "2c78218b5510afe14355bbb93072105ab49dd9a65367b3bad8b322d0030f6eb2"),
        ("phobius/README", "5850027baefc0ae8232d6388b934818f4eb7d9dcc136703bf415ae1112fd0a78"),
        ("phobius/decodeanhmm", "84d74966512960213b9fba8d496231cb43c58cbaebac348c1a5c26ae7bbc45ae"),
        ("phobius/decodeanhmm.64bit", "1d314da59ea745b8fba109b9d2188b2a1f769a79573ec169c365ee060c382286"),
        ("phobius/phobius.model", "a9d4f264ac72a7cd641dcb4bb244e9d29641a3dbaad2a48712d56381fd5465f7"),
        ("phobius/phobius.options", "a7604adbf048af90ef6bb35143a2552c9e3eb91127a927b74de7c775c74bd36d"),
        ("phobius/phobius.pl", "4847c0515134c52a32533ad3d04143288a9fd721dc48571833969d66993c8fbd"),
    ),
    read_on="2026-11-04",
)

#: Phobius 1.01, run by InterProScan 6.0.3.0 as its ``phobius`` member (``modules/phobius/main.nf``: it copies the directory
#: ``appsConfig.phobius.dir`` names, rewrites the copy's ``phobius.pl`` to call ``decodeanhmm.64bit`` and runs it). The archive
#: extracts into one directory, ``phobius/``, which is that ``dir``. Its README states ``Phobius ver 1.01``. No licence file.
PHOBIUS = LicensedPackage(
    tool="phobius",
    label="Phobius 1.01",
    url="https://software.sbc.su.se/phobius.html",
    required=(
        "phobius/phobius.pl",
        "phobius/decodeanhmm.64bit",
        "phobius/phobius.model",
        "phobius/phobius.options",
    ),
    inner_dir="phobius",
    version_file="phobius/README",
    version_pattern=r"^Phobius ver (\d+(?:\.\d+)+)\s*$",
    version_prefix="1.01",
    licensor="Stockholm University (Stockholm Bioinformatics Centre)",
    licence_terms=(
        "academic licence (the download page: \"intended for academic users only\"; \"I agree to use the obtained software only for "
        "private study, education or nonprofit research\")"
    ),
    only_inner=True,
    executable=("phobius/phobius.pl", "phobius/decodeanhmm.64bit"),
    required_text=(("phobius/phobius.pl", PHOBIUS_DECODER_TEXT),),
    release=PHOBIUS_RELEASE,
)


#: Why the Darwin build of TargetP 2.0 is refused (T706, board decision 80; read from the user's ``targetp-2.0.Darwin.tar.gz`` on 2026-11-05):
#: its ``bin/targetp`` (dated 2019-09-24, minimum macOS 10.14) carries a ``__DWARF`` debug-info segment with a ``vmsize`` of 0 and a ``filesize`` of
#: 2,450,701 bytes, which today's loader refuses (``dyld[<pid>]: segment '__DWARF' filesize exceeds vmsize``, exit 134, on macOS 27.2, also under
#: ``arch -x86_64``); DTU's licence forbids modifying the program, so it is not patched, stripped or re-signed.
TARGETP_DARWIN_BUILD_WHY = (
    "it is the macOS (Mach-O) build, which FunSuite does not run: DTU's Darwin build of 2019 does not load on a current macOS (measured on "
    "macOS 27.2: dyld prints \"segment '__DWARF' filesize exceeds vmsize\" and the program aborts, exit 134) and the licence forbids modifying it. FunSuite runs TargetP's "
    "Linux x86-64 build (targetp-2.0.Linux.tar.gz from the same DTU page): natively on a Linux host and, on macOS, in a linux/amd64 container "
    "(board decision 80). Extract the Linux archive and give 'funsuite setup' that directory"
)

#: TargetP 2.0 (Almagro Armenteros et al., *Life Sci. Alliance* 2019, doi:10.26508/lsa.201900429; DTU Health Tech,
#: https://services.healthtech.dtu.dk/services/TargetP-2.0/), run by FunSuite as its own process (``targetp -fasta ... -org non-pl -format short``,
#: ``bgc_annotate/localization.py``). The user's archive ``targetp-2.0.Linux.tar.gz`` (a ``Darwin`` build is offered too) extracts into one
#: directory, ``targetp-2.0/``, that holds ``bin/targetp``, ``lib/libtensorflow.so``, ``lib/libtensorflow_framework.so``, ``test/`` (``example.fsa``,
#: ``example_short_summary.targetp2``, ``example_long_summary.targetp2`` and the long format's per-protein files) and ``targetp-2.0.readme``, and no
#: licence file (read from the user's Linux archive on 2026-11-05; DTU emails the licence as ``targetp-2.0_license.txt``, which the user puts beside
#: ``targetp-2.0/``: ``only_inner`` copies and records a file beside the inner directory whose name holds ``licen`` and the tool's name, T706). The readme asks that ``bin/`` and ``lib/`` stay side by side, so both libraries are required; every other file is left to
#: the manifest's sizes and sha256. Its version is the one its directory's name states (:attr:`LicensedPackage.version_file` ``None``); the program's own
#: ``-version`` text is recorded by a run, never decided on. The licence is DTU's academic one, emailed with the download link.
TARGETP = LicensedPackage(
    tool="targetp",
    label="TargetP 2.0",
    url="https://services.healthtech.dtu.dk/services/TargetP-2.0/",
    required=("targetp-2.0/bin/targetp", "targetp-2.0/lib/libtensorflow.so", "targetp-2.0/lib/libtensorflow_framework.so"),
    inner_dir="targetp-2.0",
    version_file=None,
    version_pattern=r"^targetp-(\d+(?:\.\d+)+)$",
    version_prefix="2.0",
    only_inner=True,
    executable=("targetp-2.0/bin/targetp",),
    wrong_builds=(("targetp-2.0/bin/targetp", "mach-o", TARGETP_DARWIN_BUILD_WHY),),
)

#: Every licensed package ``funsuite setup`` installs from a user's copy, by tool id.
PACKAGES: dict[str, LicensedPackage] = {spec.tool: spec for spec in (SIGNALP6, DEEPLOC2, PHOBIUS, TARGETP)}
LICENSED_TOOLS: tuple[str, ...] = tuple(PACKAGES)


# ---------------------------------------------------------------------------------------------
# Locations and sources
# ---------------------------------------------------------------------------------------------


def package_root(tool: str) -> Path:
    """The installed copy of ``tool``: ``FUNSUITE_<TOOL>_DIR`` or ``third_party/<tool>``."""
    return tool_asset_root(_spec(tool).tool)


def package_variable(tool: str) -> str:
    """The variable that names the user's package for ``funsuite setup`` (``FUNSUITE_SIGNALP6_PACKAGE``)."""
    return f"FUNSUITE_{_spec(tool).tool.upper()}_PACKAGE"


def install_hint(tool: str) -> str:
    """The one command that installs ``tool`` from the user's own copy."""
    spec = _spec(tool)
    return (
        f"download {spec.label} under your own licence from {spec.url}, extract it, then run "
        f"'funsuite setup --tools {spec.tool} --licensed-package {spec.tool}=<the extracted directory>' "
        f"(or set {package_variable(tool)})"
    )


@dataclass(frozen=True)
class LicensedUse:
    """Whether ``tool`` is used by this installation, and how that is known (:func:`licensed_use`)."""

    tool: str
    requested: bool
    #: One of the ``BASIS_*`` words.
    basis: str
    #: The record's date (``decided_at``) and how it was made (``decided_by``), when there is a record.
    decided_at: str | None = None
    decided_by: str | None = None
    #: Why the record cannot be read (``BASIS_UNREADABLE`` only).
    problem: str | None = None

    @property
    def words(self) -> str:
        """The state in one phrase, for setup's report and ``GET /api/health``."""
        if self.basis == BASIS_CHOSEN:
            return f"used (chosen at setup{f' {self.decided_at[:10]}' if self.decided_at else ''}{f', {self.decided_by}' if self.decided_by else ''})"
        if self.basis == BASIS_DECLINED:
            return f"{NOT_CHOSEN}{f' ({self.decided_at[:10]})' if self.decided_at else ''}: not used"
        if self.basis == BASIS_INSTALLED:
            return "used (no choice recorded: the installed copy counts as chosen until 'funsuite setup' asks)"
        if self.basis == BASIS_EXPLICIT_DIR:
            return "used (no choice recorded: the FUNSUITE_<TOOL>_DIR you set counts as chosen until 'funsuite setup' asks)"
        if self.basis == BASIS_UNREADABLE:
            return f"unreadable choice record: {self.problem}"
        return f"{NOT_CHOSEN}: no choice recorded, not used"


def choice_path(tool: str, root: Path | None = None) -> Path:
    """Where the answer for ``tool`` is recorded: :data:`CHOICE_NAME` in its asset root (``FUNSUITE_<TOOL>_DIR`` or ``third_party/<tool>``)."""
    return (root or package_root(tool)) / CHOICE_NAME


def read_choice(tool: str, root: Path | None = None) -> dict[str, Any] | None:
    """The recorded answer for ``tool``, ``None`` when there is none; raises :class:`LicensedPackageError` for a record that cannot be read."""
    spec = _spec(tool)
    path = choice_path(tool, root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LicensedPackageError(f"{path} cannot be read: {exc}") from exc
    if not isinstance(data, dict) or data.get("tool") != spec.tool or not isinstance(data.get("use"), bool):
        raise LicensedPackageError(f"{path} is not the record 'funsuite setup' writes for {spec.tool} (it must hold \"tool\": \"{spec.tool}\" and \"use\": true or false)")
    return data


def record_choice(tool: str, use: bool, *, decided_by: str, root: Path | None = None) -> dict[str, Any]:
    """Record the user's answer for ``tool`` in its asset root (setup only); returns the record. The file is replaced whole."""
    spec = _spec(tool)
    path = choice_path(tool, root)
    record: dict[str, Any] = {
        "format": CHOICE_FORMAT,
        "tool": spec.tool,
        "label": spec.label,
        "use": bool(use),
        "decided_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "decided_by": decided_by,
        "decided_with": f"funsuite setup (FunSuite-BGC-NP {FUNSUITE_VERSION})",
        "licence": f"{spec.label}: {spec.licensor} {spec.licence_terms} of the user ({spec.url})",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.partial-{os.getpid()}")
    partial.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)
    return record


def licensed_use(tool: str, root: Path | None = None) -> LicensedUse:
    """Whether ``tool`` is used by this installation (T668): the recorded answer; with none (an installation made before T668), the
    installed copy or a ``FUNSUITE_<TOOL>_DIR`` the user set counts as chosen; with nothing, the tool is not chosen. Reads two small
    files and never raises: a record that cannot be read is :data:`BASIS_UNREADABLE` and counts as chosen, so the pre-flight stops on it
    (:func:`package_health`) instead of the tool being dropped silently."""
    spec = _spec(tool)
    try:
        record = read_choice(tool, root)
    except LicensedPackageError as exc:
        return LicensedUse(spec.tool, True, BASIS_UNREADABLE, problem=str(exc))
    if record is not None:
        when, by = record.get("decided_at"), record.get("decided_by")
        return LicensedUse(
            spec.tool,
            bool(record["use"]),
            BASIS_CHOSEN if record["use"] else BASIS_DECLINED,
            decided_at=when if isinstance(when, str) else None,
            decided_by=by if isinstance(by, str) else None,
        )
    if is_installed(tool, root):
        return LicensedUse(spec.tool, True, BASIS_INSTALLED)
    if asset_dir_override(spec.tool) is not None and (root is None or root == package_root(tool)):
        return LicensedUse(spec.tool, True, BASIS_EXPLICIT_DIR)
    return LicensedUse(spec.tool, False, BASIS_UNDECIDED)


def is_requested(tool: str, root: Path | None = None) -> bool:
    """True when this installation uses ``tool``: :func:`licensed_use`."""
    return licensed_use(tool, root).requested


def not_chosen_note(tool: str) -> str:
    """Why ``tool`` is not requested and how to use it, for the pre-flight, a run's tool record and setup's summary (T668). It starts with
    :data:`NOT_CHOSEN`; it never says "not installed"."""
    spec = _spec(tool)
    use = licensed_use(tool)
    why = (
        f"{NOT_CHOSEN}: {spec.label} was left out when you ran 'funsuite setup'"
        if use.basis == BASIS_DECLINED
        else f"{NOT_CHOSEN}: no choice is recorded for {spec.label}"
    )
    return (
        f"{why}. It is licensed by {spec.licensor} and never shipped or downloaded by FunSuite; nothing runs it or checks it. "
        f"To use it, {install_hint(tool)}."
    )


def installation_summary() -> list[dict[str, Any]]:
    """What this installation says of each licensed tool, for ``GET /api/health`` and the launcher (T668): ``used`` (the user chose it, or a
    pre-T668 installation holds a copy), ``choice`` (the ``BASIS_*`` word), ``installed``, the licensor and, for a recorded choice, when it was made.
    Reads the two small files of each tool; nothing else."""
    rows: list[dict[str, Any]] = []
    for tool, spec in PACKAGES.items():
        use = licensed_use(tool)
        rows.append(
            {
                "tool": tool,
                "label": spec.label,
                "licensor": spec.licensor,
                "used": use.requested,
                "choice": use.basis,
                "installed": is_installed(tool),
                "decided_at": use.decided_at,
            }
        )
    return rows


def is_installed(tool: str, root: Path | None = None) -> bool:
    """True when ``funsuite setup`` installed a copy there (its manifest exists)."""
    return ((root or package_root(tool)) / MANIFEST_NAME).is_file()


def source_from(tool: str, given: str | Path | None = None) -> Path | None:
    """The package directory for setup: ``given`` (``--licensed-package``), else ``FUNSUITE_<TOOL>_PACKAGE``."""
    raw = str(given) if given else os.environ.get(package_variable(tool))
    return Path(raw).expanduser().resolve() if raw else None


def resolve_source(tool: str, raw: str | Path) -> Path:
    """The package directory the user named, checked; raises :class:`LicensedPackageError`."""
    spec = _spec(tool)
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise LicensedPackageError(f"{spec.label}: {path} does not exist.")
    if path.is_file():
        raise LicensedPackageError(
            f"{spec.label}: {path} is a file; extract the archive you downloaded from {spec.url} and give "
            "the directory it creates."
        )
    if path.name == spec.inner_dir and not (path / spec.inner_dir).is_dir():
        path = path.parent
    problems = layout_problems(tool, path)
    if problems:
        raise LicensedPackageError(
            f"{spec.label}: {path} is not the package FunSuite expects:\n  - " + "\n  - ".join(problems)
        )
    return path


# ---------------------------------------------------------------------------------------------
# Layout, files, manifest
# ---------------------------------------------------------------------------------------------


def layout_problems(tool: str, root: Path) -> list[str]:
    """The required files missing from ``root`` and a version FunSuite does not wrap (empty: usable)."""
    spec = _spec(tool)
    problems = [f"missing {name}" for name in spec.required if not (root / name).is_file()]
    if not problems:
        problems += [f"{name} is not executable" for name in spec.executable if not os.access(root / name, os.X_OK)]
        problems += [
            f"{name} is not the build FunSuite runs: {why}"
            for name, wrong_format, why in spec.wrong_builds
            if executable_format(root / name) == wrong_format
        ]
        for name, text in spec.required_text:
            if text not in _read_text(root / name):
                problems.append(
                    f"{name} does not hold {text!r}: it was edited, and FunSuite wraps {spec.label} as the licensor ships it "
                    "(extract the archive again)"
                )
        version = package_version(tool, root)
        if version is None:
            problems.append(f"{_version_source(spec)} states no version (expected {spec.label})")
        elif not version.startswith(spec.version_prefix):
            problems.append(
                f"{_version_source(spec)} states version {version}; FunSuite wraps {spec.label} "
                f"({spec.version_prefix}*)"
            )
    return problems


def _read_text(path: Path) -> str:
    """The text of a file of a package (undecodable bytes replaced: Phobius's README holds a Latin-1 letter); empty when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


#: The first bytes of a Mach-O executable, thin or universal, in either byte order (``mach-o/loader.h``, ``mach-o/fat.h``).
_MACH_O_MAGIC: frozenset[bytes] = frozenset(
    {bytes.fromhex(magic) for magic in ("feedface", "feedfacf", "cefaedfe", "cffaedfe", "cafebabe", "bebafeca")}
)


def executable_format(path: Path) -> str | None:
    """What kind of executable ``path`` is, from its first four bytes alone: ``elf`` (a Linux executable), ``mach-o`` (a macOS one), ``script``
    (``#!``), or ``None`` (unreadable, empty, or none of those). Nothing is run and no other byte is read."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(4)
    except OSError:
        return None
    if head == b"\x7fELF":
        return "elf"
    if head in _MACH_O_MAGIC:
        return "mach-o"
    if head[:2] == b"#!":
        return "script"
    return None


def _version_source(spec: LicensedPackage) -> str:
    """Where the package states its version, for a message: its version file, or the name of its inner directory."""
    return spec.version_file or f"the name of the directory {spec.inner_dir}/"


def package_version(tool: str, root: Path) -> str | None:
    """The version the package states in :attr:`LicensedPackage.version_file` (or, with no version file, in the name of its inner directory,
    which must exist in ``root``), or ``None``."""
    spec = _spec(tool)
    if spec.version_file is None:
        text = spec.inner_dir if (root / spec.inner_dir).is_dir() else ""
    else:
        text = _read_text(root / spec.version_file)
    if not text:
        return None
    match = re.search(spec.version_pattern, text, flags=re.MULTILINE)
    return match.group(1) if match else None


def _excluded(name: str) -> bool:
    return name in EXCLUDED_NAMES or name.startswith("._") or name.endswith(EXCLUDED_SUFFIXES)


def scan_files(root: Path) -> tuple[list[str], list[str]]:
    """``(files, excluded)``: every file under ``root`` (relative POSIX paths, sorted, links followed,
    :data:`MANIFEST_NAME` and :data:`CHOICE_NAME` left out: an installed copy copied to another host is a valid source) and the paths
    left out by :data:`EXCLUDED_NAMES`."""
    files: list[str] = []
    excluded: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        base = Path(dirpath)
        for name in list(dirnames):
            if _excluded(name):
                excluded.append((base / name).relative_to(root).as_posix() + "/")
                dirnames.remove(name)
        dirnames.sort()
        for name in sorted(filenames):
            relative = (base / name).relative_to(root).as_posix()
            if relative in (MANIFEST_NAME, CHOICE_NAME):
                continue
            (excluded if _excluded(name) else files).append(relative)
    return sorted(files), sorted(excluded)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_records(root: Path, files: list[str]) -> list[dict[str, Any]]:
    """``[{"path", "size", "sha256"}]`` of ``files`` under ``root``."""
    return [
        {"path": name, "size": (root / name).stat().st_size, "sha256": sha256_of(root / name)} for name in files
    ]


def licence_files(root: Path) -> list[str]:
    """Licence files next to the package (top level, a name with ``licen``), sorted. FunSuite's own manifest and choice record
    (``funsuite_licensed_manifest.json`` and ``funsuite_licensed_choice.json``, which a copy installed by setup holds) are no licence file."""
    return sorted(
        child.name
        for child in root.iterdir()
        if child.is_file()
        and "licen" in child.name.lower()
        and not _excluded(child.name)
        and child.name not in (MANIFEST_NAME, CHOICE_NAME)
    )


def read_manifest(root: Path) -> dict[str, Any] | None:
    """The manifest of the copy in ``root``, ``None`` when there is none; raises
    :class:`LicensedPackageError` for one that cannot be read."""
    path = root / MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LicensedPackageError(f"{path} cannot be read: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise LicensedPackageError(f"{path} is not a FunSuite manifest")
    return data


def manifest_sha256(tool: str, root: Path | None = None) -> str | None:
    """sha256 of the manifest file: one number that names the installed copy (recorded in results)."""
    path = (root or package_root(tool)) / MANIFEST_NAME
    return sha256_of(path) if path.is_file() else None


def installed_problems(tool: str, root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed copy (empty: usable). ``deep`` also compares every sha256.

    A missing manifest is one problem (:func:`is_installed` tells the caller whether the tool is installed at all;
    :func:`licensed_use` whether the user wants it). Nothing is downloaded or repaired.
    """
    spec = _spec(tool)
    root = root or package_root(tool)
    rerun = f"Run 'funsuite setup --tools {spec.tool} --licensed-package {spec.tool}=<your copy>' again."
    try:
        manifest = read_manifest(root)
    except LicensedPackageError as exc:
        return [f"{exc}. {rerun}{asset_root_hint(spec.tool)}"]
    if manifest is None:
        return [
            f"{spec.label} is not installed in {root} (no {MANIFEST_NAME}): {install_hint(tool)}."
            f"{asset_root_hint(spec.tool)}"
        ]
    if manifest.get("tool") != spec.tool:
        return [f"{root / MANIFEST_NAME} describes {manifest.get('tool')!r}, not {spec.tool}. {rerun}"]
    problems = [f"{spec.label} copy in {root}: {problem}" for problem in layout_problems(tool, root)]
    changed: list[str] = []
    for record in manifest["files"]:
        path = root / str(record.get("path"))
        try:
            size = path.stat().st_size
        except OSError:
            changed.append(f"{record.get('path')} is missing")
            continue
        if size != record.get("size"):
            changed.append(f"{record.get('path')} is {size} bytes, the manifest says {record.get('size')}")
        elif deep and sha256_of(path) != record.get("sha256"):
            changed.append(f"{record.get('path')} does not match its sha256 in the manifest")
    if changed:
        shown = "; ".join(changed[:5]) + (f"; and {len(changed) - 5} more" if len(changed) > 5 else "")
        problems.append(
            f"{spec.label} copy in {root} differs from what setup installed: {shown}. {rerun}"
            f"{asset_root_hint(spec.tool)}"
        )
    return problems


def package_health(tool: str, *, deep: bool = False) -> dict[str, Any]:
    """Health record of a licensed package (the ``check_tool_health`` shape plus ``licensed``,
    ``installed``, ``optional``, ``requested``, ``choice`` and ``version``).

    A tool the user did not choose (:func:`licensed_use`, T668): not ready, ``optional`` and ``not_requested`` true, ``requested`` false and
    one error, :func:`not_chosen_note`, whether it is installed or not and nothing else probed; the callers that run a default set of tools
    (``funsuite setup``) report it as such and do not fail. A tool the user chose is required: not installed, or an installed copy that
    :func:`installed_problems` finds wrong, is a failure naming ``funsuite setup``. Nothing is downloaded and nothing is repaired.
    """
    spec = _spec(tool)
    root = package_root(tool)
    use = licensed_use(tool, root)
    status: dict[str, Any] = {
        "name": spec.tool,
        "ready": True,
        "licensed": True,
        "installed": is_installed(tool, root),
        "optional": False,
        "requested": use.requested,
        "choice": use.basis,
        "version": None,
        "install_dir": str(root),
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    if not use.requested:
        status.update(ready=False, optional=True, not_requested=True)
        status["assets"]["package"] = False
        status["errors"].append(not_chosen_note(tool))
        return status
    if use.basis == BASIS_UNREADABLE:
        status.update(ready=False)
        status["assets"]["package"] = False
        status["errors"].append(
            f"{use.problem}. Run 'funsuite setup --licensed {spec.tool} --licensed-package {spec.tool}=<your copy>' (or '--licensed none') to record your choice again."
        )
        return status
    if not status["installed"] and use.basis == BASIS_CHOSEN:
        status.update(ready=False)
        status["assets"]["package"] = False
        status["errors"].append(
            f"{spec.label} was chosen at setup but is not installed in {root} (no {MANIFEST_NAME}): {install_hint(tool)}."
            f"{asset_root_hint(spec.tool)}"
        )
        return status
    problems = installed_problems(tool, root, deep=deep)
    status["assets"]["package"] = not problems
    status["version"] = package_version(tool, root)
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    return status


# ---------------------------------------------------------------------------------------------
# Installation (funsuite setup only)
# ---------------------------------------------------------------------------------------------


def _copy_and_hash(source: Path, target: Path) -> str:
    """Copy one file (bytes, then its times and mode) and return the sha256 of what was written."""
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with open(source, "rb") as reader, open(target, "wb") as writer:
        for chunk in iter(lambda: reader.read(_CHUNK), b""):
            digest.update(chunk)
            writer.write(chunk)
    shutil.copystat(source, target)
    return digest.hexdigest()


def _same_files(manifest: dict[str, Any] | None, records: list[dict[str, Any]]) -> bool:
    if manifest is None:
        return False
    installed = [
        (str(r.get("path")), r.get("size"), r.get("sha256")) for r in manifest.get("files", []) if isinstance(r, dict)
    ]
    return sorted(installed) == sorted((r["path"], r["size"], r["sha256"]) for r in records)


def _package_files(spec: LicensedPackage, source: Path) -> tuple[list[str], list[str], list[str]]:
    """``(files, excluded, licence files)`` of the package in ``source``, paths relative to ``source``. A package that is
    :attr:`~LicensedPackage.only_inner` is read from its inner directory alone: its archive extracts beside whatever else the user's
    directory holds, and none of that is the package's."""
    if not spec.only_inner:
        files, excluded = scan_files(source)
        return files, excluded, licence_files(source)
    inner = source / spec.inner_dir
    files, excluded = scan_files(inner)
    prefix = f"{spec.inner_dir}/"
    # T706: a licence the licensor sends apart from the archive (TargetP's ``targetp-2.0_license.txt``, emailed with the download link) is put by
    # the user beside the inner directory: the file there whose name holds ``licen`` and the tool's name belongs to the package.
    beside = beside_licence_files(spec, source)
    return (
        sorted([prefix + name for name in files] + beside),
        [prefix + name for name in excluded],
        sorted([prefix + name for name in licence_files(inner)] + beside),
    )


def beside_licence_files(spec: LicensedPackage, source: Path) -> list[str]:
    """The licence files of an :attr:`~LicensedPackage.only_inner` package that sit in ``source`` beside the inner directory (T706): a regular file
    whose name holds ``licen`` and the tool's id (``targetp-2.0_license.txt``, ``targetp-2.0_license_darwin.txt``), sorted. The names of other
    tools' licences in the same directory (``signalp-6.0_license.txt`` in ``~/Downloads``) do not hold the tool's id, so they are not taken."""
    return sorted(
        child.name
        for child in source.iterdir()
        if child.is_file()
        and not _excluded(child.name)
        and "licen" in child.name.lower()
        and spec.tool in child.name.lower()
        and child.name not in (MANIFEST_NAME, CHOICE_NAME)
    )


def licence_statement(spec: LicensedPackage, licences: Sequence[str]) -> dict[str, Any]:
    """What the manifest records of the licence when it is the user's to hold: the package's own licence files (their sha256 is in
    ``licence_files``), or, for a package that ships none (Phobius), that the user named it to ``funsuite setup`` and the terms the
    licensor states on its download page. FunSuite checks nothing of it."""
    return {
        "licence_files_in_package": list(licences),
        "stated_by": "the user, by naming this package to 'funsuite setup' (--licensed-package or FUNSUITE_<TOOL>_PACKAGE)",
        "terms": f"{spec.licensor} {spec.licence_terms}",
        "terms_url": spec.url,
        "verified": False,
    }


def release_record(spec: LicensedPackage, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The ``release`` entry of the manifest of a package whose release FunSuite's author has read (:class:`PackageRelease`): the archive
    and whether every file of ``records`` is identical to its member. Informational: a difference does not refuse the package."""
    assert spec.release is not None
    installed = {str(r["path"]): str(r["sha256"]) for r in records}
    expected = dict(spec.release.files)
    missing = sorted(set(expected) - set(installed))
    differing = sorted(name for name in expected if name in installed and installed[name] != expected[name])
    extra = sorted(set(installed) - set(expected))
    identical = not (missing or differing or extra)
    parts = [f"{len(differing)} file(s) differ ({', '.join(differing)})"] if differing else []
    parts += [f"{len(missing)} missing ({', '.join(missing)})"] if missing else []
    parts += [f"{len(extra)} not in the archive ({', '.join(extra)})"] if extra else []
    return {
        "archive": spec.release.archive,
        "archive_sha256": spec.release.archive_sha256,
        "archive_bytes": spec.release.archive_bytes,
        "read_on": spec.release.read_on,
        "files_checked": len(expected),
        "identical": identical,
        "differing": differing,
        "missing": missing,
        "not_in_archive": extra,
        "summary": "every file identical" if identical else "; ".join(parts),
    }


def install_package(
    tool: str,
    source: str | Path,
    root: Path | None = None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Install the user's copy of ``tool`` from ``source`` into its asset root; return the manifest.

    The source is checked (:func:`resolve_source`) and hashed. When the installed copy came from an
    identical package and is intact, nothing is copied. Otherwise every file is copied into a staging
    directory beside the root, verified against the source's sha256, the manifest is written, and the
    staging directory replaces the old copy. A root that holds files but no manifest was not made by
    ``funsuite setup`` and is never deleted: the installation stops and says so.
    """
    spec = _spec(tool)
    source = resolve_source(tool, source)
    root = (root or package_root(tool)).resolve()
    if root == source or source in root.parents or root in source.parents:
        raise LicensedPackageError(
            f"{spec.label}: the package {source} and the installation directory {root} overlap; give the "
            f"directory you extracted, not the installed copy ({asset_dir_variable(spec.tool)} names where "
            "setup installs)."
        )
    files, excluded, licence_candidates = _package_files(spec, source)
    say(f"{spec.label}: reading {len(files)} file(s) of {source} (sha256)...")
    records = file_records(source, files)
    current = read_manifest(root) if root.exists() else None
    if _same_files(current, records) and not installed_problems(tool, root):
        say(f"{spec.label}: {root} already holds this package (identical files): nothing copied.")
        return current or {}
    if root.exists() and current is None and any(child.name != CHOICE_NAME for child in root.iterdir()):
        raise LicensedPackageError(
            f"{spec.label}: {root} holds files but no {MANIFEST_NAME}, so it was not installed by "
            f"'funsuite setup' and is left alone; move it away (or point {asset_dir_variable(spec.tool)} "
            "at another directory) and run setup again."
        )
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = root.parent / f".{root.name}.partial-{os.getpid()}"
    old = root.parent / f".{root.name}.replaced-{os.getpid()}"
    for leftover in (staging, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    total = sum(record["size"] for record in records)
    say(f"{spec.label}: copying {len(files)} file(s), {total} bytes, into {root}...")
    try:
        for record in records:
            written = _copy_and_hash(source / record["path"], staging / record["path"])
            if written != record["sha256"]:
                raise LicensedPackageError(
                    f"{spec.label}: {record['path']} changed while it was copied (sha256 {written} after, "
                    f"{record['sha256']} before); nothing was installed."
                )
        licences = licence_candidates
        manifest: dict[str, Any] = {
            "format": MANIFEST_FORMAT,
            "tool": spec.tool,
            "label": spec.label,
            "version": package_version(tool, source),
            "source": str(source),
            "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "installed_by": f"funsuite setup (FunSuite-BGC-NP {FUNSUITE_VERSION})",
            "licence": f"{spec.label}: {spec.licensor} {spec.licence_terms} of the user ({spec.url}); never redistributed",
            "licence_files": [
                {"path": name, "sha256": next(r["sha256"] for r in records if r["path"] == name)}
                for name in licences
            ],
            "licence_statement": licence_statement(spec, licences),
            **({"release": release_record(spec, records)} if spec.release is not None else {}),
            "excluded": excluded,
            "total_bytes": total,
            "files": records,
        }
        (staging / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if (root / CHOICE_NAME).is_file():
            shutil.copy2(root / CHOICE_NAME, staging / CHOICE_NAME)  # the user's answer survives a new copy
        if root.exists():
            root.rename(old)
        staging.rename(root)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if old.exists() and not root.exists():
            old.rename(root)
        raise
    if old.exists():
        shutil.rmtree(old)
    if not licences:
        beside = (
            f" If the licensor sent its licence apart from the archive, put that file beside {spec.inner_dir}/ in {source} (a name that holds "
            f"'licen' and '{spec.tool}') and run setup again: it is then copied and recorded."
            if spec.only_inner
            else ""
        )
        say(
            f"{spec.label}: no licence file in the package {source}; the manifest records none and records instead that you "
            "named this package to setup, which states that you hold the licence (FunSuite verifies nothing of it; the licence "
            f"is yours to hold: FunSuite only uses the copy you installed).{beside}"
        )
    release = manifest.get("release")
    if release is not None:
        archive = f"{release['archive']} (sha256 {release['archive_sha256'][:12]}...)"
        say(
            f"{spec.label}: every file is identical to the one in {archive}."
            if release["identical"]
            else f"{spec.label}: differs from {archive}: {release['summary']}."
        )
    say(f"{spec.label} (the package states version {manifest['version']}) installed in {root} ({MANIFEST_NAME} written).")
    return manifest


def install_or_verify(
    tool: str,
    source: str | Path | None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Setup's step for a licensed package: install from ``source`` when given (option or variable),
    else verify the copy already installed. Raises :class:`LicensedPackageError` when there is neither
    (``funsuite setup`` stops before it gets here for a tool the user chose and gave no files for)."""
    spec = _spec(tool)
    if source is not None:
        return install_package(tool, source, say=say)
    root = package_root(tool)
    problems = installed_problems(tool, root)
    if problems:
        raise LicensedPackageError("\n".join(problems))
    say(f"{spec.label} already installed in {root} (version {package_version(tool, root)}); no package given, nothing copied.")
    return read_manifest(root) or {}


def _spec(tool: str) -> LicensedPackage:
    try:
        return PACKAGES[tool.lower().strip()]
    except KeyError:
        raise ValueError(f"{tool!r} is not a licensed tool: {', '.join(PACKAGES)}") from None
