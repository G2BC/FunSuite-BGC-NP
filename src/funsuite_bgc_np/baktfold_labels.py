"""The label tables for the hits of Baktfold's structure search: the family and superfamily identifiers of each target (T786, split of T287; the annotator that reads them is split (b)).

A Baktfold hit names its **target** and nothing else: ``AF-Q9NUD5-F1-model_v6`` (an AFDBClusters representative), ``AF-P0DX11-F1-model_v6`` (a Swiss-Prot AlphaFold model),
``2hmf-assembly1.cif.gz_D`` (a PDB chain) or ``13pkA02`` / ``af_A0A023GPK8_21_130_2.60.40.10`` (a CATH domain). The label a hit gives a dark protein (the user's decision of
2026-11-12, T287 "G4") is the set of **units** of the best informative hit's target, and this module builds, at setup, the table that tells them:

* **family level**: ``pf`` (a Pfam family) and ``ipf`` (an InterPro entry of type Family, Domain or Repeat);
* **superfamily level**: ``clan`` (a Pfam clan; a family with no clan is its own clan, so a shared family is always a shared clan-level unit), ``cath`` (a CATH superfamily, from a
  CATH-Gene3D ``G3DSA:`` signature), ``ssf`` (a SCOP superfamily of SUPERFAMILY, ``SSF...``) and ``isf`` (an InterPro entry of type Homologous_superfamily).

They are the units of the study of T287 (``a11lib.Labeler.units_from``) and :func:`expand_units` gives them in that form.

**The sources** (every one pinned by size and a checksum in :data:`INPUTS`, one release of each, none newer than the installed InterProScan's):

* InterPro **110.0**'s ``protein2ipr.dat.gz`` (13.3 GB, md5 pinned; CC0): for every UniProtKB accession, one line per match of a member-database signature that InterPro has
  integrated: ``accession, IPR id, IPR name, signature id, start, end``. It is **streamed once** and filtered to the UniProt accessions that the installed Baktfold database names
  (:func:`baktfold_accessions`: the cluster representatives of AFDBClusters, the Swiss-Prot models and the UniProt entry of every PDB chain, 3.66 million), **never stored whole**
  (the OrthoDB precedent of ``gene_prediction/evidence_sets.py``); only the deduplicated units of each accession are kept (no coordinates, no names of matches);
* InterPro 110.0's ``entry.list`` (3.0 MB): the type of each InterPro entry (Family, Domain, Repeat, Homologous_superfamily, Conserved_site ...) and its name;
* Pfam **38.2**'s ``Pfam-A.clans.tsv.gz`` (0.55 MB; CC0): the clan of each family and the names of families and clans;
* the CATH superfamily of every CATH target, and the UniProt entry of every PDB chain, are read from Baktfold's own ``baktfold.db`` (no download).

**Why 110.0 and 38.2.** It is the one release the rest of the pipeline already speaks: the installed InterProScan is InterPro 110.0 with Pfam 38.2 (``funsuite setup --tools interproscan``),
so the identifiers a dark protein is given are in the release of every other InterPro identifier of the same report; the study's truth labels and its calibration (precision
0.991 at the chosen setting) were made with it; and InterPro keeps every release under ``releases/<n>/`` (the pins do not rot, as ``current_release`` would). InterPro 111.0 (5 November
2026) integrated Pfam 39.0, which adds 18,073 signatures (30,134 -> 53,275: the file is 3 % larger and the table would name families the installed Pfam 38.2 does not know);
moving to it is a change of the pins of :data:`INPUTS` and a new run of the acceptance check, not of the code. The three files are of one release, never mixed.

**The pre-flight** (:func:`check_baktfold_labels_health`) verifies and downloads nothing: the manifest ``funsuite setup`` wrote last, the pins it records (so a FunSuite with other pins asks for
setup again), the ``baktfold.db`` it was made from (by the pinned sha256 of the Baktfold files table) and the sizes of the two tables (``deep``: their content hashes, which setup and
``--check-only`` add). **Offline at run time**: :func:`read_accession_units` and :func:`label_targets` read the installed files only.

**What a unit is not.** A unit is an identifier, not an annotation: this module transfers nothing and sets no level (the rule that turns the best informative hit's units into a claim is
split (b)'s). The rule that assigns a unit to an accession (which signatures and entry types count) is FunSuite's and carries ``method`` :data:`METHOD`. Signatures InterPro has not
integrated are not in ``protein2ipr.dat``, so a Pfam, Gene3D or SUPERFAMILY signature that InterPro left out of every entry gives no unit; accessions UniProt has removed since the
AlphaFold release are absent from the file and stay unlabelled (counted in the manifest).

**Licences.** InterPro and Pfam: CC0 1.0 (InterPro documentation, "License": "All of the InterPro, Pfam, PRINTS and SFLD downloadable data provided on the InterPro website is freely
available" under CC0; "The included scanning tools and signature collections may be under different license terms"). The table keeps identifiers only, no sequence, model or match
position; the SUPERFAMILY and CATH-Gene3D identifiers in it are reported in ``docs/third_party_licenses.md`` for the public-release review.
"""

from __future__ import annotations

import gzip
import hashlib
import http.client
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import zlib
from collections import Counter, deque
from concurrent.futures import Future, ThreadPoolExecutor
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, BinaryIO

from . import baktfold as _baktfold
from .tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root

TOOL = "baktfold_labels"
LABELS_DIR_VAR = asset_dir_variable(TOOL)
MANIFEST = "funsuite_baktfold_labels_manifest.json"
TARGET_UNITS_FILE = "target_units.tsv.gz"
UNITS_FILE = "units.tsv"
INPUTS_DIR = "inputs"
#: The rule that turns an accession's InterPro matches into units: bump it when the mapping below changes (it is in the manifest and the pre-flight compares it).
RULE_VERSION = "1"
#: The provenance label of every unit: InterPro's match table read by FunSuite's mapping (a signature id to a unit, an entry type to a level).
METHOD = "funsuite-heuristic:baktfold-target-units"

INTERPRO_RELEASE = "110.0"
PFAM_RELEASE = "38.2"
INTERPRO_BASE_URL = f"https://ftp.ebi.ac.uk/pub/databases/interpro/releases/{INTERPRO_RELEASE}"
PFAM_BASE_URL = f"https://ftp.ebi.ac.uk/pub/databases/Pfam/releases/Pfam{PFAM_RELEASE}"
LICENCE = "CC0 1.0 (InterPro and Pfam data, InterPro documentation 'License'); identifiers only"


@dataclass(frozen=True)
class InputPin:
    """One downloaded input: where it is, its size, the checksum the server or the pin gives (``md5`` or ``sha256``) and the name it has in the asset root's ``inputs/``."""

    name: str
    url: str
    size: int
    algorithm: str  # "md5" | "sha256"
    digest: str


