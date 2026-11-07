"""The EC nomenclature of ExPASy ENZYME: status, normalisation, accepted names and the EC hierarchy (T489; annotation pack
2026-10-28, board decision 58, lane EC position 1).

BGC Annotate reads EC numbers from several sources (eggNOG-mapper, dbCAN-sub, CUPP and the Swiss-Prot references of
``reference_homology``) and the sources do not follow the nomenclature at the same pace: UniProt keeps its ECs in step with
ENZYME, eggNOG 7 integrates a KEGG of July 2024, and an EC that IUBMB has since transferred to another number or deleted
still reads as a valid number. The *R. edulis* annotation (Methods Report v2 §12) therefore normalised every EC against ENZYME:
a transferred EC was followed to its single active target, an ambiguous (several targets) or deleted EC was dropped and a
partial EC was kept when its sub-subclass exists. This module is that rule, as a pure reader of the pinned files that
``funsuite setup --tools enzyme`` installs (:mod:`funsuite_bgc_np.enzyme_db`): standard library only, nothing downloaded and
no tool run. The consensus of the EC lane (T474) needs the hierarchy (parent, descendant, depth) and the product names (T476)
need the IUBMB accepted name of an EC, which is ENZYME's ``DE`` line.

Files (formats: ``enzuser.txt``, the user manual of ENZYME):

* ``enzyme.dat``: records separated by ``//``. Each begins with ``ID   <EC>`` and has one or more ``DE`` lines, the accepted
  name, ending in a full stop and wrapped over lines (a line that ends in a hyphen continues the word on the next one:
  ``dioxygenase`` after ``4,5-``). Two ``DE`` forms mark an EC that IUBMB withdrew: ``Deleted entry.`` and ``Transferred
  entry: x.x.x.x.`` (several targets: ``1.1.1.303 and 1.1.1.304``, ``2.7.11.1, 2.7.11.8 and 2.7.12.1``). An EC whose serial
  digit begins with ``n`` (``3.5.1.n3``) is **preliminary**: ENZYME and UniProt/Swiss-Prot use it, IUBMB has not published it.
  The header (``CC`` lines before the first record) gives the release (``Release of 04-Nov-2026``) and the licence.
* ``enzclass.txt``: the classes, subclasses and sub-subclasses (``1. 1. 1.-    With NAD(+) or NADP(+) as acceptor.``).

Statuses (:data:`KINDS`): ``active``, ``transferred`` (with its targets), ``deleted``, ``preliminary``, ``partial`` (an EC with
a ``-`` field, ``3.2.1.-``, whose written levels all exist in ``enzclass.txt``) and ``unknown`` (not in the release, a partial
EC of a class that does not exist, or not an EC at all). :meth:`Nomenclature.normalise` turns a status into the EC a reader
may use, or ``None`` with the reason. It never guesses: an EC that transfers to several ECs is ambiguous, a chain is followed
only through single targets, and a chain that ends in a deleted or unknown EC, or loops, gives ``None``.

``enzyme_release`` is the ISO date of the release (``2026-11-04``), the only version ENZYME states; every reader of this
module records it beside the answer it gave.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from .tool_assets import asset_root_hint, tool_asset_root

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_ENZYME_DIR``).
TOOL = "enzyme"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
MANIFEST_FILE = "manifest.json"
ENTRIES_FILE = "enzyme.dat"
CLASSES_FILE = "enzclass.txt"

ACTIVE = "active"
TRANSFERRED = "transferred"
DELETED = "deleted"
PRELIMINARY = "preliminary"
PARTIAL = "partial"
UNKNOWN = "unknown"
#: The statuses an EC can have (:meth:`Nomenclature.status`), in the order the summaries list them.
KINDS: tuple[str, ...] = (ACTIVE, PRELIMINARY, PARTIAL, TRANSFERRED, DELETED, UNKNOWN)

#: The reasons of :meth:`Nomenclature.normalise` besides the statuses themselves.
AMBIGUOUS_TRANSFER = "ambiguous_transfer"
TRANSFER_TARGET_DELETED = "transfer_target_deleted"
TRANSFER_TARGET_UNKNOWN = "transfer_target_unknown"
TRANSFER_CYCLE = "transfer_cycle"

#: The qualifiers a row carries once it has been checked (:func:`stamp_row`).
STATUS_QUALIFIER = "ec_status"
NORMALISED_QUALIFIER = "ec_normalised"
REASON_QUALIFIER = "ec_reason"
RELEASE_QUALIFIER = "enzyme_release"
METHOD_QUALIFIER = "ec_check_method"
#: The method of the stamps (a FunSuite rule over the ENZYME release, never the upstream tool's answer): the transfer, deletion and
#: partial-EC rules of the *R. edulis* annotation (Methods Report v2 §12).
CHECK_METHOD = "funsuite-heuristic:enzyme-ec-normalise"

_FIELD = r"(?:0|[1-9]\d*)"
_SERIAL = r"(?:n[1-9]\d*|0|[1-9]\d*)"
_EC = re.compile(rf"^({_FIELD})\.({_FIELD}|-)\.({_FIELD}|-)\.({_SERIAL}|-)$")
_PREFIX = re.compile(r"^\s*(?:ec\b\s*:?\s*)?", re.IGNORECASE)
#: An EC number written inside other text (``GH28:3.2.1.15``, ``ec:1.1.1.1``, ``EC 3.4.-.-``).
_TOKEN = re.compile(rf"(?<![\w.\-])({_FIELD})\.({_FIELD}|-)\.({_FIELD}|-)\.({_SERIAL}|-)(?![\w\-]|\.\d)")
_RELEASE = re.compile(r"Release of (\d{1,2})-([A-Za-z]{3})-(\d{4})")
_RELEASE_CLASSES = re.compile(r"^Release:\s+(\d{1,2})-([A-Za-z]{3})-(\d{4})\s*$")
_CLASS_LINE = re.compile(r"^(\d+)\.\s*(\d+|-)\.\s*(\d+|-)\.\s*-\s+(.+?)\s*$")
_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), start=1)}


class EnzymeError(RuntimeError):
    """The ENZYME files cannot be used."""


class EnzymeNotInstalled(EnzymeError):
    """The files are missing: the message names ``funsuite setup --tools enzyme``."""


class EnzymeFormatError(EnzymeError):
    """A file does not follow the ENZYME format; nothing is read past the line the message names."""


class EcSyntaxError(ValueError):
    """A value that is not an EC number (``x.x.x.x``, with ``-`` for a level not given and ``n<digits>`` for a preliminary serial)."""


def enzyme_root() -> Path:
    """The asset root (``FUNSUITE_ENZYME_DIR``, else ``third_party/enzyme``)."""
    return tool_asset_root(TOOL)


# --------------------------------------------------------------------------------------------------------------------
# The syntax of an EC number: no data needed

def parse_ec(value: object) -> tuple[str, str, str, str] | None:
    """The four fields of an EC number, or ``None`` when ``value`` is not one. Tolerated: an ``EC`` / ``EC:`` / ``ec:`` prefix,
    white space around it, a full stop after it. A partial EC is ``-`` from some field on (``3.2.-.-``); a ``-`` followed by a
    number (``3.-.1.1``) is not an EC. A serial ``n<digits>`` is a preliminary EC."""
    if not isinstance(value, str):
        return None
    text = _PREFIX.sub("", value, count=1).strip().rstrip(".").strip()
    found = _EC.match(text)
    if found is None:
        return None
    fields = found.groups()
    seen_dash = False
    for part in fields:
        if part == "-":
            seen_dash = True
        elif seen_dash:
            return None
    return fields  # type: ignore[return-value]


def canonical(value: object) -> str | None:
    """``value`` as ``x.x.x.x`` (the prefix and white space removed), or ``None`` when it is not an EC number."""
    fields = parse_ec(value)
    return None if fields is None else ".".join(fields)


def _fields(ec: object) -> tuple[str, str, str, str]:
    fields = parse_ec(ec)
    if fields is None:
        raise EcSyntaxError(f"{ec!r} is not an EC number")
    return fields


def depth(ec: object) -> int:
    """How many levels the EC names: ``1.-.-.-`` 1, ``1.1.-.-`` 2, ``1.1.1.-`` 3, ``1.1.1.1`` 4 (also ``1.1.1.n1``)."""
    return sum(1 for part in _fields(ec) if part != "-")


def is_partial(ec: object) -> bool:
    """Whether the EC leaves a level out (``3.2.1.-``)."""
    return depth(ec) < 4


def parent(ec: object, at_depth: int) -> str | None:
    """The EC's ancestor at ``at_depth`` levels, as a partial EC (``parent('3.2.1.15', 3)`` is ``3.2.1.-``); the EC itself at
    its own depth; ``None`` for a depth under 1 or over the EC's own."""
    fields = _fields(ec)
    if at_depth < 1 or at_depth > depth(ec):
        return None
    return ".".join([*fields[:at_depth], *("-",) * (4 - at_depth)])


