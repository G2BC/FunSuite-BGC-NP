"""BGC Annotate: transcription factors from the PI's domain list (T276; spec ``docs/bgc_annotate.md`` §3, §4.1,
§5, §6.2 P12, §8, §9 and §15, "The transcription-factor annotator").

The annotator ``transcription_factors`` reads two things and runs one tool:

* **The InterProScan run of the BGC proteins** that ``interproscan_ingest`` makes earlier in the same BGC Annotate run
  (decision 41, T316; read, never run again: ``AnnotatorContext.runs``), streamed one result at a time and tied to the
  proteins of the consolidated BGCs by sequence key, as ``localization`` reads it. Its
  member matches are compared with the PI's list (``resources/tf/tf_domains.tsv``: 79 InterPro entries of Shelest 2017's
  Table 1, IPR012340 the PI's own addition (source ``PI``, card T331), 109 Pfam families of MycoCosm, with the roles
  ``dbd``, ``coregulator`` and ``conditional`` the PI proposed and board
  decision 39 confirmed, and, since card T779 (the user, 2026-11-11), 19 more with source ``PI`` and role ``dbd``: four CDD
  and PANTHER signatures InterPro integrates in no entry (cd14688 and cd14686, the bZIP domains, and cd12148 and PTHR47785,
  the fungal middle homology region and the Zn(II)2Cys6 transcription-factor family), twelve whole-protein
  transcription-factor families the user took from ``mine_tf_candidates.py``'s proposals (four InterPro entries with their
  PANTHER families and four PANTHER families), all flagged ``tf_specific_non_dbd``, and the DNA-binding homologous
  superfamilies IPR036864 and IPR046347 and the AflR region IPR013700; since card T817, the user, 2026-11-20, 19 more the review of
  what the list lacked suggested: the HMG box, velvet and SPT23/MGA2 domains, nine fungal TF families or regulatory regions and seven
  DNA-binding homologous superfamilies): a Pfam
  entry matches its own signature, a CDD or PANTHER signature its own accession (a PANTHER match's ``signature.accession``
  is the family, ``PTHR47785``, whichever subfamily model scored), an InterPro entry any member signature integrated in
  it and, since card T816 (the user, 2026-11-20), in the entries below it in InterPro's own hierarchy that are
  transcription-factor domains (the list's ``subfamilies``: InterProScan names a match by the entry that integrates the
  signature, never by that entry's parent). The list names no obsolete accession: the valid entry that stands for an
  accession of the workbook InterPro no longer holds (``replaces``) also matches through the other entries and signatures
  the obsolete entry's former signatures are in now. All of it is the list's ``match_accessions``
  (``docs/tf_list_validation.md``). FunSuite's rules (``tool`` ``funsuite``) then write:

  - ``tf_dbd_family``: one row per family of the list a protein matches (a Pfam family integrated in a listed InterPro
    entry is that entry's family: one row naming both list entries), level hint E3 for a ``dbd`` family, E4 for a
    ``coregulator`` or ``conditional`` one (spec §5);
  - ``tf_candidate``: one row per protein with a family, ``tf`` (a ``dbd`` family that counts: a ``te_confusable`` one
    does not when the protein also matches a transposable-element family of ``te_domains.tsv``), else ``tf_coregulator``,
    else ``conditional_only`` (spec P12: only ``tf`` and a known-ortholog match give the role ``regulation``);
  - ``tf_subtype``: for a Zn(2)Cys(6) protein (PF00172 / IPR001138), the cysteine spacing, the fungal-specific domain
    (PF04082 / PF11951 / the CDD model cd12148), the position of the DNA-binding domain and the coiled coils COILS found.

  Since T484 (annotation pack of 2026-10-28, comparison rows B23, B24 and B27) the ``tf_candidate`` row also says on what its
  call rests: ``tf_basis`` (``dbd``, ``homologous_superfamily``, ``tf_specific_non_dbd``, ``coregulator`` or ``conditional``),
  ``dbd_detected`` (a DNA-binding family of the list counts and is not one of the fungal-specific TF domains the list flags
  ``tf_specific_non_dbd``, which are TF-specific and not DNA-binding) and ``zn2cys6_only_dbd``. They are evidence for
  reconciliation's review flags (policy P12) and change no call: a protein is ``tf`` as it was, and a switch,
  ``TOOL_DEFAULTS["bgc_annotate"]["tf_superfamily_only_counts_as_dbd"]`` (True, today's behaviour; decided by the user, board decision
  61, T523), is the only thing that can: with False a family whose list entries are all homologous superfamilies counts only
  beside another DNA-binding family.

* **DIAMOND** against the known regulators ``funsuite setup --tools tf_known_regulators`` installed
  (:mod:`funsuite_bgc_np.tf_known_regulators`): ``tf_known_ortholog`` rows, the best match of each known regulator at
  identity >= 0.40 and query and target coverage >= 0.60 (``TOOL_DEFAULTS["bgc_annotate"]``), level hint E3, never E2
  (spec §5, P12).

The annotator also counts the genes of the consolidated BGCs that carry each entry of the list, and writes the counts in
the layout of the PI's workbook (rows the list's entries, a column per genome) as a derived table
(``bgc_annotate/tables/transcription_factors.family_counts.bgc_genes.tsv``). Decision 43 (card T331): the BGC-gene counts
are enough and no genome-wide domain source is added; decision 48 (card T401): the table of the genes of the whole
InterProScan run (``...family_counts.interproscan_run.tsv``) is gone, because since decision 41 the run covers the BGC
proteins only and it counted the same genes (byte for byte the same file).
"""

from __future__ import annotations

import csv
import hashlib
import re
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from ..annotation_contract import NoUsableTranslation, sequence_key, vocabulary
from ..consolidation.models import AnnotationDatabase, heuristic_method, upstream_method
from ..defaults import TOOL_DEFAULTS
from ..interproscan import (
    RUN_JSON,
    RunJsonError,
    RunJsonStream,
)
from .. import tf_known_regulators as known
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    proteins_fasta,
    register_annotator,
)
from .interproscan_ingest import (
    INTERPROSCAN_RUN,
    InterProScanRunUnusable,
    missing_proteins_error,
    readable_run,
    _clean,
    _float,
    _int,
    _jsonable,
    _record_path,
    _tree_path,
)

#: The annotator's id (spec §8) and the tool its rules name.
ANNOTATOR = "transcription_factors"
TOOL = "funsuite"
DIAMOND_TOOL = "DIAMOND"
#: The version of this module's rules: it is in the cache key, so a change annotates every protein again.
TF_VERSION = "4"  # 2 (T484): tf_candidate says its basis (tf_basis, dbd_detected, zn2cys6_only_dbd) and the superfamily switch; 3 (T779): cd12148 is a fungal-specific domain of the Zn(2)Cys(6) subtype, IPR036864 a Zn(2)Cys(6) family; 4 (T816): a family is named by the valid accession, a list entry that stands for an obsolete one says so (replaces)

# --------------------------------------------------------------------------------------------------------------------
# The PI's list and the other resources (package data, ``resources/tf/``)

