"""The MEROPS peptidase library BGC Annotate's ``merops`` annotator searches with DIAMOND (T273; spec
``docs/bgc_annotate.md`` §5, §7, §9 and §20).

MEROPS (https://www.ebi.ac.uk/merops/, hosted by EMBL-EBI) classifies peptidases and their protein inhibitors into
families (``S09``), grouped into clans (``SC``) by evolutionary origin, each family's letter naming its catalytic type. Its
site names **Release 12.5** (8 September 2023, "a data update", whose note says "the sequence, code and family tables have
not yet been updated"); no newer release exists on 2026-10-21. Two files of its download area are pinned by size and
sha256 and downloaded only by ``funsuite setup --tools merops`` (:func:`bootstrap_merops`) into the asset root
``FUNSUITE_MEROPS_DIR`` (default ``third_party/merops``):

* ``current_release/meropsscan.lib`` (2023-01-19): the "MEROPS Scan Sequences", the peptidase and inhibitor **units**
  (the part of a protein responsible for its activity) of every family type example and peptidase/inhibitor holotype,
  the library MEROPS's own batch BLAST searched. The download page's link still names ``merops_scan.lib``, the older
  file beside it (2019-05-17, Release 12.1's time); ``meropsscan.lib`` is the newer library (5,098 units against 5,009:
  101 new, 12 dropped, 192 headers changed), and 5,096 of its units are in ``current_release/pepunit.lib`` (2023-02-22, every
  unit of MEROPS) with the same sequence, the 101 new ones among them (measured on 2026-10-21). It is the one pinned
  (decision 37: the newest release when a card runs).
* ``current_release/database_files/family.sql`` (2022-01-12): MEROPS's ``family`` table, the clan, subclan, name and kind
  (peptidase or inhibitor) of each family, as SQL ``INSERT`` statements that name their columns.

Licence: "The MEROPS database is is [sic] provided under the terms of the GNU Library General Public License and the complete
content of the database is referred to as the 'Library'" (the site's *Availability* page, linked as its "Terms of use";
no version is stated and the link goes to https://www.gnu.org/copyleft/lgpl.html); EMBL-EBI's own terms place "no
additional restrictions on the use or redistribution of the data ... other than those provided by the original data
owners" and expect attribution. Flagged for decision 13's review (``docs/third_party_licenses.md``).

Setup parses the library's FASTA headers (:func:`parse_header`: ``>MER0000002 - chymotrypsin A (cattle-type) (Bos taurus)
[S01.001]#S01A#{peptidase unit: 34-263}~source XP_608091~``), joins each unit to its family's row of the family table and
writes ``merops.faa`` (the unit sequences named by MERNUM), ``merops.refs.tsv`` (``<MERNUM>\\t<json>``) and
``merops.dmnd`` (``diamond makedb``, the DIAMOND of ``funsuite-mibig-blast``), then ``manifest.json``. A run only verifies
(:func:`check_merops_health`) and searches (:class:`MeropsSearch`): nothing is downloaded or built at run time.

A unit whose identifier has a nine as the first digit after the dot (``S33.971``) is MEROPS's **non-peptidase homologue**,
a protein of a peptidase family that lacks catalytic residues (:data:`NON_PEPTIDASE_HOMOLOGUE_ID`, T477; 465 of the 5,098
units, 350 of peptidase families and 115 of inhibitor families): its metadata says so (``non_peptidase_homologue``) and the
annotator's row names no peptidase (:mod:`funsuite_bgc_np.bgc_annotate.merops`).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .annotation_contract import NoUsableTranslation, normalize_translation, sequence_key
from .defaults import TOOL_DEFAULTS, available_cpus
from .mibig_blast import MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, MIBIG_BLAST_ENV_VAR, diamond_build_problem, resolve_binary
from .refhits_db import PinMismatch, PinnedFile, blastp_command, download, fetch_pinned, parse_hits, read_references
from .reporting import PipelineReporter, TimeLimit, run_process
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_MEROPS_DIR``).
TOOL = "merops"
#: Where ``funsuite merops`` writes in a sample's results tree when it is given a sample.
MEROPS_DIR = "merops"
#: The version of the parsing and building rules below: in the manifest and the annotator's cache key, so a change
#: rebuilds the database (the pre-flight asks for it) and annotates every protein again. 2 (T477): every unit's metadata
#: states whether it is a non-peptidase homologue (:func:`is_non_peptidase_homologue`).
BUILDER_VERSION = "2"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."
MANIFEST_FILE = "manifest.json"
#: The ``db_name`` of the rows and the database's name in the tool run.
DB_NAME = "MEROPS"
#: The release the MEROPS site names (no file states one: recorded as ``pinned``, spec §3.4).
RELEASE = "12.5"
RELEASE_NOTE = (
    "MEROPS Release 12.5 (8 September 2023), the release the MEROPS site names; its release note says the sequence, code "
    "and family tables were not updated in it. meropsscan.lib of current_release is dated 2023-01-19 and "
    "database_files/family.sql 2022-01-12 (their Last-Modified)."
)
LICENCE = (
    "GNU Library General Public License, no version stated (MEROPS 'Availability' page, its 'Terms of use': \"The MEROPS "
    "database is is [sic] provided under the terms of the GNU Library General Public License and the complete content of "
    "the database is referred to as the 'Library'\"; the link goes to https://www.gnu.org/copyleft/lgpl.html). EMBL-EBI's "
    "terms of use add no restriction and expect attribution."
)
CITATION = (
    "Rawlings, N.D., Barrett, A.J., Thomas, P.D., Huang, X., Bateman, A. & Finn, R.D. (2018) The MEROPS database of "
    "proteolytic enzymes, their substrates and inhibitors in 2017 and a comparison with peptidases in the PANTHER database. "
    "Nucleic Acids Res. 46:D624-D632, doi:10.1093/nar/gkx1134 (the reference the MEROPS home page gives)"
)
_CURRENT = "https://ftp.ebi.ac.uk/pub/databases/merops/current_release"
#: The peptidase and inhibitor units of the family type examples and holotypes (the "MEROPS Scan Sequences").
LIBRARY = PinnedFile(
    "meropsscan.lib",
    f"{_CURRENT}/meropsscan.lib",
    1996257,
    "300ef75b17323d92baa13c1028f5049f60ff0b3afb75eb2337b08efac0ac8439",
)
#: MEROPS's family table: each family's clan, subclan, name and kind.
FAMILY_TABLE = PinnedFile(
    "family.sql",
    f"{_CURRENT}/database_files/family.sql",
    108782,
    "5283ba2a6cf0058a8d3643bfd9b48a80f19934779867a1971cf5c33ef3b0dbab",
)
PINNED_FILES: tuple[PinnedFile, ...] = (LIBRARY, FAMILY_TABLE)
#: The files a build installs, by role.
DATABASE_FILES: dict[str, str] = {"faa": "merops.faa", "refs": "merops.refs.tsv", "dmnd": "merops.dmnd"}
#: The library's text encoding: one header holds the byte 0x96, Windows-1252's en dash (``{inhibitor unit: 34–247}``
#: of MER0694553); every other byte is ASCII.
LIBRARY_ENCODING = "cp1252"

#: The catalytic type a MEROPS family's first letter names (MEROPS glossary, "Catalytic type": "The initial letters S, T,
#: C, A, G, M and U are used in forming the names of the clans and families of peptidases"; "Clan": the letter "P" for "a
#: clan containing families of more than one of the catalytic types serine, threonine and cysteine"; the asparagine
#: peptide lyases' clans NA-NE, "Asparagine nucleophile", in the family and clan tables). ``I`` is a family of peptidase
#: inhibitors, which has no catalytic type.
CATALYTIC_TYPES: dict[str, str] = {
    "A": "aspartic",
    "C": "cysteine",
    "G": "glutamic",
    "M": "metallo",
    "N": "asparagine",
    "P": "mixed",
    "S": "serine",
    "T": "threonine",
    "U": "unknown",
}
INHIBITOR_LETTER = "I"
CATALYTIC_TYPE_RULE = (
    "the first letter of the MEROPS family (MEROPS glossary, 'Catalytic type' and 'Clan'); an I family is a family of "
    "peptidase inhibitors and has no catalytic type"
)
#: A MEROPS identifier of a **non-peptidase homologue** (T477): the family, a dot and a number whose first digit is nine
#: (``S33.971``, ``C56.972``, ``S09.979``). MEROPS glossary, "Non-peptidase homologue": "A protein of known sequence that can
#: be placed in a peptidase family but lacks one or more of the expected catalytic residues is described as a non-peptidase
#: homologue. Some non-peptidase homologues are enzymes of other kinds ... In order to classify every human and mouse
#: peptidase homologue, we have used some special MEROPS ID identifiers for non-peptidase homologues in these species. These
#: all have a nine as the first digit after the dot. An example is haptoglobin-1 (S01.972)." (read 2026-10-28,
#: https://www.ebi.ac.uk/merops/about/glossary.shtml). The glossary states the convention for human and mouse; the pinned
#: library applies it to every organism it holds (465 of its 5,098 units, 350 in peptidase families and 115 in inhibitor
#: families: *Saccharomyces* GMP synthase C26.957, *Bacillus* brefeldin A esterase S09.951, *Xanthobacter* haloalkane
#: dehalogenase S33.990 ...), and the identifiers that open with a letter after the dot (``S01.A33``, an uncharacterized
#: peptidase of a model organism) are not of it. The rule is FunSuite's reading of that convention, so it is applied to the
#: identifier alone and recorded as ``non_peptidase_homologue`` on the unit.
NON_PEPTIDASE_HOMOLOGUE_ID = re.compile(r"^[A-Z]\d+[A-Z]?\.9\d\d$")
NON_PEPTIDASE_HOMOLOGUE_RULE = (
    "the MEROPS identifier has a nine as the first digit after the dot (MEROPS glossary, 'Non-peptidase homologue': a protein "
    "placed in a peptidase family that lacks one or more of the expected catalytic residues)"
)
#: The keys of a reference's metadata (``merops.refs.tsv``), the same for every unit (``null`` where MEROPS records none).
METADATA_KEYS: tuple[str, ...] = (
    "mernum",
    "merops_id",
    "name",
    "organism",
    "family",
    "subfamily",
    "family_name",
    "family_kind",
    "family_in_table",
    "clan",
    "subclan",
    "catalytic_type",
    "inhibitor",
    "non_peptidase_homologue",
    "unit_kind",
    "unit_text",
    "unit_ranges",
    "source_accession",
    "length",
)


# --------------------------------------------------------------------------------------------------------------------
# DIAMOND (the funsuite-mibig-blast env's, as the characterized-reference search's)


def search_options() -> tuple[str, ...]:
    """The card's DIAMOND options (``TOOL_DEFAULTS["merops"]``, a constant of the code): ``--sensitive --evalue 1e-5
    --max-target-seqs 5 --max-hsps 1``. No coverage filter: a peptidase unit is a part of its protein, so the query's
    coverage says nothing of the match, and the unit's own coverage is recorded (``t_coverage``)."""
    section = TOOL_DEFAULTS["merops"]
    return (
        f"--{section['sensitivity']}",
        "--evalue",
        format(float(section["evalue"]), "g"),
        "--max-target-seqs",
        str(int(section["max_target_seqs"])),
        "--max-hsps",
        str(int(section["max_hsps"])),
    )