def is_ancestor(ancestor: object, descendant: object) -> bool:
    """Whether ``ancestor`` is a strict ancestor of ``descendant`` in the hierarchy: ``3.2.-.-`` and ``3.2.1.-`` are ancestors
    of ``3.2.1.15``; an EC is not its own ancestor, and an EC of four levels has no descendant."""
    a, d = _fields(ancestor), _fields(descendant)
    n = depth(ancestor)
    return n < depth(descendant) and a[:n] == d[:n]


def find_ecs(text: str) -> list[str]:
    """The EC numbers written in ``text`` in order (``GH28:3.2.1.15`` gives ``3.2.1.15``), canonical, each once."""
    seen: dict[str, None] = {}
    for found in _TOKEN.finditer(text):
        fields = found.groups()
        seen.setdefault(".".join(fields), None)
    return list(seen)


# --------------------------------------------------------------------------------------------------------------------
# The data

class EcStatus(NamedTuple):
    """An EC's standing in the release: ``kind`` one of :data:`KINDS`, and, for ``transferred``, the targets ENZYME names."""

    kind: str
    targets: tuple[str, ...] = ()

    def __str__(self) -> str:
        return f"{self.kind}:{','.join(self.targets)}" if self.targets else self.kind


class EcCheck(NamedTuple):
    """What the nomenclature says of one EC as a source wrote it: its ``status`` (a kind), the EC a reader may use instead
    (``normalised``: itself when active, preliminary or partial; the target of a single transfer; ``None`` when it is dropped)
    and the ``reason`` (the kind, or why a transfer, deleted or unknown EC gives none)."""

    ec: str
    status: str
    normalised: str | None
    reason: str


