"""A pinned NCBI Taxonomy as a compact index: lineages, ranks, names, merged and deleted taxids (T458; development plan
2026-10-27 §7 Q4).

Reference hits are ranked by the taxon relation between the query genome and the reference's organism (T437, T444: the same
taxid, species, genus, family or order). That needs lineages, and lineages come from **one pinned NCBI taxdump**, never from a
service: ``funsuite setup --tools taxdump`` (:mod:`funsuite_bgc_np.taxdump_db`) downloads a dated monthly archive of NCBI's
taxdump archive, checks it against its pinned size and sha256 and builds the index below; a run only opens it. This module is
the reader and the index format. It downloads nothing, runs no tool and imports no third-party package (``sqlite3`` is the
standard library).

What is read, from the four files of the dump (formats: NCBI's ``taxdump_readme.txt``; one record per line, fields delimited by
``\\t|\\t``, each line ending ``\\t|\\n``):

* ``nodes.dmp``: ``tax_id``, ``parent tax_id``, ``rank`` (the other ten fields are not read). The root, taxid 1, is its own parent.
* ``names.dmp``: ``tax_id``, ``name_txt``, ``unique name`` (not read), ``name class``. Every taxon has one ``scientific name``; the
  other classes are other names of the taxon (``synonym``, ``equivalent name``, ``includes``, ...), which is how a name that is
  not the taxon's scientific name is resolved. The ``authority`` rows (the scientific name with its author and year) and the
  ``type material`` rows (culture-collection labels) name no taxon and are not indexed; every other class is, whatever it is
  called, so a later pin with classes this one lacks (NCBI documents ``anamorph``, ``teleomorph``, ``genbank synonym``) loses
  nothing. Names are matched exactly after :func:`normalise_name` (case folded, runs of white space made one space); NCBI's
  ``unique name`` variants (``Polypaecilum <Aspergillus>``) are not matched.
* ``merged.dmp``: ``old_tax_id``, ``new_tax_id``: a taxid NCBI merged into another one. A record that cites the old taxid
  resolves to the new one, and the lineage says it did.
* ``delnodes.dmp``: ``tax_id``: a taxid NCBI deleted. It resolves to nothing and is reported as deleted, never as unknown.

Why an index and not the dump: the two big files are 232 MB and 316 MB of text; read into dictionaries they take about 2 s and
1.4 GB of memory per process, and a name index needs a third structure on top. The index is one SQLite file opened read-only
(``immutable``: no lock, no journal), so opening it is milliseconds and a lookup microseconds, whatever the number of
processes and threads (:meth:`Taxonomy.lineage` takes a lock around the one connection). It is built once, at setup, by
:func:`build_index` from the four files, and its provenance (the archive's sha256 and snapshot date) is in its ``meta`` table
(:meth:`Taxonomy.provenance`), so a report can record exactly which taxonomy named a lineage.

A rank is an NCBI rank as written (``species``, ``genus``, ``family``, ``order``, ``strain``, ``no rank``, ``clade``, ...). A
taxon whose lineage has no node of a rank (many fungi have no ``family``, or no ``order``) has ``None`` there: nothing is
inferred from the name or from a neighbour.
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from .tool_assets import asset_root_hint, tool_asset_root

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_TAXDUMP_DIR``).
TOOL = "taxdump"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."
MANIFEST_FILE = "manifest.json"
INDEX_FILE = "taxonomy.sqlite"
#: The layout of the index below (its ``PRAGMA user_version`` and ``meta.index_format``): a change of it makes every installed
#: index refused by the pre-flight and rebuilt by ``funsuite setup --tools taxdump``.
INDEX_FORMAT = 1

#: The four files of the dump the index is built from, and what is read of each.
NODES_FILE = "nodes.dmp"
NAMES_FILE = "names.dmp"
MERGED_FILE = "merged.dmp"
DELNODES_FILE = "delnodes.dmp"
SOURCE_MEMBERS: tuple[str, ...] = (NODES_FILE, NAMES_FILE, MERGED_FILE, DELNODES_FILE)

SCIENTIFIC_NAME = "scientific name"
#: The classes of ``names.dmp`` that are not names of the taxon and are left out of the index (the scientific name with its
#: author and year; the labels of type material).
EXCLUDED_NAME_CLASSES: frozenset[str] = frozenset({"authority", "type material"})
#: The classes that name the taxon itself, best first: what :meth:`Taxonomy.find` matches by default. A name that is a
#: scientific name beats one that is only a synonym. ``anamorph``, ``teleomorph``, ``genbank synonym`` and ``genbank anamorph`` are
#: NCBI's classes for the other state of a fungus and a GenBank-only synonym: none occurs in the 2026-10-01 dump (0 of its
#: 5,212,592 name lines), and they are listed so that a later pin that has them resolves them. ``common name``, ``acronym``,
#: ``in-part`` (a name that applies to the taxon only in part), ``blast name`` and ``genbank common name`` are indexed too and
#: found only when asked for by name (``classes=``).
TAXON_NAME_CLASSES: tuple[str, ...] = (
    SCIENTIFIC_NAME,
    "equivalent name",
    "synonym",
    "genbank synonym",
    "anamorph",
    "genbank anamorph",
    "teleomorph",
    "includes",
)

#: What :meth:`Taxonomy.resolve` says of a taxid.
CURRENT = "current"
MERGED = "merged"
DELETED = "deleted"
UNKNOWN = "unknown"

#: The ranks of the relation tiers.
RANK_SPECIES = "species"
RANK_GENUS = "genus"
RANK_FAMILY = "family"
RANK_ORDER = "order"

#: The deepest lineage a walk follows: NCBI's deepest are about 45 nodes; a longer walk is a cycle in a damaged index.
MAX_DEPTH = 128
#: How many nodes and lineages an open reader remembers (the lookups of a run repeat: a sample has a few hundred taxa).
CACHE_LIMIT = 100_000


class TaxonomyError(RuntimeError):
    """The taxonomy cannot be used."""


class TaxonomyNotInstalled(TaxonomyError):
    """The index is missing or is not the one this package builds: the message names ``funsuite setup``."""


class TaxonomyFormatError(TaxonomyError):
    """A dump file that is not what the pinned NCBI dump is (a build refuses to guess), or an index that is damaged."""


def taxdump_root() -> Path:
    """The asset root (``FUNSUITE_TAXDUMP_DIR``, else ``third_party/taxdump``)."""
    return tool_asset_root("taxdump")


def normalise_name(name: str) -> str:
    """The key a name is matched by: case folded, runs of white space one space, no leading or trailing white space."""
    return " ".join(name.split()).casefold()


def as_taxid(value: Any) -> int:
    """A taxid from an integer or a string of digits (``OX   NCBI_TaxID=330879;`` gives ``"330879"``); anything else is a
    ``ValueError``, never a guess."""
    if isinstance(value, bool):
        raise ValueError(f"not a taxid: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        return int(value.strip())
    raise ValueError(f"not a taxid: {value!r}")


# --------------------------------------------------------------------------------------------------------------------
# What a lookup answers


@dataclass(frozen=True, slots=True)
class TaxNode:
    """One taxon: its taxid, its parent's, its NCBI rank and its scientific name."""

    taxid: int
    parent: int
    rank: str
    name: str


