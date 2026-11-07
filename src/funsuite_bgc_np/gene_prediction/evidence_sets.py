"""Gene Prediction's protein evidence sets: the OrthoDB v13.0 Pezizomycotina partition, the light set and the MetaEuk target database (T562).

Gene Prediction (opt-in) searches the protein evidence with MetaEuk and aligns the selected proteins with miniprot (board
decision 65, T561 N4 and N5). The evidence is two sets, built once by ``funsuite setup`` and only read by a run:

* **the OrthoDB v13.0 Pezizomycotina partition** (``funsuite setup --tools orthodb_pezizomycotina``): the proteins of the 1,425 OrthoDB
  organisms of Pezizomycotina, selected from the official ``odb13v0_aa_fasta.gz`` (39.2 GB) with a **pinned organism list**
  (``resources/gene_prediction/odb13_pezizomycotina_organisms.txt``; FunSuite does not select organisms from the NCBI taxonomy, so the
  partition never drifts: T561 N4 option A);
* **the light set** and **the MetaEuk target database** (``funsuite setup --tools gene_evidence``): Swiss-Prot Fungi (whole) and the
  MIBiG 5.0rc1 proteins whose entry's taxon is in Ascomycota (the user's rule of 2026-10-25), both read from the installed ``refhits``
  databases, then one MetaEuk database over the light set and the partition (``metaeuk createdb``).

**The selection** is the rule of ``tomasbruna/orthodb-clades`` ``selectClade.py`` (commit ``3163c23``, 2024-08-08): a record is
kept when the **second whitespace-separated field of its header** (the OrthoDB organism id) is in the organism list, and its header and
sequence lines are copied verbatim. The headers of ``odb13v0_aa_fasta.gz`` are ``>100_0:000000<TAB>100_0``.

**One pass, nothing stored (the design of this card).** The card says to download the archive, select, then delete it. Here the HTTP
body is streamed through the md5 of the compressed bytes, the gunzip and the selection in ONE pass (:func:`select_from_stream`):
the 39.2 GB archive is never written to disk, so a setup needs the partition (8.27 GB), the MetaEuk database and a margin
(:func:`disk_problem`), not 39.2 GB more. ``--keep-source`` stores the archive (resumable, :func:`download_source`) and selects from the
file; the md5 of the whole archive is checked either way, and on a mismatch the partition is deleted and setup fails. A stream that
breaks cannot resume (the md5 and the inflater cannot restart in the middle), so it starts again, up to
``TOOL_DEFAULTS["gene_prediction"]["orthodb_stream_attempts"]`` times.

**The result is pinned** (:data:`PARTITION`): 16,547,483 of the 164,066,413 records, 1,425 organisms, 7,815,867,604 residues,
8,269,117,541 bytes, md5 ``b5c7a3ed8ab185401e76dc6c11089494``, with 40,929 records holding an X, 238 a B, 156 a J and 85 a Z. Nothing
is installed unless every number matches. ``--from-file PATH`` registers a partition that exists (its md5 must be the pinned one) and
downloads nothing.

**Licences.** OrthoDB data are CC-BY-4.0 (Tegenfeldt et al., "OrthoDB and BUSCO update: annotation of orthologs with wider sampling of
genomes", Nucleic Acids Research 2025, online 2024, doi:10.1093/nar/gkae987); UniProtKB is CC-BY-4.0; the MIBiG entries are as
``refhits_db`` records them. Nothing here is shipped with FunSuite but the organism list (a list of identifiers) and its lineage table.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import urllib.request
import zlib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from http.client import HTTPException
from importlib import resources
from pathlib import Path
from typing import Any, BinaryIO, Protocol

from ..defaults import TOOL_DEFAULTS
from ..tool_assets import asset_dir_variable, asset_root_hint, tool_asset_root
from .assets import CHUNK_BYTES, REQUEST_TIMEOUT_S, file_problem, say, sha256_of, size_ok, write_manifest

# ---------------------------------------------------------------------------------------------
# Pins (the official files and the card's numbers; verified against the download of 2026-10-29)
# ---------------------------------------------------------------------------------------------

#: The ``funsuite setup`` tool of the partition, the asset root's key (``FUNSUITE_ORTHODB_DIR``) and the pre-flight's name.
TOOL = "orthodb_pezizomycotina"
ORTHODB_ROOT_KEY = "orthodb"
ORTHODB_RELEASE = "v13.0"
#: The tool name records carry and the method label of a protein the partition gave (``upstream:orthodb@v13.0``).
ORTHODB_TOOL = "OrthoDB"
ORTHODB_BASE_URL = "https://data.orthodb.org/v13/download/odb_data_dump"
ORTHODB_LICENCE = "CC-BY-4.0"
ORTHODB_CITATION = (
    "Tegenfeldt F, Kuznetsov D, Manni M, Berkeley M, Zdobnov EM, Kriventseva EV: OrthoDB and BUSCO update: annotation of orthologs "
    "with wider sampling of genomes. Nucleic Acids Research 53(D1):D516-D522 (2025), online 2024, doi:10.1093/nar/gkae987"
)
ORTHODB_DOI = "10.1093/nar/gkae987"
ORTHODB_MANIFEST = "funsuite_orthodb_manifest.json"
#: The selection reference: ``selectClade.py`` of tomasbruna/orthodb-clades at this commit (2024-08-08, "Merge pull request #4").
SELECTION_REFERENCE = "tomasbruna/orthodb-clades selectClade.py @ 3163c23f98417e20cddc5da42ce6e92ba0d18dc3"
SELECTION_RULE = (
    "a record is kept when the second whitespace-separated field of its header (the OrthoDB organism id) is in the pinned "
    "organism list; header and sequence lines are copied verbatim"
)
PINS_MODULE = "src/funsuite_bgc_np/gene_prediction/evidence_sets.py"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' during installation."


@dataclass(frozen=True)
class OrthodbFile:
    """One official file of the OrthoDB v13.0 data dump: its name, size and md5 (the md5 OrthoDB publishes none: Claude Science's
    download of 2026-10-25, reproduced here on 2026-10-29)."""

    name: str
    size: int
    md5: str

    @property
    def url(self) -> str:
        return f"{ORTHODB_BASE_URL}/{self.name}"


SOURCE_FASTA = OrthodbFile("odb13v0_aa_fasta.gz", 39_201_798_719, "845271a4638ac3ca784c568af19a8e21")
#: The four small files, kept beside the partition: the organism table the organism list is checked against, the levels, their
#: species, and OrthoDB's own README.
SMALL_FILES: tuple[OrthodbFile, ...] = (
    OrthodbFile("odb13v0_levels.tab.gz", 15_904, "ac4b09d17eb004448fcb143795f94b85"),
    OrthodbFile("odb13v0_level2species.tab.gz", 245_246, "252399ef8a288daf9a7714bc0342b2f6"),
    OrthodbFile("odb13v0_species.tab.gz", 827_322, "3ff52b9ca398d5749c248c617be353a6"),
    OrthodbFile("README.txt", 3_519, "ef566ab09cd88d0bb6ba33ec87ab5318"),
)
SPECIES_FILE = "odb13v0_species.tab.gz"

#: The organism list: a package resource, its sha256, and its lineage table (for T566's closeness order).
ORGANISM_LIST_FILE = "odb13_pezizomycotina_organisms.txt"
ORGANISM_LIST_SHA256 = "f0d1faf5f41b6b29186016818e16bbb918eb1707a7dd9428637bd68c0266800f"
ORGANISM_LINEAGE_FILE = "odb13_pezizomycotina_organisms_lineage.tsv"
ORGANISM_LINEAGE_SHA256 = "73fa0ad8267ea3c0e351c9b7832f81d9e6e12569cbf81f3f21b5d40f670c2a61"


@dataclass(frozen=True)
class PartitionPin:
    """The partition the card pins: the numbers of the build that is reproduced, and its checksum."""

    file_name: str
    records: int
    organisms: int
    residues: int
    size: int
    md5: str
    source_records: int
    #: Records that hold at least one X, B, J or Z (the card's census; a record counts once per code).
    records_with: Mapping[str, int]


PARTITION = PartitionPin(
    file_name="Pezizomycotina_odb13.fa",
    records=16_547_483,
    organisms=1_425,
    residues=7_815_867_604,
    size=8_269_117_541,
    md5="b5c7a3ed8ab185401e76dc6c11089494",
    source_records=164_066_413,
    records_with={"X": 40_929, "B": 238, "J": 156, "Z": 85},
)
#: The sha256 of the same bytes, computed in the same pass when the partition was reproduced from the official files on 2026-10-29 (59 min;
#: md5 is the card's pin; sha256 is what the deep check of ``funsuite setup`` and ``--check-only`` compares, as every other pinned file).
PARTITION_SHA256 = "b962d839575d9b1d4730d87760676cbbd3aa63a7e869220a7abfa323fbdb1c0d"

#: The twenty standard amino-acid letters; a residue outside them is counted in the census (a record counts once per code).
STANDARD_RESIDUES = b"ACDEFGHIKLMNPQRSTVWY"


class EvidenceSetError(RuntimeError):
    """An evidence set could not be built, or is not what the pins say."""


class StreamError(EvidenceSetError):
    """The compressed stream ended inside a gzip member (a connection that closed early): a stream that can start again."""


# ---------------------------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------------------------


def orthodb_root() -> Path:
    """The asset root: ``FUNSUITE_ORTHODB_DIR`` or ``third_party/orthodb`` (:func:`tool_assets.tool_asset_root`)."""
    return tool_asset_root(ORTHODB_ROOT_KEY)


def release_dir(root: Path | None = None) -> Path:
    """``<root>/v13.0``: the partition and the small files of the release."""
    return (root or orthodb_root()) / ORTHODB_RELEASE


def partition_path(root: Path | None = None) -> Path:
    """``<root>/v13.0/Pezizomycotina_odb13.fa``: the partition every Gene Prediction search reads."""
    return release_dir(root) / PARTITION.file_name


def source_path(root: Path | None = None) -> Path:
    """Where ``--keep-source`` keeps ``odb13v0_aa_fasta.gz``."""
    return release_dir(root) / SOURCE_FASTA.name


def manifest_path(root: Path | None = None) -> Path:
    return (root or orthodb_root()) / ORTHODB_MANIFEST


def organism_resource(name: str) -> bytes:
    """The bytes of a package resource of the organism list (``resources/gene_prediction/``)."""
    return (resources.files("funsuite_bgc_np") / "resources" / "gene_prediction" / name).read_bytes()


def organism_list_text() -> str:
    """The committed organism list, after its sha256 is checked against :data:`ORGANISM_LIST_SHA256`."""
    data = organism_resource(ORGANISM_LIST_FILE)
    digest = hashlib.sha256(data).hexdigest()
    if digest != ORGANISM_LIST_SHA256:
        raise EvidenceSetError(
            f"The organism list {ORGANISM_LIST_FILE} has sha256 {digest}, not the pinned {ORGANISM_LIST_SHA256}. The list is a "
            "decision of the project (T561 N4 A): reinstall the package; never edit it."
        )
    return data.decode("utf-8")


def read_organism_list() -> tuple[str, ...]:
    """The 1,425 OrthoDB organism ids of the partition, in the file's order (sorted, one per line)."""
    ids = tuple(line.strip() for line in organism_list_text().splitlines() if line.strip())
    if len(ids) != PARTITION.organisms or len(set(ids)) != len(ids):
        raise EvidenceSetError(f"The organism list holds {len(ids)} ids ({len(set(ids))} distinct), not the pinned {PARTITION.organisms}.")
    return ids


