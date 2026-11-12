"""BGC Annotate: the review flag ``structure_te_like`` of a dark gene whose structural neighbour is a transposon protein (T785, the user's decision of 2026-11-12, option A; spec ``docs/bgc_annotate.md`` §34, policy P2).

The opt-in annotator ``structure_search`` (:mod:`.structure_search`) gives a protein with no named family the label of its nearest *structural* neighbour: the units (Pfam family or clan, InterPro entry,
CATH or SCOP superfamily) of the winning hit's target and, since this card, the target's own name. Many of the labelled dark proteins of a Starship are retroelement proteins whose sequence carries no
transposon signature (reverse transcriptase, integrase catalytic core, Gag, Helitron helicase-like domains: 13.8 % of the labelled dark representatives of the study that chose the setting). The
user decided that this is shown, and shown as **a flag and nothing else**: a gene that has a structural neighbour listed here AND whose final role is ``unknown`` or ``unknown_conserved``
carries ``structure_te_like``. **The flag changes no role, class, level, reaction class, EC, conflict or name**: reconciliation sets it after the role and the name are decided, the naming code
(:mod:`.product_names`, :mod:`.naming`) never reads this module or its list, and the name a structural label gives a transposon protein (rung ``N6d``, "reverse transcriptase domain-containing
protein") is the name it would have without the flag (the user, 2026-11-12: "names are important even for transposon proteins").

**The list** is ``resources/structure_search/te_like_units.tsv`` (``curation_status: proposed``, the principal investigator signs it) plus the transposon Pfam families and InterPro entries
that were already signed for the TE classes (``resources/tf/te_domains.tsv``, ``te_signatures_added.tsv``, kind ``te_specific`` or ``te_fallback``), read through :func:`parse_rules`. Three kinds of row:

* ``te_specific``: the unit (``pf:``, ``ipf:``, ``isf:``, ``clan:``, ``cath:``, ``ssf:``) or the target-name pattern (a regular expression, case-insensitive) is specific to transposons and retroelements.
  **Only these fire.** An unsigned row fires too: the flag is a review aid that changes nothing, and unlike a naming table an unsigned row of this list is not inert (the table says so in its header);
* ``excluded``: judged and left out, matches nothing (the broad folds: RNase H-like, DNA/RNA polymerase, endonuclease/exonuclease/phosphatase, the CCHC superfamily and clan; **the tyrosine-recombinase units,
  the fold of the Starship captain**, which belong to ``starship_machinery``). An ``excluded`` unit also removes a ``te_specific`` unit that an imported table lists (the 18 phage-integrase Pfam families
  of ``te_domains.tsv``);
* ``veto``: a unit or a target name that is a *host* gene (telomerase reverse transcriptase): a hit whose target carries a vetoed unit or name fires nothing, by unit or by name.

A unit is read from the winning hit's whole target, not from the aligned region, so a unit is listed only when the whole protein that carries it is a transposon protein; a broad fold is not listed.
Since T788 (the user, 2026-11-12: "include these two CCHC knuckle and RNase H signatures in TE classes") the CCHC zinc knuckle (``pf:PF00098``, ``ipf:IPR001878``) and the RNase H domain (``pf:PF00075``, ``ipf:IPR002156``)
are ``te_fallback`` rows of ``te_signatures_added.tsv`` (they give the TE class only to a gene with no other class, a ranking that does not matter to a flag on a dark gene) and so units that fire here, with no row of the package table naming them; the broad superfamilies of the same folds and the bare words 'CCHC' and 'RNase H' in a
target's name stay ``excluded``. When two sources disagree about a unit the rule is one: an own ``excluded`` row removes a unit that a signed TE table lists (:attr:`TeLikeRules.overridden`), and an own ``te_specific`` row of
a unit that a TE table excludes is refused (:class:`TeLikeError`).
Pure: nothing here reads a row, a file or the network except :func:`load_rules` (the package's own two tables).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import resources
from typing import Any

from ..consolidation.models import heuristic_method

#: The flag this module's verdict is written as (a flag of the vocabulary, set by policy P2).
FLAG = "structure_te_like"
#: The label of the rule (recorded in the flag's reason).
METHOD = heuristic_method("structure-te-like")
#: The package table, under ``resources/``.
TABLE_PATH = ("structure_search", "te_like_units.tsv")
TABLE_NAME = "/".join(TABLE_PATH)
#: The two tables of the TE classes whose signed ``te_specific`` rows are read here too (``te_domains.tsv``: Pfam families; ``te_signatures_added.tsv``: Pfam families and InterPro entries).
TE_DOMAINS_PATH = ("tf", "te_domains.tsv")
TE_SIGNATURES_PATH = ("tf", "te_signatures_added.tsv")
COLUMNS = ("match", "key", "name", "kind", "basis", "curation_status", "reason")
MATCHES = ("unit", "name")
KINDS = ("te_specific", "excluded", "veto")
STATUSES = ("proposed", "confirmed")
#: The unit tags a structure label carries (``baktfold_labels``: ``pf`` Pfam family, ``ipf`` InterPro Family/Domain/Repeat, ``clan`` Pfam clan, ``cath``, ``ssf``, ``isf`` homologous superfamily).
UNIT_TAGS = ("pf", "ipf", "clan", "cath", "ssf", "isf")
#: Where an imported row comes from, in a match's ``basis``.
BASIS_TE_DOMAINS = "te_domains.tsv (confirmed)"
BASIS_TE_SIGNATURES = "te_signatures_added.tsv (confirmed)"
_VERSION_LINE = re.compile(r"^#\s*version:\s*(\S+)\s*$")


class TeLikeError(ValueError):
    """The list of transposon units breaks its layout (edited wrongly)."""


@dataclass(frozen=True)
class Entry:
    """One decision of the list: a unit or a name pattern, its kind, where it comes from and why."""

    match: str
    key: str
    name: str
    kind: str
    basis: str
    curation_status: str
    reason: str


@dataclass(frozen=True)
class TeLikeRules:
    """The parsed list: the units that fire, the units judged and left out, the vetoes and the name patterns."""

    version: str
    sha256: str
    #: Every row of the package table, in file order.
    entries: tuple[Entry, ...]
    #: ``{unit text: entry}`` of the units that fire (own and imported ``te_specific`` rows, less the excluded ones and the vetoed ones).
    units: Mapping[str, Entry]
    #: The imported ``te_specific`` units an own ``excluded`` row removed: ``{unit text: the excluding entry}``.
    overridden: Mapping[str, Entry]
    excluded_units: Mapping[str, Entry]
    veto_units: Mapping[str, Entry]
    name_patterns: tuple[tuple[re.Pattern[str], Entry], ...]
    name_vetoes: tuple[tuple[re.Pattern[str], Entry], ...]

    @property
    def curation_status(self) -> str:
        """``proposed`` while any row of the package table is not signed."""
        return "proposed" if any(entry.curation_status == "proposed" for entry in self.entries) else "confirmed"


@dataclass(frozen=True)
class UnitHit:
    """A listed unit a hit's target carries: the unit, its name (as the label table gave it) and the row of the list that fires it."""

    unit: str
    name: str
    entry: Entry


