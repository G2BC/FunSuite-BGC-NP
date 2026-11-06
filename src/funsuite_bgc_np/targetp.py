"""TargetP 2.0 from the user's own licensed copy (board decision 79, T681; the licensed-package mechanism is T293's and T668's).

TargetP 2.0 (Almagro Armenteros JJ, Salvatore M, Emanuelsson O, Winther O, von Heijne G, Elofsson A, Nielsen H. *Detecting sequence
signals in targeting peptides using deep learning.* Life Sci Alliance 2019;2(5):e201900429, doi:10.26508/lsa.201900429; DTU Health
Tech, https://services.healthtech.dtu.dk/services/TargetP-2.0/) says, for each protein, whether it has an N-terminal presequence: a
signal peptide (``SP``), a mitochondrial transit peptide (``mTP``) or none (``noTP``; the plant version also calls chloroplast and
thylakoid-lumen transit peptides, which FunSuite never asks for: ``-org non-pl``), and where the presequence is cleaved. In the only
head-to-head evaluation of secretion callers against experimentally confirmed fungal effectors its signal-peptide recall was the
highest (92 %, Jones et al. 2021, *Sci. Rep.*, doi:10.1038/s41598-021-99363-0: ``effector_review.md`` §3.1), and it separates a
mitochondrial presequence from a signal peptide, which SignalP 6 does not.

**Licence.** DTU's academic one, the same as SignalP 6's: "personal and internal research use at one Site", the program may not be given to
third parties or sublicensed, its source may not be modified without DTU's written consent, no commercialization, no publication of benchmark
results to third parties without written consent (the download page, read 2026-11-04: the link and the licence are emailed to an academic
address). The GitHub repository the service page links (CC BY-NC-SA) holds the code for training and testing the network, not the
distributed program. FunSuite therefore never ships, vendors or downloads it: ``funsuite setup --licensed targetp --licensed-package
targetp=<dir>`` installs the copy the user extracted (:mod:`funsuite_bgc_np.licensed_tools`, where the layout is
described) into ``third_party/targetp`` (``FUNSUITE_TARGETP_DIR``), and TargetP is the user's choice at setup (T668): not chosen, it is "not
chosen at setup" and nothing runs it or checks it; chosen, a missing or broken copy fails the pre-flight naming ``funsuite setup``.

**What FunSuite ran and read, and what it did not (2026-11-04).** No copy of TargetP was available when this module was written, so nothing
here was read from the program or its README. The command line and the output are what independent users of the program document, read from
their code: ``targetp -fasta <file> -org non-pl -format short -tmp <dir> -prefix <prefix>`` writes ``<prefix>_summary.targetp2``
(Predector's ``batch_scripts/targetp_non_plant.sh``, the Fungi_BFD ``TARGETP`` module, a Galaxy wrapper); ``-version`` prints a text that
holds the version (Predector's ``get_targetp2_version``: it accepts exit status 0 or 1); and a summary is tab-separated with ``#`` lines and the columns
``ID, Prediction, <three probabilities>, CS Position`` as DTU's own precomputed proteome predictions
(``.../TargetP-2.0/predictions/*_summary.targetp2.gz``) write them. The reader below takes the probability columns by the header, accepts both
spellings of the labels the two sources use (``OTHER`` / ``noTP``, ``MT`` / ``mTP``) and **refuses anything it does not recognise** (a header or a
label that is neither, a protein with no answer, an answer for a protein not sent, a protein answered twice) instead of reading around it. The user's Linux copy, run on
2026-11-05 (``docs/bgc_annotate.md`` §14.12), writes ``noTP`` / ``SP`` / ``mTP`` under the header ``# ID<TAB>Prediction<TAB>noTP<TAB>SP<TAB>mTP<TAB>CS Position``,
answers every sequence it is given (an 8-residue peptide as a probable fragment, a terminal ``*`` as if absent) and prints
``TargetP version 2.0 Linux x86_64`` for ``-version`` with exit status 1, in the container too (``docker run`` returns the program's status); the Darwin
build cannot load on macOS 27.2 (T706).

**How it runs on each host (T706, board decision 80).** FunSuite runs the user's **Linux x86-64** build, the one DTU's Linux archive extracts: *natively*
on a Linux x86-64 host (the program is started by its path, as before), and *in a container* everywhere else (macOS, Apple silicon included). DTU's
Darwin build is refused (:data:`~funsuite_bgc_np.licensed_tools.TARGETP_DARWIN_BUILD_WHY`: it does not load on a current macOS, and the licence forbids
modifying it). The container is a public base image pinned by digest (:data:`TARGETP_IMAGE_REFERENCE`) that ``funsuite setup`` pulls, never a run, and
that holds none of TargetP: the installed ``targetp-2.0/`` is mounted read-only into a ``--network none`` container (DTU's licence forbids giving the
program to third parties, and an image built from it would be one more copy), with the chunk's scratch directory mounted for the FASTA and the output.
The engine layer is InterProScan's (:mod:`funsuite_bgc_np.interproscan`: which engines answer, the pinned digests, the engine's architecture), not a second
one. **The pre-flight loads the program** (:func:`load_check`): ``targetp -version``, natively or in the container, once per pre-flight and never per chunk;
only exit status 0 or 1 with the ``TargetP version 2.0`` text passes, and a loader error, a signal or no text fails it naming the cause.

**Where it runs.** In BGC Annotate's ``localization`` annotator, beside SignalP 6, DeepTMHMM2, Phobius and DeepLoc 2.1: one process per runner
chunk, on the BGC proteins, its summary kept unchanged beside the chunk. Its rows are ``signal_peptide`` rows for the proteins it calls ``SP``; the
secretion class (:mod:`~funsuite_bgc_np.bgc_annotate.reconcile`) reads them as a second opinion beside SignalP 6.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import interproscan, licensed_tools
from .consolidation.models import upstream_method
from .defaults import THREAD_ENV_VARS, resolve_cpus, thread_environment
from .interproscan_native import native_platform_problem
from .licensed_tools import TARGETP, package_health
from .reporting import TimeLimit, ToolTimeoutError, run_installation, run_process

#: The ``tool`` of TargetP's rows and tool run, the version FunSuite wraps and the method its rows carry (``upstream:targetp@2.0``).
TARGETP_TOOL = "TargetP"
TARGETP_VERSION = "2.0"
TARGETP_METHOD = upstream_method("targetp", TARGETP_VERSION)
#: The organism group FunSuite asks for: fungi are non-plant (the plant version also looks for chloroplast and thylakoid-lumen transit peptides).
TARGETP_ORGANISM = "non-pl"
#: The output format: one line per sequence, no graphics.
TARGETP_FORMAT = "short"
#: The program, relative to the installed root (``licensed_tools.TARGETP.required``), and the suffix of the summary it writes after ``-prefix``.
TARGETP_PROGRAM = "targetp-2.0/bin/targetp"
SUMMARY_SUFFIX = "_summary.targetp2"
#: The version of this module's reading of the summary and of the rows made from it: it is in the cache key of ``localization``.
TARGETP_ROWS_VERSION = "1"

#: The two routes (T706, board decision 80): the Linux build started by its path on a Linux x86-64 host, and the same build in a linux/amd64 container
#: anywhere else. The route is in the run's record, not in the cache key: the build is the same file and the container only supplies a Linux userland
#: (DTU's own example reproduces byte for byte in the container, ``docs/bgc_annotate.md`` §14.12 item 12).
ROUTE_NATIVE = "native"
ROUTE_CONTAINER = "container"
#: The public base image of the container route, pinned by the digest of its multi-platform index (read on Docker Hub 2026-11-05: the linux/amd64
#: manifest is 29.8 MB; ``debian:12-slim`` at 28 MB and ``gcr.io/distroless/cc-debian12`` at 9 MB ran DTU's example identically and were not chosen:
#: one registry, the image the first measurement used, and InterProScan's helpers work on it unchanged). It holds none of TargetP. ``funsuite setup``
#: pulls it by this reference (``--platform linux/amd64``); a run never pulls, and the pre-flight refuses a host that does not hold it.
TARGETP_IMAGE = "ubuntu:22.04"
TARGETP_IMAGE_DIGEST = "sha256:076e7bf82319619f28dd0aa9c02ab34b055ad37100395b4f49a2ffba04fb5e11"
TARGETP_IMAGE_REFERENCE = f"{TARGETP_IMAGE.split(':', 1)[0]}@{TARGETP_IMAGE_DIGEST}"
TARGETP_IMAGE_PLATFORM = interproscan.INTERPROSCAN_IMAGE_PLATFORM
#: The engines the route runs on, in the order they are tried (Docker and Podman: they share the command line used here; Apptainer and SingularityCE
#: would need the image as a file and are not used).
TARGETP_CONTAINER_ENGINES: tuple[str, ...] = tuple(
    engine for engine in interproscan.INTERPROSCAN_CONTAINER_ENGINES if engine in ("docker", "podman")
)
#: Where the container sees the installed ``targetp-2.0/`` (read-only) and the chunk's scratch directory (FASTA in, summary out).
CONTAINER_PACKAGE_DIR = "/pkg/targetp-2.0"
CONTAINER_WORK_DIR = "/work"
#: What ``targetp -version`` must print and the exit statuses it may end with (Predector's ``get_targetp2_version`` accepts 0 and 1; the user's Linux copy
#: prints ``TargetP version 2.0 Linux x86_64`` and exits 1).
VERSION_TEXT = re.compile(r"\btargetp\s+version\s+2\.0\b", re.IGNORECASE)
VERSION_EXIT_STATUSES: tuple[int, ...] = (0, 1)
#: The file a chunk keeps beside TargetP's summary: the route that made it (``localization`` reads them to say how many chunks ran each way).
RUN_RECORD_NAME = "targetp_run.json"

#: The three classes a non-plant summary can call, under the names FunSuite uses, and the labels each source of the format spells them with
#: (the precomputed proteomes of DTU's page write ``OTHER`` / ``SP`` / ``MT``; Predector's reader accepts ``OTHER`` / ``noTP`` / ``SP`` / ``mTP``).
NO_PRESEQUENCE = "noTP"
SIGNAL_PEPTIDE_CALL = "SP"
MITOCHONDRIAL_CALL = "mTP"
CALLS: tuple[str, ...] = (NO_PRESEQUENCE, SIGNAL_PEPTIDE_CALL, MITOCHONDRIAL_CALL)
LABELS: Mapping[str, str] = {
    "OTHER": NO_PRESEQUENCE,
    "noTP": NO_PRESEQUENCE,
    "SP": SIGNAL_PEPTIDE_CALL,
    "MT": MITOCHONDRIAL_CALL,
    "mTP": MITOCHONDRIAL_CALL,
}
#: The header cells of a non-plant summary's probability columns, by the name FunSuite uses for the class they give.
PROBABILITY_COLUMNS: Mapping[str, str] = LABELS
#: What the first cells of the header line say (``# ID  Prediction ...``) and the last (``CS Position``).
ID_COLUMN = "ID"
PREDICTION_COLUMN = "Prediction"
CLEAVAGE_COLUMN = "CS Position"

#: The cleavage-site cell: ``CS pos: 23-24. VLA-VT. Pr: 0.6430`` (the residues on either side of the cut, then the probability of the site) or
#: ``CS pos: ?. Probable protein fragment`` (no site: the sequence has no start of its own).
_CLEAVAGE = re.compile(r"CS\s+pos:\s*(?P<left>\d+)-(?P<right>\d+)\.\s*(?P<motif>[A-Za-z]+-[A-Za-z]+)\.\s*Pr:\s*(?P<prob>[-+]?\d*\.?\d+)")
_FRAGMENT = re.compile(r"Probable protein fragment", re.IGNORECASE)


class TargetPError(RuntimeError):
    """TargetP could not be run, or its answer cannot be used."""


class TargetPFormatError(TargetPError):
    """The summary is not a non-plant summary of the layout this module reads (the message names the line)."""


@dataclass(frozen=True)
class Cleavage:
    """TargetP's cleavage site: the presequence is residues 1 to ``left`` (1-based inclusive), the mature protein starts at ``right``; ``motif`` is the
    residues on either side of the cut as TargetP writes them and ``probability`` the site's probability."""

    left: int
    right: int
    motif: str
    probability: float