def diamond_problem() -> str | None:
    """Why DIAMOND cannot run (``None``: it can). It is ``funsuite-mibig-blast``'s, reached through
    ``FUNSUITE_MIBIG_BLAST_ENV`` from any funsuite environment."""
    if resolve_binary("diamond"):
        return None
    env_bin = env_bin_dir(MIBIG_BLAST_ENV_VAR)
    if env_bin is not None:
        return (
            f"{MIBIG_BLAST_ENV_VAR} names {env_bin}, which lacks 'diamond'. Point it at the prefix (or bin/) of the conda "
            f"env '{MIBIG_BLAST_ENV_NAME}' created from {MIBIG_BLAST_ENV_FILE}. Nothing is installed at run time."
        )
    return (
        f"DIAMOND ('diamond') was not found in this environment and {MIBIG_BLAST_ENV_VAR} is not set. The MEROPS search of "
        f"the merops annotator needs it: DIAMOND lives in the conda env '{MIBIG_BLAST_ENV_NAME}' ({MIBIG_BLAST_ENV_FILE}), "
        f"which 'funsuite setup' creates and stores in {MIBIG_BLAST_ENV_VAR}.{unset_variable_note(MIBIG_BLAST_ENV_VAR)} "
        "Nothing is installed at run time."
    )


