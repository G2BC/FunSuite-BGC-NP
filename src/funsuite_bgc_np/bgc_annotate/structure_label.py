"""BGC Annotate: the label a structure hit gives a protein, and the rule behind it (T287 split (b); ``docs/bgc_annotate.md`` §34).

The ``structure_search`` annotator (:mod:`.structure_search`) searches the 3Di strings ProstT5 predicts for a protein against four structure databases with Foldseek, through
Baktfold (:mod:`funsuite_bgc_np.baktfold`). A hit is a *name* of a target and a score; what the target IS (its Pfam family, its InterPro entry, its CATH or SCOP superfamily) is the
label table of :mod:`funsuite_bgc_np.baktfold_labels`. This module is the **pure** rule that turns the hits of one protein and the units of their targets into a label, ported
exactly from the study that chose it (``a11-study/scripts/p4_engine.py`` and ``p4_hits.py``, gate G4 of the T287 card, the user's decision of 2026-11-12, setting "S1B"):

* a hit is considered when its database is one of the four, its E-value is at most ``evalue``, its bit score at least ``min_bits`` and it covers at least ``min_coverage`` of the
  QUERY (of the TARGET for CATH, a domain database); a hit whose sequence identity is under ``guard_identity`` needs ``guard_bits`` bits or more (the guard filters a hit
  BEFORE the best informative hit is picked, so the next hit can win); hits of ANY other identity are considered;
* per query and database only the best ``hits_per_regime`` hits of identity under ``regime_identity`` and the best ``hits_per_regime`` at or above it are looked at (a device of
  the study, kept so that the rule is the measured one);
* an *informative* unit is one whose name does not say the family is unknown (:data:`LOW_INFORMATION`); the label is the informative units of the BEST (highest bit score) hit that has
  one of the level's tags, at **superfamily** level (``clan``, ``cath``, ``ssf``, ``isf``) and, as its own pick, at **family** level (``pf``, ``ipf``): the two levels were measured
  apart (precision 0.990 and 0.978) and each has its own winning hit;
* a protein under ``min_protein_length`` residues is never searched.

A unit is ``(tag, value)``: ``pf`` a Pfam family, ``ipf`` an InterPro Family, Domain or Repeat entry, ``clan`` a Pfam clan (or the family itself when it has none), ``cath`` a CATH
superfamily, ``ssf`` a SCOP superfamily of SUPERFAMILY and ``isf`` an InterPro homologous-superfamily entry. Nothing here reads a file or runs a program.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..baktfold_labels import FAMILY_TAGS, SUPERFAMILY_TAGS, UnitInfo

Unit = tuple[str, str]

#: The method label of the rule: the units are the label tables' (``funsuite-heuristic:baktfold-target-units``), the choice of the label is this rule's.
LABEL_METHOD_NAME = "structure-label"
#: The version of the rule: in the annotator's reading key, so a change re-reads every kept hit table.
RULE_VERSION = "1"

#: The study's test of an uninformative UNIT (``a11lib.LOWINFO``), applied to the unit's description: a Pfam family's ``<id> | <description>``, an InterPro entry's name.
LOW_INFORMATION = re.compile(r"\b(hypothetical|uncharacteri[sz]ed)\b|DUF\d|UPF\d|unknown function|domain of unknown", re.IGNORECASE)
#: The Phase 0 test of an uninformative InterProScan LABEL (``phase0/groups.py`` ``DUF_RE``): a label of a ``domain`` row matching it does not make a protein "named" (the ``dark`` scope).
DARK_UNINFORMATIVE = re.compile(r"DUF\d|unknown function|uncharacteri[sz]ed|^UNK\.", re.IGNORECASE)
#: The InterProScan members whose rows do not name a protein (COILS and MobiDB-lite, in the study's Phase 0), by the lower-case alphanumeric form of their name.
NON_NAMING_MEMBERS = frozenset({"coils", "mobidblite"})

LEVELS = ("superfamily", "family")
LEVEL_TAGS: dict[str, tuple[str, ...]] = {"superfamily": SUPERFAMILY_TAGS, "family": FAMILY_TAGS}
#: Foldseek reports a CATH hit against a domain database: its coverage is the TARGET's.
TARGET_COVERAGE_DATABASE = "cath"


@dataclass(frozen=True)
class Hit:
    """One Foldseek hit of a protein, numbers as Foldseek wrote them. ``db_index`` is the database's place in the settings' ``databases`` (the order the study concatenated them in)."""

    database: str
    db_index: int
    target: str
    bits: float
    evalue: float
    identity: float
    q_start: int
    q_end: int
    q_length: int
    t_start: int
    t_end: int
    t_length: int
    units: frozenset[Unit] = frozenset()
    informative: frozenset[Unit] = frozenset()

    @property
    def q_coverage(self) -> float:
        return (self.q_end - self.q_start + 1) / self.q_length

    @property
    def t_coverage(self) -> float:
        return (self.t_end - self.t_start + 1) / self.t_length


@dataclass(frozen=True)
class Pick:
    """The label of one level: the winning hit and the informative units of the level it carries (sorted)."""

    level: str
    hit: Hit
    units: tuple[Unit, ...]


@dataclass(frozen=True)
class Settings:
    """The numbers of ``TOOL_DEFAULTS["structure_search"]`` the rule reads."""

    databases: tuple[str, ...]
    evalue: float
    min_bits: float
    min_coverage: float
    guard_identity: float
    guard_bits: float
    regime_identity: float
    hits_per_regime: int
    min_protein_length: int

    @classmethod
    def from_defaults(cls, section: Mapping[str, Any]) -> Settings:
        return cls(
            databases=tuple(section["databases"]),
            evalue=float(section["evalue"]),
            min_bits=float(section["min_bits"]),
            min_coverage=float(section["min_coverage"]),
            guard_identity=float(section["guard_identity"]),
            guard_bits=float(section["guard_bits"]),
            regime_identity=float(section["regime_identity"]),
            hits_per_regime=int(section["hits_per_regime"]),
            min_protein_length=int(section["min_protein_length"]),
        )


# ---------------------------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------------------------


def unit_text(unit: Unit) -> str:
    """``("ipf", "IPR001128")`` as the table writes it, ``ipf:IPR001128``."""
    return f"{unit[0]}:{unit[1]}"


def parse_unit(text: str) -> Unit:
    tag, _, value = text.partition(":")
    return tag, value


def description_of(unit: Unit, info: Mapping[str, UnitInfo]) -> str:
    """What the study tested for an uninformative unit: a Pfam family's ``<id> | <description>`` (a clan that is a family with no clan, ``PF...``, is that family), an InterPro
    entry's name; a Pfam clan (``CL...``), a CATH and a SUPERFAMILY unit have none."""
    tag, value = unit
    if tag == "clan" and value.startswith("PF"):
        tag = "pf"
    if tag == "pf":
        found = info.get(unit_text(("pf", value)))
        return f"{found.short_name} | {found.name}" if found else ""
    if tag in ("ipf", "isf"):
        found = info.get(unit_text(unit))
        return found.name if found else ""
    return ""