@dataclass(frozen=True)
class TargetPCall:
    """TargetP's answer for one protein: ``prediction`` (one of :data:`CALLS`), the probability of each class, the cleavage site (``None``:
    none, or a protein fragment) and the cell as written. ``fragment`` is true when TargetP says the sequence is probably a protein fragment."""

    protein: str
    prediction: str
    probabilities: Mapping[str, float]
    cleavage: Cleavage | None
    cleavage_text: str
    fragment: bool = False
    label: str = ""

    @property
    def probability(self) -> float:
        """The probability of the class TargetP called."""
        return self.probabilities[self.prediction]


@dataclass(frozen=True)
class TargetPRoute:
    """How TargetP runs on this host (T706): ``kind`` is :data:`ROUTE_NATIVE` or :data:`ROUTE_CONTAINER`. A container route names the ``engine`` that
    answered and holds the pinned ``image`` (reference and digest), the ``platform`` asked for (always ``linux/amd64``), the ``engine_architecture`` the
    engine reports and whether the image therefore runs ``emulated`` (``None``: the engine reported no architecture); a native route names the host's
    architecture and ``emulated`` false. ``engine_cpus`` is the CPUs the engine reports (a ``--cpus`` above it is refused by the engine, so the
    command is clamped to it)."""

    kind: str
    engine: str | None = None
    image: str | None = None
    image_digest: str | None = None
    platform: str | None = None
    engine_architecture: str | None = None
    emulated: bool | None = None
    engine_cpus: int | None = None

    @property
    def is_container(self) -> bool:
        return self.kind == ROUTE_CONTAINER

    def record(self) -> dict[str, Any]:
        """The route as the run's record states it (JSON-safe)."""
        return asdict(self)

    @classmethod
    def from_record(cls, record: Mapping[str, Any] | None) -> TargetPRoute:
        """The route a :meth:`record` described (``None`` or an empty record: native)."""
        known = {name: record[name] for name in cls.__dataclass_fields__ if record and name in record}
        return cls(**{"kind": ROUTE_NATIVE, **known})

    @property
    def words(self) -> str:
        """The route in one phrase for the log: ``native`` or ``container (docker, ubuntu@sha256:076e7bf82319..., emulated)``."""
        if not self.is_container:
            return "native (Linux x86-64, no container)"
        emulated = {True: "emulated", False: "not emulated", None: "emulation not reported"}[self.emulated]
        return f"container ({self.engine}, {self.platform}, {(self.image or '')[:27]}..., {self.engine_architecture or 'architecture not reported'} engine, {emulated})"