#: The three inputs. ``protein2ipr.dat.gz`` is streamed and not stored; the two small files are kept in ``<root>/inputs/`` so that a rebuild asks the network for the big file alone.
#: Size and md5 of the big file are the server's (``Content-Length`` and ``protein2ipr.dat.gz.md5`` of 2026-11-12, last modified 2026-08-31); the sha256 of the small files are FunSuite's pins.
PROTEIN2IPR = InputPin(
    name="protein2ipr.dat.gz",
    url=f"{INTERPRO_BASE_URL}/protein2ipr.dat.gz",
    size=13_345_597_962,
    algorithm="md5",
    digest="abcd58e609b5973b7ef33971bc7c4f63",
)
ENTRY_LIST = InputPin(
    name="entry.list",
    url=f"{INTERPRO_BASE_URL}/entry.list",
    size=2_989_742,
    algorithm="sha256",
    digest="1d247a42670d4a2913cec9f2a58813135c736d65128c1078d9c5eac797ffef1c",
)
PFAM_CLANS = InputPin(
    name="Pfam-A.clans.tsv.gz",
    url=f"{PFAM_BASE_URL}/Pfam-A.clans.tsv.gz",
    size=553_777,
    algorithm="sha256",
    digest="86062b7ef1a0e0caee0c28cef479ac0d294c80789c51cbf75e513b368ce3a6f6",
)
INPUTS: tuple[InputPin, ...] = (PROTEIN2IPR, ENTRY_LIST, PFAM_CLANS)

#: The InterPro entry types (``entry.list``) that give a unit, and the unit: a Family, Domain or Repeat entry is a family-level unit, a Homologous_superfamily entry a superfamily-level one.
FAMILY_ENTRY_TYPES = frozenset({"Family", "Domain", "Repeat"})
SUPERFAMILY_ENTRY_TYPE = "Homologous_superfamily"
#: Unit tags by level (the study's): the family level and the superfamily level.
FAMILY_TAGS: tuple[str, ...] = ("pf", "ipf")
SUPERFAMILY_TAGS: tuple[str, ...] = ("clan", "cath", "ssf", "isf")
#: The tags a stored unit has (``clan`` is derived from ``pf`` when the units are read).
STORED_TAGS: tuple[str, ...] = ("pf", "ipf", "cath", "ssf", "isf")

Unit = tuple[str, str]