TF_DOMAINS_FILE = "tf_domains.tsv"
TE_DOMAINS_FILE = "te_domains.tsv"
WORKBOOK_FILE = "TFs_user_list_20260928.xlsx"
#: The columns of ``tf_domains.tsv``: the PI's (accession, db, source, name_user, tf_role_proposed, flags, rationale),
#: the confirmed role and its status, and the validation against the InterPro and Pfam releases of the run. ``replaces`` is
#: the accession of the PI's workbook a row stands for when InterPro no longer holds that accession (card T816: the row's
#: ``accession`` is then the valid entry), and ``subfamilies`` the entries below an InterPro entry of the list in InterPro's
#: hierarchy that the row also matches through (a part of ``match_accessions``; the ones that are no transcription factor are left out).
TF_DOMAIN_COLUMNS: tuple[str, ...] = (
    "accession",
    "replaces",
    "db",
    "source",
    "name_user",
    "tf_role_proposed",
    "tf_role",
    "flags",
    "rationale",
    "curation_status",
    "interpro_release",
    "pfam_release",
    "status",
    "current_name",
    "entry_type",
    "integrated_in",
    "pfam_clan",
    "match_accessions",
    "subfamilies",
    "issues",
)
#: The one ``status`` a row of the list has since card T816: an accession the release no longer holds is resolved by the build
#: script, never listed (:func:`load_tf_list` refuses any other status).
CURRENT_STATUS = "current"
TE_DOMAIN_COLUMNS: tuple[str, ...] = (
    "accession",
    "pfam_id",
    "description",
    "pfam_type",
    "pfam_clan",
    "pfam_release",
    "curation_status",
)
#: The roles of the list, strongest first: a family takes the strongest role among the entries that matched it.
DBD = "dbd"
COREGULATOR = "coregulator"
CONDITIONAL = "conditional"
ROLES: tuple[str, ...] = (DBD, COREGULATOR, CONDITIONAL)
#: The two sheets of the PI's workbook, by the list's ``source``: the order of the counts tables. ``PI`` is an entry of
#: the Shelest sheet that is the PI's own addition and not in Shelest 2017's Table 1 (IPR012340, card T331, decision 42).
SHEETS: dict[str, str] = {"Shelest2017": "(Shelest, 2017)", "PI": "(Shelest, 2017)", "MycoCosm": "MycoCosm"}
#: The one entry with the source ``PI`` that is a row of the workbook (its Shelest sheet; card T331). Every other entry of source ``PI``
#: was added after the workbook (card T779: signatures of CDD and PANTHER, InterPro entries the user took from the mined proposals) and
#: is on neither of its sheets, so the counts table lists it on a sheet of its own, after the workbook's rows.
PI_WORKBOOK_ENTRIES = frozenset({"IPR012340"})
ADDITIONS_SHEET = "PI additions"


def sheet_of(entry: TfListEntry) -> str:
    """The sheet of the PI's workbook an entry is on (its ``source``), or :data:`ADDITIONS_SHEET` for an entry added after it."""
    if entry.source == "PI" and entry.accession not in PI_WORKBOOK_ENTRIES:
        return ADDITIONS_SHEET
    return SHEETS.get(entry.source, entry.source)
#: The list's flags the rules read.
TE_CONFUSABLE = "te_confusable"
BACTERIAL_TYPE = "bacterial_type"
#: The list's flag of the entries that are TF-specific and not DNA-binding: the two fungal-specific TF domains (PF04082, PF11951; T484, row B23)
#: and, since T779, the CDD middle homology region cd12148 and the PANTHER family PTHR47785.
TF_SPECIFIC_NON_DBD = "tf_specific_non_dbd"
#: InterPro's type of an entry that is a homologous superfamily (the list's ``entry_type``, T484, row B24).
HOMOLOGOUS_SUPERFAMILY = "Homologous_superfamily"
SUPERFAMILY_SWITCH = "tf_superfamily_only_counts_as_dbd"
BACTERIAL_REVIEW = (
    "a bacterial-type DNA-binding domain in a gene of a fungal BGC: check for horizontal gene transfer or contamination "
    "(spec §9)"
)

# --------------------------------------------------------------------------------------------------------------------
# Feature types, candidates and methods (spec §4.1, P12)

TF_DBD_FAMILY = "tf_dbd_family"
TF_CANDIDATE = "tf_candidate"
TF_SUBTYPE = "tf_subtype"
TF_KNOWN_ORTHOLOG = "tf_known_ortholog"
CANDIDATE_TF = "tf"
CANDIDATE_COREGULATOR = "tf_coregulator"
CANDIDATE_CONDITIONAL = "conditional_only"
FAMILY_METHOD = heuristic_method("tf-domain-list")
CANDIDATE_METHOD = heuristic_method("tf-candidate")
SUBTYPE_METHOD = heuristic_method("zn2cys6-subtype")
CANDIDATE_RULE = (
    "tf: at least one dbd family of the maintainers' list (a te_confusable one does not count when the protein also matches a "
    "transposable-element family of te_domains.tsv; it then counts as conditional); tf_coregulator: else at least one "
    "coregulator family; conditional_only: else only conditional families"
)
#: The values of ``tf_basis`` on a ``tf_candidate`` row (T484): what the call rests on. ``dbd``: a DNA-binding family of the list
#: that is not a fungal-specific TF domain; ``homologous_superfamily``: such families, all of them InterPro homologous
#: superfamilies; ``tf_specific_non_dbd``: only the entries the list flags as TF-specific and not DNA-binding (the fungal-specific
#: TF domains PF04082 and PF11951 and, since T779, cd12148 and PTHR47785); ``coregulator`` and ``conditional``: the other two classes.
TF_BASIS_DBD = "dbd"
TF_BASIS_SUPERFAMILY = "homologous_superfamily"
TF_BASIS_NON_DBD = TF_SPECIFIC_NON_DBD
TF_BASIS_COREGULATOR = "coregulator"
TF_BASIS_CONDITIONAL = "conditional"
#: Why a superfamily-only DNA-binding family is held back when the switch is off (a ``tf_dbd_family`` row's ``held_back``).
SUPERFAMILY_HELD_BACK = (
    "every list entry of this DNA-binding family is an InterPro homologous superfamily and the protein matches no other "
    "DNA-binding family of the list; tf_superfamily_only_counts_as_dbd is off, so the family does not count toward a TF call"
)
#: Level hints (spec §5): a TF call from a dbd domain is E3; the coregulator and conditional classes, a discounted DBD,
#: the subtype heuristic E4; a known-ortholog match E3, never E2 (P12).
DBD_LEVEL = "E3"
HEURISTIC_LEVEL = "E4"
ORTHOLOG_LEVEL = "E3"

# --------------------------------------------------------------------------------------------------------------------
# Zn(2)Cys(6) subtypes