@dataclass(frozen=True)
class Resolution:
    """What NCBI's merges and deletions say of a requested taxid. ``taxid`` is the current one (``None``: deleted or unknown).
    ``status`` is :data:`CURRENT`, :data:`MERGED` (``taxid`` differs from ``requested``), :data:`DELETED` or :data:`UNKNOWN` (a
    taxid this dump has never heard of: a newer taxid than the pin, or not a taxid)."""

    requested: int
    taxid: int | None
    status: str


@dataclass(frozen=True)
class Lineage:
    """A taxon and its ancestors. ``nodes`` run from the root to the taxon and are empty when the taxid did not resolve
    (:attr:`resolution` says why)."""

    resolution: Resolution
    nodes: tuple[TaxNode, ...]

    @property
    def requested(self) -> int:
        return self.resolution.requested

    @property
    def taxid(self) -> int | None:
        return self.resolution.taxid

    @property
    def status(self) -> str:
        return self.resolution.status

    @property
    def found(self) -> bool:
        return bool(self.nodes)

    @property
    def taxon(self) -> TaxNode | None:
        return self.nodes[-1] if self.nodes else None

    def at_rank(self, rank: str) -> TaxNode | None:
        """The node of NCBI rank ``rank`` nearest the taxon (the taxon itself when it has that rank); ``None`` when the
        lineage has none. ``no rank`` and ``clade`` nodes repeat in a lineage: the nearest one is returned."""
        for node in reversed(self.nodes):
            if node.rank == rank:
                return node
        return None

    @property
    def species(self) -> TaxNode | None:
        return self.at_rank(RANK_SPECIES)

    @property
    def genus(self) -> TaxNode | None:
        return self.at_rank(RANK_GENUS)

    @property
    def family(self) -> TaxNode | None:
        return self.at_rank(RANK_FAMILY)

    @property
    def order(self) -> TaxNode | None:
        return self.at_rank(RANK_ORDER)

    def ranked(self) -> tuple[tuple[str, str], ...]:
        """``(rank, scientific name)`` of every node, root first, ``no rank`` nodes left out."""
        return tuple((node.rank, node.name) for node in self.nodes if node.rank != "no rank")