def diamond_binary() -> str:
    binary = resolve_binary("diamond")
    if not binary:
        raise RuntimeError(str(diamond_problem()))
    return binary


def diamond_version(limit: TimeLimit) -> str:
    """DIAMOND's version as ``diamond version`` prints it (``diamond version 2.2.8`` -> ``2.2.8``)."""
    result = run_process([diamond_binary(), "version"], limit=limit, capture_output=True, text=True, check=False)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise RuntimeError(f"'diamond version' gave no version (exit {result.returncode}): {(result.stderr or '').strip()[-300:]}")
    return found.group(1)


# --------------------------------------------------------------------------------------------------------------------
# The library's headers and the family table


#: ``>MERNUM - <name> (<organism>) [<MEROPS ID>]#<subfamily>#{<peptidase|inhibitor> unit: <ranges>}~source <accession>~``.
#: The name is greedy: a name may hold brackets of its own (``ubiquitin-specific peptidase 43 [misleading] (Homo
#: sapiens) [C19.108]``), and the MEROPS identifier is the last bracketed word before ``#``.
_HEADER = re.compile(
    r"^>?(?P<mernum>MER\d+) - (?P<name>.*) \[(?P<merops_id>[^\]\s]+)\]#(?P<subfamily>[^#]*)#"
    r"\{(?P<unit_kind>peptidase|inhibitor) unit: (?P<unit>[^}]*)\}~source (?P<source>[^~]*)~$"
)
#: The family part of a MEROPS identifier: a letter and digits (``S01``, ``C111``), or the code of an unsequenced
#: peptidase, a letter, ``9`` and the letter of its kind of activity (``S9G``: MEROPS glossary, "Unsequenced peptidase").
_FAMILY = re.compile(r"^[A-Z](?:\d{2,3}|9[A-Z])$")
#: A range of a unit: two positions joined by hyphens or an en dash (MEROPS writes ``690--727`` once and ``34–247`` once).
_RANGE = re.compile(r"^\s*(\d+)\s*(?:-+|–)\s*(\d+)\s*$")
_ORGANISM = re.compile(r"^(?P<name>.*?)\s*\((?P<organism>[^()]*)\)$")


