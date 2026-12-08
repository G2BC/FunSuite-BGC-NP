"""BGC Annotate: the curated virulence-family table and the rules that read it (T680, board decision 79; spec ``docs/bgc_annotate.md`` §32.7).

The annotator :mod:`~funsuite_bgc_np.bgc_annotate.virulence_families` runs no tool: it reads rows other annotators wrote in the same step run (the
``domain`` rows of ``interproscan_ingest``, the ``peptidase_family`` rows of ``merops``, the ``cazy_family`` rows of ``dbcan``) against the curated
families of ``resources/virulence/virulence_families.yaml`` and writes one ``virulence_family`` row for each family a protein carries. This module is
the part of that which is pure (the table and its checks, the matching, the level rule, the row), so reconciliation (P19, T686) and the web can read
the table and the level rule without importing an annotator, which registers itself on import.

**The level rule** (:func:`family_level`, the card's): a ``context_only`` family is ``E5``; an ``effector_specific`` family is ``E2`` when the gene is
classically secreted and ``E3`` otherwise; a ``virulence_associated`` family is ``E3``. The secretion class is a reconciliation output
(``GeneAnnotation.secretion_class``, T481): the annotators run before it and cannot read it, so a row's ``level_hint`` is the level *without* the
secretion class and the row carries ``level_if_classically_secreted`` as data for P19 to apply (``secretion_class_read`` is false on every row). The
row never claims more than its source: a hint weaker than ``E3`` of the source rows caps it (:func:`apply_ceiling`), and a MEROPS hit under half of
its unit is capped at ``E4`` by the same floor as reconciliation's (T340). ``virulence_family`` is in ``never_informs_level`` (decision 79 D1): none of
this changes a gene's role, class, EC or level.

**The secretion class gates strength, never existence** (T681 item 3; ``annotation_policies.yaml`` ``virulence.secretion_gate``): the class may raise a row's
level (``classical`` raises an effector-specific family from ``E3`` to ``E2``) and may never decide whether the row exists, so a protein that is not secreted and
carries an effector-specific domain still gets its row, at the level it has without the class, and ``level_if_classically_secreted`` records the other. **The
``gpi_proxy`` entry** (T681 item 4, ``gpi_anchored_cell_wall``, the animal track) is read from ``localization``'s rows, not from a family: a positive GPI proxy (a
SignalP signal peptide and DeepLoc's Lipid anchor) writes it while the proxy is usable, by the same gate as the secretion class (:mod:`.gpi_proxy`).
"""

from __future__ import annotations

import hashlib
import re
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

from ..annotation_contract import evidence_id_for, vocabulary
from ..consolidation.models import heuristic_method
from ..defaults import TOOL_DEFAULTS
from ..host_context import host_allows, host_gate_reason
from .gpi_proxy import GPI_PROXY_METHOD, GpiCalibration, ProxyRows, read_proxy

ANNOTATOR = "virulence_families"
#: The feature type of the rows (``annotation_vocab.yaml``, owner T680).
FEATURE_TYPE = "virulence_family"
#: A FunSuite rule's rows have the tool ``funsuite`` and a ``funsuite-heuristic:`` method (the contract).
TOOL = "funsuite"
METHOD_NAME = "virulence-families"
METHOD = heuristic_method(METHOD_NAME)
#: The rule's version: it moves with the level rule, the matching or the row layout, never with the table (the table has its own ``version``).
#: 2: a ``peptidase_family`` entry may be restricted to one MEROPS subfamily (``subfamily``), and its row names it (``merops_subfamily``).
RULE_VERSION = "2"
TABLE_FILE = "virulence_families.yaml"
RESOURCE_PACKAGE = "funsuite_bgc_np.resources"
RESOURCE_DIR = "virulence"
#: The name the rows give the table as their database.
DB_NAME = "FunSuite virulence families"