def organism_lineage_rows() -> list[dict[str, str]]:
    """The lineage table of the organism list (class, order, family, genus, species and their taxids), after its sha256 is checked."""
    data = organism_resource(ORGANISM_LINEAGE_FILE)
    digest = hashlib.sha256(data).hexdigest()
    if digest != ORGANISM_LINEAGE_SHA256:
        raise EvidenceSetError(f"The lineage table {ORGANISM_LINEAGE_FILE} has sha256 {digest}, not the pinned {ORGANISM_LINEAGE_SHA256}.")
    lines = data.decode("utf-8").splitlines()
    header = lines[0].split("\t")
    return [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:] if line.strip()]


# ---------------------------------------------------------------------------------------------
# The selection (pure: bytes in, bytes out)
# ---------------------------------------------------------------------------------------------


@dataclass
class SelectionResult:
    """What one selection pass found and wrote. Every field is a fact of the pass; none is read from a pin."""

    records_scanned: int = 0
    records: int = 0
    organisms: int = 0
    residues: int = 0
    bytes_written: int = 0
    md5: str = ""
    sha256: str = ""
    #: Records holding at least one of each non-standard residue code (X, B, J, Z, U, O, ``*``, anything else), one count per code.
    records_with: dict[str, int] = field(default_factory=dict)
    source_bytes: int = 0
    source_md5: str = ""
    gzip_members: int = 0

    def as_record(self) -> dict[str, Any]:
        return {
            "records_scanned": self.records_scanned,
            "records": self.records,
            "organisms": self.organisms,
            "residues": self.residues,
            "bytes": self.bytes_written,
            "md5": self.md5,
            "sha256": self.sha256,
            "records_with_nonstandard_residue": {key: self.records_with[key] for key in sorted(self.records_with)},
            "source_bytes": self.source_bytes,
            "source_md5": self.source_md5,
            "gzip_members": self.gzip_members,
        }


class PartitionSelector:
    """Selects records of an uncompressed OrthoDB FASTA, line by line, as ``selectClade.py`` does (:data:`SELECTION_REFERENCE`).

    Feed it the decompressed bytes in any chunking (:meth:`feed`) and call :meth:`finish`. A line that starts with ``>`` opens a
    record: it is selected when the second whitespace-separated field of the header is in ``organisms`` (a header with one field is
    an :class:`EvidenceSetError`, where the reference script would raise an IndexError); every other line belongs to the record that
    is open (a line before the first header is dropped). Selected lines are written verbatim, a final line with no newline gets one.
    """

    def __init__(self, organisms: Iterable[str], out: BinaryIO) -> None:
        self._wanted = frozenset(organism.encode("ascii") for organism in organisms)
        self._out = out
        self._tail = b""
        self._selected = False
        self._flags: set[int] = set()
        self._seen: set[bytes] = set()
        self._md5 = hashlib.md5()  # noqa: S324  (the checksum OrthoDB's mirror and the card pin; not a security use)
        self._sha256 = hashlib.sha256()
        self._census: Counter[int] = Counter()
        self.records_scanned = 0
        self.records = 0
        self.residues = 0
        self.bytes_written = 0

    def _close_record(self) -> None:
        if self._flags:
            self._census.update(self._flags)
            self._flags = set()

    def _lines(self, lines: list[bytes]) -> None:
        selected_lines: list[bytes] = []
        for line in lines:
            if line[:1] == b">":
                self._close_record()
                self.records_scanned += 1
                fields = line.split(None, 2)
                if len(fields) < 2:
                    raise EvidenceSetError(
                        f"Record {self.records_scanned} of the OrthoDB FASTA has a header with no organism field: {line[:120]!r}"
                    )
                organism = fields[1]
                self._selected = organism in self._wanted
                if self._selected:
                    self.records += 1
                    self._seen.add(organism)
                    selected_lines.append(line)
            elif self._selected:
                selected_lines.append(line)
                self.residues += len(line)
                odd = line.translate(None, STANDARD_RESIDUES)
                if odd:
                    self._flags.update(odd)
        if selected_lines:
            block = b"\n".join(selected_lines) + b"\n"
            self._out.write(block)
            self._md5.update(block)
            self._sha256.update(block)
            self.bytes_written += len(block)

    def feed(self, data: bytes) -> None:
        pieces = (self._tail + data).split(b"\n")
        self._tail = pieces.pop()
        if pieces:
            self._lines(pieces)

    def finish(self) -> SelectionResult:
        if self._tail:
            self._lines([self._tail])
            self._tail = b""
        self._close_record()
        return SelectionResult(
            records_scanned=self.records_scanned,
            records=self.records,
            organisms=len(self._seen),
            residues=self.residues,
            bytes_written=self.bytes_written,
            md5=self._md5.hexdigest(),
            sha256=self._sha256.hexdigest(),
            records_with={chr(code): count for code, count in self._census.items()},
        )

    @property
    def organisms_seen(self) -> frozenset[bytes]:
        return frozenset(self._seen)