@dataclass
class TargetPRun:
    """One TargetP process: the command, its summary text as written, and the console it printed; ``route`` is how it ran."""

    command: tuple[str, ...]
    summary: str
    console: str = ""
    calls: list[TargetPCall] = field(default_factory=list)
    route: TargetPRoute = field(default_factory=lambda: TargetPRoute(ROUTE_NATIVE))


# ---------------------------------------------------------------------------------------------
# Locations and pre-flight
# ---------------------------------------------------------------------------------------------


def targetp_root() -> Path:
    """The installed copy (``FUNSUITE_TARGETP_DIR`` or ``third_party/targetp``): the root that holds the manifest and ``targetp-2.0/``."""
    return licensed_tools.package_root(TARGETP.tool)


def targetp_program(root: Path | None = None) -> Path:
    """The program of the installed copy (``<root>/targetp-2.0/bin/targetp``), run by that path."""
    return (root or targetp_root()) / TARGETP_PROGRAM


def check_targetp_health(*, deep: bool = False, load: bool = True) -> dict[str, Any]:
    """Health record of ``targetp`` (the ``check_tool_health`` shape plus the licensed fields).

    A tool the user did not choose at setup (T668): ``optional`` and "not chosen at setup", nothing else probed; one the user chose that is not
    installed is a failure naming ``funsuite setup``. Installed: the manifest, the layout (``bin/targetp``, executable, and not the macOS build), the
    size of every file the manifest lists, and with ``deep`` (``funsuite setup``, ``--check-only``) every sha256. **Then the program is loaded**
    (T706, ``load``: :func:`load_check`): ``targetp -version`` natively on a Linux x86-64 host and in the pinned container elsewhere, accepted only with
    exit status 0 or 1 and the ``TargetP version 2.0`` text; the answer is ``load_check`` and the route ``route`` of the record, and a program
    that cannot load, or a host with no engine or no pulled image, makes the record not ready and names the cause and ``funsuite setup``. Nothing is
    downloaded; the one process is the version probe, once per call.
    """
    status = package_health(TARGETP.tool, deep=deep)
    if status["installed"] and not status["optional"]:
        status["assets"]["program"] = targetp_program().is_file()
    if load and status["ready"] and status["assets"].get("program"):
        check = load_check(targetp_program())
        status["load_check"] = check
        status["route"] = check["route"]
        if not check["ok"]:
            status["ready"] = False
            status["errors"].append(f"TargetP 2.0 cannot run on this host: {check['problem']}. {SETUP_AGAIN}")
    return status