#: The class of a family, strongest claim first (the YAML's ``classes`` section says what each means).
FAMILY_CLASSES: tuple[str, ...] = ("effector_specific", "virulence_associated", "context_only")
#: The host track of a family: ``both`` is host-agnostic.
TRACKS: tuple[str, ...] = ("plant", "animal", "both")
#: The feature type of the rows an entry is read from, and the annotator that writes them (``Annotator.reads_rows``). ``gpi_proxy`` (T681 item 4) is not a feature type: it is
#: the reading of ``localization``'s rows that reconciliation makes for the GPI proxy of the secretion class (:func:`~funsuite_bgc_np.bgc_annotate.gpi_proxy.read_proxy`).
SOURCES: dict[str, str] = {
    "domain": "interproscan_ingest",
    "peptidase_family": "merops",
    "cazy_family": "dbcan",
    "gpi_proxy": "localization",
}
#: The one entry of the ``gpi_proxy`` source: the id of its row (the animal track's GPI-anchored cell-wall protein, T681).
GPI_FAMILY_ID = "gpi_anchored_cell_wall"
#: The one secretion class that raises an effector-specific family to ``E2`` (``GeneAnnotation.secretion_class``, T481).
CLASSICAL = "classical"
LEVELS: tuple[str, ...] = ("E1", "E2", "E3", "E4", "E5")

PFAM_PATTERN = re.compile(r"^PF\d{5}$")
INTERPRO_PATTERN = re.compile(r"^IPR\d{6}$")
#: Crossref's own shape of a DOI (``10.<registrant>/<suffix>``); whether it resolves is checked by the maintainer script, never at run time.
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$")
MEROPS_PATTERN = re.compile(r"^[A-Z]\d{2,3}$")
#: A MEROPS subfamily: its family and one letter (``S08A`` the subtilisins, ``S08B`` the kexins).
MEROPS_SUBFAMILY_PATTERN = re.compile(r"^[A-Z]\d{2,3}[A-Z]$")
CAZY_PATTERN = re.compile(r"^(GH|GT|PL|CE|AA|CBM)\d+$")

LEVEL_RULE = (
    "context_only: E5; effector_specific: E2 when the gene's secretion_class is classical, else E3; virulence_associated: E3; "
    "capped by the weakest of the source rows' level hints below E3 and, for a MEROPS hit under the unit-coverage floor, at E4"
)
SECRETION_NOT_READ_NOTE = (
    "the secretion class is a reconciliation output and is not read here: level_hint is the level without it and "
    "level_if_classically_secreted is the level P19 applies where the gene's secretion_class is classical"
)

_ENTRY_KEYS = {
    "id", "source", "subfamily", "name", "pfam", "interpro", "track", "class", "protein_matches", "protein_matches_read", "caveat", "references",
}
_REFERENCE_KEYS = {"doi", "first_author", "year", "title", "journal", "supports"}
_TOP_KEYS = {"resource", "version", "curation_status", "measured", "references_checked", "classes", "families"}


class VirulenceTableError(ValueError):
    """The curated table breaks its own contract: the message names the entry."""


def rank(level: str) -> int:
    return LEVELS.index(level)


def weaker(a: str, b: str) -> str:
    """The weaker (higher-numbered) of two levels."""
    return a if rank(a) >= rank(b) else b


def family_level(family_class: str, secretion_class: str | None) -> str:
    """The level of a family of ``family_class`` on a gene whose classical-secretion class is ``secretion_class`` (``None``: not read). The one
    place the card's rule is written: the annotator calls it with ``None`` and with ``classical``, P19 (T686) with the gene's own class."""
    if family_class == "context_only":
        return "E5"
    if family_class == "effector_specific":
        return "E2" if secretion_class == CLASSICAL else "E3"
    if family_class == "virulence_associated":
        return "E3"
    raise ValueError(f"unknown family class {family_class!r}; one of {', '.join(FAMILY_CLASSES)}")