class GzipStream:
    """Incremental gunzip of a stream of compressed chunks, member after member (a gzip file may be several members; trailing zero
    bytes after the last one are ignored). :meth:`finish` raises when the stream ends inside a member."""

    def __init__(self) -> None:
        self._inflater = zlib.decompressobj(zlib.MAX_WBITS | 16)
        self._fresh = True
        self.members = 0

    def feed(self, data: bytes) -> bytes:
        out: list[bytes] = []
        while data:
            if self._fresh and not data.strip(b"\x00"):
                break  # zero padding after the last member
            self._fresh = False
            out.append(self._inflater.decompress(data))
            if self._inflater.eof:
                data = self._inflater.unused_data
                self._inflater = zlib.decompressobj(zlib.MAX_WBITS | 16)
                self._fresh = True
                self.members += 1
            else:
                data = b""
        return b"".join(out)

    def finish(self) -> None:
        if not self._fresh:
            raise StreamError("The gzip stream ended inside a member: the download is truncated.")
        if self.members == 0:
            raise StreamError("The stream holds no gzip data.")


def select_from_stream(
    chunks: Iterable[bytes],
    organisms: Iterable[str],
    out: BinaryIO,
    *,
    on_chunk: Callable[[int, int], None] | None = None,
) -> SelectionResult:
    """ONE pass over compressed chunks: md5 of the compressed bytes, gunzip, selection, write.

    ``chunks`` are the compressed bytes of ``odb13v0_aa_fasta.gz`` in any chunking; the selected records go to ``out``.
    ``on_chunk(compressed_bytes_so_far, selected_bytes_so_far)`` is called after each chunk (progress, the disk guard).
    A stream that is not complete gzip raises :class:`EvidenceSetError` or ``zlib.error``.
    """
    gunzip = GzipStream()
    selector = PartitionSelector(organisms, out)
    source_md5 = hashlib.md5()  # noqa: S324
    total = 0
    for chunk in chunks:
        source_md5.update(chunk)
        total += len(chunk)
        text = gunzip.feed(chunk)
        if text:
            selector.feed(text)
        if on_chunk:
            on_chunk(total, selector.bytes_written)
    gunzip.finish()
    result = selector.finish()
    result.source_bytes = total
    result.source_md5 = source_md5.hexdigest()
    result.gzip_members = gunzip.members
    return result


def read_chunks(handle: BinaryIO, size: int = CHUNK_BYTES // 2) -> Iterator[bytes]:
    """The chunks of an open binary file or response."""
    while chunk := handle.read(size):
        yield chunk


# ---------------------------------------------------------------------------------------------
# Verification of a selection against the pins
# ---------------------------------------------------------------------------------------------


def selection_problems(result: SelectionResult, pin: PartitionPin | None = None) -> list[str]:
    """What differs between a pass and the card's numbers (empty: it is the pinned partition)."""
    pin = pin or PARTITION
    problems: list[str] = []
    for label, found, wanted in (
        ("records in the archive", result.records_scanned, pin.source_records),
        ("selected records", result.records, pin.records),
        ("organisms", result.organisms, pin.organisms),
        ("residues", result.residues, pin.residues),
        ("bytes", result.bytes_written, pin.size),
    ):
        if found != wanted:
            problems.append(f"{label}: {found:,}, pinned {wanted:,}")
    if result.md5 != pin.md5:
        problems.append(f"md5 {result.md5}, pinned {pin.md5}")
    for code, wanted in pin.records_with.items():
        found = result.records_with.get(code, 0)
        if found != wanted:
            problems.append(f"records with {code}: {found:,}, pinned {wanted:,}")
    return problems


# ---------------------------------------------------------------------------------------------
# Disk
# ---------------------------------------------------------------------------------------------


def free_bytes(path: Path) -> int:
    """Free bytes on the file system that holds ``path`` (or its nearest existing parent)."""
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free


def required_bytes(*, keep_source: bool, database_bytes: int | None = None) -> int:
    """The space a setup of the partition needs: the partition, the MetaEuk database that is built over it, a margin, and the
    39.2 GB archive only with ``--keep-source`` (the default streams it and never stores it)."""
    defaults = TOOL_DEFAULTS["gene_prediction"]
    database = defaults["metaeuk_database_bytes_estimate"] if database_bytes is None else database_bytes
    total = PARTITION.size + int(database) + int(defaults["orthodb_free_space_margin_bytes"])
    return total + (SOURCE_FASTA.size if keep_source else 0)


def disk_problem(root: Path, *, keep_source: bool) -> str | None:
    """Why there is not enough room to build the partition under ``root`` (``None``: there is)."""
    need = required_bytes(keep_source=keep_source)
    have = free_bytes(root)
    if have >= need:
        return None
    gib = 1024**3
    parts = f"the partition ({PARTITION.size / gib:.1f} GiB), the MetaEuk database and a margin"
    if keep_source:
        parts += f", and the archive kept by --keep-source ({SOURCE_FASTA.size / gib:.1f} GiB)"
    return (
        f"Not enough free disk space under {root}: {have / gib:.1f} GiB free, {need / gib:.1f} GiB needed for {parts}. "
        "Free some space or set FUNSUITE_ORTHODB_DIR to a larger disk"
        + ("; without --keep-source the archive is streamed and never stored." if keep_source else ".")
    )


# ---------------------------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------------------------


def open_url(url: str, start: int = 0) -> Any:
    """An open response for ``url`` from byte ``start`` (a ``Range`` request; a server that ignores it answers 200 from byte 0, which
    the caller detects through :func:`response_start`)."""
    headers = {"User-Agent": "FunSuite-BGC-NP"}
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=REQUEST_TIMEOUT_S)  # noqa: S310


def response_start(response: Any, requested: int) -> int:
    """The byte the response starts at: ``requested`` for a 206 whose ``Content-Range`` says so, else 0 (the whole body)."""
    if requested and getattr(response, "status", 200) == 206:
        content_range = response.headers.get("Content-Range", "")
        if content_range.startswith(f"bytes {requested}-"):
            return requested
        raise EvidenceSetError(f"The server answered a range request from byte {requested} with Content-Range {content_range!r}.")
    return 0


def md5_of(path: Path, chunk_size: int = CHUNK_BYTES) -> str:
    """The md5 of a file's bytes, read in chunks."""
    digest = hashlib.md5()  # noqa: S324
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_small_file(
    pinned: OrthodbFile, directory: Path, reporter: Any = None, open_stream: Callable[[str, int], Any] | None = None
) -> Path:
    """One small official file, through a ``.part`` file, refused unless its size and md5 are the pinned ones."""
    target = directory / pinned.name
    if size_ok(target, pinned.size) and md5_of(target) == pinned.md5:
        return target
    directory.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    say(f"Downloading {pinned.url} ({pinned.size} bytes)", reporter)
    digest = hashlib.md5()  # noqa: S324
    try:
        with (open_stream or open_url)(pinned.url, 0) as response, part.open("wb") as out:
            for chunk in read_chunks(response):
                out.write(chunk)
                digest.update(chunk)
    except (OSError, HTTPException) as exc:
        part.unlink(missing_ok=True)
        raise EvidenceSetError(f"Failed to download {pinned.url}: {exc}. Download it by hand into {directory} and rerun setup.") from exc
    if part.stat().st_size != pinned.size or digest.hexdigest() != pinned.md5:
        found = f"{part.stat().st_size} bytes, md5 {digest.hexdigest()}"
        part.unlink()
        raise EvidenceSetError(
            f"{pinned.url} is {found}, not the pinned {pinned.size} bytes, md5 {pinned.md5}; it was deleted and nothing was installed. "
            f"Review the pins in {PINS_MODULE}."
        )
    os.replace(part, target)
    return target


def species_ids(species_file: Path) -> set[str]:
    """The OrthoDB organism ids (column 2) of ``odb13v0_species.tab.gz``."""
    import gzip

    with gzip.open(species_file, "rt", encoding="utf-8") as handle:
        return {line.split("\t")[1] for line in handle if line.strip()}


def organism_problems(organisms: Sequence[str], species_file: Path) -> list[str]:
    """Organism ids of the pinned list that the release's species table does not know (empty: the list belongs to this release)."""
    known = species_ids(species_file)
    missing = [organism for organism in organisms if organism not in known]
    return [f"{len(missing)} organism ids of the pinned list are not in {species_file.name}: {', '.join(missing[:8])}"] if missing else []