def is_low_information(unit: Unit, info: Mapping[str, UnitInfo]) -> bool:
    return bool(LOW_INFORMATION.search(description_of(unit, info)))


def informative_units(units: Iterable[Unit], info: Mapping[str, UnitInfo]) -> frozenset[Unit]:
    return frozenset(unit for unit in units if not is_low_information(unit, info))


def unit_name(unit: Unit, info: Mapping[str, UnitInfo]) -> str:
    """The name ``units.tsv`` gives a unit: an InterPro entry's name, a Pfam family's description, a Pfam clan's name; a CATH unit's is the name of one domain and a SUPERFAMILY unit has none."""
    found = info.get(unit_text(unit))
    return found.name if found else ""


# ---------------------------------------------------------------------------------------------
# Hits
# ---------------------------------------------------------------------------------------------


def hit_from_row(database: str, db_index: int, cells: Sequence[str]) -> Hit:
    """A :class:`Hit` from a row of :data:`funsuite_bgc_np.baktfold.HIT_COLUMNS` (``query target bits fident evalue qstart qend qlen tstart tend tlen``), as :func:`funsuite_bgc_np.baktfold.read_hit_table` returns it."""
    return Hit(
        database=database,
        db_index=db_index,
        target=cells[1],
        bits=float(cells[2]),
        identity=float(cells[3]),
        evalue=float(cells[4]),
        q_start=int(cells[5]),
        q_end=int(cells[6]),
        q_length=int(cells[7]),
        t_start=int(cells[8]),
        t_end=int(cells[9]),
        t_length=int(cells[10]),
    )