@dataclass(frozen=True)
class MeropsHeader:
    """One unit of the library, as its FASTA header states it."""

    mernum: str
    name: str
    organism: str | None
    merops_id: str
    family: str
    subfamily: str
    unit_kind: str
    unit_text: str
    unit_ranges: tuple[tuple[int, int], ...]
    source_accession: str


def parse_unit(text: str) -> tuple[tuple[int, int], ...]:
    """The ranges of a unit (``34-263``; ``298-652, 690--727, 765-863``; ``34–247``), 1-based inclusive as MEROPS writes
    them; ``()`` when the text is not a list of ranges, which the reference then records as written only (the build
    counts such units: none in the pinned library)."""
    ranges: list[tuple[int, int]] = []
    for part in text.split(","):
        match = _RANGE.match(part)
        if not match:
            return ()
        ranges.append((int(match.group(1)), int(match.group(2))))
    return tuple(ranges)


def parse_header(line: str) -> MeropsHeader:
    """One header of the library. A header in another layout is a ``ValueError`` (the library is pinned, so the build
    fails rather than guess)."""
    match = _HEADER.match(line.rstrip("\r\n"))
    if not match:
        raise ValueError(f"not a MEROPS library header: {line.strip()[:200]!r}")
    merops_id = match.group("merops_id")
    family = merops_id.partition(".")[0]
    if "." not in merops_id or not _FAMILY.match(family):
        raise ValueError(f"not a MEROPS identifier: {merops_id!r} in {line.strip()[:200]!r}")
    full_name = match.group("name").strip()
    organism_match = _ORGANISM.match(full_name)
    name, organism = (organism_match.group("name"), organism_match.group("organism")) if organism_match else (full_name, None)
    unit = match.group("unit").strip()
    return MeropsHeader(
        mernum=match.group("mernum"),
        name=name.strip() or full_name,
        organism=(organism or "").strip() or None,
        merops_id=merops_id,
        family=family,
        subfamily=match.group("subfamily").strip(),
        unit_kind=match.group("unit_kind"),
        unit_text=unit,
        unit_ranges=parse_unit(unit),
        source_accession=match.group("source").strip(),
    )