def apply_ceiling(level: str, source_levels: Iterable[str]) -> str:
    """``level`` weakened to what the source rows support: the strongest hint among them, but never above ``E3`` (the family is a sequence-model
    match, ``E3`` at best, and the secretion rule alone raises an effector family above it). A source with no row hint adds no ceiling."""
    hints = [hint for hint in source_levels if hint in LEVELS]
    if not hints:
        return level
    strongest = min(hints, key=rank)
    return weaker(level, strongest) if rank(strongest) > rank("E3") else level


def track_allowed(track: str, host_context: str) -> bool:
    """Whether an entry of ``track`` is evaluated under ``host_context`` (T677 D2): a ``both`` entry always, a plant (animal) entry when the host
    context declares a plant (animal) host or both."""
    return track == "both" or host_allows(host_context, (track,))


def track_gate_reason(track: str, host_context: str) -> str | None:
    """``None`` when the track is evaluated; else why not, in the one wording of :func:`~funsuite_bgc_np.host_context.host_gate_reason`."""
    if track == "both":
        return None
    return host_gate_reason(host_context, (track,), f"the {track}-track family set")


@dataclass(frozen=True)
class Reference:
    doi: str
    first_author: str
    year: int
    title: str
    journal: str
    supports: str


@dataclass(frozen=True)
class Family:
    """One curated family: what rows it is read from, how it matches them, its class and track and why."""

    id: str
    source: str
    name: str
    pfam: str | None
    interpro: str | None
    track: str
    klass: str
    protein_matches: int | None
    protein_matches_read: str | None
    caveat: str | None
    references: tuple[Reference, ...]
    #: A ``peptidase_family`` entry only: the one MEROPS subfamily the entry is read from (``None``: every hit of the family).
    subfamily: str | None = None

    @property
    def annotator(self) -> str:
        """The annotator whose rows this entry is read from."""
        return SOURCES[self.source]

    @property
    def dois(self) -> list[str]:
        return [reference.doi for reference in self.references]

    def accessions(self) -> dict[str, str]:
        """The identifiers the entry matches by, for the row's qualifiers."""
        found = {"pfam": self.pfam, "interpro": self.interpro}
        if self.source == "peptidase_family":
            found["merops"] = self.id
            found["merops_subfamily"] = self.subfamily
        if self.source == "cazy_family":
            found["cazy"] = self.id
        if self.source == "gpi_proxy":
            found["gpi_proxy"] = GPI_PROXY_METHOD
        return {key: value for key, value in found.items() if value}


@dataclass(frozen=True)
class FamilyTable:
    version: str
    curation_status: str
    sha256: str
    families: tuple[Family, ...]

    def sources(self) -> list[str]:
        """The annotators the table's entries are read from, in the order of :data:`SOURCES`."""
        used = {family.annotator for family in self.families}
        return [annotator for annotator in SOURCES.values() if annotator in used]

    def tracks(self) -> list[str]:
        used = {family.track for family in self.families}
        return [track for track in TRACKS if track in used]


@dataclass(frozen=True)
class FamilyIndex:
    """The entries by the keys their source rows carry, so a protein's rows are read once, not once for each entry."""

    domain_pfam: Mapping[str, Family]
    domain_interpro: Mapping[str, Family]
    by_id: Mapping[str, Mapping[str, Family]]  # source feature type -> family id -> entry (peptidase_family, cazy_family)
    order: Mapping[tuple[str, str], int]  # (source, id) -> position in the table

    @classmethod
    def of(cls, families: Sequence[Family]) -> FamilyIndex:
        domain = [f for f in families if f.source == "domain"]
        return cls(
            domain_pfam={f.pfam: f for f in domain if f.pfam},
            domain_interpro={f.interpro: f for f in domain if f.interpro},
            by_id={source: {f.id: f for f in families if f.source == source} for source in ("peptidase_family", "cazy_family", "gpi_proxy")},
            order={(f.source, f.id): position for position, f in enumerate(families)},
        )