BAKTFOLD_DATABASES = _baktfold.BAKTFOLD_DATABASES
PF_SIGNATURE = re.compile(rb"^PF\d{5}$")
SSF_SIGNATURE = re.compile(rb"^SSF\d+$")
GENE3D_PREFIX = b"G3DSA:"
#: The target names of the databases (Baktfold's Foldseek headers).
AF_TARGET = re.compile(r"^AF-([A-Z0-9]+)(?:-\d+)?-F\d+-model")
PDB_TARGET = re.compile(r"^([0-9a-z]{4})-assembly\d+\.cif\.gz_(\S+)$")
#: A UniProt accession as the Baktfold tables hold it (a sanity bound on what the filter looks for).
UNIPROT_ACCESSION = re.compile(r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$")

READ_BLOCK = 1 << 22
PROGRESS_SECONDS = 60.0
#: The ranged download of ``protein2ipr.dat.gz``: the server gives one connection about 1.5 MB/s (measured 2026-11-12), so the file is read as ranges of ``RANGE_BYTES`` over
#: ``DOWNLOAD_CONNECTIONS`` connections and put back in order, each range retried ``RANGE_RETRIES`` times (a break of one connection no longer costs the 13 GB already read).
DOWNLOAD_CONNECTIONS = 8
RANGE_BYTES = 16 << 20
RANGE_RETRIES = 6
RANGE_TIMEOUT_S = 120
FREE_SPACE_NEEDED = 2 << 30


class BaktfoldLabelsError(RuntimeError):
    """The label tables could not be built, or are not the pinned ones."""


class DownloadError(BaktfoldLabelsError):
    """A range of ``protein2ipr.dat.gz`` could not be fetched (after its retries), or the server does not honour ``Range``."""


# ---------------------------------------------------------------------------------------------
# Locations and pins
# ---------------------------------------------------------------------------------------------


def labels_root() -> Path:
    """The asset root: ``FUNSUITE_BAKTFOLD_LABELS_DIR`` or ``third_party/baktfold_labels`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(TOOL)


def target_units_path(root: Path | None = None) -> Path:
    return (root or labels_root()) / TARGET_UNITS_FILE


def units_path(root: Path | None = None) -> Path:
    return (root or labels_root()) / UNITS_FILE


def _setup_hint() -> str:
    return f"Run 'funsuite setup --tools {TOOL}' during installation.{asset_root_hint(TOOL)}"


def sha256_of(path: Path) -> str:
    return _baktfold.sha256_of(path)


@lru_cache(maxsize=1)
def expected_output() -> dict[str, Any]:
    """The pinned result of the build (``resources/baktfold_labels/expected_output.json``): the content hashes and the row counts that the pinned inputs and the pinned Baktfold database give.

    An empty ``{}`` while no build has been pinned (a maintainer's first run writes the file). A build that gives other numbers, or other bytes, is refused and nothing is installed."""
    text = (resources.files("funsuite_bgc_np") / "resources" / "baktfold_labels" / "expected_output.json").read_text(encoding="utf-8")
    data = json.loads(text)
    return data if isinstance(data, dict) else {}


def expected_output_sha256() -> str:
    text = (resources.files("funsuite_bgc_np") / "resources" / "baktfold_labels" / "expected_output.json").read_text(encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def baktfold_db_pin() -> _baktfold.FilePin:
    """The pin of ``baktfold.db`` in Baktfold's files table: the file the accessions, the CATH superfamilies and the PDB chains are read from."""
    return _baktfold.pinned_files()["baktfold.db"]


def input_pin_dict(pin: InputPin) -> dict[str, Any]:
    return {"name": pin.name, "url": pin.url, "bytes": pin.size, pin.algorithm: pin.digest}


# ---------------------------------------------------------------------------------------------
# The accessions Baktfold's targets name
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class AccessionSet:
    """The UniProt accessions the installed Baktfold database names, with where each source adds them and the hash of the sorted list."""

    accessions: frozenset[str]
    counts: dict[str, int]
    sha256: str


def open_baktfold_db(root: Path) -> sqlite3.Connection:
    path = root / "baktfold.db"
    if not path.is_file():
        raise BaktfoldLabelsError(f"Baktfold's database {path} is missing: install it first. Run 'funsuite setup --tools baktfold'.{asset_root_hint('baktfold')}")
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def baktfold_accessions(baktfold_root: Path) -> AccessionSet:
    """The UniProt accessions of the targets of the four databases: the ``afdbclusters`` and ``swissprot`` tables of ``baktfold.db`` (an AlphaFold model is named by its UniProt accession)
    and the UniProt entry of every PDB chain (``pdb_chain.uniprot``, an isoform suffix removed). A CATH domain needs none (its superfamily is in the same file)."""
    connection = open_baktfold_db(baktfold_root)
    try:
        found: dict[str, set[str]] = {"afdbclusters": set(), "swissprot": set(), "pdb": set()}
        for table in ("afdbclusters", "swissprot"):
            found[table].update(row[0] for row in connection.execute(f"SELECT id FROM {table}"))
        found["pdb"].update(row[0].split("-")[0] for row in connection.execute("SELECT uniprot FROM pdb_chain WHERE uniprot IS NOT NULL AND uniprot != ''"))
    finally:
        connection.close()
    every: set[str] = set().union(*found.values())
    bad = sorted(accession for accession in every if not UNIPROT_ACCESSION.match(accession))
    if bad:
        raise BaktfoldLabelsError(f"{len(bad)} identifier(s) of Baktfold's database are not UniProt accessions, e.g. {bad[:3]}: this is not the pinned baktfold.db.")
    digest = hashlib.sha256()
    for accession in sorted(every):
        digest.update(accession.encode("ascii") + b"\n")
    counts = {name: len(values) for name, values in found.items()}
    counts["all"] = len(every)
    return AccessionSet(frozenset(every), counts, digest.hexdigest())


def cath_superfamily_names(baktfold_root: Path) -> dict[str, str]:
    """``{superfamily code: name}`` from the ``cath`` table of ``baktfold.db`` (the name of the domain with the smallest id of each code, so it does not depend on the row order)."""
    connection = open_baktfold_db(baktfold_root)
    try:
        names: dict[str, str] = {}
        for code, product in connection.execute("SELECT cath_class, product FROM cath ORDER BY id"):
            names.setdefault(code, product)
    finally:
        connection.close()
    return names


# ---------------------------------------------------------------------------------------------
# The small inputs
# ---------------------------------------------------------------------------------------------


def parse_entry_list(text: str) -> dict[str, tuple[str, str]]:
    """InterPro's ``entry.list`` (``ENTRY_AC<TAB>ENTRY_TYPE<TAB>ENTRY_NAME``, one header line) as ``{IPR id: (type, name)}``."""
    entries: dict[str, tuple[str, str]] = {}
    lines = text.splitlines()
    if not lines or lines[0].split("\t")[:3] != ["ENTRY_AC", "ENTRY_TYPE", "ENTRY_NAME"]:
        raise BaktfoldLabelsError("entry.list does not start with the header ENTRY_AC, ENTRY_TYPE, ENTRY_NAME: it is not InterPro's entry list.")
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) < 3 or not cells[0].startswith("IPR"):
            raise BaktfoldLabelsError(f"entry.list line {number} is not an entry: {line[:120]!r}")
        entries[cells[0]] = (cells[1], cells[2])
    return entries


@dataclass(frozen=True)
class PfamFamily:
    family_id: str
    description: str
    clan: str | None


def parse_pfam_clans(text: str) -> tuple[dict[str, PfamFamily], dict[str, str]]:
    """Pfam's ``Pfam-A.clans.tsv`` (``accession, clan accession, clan name, family id, description``; the clan columns are empty for a family with no clan) as
    ``({PF accession: PfamFamily}, {clan accession: clan name})``."""
    families: dict[str, PfamFamily] = {}
    clans: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        cells = line.split("\t")
        if len(cells) != 5 or not re.match(r"^PF\d{5}$", cells[0]):
            raise BaktfoldLabelsError(f"Pfam-A.clans.tsv line {number} is not a Pfam family: {line[:120]!r}")
        clan = cells[1] or None
        families[cells[0]] = PfamFamily(cells[3], cells[4], clan)
        if clan:
            clans[clan] = cells[2]
    return families, clans


def read_pinned_text(path: Path, pin: InputPin) -> str:
    """The text of a small input in ``inputs/``, which must have its pinned size and sha256 (gunzipped when the name ends in ``.gz``)."""
    if not path.is_file() or path.stat().st_size != pin.size or sha256_of(path) != pin.digest:
        raise BaktfoldLabelsError(f"{path} is not the pinned {pin.name} ({pin.size} bytes, {pin.algorithm} {pin.digest[:12]}...): delete it and run 'funsuite setup --tools {TOOL}' again.")
    raw = path.read_bytes()
    if pin.name.endswith(".gz"):
        raw = gzip.decompress(raw)
    return raw.decode("utf-8")


# ---------------------------------------------------------------------------------------------
# The stream
# ---------------------------------------------------------------------------------------------


def iter_decompressed(source: BinaryIO, block_size: int = READ_BLOCK) -> Iterator[bytes]:
    """The decompressed blocks of a (possibly multi-member) gzip stream read from ``source``. A stream that is empty, is not gzip or ends before the end of its last member is a
    :class:`BaktfoldLabelsError` (a broken download)."""
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    fed = False  # bytes went into the current decoder and its member has not ended
    anything = False
    while True:
        chunk = source.read(block_size)
        if not chunk:
            break
        anything = True
        while chunk:
            try:
                data = decoder.decompress(chunk)
            except zlib.error as exc:
                raise BaktfoldLabelsError(f"The stream is not a gzip file ({exc}); nothing was installed.") from exc
            fed = not decoder.eof
            if data:
                yield data
            if decoder.eof:  # a member ended: the next one (concatenated gzip) starts in what is left
                chunk = decoder.unused_data
                decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            else:
                chunk = b""
    if not anything or fed:
        raise BaktfoldLabelsError("The gzip stream is empty or ended before the end of its last member (a broken download); nothing was installed. Run setup again.")


class RangedReader:
    """A read-only file object over ``url`` (``size`` bytes) that fetches ``chunk`` -byte HTTP ``Range`` requests on ``connections`` threads and returns the bytes in order.

    Each range is checked (status 206, ``Content-Range`` and length) and retried ``retries`` times with a growing pause; a range that never arrives, or a server that does not honour ``Range``,
    is a :class:`BaktfoldLabelsError`. At most ``connections`` + 1 ranges are held (about 150 MB). ``opener`` is ``urlopen``-shaped.
    """

    def __init__(
        self,
        url: str,
        size: int,
        opener: Opener | None = None,
        *,
        connections: int | None = None,
        chunk: int | None = None,
        retries: int | None = None,
        timeout: float | None = None,
        pause: Callable[[float], None] | None = None,
    ) -> None:
        self.url, self.size = url, size
        self.chunk = chunk if chunk is not None else RANGE_BYTES
        self.retries = retries if retries is not None else RANGE_RETRIES
        self.timeout = timeout if timeout is not None else RANGE_TIMEOUT_S
        self.pause = pause if pause is not None else (lambda seconds: time.sleep(seconds))
        self.opener = opener or urllib.request.urlopen
        self.connections = max(1, connections if connections is not None else DOWNLOAD_CONNECTIONS)
        self.pool = ThreadPoolExecutor(max_workers=self.connections, thread_name_prefix="funsuite-ranges")
        self.pending: deque[Future[bytes]] = deque()
        self.next_start = 0
        self.buffer = b""
        self.position = 0
        self.closed = threading.Event()

    def _fetch(self, start: int, end: int) -> bytes:
        want = end - start + 1
        last = "no attempt"
        for attempt in range(self.retries):
            if self.closed.is_set():
                raise DownloadError("the download was closed")
            try:
                request = urllib.request.Request(self.url, headers={"User-Agent": "FunSuite-BGC-NP", "Range": f"bytes={start}-{end}"})
                with self.opener(request, timeout=self.timeout) as response:
                    code = getattr(response, "status", None) or response.getcode()
                    if code != 206:
                        raise DownloadError(
                            f"{self.url} answered {code} to a Range request for bytes {start}-{end}; the server does not honour Range, so the stream cannot be read in parts."
                        )
                    got_range = response.headers.get("Content-Range", "") if getattr(response, "headers", None) is not None else ""
                    if got_range and not got_range.startswith(f"bytes {start}-{end}/"):
                        raise OSError(f"Content-Range {got_range!r} is not bytes {start}-{end}")
                    data = response.read()
                if len(data) != want:
                    raise OSError(f"{len(data)} bytes, not the {want} asked for")
                return data
            except DownloadError:
                raise
            except (OSError, http.client.HTTPException) as exc:  # URLError, timeouts, resets, short reads: try again
                last = f"{type(exc).__name__}: {exc}"
                if attempt + 1 == self.retries:
                    raise DownloadError(f"Failed to download {self.url} bytes {start}-{end} after {self.retries} attempts (last: {last}).") from exc
                self.pause(min(60.0, 2.0 * (attempt + 1)))
        raise DownloadError(f"Failed to download {self.url} bytes {start}-{end}: {last}")

    def _schedule(self) -> None:
        while len(self.pending) <= self.connections and self.next_start < self.size:
            start = self.next_start
            end = min(start + self.chunk, self.size) - 1
            self.pending.append(self.pool.submit(self._fetch, start, end))
            self.next_start = end + 1

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size
        parts: list[bytes] = []
        need = n
        while need > 0:
            if not self.buffer:
                self._schedule()
                if not self.pending:
                    break
                self.buffer = self.pending.popleft().result()
                self._schedule()
            take, self.buffer = self.buffer[:need], self.buffer[need:]
            parts.append(take)
            need -= len(take)
            self.position += len(take)
        return b"".join(parts)

    def close(self) -> None:
        self.closed.set()
        for future in self.pending:
            future.cancel()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def __enter__(self) -> RangedReader:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


@dataclass
class FilterResult:
    """What one pass over ``protein2ipr.dat`` found for the wanted accessions."""

    units: dict[bytes, tuple[int, ...]]  # accession -> sorted unit ids (an accession with matches and no unit has ())
    unit_names: list[str]  # unit id -> "tag:value"
    lines: int
    bytes: int
    wanted_lines: int
    ipr_not_in_entry_list: Counter[str]


def unit_ids_of(ipr: bytes, signature: bytes, entry_types: Mapping[bytes, str]) -> list[str]:
    """The units one line of ``protein2ipr.dat`` gives (the mapping :data:`RULE_VERSION` names): a Pfam signature ``PFnnnnn`` is ``pf:PFnnnnn``; a CATH-Gene3D signature ``G3DSA:x.y.z.w`` is
    ``cath:x.y.z.w``; a SUPERFAMILY signature ``SSFnnnnn`` is ``ssf:SSFnnnnn``; the InterPro entry is ``ipf:IPR...`` when its type is Family, Domain or Repeat and ``isf:IPR...`` when it is
    Homologous_superfamily, and no unit for any other type (a site, a conserved site, a PTM) or an entry that ``entry.list`` does not know. Any other signature gives no unit of its own."""
    found: list[str] = []
    if PF_SIGNATURE.match(signature):
        found.append("pf:" + signature.decode("ascii"))
    elif signature.startswith(GENE3D_PREFIX):
        found.append("cath:" + signature[len(GENE3D_PREFIX) :].decode("ascii"))
    elif SSF_SIGNATURE.match(signature):
        found.append("ssf:" + signature.decode("ascii"))
    entry_type = entry_types.get(ipr)
    if entry_type in FAMILY_ENTRY_TYPES:
        found.append("ipf:" + ipr.decode("ascii"))
    elif entry_type == SUPERFAMILY_ENTRY_TYPE:
        found.append("isf:" + ipr.decode("ascii"))
    return found


def filter_protein2ipr(
    blocks: Iterable[bytes],
    wanted: Collection[bytes],
    entry_types: Mapping[bytes, str],
    progress: Callable[[int, int], None] | None = None,
) -> FilterResult:
    """One pass over the decompressed blocks of ``protein2ipr.dat``: the units of every wanted accession.

    Lines of one accession are contiguous in InterPro's file (it is sorted); a group that comes back is merged. The file is never held: a block is split, the lines of an accession that is not
    wanted are skipped on a prefix test, and a wanted line must have the six columns of the format (a line that does not is a :class:`BaktfoldLabelsError` naming it).
    """
    wanted_set = wanted if isinstance(wanted, (set, frozenset)) else frozenset(wanted)
    index: dict[str, int] = {}
    names: list[str] = []
    cache: dict[tuple[bytes, bytes], tuple[int, ...]] = {}
    unknown: Counter[str] = Counter()
    result: dict[bytes, tuple[int, ...]] = {}
    carry = b""
    lines = nbytes = wanted_lines = 0
    previous: bytes | None = None
    previous_wanted = False
    group: set[int] = set()
    group_accession: bytes | None = None

    def commit() -> None:
        if group_accession is None:
            return
        merged = set(group)
        existing = result.get(group_accession)
        if existing:
            merged.update(existing)
        result[group_accession] = tuple(sorted(merged))

    def convert(ipr: bytes, signature: bytes) -> tuple[int, ...]:
        key = (ipr, signature)
        got = cache.get(key)
        if got is None:
            ids = []
            for unit in unit_ids_of(ipr, signature, entry_types):
                number = index.get(unit)
                if number is None:
                    number = index[unit] = len(names)
                    names.append(unit)
                ids.append(number)
            if ipr not in entry_types:
                unknown[ipr.decode("ascii", "replace")] += 1
            got = cache[key] = tuple(ids)
        return got

    for block in blocks:
        nbytes += len(block)
        data = carry + block if carry else block
        cut = data.rfind(b"\n")
        if cut < 0:
            carry = data
            continue
        carry = data[cut + 1 :]
        rows = data[:cut].split(b"\n")
        lines += len(rows)
        for line in rows:
            if previous is not None and line.startswith(previous):
                if not previous_wanted:
                    continue
            else:
                tab = line.find(b"\t")
                if tab <= 0:
                    raise BaktfoldLabelsError(f"protein2ipr.dat has a line with no accession: {line[:120]!r}")
                accession = line[:tab]
                previous = line[: tab + 1]
                if previous_wanted:
                    commit()
                group = set()
                previous_wanted = accession in wanted_set
                group_accession = accession if previous_wanted else None
                if not previous_wanted:
                    continue
            cells = line.split(b"\t")
            if len(cells) != 6:
                raise BaktfoldLabelsError(f"protein2ipr.dat has a line of {len(cells)} column(s), not the 6 of the format (accession, IPR id, IPR name, signature, start, end): {line[:160]!r}")
            wanted_lines += 1
            group.update(convert(cells[1], cells[3]))
        if progress is not None:
            progress(lines, nbytes)
    if carry:
        raise BaktfoldLabelsError(f"protein2ipr.dat ends in the middle of a line ({carry[:80]!r}): the download is broken; nothing was installed.")
    if previous_wanted:
        commit()
    return FilterResult(result, names, lines, nbytes, wanted_lines, unknown)


# ---------------------------------------------------------------------------------------------
# The tables
# ---------------------------------------------------------------------------------------------


def _gzip_deterministic(path: Path, payload: Iterable[bytes]) -> tuple[str, int, int]:
    """Write ``payload`` gzip-compressed (header time 0, no name) to ``path`` and return ``(sha256 of the content, content bytes, rows)``: the hash is of the content, so it does not depend on the zlib
    that compressed it."""
    digest = hashlib.sha256()
    size = rows = 0
    with path.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=6, mtime=0) as out:
        for piece in payload:
            out.write(piece)
            digest.update(piece)
            size += len(piece)
            rows += piece.count(b"\n")
    return digest.hexdigest(), size, rows


def render_target_units(result: FilterResult) -> Iterator[bytes]:
    """The rows of ``target_units.tsv.gz``: a header, then ``accession<TAB>unit,unit,...`` sorted by accession, the units sorted as text; accessions with no unit are not written."""
    yield b"accession\tunits\n"
    names = result.unit_names
    for accession in sorted(result.units):
        ids = result.units[accession]
        if not ids:
            continue
        yield accession + b"\t" + ",".join(sorted(names[i] for i in ids)).encode("ascii") + b"\n"


def render_units(
    used: Collection[str],
    families: Mapping[str, PfamFamily],
    clans: Mapping[str, str],
    entries: Mapping[str, tuple[str, str]],
    cath_names: Mapping[str, str],
) -> tuple[bytes, dict[str, int]]:
    """``units.tsv``: ``unit<TAB>name<TAB>short_name<TAB>clan`` for every unit the table uses and every clan of those families, sorted by unit. A Pfam family has its description, its Pfam id
    (``short_name``) and its clan; a clan its name; an InterPro entry its name; a CATH superfamily the name of its first domain in ``baktfold.db``; a SUPERFAMILY superfamily has none. Also
    returns the counts of units without a name or a clan source."""
    rows: dict[str, tuple[str, str, str]] = {}
    missing = {"pf_not_in_pfam_clans": 0, "ipr_not_in_entry_list": 0, "cath_without_name": 0}
    for unit in used:
        tag, _, value = unit.partition(":")
        if tag == "pf":
            family = families.get(value)
            if family is None:
                missing["pf_not_in_pfam_clans"] += 1
                rows[unit] = ("", "", "")
            else:
                rows[unit] = (family.description, family.family_id, family.clan or "")
                if family.clan:
                    rows[f"clan:{family.clan}"] = (clans.get(family.clan, ""), "", "")
        elif tag in ("ipf", "isf"):
            entry = entries.get(value)
            if entry is None:
                missing["ipr_not_in_entry_list"] += 1
            rows[unit] = (entry[1] if entry else "", "", "")
        elif tag == "cath":
            name = cath_names.get(value, "")
            if not name:
                missing["cath_without_name"] += 1
            rows[unit] = (name, "", "")
        else:
            rows[unit] = ("", "", "")
    lines = ["unit\tname\tshort_name\tclan"]
    for unit in sorted(rows):
        name, short, clan = rows[unit]
        lines.append("\t".join((unit, name.replace("\t", " "), short, clan)))
    return ("\n".join(lines) + "\n").encode("utf-8"), missing


# ---------------------------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------------------------

Opener = _baktfold.Opener


def _say(message: str, reporter: Any = None) -> None:
    _baktfold._say(message, reporter)


def _check_digest(path: Path, pin: InputPin) -> bool:
    if not path.is_file() or path.stat().st_size != pin.size:
        return False
    return pin.algorithm != "sha256" or sha256_of(path) == pin.digest


def fetch_small_inputs(root: Path, reporter: Any = None, opener: Opener | None = None) -> dict[str, Path]:
    """Download ``entry.list`` and ``Pfam-A.clans.tsv.gz`` into ``<root>/inputs/`` (resumable, each refused unless it has its pinned size and sha256); a file already in place and intact is kept."""
    folder = root / INPUTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for pin in (ENTRY_LIST, PFAM_CLANS):
        target = folder / pin.name
        if not _check_digest(target, pin):
            target.unlink(missing_ok=True)
            try:
                _baktfold.download_pinned(pin.url, target, pin.size, pin.digest, reporter, opener)
            except _baktfold.BaktfoldError as exc:
                raise BaktfoldLabelsError(str(exc).replace("'funsuite setup --tools baktfold'", f"'funsuite setup --tools {TOOL}'")) from exc
        paths[pin.name] = target
    return paths


def check_free_space(root: Path) -> None:
    probe = root
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if free < FREE_SPACE_NEEDED:
        raise BaktfoldLabelsError(
            f"Not enough free disk space for the Baktfold label tables: {free / 1e9:.1f} GB free at {probe}, {FREE_SPACE_NEEDED / 1e9:.1f} GB needed "
            f"(the tables are about 0.5 GB; the stream is never stored). Free the space or point {LABELS_DIR_VAR} at a larger disk, then run 'funsuite setup --tools {TOOL}' again."
        )


def baktfold_problems(baktfold_root: Path) -> list[str]:
    """What is wrong with the Baktfold installation the tables are read from: it must be installed and ``baktfold.db`` must be the pinned file (read: 244 MB)."""
    hint = f"Run 'funsuite setup --tools baktfold'.{asset_root_hint('baktfold')}"
    pin = baktfold_db_pin()
    path = baktfold_root / "baktfold.db"
    if _baktfold.read_manifest(baktfold_root) is None or not path.is_file():
        return [f"Baktfold is not installed ({baktfold_root / _baktfold.BAKTFOLD_MANIFEST} or baktfold.db is missing); the label tables are read from its database. {hint}"]
    if path.stat().st_size != pin.size or sha256_of(path) != pin.sha256:
        return [f"{path} is not the pinned Baktfold database file (size {pin.size}, sha256 {pin.sha256[:12]}...). {hint}"]
    return []


def build_tables(
    root: Path,
    baktfold_root: Path,
    stream: BinaryIO,
    reporter: Any = None,
    *,
    small: Mapping[str, Path] | None = None,
    source: str = "download",
    pins: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the tables in ``root`` from a gzip ``stream`` of ``protein2ipr.dat``, the small inputs in ``root/inputs`` and the Baktfold database at ``baktfold_root``.

    The stream is read once (size and md5 are checked at its end, and only then is anything installed); the filtered result is held in memory (about 1 GB for the pinned database) and written
    to ``target_units.tsv.gz`` and ``units.tsv`` through ``.part`` files; the manifest is written last, after the old one is removed, so an interrupted run leaves no manifest. When the
    package carries a pinned expected output (:func:`expected_output`), the result must equal it. Returns the manifest.
    """
    expected = dict(pins) if pins is not None else dict(expected_output())
    problems = baktfold_problems(baktfold_root)
    if problems:
        raise BaktfoldLabelsError("\n".join(problems))
    paths = dict(small) if small is not None else {pin.name: root / INPUTS_DIR / pin.name for pin in (ENTRY_LIST, PFAM_CLANS)}
    entries = parse_entry_list(read_pinned_text(paths[ENTRY_LIST.name], ENTRY_LIST))
    families, clans = parse_pfam_clans(read_pinned_text(paths[PFAM_CLANS.name], PFAM_CLANS))
    accession_set = baktfold_accessions(baktfold_root)
    cath_names = cath_superfamily_names(baktfold_root)
    wanted = frozenset(accession.encode("ascii") for accession in accession_set.accessions)
    _say(f"The installed Baktfold database names {accession_set.counts['all']:,} UniProt accessions ({accession_set.counts['afdbclusters']:,} AFDBClusters representatives, "
         f"{accession_set.counts['swissprot']:,} Swiss-Prot models, {accession_set.counts['pdb']:,} PDB-chain entries); filtering the stream to them...", reporter)

    reader = _baktfold._CountingReader(stream)
    started = time.monotonic()
    last = [started]

    def progress(lines: int, nbytes: int) -> None:
        now = time.monotonic()
        if now - last[0] >= PROGRESS_SECONDS:
            last[0] = now
            _say(f"{lines:,} lines read ({reader.size / 1e9:.1f} GB downloaded, {now - started:.0f} s)", reporter)

    entry_types = {key.encode("ascii"): value[0] for key, value in entries.items()}
    result = filter_protein2ipr(iter_decompressed(reader), wanted, entry_types, progress)
    reader.drain()
    if reader.size != PROTEIN2IPR.size or reader.md5.hexdigest() != PROTEIN2IPR.digest:
        raise BaktfoldLabelsError(
            f"The download of {PROTEIN2IPR.name} has {reader.size} bytes and md5 {reader.md5.hexdigest()}, not the pinned {PROTEIN2IPR.size} and {PROTEIN2IPR.digest} "
            f"(InterPro {INTERPRO_RELEASE}); nothing was installed."
        )
    with_units = sum(1 for ids in result.units.values() if ids)
    used = {result.unit_names[i] for ids in result.units.values() for i in ids}
    units_bytes, missing = render_units(used, families, clans, entries, cath_names)
    kinds = Counter(unit.partition(":")[0] for unit in used)
    counts = {
        "accessions_wanted": accession_set.counts["all"],
        "accessions_with_matches": len(result.units),
        "accessions_without_matches": accession_set.counts["all"] - len(result.units),
        "accessions_with_units": with_units,
        "accessions_with_matches_and_no_unit": len(result.units) - with_units,
        "units": len(used),
        "units_by_tag": {tag: kinds.get(tag, 0) for tag in STORED_TAGS},
        "ipr_entries_not_in_entry_list": len(result.ipr_not_in_entry_list),
        **missing,
    }
    stream_facts = {"lines": result.lines, "uncompressed_bytes": result.bytes, "lines_of_wanted_accessions": result.wanted_lines}

    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / MANIFEST
    manifest_path.unlink(missing_ok=True)
    part_units, part_table = (root / (name + ".part") for name in (UNITS_FILE, TARGET_UNITS_FILE))
    part_units.write_bytes(units_bytes)
    table_sha, table_bytes, table_rows = _gzip_deterministic(part_table, render_target_units(result))
    units_sha = hashlib.sha256(units_bytes).hexdigest()
    outputs = {
        TARGET_UNITS_FILE: {"content_sha256": table_sha, "content_bytes": table_bytes, "rows": table_rows - 1, "file_bytes": part_table.stat().st_size},
        UNITS_FILE: {"content_sha256": units_sha, "content_bytes": len(units_bytes), "rows": units_bytes.count(b"\n") - 1, "file_bytes": len(units_bytes)},
    }
    pinned = {key: expected.get(key) for key in ("protein2ipr", "target_units", "units") if key in expected}
    got = {"protein2ipr": stream_facts, "target_units": {k: outputs[TARGET_UNITS_FILE][k] for k in ("content_sha256", "content_bytes", "rows")}, "units": {k: outputs[UNITS_FILE][k] for k in ("content_sha256", "content_bytes", "rows")}}
    differences = [f"{key}: built {got[key]}, pinned {want}" for key, want in pinned.items() if got.get(key) != want]
    if expected.get("accessions") not in (None, {"count": accession_set.counts["all"], "sha256": accession_set.sha256}):
        differences.append(f"accessions: built {accession_set.counts['all']} / {accession_set.sha256[:12]}..., pinned {expected['accessions']}")
    if differences:
        part_units.unlink(missing_ok=True)
        part_table.unlink(missing_ok=True)
        raise BaktfoldLabelsError(
            "The tables built from the pinned inputs are not the pinned tables (resources/baktfold_labels/expected_output.json); nothing was installed:\n  - " + "\n  - ".join(differences)
        )
    os.replace(part_units, root / UNITS_FILE)
    os.replace(part_table, root / TARGET_UNITS_FILE)
    baktfold_manifest = _baktfold.read_manifest(baktfold_root) or {}
    manifest = {
        "tool": "Baktfold label tables",
        "rule_version": RULE_VERSION,
        "method": METHOD,
        "licence": LICENCE,
        "interpro_release": INTERPRO_RELEASE,
        "pfam_release": PFAM_RELEASE,
        "inputs": {pin.name: input_pin_dict(pin) for pin in INPUTS},
        "installed_via": source,
        "baktfold": {
            "database_version": baktfold_manifest.get("database_version"),
            "files_table_sha256": baktfold_manifest.get("files_table_sha256"),
            "baktfold_db_sha256": baktfold_db_pin().sha256,
            "accessions": {**accession_set.counts, "sha256": accession_set.sha256},
        },
        "stream": stream_facts,
        "counts": counts,
        "outputs": outputs,
        "expected_output_sha256": expected_output_sha256(),
        "unit_tags": {"family": list(FAMILY_TAGS), "superfamily": list(SUPERFAMILY_TAGS), "stored": list(STORED_TAGS)},
        "entry_types_family": sorted(FAMILY_ENTRY_TYPES),
        "entry_type_superfamily": SUPERFAMILY_ENTRY_TYPE,
        "seconds": round(time.monotonic() - started, 1),
    }
    _baktfold._write_atomic(manifest_path, (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    _say(
        f"{with_units:,} of the {accession_set.counts['all']:,} accessions have at least one unit ({len(used):,} distinct units); wrote {TARGET_UNITS_FILE} "
        f"({outputs[TARGET_UNITS_FILE]['file_bytes'] / 1e6:.0f} MB) and {UNITS_FILE}",
        reporter,
    )
    return manifest


def install_tables(root: Path, baktfold_root: Path, reporter: Any = None, opener: Opener | None = None, from_file: Path | str | None = None) -> dict[str, Any]:
    """Fetch the two small inputs, then stream ``protein2ipr.dat.gz`` (from the network, or from ``from_file``, a local copy) through :func:`build_tables`. The big file is never stored."""
    check_free_space(root)
    small = fetch_small_inputs(root, reporter, opener)
    if from_file is not None:
        path = Path(from_file).expanduser()
        if not path.is_file():
            raise BaktfoldLabelsError(f"{path} is not a file.")
        _say(f"Reading {path} ({path.stat().st_size:,} bytes)...", reporter)
        with path.open("rb") as handle:
            return build_tables(root, baktfold_root, handle, reporter, small=small, source=f"file:{path.name}")
    manual = f"Check the network and run 'funsuite setup --tools {TOOL}' again (the stream cannot be resumed: its {PROTEIN2IPR.size / 1e9:.1f} GB are read again)."
    _say(
        f"Streaming {PROTEIN2IPR.url} ({PROTEIN2IPR.size:,} bytes, never stored; ranges of {RANGE_BYTES >> 20} MB over {DOWNLOAD_CONNECTIONS} connections) "
        "and keeping the units of the accessions Baktfold names...",
        reporter,
    )
    try:
        with RangedReader(PROTEIN2IPR.url, PROTEIN2IPR.size, opener) as stream:
            return build_tables(root, baktfold_root, stream, reporter, small=small)
    except DownloadError as exc:
        raise DownloadError(f"{exc} {manual}") from exc
    except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
        raise DownloadError(f"Failed to download {PROTEIN2IPR.url}: {exc}. {manual}") from exc


# ---------------------------------------------------------------------------------------------
# Pre-flight (zero downloads)
# ---------------------------------------------------------------------------------------------


def read_manifest(root: Path) -> dict[str, Any] | None:
    try:
        manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) else None


def content_sha256(path: Path, *, gzipped: bool) -> str:
    digest = hashlib.sha256()
    with (gzip.open(path, "rb") if gzipped else path.open("rb")) as handle:
        for block in iter(lambda: handle.read(1 << 24), b""):
            digest.update(block)
    return digest.hexdigest()


def asset_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """Problems with the installed tables (empty when ready): the manifest, the pins it records (the inputs, the rule version, the Baktfold database and the pinned expected output), the two files at the
    sizes it records, and, ``deep``, their content hashes. Nothing is downloaded."""
    root = root or labels_root()
    hint = _setup_hint()
    manifest = read_manifest(root)
    if manifest is None:
        return [f"The Baktfold label tables are not installed: {root / MANIFEST} is missing or unreadable. {hint}"]
    problems: list[str] = []
    if manifest.get("rule_version") != RULE_VERSION or manifest.get("method") != METHOD:
        problems.append(f"The label tables in {root} were built by another rule (version {manifest.get('rule_version')!r}, FunSuite's is {RULE_VERSION}). {hint}")
    if manifest.get("inputs") != {pin.name: input_pin_dict(pin) for pin in INPUTS}:
        problems.append(f"The label tables in {root} were built from other inputs than this FunSuite pins (InterPro {INTERPRO_RELEASE}, Pfam {PFAM_RELEASE}; manifest says InterPro {manifest.get('interpro_release')}, Pfam {manifest.get('pfam_release')}). {hint}")
    pin = baktfold_db_pin()
    if (manifest.get("baktfold") or {}).get("baktfold_db_sha256") != pin.sha256:
        problems.append(f"The label tables in {root} were made from another Baktfold database than the pinned one. {hint}")
    expected = expected_output()
    if expected and manifest.get("expected_output_sha256") != expected_output_sha256():
        problems.append(f"The label tables in {root} were checked against another pinned result than this FunSuite's. {hint}")
    outputs = manifest.get("outputs") or {}
    for name, gzipped in ((TARGET_UNITS_FILE, True), (UNITS_FILE, False)):
        path = root / name
        recorded = outputs.get(name) or {}
        if not path.is_file() or path.stat().st_size != recorded.get("file_bytes"):
            problems.append(f"Baktfold label table missing or changed: {path} (expected {recorded.get('file_bytes')} bytes). {hint}")
        elif deep:
            try:
                found = content_sha256(path, gzipped=gzipped)
            except (OSError, EOFError, zlib.error) as exc:
                problems.append(f"Baktfold label table {path} cannot be read ({type(exc).__name__}: {exc}); delete it and run setup again. {hint}")
            else:
                if found != recorded.get("content_sha256"):
                    problems.append(f"Baktfold label table {path} does not match the content hash its manifest records; delete it and run setup again. {hint}")
    return problems


def deep_problems() -> list[str]:
    """The content hashes of both tables (what ``funsuite setup`` and ``--check-only`` add to the sizes a run checks)."""
    return asset_problems(deep=True)


def check_baktfold_labels_health(*, deep: bool = False) -> dict[str, Any]:
    """Health record of the ``baktfold_labels`` tool id (the ``check_tool_health`` shape). Nothing is downloaded or run."""
    problems = asset_problems(deep=deep)
    manifest = read_manifest(labels_root()) or {}
    status: dict[str, Any] = {
        "name": TOOL,
        "ready": not problems,
        "binaries": {},
        "packages": {},
        "assets": {"tables": not problems},
        "versions": {"interpro": manifest.get("interpro_release"), "pfam": manifest.get("pfam_release")},
        "errors": list(problems),
    }
    status["version"] = f"InterPro {INTERPRO_RELEASE}, Pfam {PFAM_RELEASE}" if not problems else None
    return status


def bootstrap_baktfold_labels(
    reporter: Any = None,
    target_dir: Path | None = None,
    baktfold_root: Path | None = None,
    opener: Opener | None = None,
    from_file: Path | str | None = None,
) -> Path:
    """Install the label tables (installation only). Idempotent: tables that pass :func:`asset_problems` ``deep`` are left alone. The Baktfold database must be installed first (the step
    ``requires`` it); ``from_file`` reads a local ``protein2ipr.dat.gz`` instead of the network."""
    root = target_dir or labels_root()
    baktfold_root = baktfold_root or _baktfold.baktfold_root()
    root.mkdir(parents=True, exist_ok=True)
    _say(f"Bootstrapping the Baktfold label tables (InterPro {INTERPRO_RELEASE}, Pfam {PFAM_RELEASE}) in {root}...", reporter)
    _say(f"LICENCE NOTICE: {LICENCE}", reporter)
    if not asset_problems(root, deep=True):
        _say(f"The label tables are already installed and intact in {root}", reporter)
        return root
    install_tables(root, baktfold_root, reporter, opener, from_file)
    remaining = asset_problems(root, deep=True)
    if remaining:
        raise BaktfoldLabelsError("Label tables bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    _say(f"Baktfold label tables ready in {root}.", reporter)
    return root


# ---------------------------------------------------------------------------------------------
# The reader (offline)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class UnitInfo:
    """What ``units.tsv`` says of a stored unit: its name, its short name (a Pfam family's id) and, for a Pfam family, its clan accession (empty: none)."""

    name: str
    short_name: str
    clan: str


def load_unit_info(root: Path | None = None) -> dict[str, UnitInfo]:
    """``{"tag:value": UnitInfo}`` from ``units.tsv`` (the clan units are in it too)."""
    path = units_path(root)
    info: dict[str, UnitInfo] = {}
    with path.open(encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        if header != ["unit", "name", "short_name", "clan"]:
            raise BaktfoldLabelsError(f"{path} has another header than unit, name, short_name, clan: it is not the table 'funsuite setup --tools {TOOL}' writes.")
        for line in handle:
            cells = line.rstrip("\n").split("\t")
            cells += [""] * (4 - len(cells))
            info[cells[0]] = UnitInfo(cells[1], cells[2], cells[3])
    return info


def load_entry_types(root: Path | None = None) -> dict[str, str]:
    """``{IPR accession: entry type}`` (``Family``, ``Domain``, ``Repeat``, ``Homologous_superfamily`` ...) from the pinned ``entry.list`` the setup kept in ``inputs/`` (its size and sha256 are checked
    again): ``units.tsv`` holds an InterPro entry's name, and this says what kind of entry it is."""
    root = root or labels_root()
    entries = parse_entry_list(read_pinned_text(root / INPUTS_DIR / ENTRY_LIST.name, ENTRY_LIST))
    return {accession: kind for accession, (kind, _name) in entries.items()}


def read_accession_units(accessions: Collection[str], root: Path | None = None) -> dict[str, tuple[str, ...]]:
    """``{accession: ("tag:value", ...)}`` of the stored units of the given UniProt accessions (one streamed pass over ``target_units.tsv.gz``; an accession with no unit is absent)."""
    wanted = {accession.encode("ascii") for accession in accessions}
    path = target_units_path(root)
    found: dict[str, tuple[str, ...]] = {}
    if not wanted:
        return found
    with gzip.open(path, "rb") as handle:
        header = handle.readline().rstrip(b"\n")
        if header != b"accession\tunits":
            raise BaktfoldLabelsError(f"{path} has another header than accession, units: it is not the table 'funsuite setup --tools {TOOL}' writes.")
        for line in handle:
            tab = line.find(b"\t")
            accession = line[:tab]
            if accession in wanted:
                found[accession.decode("ascii")] = tuple(line[tab + 1 :].rstrip(b"\n").decode("ascii").split(","))
    return found


def expand_units(stored: Iterable[str], info: Mapping[str, UnitInfo]) -> frozenset[Unit]:
    """The units of the study: each stored ``pf:PF...`` gives ``("pf", PF)`` and ``("clan", clan or PF)``; the other stored units are ``(tag, value)`` as they are."""
    units: set[Unit] = set()
    for text in stored:
        tag, _, value = text.partition(":")
        if tag == "pf":
            units.add(("pf", value))
            family = info.get(text)
            units.add(("clan", (family.clan if family and family.clan else value)))
        else:
            units.add((tag, value))
    return frozenset(units)


def unit_level(unit: Unit) -> str:
    """``FAM`` for a family-level unit (``pf``, ``ipf``), ``SF`` for a superfamily-level one (``clan``, ``cath``, ``ssf``, ``isf``)."""
    return "FAM" if unit[0] in FAMILY_TAGS else "SF"


def target_accession(database: str, target: str) -> str | None:
    """The UniProt accession an AlphaFold target is (``AF-Q9NUD5-F1-model_v6`` -> ``Q9NUD5``) for ``swissprot`` and ``afdbclusters``; ``None`` for a target that is not one, and for ``pdb`` and
    ``cath`` (resolved from ``baktfold.db`` by :func:`label_targets`)."""
    if database in ("swissprot", "afdbclusters"):
        match = AF_TARGET.match(target)
        return match.group(1) if match else None
    return None


def pdb_chain_key(target: str) -> str | None:
    """``101m-assembly1.cif.gz_A`` -> ``101m_A``, the id of ``pdb_chain`` in ``baktfold.db``."""
    match = PDB_TARGET.match(target)
    return f"{match.group(1)}_{match.group(2)}" if match else None


@dataclass(frozen=True)
class TargetLabel:
    """The units of one target. ``status`` is ``ok`` (at least one unit) or ``no_label_source`` (the table has nothing for it: an accession InterPro does not list, a chain without a UniProt entry,
    a target that is not named like a target of its database)."""

    units: frozenset[Unit]
    status: str


NO_LABEL = TargetLabel(frozenset(), "no_label_source")


def label_targets(
    targets: Iterable[tuple[str, str]],
    root: Path | None = None,
    baktfold_root: Path | None = None,
) -> dict[tuple[str, str], TargetLabel]:
    """The units of the targets ``(database, target)`` of Baktfold's hit tables, offline.

    AlphaFold targets (``swissprot``, ``afdbclusters``) take the units of their UniProt accession; a PDB chain the units of its UniProt entry (``pdb_chain`` of ``baktfold.db``); a CATH domain
    its superfamily (``cath`` of ``baktfold.db``). One pass over the unit table and one query per 500 chains or domains.
    """
    baktfold_root = baktfold_root or _baktfold.baktfold_root()
    unique = sorted(set(targets))
    for database, _ in unique:
        if database not in BAKTFOLD_DATABASES:
            raise BaktfoldLabelsError(f"{database!r} is not one of Baktfold's databases {BAKTFOLD_DATABASES}.")
    accession_of: dict[tuple[str, str], str] = {}
    cath_of: dict[tuple[str, str], str] = {}
    pdb_keys = {key: pdb_chain_key(key[1]) for key in unique if key[0] == "pdb"}
    cath_keys = [key for key in unique if key[0] == "cath"]
    for key in unique:
        accession = target_accession(*key)
        if accession:
            accession_of[key] = accession
    if pdb_keys or cath_keys:
        connection = open_baktfold_db(baktfold_root)
        try:
            chains = sorted({chain for chain in pdb_keys.values() if chain})
            uniprot_of_chain: dict[str, str] = {}
            for start in range(0, len(chains), 500):
                part = chains[start : start + 500]
                query = f"SELECT id, uniprot FROM pdb_chain WHERE id IN ({','.join('?' * len(part))})"
                for chain, uniprot in connection.execute(query, part):
                    if uniprot:
                        uniprot_of_chain[chain] = uniprot.split("-")[0]
            for key, chain in pdb_keys.items():
                if chain in uniprot_of_chain:
                    accession_of[key] = uniprot_of_chain[chain]
            ids = sorted({key[1] for key in cath_keys})
            for start in range(0, len(ids), 500):
                part = ids[start : start + 500]
                query = f"SELECT id, cath_class FROM cath WHERE id IN ({','.join('?' * len(part))})"
                for domain, code in connection.execute(query, part):
                    cath_of[("cath", domain)] = code
        finally:
            connection.close()
    stored = read_accession_units(set(accession_of.values()), root)
    info = load_unit_info(root)
    labels: dict[tuple[str, str], TargetLabel] = {}
    for key in unique:
        if key in cath_of:
            labels[key] = TargetLabel(frozenset({("cath", cath_of[key])}), "ok")
        elif key in accession_of and accession_of[key] in stored:
            labels[key] = TargetLabel(expand_units(stored[accession_of[key]], info), "ok")
        else:
            labels[key] = NO_LABEL
    return labels


def target_names(
    targets: Iterable[tuple[str, str]],
    baktfold_root: Path | None = None,
) -> dict[tuple[str, str], str]:
    """The name Baktfold's own database gives each target ``(database, target)`` of a hit table, offline (``{}``-valued names are left out).

    The ``product`` column of ``baktfold.db`` (the pinned file that :func:`baktfold_problems` checks): an AlphaFold target (``swissprot``, ``afdbclusters``) takes the product of its UniProt
    accession in the table of its own database; a PDB chain the product of its chain (``pdb_chain``), else the one of the entry (``pdb``); a CATH domain the name of the domain (``cath``).
    Nothing is downloaded and no label table is read. One query per 500 identifiers of a table.
    """
    baktfold_root = baktfold_root or _baktfold.baktfold_root()
    unique = sorted(set(targets))
    for database, _ in unique:
        if database not in BAKTFOLD_DATABASES:
            raise BaktfoldLabelsError(f"{database!r} is not one of Baktfold's databases {BAKTFOLD_DATABASES}.")
    wanted: dict[str, dict[str, list[tuple[str, str]]]] = {"swissprot": {}, "afdbclusters": {}, "pdb_chain": {}, "pdb": {}, "cath": {}}
    for key in unique:
        database, target = key
        if database in ("swissprot", "afdbclusters"):
            accession = target_accession(database, target)
            if accession:
                wanted[database].setdefault(accession, []).append(key)
        elif database == "pdb":
            match = PDB_TARGET.match(target)
            if match:
                wanted["pdb_chain"].setdefault(f"{match.group(1)}_{match.group(2)}", []).append(key)
        else:
            wanted["cath"].setdefault(target, []).append(key)
    names: dict[tuple[str, str], str] = {}
    if not any(wanted.values()):
        return names
    connection = open_baktfold_db(baktfold_root)
    try:

        def lookup(table: str, ids: list[str]) -> Iterator[tuple[str, str]]:
            for start in range(0, len(ids), 500):
                part = ids[start : start + 500]
                query = f"SELECT id, product FROM {table} WHERE id IN ({','.join('?' * len(part))})"
                for found, product in connection.execute(query, part):
                    if product:
                        yield found, str(product).strip()

        for table in ("swissprot", "afdbclusters", "cath"):
            for found, product in lookup(table, sorted(wanted[table])):
                for key in wanted[table][found]:
                    names[key] = product
        missing_chain: dict[str, list[tuple[str, str]]] = {}
        chain_names = dict(lookup("pdb_chain", sorted(wanted["pdb_chain"])))
        for chain, keys in wanted["pdb_chain"].items():
            if chain in chain_names:
                for key in keys:
                    names[key] = chain_names[chain]
            else:
                for key in keys:
                    missing_chain.setdefault(chain.split("_", 1)[0], []).append(key)
        for entry, product in lookup("pdb", sorted(missing_chain)):
            for key in missing_chain[entry]:
                names[key] = product
    finally:
        connection.close()
    return names


__all__ = [
    "BaktfoldLabelsError",
    "DownloadError",
    "INPUTS",
    "METHOD",
    "RULE_VERSION",
    "TargetLabel",
    "Unit",
    "asset_problems",
    "baktfold_accessions",
    "bootstrap_baktfold_labels",
    "check_baktfold_labels_health",
    "deep_problems",
    "expand_units",
    "label_targets",
    "labels_root",
    "load_entry_types",
    "load_unit_info",
    "read_accession_units",
    "target_accession",
    "target_names",
    "unit_level",
]