def _sql_values(text: str) -> list[str | None]:
    """The values of one SQL ``VALUES (...)`` list: ``NULL``, a quoted string (``\\'`` and ``''`` escape a quote) or a
    bare number."""
    values: list[str | None] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char in " ,\t":
            index += 1
            continue
        if text.startswith("NULL", index):
            values.append(None)
            index += 4
            continue
        if char == "'":
            index += 1
            out: list[str] = []
            while True:
                if index >= len(text):
                    raise ValueError(f"unterminated string in {text[:200]!r}")
                if text[index] == "\\" and index + 1 < len(text):
                    out.append(text[index + 1])
                    index += 2
                elif text[index] == "'" and text.startswith("''", index):
                    out.append("'")
                    index += 2
                elif text[index] == "'":
                    index += 1
                    break
                else:
                    out.append(text[index])
                    index += 1
            values.append("".join(out))
            continue
        number = re.match(r"-?\d+(?:\.\d+)?", text[index:])
        if not number:
            raise ValueError(f"cannot read the value at {text[index:index + 40]!r}")
        values.append(number.group(0))
        index += len(number.group(0))
    return values


_INSERT = re.compile(r"^INSERT INTO family \((?P<columns>[^)]*)\) VALUES \((?P<values>.*)\)\s*;?\s*$", re.IGNORECASE)


def parse_family_table(lines: Iterable[str]) -> dict[str, dict[str, str | None]]:
    """MEROPS's ``family`` table from its SQL dump: one row per family by its id, the columns each statement names
    (``family, name, clan, subclan, audit_to, published, for_internet, type``). A family named by two statements keeps the
    last, the dump's order (the pinned table names ``DEL``, MEROPS's placeholder of deleted families, twice; no unit is
    of it). A statement in another form is a ``ValueError``."""
    families: dict[str, dict[str, str | None]] = {}
    for line in lines:
        text = line.strip()
        if not text:
            continue
        match = _INSERT.match(text)
        if not match:
            raise ValueError(f"not an INSERT INTO family statement with its columns: {text[:200]!r}")
        columns = [column.strip() for column in match.group("columns").split(",")]
        values = _sql_values(match.group("values"))
        if len(values) != len(columns):
            raise ValueError(f"{len(values)} values for {len(columns)} columns: {text[:200]!r}")
        row = dict(zip(columns, values, strict=True))
        family = row.get("family")
        if not family:
            raise ValueError(f"a family row without its id: {text[:200]!r}")
        families[family] = row
    return families


def catalytic_type(family: str) -> str | None:
    """The catalytic type the family's first letter names (:data:`CATALYTIC_TYPES`); ``None`` for an inhibitor family."""
    return CATALYTIC_TYPES.get(family[:1]) if family[:1] != INHIBITOR_LETTER else None


def is_non_peptidase_homologue(merops_id: str) -> bool:
    """Whether a MEROPS identifier is a non-peptidase homologue's (:data:`NON_PEPTIDASE_HOMOLOGUE_ID`): ``S33.971``,
    ``C56.972``, ``S09.979``; not ``S09.001`` (a peptidase) or ``S01.A33`` (an uncharacterized peptidase)."""
    return NON_PEPTIDASE_HOMOLOGUE_ID.fullmatch(merops_id) is not None


def reference_metadata(header: MeropsHeader, families: Mapping[str, Mapping[str, str | None]], length: int) -> dict[str, Any]:
    """The metadata of one unit (:data:`METADATA_KEYS`): its header's values, its family's row (clan, subclan, name,
    kind; ``family_in_table`` false and those ``null`` when the family table has no row, as for an unsequenced
    peptidase's code), the catalytic type, whether it is an inhibitor unit and whether it is a non-peptidase homologue
    (T477)."""
    row = families.get(header.family)
    return {
        "mernum": header.mernum,
        "merops_id": header.merops_id,
        "name": header.name,
        "organism": header.organism,
        "family": header.family,
        "subfamily": header.subfamily if header.subfamily and header.subfamily != header.family else None,
        "family_name": (row or {}).get("name"),
        "family_kind": (row or {}).get("type"),
        "family_in_table": row is not None,
        "clan": (row or {}).get("clan"),
        "subclan": (row or {}).get("subclan"),
        "catalytic_type": catalytic_type(header.family),
        "inhibitor": header.unit_kind == "inhibitor",
        "non_peptidase_homologue": is_non_peptidase_homologue(header.merops_id),
        "unit_kind": header.unit_kind,
        "unit_text": header.unit_text,
        "unit_ranges": [list(r) for r in header.unit_ranges],
        "source_accession": header.source_accession or None,
        "length": length,
    }