def download_source(
    url: str,
    target: Path,
    size: int,
    md5: str,
    *,
    attempts: int,
    reporter: Any = None,
    open_stream: Callable[[str, int], Any] | None = None,
) -> Path:
    """``--keep-source``: the archive on disk, resumable. It grows in ``<name>.part``, a rerun continues it with a ``Range`` request,
    and it is renamed only when its size and md5 are the pinned ones (a wrong one is deleted)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if size_ok(target, size):
        if md5_of(target) == md5:
            say(f"{target} is already present and intact", reporter)
            return target
        target.unlink()
    part = target.with_name(target.name + ".part")
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        have = part.stat().st_size if part.exists() else 0
        if have > size:
            part.unlink()
            have = 0
        digest = hashlib.md5()  # noqa: S324
        if have:
            say(f"Resuming {part.name} from {have:,} of {size:,} bytes (re-reading the part for its md5)", reporter)
            with part.open("rb") as handle:
                for chunk in read_chunks(handle):
                    digest.update(chunk)
        try:
            with (open_stream or open_url)(url, have) as response:
                if response_start(response, have) != have:
                    digest, have = hashlib.md5(), 0  # noqa: S324  (the server restarts from byte 0)
                with part.open("r+b" if have else "wb") as out:
                    out.seek(have)
                    written = have
                    next_report = have + 2 * 1024**3
                    for chunk in read_chunks(response):
                        out.write(chunk)
                        digest.update(chunk)
                        written += len(chunk)
                        if written >= next_report:
                            say(f"  {written / 1024**3:.1f} of {size / 1024**3:.1f} GiB", reporter)
                            next_report = written + 2 * 1024**3
            break
        except (OSError, HTTPException) as exc:
            last_error = exc
            say(f"Download interrupted ({exc}); attempt {attempt} of {attempts}", reporter)
    else:
        raise EvidenceSetError(
            f"Failed to download {url}: {last_error}. The part ({part}) is kept: rerun 'funsuite setup --tools {TOOL} --keep-source' "
            "to resume."
        ) from last_error
    if part.stat().st_size != size or digest.hexdigest() != md5:
        found = f"{part.stat().st_size} bytes, md5 {digest.hexdigest()}"
        part.unlink()
        raise EvidenceSetError(f"{url} is {found}, not the pinned {size} bytes, md5 {md5}; it was deleted. Review the pins in {PINS_MODULE}.")
    os.replace(part, target)
    return target


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------


class FreeSpaceGuard:
    """Raises :class:`EvidenceSetError` when the free space under ``path`` falls under ``floor`` bytes. Cheap enough to call per chunk."""

    def __init__(self, path: Path, floor: int, every_bytes: int = 256 * 1024**2) -> None:
        self._path = path
        self._floor = floor
        self._every = every_bytes
        self._next = 0

    def __call__(self, compressed: int, _selected: int) -> None:
        if compressed < self._next:
            return
        self._next = compressed + self._every
        have = free_bytes(self._path)
        if have < self._floor:
            raise EvidenceSetError(
                f"Free disk space under {self._path} fell to {have / 1024**3:.1f} GiB, under the {self._floor / 1024**3:.1f} GiB "
                "floor; the build was stopped and its part deleted."
            )


def _progress(reporter: Any, started: float, total: int, guard: Callable[[int, int], None] | None) -> Callable[[int, int], None]:
    state = {"next": 0}
    step = 2 * 1024**3

    def tick(compressed: int, selected: int) -> None:
        if guard:
            guard(compressed, selected)
        if compressed >= state["next"]:
            state["next"] = compressed + step
            elapsed = time.monotonic() - started
            say(
                f"  {compressed / 1024**3:.1f} of {total / 1024**3:.1f} GiB read ({100 * compressed / total:.0f}%), "
                f"{selected / 1024**3:.2f} GiB selected, {elapsed / 60:.0f} min",
                reporter,
            )

    return tick


def build_partition(
    root: Path,
    *,
    keep_source: bool = False,
    reporter: Any = None,
    min_free_bytes: int | None = None,
    open_stream: Callable[[str, int], Any] | None = None,
) -> dict[str, Any]:
    """Build the partition under ``root`` from the official files and return its manifest record.

    Order: the four small files (md5-checked), the organism list against the species table, the disk check, then the archive:
    streamed in one pass (default) or stored and selected (``keep_source``). The selection is written to
    ``<partition>.part`` and renamed only when every pinned number matches; otherwise the part is deleted and
    :class:`EvidenceSetError` names what differs. ``min_free_bytes`` (default ``orthodb_min_free_bytes``) stops the build, and deletes
    the part, if the free space falls under it. ``open_stream(url, start)`` is the HTTP opener (a test passes a local one).
    """
    defaults = TOOL_DEFAULTS["gene_prediction"]
    attempts = int(defaults["orthodb_stream_attempts"])
    floor = int(defaults["orthodb_min_free_bytes"] if min_free_bytes is None else min_free_bytes)
    organisms = read_organism_list()
    directory = release_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    problem = disk_problem(root, keep_source=keep_source)
    if problem:
        raise EvidenceSetError(problem)
    for pinned in SMALL_FILES:
        fetch_small_file(pinned, directory, reporter, open_stream)
    mismatch = organism_problems(organisms, directory / SPECIES_FILE)
    if mismatch:
        raise EvidenceSetError("; ".join(mismatch) + f". The list belongs to another release; review {ORGANISM_LIST_FILE}.")
    target = partition_path(root)
    part = target.with_name(target.name + ".part")
    started = time.monotonic()
    guard = FreeSpaceGuard(directory, floor)
    result: SelectionResult | None = None
    route = "stored_source" if keep_source else "stream"
    try:
        if keep_source:
            archive = download_source(
                SOURCE_FASTA.url,
                source_path(root),
                SOURCE_FASTA.size,
                SOURCE_FASTA.md5,
                attempts=attempts,
                reporter=reporter,
                open_stream=open_stream,
            )
            say(f"Selecting the {len(organisms)} organisms from {archive.name}", reporter)
            with archive.open("rb") as handle, part.open("wb") as out:
                result = select_from_stream(
                    read_chunks(handle), organisms, out, on_chunk=_progress(reporter, started, SOURCE_FASTA.size, guard)
                )
        else:
            last_error: Exception | None = None
            for attempt in range(1, attempts + 1):
                say(
                    f"Streaming {SOURCE_FASTA.url} ({SOURCE_FASTA.size / 1024**3:.1f} GiB) through md5, gunzip and the selection; "
                    f"the archive is not stored (attempt {attempt} of {attempts})",
                    reporter,
                )
                try:
                    with (open_stream or open_url)(SOURCE_FASTA.url, 0) as response, part.open("wb") as out:
                        result = select_from_stream(
                            read_chunks(response),
                            organisms,
                            out,
                            on_chunk=_progress(reporter, started, SOURCE_FASTA.size, guard),
                        )
                    break
                except (OSError, HTTPException, zlib.error, StreamError) as exc:
                    last_error = exc
                    part.unlink(missing_ok=True)
                    say(f"The stream failed ({exc}); a stream cannot resume, so it starts again", reporter)
            if result is None:
                raise EvidenceSetError(
                    f"The stream of {SOURCE_FASTA.url} failed {attempts} times ({last_error}). Rerun with --keep-source to download "
                    "the archive resumably, or download it by hand and use --keep-source."
                ) from last_error
        problems = selection_problems(result)
        if result.source_md5 != SOURCE_FASTA.md5 or result.source_bytes != SOURCE_FASTA.size:
            problems.insert(
                0,
                f"the archive is {result.source_bytes:,} bytes, md5 {result.source_md5}, not the pinned "
                f"{SOURCE_FASTA.size:,} bytes, md5 {SOURCE_FASTA.md5}",
            )
        if problems:
            raise EvidenceSetError(
                "The partition is not the pinned one (" + "; ".join(problems) + "). It was deleted and nothing was installed. "
                f"Review the pins in {PINS_MODULE}."
            )
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    os.replace(part, target)
    seconds = time.monotonic() - started
    say(
        f"Partition ready: {result.records:,} records of {result.organisms:,} organisms, {result.bytes_written:,} bytes, md5 {result.md5} "
        f"({seconds / 60:.0f} min)",
        reporter,
    )
    return build_record(result, route=route, seconds=seconds, source_kept=keep_source)


def register_partition(root: Path, path: Path, *, reporter: Any = None) -> dict[str, Any]:
    """``--from-file``: install an existing partition after its size and md5 match the pin. Nothing is downloaded.

    The file is hard-linked into place when it is on the same file system (no second 8 GB), else copied through a ``.part``. A file
    that is already the installed partition is left where it is. A wrong file is refused and nothing is changed.
    """
    path = path.expanduser()
    if not path.is_file():
        raise EvidenceSetError(f"--from-file {path} is not a file.")
    if path.stat().st_size != PARTITION.size:
        raise EvidenceSetError(
            f"--from-file {path} has {path.stat().st_size:,} bytes, not the pinned {PARTITION.size:,}; it is not the "
            f"{PARTITION.file_name} of the OrthoDB {ORTHODB_RELEASE} Pezizomycotina partition. Nothing was installed."
        )
    started = time.monotonic()
    say(f"Checking the md5 of {path} (pinned {PARTITION.md5})", reporter)
    digest, sha = hashlib.md5(), hashlib.sha256()  # noqa: S324
    with path.open("rb") as handle:
        for chunk in read_chunks(handle):
            digest.update(chunk)
            sha.update(chunk)
    if digest.hexdigest() != PARTITION.md5:
        raise EvidenceSetError(
            f"--from-file {path} has md5 {digest.hexdigest()}, not the pinned {PARTITION.md5}; it is not the "
            f"{PARTITION.file_name} of the OrthoDB {ORTHODB_RELEASE} Pezizomycotina partition. Nothing was installed."
        )
    target = partition_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    how = "in place"
    if not (target.exists() and os.path.samefile(path, target)):
        part = target.with_name(target.name + ".part")
        part.unlink(missing_ok=True)
        try:
            os.link(path, part)
            how = "hard-linked"
        except OSError:
            problem = disk_problem(root, keep_source=False)
            if problem:
                raise EvidenceSetError(problem) from None
            shutil.copyfile(path, part)
            how = "copied"
        os.replace(part, target)
    say(f"Partition registered ({how}): {target}", reporter)
    pinned = PARTITION
    result = SelectionResult(
        records=pinned.records,
        organisms=pinned.organisms,
        residues=pinned.residues,
        bytes_written=pinned.size,
        md5=digest.hexdigest(),
        sha256=sha.hexdigest(),
        records_scanned=pinned.source_records,
        records_with=dict(pinned.records_with),
    )
    record = build_record(result, route="from_file", seconds=time.monotonic() - started, source_kept=False)
    record["registered_from"] = str(path)
    record["registered_how"] = how
    return record


def build_record(result: SelectionResult, *, route: str, seconds: float, source_kept: bool) -> dict[str, Any]:
    """The manifest body of a verified partition (everything the install records beyond the pins)."""
    return {
        "tool": ORTHODB_TOOL,
        "release": ORTHODB_RELEASE,
        "licence": ORTHODB_LICENCE,
        "citation": ORTHODB_CITATION,
        "doi": ORTHODB_DOI,
        "source_files": {
            pinned.name: {"url": pinned.url, "bytes": pinned.size, "md5": pinned.md5} for pinned in (SOURCE_FASTA, *SMALL_FILES)
        },
        "selection": {
            "rule": SELECTION_RULE,
            "reference": SELECTION_REFERENCE,
            "organism_list": {
                "file": f"resources/gene_prediction/{ORGANISM_LIST_FILE}",
                "sha256": ORGANISM_LIST_SHA256,
                "organisms": PARTITION.organisms,
            },
            "organism_lineage_sha256": ORGANISM_LINEAGE_SHA256,
        },
        "partition": {
            "file": f"{ORTHODB_RELEASE}/{PARTITION.file_name}",
            **result.as_record(),
        },
        "build": {"route": route, "seconds": round(seconds, 1), "source_kept": source_kept},
    }


def install_manifest(root: Path, record: Mapping[str, Any]) -> None:
    write_manifest(root, ORTHODB_MANIFEST, dict(record))


def read_manifest(root: Path | None = None) -> dict[str, Any] | None:
    """The installed manifest, or ``None`` when there is none or it cannot be read."""
    try:
        data = json.loads(manifest_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# ---------------------------------------------------------------------------------------------
# Pre-flight (verify only)
# ---------------------------------------------------------------------------------------------


def orthodb_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed partition (empty: usable). A run's pre-flight sizes the file and reads the manifest;
    ``deep`` (``funsuite setup`` and ``--check-only``) also compares the md5 and sha256 of its bytes."""
    root = root or orthodb_root()
    fix = f"{SETUP_HINT}{asset_root_hint(ORTHODB_ROOT_KEY)}"
    manifest_file = manifest_path(root)
    manifest = read_manifest(root)
    if manifest is None:
        return [f"The OrthoDB {ORTHODB_RELEASE} Pezizomycotina partition is not installed ({manifest_file} missing or unreadable). {fix}"]
    problems: list[str] = []
    partition = manifest.get("partition") or {}
    selection = manifest.get("selection") or {}
    if manifest.get("release") != ORTHODB_RELEASE or partition.get("md5") != PARTITION.md5:
        problems.append(f"{manifest_file} records another release or partition than the package's {ORTHODB_RELEASE} / md5 {PARTITION.md5}. {fix}")
    if (selection.get("organism_list") or {}).get("sha256") != ORGANISM_LIST_SHA256:
        problems.append(f"The partition in {root} was selected with another organism list than the package's (sha256 {ORGANISM_LIST_SHA256[:12]}...). {fix}")
    path = partition_path(root)
    if not size_ok(path, PARTITION.size):
        problems.append(f"The partition file is missing or changed: {path} (expected {PARTITION.size} bytes). {fix}")
        return problems
    if deep:
        if md5_of(path) != PARTITION.md5:
            problems.append(f"The partition {path} does not match the pinned md5 {PARTITION.md5}; delete it and rerun setup. {fix}")
        elif PARTITION_SHA256:
            problem = file_problem(path, PARTITION.size, PARTITION_SHA256, deep=True, what="The OrthoDB partition", fix=fix)
            if problem:
                problems.append(problem)
    return problems