#: What a failed load check tells the user to do (setup installs the Linux build and, on a host that runs it in a container, pulls the pinned image).
SETUP_AGAIN = (
    "Run 'funsuite setup --tools targetp --licensed-package targetp=<the directory that holds the Linux build's targetp-2.0/>' "
    "(nothing is installed or pulled at run time)"
)


# ---------------------------------------------------------------------------------------------
# The summary
# ---------------------------------------------------------------------------------------------


def _line_error(number: int, line: str, why: str) -> TargetPFormatError:
    return TargetPFormatError(f"line {number} of TargetP's summary {why}: {line[:160]!r}")


def _columns(header: str) -> tuple[str, ...]:
    return tuple(cell.strip() for cell in header.lstrip("#").strip().split("\t"))


def _probability_order(columns: Sequence[str]) -> list[str]:
    """The classes of the probability columns of a header line, in the order they appear, or a ``TargetPFormatError``."""
    if len(columns) < 6 or columns[0] != ID_COLUMN or columns[1] != PREDICTION_COLUMN or columns[-1] != CLEAVAGE_COLUMN:
        raise TargetPFormatError(
            f"TargetP's header line is {list(columns)}: expected '{ID_COLUMN}', '{PREDICTION_COLUMN}', the three probabilities of a non-plant "
            f"summary and '{CLEAVAGE_COLUMN}' (a plant summary has two more probabilities and was not asked for: -org {TARGETP_ORGANISM})"
        )
    order = []
    for cell in columns[2:-1]:
        if cell not in PROBABILITY_COLUMNS:
            raise TargetPFormatError(f"TargetP's header names the probability column {cell!r}, which is none of {sorted(PROBABILITY_COLUMNS)}")
        order.append(PROBABILITY_COLUMNS[cell])
    if sorted(order) != sorted(CALLS):
        raise TargetPFormatError(f"TargetP's header gives the classes {order}, expected exactly {list(CALLS)}")
    return order


def _cleavage(text: str) -> tuple[Cleavage | None, bool]:
    """The cell ``CS Position`` as a cleavage site (``None``: empty), and whether it says the sequence is probably a protein fragment."""
    text = text.strip()
    if not text:
        return None, False
    if _FRAGMENT.search(text):
        return None, True
    found = _CLEAVAGE.search(text)
    if found is None:
        raise TargetPFormatError(f"TargetP's cleavage-site cell is neither empty, a site nor a protein-fragment note: {text[:120]!r}")
    return Cleavage(int(found["left"]), int(found["right"]), found["motif"], float(found["prob"])), False