def _read_fasta(lines: Iterable[str]) -> Iterator[tuple[str, str]]:
    header: str | None = None
    chunks: list[str] = []
    for line in lines:
        line = line.rstrip("\n").rstrip("\r")
        if line.startswith(">"):
            if header is not None:
                yield header, "".join(chunks)
            header, chunks = line, []
        elif header is not None and line.strip():
            chunks.append(line.strip())
    if header is not None:
        yield header, "".join(chunks)


@dataclass
class ParseStats:
    """What the library parser read and left out, for the manifest."""

    records: int = 0
    kept: int = 0
    left_out: dict[str, int] = field(default_factory=dict)
    unit_text_not_ranges: list[str] = field(default_factory=list)
    families_not_in_table: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "records": self.records,
            "kept": self.kept,
            "left_out": dict(sorted(self.left_out.items())),
            "unit_text_not_ranges": sorted(self.unit_text_not_ranges),
            "families_not_in_table": sorted(set(self.families_not_in_table)),
        }


@dataclass(frozen=True)
class Reference:
    """One unit of the library: its MERNUM, normalized sequence and metadata."""

    mernum: str
    sequence: str
    meta: Mapping[str, Any]


def parse_library(lines: Iterable[str], families: Mapping[str, Mapping[str, str | None]]) -> tuple[list[Reference], ParseStats]:
    """The units of the library, sorted by MERNUM. A unit with no usable sequence (spec §1.5) is left out and counted; a
    MERNUM named twice is a ``ValueError``."""
    stats = ParseStats()
    by_id: dict[str, Reference] = {}
    for header_line, raw in _read_fasta(lines):
        stats.records += 1
        header = parse_header(header_line)
        if header.mernum in by_id:
            raise ValueError(f"MEROPS library: {header.mernum} is named twice")
        try:
            sequence_key(raw)
        except NoUsableTranslation as exc:
            reason = f"no usable sequence ({exc})"
            stats.left_out[reason] = stats.left_out.get(reason, 0) + 1
            continue
        sequence = normalize_translation(raw)
        if not header.unit_ranges:
            stats.unit_text_not_ranges.append(f"{header.mernum}: {header.unit_text}")
        if header.family not in families:
            stats.families_not_in_table.append(header.family)
        by_id[header.mernum] = Reference(header.mernum, sequence, reference_metadata(header, families, len(sequence)))
    kept = [by_id[key] for key in sorted(by_id)]
    stats.kept = len(kept)
    return kept, stats


# --------------------------------------------------------------------------------------------------------------------
# The installed database and the search


def merops_root() -> Path:
    """The asset root (``FUNSUITE_MEROPS_DIR``, else ``third_party/merops``)."""
    return tool_asset_root("merops")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class InstalledMerops:
    """The installed database as a run records it."""

    release: str
    dmnd: Path
    refs: Path
    library_sha256: str
    fasta_sha256: str
    refs_sha256: str
    entries: int