def trim(hits: Sequence[Hit], settings: Settings) -> list[Hit]:
    """The hits of ONE query and ONE database the rule looks at: the best ``hits_per_regime`` of identity under ``regime_identity`` and the best ``hits_per_regime`` at or above it
    (the study's ``top_rows``). Ties in the bit score keep the hit whose target sorts first, so the result does not depend on the order Foldseek wrote them in."""
    close = sorted((h for h in hits if h.identity >= settings.regime_identity), key=lambda h: (-h.bits, h.target))
    remote = sorted((h for h in hits if h.identity < settings.regime_identity), key=lambda h: (-h.bits, h.target))
    return [*close[: settings.hits_per_regime], *remote[: settings.hits_per_regime]]


def arrange(hits: Iterable[Hit], settings: Settings) -> list[Hit]:
    """The trimmed hits of every database of one query in the order the rule walks them: decreasing bit score, a tie going to the earlier database, then to a close hit before a remote one
    (the study concatenated the databases in order, the close hits of a database first, and sorted stably by bit score), then to the target that sorts first."""
    return sorted(hits, key=lambda h: (-h.bits, h.db_index, 0 if h.identity >= settings.regime_identity else 1, h.target))


def with_units(hit: Hit, units: frozenset[Unit], info: Mapping[str, UnitInfo]) -> Hit:
    return replace(hit, units=units, informative=informative_units(units, info))


def passes(hit: Hit, settings: Settings) -> bool:
    """Whether the numbers of ``hit`` let it be a label's hit (before the question of its units)."""
    if hit.bits < settings.min_bits or hit.evalue > settings.evalue:
        return False
    if (hit.t_coverage if hit.database == TARGET_COVERAGE_DATABASE else hit.q_coverage) < settings.min_coverage:
        return False
    return not (hit.identity < settings.guard_identity and hit.bits < settings.guard_bits)


def pick(arranged: Sequence[Hit], level: str, settings: Settings) -> Pick | None:
    """The label of ``level`` from the hits of one query (:func:`arrange`'s order, units set): the first hit that passes (:func:`passes`) and has an informative unit of the level's
    tags gives its informative units of those tags; ``None`` when no hit does. The walk stops at the first hit under ``min_bits``."""
    tags = LEVEL_TAGS[level]
    for hit in arranged:
        if hit.bits < settings.min_bits:
            break
        if not passes(hit, settings):
            continue
        units = sorted(unit for unit in hit.informative if unit[0] in tags)
        if units:
            return Pick(level, hit, tuple(units))
    return None


# ---------------------------------------------------------------------------------------------
# The dark pool (the ``dark`` scope)
# ---------------------------------------------------------------------------------------------


def names_a_protein(rows: Sequence[Mapping[str, Any]]) -> bool:
    """Whether the ``domain`` rows of ``interproscan_ingest`` name the protein, as Phase 0 of the study decided for a dark one (``groups.py pool``): a row of a member other than COILS
    and MobiDB-lite whose InterPro description or signature label is informative (not matching :data:`DARK_UNINFORMATIVE`) names it, integrated in an InterPro entry or not."""
    for row in rows:
        if row.get("feature_type") != "domain":
            continue
        qualifiers = row.get("qualifiers") or {}
        member = re.sub(r"[^a-z0-9]", "", str(qualifiers.get("member") or row.get("db_name") or "").lower())
        if member in NON_NAMING_MEMBERS:
            continue
        for label in (qualifiers.get("interpro_description") or "", row.get("feature_label") or ""):
            if label and not DARK_UNINFORMATIVE.search(str(label)):
                return True
    return False


# ---------------------------------------------------------------------------------------------
# The name a label can give (rung N6d of policy P18)
# ---------------------------------------------------------------------------------------------

#: The tags that can name a protein at each level, in the order they are tried: the InterPro entry before the Pfam family (the entry's name is the curated one); a superfamily is named by its
#: InterPro homologous-superfamily entry, else by a Pfam clan. A CATH and a SUPERFAMILY unit name nothing (a CATH name is one domain's, a SUPERFAMILY unit has none).
NAMING_TAGS: dict[str, tuple[str, ...]] = {"family": ("ipf", "pf"), "superfamily": ("isf", "clan")}


def naming_candidates(level: str, units: Iterable[Unit]) -> list[Unit]:
    """The units of ``level`` that can name a protein, in the order they are tried: by tag (:data:`NAMING_TAGS`), then by accession. A Pfam clan that is only a family with no clan (``PF...``) is not a clan and
    is left out."""
    order = {tag: index for index, tag in enumerate(NAMING_TAGS[level])}
    return sorted(
        (unit for unit in set(units) if unit[0] in order and not (unit[0] == "clan" and unit[1].startswith("PF"))),
        key=lambda unit: (order[unit[0]], unit[1]),
    )