def parse_summary(text: str, expected: Sequence[str]) -> list[TargetPCall]:
    """One :class:`TargetPCall` per protein of ``expected`` (the ids sent, in that order) from a non-plant ``*_summary.targetp2`` text.

    The header line (``# ID  Prediction ...``) decides the order of the probability columns. A protein TargetP wrote the cleavage cell of
    with tabs inside it (DTU's own proteome files do) is read by joining the cells after the fifth with a space. Anything unexpected is a
    :class:`TargetPFormatError`: a missing or unrecognised header, a label that is none of :data:`LABELS`, a probability that is not a number, a
    protein answered twice, a protein sent and not answered, or an answer for a protein not sent."""
    order: list[str] | None = None
    by_id: dict[str, TargetPCall] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        if line.startswith("#"):
            columns = _columns(line)
            if columns and columns[0] == ID_COLUMN:
                order = _probability_order(columns)
            continue  # '# TargetP-2.0   Organism: Non-Plant   Timestamp: ...'
        if order is None:
            raise _line_error(number, line, "comes before the header line ('# ID  Prediction ...')")
        cells = line.split("\t")
        if len(cells) < 5:
            raise _line_error(number, line, f"has {len(cells)} cells, expected at least 5")
        protein, label = cells[0].strip(), cells[1].strip()
        if label not in LABELS:
            raise _line_error(number, line, f"calls {label!r}, which is none of {sorted(LABELS)}")
        try:
            numbers = [float(cell) for cell in cells[2:5]]
        except ValueError:
            raise _line_error(number, line, "has a probability that is not a number") from None
        probabilities = dict(zip(order, numbers, strict=True))
        cleavage_text = " ".join(cell.strip() for cell in cells[5:] if cell.strip())
        cleavage, fragment = _cleavage(cleavage_text)
        if protein in by_id:
            raise _line_error(number, line, "answers a protein a second time")
        by_id[protein] = TargetPCall(protein, LABELS[label], probabilities, cleavage, cleavage_text, fragment, label)
    if order is None:
        raise TargetPFormatError("TargetP's summary has no header line ('# ID  Prediction ...'): it is not a summary of this layout")
    wanted = list(expected)
    missing = [name for name in wanted if name not in by_id]
    extra = sorted(set(by_id) - set(wanted))
    if missing or extra:
        raise TargetPFormatError(
            f"TargetP answered {len(by_id)} protein(s) for the {len(wanted)} sent (no answer for {missing[:5]}{'...' if len(missing) > 5 else ''}; "
            f"answers for proteins not sent: {extra[:5]}{'...' if len(extra) > 5 else ''})"
        )
    return [by_id[name] for name in wanted]


def count_calls(calls: Sequence[TargetPCall]) -> dict[str, int]:
    """How many proteins TargetP called each class (:data:`CALLS`), every class present."""
    return {name: sum(1 for call in calls if call.prediction == name) for name in CALLS}


# ---------------------------------------------------------------------------------------------
# The route: natively, or in a pinned container
# ---------------------------------------------------------------------------------------------


def host_route() -> str:
    """:data:`ROUTE_NATIVE` on a Linux x86-64 host (the Linux build runs there as it is), else :data:`ROUTE_CONTAINER` (macOS, Apple silicon included)."""
    return ROUTE_CONTAINER if native_platform_problem() is not None else ROUTE_NATIVE


def container_route(engine: str) -> TargetPRoute:
    """The container route on ``engine``: the pinned image, ``linux/amd64`` asked for, and whether the engine's own architecture makes it emulated
    (what ``docker info`` / ``podman info`` report, never guessed from the host)."""
    architecture = interproscan.engine_architecture(engine)
    return TargetPRoute(
        ROUTE_CONTAINER,
        engine=engine,
        image=TARGETP_IMAGE_REFERENCE,
        image_digest=TARGETP_IMAGE_DIGEST,
        platform=TARGETP_IMAGE_PLATFORM,
        engine_architecture=architecture,
        emulated=None if architecture is None else architecture != TARGETP_IMAGE_PLATFORM.rsplit("/", 1)[-1],
        engine_cpus=interproscan.engine_cpus(engine),
    )


def native_route() -> TargetPRoute:
    """The native route: the host's architecture, nothing emulated (:func:`~funsuite_bgc_np.interproscan.native_emulation_record`)."""
    facts = interproscan.native_emulation_record()
    return TargetPRoute(ROUTE_NATIVE, engine_architecture=facts["engine_architecture"], emulated=facts["emulated"])


def image_held_by(engine: str) -> bool:
    """True when ``engine`` holds the pinned image at its digest, locally (``image inspect``; nothing is pulled)."""
    return TARGETP_IMAGE_DIGEST in (interproscan.image_digests(engine, TARGETP_IMAGE_REFERENCE) or [])


def resolve_route() -> TargetPRoute:
    """The route this host runs TargetP on, or a :class:`TargetPError` that names why it cannot.

    Native on a Linux x86-64 host. Elsewhere the first engine of :data:`TARGETP_CONTAINER_ENGINES` that answers (InterProScan's probe) **and already
    holds the pinned image**: a run never pulls. No engine answering, or an engine without the image, is the error, with the remedy for the engine."""
    if host_route() == ROUTE_NATIVE:
        return native_route()
    problems: dict[str, str] = {}
    for engine in TARGETP_CONTAINER_ENGINES:
        problem = interproscan.container_engine_problem(engine)
        if problem is not None:
            problems[engine] = problem
        elif image_held_by(engine):
            return container_route(engine)
        else:
            problems[engine] = f"it does not hold the pinned image {TARGETP_IMAGE_REFERENCE}"
    remedy = interproscan.container_engine_remedy(TARGETP_CONTAINER_ENGINES[0])
    raise TargetPError(
        f"TargetP 2.0's Linux build runs in a {TARGETP_IMAGE_PLATFORM} container on this host ({sys.platform}), and no container engine is ready: "
        + "; ".join(f"{engine}: {problem}" for engine, problem in problems.items())
        + f". To fix it, {remedy}, then run 'funsuite setup --tools targetp' (it pulls the image; a run never pulls)"
    )