def _check(condition: bool, where: str, message: str) -> None:
    if not condition:
        raise VirulenceTableError(f"{where}: {message}")


def parse_table(raw: Mapping[str, Any], sha256: str = "") -> FamilyTable:
    """The table of a parsed YAML document, every entry checked: no unknown key, a known source, class and track, accessions of their shapes, a
    Pfam or InterPro accession on a ``domain`` entry, a subfamily only on a ``peptidase_family`` entry and of its own family, a count and its date
    together, no duplicate id, and at least one reference with a well-formed
    DOI and a statement of what it supports on every entry. A DOI that resolves is the maintainer script's check (``check_virulence_families.py``)."""
    _check(set(raw) <= _TOP_KEYS and {"resource", "version", "curation_status", "families"} <= set(raw), "table", f"keys {sorted(raw)}")
    _check(raw["resource"] == "virulence_families", "table", "resource is not virulence_families")
    _check(raw["curation_status"] in ("proposed", "reviewed"), "table", "curation_status is proposed or reviewed")
    _check(set(raw.get("classes") or FAMILY_CLASSES) == set(FAMILY_CLASSES), "table", "classes must define exactly the three classes")
    families: list[Family] = []
    seen: set[tuple[str, str]] = set()
    for item in raw["families"]:
        where = f"entry {item.get('id')!r}"
        _check(set(item) <= _ENTRY_KEYS and {"id", "source", "name", "track", "class", "references"} <= set(item), where, f"keys {sorted(item)}")
        source, klass, track = item["source"], item["class"], item["track"]
        _check(source in SOURCES, where, f"source {source!r} is one of {', '.join(SOURCES)}")
        _check(klass in FAMILY_CLASSES, where, f"class {klass!r} is one of {', '.join(FAMILY_CLASSES)}")
        _check(track in TRACKS, where, f"track {track!r} is one of {', '.join(TRACKS)}")
        _check((source, item["id"]) not in seen, where, "listed twice")
        seen.add((source, item["id"]))
        pfam, interpro = item.get("pfam"), item.get("interpro")
        if source == "domain":
            _check(pfam is not None and PFAM_PATTERN.match(str(pfam)) and item["id"] == pfam, where, "a domain entry's id is its Pfam accession")
            _check(interpro is None or INTERPRO_PATTERN.match(str(interpro)), where, f"InterPro accession {interpro!r}")
        else:
            _check(pfam is None and interpro is None, where, "only a domain entry has Pfam and InterPro accessions")
            if source == "gpi_proxy":
                _check(item["id"] == GPI_FAMILY_ID, where, f"the one gpi_proxy entry's id is {GPI_FAMILY_ID!r}")
            else:
                pattern = MEROPS_PATTERN if source == "peptidase_family" else CAZY_PATTERN
                _check(pattern.match(str(item["id"])) is not None, where, f"id {item['id']!r} is not a {source} id")
        subfamily = item.get("subfamily")
        _check(subfamily is None or source == "peptidase_family", where, "only a peptidase_family entry is restricted to a subfamily")
        _check(
            subfamily is None or (MEROPS_SUBFAMILY_PATTERN.match(str(subfamily)) is not None and str(subfamily)[:-1] == str(item["id"])),
            where,
            f"subfamily {subfamily!r} is not a subfamily of {item['id']} (the family id and one letter)",
        )
        count, read = item.get("protein_matches"), item.get("protein_matches_read")
        _check((count is None) == (read is None), where, "protein_matches and protein_matches_read are given together")
        _check(count is None or (isinstance(count, int) and not isinstance(count, bool) and count >= 0), where, "protein_matches is a count")
        _check(source != "domain" or count is not None, where, "an InterPro-measured domain entry records its protein-match count")
        refs = []
        _check(isinstance(item["references"], list) and len(item["references"]) >= 1, where, "no entry without a reference")
        for ref in item["references"]:
            _check(set(ref) == _REFERENCE_KEYS, where, f"reference keys {sorted(ref)}")
            _check(DOI_PATTERN.match(str(ref["doi"])) is not None, where, f"DOI {ref['doi']!r} is not well formed")
            _check(bool(str(ref["supports"]).strip()) and bool(str(ref["title"]).strip()), where, "a reference says what it supports")
            refs.append(Reference(str(ref["doi"]), str(ref["first_author"]), int(ref["year"]), str(ref["title"]), str(ref["journal"]), str(ref["supports"])))
        families.append(
            Family(
                id=str(item["id"]), source=source, name=str(item["name"]), pfam=pfam, interpro=interpro, track=track, klass=klass,
                protein_matches=count, protein_matches_read=read, caveat=item.get("caveat"), references=tuple(refs),
                subfamily=str(subfamily) if subfamily is not None else None,
            )
        )
    return FamilyTable(str(raw["version"]), str(raw["curation_status"]), sha256, tuple(families))