class MeropsSearch:
    """DIAMOND blastp of a chunk's proteins against the installed MEROPS units."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or merops_root()
        self._manifest: dict[str, Any] | None = None

    @property
    def manifest(self) -> dict[str, Any]:
        if self._manifest is None:
            self._manifest = json.loads((self.root / MANIFEST_FILE).read_text(encoding="utf-8"))
        return self._manifest

    def version(self, limit: TimeLimit) -> str:
        return diamond_version(limit)

    def database(self) -> InstalledMerops:
        manifest = self.manifest
        return InstalledMerops(
            release=str(manifest["release"]),
            dmnd=self.root / DATABASE_FILES["dmnd"],
            refs=self.root / DATABASE_FILES["refs"],
            library_sha256=LIBRARY.sha256,
            fasta_sha256=str(manifest["fasta_sha256"]),
            refs_sha256=str(manifest["refs_sha256"]),
            entries=int(manifest["entries"]),
        )

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit) -> tuple[list[dict[str, Any]], list[str]]:
        """Run DIAMOND on ``query`` (FASTA named by query id); its table is kept in ``workdir`` as
        ``diamond_merops.tsv``. Returns the hits in DIAMOND's order and the command line with the chunk's own files named
        by placeholders (the record does not depend on where the chunk ran)."""
        out = workdir / "diamond_merops.tsv"
        binary = diamond_binary()
        with tempfile.TemporaryDirectory(dir=workdir) as tmp:
            command = blastp_command(binary, self.database().dmnd, query, out, Path(tmp), threads, search_options())
            result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"DIAMOND blastp on MEROPS failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")
        return parse_hits(out.read_text(encoding="utf-8") if out.is_file() else ""), display_command(threads)

    def references(self, ids: Iterable[str]) -> dict[str, dict[str, Any]]:
        return read_references(self.root / DATABASE_FILES["refs"], ids)


def display_command(threads: int) -> list[str]:
    """A search's command line as a record shows it: the installed database under ``<merops>``, the chunk's files under
    placeholders."""
    return blastp_command(
        "diamond",
        Path("<merops>") / DATABASE_FILES["dmnd"],
        Path("<query>.faa"),
        Path("<chunk>/diamond_merops.tsv"),
        Path("<tmpdir>"),
        threads,
        search_options(),
    )


# --------------------------------------------------------------------------------------------------------------------
# Setup


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def _makedb(faa: Path, prefix: Path, threads: int) -> None:
    limit = TimeLimit.fixed("diamond makedb", 3600, f"fixed (funsuite setup --tools {TOOL})")
    command = [diamond_binary(), "makedb", "--in", str(faa), "--db", str(prefix), "--threads", str(threads), "--quiet"]
    result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"diamond makedb {faa.name} failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")


def build_database(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
    threads: int | None = None,
) -> dict[str, Any]:
    """Download the two pinned files, parse them, build the DIAMOND database, write the manifest; the files land in
    ``root`` only once all of them are built (a failure leaves ``root`` as it was). Returns the manifest."""
    threads = threads or available_cpus()
    version = diamond_version(TimeLimit.fixed("diamond version", 60, "fixed (probe)"))
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        downloads = staging / "downloads"
        downloads.mkdir()
        _say(f"{TOOL}: MEROPS {RELEASE}: downloading {LIBRARY.name} and {FAMILY_TABLE.name}", reporter)
        library = fetch_pinned(LIBRARY, downloads, fetch)
        family_table = fetch_pinned(FAMILY_TABLE, downloads, fetch)
        with family_table.open(encoding=LIBRARY_ENCODING) as handle:
            families = parse_family_table(handle)
        with library.open(encoding=LIBRARY_ENCODING) as handle:
            references, stats = parse_library(handle, families)
        faa = staging / DATABASE_FILES["faa"]
        refs = staging / DATABASE_FILES["refs"]
        with faa.open("w", encoding="utf-8") as handle:
            for reference in references:
                handle.write(f">{reference.mernum}\n{reference.sequence}\n")
        with refs.open("w", encoding="utf-8") as handle:
            for reference in references:
                data = json.dumps(dict(reference.meta), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                handle.write(f"{reference.mernum}\t{data}\n")
        _makedb(faa, staging / Path(DATABASE_FILES["dmnd"]).stem, threads)
        kinds: dict[str, int] = {}
        for reference in references:
            kind = reference.meta["catalytic_type"] or ("inhibitor" if reference.meta["inhibitor"] else "none")
            kinds[kind] = kinds.get(kind, 0) + 1
        manifest = {
            "tool": TOOL,
            "builder_version": BUILDER_VERSION,
            "diamond_version": version,
            "search_options": list(search_options()),
            "database": DB_NAME,
            "release": RELEASE,
            "release_note": RELEASE_NOTE,
            "licence": LICENCE,
            "citation": CITATION,
            "files": [{"name": p.name, "url": p.url, "size": p.size, "sha256": p.sha256} for p in PINNED_FILES],
            "parse": stats.as_dict(),
            "family_table_families": len(families),
            "entries": len(references),
            "families": len({r.meta["family"] for r in references}),
            "inhibitor_units": sum(1 for r in references if r.meta["inhibitor"]),
            "non_peptidase_homologue_units": {
                "rule": NON_PEPTIDASE_HOMOLOGUE_RULE,
                "peptidase_families": sum(1 for r in references if r.meta["non_peptidase_homologue"] and not r.meta["inhibitor"]),
                "inhibitor_families": sum(1 for r in references if r.meta["non_peptidase_homologue"] and r.meta["inhibitor"]),
            },
            "units_by_catalytic_type": dict(sorted(kinds.items())),
            "fasta_sha256": _sha256(faa),
            "refs_sha256": _sha256(refs),
            "build_seconds": round(time.monotonic() - started, 1),
        }
        manifest["sizes"] = {name: (staging / name).stat().st_size for name in DATABASE_FILES.values()}
        (staging / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        shutil.rmtree(downloads)
        for path in sorted(staging.iterdir()):
            os.replace(path, root / path.name)
    return manifest


def bootstrap_merops(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools merops``: download the pinned library and family table, build the DIAMOND database,
    write the manifest. An installation that is already complete for these pins is kept."""
    root = merops_root()
    health = check_merops_health()
    if health.get("ready"):
        _say(f"{TOOL}: present in {root} ({health.get('entries')} MEROPS units)", reporter)
        return root
    diamond_binary()
    _say(
        f"{TOOL}: building the MEROPS {RELEASE} peptidase-unit database in {root} "
        f"(about {sum(p.size for p in PINNED_FILES) // 1_000_000 + 1} MB to download)",
        reporter,
    )
    manifest = build_database(root, reporter)
    _say(
        f"{TOOL}: {manifest['entries']} MEROPS units of {manifest['families']} families in {root} (DIAMOND {manifest['diamond_version']})",
        reporter,
    )
    return root


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes an installation not the one these pins build (empty: it is)."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        errors.append(f"{root} was built by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    pinned = [{"name": p.name, "url": p.url, "size": p.size, "sha256": p.sha256} for p in PINNED_FILES]
    if manifest.get("release") != RELEASE or manifest.get("files") != pinned:
        errors.append(f"the MEROPS database in {root} is not release {RELEASE} as pinned")
    sizes = manifest.get("sizes") or {}
    for name in DATABASE_FILES.values():
        path = root / name
        if not path.is_file():
            errors.append(f"{path} is missing")
        elif sizes.get(name) != path.stat().st_size:
            errors.append(f"{path} is not the file its manifest records")
    return errors