def container_command(
    route: TargetPRoute, *, package_dir: Path | str, work_dir: Path | str | None, name: str, cpus: int | str, arguments: Sequence[str]
) -> list[str]:
    """The container engine's command for one TargetP process (T706): ``--rm --init`` (no zombie, no leftover), ``--network none``, the platform, the CPU
    limit and the library thread pools, a read-only root with a scratch ``/tmp``, no capability and no privilege gain, the installed ``targetp-2.0/``
    mounted read-only and, when the process writes (``work_dir``), the chunk's scratch directory read-write; Docker runs as the caller's user so the
    files it writes are theirs (rootless Podman maps root to the caller already). The program is the image's only command: ``arguments`` follow it."""
    assert route.engine and route.image, "a container route names its engine and image"
    if isinstance(cpus, int) and route.engine_cpus:
        cpus = min(cpus, route.engine_cpus)
    command = [
        route.engine, "run", "--rm", "--init", "--name", name, "--platform", route.platform or TARGETP_IMAGE_PLATFORM,
        "--network", "none", "--cpus", str(cpus), "--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
    ]  # fmt: skip
    if route.engine == "docker" and hasattr(os, "getuid"):
        command += ["--user", f"{os.getuid()}:{os.getgid()}"]
    for variable in THREAD_ENV_VARS:
        command += ["-e", f"{variable}={cpus}"]
    command += ["-v", f"{package_dir}:{CONTAINER_PACKAGE_DIR}:ro"]
    if work_dir is not None:
        command += ["-v", f"{work_dir}:{CONTAINER_WORK_DIR}"]
    command += [interproscan.engine_image_reference(route.engine, route.image), f"{CONTAINER_PACKAGE_DIR}/bin/{TARGETP_PROGRAM.rsplit('/', 1)[-1]}", *arguments]
    return command


def container_name() -> str:
    """A name for one container, so a process that is stopped can be removed by name (``docker run --rm`` does not outlive a killed client)."""
    return f"funsuite-targetp-{os.getpid()}-{uuid.uuid4().hex[:8]}"