@dataclass(frozen=True)
class NameHit:
    """A name pattern the target's name matches."""

    target_name: str
    entry: Entry


@dataclass(frozen=True)
class RowCall:
    """What one ``structure_hit`` row says: the listed units and the name patterns it matches, or ``vetoed`` when its target is a host gene (nothing fires then)."""

    units: tuple[UnitHit, ...] = ()
    names: tuple[NameHit, ...] = ()
    vetoed_by: str | None = None

    def __bool__(self) -> bool:
        return self.vetoed_by is None and bool(self.units or self.names)


# ---------------------------------------------------------------------------------------------
# Reading the list
# ---------------------------------------------------------------------------------------------


def _unit_key(key: str, where: str) -> str:
    tag, _, value = key.partition(":")
    if tag not in UNIT_TAGS or not value or value != value.strip() or " " in value:
        raise TeLikeError(f"{where}: {key!r} is no unit (tag:value with the tag one of {list(UNIT_TAGS)})")
    return key


def _rows_of(text: str) -> tuple[str, list[list[str]]]:
    """The version and the cells of each data row of a package table: ``# `` lines are comments, ``# version: <v>`` states the version, the first other line is the header."""
    version = ""
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            found = _VERSION_LINE.match(line)
            if found:
                version = found.group(1)
            continue
        if line.strip():
            lines.append(line)
    if not lines or tuple(lines[0].split("\t")) != COLUMNS:
        raise TeLikeError(f"{TABLE_NAME}: the columns are {list(COLUMNS)}")
    return version, [line.split("\t") for line in lines[1:]]