@cache
def table_text() -> str:
    return resources.files(RESOURCE_PACKAGE).joinpath(RESOURCE_DIR).joinpath(TABLE_FILE).read_text(encoding="utf-8")


def table_sha256() -> str:
    return hashlib.sha256(table_text().encode("utf-8")).hexdigest()


@cache
def load_table() -> FamilyTable:
    """``resources/virulence/virulence_families.yaml``, parsed and checked."""
    import yaml

    return parse_table(yaml.safe_load(table_text()), table_sha256())


def merops_floor() -> float:
    """The MEROPS unit-coverage floor of reconciliation (T340), read from the same constant: a hit under it counts at most E4 there and here."""
    return float(TOOL_DEFAULTS["bgc_annotate"]["reconcile_merops_min_unit_coverage"])


# --------------------------------------------------------------------------------------------------------------------
# Matching the source rows of one protein


@dataclass(frozen=True)
class FamilyHit:
    """One curated family a protein carries and the source rows that say so."""

    family: Family
    rows: tuple[Mapping[str, Any], ...]
    #: Qualifiers the matching adds to the row (the ``gpi_proxy`` entry: the reading, its rule and the proxy's usability sentence).
    qualifiers: Mapping[str, Any] = field(default_factory=dict)


def source_evidence_id(annotator: str, seq_key: str, row: Mapping[str, Any]) -> str:
    """The evidence id of a source row, from its fields (the id is a hash of them, spec §3.1: the row dicts the runner hands over carry no id)."""
    return evidence_id_for(
        annotator=annotator,
        subject=seq_key,
        feature_type=str(row.get("feature_type")),
        feature_id=str(row.get("feature_id")),
        q_start=row.get("q_start"),
        q_end=row.get("q_end"),
        tool_version=str(row.get("tool_version")),
        db_version=row.get("db_version"),
    )


def _is_pfam(row: Mapping[str, Any]) -> bool:
    return (row.get("qualifiers") or {}).get("member") == "Pfam"


@dataclass(frozen=True)
class GpiContext:
    """What the ``gpi_proxy`` entry needs besides a protein's rows (T681): the calibration of the proxy and the PPV floor it is held to, the two inputs of
    :func:`~funsuite_bgc_np.bgc_annotate.gpi_proxy.proxy_usability`."""

    calibration: GpiCalibration | None
    min_ppv: float


def gpi_proxy_reading(rows: Sequence[Mapping[str, Any]], context: GpiContext) -> ProxyRows:
    """The GPI proxy of one protein from its ``localization`` rows (:func:`~funsuite_bgc_np.bgc_annotate.gpi_proxy.read_proxy`)."""
    return read_proxy(rows, context.calibration, context.min_ppv)