def remove_container(engine: str, name: str) -> None:
    """Remove the container ``name`` if it still exists (a run past its limit, or killed): best effort, bounded, never raises."""
    try:
        subprocess.run([engine, "rm", "-f", name], capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass


def command_words(route: TargetPRoute) -> tuple[str, ...]:
    """The command of a TargetP process as the tool run records it, with placeholders for what changes per chunk."""
    arguments = targetp_arguments("<chunk>", "<prefix>", "<tmp>")
    if not route.is_container:
        return ("<targetp>/targetp-2.0/bin/targetp", *arguments)
    command = container_command(
        route, package_dir="<targetp>/targetp-2.0", work_dir="<scratch>", name="<container>", cpus="<cpus>", arguments=arguments
    )
    if "--user" in command:  # the caller's ids are not part of what the run did
        command[command.index("--user") + 1] = "<uid>:<gid>"
    return tuple(command)


# ---------------------------------------------------------------------------------------------
# Running it
# ---------------------------------------------------------------------------------------------


def fasta_text(proteins: Sequence[tuple[str, str]]) -> str:
    """``(id, sequence)`` pairs as FASTA: the id alone on the header line (TargetP names a protein by it), the sequence on one line, a terminal ``*`` dropped."""
    return "".join(f">{name}\n{sequence.rstrip('*')}\n" for name, sequence in proteins)


def targetp_arguments(fasta: Path | str, prefix: Path | str, tmp: Path | str) -> list[str]:
    """The arguments of one run: the options the documented users pass (``-fasta -org -format -tmp -prefix``) and no other."""
    return ["-fasta", str(fasta), "-org", TARGETP_ORGANISM, "-format", TARGETP_FORMAT, "-tmp", str(tmp), "-prefix", str(prefix)]


def command_for(program: Path, fasta: Path, prefix: Path, tmp: Path) -> list[str]:
    """The command of one native run: the program by its path, then :func:`targetp_arguments`."""
    return [str(program), *targetp_arguments(fasta, prefix, tmp)]


def exit_cause(returncode: int | None, route: TargetPRoute | None = None) -> str:
    """What an exit status means beyond its number, for the message (``""`` when there is nothing to add): a signal (Python's ``-n``, or the shell's
    ``128 + n`` that a container engine and a launcher pass on: 134 is an abort, 137 a kill, 139 a segmentation fault) and, in a container, the engine's
    own statuses (125 the engine failed, 126 the command cannot be invoked, 127 it was not found)."""
    if returncode is None:
        return ""
    number = -returncode if returncode < 0 else (returncode - 128 if 128 < returncode < 160 else None)
    if number is not None:
        try:
            return f" (signal {number}, {signal.Signals(number).name})"
        except ValueError:
            return f" (signal {number})"
    if route is not None and route.is_container and returncode in (125, 126, 127):
        return f" ({route.engine} reports {'the engine failed' if returncode == 125 else 'the command cannot be invoked' if returncode == 126 else 'the command was not found'})"
    return ""


def run_targetp(
    proteins: Sequence[tuple[str, str]],
    *,
    program: Path,
    limit: TimeLimit,
    cpus: int | None = None,
    log: Any = None,
    route: TargetPRoute | None = None,
) -> TargetPRun:
    """Run TargetP once on ``proteins`` (``(id, sequence)``) and read its summary against them.

    ``route`` (``None``: native) is how the program starts: by its path, or in the pinned container with the installed ``targetp-2.0/`` mounted
    read-only (:func:`container_command`). The input FASTA, ``-tmp`` and ``-prefix`` are in a scratch directory (removed with it; mounted at
    :data:`CONTAINER_WORK_DIR` in a container), the process runs through :func:`~funsuite_bgc_np.reporting.run_process` under ``limit``, and ``cpus`` sets
    the library thread pools (and the container's CPU limit). A non-zero exit, a run past its limit (its container is then removed), a missing summary or
    a summary that does not match what was sent is a :class:`TargetPError` carrying what the program printed. The summary text is returned as written
    (the caller keeps it beside the chunk)."""
    if not proteins:
        raise TargetPError("no protein sequence to run TargetP on")
    if not program.is_file():
        raise TargetPError(f"TargetP's program {program} does not exist: run 'funsuite setup --tools targetp --licensed-package targetp=<your copy>' (nothing is installed at run time)")
    route = route or TargetPRoute(ROUTE_NATIVE)
    count = resolve_cpus(cpus)
    with tempfile.TemporaryDirectory(prefix="funsuite_targetp_") as scratch_name:
        scratch = Path(scratch_name).resolve()
        fasta = scratch / "proteins.fasta"
        fasta.write_text(fasta_text(proteins), encoding="utf-8")
        tmp = scratch / "tmp"
        tmp.mkdir()
        prefix = scratch / "targetp"
        name = container_name()
        if route.is_container:
            work = {part.name: f"{CONTAINER_WORK_DIR}/{part.name}" for part in (fasta, prefix, tmp)}
            arguments = targetp_arguments(work[fasta.name], work[prefix.name], work[tmp.name])
            command = container_command(
                route, package_dir=program.parents[1].resolve(), work_dir=scratch, name=name, cpus=count, arguments=arguments
            )
        else:
            arguments = targetp_arguments(fasta, prefix, tmp)
            command = [str(program), *arguments]
        if log is not None:
            log(f"TargetP 2.0 ({route.words}): {len(proteins)} protein(s), {' '.join(arguments)}")
        try:
            result = run_process(
                command, limit=limit, capture_output=True, text=True, cwd=str(scratch), env=thread_environment(count, base=dict(os.environ))
            )
        except OSError as exc:
            raise TargetPError(f"cannot run {program}{' in the container' if route.is_container else ''}: {exc}") from exc
        except BaseException:
            if route.is_container and route.engine:
                remove_container(route.engine, name)
            raise
        console = "\n".join(part for part in (result.stdout, result.stderr) if part and part.strip()).strip()
        tail = "\n".join(console.splitlines()[-15:])
        where = f"TargetP in the {route.engine} container" if route.is_container else program.name
        if result.returncode != 0:
            raise TargetPError(f"{where} exited with {result.returncode}{exit_cause(result.returncode, route)}" + (f":\n{tail}" if tail else " and printed nothing"))
        summary_path = Path(f"{prefix}{SUMMARY_SUFFIX}")
        if not summary_path.is_file():
            raise TargetPError(f"{where} wrote no {summary_path.name} (exit status 0)" + (f"; it printed:\n{tail}" if tail else ""))
        text = summary_path.read_text(encoding="utf-8", errors="replace")
        calls = parse_summary(text, [name for name, _ in proteins])
    return TargetPRun(tuple(command), text, console, calls, route)


def probe_version(program: Path, *, limit: TimeLimit, route: TargetPRoute | None = None) -> dict[str, Any]:
    """What ``targetp -version`` prints, natively or (``route``) in the container: ``{"text", "returncode", "problem"}`` and nothing decided here
    (:func:`load_check` judges it). A program that cannot be started, or a run past its limit, is recorded with the reason, not raised."""
    route = route or TargetPRoute(ROUTE_NATIVE)
    name = container_name()
    if route.is_container:
        command = container_command(route, package_dir=program.parents[1].resolve(), work_dir=None, name=name, cpus=1, arguments=["-version"])
    else:
        command = [str(program), "-version"]
    try:
        result = run_process(command, limit=limit, capture_output=True, text=True)
    except (OSError, ToolTimeoutError) as exc:
        if route.is_container and route.engine:
            remove_container(route.engine, name)
        return {"text": None, "returncode": None, "problem": f"{type(exc).__name__}: {exc}"}
    text = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part and part.strip())
    return {"text": text or None, "returncode": result.returncode, "problem": None}