def _imported_units(te_domains_text: str, te_signatures_text: str) -> dict[str, Entry]:
    """The signed ``te_specific`` rows of the two TE tables, as units: a Pfam accession is ``pf:`` and an InterPro entry ``ipf:`` (``isf:`` for a homologous superfamily). Both tables are
    parsed strictly by reconciliation before this is called; this reads accession, name, kind and entry type."""
    found: dict[str, Entry] = {}
    domains = list(csv.DictReader(io.StringIO(te_domains_text), delimiter="\t"))
    for row in domains:
        if row.get("curation_status") == "confirmed":
            unit = f"pf:{row['accession']}"
            found[unit] = Entry("unit", unit, row.get("description", ""), "te_specific", BASIS_TE_DOMAINS, "confirmed", "a Pfam family signed as a transposon, integrase or reverse-transcriptase family")
    for row in csv.DictReader(io.StringIO(te_signatures_text), delimiter="\t"):
        if row.get("kind") not in ("te_specific", "te_fallback") or row.get("curation_status") != "confirmed":  # te_fallback (T788): ranks below a functional class, a transposon signature all the same
            continue
        accession = row["accession"]
        if row.get("db") == "Pfam":
            tag = "pf"
        else:
            tag = "isf" if row.get("entry_type") == "Homologous_superfamily" else "ipf"
        unit = f"{tag}:{accession}"
        found[unit] = Entry("unit", unit, row.get("description", ""), "te_specific", BASIS_TE_SIGNATURES, "confirmed", row.get("reason", ""))
    return found


def imported_excluded(te_signatures_text: str) -> dict[str, Entry]:
    """The ``excluded`` rows of ``te_signatures_added.tsv`` (ambiguous signatures the user kept out of the TE class), as units."""
    found: dict[str, Entry] = {}
    for row in csv.DictReader(io.StringIO(te_signatures_text), delimiter="\t"):
        if row.get("kind") != "excluded":
            continue
        tag = "pf" if row.get("db") == "Pfam" else ("isf" if row.get("entry_type") == "Homologous_superfamily" else "ipf")
        unit = f"{tag}:{row['accession']}"
        found[unit] = Entry("unit", unit, row.get("description", ""), "excluded", BASIS_TE_SIGNATURES, "confirmed", row.get("reason", ""))
    return found


def parse_rules(table_text: str, te_domains_text: str, te_signatures_text: str) -> TeLikeRules:
    """The list as written, with the signed rows of the two TE tables. Raises :class:`TeLikeError` when the layout is wrong: the columns, a kind or status, a unit that is no unit, a pattern that
    does not compile, a key listed twice, an own ``te_specific`` row that an ``excluded`` or ``veto`` row also names, no ``# version:`` line."""
    version, cells = _rows_of(table_text)
    if not version:
        raise TeLikeError(f"{TABLE_NAME}: a '# version: <v>' line is required")
    entries: list[Entry] = []
    seen: set[tuple[str, str]] = set()
    for number, row in enumerate(cells, start=2):
        where = f"{TABLE_NAME} line {number}"
        if len(row) != len(COLUMNS):
            raise TeLikeError(f"{where}: {len(row)} cells, expected {len(COLUMNS)}")
        entry = Entry(*row)
        if entry.match not in MATCHES or entry.kind not in KINDS or entry.curation_status not in STATUSES:
            raise TeLikeError(f"{where}: match is one of {list(MATCHES)}, kind one of {list(KINDS)}, curation_status one of {list(STATUSES)}")
        if not entry.name or not entry.reason or not entry.basis:
            raise TeLikeError(f"{where}: a name, the basis and the reason are required")
        if entry.match == "unit":
            _unit_key(entry.key, where)
        else:
            try:
                re.compile(entry.key)
            except re.error as exc:
                raise TeLikeError(f"{where}: {entry.key!r} is no regular expression: {exc}") from exc
        if (entry.match, entry.key) in seen:
            raise TeLikeError(f"{where}: {entry.key!r} is listed twice")
        seen.add((entry.match, entry.key))
        entries.append(entry)

    own_units = {e.key: e for e in entries if e.match == "unit"}
    imported = _imported_units(te_domains_text, te_signatures_text)
    excluded = {**imported_excluded(te_signatures_text), **{k: e for k, e in own_units.items() if e.kind == "excluded"}}
    veto = {k: e for k, e in own_units.items() if e.kind == "veto"}
    own_specific = {k: e for k, e in own_units.items() if e.kind == "te_specific"}
    for unit in own_specific:
        if unit in excluded or unit in veto:
            raise TeLikeError(f"{TABLE_NAME}: {unit} is te_specific and also excluded or vetoed")
    overridden = {unit: excluded[unit] for unit in imported if unit in excluded}
    units = {unit: entry for unit, entry in {**imported, **own_specific}.items() if unit not in excluded and unit not in veto}
    patterns = tuple((re.compile(e.key, re.IGNORECASE), e) for e in entries if e.match == "name" and e.kind == "te_specific")
    name_vetoes = tuple((re.compile(e.key, re.IGNORECASE), e) for e in entries if e.match == "name" and e.kind == "veto")
    digest = hashlib.sha256()
    for part in (table_text, te_domains_text, te_signatures_text):
        digest.update(hashlib.sha256(part.encode("utf-8")).digest())
    return TeLikeRules(
        version=version,
        sha256=digest.hexdigest(),
        entries=tuple(entries),
        units=units,
        overridden=overridden,
        excluded_units=excluded,
        veto_units=veto,
        name_patterns=patterns,
        name_vetoes=name_vetoes,
    )


