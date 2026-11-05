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
``TargetP version 2.0 Linux x86_64`` for ``-version`` with exit status 1; whether the Darwin build runs natively on Apple silicon is not yet known.

**Where it runs.** In BGC Annotate's ``localization`` annotator, beside SignalP 6, DeepTMHMM2, Phobius and DeepLoc 2.1: one process per runner
chunk, on the BGC proteins, its summary kept unchanged beside the chunk. Its rows are ``signal_peptide`` rows for the proteins it calls ``SP``; the
secretion class (:mod:`~funsuite_bgc_np.bgc_annotate.reconcile`) reads them as a second opinion beside SignalP 6.
"""

from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import licensed_tools
from .consolidation.models import upstream_method
from .defaults import thread_environment
from .licensed_tools import TARGETP, package_health
from .reporting import TimeLimit, ToolTimeoutError, run_process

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


@dataclass
class TargetPRun:
    """One TargetP process: the command, its summary text as written, and the console it printed."""

    command: tuple[str, ...]
    summary: str
    console: str = ""
    calls: list[TargetPCall] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------
# Locations and pre-flight
# ---------------------------------------------------------------------------------------------


def targetp_root() -> Path:
    """The installed copy (``FUNSUITE_TARGETP_DIR`` or ``third_party/targetp``): the root that holds the manifest and ``targetp-2.0/``."""
    return licensed_tools.package_root(TARGETP.tool)


def targetp_program(root: Path | None = None) -> Path:
    """The program of the installed copy (``<root>/targetp-2.0/bin/targetp``), run by that path."""
    return (root or targetp_root()) / TARGETP_PROGRAM


def check_targetp_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of ``targetp`` (the ``check_tool_health`` shape plus the licensed fields).

    A tool the user did not choose at setup (T668): ``optional`` and "not chosen at setup", nothing else probed; one the user chose that is not
    installed is a failure naming ``funsuite setup``. Installed: the manifest, the layout (``bin/targetp``, executable), the size of every file the
    manifest lists, and with ``deep`` (``funsuite setup``, ``--check-only``) every sha256. Nothing is downloaded and nothing is run (a run is the
    annotator's; FunSuite has not read the package and probes none of its files beyond the program's presence).
    """
    status = package_health(TARGETP.tool, deep=deep)
    if status["installed"] and not status["optional"]:
        status["assets"]["program"] = targetp_program().is_file()
    return status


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
# Running it
# ---------------------------------------------------------------------------------------------


def fasta_text(proteins: Sequence[tuple[str, str]]) -> str:
    """``(id, sequence)`` pairs as FASTA: the id alone on the header line (TargetP names a protein by it), the sequence on one line, a terminal ``*`` dropped."""
    return "".join(f">{name}\n{sequence.rstrip('*')}\n" for name, sequence in proteins)


def command_for(program: Path, fasta: Path, prefix: Path, tmp: Path) -> list[str]:
    """The command of one run: the options the documented users pass (``-fasta -org -format -tmp -prefix``) and no other."""
    return [str(program), "-fasta", str(fasta), "-org", TARGETP_ORGANISM, "-format", TARGETP_FORMAT, "-tmp", str(tmp), "-prefix", str(prefix)]


def run_targetp(
    proteins: Sequence[tuple[str, str]], *, program: Path, limit: TimeLimit, cpus: int | None = None, log: Any = None
) -> TargetPRun:
    """Run TargetP once on ``proteins`` (``(id, sequence)``) and read its summary against them.

    The process is started by the path of the installed program, in a scratch directory (the input FASTA, ``-tmp`` and ``-prefix`` are inside it and
    removed with it), through :func:`~funsuite_bgc_np.reporting.run_process` under ``limit``; ``cpus`` sets the library thread pools. A non-zero exit, a
    run past its limit, a missing summary or a summary that does not match what was sent is a :class:`TargetPError` carrying what the program printed.
    The summary text is returned as written (the caller keeps it beside the chunk)."""
    if not proteins:
        raise TargetPError("no protein sequence to run TargetP on")
    if not program.is_file():
        raise TargetPError(f"TargetP's program {program} does not exist: run 'funsuite setup --tools targetp --licensed-package targetp=<your copy>' (nothing is installed at run time)")
    with tempfile.TemporaryDirectory(prefix="funsuite_targetp_") as scratch_name:
        scratch = Path(scratch_name)
        fasta = scratch / "proteins.fasta"
        fasta.write_text(fasta_text(proteins), encoding="utf-8")
        tmp = scratch / "tmp"
        tmp.mkdir()
        prefix = scratch / "targetp"
        command = command_for(program, fasta, prefix, tmp)
        if log is not None:
            log(f"TargetP 2.0: {len(proteins)} protein(s), {' '.join(command[1:])}")
        try:
            result = run_process(
                command, limit=limit, capture_output=True, text=True, cwd=str(scratch), env=thread_environment(cpus, base=dict(os.environ))
            )
        except OSError as exc:
            raise TargetPError(f"cannot run {program}: {exc}") from exc
        console = "\n".join(part for part in (result.stdout, result.stderr) if part and part.strip()).strip()
        tail = "\n".join(console.splitlines()[-15:])
        if result.returncode != 0:
            raise TargetPError(f"{program.name} exited with {result.returncode}" + (f":\n{tail}" if tail else " and printed nothing"))
        summary_path = Path(f"{prefix}{SUMMARY_SUFFIX}")
        if not summary_path.is_file():
            raise TargetPError(f"{program.name} wrote no {summary_path.name} (exit status 0)" + (f"; it printed:\n{tail}" if tail else ""))
        text = summary_path.read_text(encoding="utf-8", errors="replace")
        calls = parse_summary(text, [name for name, _ in proteins])
    return TargetPRun(tuple(command), text, console, calls)


def probe_version(program: Path, *, limit: TimeLimit) -> dict[str, Any]:
    """What ``targetp -version`` prints, for the run's record only (the version FunSuite wraps is the one the installed directory's name states, and nothing
    decides on this text). Predector's reader accepts exit status 0 or 1 from it, so the status is recorded, not judged; a program that cannot be started is
    recorded with the reason, not raised."""
    try:
        result = run_process([str(program), "-version"], limit=limit, capture_output=True, text=True)
    except (OSError, ToolTimeoutError) as exc:
        return {"text": None, "returncode": None, "problem": f"{type(exc).__name__}: {exc}"}
    text = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part and part.strip())
    return {"text": text or None, "returncode": result.returncode, "problem": None}