def protein_hits(
    index: FamilyIndex,
    rows_read: Mapping[str, Mapping[str, Sequence[Mapping[str, Any]]]],
    seq_key: str,
    gpi: GpiContext | None = None,
) -> list[FamilyHit]:
    """The families the rows of one protein (``seq_key``) carry, from the rows of the annotators read (``AnnotatorContext.rows``: annotator ->
    sequence key -> rows). A ``domain`` row matches an entry by its Pfam accession (a Pfam row) or by the InterPro entry its ``interpro`` qualifier
    names (any member: PROSITE's CFEM profile is the CFEM entry too); a ``peptidase_family`` row by its family id unless it is a non-peptidase
    homologue (MEROPS ``X.9nn``, T477) or an inhibitor, and, where the entry names a subfamily, only when the row's hit belongs to it (the row's
    ``subfamily`` qualifier: a hit of another subfamily, or one MEROPS gives no subfamily, is no hit of the entry); a ``cazy_family`` row by its family id. The ``gpi_proxy`` entry (T681) matches when the protein's
    ``localization`` rows give a positive GPI proxy (a SignalP Sec/SPI signal peptide and DeepLoc's Lipid anchor) that is usable (the calibration of the
    proxy was made under the model and release of the rows and its PPV reaches the floor: the gate of the secretion class, unchanged), its two rows as the evidence. The hits are in the table's order."""
    found: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    entries: dict[tuple[str, str], Family] = {}
    for row in rows_read.get(SOURCES["domain"], {}).get(seq_key, ()) or ():
        if row.get("feature_type") != "domain":
            continue
        family = index.domain_pfam.get(str(row.get("feature_id"))) if _is_pfam(row) else None
        if family is None:
            family = index.domain_interpro.get(str((row.get("qualifiers") or {}).get("interpro")))
        if family is not None:
            found.setdefault((family.source, family.id), []).append(row)
            entries[(family.source, family.id)] = family
    for source in ("peptidase_family", "cazy_family"):
        for row in rows_read.get(SOURCES[source], {}).get(seq_key, ()) or ():
            if row.get("feature_type") != source:
                continue
            qualifiers = row.get("qualifiers") or {}
            if source == "peptidase_family" and (qualifiers.get("non_peptidase_homologue") or qualifiers.get("inhibitor")):
                continue
            family = index.by_id[source].get(str(row.get("feature_id")))
            if family is not None and family.subfamily is not None and qualifiers.get("subfamily") != family.subfamily:
                continue
            if family is not None:
                found.setdefault((family.source, family.id), []).append(row)
                entries[(family.source, family.id)] = family
    extra: dict[tuple[str, str], dict[str, Any]] = {}
    gpi_family = next(iter(index.by_id["gpi_proxy"].values()), None)
    if gpi_family is not None and gpi is not None:
        reading = gpi_proxy_reading(rows_read.get(SOURCES["gpi_proxy"], {}).get(seq_key, ()) or (), gpi)
        if reading.positive and reading.usable:
            key = (gpi_family.source, gpi_family.id)
            found[key] = [*reading.signal_peptides, *reading.lipid_anchors]
            entries[key] = gpi_family
            extra[key] = {
                "gpi_proxy": {
                    "reading": "positive",
                    "rule": "a SignalP Sec/SPI signal peptide and DeepLoc 2.1's membrane type Lipid anchor",
                    "method": GPI_PROXY_METHOD,
                    "used": True,
                    "usability": reading.why,
                    "minimum_ppv": gpi.min_ppv,
                    "calibration_sha256": gpi.calibration.sha256 if gpi.calibration is not None else None,
                }
            }
    return [FamilyHit(entries[key], tuple(found[key]), extra.get(key, {})) for key in sorted(entries, key=index.order.__getitem__)]


def hit_facts(hit: FamilyHit, seq_key: str) -> dict[str, Any]:
    """What a hit rests on, for the cache key: the entry, the source rows' ids and the values the level reads."""
    return {
        "family": hit.family.id,
        "rows": sorted(
            [source_evidence_id(hit.family.annotator, seq_key, row), row.get("level_hint"), row.get("t_coverage")] for row in hit.rows
        ),
    }