#: The list entries of the Zn(2)Cys(6) binuclear-cluster DNA-binding domain.
ZN2CYS6_ENTRIES = ("IPR001138", "PF00172")
#: The same domain for a family's ``zn2cys6`` property (``zn2cys6_only_dbd``): its homologous superfamily IPR036864, added by T779
#: (a protein that has both is still a Zn(2)Cys(6)-only call). The subtype row and its extent read :data:`ZN2CYS6_ENTRIES` alone.
ZN2CYS6_FAMILY_ENTRIES = (*ZN2CYS6_ENTRIES, "IPR036864")
#: The fungal-specific transcription-factor domains (the "middle homology region") and the InterPro entries that integrate
#: them in InterPro 110.0 (``entries.json``: PF04082 -> IPR007219, PF11951 -> IPR021858); a match of either counts.
FUNGAL_SPECIFIC_DOMAINS = {"PF04082": "IPR007219", "PF11951": "IPR021858"}
#: What the Zn(2)Cys(6) subtype reads as a fungal-specific domain: those two Pfam families and their InterPro entries and, since T779
#: (the user, 2026-11-11), the CDD model of the same middle homology region, cd12148 (InterPro integrates it in no entry).
FUNGAL_SPECIFIC_SIGNATURES = frozenset({*FUNGAL_SPECIFIC_DOMAINS, "cd12148"})
FUNGAL_SPECIFIC_ENTRIES = frozenset(FUNGAL_SPECIFIC_DOMAINS.values())
#: The spacing of the six cysteines, C-X2-C-X6-C-X5-12-C-X2-C-X6-8-C (the annotation pack's card B02), searched within
#: the residues the Zn(2)Cys(6) signatures cover.
ZN2CYS6_SPACING = re.compile(r"(?=(C..C.{6}C.{5,12}C..C.{6,8}C))")
ZN2CYS6_SPACING_TEXT = "C-X2-C-X6-C-X5-12-C-X2-C-X6-8-C"
POSITION_RULE = "N-terminal when the middle of the DNA-binding domain lies in the first half of the protein, else C-terminal"
COILS_LIBRARY = "COILS"


def _resource(name: str) -> Path:
    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "tf" / name))


@cache
def _file_sha256(name: str) -> str:
    return hashlib.sha256(_resource(name).read_bytes()).hexdigest()


def _read_tsv(name: str, columns: Sequence[str]) -> list[dict[str, str]]:
    with _resource(name).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != tuple(columns):
            raise ValueError(f"{name} does not have the columns {', '.join(columns)}")
        return list(reader)


@dataclass(frozen=True)
class TfListEntry:
    """One accession of the PI's list, as ``tf_domains.tsv`` holds it."""

    accession: str
    db: str
    source: str
    name_user: str
    tf_role: str
    flags: tuple[str, ...]
    status: str
    current_name: str
    integrated_in: str
    match_accessions: tuple[str, ...]
    interpro_release: str
    #: InterPro's type of the entry (``Homologous_superfamily``, ``Domain``, ``Family`` ...; T484).
    entry_type: str = ""
    #: The accession of the PI's workbook this entry stands for, when InterPro no longer holds that one (card T816); else empty.
    replaces: str = ""
    #: The entries below the entry in InterPro's hierarchy that it also matches through (a part of ``match_accessions``; T816: every
    #: InterPro entry of the list has them, less the subfamilies the build script leaves out as no transcription factor).
    subfamilies: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return self.current_name or self.name_user

    @property
    def workbook_accession(self) -> str:
        """The accession the PI's workbook lists this entry under: the obsolete one it replaces, else its own."""
        return self.replaces or self.accession


@cache
def load_tf_list() -> tuple[TfListEntry, ...]:
    """The PI's list, in the workbook's order (the Shelest 2017 sheet, then MycoCosm's)."""
    entries = []
    for row in _read_tsv(TF_DOMAINS_FILE, TF_DOMAIN_COLUMNS):
        if row["tf_role"] not in ROLES:
            raise ValueError(f"{TF_DOMAINS_FILE}: {row['accession']} has the role {row['tf_role']!r}, not one of {ROLES}")
        if row["curation_status"] != "confirmed":
            raise ValueError(f"{TF_DOMAINS_FILE}: {row['accession']} is not confirmed (curation_status {row['curation_status']!r})")
        if row["status"] != CURRENT_STATUS:
            raise ValueError(
                f"{TF_DOMAINS_FILE}: {row['accession']} has the status {row['status']!r}: the list names valid accessions only "
                "(resources/tf/build_tf_resources.py resolves an obsolete one)"
            )
        entries.append(
            TfListEntry(
                accession=row["accession"],
                db=row["db"],
                source=row["source"],
                name_user=row["name_user"],
                tf_role=row["tf_role"],
                flags=tuple(flag for flag in row["flags"].split(";") if flag),
                status=row["status"],
                current_name=row["current_name"],
                integrated_in=row["integrated_in"],
                match_accessions=tuple(accession for accession in row["match_accessions"].split(";") if accession),
                interpro_release=row["interpro_release"],
                entry_type=row["entry_type"],
                replaces=row["replaces"],
                subfamilies=tuple(accession for accession in row["subfamilies"].split(";") if accession),
            )
        )
    return tuple(entries)


@cache
def load_te_domains() -> frozenset[str]:
    """The Pfam accessions of the transposable-element families (``te_domains.tsv``)."""
    return frozenset(row["accession"] for row in _read_tsv(TE_DOMAINS_FILE, TE_DOMAIN_COLUMNS))