def check_merops_health() -> dict[str, Any]:
    """The pre-flight of the MEROPS search: DIAMOND, and an installation built by this builder from these pins (its
    manifest: the builder version, the release, every pinned file) whose files are all there at the sizes recorded, with the
    DIAMOND that is installed (T487: the manifest's ``diamond_version`` is the runtime's ``diamond version``). Nothing is
    downloaded or built; the one process is that version probe."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = diamond_problem()
    status["binaries"]["diamond"] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
    root = merops_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The MEROPS database is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    errors = manifest_problems(manifest, root)
    if errors:
        status["ready"] = False
        status["errors"].append("; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    # T487 (comparison row A17): the DIAMOND that searches is the DIAMOND that built these databases
    if problem is None:
        try:
            runtime = diamond_version(TimeLimit.probe("'diamond version' of the MEROPS pre-flight"))
        except (RuntimeError, OSError) as exc:
            status["ready"] = False
            status["errors"].append(str(exc))
        else:
            status["diamond_version"] = runtime
            mismatch = diamond_build_problem(TOOL, root, manifest.get("diamond_version"), runtime, SETUP_HINT)
            if mismatch:
                status["ready"] = False
                status["errors"].append(mismatch + asset_root_hint(TOOL))
    status["entries"] = manifest.get("entries")
    status["release"] = manifest.get("release")
    status["diamond_version_at_build"] = manifest.get("diamond_version")
    return status


__all__ = [
    "CATALYTIC_TYPES",
    "DATABASE_FILES",
    "DB_NAME",
    "FAMILY_TABLE",
    "LIBRARY",
    "MEROPS_DIR",
    "NON_PEPTIDASE_HOMOLOGUE_ID",
    "NON_PEPTIDASE_HOMOLOGUE_RULE",
    "MeropsHeader",
    "MeropsSearch",
    "PinMismatch",
    "RELEASE",
    "TOOL",
    "bootstrap_merops",
    "build_database",
    "check_merops_health",
    "is_non_peptidase_homologue",
    "merops_root",
    "parse_family_table",
    "parse_header",
    "parse_library",
    "search_options",
]