def package_text(*parts: str) -> str:
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in parts:  # chained: Traversable.joinpath takes several arguments only from Python 3.11
        node = node.joinpath(part)
    return node.read_bytes().decode("utf-8")


def load_rules() -> TeLikeRules:
    """The package's list, with the signed rows of the two TE tables."""
    return parse_rules(package_text(*TABLE_PATH), package_text(*TE_DOMAINS_PATH), package_text(*TE_SIGNATURES_PATH))


def empty_rules() -> TeLikeRules:
    """A list that fires nothing: the flag switched off (the A/B of the tests: the same reconciliation without the flag)."""
    return TeLikeRules(version="", sha256="", entries=(), units={}, overridden={}, excluded_units={}, veto_units={}, name_patterns=(), name_vetoes=())


# ---------------------------------------------------------------------------------------------
# The verdict
# ---------------------------------------------------------------------------------------------


def _units_of(qualifiers: Mapping[str, Any]) -> list[str]:
    """The units a ``structure_hit`` row's label carries (superfamily level first), as ``tag:value`` texts."""
    found: list[str] = []
    for key in ("superfamily_units", "family_units"):
        for unit in qualifiers.get(key) or ():
            if isinstance(unit, str) and unit not in found:
                found.append(unit)
    return found


def assess_row(rules: TeLikeRules, qualifiers: Mapping[str, Any]) -> RowCall:
    """The verdict of ONE ``structure_hit`` row (its qualifiers): the listed units its label carries and the name patterns its target's name (``target_name``, absent in a row written before the name
    was read: no name test) matches. A row whose label carries a vetoed unit, or whose target's name matches a veto, fires nothing (``vetoed_by`` says which)."""
    units = _units_of(qualifiers)
    target_name = str(qualifiers.get("target_name") or "")
    for unit in units:
        if unit in rules.veto_units:
            return RowCall(vetoed_by=unit)
    for pattern, entry in rules.name_vetoes:
        if target_name and pattern.search(target_name):
            return RowCall(vetoed_by=f"name {entry.key}")
    unit_names = qualifiers.get("unit_names") or {}
    hits = tuple(
        UnitHit(unit, str(unit_names.get(unit) or rules.units[unit].name or "").strip(), rules.units[unit]) for unit in units if unit in rules.units
    )
    names = tuple(NameHit(target_name, entry) for pattern, entry in rules.name_patterns if target_name and pattern.search(target_name))
    return RowCall(units=hits, names=names)


@dataclass(frozen=True)
class GeneCall:
    """The verdict on a gene: the ``(row index, call)`` of each of its ``structure_hit`` rows that fires."""

    rows: tuple[tuple[int, RowCall], ...]

    def __bool__(self) -> bool:
        return bool(self.rows)


def assess_gene(rules: TeLikeRules, qualifiers_of_rows: Sequence[Mapping[str, Any]]) -> GeneCall:
    return GeneCall(tuple((index, call) for index, qualifiers in enumerate(qualifiers_of_rows) if (call := assess_row(rules, qualifiers))))


def reason(call: GeneCall, targets: Sequence[str], rules: TeLikeRules) -> str:
    """The flag's reason: which structural neighbour fires it and why (the listed units with their names, the name pattern and the target's name), and that it changes nothing."""
    parts: list[str] = []
    for index, row_call in call.rows:
        what: list[str] = []
        if row_call.units:
            shown = ", ".join(f"{hit.unit} ({hit.name.strip()})" if hit.name.strip() else hit.unit for hit in row_call.units)
            what.append(f"carries the transposon-specific unit{'s' if len(row_call.units) > 1 else ''} {shown}")
        if row_call.names:
            hit = row_call.names[0]
            what.append(f"is named {hit.target_name!r}, which matches the transposon name pattern {hit.entry.key!r}")
        parts.append(f"the structural neighbour {targets[index]} " + " and ".join(what))
    return "; ".join(parts) + f" ({METHOD}, list {rules.version}, {rules.curation_status}); a review flag only: the gene's role, class, level and name are unchanged (P2)"


def fields_of(call: GeneCall) -> list[str]:
    """The unit texts and name patterns that fired, sorted (a test and the report's counts read them)."""
    found: set[str] = set()
    for _, row_call in call.rows:
        found.update(hit.unit for hit in row_call.units)
        found.update(f"name:{hit.entry.key}" for hit in row_call.names)
    return sorted(found)