@dataclass(frozen=True)
class NameMatch:
    """One row of ``names.dmp`` that a name matched: the taxon it names, the class of the name as NCBI gives it, the name as
    NCBI spells it, and the taxon's own scientific name and rank."""

    taxid: int
    name_class: str
    name: str
    scientific_name: str
    rank: str


@dataclass(frozen=True)
class NameLookup:
    """The matches of one name, best class first and by taxid within a class (the order is fixed)."""

    query: str
    matches: tuple[NameMatch, ...]

    @property
    def taxids(self) -> tuple[int, ...]:
        """The distinct taxids, in the order of the matches."""
        return tuple(dict.fromkeys(match.taxid for match in self.matches))

    @property
    def status(self) -> str:
        """``not_found``, ``unique`` (one taxid, by whatever class) or ``ambiguous`` (several taxids: the caller decides, with
        the classes and the lineages, or with a reviewed table; nothing is picked here)."""
        taxids = self.taxids
        return "not_found" if not taxids else "unique" if len(taxids) == 1 else "ambiguous"

    @property
    def unique(self) -> NameMatch | None:
        """The best match when the name names one taxon only."""
        return self.matches[0] if self.status == "unique" else None

    @property
    def scientific(self) -> tuple[NameMatch, ...]:
        """The matches that are the taxon's scientific name."""
        return tuple(match for match in self.matches if match.name_class == SCIENTIFIC_NAME)


# --------------------------------------------------------------------------------------------------------------------
# The index


_SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE ranks(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE name_classes(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE nodes(taxid INTEGER PRIMARY KEY, parent INTEGER NOT NULL, rank INTEGER NOT NULL, name TEXT NOT NULL);
CREATE TABLE names(
    key TEXT NOT NULL, taxid INTEGER NOT NULL, class INTEGER NOT NULL, name TEXT,
    PRIMARY KEY(key, taxid, class)
) WITHOUT ROWID;
CREATE TABLE merged(old INTEGER PRIMARY KEY, new INTEGER NOT NULL);
CREATE TABLE deleted(taxid INTEGER PRIMARY KEY);
"""
#: ``names.name`` is NULL for a scientific name: it is the ``nodes.name`` of the same taxid (one copy of the 3.0 million names).
_META_KEYS = ("index_format", "nodes", "names", "merged", "deleted")


def _connect_read_only(path: Path) -> sqlite3.Connection:
    uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
    try:
        return sqlite3.connect(uri, uri=True, check_same_thread=False)
    except sqlite3.Error as exc:
        raise TaxonomyNotInstalled(f"The taxonomy index {path} cannot be opened ({exc}). {SETUP_HINT}") from exc


def read_index_meta(path: Path) -> dict[str, str]:
    """The ``meta`` table of an index (what was built, from which archive), read without opening the rest. A file that is
    not an index of this package's format is a :class:`TaxonomyNotInstalled`."""
    if not path.is_file():
        raise TaxonomyNotInstalled(f"The taxonomy index {path} is missing. {SETUP_HINT}{asset_root_hint(TOOL)}")
    with closing(_connect_read_only(path)) as connection:
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            meta = dict(connection.execute("SELECT key, value FROM meta"))
        except sqlite3.Error as exc:
            raise TaxonomyNotInstalled(f"{path} is not a taxonomy index ({exc}). {SETUP_HINT}") from exc
    if version != INDEX_FORMAT or meta.get("index_format") != str(INDEX_FORMAT):
        raise TaxonomyNotInstalled(
            f"{path} has index format {meta.get('index_format')} (user_version {version}); this package reads {INDEX_FORMAT}. {SETUP_HINT}"
        )
    missing = [key for key in _META_KEYS if key not in meta]
    if missing:
        raise TaxonomyNotInstalled(f"{path} lacks the meta rows {', '.join(missing)}. {SETUP_HINT}")
    return meta


class Taxonomy:
    """The installed taxonomy, read-only. Open it once per run (:meth:`open_installed`); it is safe to share between threads
    (one connection behind a lock), and its lookups are cached."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._meta = read_index_meta(self.path)
        self._lock = threading.RLock()
        self._connection = _connect_read_only(self.path)
        try:
            self._connection.execute("PRAGMA mmap_size = 536870912")
            self._ranks = dict(self._connection.execute("SELECT id, name FROM ranks"))
            self._classes = dict(self._connection.execute("SELECT id, name FROM name_classes"))
        except sqlite3.Error as exc:
            self._connection.close()
            raise TaxonomyFormatError(f"{self.path} is damaged ({exc}). {SETUP_HINT}") from exc
        self._class_ids = {name: ident for ident, name in self._classes.items()}
        self._nodes: dict[int, TaxNode | None] = {}
        self._lineages: dict[int, Lineage] = {}

    @classmethod
    def open_installed(cls) -> Taxonomy:
        """The index ``funsuite setup --tools taxdump`` installed in the asset root. A run that needs it has verified it
        before (``check_tool_health("taxdump")``); a missing or foreign index is a :class:`TaxonomyNotInstalled` naming setup."""
        return cls(taxdump_root() / INDEX_FILE)

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> Taxonomy:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ---- provenance

    def provenance(self) -> dict[str, str]:
        """What the index was built from (``source_name``, ``source_sha256``, ``snapshot_date``, ``source_url``, ...) and its
        counts, as recorded when it was built. A report records the archive's name and sha256 beside any lineage it drew."""
        return dict(self._meta)

    # ---- taxids

    def node(self, taxid: Any) -> TaxNode | None:
        """The taxon with exactly this taxid, or ``None``. A merged or deleted taxid has no node: see :meth:`resolve`."""
        key = as_taxid(taxid)
        with self._lock:
            if key in self._nodes:
                return self._nodes[key]
            row = self._connection.execute("SELECT parent, rank, name FROM nodes WHERE taxid = ?", (key,)).fetchone()
            node = TaxNode(key, row[0], self._ranks[row[1]], row[2]) if row else None
            if len(self._nodes) >= CACHE_LIMIT:
                self._nodes.clear()
            self._nodes[key] = node
            return node

    def resolve(self, taxid: Any) -> Resolution:
        """The current taxid of ``taxid`` (``merged.dmp`` followed), or why there is none: ``deleted`` (``delnodes.dmp``) or
        ``unknown``. A build accepts a merge only into a taxon, so one step is the whole chain."""
        requested = as_taxid(taxid)
        if self.node(requested) is not None:
            return Resolution(requested, requested, CURRENT)
        with self._lock:
            row = self._connection.execute("SELECT new FROM merged WHERE old = ?", (requested,)).fetchone()
            if row is not None:
                return Resolution(requested, row[0], MERGED)
            deleted = self._connection.execute("SELECT 1 FROM deleted WHERE taxid = ?", (requested,)).fetchone()
        return Resolution(requested, None, DELETED if deleted else UNKNOWN)

    def lineage(self, taxid: Any) -> Lineage:
        """The lineage of ``taxid``, root first, after resolving a merged taxid. A deleted or unknown taxid gives a lineage with
        no nodes and its status."""
        requested = as_taxid(taxid)
        with self._lock:
            cached = self._lineages.get(requested)
            if cached is not None:
                return cached
            resolution = self.resolve(requested)
            nodes: list[TaxNode] = []
            current = self.node(resolution.taxid) if resolution.taxid is not None else None
            while current is not None:
                nodes.append(current)
                if current.parent == current.taxid:
                    break
                if len(nodes) > MAX_DEPTH:
                    raise TaxonomyFormatError(f"the lineage of taxid {requested} is deeper than {MAX_DEPTH}: the index is damaged. {SETUP_HINT}")
                current = self.node(current.parent)
                if current is None:
                    raise TaxonomyFormatError(f"taxid {nodes[-1].taxid} has the parent {nodes[-1].parent}, which is not in the index. {SETUP_HINT}")
            lineage = Lineage(resolution, tuple(reversed(nodes)))
            if len(self._lineages) >= CACHE_LIMIT:
                self._lineages.clear()
            self._lineages[requested] = lineage
            return lineage

    def species(self, taxid: Any) -> TaxNode | None:
        return self.lineage(taxid).species

    def genus(self, taxid: Any) -> TaxNode | None:
        return self.lineage(taxid).genus

    def family(self, taxid: Any) -> TaxNode | None:
        return self.lineage(taxid).family

    def order(self, taxid: Any) -> TaxNode | None:
        return self.lineage(taxid).order

    # ---- names

    def find(self, name: str, classes: Iterable[str] | None = TAXON_NAME_CLASSES) -> NameLookup:
        """The taxa a name names, by ``names.dmp``'s name classes. ``classes`` are the classes matched, best first, by default
        :data:`TAXON_NAME_CLASSES` (the scientific name and the other names of the taxon); ``None`` matches every indexed
        class. The match is exact on :func:`normalise_name`; the answer lists every taxon (a homonym, or a synonym of one taxon
        that is the scientific name of another) and picks none."""
        key = normalise_name(name)
        wanted = list(classes) if classes is not None else None
        with self._lock:
            rows = self._connection.execute(
                "SELECT names.taxid, names.class, names.name, nodes.name, nodes.rank FROM names "
                "JOIN nodes ON nodes.taxid = names.taxid WHERE names.key = ?",
                (key,),
            ).fetchall()
        matches = []
        for taxid, class_id, text, scientific, rank_id in rows:
            name_class = self._classes[class_id]
            if wanted is not None and name_class not in wanted:
                continue
            matches.append(NameMatch(taxid, name_class, text if text is not None else scientific, scientific, self._ranks[rank_id]))
        order = {name_class: position for position, name_class in enumerate(wanted)} if wanted is not None else {}
        matches.sort(key=lambda match: (order.get(match.name_class, len(order)), match.name_class, match.taxid))
        return NameLookup(name, tuple(matches))


# --------------------------------------------------------------------------------------------------------------------
# Building the index (funsuite setup; offline: the files come from the caller)


class _Member:
    """One file of the dump read as records, with what was read of it (size, sha256, lines) for the manifest."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.size = 0
        self.lines = 0
        self._digest = hashlib.sha256()

    def records(self, stream: IO[bytes], fields: int) -> Iterator[list[str]]:
        """The records of the file: the fields of each line, at least ``fields`` of them. A line that is not NCBI's
        ``\\t|\\t``-delimited record, or not UTF-8, is a :class:`TaxonomyFormatError` naming the line."""
        for number, raw in enumerate(stream, 1):
            self._digest.update(raw)
            self.size += len(raw)
            self.lines = number
            try:
                line = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise TaxonomyFormatError(f"{self.name}:{number}: not UTF-8 ({exc})") from exc
            if not line.endswith("\t|\n"):
                raise TaxonomyFormatError(f"{self.name}:{number}: a record does not end with tab, vertical bar, newline: {line[:80]!r}")
            parts = line[:-3].split("\t|\t")
            if len(parts) < fields:
                raise TaxonomyFormatError(f"{self.name}:{number}: {len(parts)} field(s), at least {fields} expected: {line[:80]!r}")
            yield parts

    def info(self) -> dict[str, Any]:
        return {"size": self.size, "sha256": self._digest.hexdigest(), "lines": self.lines}


def _taxid_field(member: _Member, what: str, text: str) -> int:
    try:
        return int(text)
    except ValueError as exc:
        raise TaxonomyFormatError(f"{member.name}:{member.lines}: {what} {text!r} is not a taxid") from exc


def _batches(rows: Iterable[tuple[Any, ...]], size: int = 100_000) -> Iterator[list[tuple[Any, ...]]]:
    batch: list[tuple[Any, ...]] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def build_index(
    open_member: Callable[[str], IO[bytes]],
    target: Path,
    *,
    meta: Mapping[str, str],
    work_dir: Path,
) -> dict[str, Any]:
    """Build the index ``target`` from the four dump files that ``open_member(name)`` opens as binary streams (the member of
    the pinned archive: nothing is extracted to disk; a test gives plain files). ``meta`` is recorded in the index (which
    archive, which date). ``work_dir`` holds a temporary database that is removed when the build ends, whether it succeeded or
    not (about 400 MB for the real dump: sorting 3.6 million names is done by SQLite, not in memory).

    The dump is checked as it is read and the build refuses what it would have to guess at: a line that is not a record, a
    taxon with no scientific name or with two, a parent that is not a taxon, a root that is not one taxon its own parent, a
    taxid that is both a node and merged or deleted, a merge into a taxid that is not a node (NCBI's merged.dmp has no chain: a
    later one that has would stop the build here, not be guessed at). A refused build leaves no file behind. Returns what the
    manifest records: per member its size, sha256 and lines, and the counts of the index."""
    target = Path(target)
    leftovers = (Path(work_dir) / "taxonomy-work.sqlite", target.with_name(f"{target.name}.part"))
    try:
        return _build_index(open_member, target, meta=meta, work_dir=Path(work_dir))
    except BaseException:
        for leftover in leftovers:
            leftover.unlink(missing_ok=True)
        raise


def _build_index(
    open_member: Callable[[str], IO[bytes]],
    target: Path,
    *,
    meta: Mapping[str, str],
    work_dir: Path,
) -> dict[str, Any]:
    """The build of :func:`build_index` (which removes what a failure leaves behind)."""
    target = Path(target)
    work_dir = Path(work_dir)
    work_path = work_dir / "taxonomy-work.sqlite"
    for stale in (target, work_path):
        stale.unlink(missing_ok=True)
    members = {name: _Member(name) for name in SOURCE_MEMBERS}
    with closing(sqlite3.connect(work_path)) as work:
        work.executescript(
            "PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;"
            "CREATE TABLE raw_nodes(taxid INTEGER PRIMARY KEY, parent INTEGER NOT NULL, rank INTEGER NOT NULL);"
            "CREATE TABLE raw_sci(taxid INTEGER PRIMARY KEY, name TEXT NOT NULL);"
            "CREATE TABLE raw_names(key TEXT NOT NULL, taxid INTEGER NOT NULL, class INTEGER NOT NULL, name TEXT);"
        )
        rank_ids: dict[str, int] = {}
        class_ids: dict[str, int] = {}
        excluded: dict[str, int] = {}
        indexed: dict[str, int] = {}

        member = members[NODES_FILE]
        with open_member(NODES_FILE) as stream:

            def node_rows() -> Iterator[tuple[int, int, int]]:
                for parts in member.records(stream, 3):
                    rank = rank_ids.setdefault(parts[2], len(rank_ids) + 1)
                    yield _taxid_field(member, "taxid", parts[0]), _taxid_field(member, "parent taxid", parts[1]), rank

            try:
                for batch in _batches(node_rows()):
                    work.executemany("INSERT INTO raw_nodes VALUES (?, ?, ?)", batch)
            except sqlite3.IntegrityError as exc:
                raise TaxonomyFormatError(f"{NODES_FILE}: a taxid is listed twice ({exc})") from exc

        member = members[NAMES_FILE]
        scientific_pending: list[tuple[int, str]] = []
        with open_member(NAMES_FILE) as stream:

            def name_rows() -> Iterator[tuple[str, int, int, str | None]]:
                for parts in member.records(stream, 4):
                    taxid = _taxid_field(member, "taxid", parts[0])
                    name_class = parts[3]
                    if name_class in EXCLUDED_NAME_CLASSES:
                        excluded[name_class] = excluded.get(name_class, 0) + 1
                        continue
                    indexed[name_class] = indexed.get(name_class, 0) + 1
                    class_id = class_ids.setdefault(name_class, len(class_ids) + 1)
                    if name_class == SCIENTIFIC_NAME:
                        scientific_pending.append((taxid, parts[1]))
                        yield normalise_name(parts[1]), taxid, class_id, None
                    else:
                        yield normalise_name(parts[1]), taxid, class_id, parts[1]

            for batch in _batches(name_rows()):
                work.executemany("INSERT INTO raw_names VALUES (?, ?, ?, ?)", batch)
                try:
                    work.executemany("INSERT INTO raw_sci VALUES (?, ?)", scientific_pending)
                except sqlite3.IntegrityError as exc:
                    raise TaxonomyFormatError(f"{NAMES_FILE}: a taxon has more than one scientific name ({exc})") from exc
                scientific_pending.clear()
        if SCIENTIFIC_NAME not in class_ids:
            raise TaxonomyFormatError(f"{NAMES_FILE} has no '{SCIENTIFIC_NAME}' line")
        work.commit()

        index_path = target.with_name(f"{target.name}.part")
        index_path.unlink(missing_ok=True)
        with closing(sqlite3.connect(index_path)) as index:
            index.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;" + _SCHEMA)
            index.execute("ATTACH DATABASE ? AS w", (str(work_path),))
            index.executemany("INSERT INTO ranks VALUES (?, ?)", [(ident, name) for name, ident in rank_ids.items()])
            index.executemany("INSERT INTO name_classes VALUES (?, ?)", [(ident, name) for name, ident in class_ids.items()])
            index.execute(
                "INSERT INTO nodes SELECT n.taxid, n.parent, n.rank, s.name FROM w.raw_nodes n JOIN w.raw_sci s ON s.taxid = n.taxid ORDER BY n.taxid"
            )
            node_count = index.execute("SELECT count(*) FROM nodes").fetchone()[0]
            raw_nodes = index.execute("SELECT count(*) FROM w.raw_nodes").fetchone()[0]
            if node_count != raw_nodes:
                raise TaxonomyFormatError(f"{raw_nodes - node_count} taxon(s) of {NODES_FILE} have no scientific name in {NAMES_FILE}")
            orphans = index.execute(
                "SELECT n.taxid, n.parent FROM nodes n LEFT JOIN nodes p ON p.taxid = n.parent WHERE p.taxid IS NULL LIMIT 3"
            ).fetchall()
            if orphans:
                raise TaxonomyFormatError(f"{NODES_FILE}: taxid {orphans[0][0]} has the parent {orphans[0][1]}, which is not a taxon")
            roots = index.execute("SELECT taxid FROM nodes WHERE parent = taxid").fetchall()
            if len(roots) != 1:
                raise TaxonomyFormatError(f"{NODES_FILE}: {len(roots)} taxa are their own parent, exactly one (the root) is expected")
            index.execute(
                "INSERT OR IGNORE INTO names SELECT key, taxid, class, name FROM w.raw_names ORDER BY key, taxid, class, name"
            )
            raw_name_count = index.execute("SELECT count(*) FROM w.raw_names").fetchone()[0]
            name_count = index.execute("SELECT count(*) FROM names").fetchone()[0]
            index.commit()
            index.execute("DETACH DATABASE w")
            merged_count = _fill_pairs(index, members[MERGED_FILE], open_member, "merged", 2)
            deleted_count = _fill_pairs(index, members[DELNODES_FILE], open_member, "deleted", 1)
            clashes = index.execute("SELECT count(*) FROM merged m JOIN nodes n ON n.taxid = m.old").fetchone()[0]
            clashes += index.execute("SELECT count(*) FROM deleted d JOIN nodes n ON n.taxid = d.taxid").fetchone()[0]
            if clashes:
                raise TaxonomyFormatError(f"{clashes} taxid(s) are both a taxon and merged or deleted")
            dangling = index.execute("SELECT count(*) FROM merged m LEFT JOIN nodes n ON n.taxid = m.new WHERE n.taxid IS NULL").fetchone()[0]
            if dangling:
                raise TaxonomyFormatError(f"{MERGED_FILE}: {dangling} taxid(s) are merged into a taxid that is not a taxon")
            counts = {
                "nodes": node_count,
                "names": name_count,
                "names_read_indexed": raw_name_count,
                "names_duplicate_keys": raw_name_count - name_count,
                "merged": merged_count,
                "deleted": deleted_count,
            }
            record = {key: str(value) for key, value in meta.items()}
            record.update(
                {
                    "index_format": str(INDEX_FORMAT),
                    "nodes": str(node_count),
                    "names": str(name_count),
                    "merged": str(merged_count),
                    "deleted": str(deleted_count),
                }
            )
            index.executemany("INSERT INTO meta VALUES (?, ?)", sorted(record.items()))
            index.execute(f"PRAGMA user_version = {INDEX_FORMAT}")
            index.commit()
    work_path.unlink(missing_ok=True)
    index_path.replace(target)
    return {
        "members": {name: members[name].info() for name in SOURCE_MEMBERS},
        "counts": counts,
        "ranks": sorted(rank_ids),
        "name_classes_indexed": dict(sorted(indexed.items())),
        "name_classes_not_indexed": dict(sorted(excluded.items())),
    }


def _fill_pairs(index: sqlite3.Connection, member: _Member, open_member: Callable[[str], IO[bytes]], table: str, fields: int) -> int:
    """``merged.dmp`` (old, new) or ``delnodes.dmp`` (taxid) into its table; the number of rows."""
    with open_member(member.name) as stream:

        def rows() -> Iterator[tuple[int, ...]]:
            for parts in member.records(stream, fields):
                yield tuple(_taxid_field(member, "taxid", text) for text in parts[:fields])

        try:
            for batch in _batches(rows()):
                index.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' * fields)})", batch)
        except sqlite3.IntegrityError as exc:
            raise TaxonomyFormatError(f"{member.name}: a taxid is listed twice ({exc})") from exc
    return int(index.execute(f"SELECT count(*) FROM {table}").fetchone()[0])


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


__all__ = [
    "CURRENT",
    "DELETED",
    "EXCLUDED_NAME_CLASSES",
    "INDEX_FILE",
    "INDEX_FORMAT",
    "Lineage",
    "MANIFEST_FILE",
    "MERGED",
    "NameLookup",
    "NameMatch",
    "Resolution",
    "SCIENTIFIC_NAME",
    "SOURCE_MEMBERS",
    "TAXON_NAME_CLASSES",
    "TOOL",
    "TaxNode",
    "Taxonomy",
    "TaxonomyError",
    "TaxonomyFormatError",
    "TaxonomyNotInstalled",
    "UNKNOWN",
    "as_taxid",
    "build_index",
    "normalise_name",
    "read_index_meta",
    "sha256_file",
    "taxdump_root",
]