def version_problem(record: Mapping[str, Any], route: TargetPRoute) -> str | None:
    """Why a :func:`probe_version` record is not a TargetP that loaded, or ``None``: it must have started, ended with a status of
    :data:`VERSION_EXIT_STATUSES` and printed the :data:`VERSION_TEXT`. The message carries what the program or the loader printed."""
    where = f"in the {route.engine} container" if route.is_container else "natively"
    text = str(record.get("text") or "")
    tail = "\n".join(text.splitlines()[-6:])
    if record.get("problem"):
        return f"'targetp -version' could not be run {where}: {record['problem']}"
    code = record.get("returncode")
    if code not in VERSION_EXIT_STATUSES:
        return f"'targetp -version' {where} exited with {code}{exit_cause(code, route)}" + (f" and printed:\n{tail}" if tail else " and printed nothing")
    if not VERSION_TEXT.search(text):
        return f"'targetp -version' {where} printed no 'TargetP version 2.0' text (exit status {code})" + (f": {tail}" if tail else " (it printed nothing)")
    return None


def load_check(program: Path, *, limit: TimeLimit | None = None, route: TargetPRoute | None = None) -> dict[str, Any]:
    """The pre-flight's proof that TargetP loads here (T706): resolve the route (:func:`resolve_route`, unless ``route`` is given), run ``targetp -version``
    on it once and judge the answer (:func:`version_problem`). Returns ``{"ok", "problem", "route", "text", "returncode"}``: ``route`` is its record (``None``
    when no route could be resolved, then ``problem`` is why)."""
    try:
        route = route or resolve_route()
    except TargetPError as exc:
        return {"ok": False, "problem": str(exc), "route": None, "text": None, "returncode": None}
    record = probe_version(program, limit=limit or TimeLimit.probe("targetp -version"), route=route)
    problem = version_problem(record, route)
    return {**record, "ok": problem is None, "problem": problem, "route": route.record()}


# ---------------------------------------------------------------------------------------------
# Installing it (funsuite setup only)
# ---------------------------------------------------------------------------------------------


def setup_engine() -> str:
    """The engine ``funsuite setup`` pulls the pinned image with: the one InterProScan's install recorded when it is Docker or Podman and answers,
    else the first of :data:`TARGETP_CONTAINER_ENGINES` that answers. A :class:`TargetPError` when none does."""
    recorded = (interproscan.interproscan_install_record(interproscan.interproscan_dir()) or {}).get("container_engine")
    order = [e for e in (recorded,) if e in TARGETP_CONTAINER_ENGINES] + [e for e in TARGETP_CONTAINER_ENGINES if e != recorded]
    problems: dict[str, str] = {}
    for engine in order:
        problem = interproscan.container_engine_problem(engine)
        if problem is None:
            return engine
        problems[engine] = problem
    raise TargetPError(
        f"TargetP 2.0 runs in a {TARGETP_IMAGE_PLATFORM} container on this host ({sys.platform}), but no container engine answers: "
        + "; ".join(f"{engine}: {problem}" for engine, problem in problems.items())
        + f". To fix it, {interproscan.container_engine_remedy(order[0])}, then run 'funsuite setup --tools targetp' again"
    )


def pull_image(engine: str, say: Callable[[str], None] = print) -> bool:
    """Pull the pinned image into ``engine`` (``--platform linux/amd64``, by digest) unless it is there; refuse it unless it is at the pinned digest.
    Returns True when a pull was made. Setup only: nothing at run time pulls."""
    if image_held_by(engine):
        say(f"TargetP 2.0: the container image {TARGETP_IMAGE_REFERENCE} is already in {engine}: nothing pulled.")
        return False
    command = [engine, "pull", "--platform", TARGETP_IMAGE_PLATFORM, interproscan.engine_image_reference(engine, TARGETP_IMAGE_REFERENCE)]
    say(f"TargetP 2.0: pulling the container image it runs in ({' '.join(command)}; the image holds none of TargetP).")
    try:
        run_installation(command, what=f"The {engine} pull of {TARGETP_IMAGE_REFERENCE}", check=True)
    except subprocess.CalledProcessError as exc:
        raise TargetPError(
            f"{' '.join(command)} failed (exit status {exc.returncode}): check the network and that {engine} answers, then run 'funsuite setup --tools targetp' again"
        ) from exc
    if not image_held_by(engine):
        raise TargetPError(
            f"{engine} does not hold {TARGETP_IMAGE_REFERENCE} after the pull: the digest pinned in funsuite_bgc_np/targetp.py (TARGETP_IMAGE_DIGEST) is not what "
            "the registry served; nothing else was pulled"
        )
    return True


def bootstrap_targetp(source: str | Path | None, say: Callable[[str], None] = print) -> dict[str, Any]:
    """Setup's step for TargetP: install the user's copy (:func:`~funsuite_bgc_np.licensed_tools.install_or_verify`; the Darwin build is refused there) and,
    on a host that runs it in a container, pull the pinned image. Returns the manifest."""
    manifest = licensed_tools.install_or_verify(TARGETP.tool, source, say=say)
    if host_route() == ROUTE_NATIVE:
        say("TargetP 2.0: this host is Linux x86-64, so the Linux build runs natively (no container, no image).")
    else:
        engine = setup_engine()
        pull_image(engine, say)
        say(f"TargetP 2.0: this host ({sys.platform}) runs the Linux build in a {TARGETP_IMAGE_PLATFORM} container ({engine}, image {TARGETP_IMAGE_REFERENCE}).")
    return manifest