def tf_families(rows: Sequence[Any]) -> list[list[Any]]:
    """The list's entries grouped into families: entries whose accessions, ``match_accessions`` or ``integrated_in``
    share an accession are one family (a Pfam family integrated in a listed InterPro entry, or in an entry or subfamily
    that the valid replacement of an obsolete accession matches through). ``rows`` are :class:`TfListEntry` or the
    build script's mappings; each family lists its InterPro entries first, then in the list's order, and the families
    come in the order of their first entry."""

    def get(row: Any, key: str) -> str:
        value = row[key] if isinstance(row, Mapping) else getattr(row, key)
        return ";".join(value) if isinstance(value, tuple) else str(value or "")

    keys = [
        {get(row, "accession"), *filter(None, get(row, "match_accessions").split(";")), *filter(None, [get(row, "integrated_in")])}
        for row in rows
    ]
    parent = list(range(len(rows)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    owner: dict[str, int] = {}
    for index, accessions in enumerate(keys):
        for accession in accessions:
            if accession in owner:
                parent[find(index)] = find(owner[accession])
            else:
                owner[accession] = index
    groups: dict[int, list[int]] = {}
    for index in range(len(rows)):
        groups.setdefault(find(index), []).append(index)
    families = sorted(groups.values(), key=min)
    return [
        [rows[i] for i in sorted(members, key=lambda i: (get(rows[i], "db") != "InterPro", i))] for members in families
    ]


@dataclass(frozen=True)
class WorkbookEntry:
    """One row of the PI's workbook: its sheet, accession and name."""

    sheet: str
    accession: str
    name: str


def read_workbook(path: Path) -> list[WorkbookEntry]:
    """The accessions and names of the PI's workbook (its two sheets, in order), read with the standard library: the
    first two columns of every row from the third (the first two rows are its titles), up to the first empty one."""
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with zipfile.ZipFile(path) as archive:
        shared = [
            "".join(text.text or "" for text in item.iter(f"{main}t"))
            for item in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall(f"{main}si")
        ]
        targets = {
            node.get("Id"): node.get("Target")
            for node in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        }
        entries: list[WorkbookEntry] = []
        for sheet in ET.fromstring(archive.read("xl/workbook.xml")).iter(f"{main}sheet"):
            target = str(targets[sheet.get(f"{rel}id")]).lstrip("/")
            target = target if target.startswith("xl/") else f"xl/{target}"
            for number, row in enumerate(ET.fromstring(archive.read(target)).iter(f"{main}row")):
                if number < 2:
                    continue
                values = {}
                for cell in row.findall(f"{main}c"):
                    column = re.sub(r"\d", "", cell.get("r") or "")
                    value = cell.find(f"{main}v")
                    text = value.text if value is not None else None
                    if cell.get("t") == "s" and text is not None:
                        text = shared[int(text)]
                    values[column] = text
                if not values.get("A"):
                    break
                entries.append(WorkbookEntry(str(sheet.get("name")), str(values["A"]).strip(), str(values.get("B") or "").strip()))
    return entries


# --------------------------------------------------------------------------------------------------------------------
# Reading the run


@dataclass(frozen=True)
class _Location:
    library: str
    signature: str
    entry: str | None
    start: int
    end: int
    evalue: float | None

    def as_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"signature": f"{self.library}:{self.signature}", "start": self.start, "end": self.end}
        if self.entry:
            data["interpro"] = self.entry
        if self.evalue is not None:
            data["evalue"] = self.evalue
        return data


@dataclass
class _ProteinHits:
    """What one result of the run gives the rules: the list entries it matched (by index) with their locations, its
    transposable-element families, fungal-specific domains and coiled coils."""

    length: int
    entries: dict[int, list[_Location]] = field(default_factory=dict)
    te: list[_Location] = field(default_factory=list)
    fungal_specific: list[_Location] = field(default_factory=list)
    coils: list[_Location] = field(default_factory=list)


@dataclass
class _RunReading:
    hits_by_key: dict[str, _ProteinHits]
    keys_found: set[str]
    run_genes: int
    version: str
    interpro_version: str
    json_sha256: str
    json_bytes: int
    results: int


def read_run(run_dir: Path, record: Mapping[str, Any], scope: Mapping[str, ProteinInput], tf_list: Sequence[TfListEntry]) -> _RunReading:
    """Stream the run's JSON once: its sha256, the list's matches on the scope's proteins and the genes of the run (every
    identifier InterProScan names for a result is a gene)."""
    json_file = run_dir / RUN_JSON
    index: dict[str, list[int]] = {}
    for position, entry in enumerate(tf_list):
        for accession in entry.match_accessions:
            index.setdefault(accession, []).append(position)
    te_domains = load_te_domains()
    stream = RunJsonStream(json_file)
    hits_by_key: dict[str, _ProteinHits] = {}
    found: set[str] = set()
    genes = 0
    try:
        for result in stream:
            sequence = str(result.get("sequence") or "")
            try:
                key = sequence_key(sequence)
            except NoUsableTranslation:
                continue
            identifiers = len({str(x.get("id")) for x in result.get("xref") or [] if x.get("id")}) or 1
            genes += identifiers
            hits = _ProteinHits(length=len(sequence.rstrip("*")))
            for match in result.get("matches") or []:
                signature = match.get("signature") or {}
                library = str((signature.get("signatureLibraryRelease") or {}).get("library") or match.get("source") or "")
                accession = _clean(signature.get("accession"))
                entry = _clean((signature.get("entry") or {}).get("accession")) or None
                locations = [
                    _Location(library, accession, entry, start, end, _float(location.get("evalue")))
                    for location in match.get("locations") or []
                    if (start := _int(location.get("start"))) is not None
                    and (end := _int(location.get("end"))) is not None
                    and 1 <= start <= end
                ]
                for position in {*index.get(accession, ()), *index.get(entry or "", ())}:
                    hits.entries.setdefault(position, []).extend(locations)
                if library.casefold() == "pfam" and accession in te_domains:
                    hits.te.extend(locations)
                if accession in FUNGAL_SPECIFIC_SIGNATURES or entry in FUNGAL_SPECIFIC_ENTRIES:
                    hits.fungal_specific.extend(locations)
                if library.upper() == COILS_LIBRARY:
                    hits.coils.extend(locations)
            if key in scope:
                found.add(key)
                hits_by_key[key] = hits
    except (OSError, RunJsonError) as exc:
        raise InterProScanRunUnusable(f"The run's JSON {json_file} cannot be read: {exc}") from exc
    recorded = record.get("tool_version") or {}
    version = stream.header.get("interproscan-version") or str(recorded.get("interproscan") or "")
    interpro = stream.header.get("interpro-version") or str(recorded.get("interpro") or "")
    if (recorded.get("interproscan") and version != recorded.get("interproscan")) or (
        recorded.get("interpro") and interpro != recorded.get("interpro")
    ):
        raise InterProScanRunUnusable(
            f"{json_file} was written by InterProScan {version or '?'} on InterPro {interpro or '?'}, but the run's record "
            f"says {recorded.get('interproscan')} on {recorded.get('interpro')}: the JSON is not this run's."
        )
    return _RunReading(
        hits_by_key=hits_by_key,
        keys_found=found,
        run_genes=genes,
        version=version,
        interpro_version=interpro,
        json_sha256=stream.sha256 or "",
        json_bytes=stream.bytes,
        results=stream.results,
    )


# --------------------------------------------------------------------------------------------------------------------
# The rules


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def _strongest(roles: Iterable[str]) -> str:
    return min(roles, key=ROLES.index)


def _unique(locations: Iterable[_Location]) -> list[_Location]:
    return sorted(set(locations), key=lambda loc: (loc.start, loc.end, loc.library, loc.signature))


def _rule_row(feature_type: str, method: str, **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "tool": TOOL,
        "tool_version": FUNSUITE_VERSION,
        "method": method,
        "db_name": "tf_domains",
        "db_version": _file_sha256(TF_DOMAINS_FILE)[:16],
        "feature_type": feature_type,
        "feature_id": "",
        "feature_label": None,
        "q_start": None,
        "q_end": None,
        "score": None,
        "score_kind": None,
        "evalue": None,
        "identity": None,
        "q_coverage": None,
        "t_coverage": None,
        "evidence_class": _evidence_class(feature_type),
        "level_hint": HEURISTIC_LEVEL,
        "qualifiers": {},
    }
    row.update(fields)
    row["qualifiers"] = _jsonable(row["qualifiers"])
    return row


@dataclass(frozen=True)
class _Family:
    key: str
    label: str
    entries: tuple[TfListEntry, ...]
    role: str
    locations: tuple[_Location, ...]
    discounted: bool
    #: T484: every DNA-binding list entry of the family is an InterPro homologous superfamily (row B24).
    superfamily_only: bool = False
    #: T484: the switch is off and this superfamily-only DNA-binding family has no other DNA-binding family beside it: held back.
    held: bool = False
    #: T484: every DNA-binding list entry of the family is flagged ``tf_specific_non_dbd`` (PF04082, PF11951; row B23).
    non_dbd: bool = False
    #: T484: a DNA-binding list entry of the family is the Zn(2)Cys(6) domain (IPR001138, PF00172; row B27).
    zn2cys6: bool = False

    @property
    def counts(self) -> bool:
        """Whether the family is a DNA-binding family that counts toward a ``tf`` call."""
        return self.role == DBD and not self.discounted and not self.held


def superfamily_counts_as_dbd() -> bool:
    """``TOOL_DEFAULTS["bgc_annotate"]["tf_superfamily_only_counts_as_dbd"]`` (T484, row B24; True is today's behaviour, decided by the user in decision 61)."""
    return bool(TOOL_DEFAULTS["bgc_annotate"][SUPERFAMILY_SWITCH])


def protein_families(
    hits: _ProteinHits,
    tf_list: Sequence[TfListEntry],
    families: Sequence[Sequence[TfListEntry]],
    superfamily_counts: bool | None = None,
) -> list[_Family]:
    """The families of the list one protein matches, in the list's order. ``superfamily_counts`` is the switch of row B24
    (``None``: the code's default): with False a family whose DNA-binding entries are all homologous superfamilies counts only
    beside another DNA-binding family that counts."""
    counts_alone = superfamily_counts_as_dbd() if superfamily_counts is None else superfamily_counts
    position_of = {entry.accession: i for i, entry in enumerate(tf_list)}
    out = []
    for members in families:
        matched = [entry for entry in members if position_of[entry.accession] in hits.entries]
        if not matched:
            continue
        role = _strongest(entry.tf_role for entry in matched)
        locations = tuple(_unique(loc for entry in matched for loc in hits.entries[position_of[entry.accession]]))
        dbds = [entry for entry in matched if entry.tf_role == DBD]
        discounted = bool(dbds) and bool(hits.te) and all(TE_CONFUSABLE in entry.flags for entry in dbds)
        out.append(
            _Family(
                members[0].accession,
                members[0].name,
                tuple(matched),
                role,
                locations,
                discounted,
                superfamily_only=bool(dbds) and all(entry.entry_type == HOMOLOGOUS_SUPERFAMILY for entry in dbds),
                non_dbd=bool(dbds) and all(TF_SPECIFIC_NON_DBD in entry.flags for entry in dbds),
                zn2cys6=any(entry.accession in ZN2CYS6_FAMILY_ENTRIES for entry in dbds),
            )
        )
    if not counts_alone:
        counting = [family for family in out if family.counts]
        if len(counting) == 1 and counting[0].superfamily_only:
            out = [replace(family, held=True) if family is counting[0] else family for family in out]
    return out


def family_rows(families: Sequence[_Family], te: Sequence[_Location]) -> list[dict[str, Any]]:
    rows = []
    for family in families:
        flags = sorted({flag for entry in family.entries for flag in entry.flags})
        qualifiers: dict[str, Any] = {
            "tf_role": family.role,
            "list_entries": [
                {
                    "accession": entry.accession,
                    "list": entry.source,
                    "name": entry.name_user,
                    "tf_role": entry.tf_role,
                    "flags": list(entry.flags),
                    # T816: the entry stands for an accession of the PI's workbook that InterPro no longer holds
                    **({"replaces": entry.replaces} if entry.replaces else {}),
                }
                for entry in family.entries
            ],
            "member_signatures": sorted({f"{loc.library}:{loc.signature}" for loc in family.locations}),
            "locations": [loc.as_json() for loc in family.locations],
            "flags": flags,
        }
        if family.discounted:
            qualifiers["discounted"] = (
                "a te_confusable DNA-binding domain with a transposable-element family on the same protein: it does not "
                "count toward a TF call"
            )
            qualifiers["te_domains"] = sorted({f"{loc.library}:{loc.signature}" for loc in te})
        if BACTERIAL_TYPE in flags:
            qualifiers["review"] = BACTERIAL_REVIEW
        if family.superfamily_only:
            qualifiers["homologous_superfamily_only"] = True
        if family.held:
            qualifiers["held_back"] = SUPERFAMILY_HELD_BACK
        rows.append(
            _rule_row(
                TF_DBD_FAMILY,
                FAMILY_METHOD,
                feature_id=family.key,
                feature_label=family.label,
                q_start=min(loc.start for loc in family.locations),
                q_end=max(loc.end for loc in family.locations),
                level_hint=DBD_LEVEL if family.counts else HEURISTIC_LEVEL,
                qualifiers=qualifiers,
            )
        )
    return rows


def candidate_row(families: Sequence[_Family], te: Sequence[_Location]) -> dict[str, Any] | None:
    """The ``tf_candidate`` row of a protein with at least one family (spec P12)."""
    if not families:
        return None
    counting = [f for f in families if f.counts]
    dbd = [f.key for f in counting]
    coregulator = [f.key for f in families if f.role == COREGULATOR]
    conditional = [f.key for f in families if f.role == CONDITIONAL or (f.role == DBD and (f.discounted or f.held))]
    if dbd:
        candidate, label, level = CANDIDATE_TF, "transcription factor: a DNA-binding domain of the maintainers' list", DBD_LEVEL
    elif coregulator:
        candidate, label, level = CANDIDATE_COREGULATOR, "co-regulator: a co-regulator domain of the maintainers' list, no DNA-binding domain", HEURISTIC_LEVEL
    else:
        candidate, label, level = CANDIDATE_CONDITIONAL, "conditional domains of the maintainers' list only: not a TF call", HEURISTIC_LEVEL
    # T484 (rows B23, B24, B27): what the call rests on. A "real" DNA-binding family is a counting one that is not a fungal-specific
    # TF domain (the list flags those tf_specific_non_dbd: TF-specific, not DNA-binding).
    real = [f for f in counting if not f.non_dbd]
    if dbd:
        basis = TF_BASIS_NON_DBD if not real else TF_BASIS_SUPERFAMILY if all(f.superfamily_only for f in real) else TF_BASIS_DBD
    else:
        basis = TF_BASIS_COREGULATOR if coregulator else TF_BASIS_CONDITIONAL
    qualifiers: dict[str, Any] = {
        "rule": CANDIDATE_RULE,
        "dbd_families": dbd,
        "coregulator_families": coregulator,
        "conditional_families": conditional,
        "tf_basis": basis,
        "dbd_detected": bool(real),
    }
    if real:
        qualifiers["zn2cys6_only_dbd"] = all(f.zn2cys6 for f in real)
    superfamily_only = sorted(f.key for f in families if f.superfamily_only)
    if superfamily_only:
        qualifiers["homologous_superfamily_families"] = superfamily_only
    held = sorted(f.key for f in families if f.held)
    if held:
        qualifiers["held_back_dbd_families"] = held
    discounted = [f.key for f in families if f.discounted]
    if discounted:
        qualifiers["discounted_dbd_families"] = discounted
        qualifiers["te_domains"] = sorted({f"{loc.library}:{loc.signature}" for loc in te})
    bacterial = sorted({f.key for f in families for entry in f.entries if BACTERIAL_TYPE in entry.flags})
    if bacterial:
        qualifiers["bacterial_type_families"] = bacterial
        qualifiers["review"] = BACTERIAL_REVIEW
    return _rule_row(TF_CANDIDATE, CANDIDATE_METHOD, feature_id=candidate, feature_label=label, level_hint=level, qualifiers=qualifiers)


def subtype_row(families: Sequence[_Family], hits: _ProteinHits, translation: str) -> dict[str, Any] | None:
    """The ``tf_subtype`` row of a Zn(2)Cys(6) protein: the cysteine spacing within the domain, the fungal-specific
    domain, the domain's position and the coiled coils."""
    domain = [
        loc
        for family in families
        for entry in family.entries
        if entry.accession in ZN2CYS6_ENTRIES
        for loc in family.locations
    ]
    if not domain:
        return None
    start, end = min(loc.start for loc in domain), max(loc.end for loc in domain)
    sequence = translation.upper()
    spacing = [
        {"motif": match.group(1), "start": start + match.start(), "end": start + match.start() + len(match.group(1)) - 1}
        for match in ZN2CYS6_SPACING.finditer(sequence[start - 1 : end])
    ]
    length = len(sequence)
    position = "N-terminal" if (start + end) / 2 <= length / 2 else "C-terminal"
    fungal_specific = _unique(hits.fungal_specific)
    coils = _unique(hits.coils)
    with_fsd = bool(fungal_specific)
    qualifiers: dict[str, Any] = {
        "dbd": {"start": start, "end": end, "signatures": sorted({f"{loc.library}:{loc.signature}" for loc in domain})},
        "cysteine_spacing": {"pattern": ZN2CYS6_SPACING_TEXT, "canonical": bool(spacing), "motifs": spacing},
        "dbd_position": position,
        "position_rule": POSITION_RULE,
        "protein_length": length,
        "fungal_specific_domain": [loc.as_json() for loc in fungal_specific],
        "coiled_coils": [{"start": loc.start, "end": loc.end} for loc in coils],
    }
    feature_id = f"Zn2Cys6:{position}:{'fungal_specific_domain' if with_fsd else 'no_fungal_specific_domain'}"
    label = (
        f"Zn(2)Cys(6) DNA-binding domain, {position}, "
        + ("with a fungal-specific transcription-factor domain" if with_fsd else "without a fungal-specific transcription-factor domain")
        + ("" if spacing else "; cysteine spacing not canonical")
    )
    return _rule_row(TF_SUBTYPE, SUBTYPE_METHOD, feature_id=feature_id, feature_label=label, q_start=start, q_end=end, qualifiers=qualifiers)


def rule_rows(
    hits: _ProteinHits,
    translation: str,
    tf_list: Sequence[TfListEntry],
    families: Sequence[Sequence[TfListEntry]],
    superfamily_counts: bool | None = None,
) -> list[dict[str, Any]]:
    """Every rule row of one protein: its families, its candidate class and its Zn(2)Cys(6) subtype. ``superfamily_counts`` is
    the switch of row B24 (``None``: ``TOOL_DEFAULTS``')."""
    matched = protein_families(hits, tf_list, families, superfamily_counts)
    rows = family_rows(matched, hits.te)
    candidate = candidate_row(matched, hits.te)
    if candidate is not None:
        rows.append(candidate)
    subtype = subtype_row(matched, hits, translation)
    if subtype is not None:
        rows.append(subtype)
    return rows


# --------------------------------------------------------------------------------------------------------------------
# Known orthologs (DIAMOND)


def ortholog_thresholds() -> dict[str, float]:
    """The thresholds of a known-ortholog match (spec §5, P12): ``TOOL_DEFAULTS["bgc_annotate"]``, calibrated by T282."""
    section = TOOL_DEFAULTS["bgc_annotate"]
    return {
        "min_identity": float(section["tf_known_ortholog_min_identity"]),
        "min_coverage": float(section["tf_known_ortholog_min_coverage"]),
    }


def ortholog_rows(
    hits: Sequence[Mapping[str, Any]],
    regulators: Mapping[str, known.KnownRegulator],
    version: str,
    database_version: str,
    thresholds: Mapping[str, float],
) -> dict[str, list[dict[str, Any]]]:
    """``tf_known_ortholog`` rows by query (sequence key): per known regulator (seed), the best DIAMOND match at the
    thresholds (highest bit score, then lowest E-value, then accession); the regulator's other entries that pass are
    listed in its qualifiers."""
    passing: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for hit in hits:
        regulator = regulators.get(str(hit["sseqid"]))
        if regulator is None:
            raise ValueError(f"DIAMOND named the subject {hit['sseqid']!r}, which is not a known regulator of the list")
        identity = round(float(hit["pident"]) / 100.0, 6)
        q_coverage = round((int(hit["qend"]) - int(hit["qstart"]) + 1) / int(hit["qlen"]), 6)
        t_coverage = round((int(hit["send"]) - int(hit["sstart"]) + 1) / int(hit["slen"]), 6)
        if identity < thresholds["min_identity"] or min(q_coverage, t_coverage) < thresholds["min_coverage"]:
            continue
        entry = {**hit, "identity": identity, "q_coverage": q_coverage, "t_coverage": t_coverage}
        passing.setdefault(str(hit["qseqid"]), {}).setdefault(regulator.seed, []).append(entry)
    out: dict[str, list[dict[str, Any]]] = {}
    for query, by_seed in passing.items():
        rows = []
        for seed, entries in sorted(by_seed.items()):
            entries.sort(key=lambda e: (-float(e["bitscore"]), float(e["evalue"]), str(e["sseqid"])))
            best = entries[0]
            regulator = regulators[str(best["sseqid"])]
            qualifiers = {
                "seed": seed,
                "regulator_class": regulator.regulator_class,
                "uniprot_acc": regulator.accession,
                "entry_version": regulator.entry_version,
                "sequence_version": regulator.sequence_version,
                "protein_name": regulator.protein_name,
                "organism": regulator.organism,
                "taxon_id": regulator.taxon_id,
                "citation": regulator.citation,
                "s_start": int(best["sstart"]),
                "s_end": int(best["send"]),
                "q_length": int(best["qlen"]),
                "s_length": int(best["slen"]),
                "thresholds": dict(thresholds),
                "level_rule": "a known-ortholog match is E3, never E2 (spec §5, P12)",
                "other_entries": [
                    {"uniprot_acc": str(e["sseqid"]), "identity": e["identity"], "bitscore": float(e["bitscore"])}
                    for e in entries[1:]
                ],
            }
            rows.append(
                {
                    "tool": DIAMOND_TOOL,
                    "tool_version": version,
                    "method": upstream_method("diamond", version),
                    "db_name": known.DATABASE_NAME,
                    "db_version": database_version,
                    "feature_type": TF_KNOWN_ORTHOLOG,
                    "feature_id": f"UniProt:{regulator.accession}",
                    "feature_label": f"{seed}: {regulator.protein_name} ({regulator.organism})",
                    "q_start": int(best["qstart"]),
                    "q_end": int(best["qend"]),
                    "score": float(best["bitscore"]),
                    "score_kind": "bitscore",
                    "evalue": float(best["evalue"]),
                    "identity": best["identity"],
                    "q_coverage": best["q_coverage"],
                    "t_coverage": best["t_coverage"],
                    "evidence_class": _evidence_class(TF_KNOWN_ORTHOLOG),
                    "level_hint": ORTHOLOG_LEVEL,
                    "qualifiers": _jsonable(qualifiers),
                }
            )
        out[query] = rows
    return out


# --------------------------------------------------------------------------------------------------------------------
# The counts in the workbook's layout


def counts_table(tf_list: Sequence[TfListEntry], counts: Mapping[str, int], genome: str) -> str:
    """One count per list entry in the PI's workbook layout: a row per entry (its sheet, accession and name, in the
    workbook's order, then the signatures added after it) and a column per genome (this sample's). The accession is the
    list's: for the six rows whose workbook accession InterPro no longer holds it is the valid one (card T816; the row
    keeps the workbook's place and name, ``tf_domains.tsv`` ``replaces`` names the workbook's accession)."""
    lines = ["\t".join(("list", "accession", "name", genome))]
    for entry in tf_list:
        lines.append("\t".join((sheet_of(entry), entry.accession, entry.name_user, str(counts.get(entry.accession, 0)))))
    return "\n".join(lines) + "\n"


def bgc_gene_counts(rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput]) -> dict[str, int]:
    """Genes of the consolidated BGCs per list entry: the locus tags of the proteins whose ``tf_dbd_family`` rows name
    the entry."""
    tags: dict[str, set[str]] = {}
    for key, protein_rows in rows.items():
        protein = proteins.get(key)
        if protein is None:
            continue
        for row in protein_rows:
            if row["feature_type"] != TF_DBD_FAMILY:
                continue
            for entry in (row.get("qualifiers") or {}).get("list_entries") or []:
                tags.setdefault(entry["accession"], set()).update(protein.locus_tags)
    return {accession: len(found) for accession, found in tags.items()}