@dataclass(frozen=True)
class _Entry:
    name: str
    kind: str  # active, preliminary, transferred, deleted
    targets: tuple[str, ...]


def _release(day: str, month: str, year: str, where: str) -> str:
    number = _MONTHS.get(month.capitalize())
    if number is None:
        raise EnzymeFormatError(f"{where}: {month!r} is not a month")
    return f"{int(year):04d}-{number:02d}-{int(day):02d}"


def _join_name(lines: Sequence[str]) -> str:
    """A ``DE`` text from its lines: a line ending in a hyphen continues the word on the next one, else a space."""
    text = ""
    for line in lines:
        piece = line.strip()
        if not piece:
            continue
        text = piece if not text else (text + piece if text.endswith("-") else f"{text} {piece}")
    return text


def _name(text: str) -> str:
    return text[:-1] if text.endswith(".") else text


_TRANSFERRED = "Transferred entry:"
_DELETED = "Deleted entry"


def parse_entries(text: str) -> tuple[dict[str, _Entry], str | None, str | None]:
    """The records of an ``enzyme.dat``: ``({EC: entry}, release ISO date, release as written)``. A record is read from its
    ``ID`` and ``DE`` lines (every other line is skipped); a line that is not ``<two characters><space>…`` or a ``//``, a record
    with no ``ID`` or no ``DE``, an ``ID`` that is not an EC, a repeated one, a ``Transferred entry`` that names no EC and a file
    whose last record has no ``//`` are errors naming the line."""
    entries: dict[str, _Entry] = {}
    release_label: str | None = None
    release_iso: str | None = None
    current_id: str | None = None
    current_line = 0
    de: list[str] = []
    seen_record = False

    def close(line_no: int) -> None:
        nonlocal current_id, de
        if current_id is None:
            return
        if not de:
            raise EnzymeFormatError(f"enzyme.dat line {line_no}: the record of {current_id} has no DE line")
        full = _join_name(de)
        if full.startswith(_TRANSFERRED):
            targets = tuple(find_ecs(full[len(_TRANSFERRED) :]))
            if not targets:
                raise EnzymeFormatError(f"enzyme.dat line {current_line}: {full!r} names no EC number")
            entry = _Entry("", TRANSFERRED, targets)
        elif full.startswith(_DELETED):
            entry = _Entry("", DELETED, ())
        else:
            entry = _Entry(_name(full), PRELIMINARY if current_id.split(".")[3].startswith("n") else ACTIVE, ())
        entries[current_id] = entry
        current_id, de = None, []

    for line_no, line in enumerate(text.splitlines(), start=1):
        if line.startswith("//"):
            close(line_no)
            seen_record = True
            continue
        if not line.strip():
            continue
        code = line[:2]
        if len(line) < 2 or not code.isalpha() or not code.isupper() or (len(line) > 2 and line[2] != " "):
            raise EnzymeFormatError(f"enzyme.dat line {line_no}: {line[:60]!r} is not a record line")
        body = line[5:] if len(line) > 5 else ""
        if code == "CC" and current_id is None and not seen_record and release_iso is None:
            found = _RELEASE.search(line)
            if found:
                release_label = f"{int(found.group(1)):02d}-{found.group(2).capitalize()}-{found.group(3)}"
                release_iso = _release(*found.groups(), f"enzyme.dat line {line_no}")
        elif code == "ID":
            if current_id is not None:
                raise EnzymeFormatError(f"enzyme.dat line {line_no}: the record of {current_id} is not closed by //")
            ec = canonical(body.strip())
            if ec is None or is_partial(ec):
                raise EnzymeFormatError(f"enzyme.dat line {line_no}: {body.strip()!r} is not an EC number")
            if ec in entries:
                raise EnzymeFormatError(f"enzyme.dat line {line_no}: {ec} appears twice")
            current_id, current_line = ec, line_no
        elif code == "DE":
            if current_id is None:
                raise EnzymeFormatError(f"enzyme.dat line {line_no}: a DE line outside a record")
            de.append(body)
    if current_id is not None:
        raise EnzymeFormatError(f"enzyme.dat: the record of {current_id} (line {current_line}) is not closed by //")
    return entries, release_iso, release_label