def orthodb_deep_problems() -> list[str]:
    """The checksum check ``funsuite setup`` and ``--check-only`` add to the size a run checks."""
    return orthodb_problems(deep=True)


def check_orthodb_health() -> dict[str, Any]:
    """Health record of the ``orthodb_pezizomycotina`` tool id (the ``check_tool_health`` shape). Nothing is downloaded."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = orthodb_problems()
    status["assets"]["partition"] = not problems
    manifest = read_manifest() or {}
    partition = manifest.get("partition") or {}
    status["records"] = partition.get("records")
    status["organisms"] = partition.get("organisms")
    status["release"] = manifest.get("release")
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    return status


def bootstrap_orthodb_pezizomycotina(
    reporter: Any = None,
    *,
    from_file: Path | str | None = None,
    keep_source: bool = False,
    target_dir: Path | None = None,
    min_free_bytes: int | None = None,
) -> Path:
    """Install the partition (installation only; ``funsuite setup``, ``funsuite bootstrap-orthodb-pezizomycotina``).

    Idempotent: an installation whose manifest and file match the pins is left alone (its checksum is compared by setup's
    verification step). ``from_file`` registers an existing partition after its md5 check and downloads nothing; ``keep_source``
    stores the 39.2 GB archive. Raises :class:`EvidenceSetError` (a ``RuntimeError``) and leaves no part file behind.
    """
    root = target_dir or orthodb_root()
    root.mkdir(parents=True, exist_ok=True)
    say(
        f"OrthoDB {ORTHODB_RELEASE} Pezizomycotina partition ({PARTITION.organisms} organisms, {PARTITION.records:,} proteins; "
        f"{ORTHODB_LICENCE}, {ORTHODB_CITATION})",
        reporter,
    )
    if from_file is None and not orthodb_problems(root):
        say(f"The partition is already installed and intact in {root}", reporter)
        return root
    if from_file is not None:
        record = register_partition(root, Path(from_file), reporter=reporter)
    else:
        record = build_partition(root, keep_source=keep_source, reporter=reporter, min_free_bytes=min_free_bytes)
    install_manifest(root, record)
    remaining = orthodb_problems(root)
    if remaining:
        raise EvidenceSetError("OrthoDB bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    return root


# ---------------------------------------------------------------------------------------------
# The light set and the MetaEuk target database (the setup tool ``gene_evidence``)
# ---------------------------------------------------------------------------------------------

EVIDENCE_TOOL = "gene_evidence"
EVIDENCE_ROOT_KEY = "gene_evidence"
EVIDENCE_MANIFEST = "funsuite_gene_evidence_manifest.json"
LIGHT_SET_FASTA = "light_set.faa"
LIGHT_SET_TABLE = "light_set.tsv"
METAEUK_DB_DIR = "metaeuk"
METAEUK_DB_NAME = "targetDB"
#: NCBI taxid of Ascomycota: the user's rule of 2026-10-25 filters the MIBiG proteins of the gene-prediction evidence to it.
ASCOMYCOTA_TAXID = 4890
LIGHT_SET_RULE = (
    "Swiss-Prot Fungi, whole (every reviewed fungal entry of the refhits database); MIBiG 5.0rc1 (pre-release), only the proteins whose "
    "entry's taxon (the NCBI taxid MIBiG records for the entry) has Ascomycota (NCBI taxid 4890) in its lineage in the pinned NCBI Taxonomy"
)
LIGHT_TABLE_COLUMNS: tuple[str, ...] = ("target_id", "source", "release", "taxon_id", "organism", "mibig_accession")
EVIDENCE_SETUP_HINT = f"Run 'funsuite setup --tools {EVIDENCE_TOOL}' during installation."
#: The refhits databases the light set is read from (the keys of ``refhits_db``).
SWISSPROT_KEY = "swissprot_fungi"
MIBIG_KEY = "mibig"


def evidence_root() -> Path:
    """The asset root of the light set and the MetaEuk database: ``FUNSUITE_GENE_EVIDENCE_DIR`` or ``third_party/gene_evidence``."""
    return tool_asset_root(EVIDENCE_ROOT_KEY)


def light_set_path(root: Path | None = None) -> Path:
    return (root or evidence_root()) / LIGHT_SET_FASTA


def light_table_path(root: Path | None = None) -> Path:
    return (root or evidence_root()) / LIGHT_SET_TABLE


def metaeuk_database_prefix(root: Path | None = None) -> Path:
    """``<root>/metaeuk/targetDB``: the prefix of the MetaEuk target database over the light set and the partition."""
    return (root or evidence_root()) / METAEUK_DB_DIR / METAEUK_DB_NAME


def evidence_manifest_path(root: Path | None = None) -> Path:
    return (root or evidence_root()) / EVIDENCE_MANIFEST


def read_fasta_records(path: Path) -> Iterator[tuple[str, str]]:
    """``(name, sequence)`` of each record of a FASTA file (the name is the header up to the first white space)."""
    name: str | None = None
    parts: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for raw in handle:
            line = raw.rstrip("\n")
            if line.startswith(">"):
                if name is not None:
                    yield name, "".join(parts)
                name, parts = (line[1:].split() or [""])[0], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        yield name, "".join(parts)


class LineageNode(Protocol):
    taxid: int
    rank: str
    name: str


class LineageLike(Protocol):
    """What the Ascomycota filter reads of a lineage (``taxonomy.Lineage`` has it): whether the taxid resolved, its status, its nodes."""

    @property
    def found(self) -> bool: ...
    @property
    def status(self) -> str: ...
    @property
    def nodes(self) -> Sequence[LineageNode]: ...


@dataclass
class MibigSelection:
    """The MIBiG proteins the Ascomycota rule keeps, and the counts it leaves in the manifest."""

    kept: list[str]
    left_out: list[str]
    entries_kept: int
    entries_left_out: int
    taxa_kept: int
    taxa_left_out: int
    left_out_by_phylum: dict[str, int]


def select_mibig_ascomycota(
    references: Mapping[str, Mapping[str, Any]], lineage_of: Callable[[int], LineageLike], ascomycota: int = ASCOMYCOTA_TAXID
) -> MibigSelection:
    """The MIBiG proteins (``references``: ``refs.tsv`` of the refhits build, by reference id) whose entry's taxon lies in ``ascomycota``.

    A protein with no ``taxon_id``, or whose taxid the pinned NCBI Taxonomy cannot resolve, is an :class:`EvidenceSetError` naming
    them: the taxonomy of an entry is read, never inferred. The kept ids keep the order of ``references``.
    """
    no_taxon = [ref_id for ref_id, meta in references.items() if meta.get("taxon_id") in (None, "", "None")]
    if no_taxon:
        raise EvidenceSetError(
            f"{len(no_taxon)} MIBiG proteins of the refhits build carry no taxon id ({', '.join(no_taxon[:5])}...): the light set filters "
            "MIBiG by each entry's taxon and never infers it. Stop and review the build (T491)."
        )
    inside: dict[int, bool] = {}
    phylum_of: dict[int, str] = {}
    unresolved: list[str] = []
    for taxid in sorted({int(meta["taxon_id"]) for meta in references.values()}):
        lineage = lineage_of(taxid)
        if not lineage.found:
            unresolved.append(f"{taxid} ({lineage.status})")
            continue
        inside[taxid] = any(node.taxid == ascomycota for node in lineage.nodes)
        phylum_of[taxid] = next((node.name for node in lineage.nodes if node.rank == "phylum"), "no phylum")
    if unresolved:
        raise EvidenceSetError(
            f"The pinned NCBI Taxonomy does not resolve the MIBiG taxon ids {', '.join(unresolved)}: nothing is inferred. Review the "
            "taxdump pin or the MIBiG build (T491)."
        )
    kept: list[str] = []
    left_out: list[str] = []
    by_phylum: Counter[str] = Counter()
    for ref_id, meta in references.items():
        taxid = int(meta["taxon_id"])
        if inside[taxid]:
            kept.append(ref_id)
        else:
            left_out.append(ref_id)
            by_phylum[phylum_of[taxid]] += 1

    def entry(ref_id: str) -> str:
        return str(references[ref_id].get("mibig_accession") or ref_id.split(":")[0])

    return MibigSelection(
        kept=kept,
        left_out=left_out,
        entries_kept=len({entry(ref_id) for ref_id in kept}),
        entries_left_out=len({entry(ref_id) for ref_id in left_out}),
        taxa_kept=sum(1 for value in inside.values() if value),
        taxa_left_out=sum(1 for value in inside.values() if not value),
        left_out_by_phylum=dict(sorted(by_phylum.items())),
    )


def write_light_set(
    directory: Path,
    swissprot: Iterable[tuple[str, str]],
    swissprot_refs: Mapping[str, Mapping[str, Any]],
    mibig: Iterable[tuple[str, str]],
    mibig_refs: Mapping[str, Mapping[str, Any]],
    keep_mibig: set[str],
    releases: Mapping[str, str],
) -> dict[str, Any]:
    """Write ``light_set.faa`` (Swiss-Prot Fungi whole, then the kept MIBiG proteins; one line per sequence) and ``light_set.tsv`` into
    ``directory`` through ``.part`` files; return their sizes, sha256 and the record counts. A duplicate id is an error."""
    directory.mkdir(parents=True, exist_ok=True)
    fasta, table = directory / LIGHT_SET_FASTA, directory / LIGHT_SET_TABLE
    seen: set[str] = set()
    counts = {SWISSPROT_KEY: 0, MIBIG_KEY: 0}
    residues = 0
    parts = (fasta.with_name(fasta.name + ".part"), table.with_name(table.name + ".part"))
    try:
        with parts[0].open("w", encoding="utf-8") as out, parts[1].open("w", encoding="utf-8") as tab:
            tab.write("\t".join(LIGHT_TABLE_COLUMNS) + "\n")
            for source, records, refs in ((SWISSPROT_KEY, swissprot, swissprot_refs), (MIBIG_KEY, mibig, mibig_refs)):
                for target_id, sequence in records:
                    if source == MIBIG_KEY and target_id not in keep_mibig:
                        continue
                    if target_id in seen:
                        raise EvidenceSetError(f"The light set would hold the id {target_id} twice.")
                    seen.add(target_id)
                    meta = refs.get(target_id) or {}
                    out.write(f">{target_id}\n{sequence}\n")
                    tab.write(
                        "\t".join(
                            str(value if value not in (None, "None") else "")
                            for value in (
                                target_id,
                                source,
                                releases[source],
                                meta.get("taxon_id"),
                                str(meta.get("organism") or "").replace("\t", " "),
                                meta.get("mibig_accession") if source == MIBIG_KEY else "",
                            )
                        )
                        + "\n"
                    )
                    counts[source] += 1
                    residues += len(sequence)
        for part, final in zip(parts, (fasta, table), strict=True):
            os.replace(part, final)
    except BaseException:
        for part in parts:
            part.unlink(missing_ok=True)
        raise
    return {
        "records": counts[SWISSPROT_KEY] + counts[MIBIG_KEY],
        "records_by_source": counts,
        "residues": residues,
        "fasta": {"file": LIGHT_SET_FASTA, "bytes": fasta.stat().st_size, "sha256": sha256_of(fasta)},
        "table": {"file": LIGHT_SET_TABLE, "bytes": table.stat().st_size, "sha256": sha256_of(table)},
    }


def refhits_identity() -> dict[str, Any]:
    """The identity of the installed refhits databases the light set is made from: the builder version and, per source, the release and
    the sha256 of its FASTA (read from the installed ``manifest.json``)."""
    from .. import refhits_db

    try:
        manifest = json.loads((refhits_db.refhits_root() / refhits_db.MANIFEST_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EvidenceSetError(f"The refhits databases are not readable ({exc}). Run 'funsuite setup --tools refhits'.") from exc
    databases = manifest.get("databases") or {}
    identity: dict[str, Any] = {"builder_version": manifest.get("builder_version")}
    for key in (SWISSPROT_KEY, MIBIG_KEY):
        record = databases.get(key) or {}
        identity[key] = {"release": record.get("release"), "fasta_sha256": record.get("fasta_sha256"), "entries": record.get("entries")}
    return identity


def export_light_set(directory: Path, reporter: Any = None) -> dict[str, Any]:
    """Export the light set from the installed refhits databases into ``directory`` and return its manifest record.

    Swiss-Prot Fungi is exported whole; the MIBiG 5.0rc1 proteins are filtered to Ascomycota by each entry's taxon id and the pinned NCBI
    Taxonomy (``funsuite setup --tools taxdump``). The databases are read through ``refhits_db``'s own helpers
    (``refhits_root``, ``database_files``, ``read_references``).
    """
    from .. import refhits_db
    from ..taxonomy import Taxonomy, TaxonomyError

    identity = refhits_identity()
    health = refhits_db.check_refhits_health()
    if not health.get("ready"):
        raise EvidenceSetError("The refhits databases are not ready: " + "; ".join(health.get("errors", [])))
    root = refhits_db.refhits_root()
    files = {key: refhits_db.database_files(key) for key in (SWISSPROT_KEY, MIBIG_KEY)}
    say("Reading Swiss-Prot Fungi and MIBiG 5.0rc1 from the refhits databases", reporter)
    swissprot_refs = refhits_db.read_references(root / files[SWISSPROT_KEY]["refs"])
    mibig_refs = refhits_db.read_references(root / files[MIBIG_KEY]["refs"])
    try:
        with Taxonomy.open_installed() as taxonomy:
            selection = select_mibig_ascomycota(mibig_refs, taxonomy.lineage)
            taxonomy_record = {
                key: taxonomy.provenance().get(key) for key in ("source_name", "source_sha256", "snapshot_date") if key in taxonomy.provenance()
            }
    except TaxonomyError as exc:
        raise EvidenceSetError(f"The pinned NCBI Taxonomy cannot be read ({exc}). Run 'funsuite setup --tools taxdump'.") from exc
    say(
        f"MIBiG Ascomycota filter: {len(selection.kept):,} of {len(mibig_refs):,} proteins kept ({selection.entries_kept:,} entries), "
        f"{len(selection.left_out):,} left out ({selection.entries_left_out:,} entries; " + ", ".join(f"{k} {v}" for k, v in selection.left_out_by_phylum.items()) + ")",
        reporter,
    )
    releases = {key: str(identity[key]["release"]) for key in (SWISSPROT_KEY, MIBIG_KEY)}
    written = write_light_set(
        directory,
        read_fasta_records(root / files[SWISSPROT_KEY]["faa"]),
        swissprot_refs,
        read_fasta_records(root / files[MIBIG_KEY]["faa"]),
        mibig_refs,
        set(selection.kept),
        releases,
    )
    return {
        **written,
        "rule": LIGHT_SET_RULE,
        "ascomycota_taxid": ASCOMYCOTA_TAXID,
        "refhits": identity,
        "taxonomy": taxonomy_record,
        "swissprot_fungi": {"proteins": written["records_by_source"][SWISSPROT_KEY], "release": releases[SWISSPROT_KEY]},
        "mibig": {
            "release": releases[MIBIG_KEY],
            "proteins_in_build": len(mibig_refs),
            "proteins_kept": len(selection.kept),
            "proteins_left_out": len(selection.left_out),
            "entries_kept": selection.entries_kept,
            "entries_left_out": selection.entries_left_out,
            "taxa_kept": selection.taxa_kept,
            "taxa_left_out": selection.taxa_left_out,
            "left_out_by_phylum": selection.left_out_by_phylum,
            "proteins_without_taxon": 0,
        },
    }


def read_evidence_manifest(root: Path | None = None) -> dict[str, Any] | None:
    try:
        data = json.loads(evidence_manifest_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def evidence_disk_problem(root: Path) -> str | None:
    """Why there is not enough room for the light set and the MetaEuk database (about the size of the partition) under ``root``."""
    need = PARTITION.size + int(TOOL_DEFAULTS["gene_prediction"]["orthodb_free_space_margin_bytes"])
    have = free_bytes(root)
    if have >= need:
        return None
    gib = 1024**3
    return (
        f"Not enough free disk space under {root}: {have / gib:.1f} GiB free, {need / gib:.1f} GiB needed for the MetaEuk database "
        f"(about the size of the {PARTITION.size / gib:.1f} GiB partition) and a margin. Free some space or set FUNSUITE_GENE_EVIDENCE_DIR."
    )


def bootstrap_gene_evidence(reporter: Any = None, *, target_dir: Path | None = None) -> Path:
    """Build the light set and the MetaEuk target database over it and the partition (installation only; ``funsuite setup``).

    Requires the installed partition, the refhits databases, the pinned NCBI Taxonomy and the MetaEuk helper environment (each is a
    setup requirement). Idempotent: an installation whose manifest matches the current partition, refhits databases and MetaEuk
    version is left alone. Raises :class:`EvidenceSetError` and leaves no partial database behind.
    """
    from . import metaeuk as mk

    root = target_dir or evidence_root()
    root.mkdir(parents=True, exist_ok=True)
    if not evidence_problems(root):
        say(f"The light set and the MetaEuk database are already installed and intact in {root}", reporter)
        return root
    for health in (check_orthodb_health(), mk.check_metaeuk_health()):
        if not health.get("ready"):
            raise EvidenceSetError(f"{health['name']} is not ready: " + "; ".join(health.get("errors", [])))
    problem = evidence_disk_problem(root)
    if problem:
        raise EvidenceSetError(problem)
    say("Exporting the light set (Swiss-Prot Fungi + MIBiG 5.0rc1 Ascomycota)", reporter)
    light = export_light_set(root, reporter)
    say(f"Light set: {light['records']:,} proteins ({light['swissprot_fungi']['proteins']:,} Swiss-Prot Fungi, {light['mibig']['proteins_kept']:,} MIBiG)", reporter)
    partition = partition_path()
    prefix = metaeuk_database_prefix(root)
    say(f"Building the MetaEuk target database over the light set and the partition with MetaEuk {mk.METAEUK_VERSION} (one thread)", reporter)
    from ..defaults import INSTALL_TIMEOUT_S

    database = mk.create_database([light_set_path(root), partition], prefix, seconds=INSTALL_TIMEOUT_S)
    database["files"] = {
        path.name: {"bytes": path.stat().st_size, "sha256": sha256_of(path)} for path in mk.database_files(prefix)
    }
    database["inputs"] = [LIGHT_SET_FASTA, f"{ORTHODB_RELEASE}/{PARTITION.file_name}"]
    database["prefix"] = f"{METAEUK_DB_DIR}/{METAEUK_DB_NAME}"
    orthodb = read_manifest() or {}
    manifest = {
        "policy_version": TOOL_DEFAULTS["gene_prediction"]["policy_version"],
        "light_set": light,
        "orthodb_partition": {
            "release": ORTHODB_RELEASE,
            "md5": PARTITION.md5,
            "records": PARTITION.records,
            "organisms": PARTITION.organisms,
            "sha256": (orthodb.get("partition") or {}).get("sha256"),
            "organism_list_sha256": ORGANISM_LIST_SHA256,
            "licence": ORTHODB_LICENCE,
            "citation": ORTHODB_CITATION,
        },
        "metaeuk_database": database,
    }
    write_manifest(root, EVIDENCE_MANIFEST, manifest)
    remaining = evidence_problems(root)
    if remaining:
        raise EvidenceSetError("Gene-evidence bootstrap incomplete:\n  - " + "\n  - ".join(remaining))
    say(
        f"MetaEuk database ready: {database['bytes']:,} bytes in {database['build_seconds'] / 60:.1f} min ({prefix}); "
        f"{light['records']:,} light-set proteins + {PARTITION.records:,} OrthoDB proteins",
        reporter,
    )
    return root


def evidence_problems(root: Path | None = None, *, deep: bool = False) -> list[str]:
    """What is wrong with the installed light set and MetaEuk database (empty: usable). A run's pre-flight sizes the files, compares the
    manifest with the installed partition, refhits databases and MetaEuk version; ``deep`` also compares every sha256."""
    from . import metaeuk as mk

    root = root or evidence_root()
    fix = f"{EVIDENCE_SETUP_HINT}{asset_root_hint(EVIDENCE_ROOT_KEY)}"
    manifest = read_evidence_manifest(root)
    if manifest is None:
        return [f"The light set and the MetaEuk database are not installed ({evidence_manifest_path(root)} missing or unreadable). {fix}"]
    problems: list[str] = []
    light = manifest.get("light_set") or {}
    database = manifest.get("metaeuk_database") or {}
    recorded_partition = manifest.get("orthodb_partition") or {}
    if recorded_partition.get("md5") != PARTITION.md5 or recorded_partition.get("organism_list_sha256") != ORGANISM_LIST_SHA256:
        problems.append(f"The MetaEuk database in {root} was built over another OrthoDB partition than the package's. {fix}")
    if manifest.get("policy_version") is None:
        problems.append(f"{evidence_manifest_path(root)} records no policy version. {fix}")
    if database.get("metaeuk_version") != mk.METAEUK_VERSION:
        problems.append(
            f"The MetaEuk database in {root} was built with MetaEuk {database.get('metaeuk_version')}, the package pins {mk.METAEUK_VERSION}. {fix}"
        )
    try:
        current = refhits_identity()
    except EvidenceSetError as exc:
        problems.append(str(exc))
    else:
        if current != (light.get("refhits") or {}):
            problems.append(f"The light set in {root} was exported from other refhits databases than the installed ones. {fix}")
    for key, relative in (("fasta", LIGHT_SET_FASTA), ("table", LIGHT_SET_TABLE)):
        record = light.get(key) or {}
        problem = file_problem(
            root / relative, int(record.get("bytes") or -1), str(record.get("sha256") or ""), deep=deep, what=f"The light-set file {relative}", fix=fix
        )
        if problem:
            problems.append(problem)
    prefix = metaeuk_database_prefix(root)
    files = database.get("files") or {}
    for path in mk.database_files(prefix):
        record = files.get(path.name) or {}
        problem = file_problem(
            path, int(record.get("bytes") or -1), str(record.get("sha256") or ""), deep=deep, what="A MetaEuk database file", fix=fix
        )
        if problem:
            problems.append(problem)
    return problems


def evidence_deep_problems() -> list[str]:
    """The checksum check ``funsuite setup`` and ``--check-only`` add to the sizes a run checks."""
    return evidence_problems(deep=True)


def check_gene_evidence_health() -> dict[str, Any]:
    """Health record of the ``gene_evidence`` tool id (the ``check_tool_health`` shape). Nothing is downloaded."""
    status: dict[str, Any] = {"name": EVIDENCE_TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problems = evidence_problems()
    status["assets"]["light_set_and_database"] = not problems
    manifest = read_evidence_manifest() or {}
    status["light_set_records"] = (manifest.get("light_set") or {}).get("records")
    status["database_bytes"] = (manifest.get("metaeuk_database") or {}).get("bytes")
    if problems:
        status["ready"] = False
        status["errors"].extend(problems)
    return status


# ---------------------------------------------------------------------------------------------
# Provenance for the Gene Prediction report (``GenePredictionReport.evidence``, T547's EvidenceSetRecord)
# ---------------------------------------------------------------------------------------------


def evidence_records() -> list[Any]:
    """The three ``EvidenceSetRecord`` a run of Gene Prediction records for the evidence it searched: the OrthoDB partition (release, the md5 of
    the official files it came from, the organism list's sha256, the counts), the light set (releases, the filter, the counts of what
    the Ascomycota rule kept and left out) and the MetaEuk database (version, argv, build time, bytes, every file's sha256).

    Built from the two installed manifests; a missing manifest is an :class:`EvidenceSetError` naming the setup command (a run has
    verified both before it starts, so this is a programming error there, never a silent empty record).
    """
    from ..consolidation.models import EvidenceFile, EvidenceSetRecord

    orthodb = read_manifest()
    evidence = read_evidence_manifest()
    if orthodb is None or evidence is None:
        raise EvidenceSetError(f"The evidence sets are not installed. {SETUP_HINT} {EVIDENCE_SETUP_HINT}")
    partition = orthodb["partition"]
    selection = orthodb["selection"]
    sources = orthodb["source_files"]
    light = evidence["light_set"]
    database = evidence["metaeuk_database"]
    files = [
        EvidenceFile(name=name, md5=record["md5"], size_bytes=record["bytes"]) for name, record in sources.items()
    ]
    files.append(EvidenceFile(name=ORGANISM_LIST_FILE, sha256=selection["organism_list"]["sha256"]))
    files.append(EvidenceFile(name=partition["file"], md5=partition["md5"], sha256=partition["sha256"], size_bytes=partition["bytes"]))
    records = [
        EvidenceSetRecord(
            name="OrthoDB Pezizomycotina partition",
            release=orthodb["release"],
            source=ORTHODB_BASE_URL,
            licence=orthodb["licence"],
            filter=f"{selection['rule']} ({selection['reference']}); {selection['organism_list']['organisms']} organisms",
            record_count=partition["records"],
            files=files,
            details={
                "organisms": partition["organisms"],
                "residues": partition["residues"],
                "records_scanned": partition["records_scanned"],
                "records_with_nonstandard_residue": partition["records_with_nonstandard_residue"],
                "organism_list_sha256": selection["organism_list"]["sha256"],
                "build_route": orthodb["build"]["route"],
                "citation": orthodb["citation"],
            },
        ),
        EvidenceSetRecord(
            name="Light set",
            release=f"Swiss-Prot Fungi {light['swissprot_fungi']['release']}; MIBiG {light['mibig']['release']}",
            source="refhits databases (funsuite setup --tools refhits)",
            licence="CC BY 4.0 (UniProtKB; MIBiG as the refhits build records it)",
            filter=light["rule"],
            record_count=light["records"],
            files=[
                EvidenceFile(name=light["fasta"]["file"], sha256=light["fasta"]["sha256"], size_bytes=light["fasta"]["bytes"]),
                EvidenceFile(name=light["table"]["file"], sha256=light["table"]["sha256"], size_bytes=light["table"]["bytes"]),
            ],
            details={
                "swissprot_fungi_proteins": light["swissprot_fungi"]["proteins"],
                "mibig": light["mibig"],
                "taxonomy": light["taxonomy"],
                "refhits": light["refhits"],
            },
        ),
        EvidenceSetRecord(
            name="MetaEuk database",
            release=f"MetaEuk {database['metaeuk_version']}",
            source="metaeuk createdb over the light set and the OrthoDB partition",
            record_count=light["records"] + partition["records"],
            files=[
                EvidenceFile(name=name, sha256=record["sha256"], size_bytes=record["bytes"]) for name, record in database["files"].items()
            ],
            details={
                "bytes": database["bytes"],
                "build_seconds": database["build_seconds"],
                "argv": database["argv"],
                "method": database["method"],
                "inputs": database["inputs"],
            },
        ),
    ]
    return records


__all__ = [
    "PARTITION",
    "bootstrap_gene_evidence",
    "check_gene_evidence_health",
    "evidence_records",
    "EvidenceSetError",
    "asset_dir_variable",
    "bootstrap_orthodb_pezizomycotina",
    "build_partition",
    "check_orthodb_health",
    "orthodb_deep_problems",
    "orthodb_problems",
    "orthodb_root",
    "partition_path",
    "read_organism_list",
    "register_partition",
    "select_from_stream",
    "sha256_of",
]