# --------------------------------------------------------------------------------------------------------------------
# The annotator


@register_annotator
class TranscriptionFactors(Annotator):
    """``transcription_factors`` (T276, spec §8 and §15): the PI's list on the InterProScan run, the TF rules, and the
    known-regulator search. :meth:`describe` streams the run once and reads DIAMOND's version and the installed
    database; :meth:`annotate` adds the rule rows and searches its chunk; :meth:`finish` counts and writes the tables."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (known.TOOL,)  # DIAMOND and the database of known regulators (funsuite setup --tools tf_known_regulators)
    reads_runs = (INTERPROSCAN_RUN,)
    chunk_size = 1000
    cpus_per_chunk = None
    #: The DIAMOND search (a test replaces it).
    search_class = known.KnownRegulatorSearch

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reading: _RunReading | None = None
        self._record: Mapping[str, Any] = {}
        self._run_dir: Path | None = None
        self._search: known.KnownRegulatorSearch | None = None
        self._diamond_version = ""
        self._database_version = ""
        self._diamond_seconds = 0.0
        self._diamond_proteins = 0
        self._diamond_hits = 0
        self._diamond_command: tuple[str, ...] = ()

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        run_dir, record = readable_run(context.runs.get(INTERPROSCAN_RUN), ANNOTATOR)
        json_file = run_dir / RUN_JSON
        tf_list = load_tf_list()
        started = time.monotonic()
        reading = read_run(run_dir, record, context.proteins, tf_list)
        read_seconds = round(time.monotonic() - started, 3)
        missing = sorted(set(context.proteins) - reading.keys_found)
        if missing:
            raise missing_proteins_error(missing, context.proteins, run_dir, context.sample_dir, reading.results)
        search = self.search_class()
        version = search.version(context.limit)
        database = search.database_record()
        database_version = str(database["list_sha256"])[:16]
        with self._lock:
            self._reading, self._record, self._run_dir, self._search = reading, record, run_dir, search
            self._diamond_version, self._database_version = version, database_version
            self._diamond_seconds, self._diamond_proteins, self._diamond_hits = 0.0, 0, 0
            self._diamond_command = ()
        record_file = _record_path(run_dir)
        inputs = (
            *([_tree_path(record_file, context.sample_dir)] if record_file else []),
            _tree_path(json_file, context.sample_dir),
        )
        databases = (
            AnnotationDatabase(name="tf_domains", version=_file_sha256(TF_DOMAINS_FILE)[:16], sha256=_file_sha256(TF_DOMAINS_FILE), version_source="pinned"),
            AnnotationDatabase(name="te_domains", version=_file_sha256(TE_DOMAINS_FILE)[:16], sha256=_file_sha256(TE_DOMAINS_FILE), version_source="pinned"),
            AnnotationDatabase(name="InterPro", version=reading.interpro_version or "unknown", version_source="live"),
        )
        context.log(
            f"{ANNOTATOR}: InterProScan {reading.version} run on InterPro {reading.interpro_version} ({reading.results} "
            f"sequence(s), {reading.run_genes} gene(s)) read in {read_seconds} s; the maintainers' list ({len(tf_list)} accessions); "
            f"DIAMOND {version} against {database['entries']} known regulators"
        )
        thresholds = ortholog_thresholds()
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=databases,
            parameters={
                "interproscan_json_sha256": reading.json_sha256,
                "interpro_version": reading.interpro_version,
                "tf_domains_sha256": _file_sha256(TF_DOMAINS_FILE),
                "te_domains_sha256": _file_sha256(TE_DOMAINS_FILE),
                "known_regulators": {key: database[key] for key in ("list_sha256", "fasta_sha256", "entries")},
                "diamond": {"version": version, "options": [known.DIAMOND_SENSITIVITY, "--evalue", known.DIAMOND_EVALUE, "--max-target-seqs", known.DIAMOND_MAX_TARGETS]},
                "thresholds": thresholds,
                "rules": {"candidate": CANDIDATE_RULE, "zn2cys6_spacing": ZN2CYS6_SPACING_TEXT, "position": POSITION_RULE},
                # T484 (row B24): the switch changes which families count, so it is part of the cache key.
                SUPERFAMILY_SWITCH: superfamily_counts_as_dbd(),
                "tf_version": TF_VERSION,
                "funsuite_version": FUNSUITE_VERSION,
            },
            command=(),
            inputs=inputs,
            tool_runs=(
                ToolRunDescription(tool=TOOL, tool_version=FUNSUITE_VERSION, version_source="live", databases=databases, inputs=inputs, wall_time_s=read_seconds),
                ToolRunDescription(
                    tool=DIAMOND_TOOL,
                    tool_version=version,
                    version_source="live",
                    databases=(
                        AnnotationDatabase(name=known.DATABASE_NAME, version=database_version, sha256=str(database["fasta_sha256"]), version_source="pinned"),
                    ),
                    command=tuple(
                        known.blastp_command(
                            "diamond",
                            Path("<tf_known_regulators>") / known.DATABASE_FILE,
                            Path("<query>.faa"),
                            Path(f"<chunk>/{known.DIAMOND_TABLE}"),
                            Path("<tmpdir>"),
                            context.cpus,
                        )
                    ),
                ),
            ),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            reading, search, version, database_version = self._reading, self._search, self._diamond_version, self._database_version
        assert reading is not None and search is not None, "annotate() before describe()"
        tf_list = load_tf_list()
        families = tf_families(tf_list)
        superfamily_counts = superfamily_counts_as_dbd()
        rows: dict[str, list[dict[str, Any]]] = {}
        for protein in proteins:
            hits = reading.hits_by_key.get(protein.seq_key) or _ProteinHits(length=len(protein.translation))
            rows[protein.seq_key] = rule_rows(hits, protein.translation, tf_list, families, superfamily_counts)
        if proteins:
            with tempfile.TemporaryDirectory() as tmp:
                query = Path(tmp) / "query.faa"
                query.write_text(proteins_fasta(proteins), encoding="utf-8")
                started = time.monotonic()
                hits, command = search.search(query, workdir, context.cpus, context.limit)
                elapsed = time.monotonic() - started
            found = ortholog_rows(hits, known.regulators_by_accession(), version, database_version, ortholog_thresholds())
            wanted = {protein.seq_key for protein in proteins}
            stray = sorted(set(found) - wanted)
            if stray:
                raise ValueError(f"DIAMOND named the query {stray[0]!r}, which this chunk did not search")
            for key, ortholog in found.items():
                rows[key].extend(ortholog)
            with self._lock:
                self._diamond_seconds += elapsed
                self._diamond_proteins += len(proteins)
                self._diamond_hits += len(hits)
                self._diamond_command = tuple(command)
        return rows

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            reading, record = self._reading, self._record
            seconds, searched, diamond_hits, command = (
                self._diamond_seconds,
                self._diamond_proteins,
                self._diamond_hits,
                self._diamond_command,
            )
        assert reading is not None, "finish() before describe()"
        tf_list = load_tf_list()
        scope_counts = bgc_gene_counts(rows, context.proteins)
        genome = context.sample_id
        tables = {
            f"{ANNOTATOR}.family_counts.bgc_genes.tsv": counts_table(tf_list, scope_counts, genome),
        }
        tool_runs = tuple(
            replace(entry, wall_time_s=round(seconds, 3), command=command or entry.command) if entry.tool == DIAMOND_TOOL else entry
            for entry in description.tool_runs
        )
        summary = self._summary(record, reading, rows, context, scope_counts, seconds, searched, diamond_hits)
        context.log(
            f"{ANNOTATOR}: "
            + ", ".join(f"{name} {entry['gene_rows']}" for name, entry in summary["rows_by_feature_type"].items())
            + f" gene row(s); TF calls {summary['candidates']}"
        )
        return replace(description, tool_runs=tool_runs, summary=summary, tables=tables)

    def _summary(
        self,
        record: Mapping[str, Any],
        reading: _RunReading,
        rows: Mapping[str, Sequence[Mapping[str, Any]]],
        context: AnnotatorContext,
        scope_counts: Mapping[str, int],
        seconds: float,
        searched: int,
        diamond_hits: int,
    ) -> dict[str, Any]:
        """``metadata.annotator_summaries.transcription_factors``: the run read, the list, the calls per class and the
        genes behind them, the subtypes, the known regulators found, the counts and the rows per feature type."""
        by_type: dict[str, dict[str, Any]] = {}
        genes_by_type: dict[str, set[str]] = {}
        candidates: dict[str, set[str]] = {}
        basis: dict[str, set[str]] = {}
        evidence: dict[str, set[str]] = {}
        subtypes: dict[str, set[str]] = {}
        regulators: dict[str, set[str]] = {}
        bacterial: set[str] = set()
        discounted: set[str] = set()
        for key, protein_rows in rows.items():
            tags = context.proteins[key].locus_tags if key in context.proteins else ()
            for row in protein_rows:
                feature_type = row["feature_type"]
                by_type.setdefault(feature_type, {"gene_rows": 0, "genes": 0})["gene_rows"] += len(tags)
                genes_by_type.setdefault(feature_type, set()).update(tags)
                qualifiers = row.get("qualifiers") or {}
                if feature_type == TF_CANDIDATE:
                    candidates.setdefault(row["feature_id"], set()).update(tags)
                    if row["feature_id"] == CANDIDATE_TF:
                        basis.setdefault(str(qualifiers.get("tf_basis") or "not recorded"), set()).update(tags)
                    if qualifiers.get("bacterial_type_families"):
                        bacterial.update(tags)
                    if qualifiers.get("discounted_dbd_families"):
                        discounted.update(tags)
                elif feature_type == TF_SUBTYPE:
                    subtypes.setdefault(row["feature_id"], set()).update(tags)
                elif feature_type == TF_KNOWN_ORTHOLOG:
                    regulators.setdefault(str(qualifiers.get("seed")), set()).update(tags)
            kinds = {row["feature_id"] for row in protein_rows if row["feature_type"] == TF_CANDIDATE}
            ortholog = any(row["feature_type"] == TF_KNOWN_ORTHOLOG for row in protein_rows)
            if kinds or ortholog:
                label = "+".join(sorted(kinds) + (["known_ortholog"] if ortholog else []))
                evidence.setdefault(label, set()).update(tags)
        for feature_type, tags in genes_by_type.items():
            by_type[feature_type]["genes"] = len(tags)
        proteome = record.get("proteome") or {}
        return {
            "interproscan": {
                "version": reading.version,
                "interpro_version": reading.interpro_version,
                "run_dir": _tree_path(self._run_dir, context.sample_dir) if self._run_dir else None,
                "json_results": reading.results,
                "json_bytes": reading.json_bytes,
                "read": "interproscan.json, streamed one result at a time (the TSV is not read)",
                "proteins_in_record": proteome.get("proteins"),
                "genes_in_run": reading.run_genes,
            },
            "tf_list": {
                "file": f"resources/tf/{TF_DOMAINS_FILE}",
                "sha256": _file_sha256(TF_DOMAINS_FILE),
                "entries": len(load_tf_list()),
                "roles": {role: sum(1 for entry in load_tf_list() if entry.tf_role == role) for role in ROLES},
                "validated_against_interpro": sorted({entry.interpro_release for entry in load_tf_list()}),
                "te_domains": len(load_te_domains()),
            },
            "candidates": {name: len(tags) for name, tags in sorted(candidates.items())},
            "candidate_genes": {name: sorted(tags) for name, tags in sorted(candidates.items())},
            # T484 (rows B23, B24, B27): the genes of each `tf` call by what it rests on, and the switch in force
            "tf_basis": {name: sorted(tags) for name, tags in sorted(basis.items())},
            "superfamily_only_counts_as_dbd": superfamily_counts_as_dbd(),
            "evidence": {name: len(tags) for name, tags in sorted(evidence.items())},
            "subtypes": {name: sorted(tags) for name, tags in sorted(subtypes.items())},
            "known_regulators": {
                "status": "run",
                "diamond_version": self._diamond_version,
                "database_version": self._database_version,
                "thresholds": ortholog_thresholds(),
                "proteins_searched_now": searched,
                "proteins_from_cache": len(context.proteins) - searched,
                "hits_now": diamond_hits,
                "wall_time_s": round(seconds, 3),
                "found": {seed: sorted(tags) for seed, tags in sorted(regulators.items())},
            },
            "bacterial_type_review": sorted(bacterial),
            "te_discounted": sorted(discounted),
            "counts": {
                "bgc_genes": {
                    "genes": len({tag for protein in context.proteins.values() for tag in protein.locus_tags}),
                    "entries_found": len(scope_counts),
                },
                "tables": [f"tables/{ANNOTATOR}.family_counts.bgc_genes.tsv"],
            },
            "rows_by_feature_type": dict(sorted(by_type.items())),
            "rows": {
                "gene_rows": sum(entry["gene_rows"] for entry in by_type.values()),
                "genes": len({tag for tags in genes_by_type.values() for tag in tags}),
            },
        }