def parse_classes(text: str) -> tuple[dict[str, str], str | None]:
    """The classes of an ``enzclass.txt``: ``({partial EC: name}, release ISO date)``. The names have their full stop removed."""
    classes: dict[str, str] = {}
    release: str | None = None
    for line_no, line in enumerate(text.splitlines(), start=1):
        found = _RELEASE_CLASSES.match(line.strip())
        if found:
            release = _release(*found.groups(), f"enzclass.txt line {line_no}")
            continue
        match = _CLASS_LINE.match(line)
        if match is None:
            continue
        number, sub, subsub, name = match.groups()
        ec = f"{number}.{sub}.{subsub}.-"
        if parse_ec(ec) is None:
            raise EnzymeFormatError(f"enzclass.txt line {line_no}: {line.strip()!r} is not a class")
        if ec in classes:
            raise EnzymeFormatError(f"enzclass.txt line {line_no}: {ec} appears twice")
        classes[ec] = _name(name)
    return classes, release


class Nomenclature:
    """The ENZYME release as a reader: :meth:`status`, :meth:`normalise`, :meth:`check`, :meth:`accepted_name`,
    :meth:`class_name`. Build it from the installed files (:func:`open_installed`) or from text (:meth:`from_text`)."""

    def __init__(
        self, entries: Mapping[str, _Entry], classes: Mapping[str, str], release: str, release_label: str, entries_sha256: str | None = None
    ) -> None:
        self._entries = dict(entries)
        self._classes = dict(classes)
        self.release = release
        self.release_label = release_label
        #: The sha256 of the ``enzyme.dat`` read (``None`` for a release made from text in a test).
        self.entries_sha256 = entries_sha256

    @classmethod
    def from_text(cls, entries_text: str, classes_text: str, entries_sha256: str | None = None) -> Nomenclature:
        """From the contents of ``enzyme.dat`` and ``enzclass.txt``, which must carry the same release."""
        entries, release, label = parse_entries(entries_text)
        classes, class_release = parse_classes(classes_text)
        if release is None or label is None:
            raise EnzymeFormatError("enzyme.dat has no 'Release of <date>' header line")
        if class_release != release:
            raise EnzymeFormatError(f"enzclass.txt is of release {class_release}, enzyme.dat of {release}")
        if not entries:
            raise EnzymeFormatError("enzyme.dat holds no record")
        if not classes:
            raise EnzymeFormatError("enzclass.txt holds no class")
        return cls(entries, classes, release, label, entries_sha256)

    @classmethod
    def from_files(cls, root: Path) -> Nomenclature:
        entries_file, classes_file = root / ENTRIES_FILE, root / CLASSES_FILE
        for path in (entries_file, classes_file):
            if not path.is_file():
                raise EnzymeNotInstalled(f"The ENZYME nomenclature is not installed ({path} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        data = entries_file.read_bytes()
        return cls.from_text(data.decode("utf-8"), classes_file.read_text(encoding="utf-8"), hashlib.sha256(data).hexdigest())

    def __len__(self) -> int:
        return len(self._entries)

    def counts(self) -> dict[str, int]:
        """The records by kind (``active``, ``preliminary``, ``transferred``, ``deleted``)."""
        out = {kind: 0 for kind in (ACTIVE, PRELIMINARY, TRANSFERRED, DELETED)}
        for entry in self._entries.values():
            out[entry.kind] += 1
        return out

    @property
    def class_count(self) -> int:
        return len(self._classes)

    def status(self, ec: object) -> EcStatus:
        """``active``, ``preliminary`` (an ``n`` serial in the release), ``transferred`` (with its targets), ``deleted``,
        ``partial`` (every level written exists in ``enzclass.txt``) or ``unknown`` (also for a value that is no EC)."""
        fields = parse_ec(ec)
        if fields is None:
            return EcStatus(UNKNOWN)
        text = ".".join(fields)
        if depth(text) < 4:
            return EcStatus(PARTIAL if self._class_exists(text) else UNKNOWN)
        entry = self._entries.get(text)
        if entry is None:
            return EcStatus(UNKNOWN)
        return EcStatus(entry.kind, entry.targets)

    def _class_exists(self, partial: str) -> bool:
        # enzclass.txt lists each class (1.-.-.-), subclass (1.1.-.-) and sub-subclass (1.1.1.-) under its own partial EC.
        return partial in self._classes

    def normalise(self, ec: object) -> tuple[str | None, str]:
        """``(EC to use, reason)``: the EC itself when it is active, preliminary or a partial EC of an existing class; the
        target of a transfer, followed through a chain of single targets (reason ``transferred``); ``None`` with the reason
        ``deleted``, ``unknown``, ``ambiguous_transfer`` (a transfer, at any point of the chain, to several ECs),
        ``transfer_target_deleted``, ``transfer_target_unknown`` or ``transfer_cycle``."""
        current = canonical(ec)
        if current is None:
            return None, UNKNOWN
        status = self.status(current)
        if status.kind in (ACTIVE, PRELIMINARY, PARTIAL):
            return current, status.kind
        if status.kind in (DELETED, UNKNOWN):
            return None, status.kind
        seen = {current}
        while status.kind == TRANSFERRED:
            if len(status.targets) != 1:
                return None, AMBIGUOUS_TRANSFER
            current = status.targets[0]
            if current in seen:
                return None, TRANSFER_CYCLE
            seen.add(current)
            status = self.status(current)
        if status.kind in (ACTIVE, PRELIMINARY):
            return current, TRANSFERRED
        return None, TRANSFER_TARGET_DELETED if status.kind == DELETED else TRANSFER_TARGET_UNKNOWN

    def check(self, ec: object) -> EcCheck:
        """:meth:`status` and :meth:`normalise` of one EC as a source wrote it (``ec`` is canonical when it parses, else the
        text as given)."""
        text = canonical(ec) or (str(ec).strip() if ec is not None else "")
        normalised, reason = self.normalise(text)
        return EcCheck(text, self.status(text).kind, normalised, reason)

    def accepted_name(self, ec: object) -> str | None:
        """ENZYME's accepted name (the ``DE`` line without its full stop) of an active or preliminary EC; ``None`` for any other
        (a transferred or deleted EC has none: follow :meth:`normalise` first)."""
        text = canonical(ec)
        entry = self._entries.get(text) if text else None
        return entry.name if entry is not None and entry.kind in (ACTIVE, PRELIMINARY) else None

    def class_name(self, ec: object, at_depth: int | None = None) -> str | None:
        """The name ``enzclass.txt`` gives the class of ``ec`` at ``at_depth`` levels (1 class, 2 subclass, 3 sub-subclass;
        the EC's own depth for a partial EC, the sub-subclass for a full one), ``None`` when there is none."""
        fields = parse_ec(ec)
        if fields is None:
            return None
        n = depth(".".join(fields))
        level = min(n, 3) if at_depth is None else at_depth
        if level < 1 or level > min(n, 3):
            return None
        key = parent(".".join(fields), level)
        return self._classes.get(key) if key else None


# --------------------------------------------------------------------------------------------------------------------
# The installed release

_LOCK = threading.Lock()


@functools.lru_cache(maxsize=4)
def _load(root: str, signature: tuple[tuple[int, int], tuple[int, int]]) -> Nomenclature:
    return Nomenclature.from_files(Path(root))


def open_installed() -> Nomenclature:
    """The release in ``FUNSUITE_ENZYME_DIR`` (else ``third_party/enzyme``), read once per process and file version. A missing
    file is :class:`EnzymeNotInstalled`, naming ``funsuite setup --tools enzyme``; nothing is downloaded."""
    root = enzyme_root()
    signature = []
    for name in (ENTRIES_FILE, CLASSES_FILE):
        path = root / name
        if not path.is_file():
            raise EnzymeNotInstalled(f"The ENZYME nomenclature is not installed ({path} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        stat = path.stat()
        signature.append((stat.st_size, stat.st_mtime_ns))
    with _LOCK:
        return _load(str(root), (signature[0], signature[1]))


def installed_manifest() -> dict[str, Any]:
    """The manifest ``funsuite setup --tools enzyme`` wrote (the pins, the release, the counts)."""
    path = enzyme_root() / MANIFEST_FILE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EnzymeNotInstalled(f"The ENZYME manifest {path} cannot be read ({exc}). {SETUP_HINT}{asset_root_hint(TOOL)}") from exc


# --------------------------------------------------------------------------------------------------------------------
# Rows: the EC numbers an annotator's evidence carries

_FEATURE_ID = "feature_id"
_QUALIFIER = "qualifiers."


def validate_places(places: Iterable[str]) -> tuple[str, ...]:
    """The places of a row an annotator's ECs are written in: ``feature_id`` (the row *is* one EC, ``EC:3.1.1.79``) or
    ``qualifiers.<name>`` (one or several, the value an EC, a text holding ECs, or a list or ``{"ec": ...}`` of them), not both."""
    out = tuple(places)
    if not out:
        raise ValueError("an EC place list is empty")
    if _FEATURE_ID in out and len(out) != 1:
        raise ValueError("feature_id cannot be combined with qualifier places: the row is either one EC or carries a list")
    for place in out:
        if place != _FEATURE_ID and not (place.startswith(_QUALIFIER) and len(place) > len(_QUALIFIER)):
            raise ValueError(f"{place!r} is neither 'feature_id' nor 'qualifiers.<name>'")
    return out


def _values_of(value: Any) -> list[str]:
    """The EC values inside a qualifier: a text yields the EC numbers it holds (itself when it holds none, so it is reported as
    unknown, never skipped), a mapping its ``ec``, a list each member's."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        return find_ecs(text) or [text]
    if isinstance(value, Mapping):
        return _values_of(value.get("ec"))
    if isinstance(value, Iterable):
        return [v for member in value for v in _values_of(member)]
    return [str(value)]


def row_ecs(row: Mapping[str, Any], places: Sequence[str]) -> list[str]:
    """The EC values of ``row`` in ``places``, canonical when they parse, each once, in order."""
    out: dict[str, None] = {}
    qualifiers = row.get("qualifiers") or {}
    for place in places:
        if place == _FEATURE_ID:
            values = [str(row.get(_FEATURE_ID) or "")]
        else:
            values = _values_of(qualifiers.get(place[len(_QUALIFIER) :]))
        for value in values:
            text = canonical(value) or value.strip()
            if text:
                out.setdefault(text, None)
    return list(out)


def stamp_row(
    row: Mapping[str, Any], places: Sequence[str], nomenclature: Nomenclature
) -> tuple[dict[str, Any], list[EcCheck]]:
    """``row`` with the nomenclature's answer in its qualifiers, and the checks made (``[]`` and an unchanged copy when the
    row names no EC). A row that *is* one EC (``feature_id`` place) gets scalars: ``ec_status``, ``ec_normalised`` (``None``
    when the EC is dropped), ``ec_reason`` (only when the EC is not kept as it is, or is a transfer) and ``enzyme_release``. A
    row that lists ECs gets the same three keyed by each EC as written (``{"3.2.1.15": "active"}``). Nothing is removed: the EC
    as the source wrote it stays where it was, and a stamp from an earlier release is replaced."""
    checks = [nomenclature.check(ec) for ec in row_ecs(row, places)]
    out = dict(row)
    if not checks:
        return out, []
    qualifiers = dict(row.get("qualifiers") or {})
    for key in (STATUS_QUALIFIER, NORMALISED_QUALIFIER, REASON_QUALIFIER):
        qualifiers.pop(key, None)
    unchanged = (ACTIVE, PRELIMINARY, PARTIAL)
    if list(places) == [_FEATURE_ID]:
        (check,) = checks
        qualifiers[STATUS_QUALIFIER] = check.status
        qualifiers[NORMALISED_QUALIFIER] = check.normalised
        if check.reason not in unchanged:
            qualifiers[REASON_QUALIFIER] = check.reason
    else:
        qualifiers[STATUS_QUALIFIER] = {c.ec: c.status for c in checks}
        qualifiers[NORMALISED_QUALIFIER] = {c.ec: c.normalised for c in checks}
        reasons = {c.ec: c.reason for c in checks if c.reason not in unchanged}
        if reasons:
            qualifiers[REASON_QUALIFIER] = reasons
    qualifiers[RELEASE_QUALIFIER] = nomenclature.release
    qualifiers[METHOD_QUALIFIER] = CHECK_METHOD
    out["qualifiers"] = qualifiers
    return out, checks


#: The most ECs a summary lists by name as changed or dropped.
SUMMARY_LISTED = 100


def check_summary(nomenclature: Nomenclature, rows_with_ec: int, checks: Iterable[EcCheck]) -> dict[str, Any]:
    """What a run recorded of its EC checks, for the annotator's summary: the release, the rows that name an EC, the distinct ECs
    by status (:data:`KINDS` order) and the distinct ECs the check changed or dropped (a transfer followed, a deleted,
    ambiguous or unknown EC: ``ec``, ``status``, ``normalised``, ``reason``; at most :data:`SUMMARY_LISTED`, ``changed_listed``
    says how many)."""
    distinct: dict[str, EcCheck] = {}
    for check in checks:
        distinct.setdefault(check.ec, check)
    by_status = {kind: 0 for kind in KINDS}
    for check in distinct.values():
        by_status[check.status] = by_status.get(check.status, 0) + 1
    changed = sorted((c for c in distinct.values() if c.normalised != c.ec), key=lambda c: c.ec)
    return {
        "source": "ExPASy ENZYME",
        "release": nomenclature.release,
        "release_label": nomenclature.release_label,
        "enzyme_dat_sha256": nomenclature.entries_sha256,
        "method": CHECK_METHOD,
        "rows_with_ec": rows_with_ec,
        "distinct_ecs": len(distinct),
        "distinct_ecs_by_status": by_status,
        "changed_or_dropped": len(changed),
        "changed_listed": min(len(changed), SUMMARY_LISTED),
        "changed": [
            {"ec": c.ec, "status": c.status, "normalised": c.normalised, "reason": c.reason} for c in changed[:SUMMARY_LISTED]
        ],
    }


def kept_ec(qualifiers: Mapping[str, Any], written: str) -> tuple[str | None, bool]:
    """For a row that *is* one EC (``ec_number``): ``(the EC to use, whether the row was checked)``. A checked row gives its
    ``ec_normalised`` (``None`` when dropped); a row written before the check (no ``ec_status``) gives the EC as written."""
    if STATUS_QUALIFIER not in qualifiers:
        return written, False
    value = qualifiers.get(NORMALISED_QUALIFIER)
    return (value if isinstance(value, str) and value else None), True


__all__ = [
    "ACTIVE",
    "AMBIGUOUS_TRANSFER",
    "CHECK_METHOD",
    "CLASSES_FILE",
    "DELETED",
    "ENTRIES_FILE",
    "EcCheck",
    "EcStatus",
    "EcSyntaxError",
    "EnzymeError",
    "EnzymeFormatError",
    "EnzymeNotInstalled",
    "KINDS",
    "MANIFEST_FILE",
    "METHOD_QUALIFIER",
    "NORMALISED_QUALIFIER",
    "Nomenclature",
    "PARTIAL",
    "PRELIMINARY",
    "REASON_QUALIFIER",
    "RELEASE_QUALIFIER",
    "SETUP_HINT",
    "STATUS_QUALIFIER",
    "TOOL",
    "TRANSFERRED",
    "TRANSFER_CYCLE",
    "TRANSFER_TARGET_DELETED",
    "TRANSFER_TARGET_UNKNOWN",
    "UNKNOWN",
    "canonical",
    "check_summary",
    "depth",
    "enzyme_root",
    "find_ecs",
    "installed_manifest",
    "is_ancestor",
    "is_partial",
    "kept_ec",
    "open_installed",
    "parent",
    "parse_classes",
    "parse_ec",
    "parse_entries",
    "row_ecs",
    "stamp_row",
    "validate_places",
]