def facts_sha256(facts: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(facts, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------------------------------------------------
# The row


@cache
def evidence_class() -> str:
    """The evidence class the vocabulary gives ``virulence_family`` rows from this annotator (``sequence_model_match``)."""
    return next(e.evidence_class for e in vocabulary().feature_types[FEATURE_TYPE].emitters if e.annotator == ANNOTATOR)


def family_row(hit: FamilyHit, seq_key: str, *, tool_version: str, db_version: str, host_context: str) -> dict[str, Any]:
    """The ``virulence_family`` row of one hit (the fields of ``ROW_FIELDS``). The span is that of the source rows, the level hint the level without
    the secretion class, and the qualifiers name the source rows' evidence ids so the provenance chain is explicit."""
    family = hit.family
    rows = hit.rows
    ids = sorted({source_evidence_id(family.annotator, seq_key, row) for row in rows})
    starts = [int(row["q_start"]) for row in rows if row.get("q_start") is not None]
    ends = [int(row["q_end"]) for row in rows if row.get("q_end") is not None]
    floor = merops_floor()
    source_levels = [str(row["level_hint"]) for row in rows if row.get("level_hint")]
    without = apply_ceiling(family_level(family.klass, None), source_levels)
    classical = apply_ceiling(family_level(family.klass, CLASSICAL), source_levels)
    cap_reasons: list[str] = []
    if family.source == "peptidase_family" and rows and all(row.get("t_coverage") is not None and float(row["t_coverage"]) < floor for row in rows):
        without, classical = weaker(without, "E4"), weaker(classical, "E4")
        cap_reasons.append(f"the MEROPS hit covers under {floor:g} of its unit")
    qualifiers: dict[str, Any] = {
        "family_class": family.klass,
        "track": family.track,
        **family.accessions(),
        "source_annotator": family.annotator,
        "source_feature_type": family.source,
        "source_evidence_ids": ids,
        "source_feature_ids": sorted({str(row.get("feature_id")) for row in rows}),
        "source_row_count": len(rows),
        "level_without_secretion": without,
        "level_if_classically_secreted": classical,
        "secretion_class_read": False,
        "secretion_note": SECRETION_NOT_READ_NOTE,
        "level_rule": LEVEL_RULE,
        "rule_version": RULE_VERSION,
        "host_context": host_context,
        "references": family.dois,
    }
    if family.source == "domain":
        qualifiers["source_members"] = sorted({str((row.get("qualifiers") or {}).get("member")) for row in rows})
        qualifiers["locations"] = sorted(
            [int(row["q_start"]), int(row["q_end"])] for row in rows if row.get("q_start") is not None and row.get("q_end") is not None
        )
    qualifiers.update(hit.qualifiers)  # what the matching knows beyond the rows: the GPI proxy's reading and the sentence that says it is usable (T681)
    if family.source == "peptidase_family":
        best = rows[0]
        for key in ("subfamily", "merops_id", "family_name", "clan", "catalytic_type"):
            value = (best.get("qualifiers") or {}).get(key)
            if value is not None:
                qualifiers[f"source_{key}"] = value
        qualifiers["source_t_coverage"] = best.get("t_coverage")
    if cap_reasons:
        qualifiers["level_cap"] = cap_reasons
    if family.caveat:
        qualifiers["caveat"] = family.caveat
    return {
        "tool": TOOL,
        "tool_version": tool_version,
        "method": METHOD,
        "db_name": DB_NAME,
        "db_version": db_version,
        "feature_type": FEATURE_TYPE,
        "feature_id": family.id,
        "feature_label": family.name,
        "q_start": min(starts) if starts else None,
        "q_end": max(ends) if ends else None,
        "evidence_class": evidence_class(),
        "level_hint": without,
        "qualifiers": qualifiers,
    }
