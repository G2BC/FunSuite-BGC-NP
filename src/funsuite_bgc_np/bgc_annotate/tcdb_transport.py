"""Which TCDB calls count as transport (T539, the user's decision of 2026-10-29; spec ``docs/bgc_annotate.md`` §21 items 10 and 11, §6.2 P7).

The ``tcdb`` annotator (:mod:`.tcdb`) writes a ``transporter_tc`` row for the TC family of DIAMOND's best hit, whatever the family
does. TCDB lists much that is no solute transport system: toxins, the nuclear pore, the respiratory complexes, group translocators,
electron carriers, the machinery that moves or inserts proteins and RNA, and entries that fuse a transport module to an enzyme (a
cytochrome P450 in the entry 2.A.57.3.3|OXN28687, short-chain dehydrogenases in the Ayr1 family 1.A.115). T538 measured it: at the calibrated floors 540
of 5,290 reviewed fungal proteins with an experimentally evidenced non-transport function get a TC family of a transport class, and
no floor removes them.

**The decision** (A): *a TCDB call counts as transport only for the solute-transport subclasses 1.A, 1.B, 2.A and 3.A*, minus a named
list of families and TCDB entries (proteins) that hold enzymes or machinery. The rows of everything else stay evidence (they remain
``transporter_tc`` rows, with their level), and give no transport class and no transport vote. This module is the ONE place that
answers "does this TCDB row count as a transport vote": :meth:`TransportRules.verdict`. Reconciliation
(:mod:`.reconcile`) asks it once per protein and writes the answer on its own view of each row as the qualifiers
``tcdb_transport_vote`` (a boolean), ``tcdb_transport_basis`` and, when the row does not vote, ``tcdb_transport_reason``; the class
map's transport classes, P7's mismatch check, caps and transport gate and the BGC summary's TC families read those, never a TC class
of their own. The evidence rows themselves are unchanged, so the list changes with no new search.

**The data** is ``resources/tcdb/transport_calls.yaml`` (``curation_status: proposed``: the principal investigator reviews it), written
by ``tests/benchmark/tcdb_transport_calls.py`` from T538's gold set and hold-out, with the measurement of each entry. Its sha256 is part
of the reconciliation version. ``resources/tcdb/transport_call_calibration.json`` is the record of the measurement (the gold set's
numbers before and after, the units the rule looked at, the cross-validation, the identity waiver's grid, the Af293 effect); a unit
test keeps the data equal to what :func:`choose_exclusions` chooses on the record, and the waiver's constants in
``TOOL_DEFAULTS["bgc_annotate"]`` equal to :func:`choose_waiver`'s choice.

**The rule for putting a unit on the list** (:func:`choose_exclusions`; the threshold is stated and measured). A *unit* is a TCDB
entry (the protein DIAMOND's best hit names: ``2.A.57.3.3|OXN28687``, TCDB's own ``ref_id``; a system of several proteins can hold a real
permease and the oxidase it works with) or a TCDB family (``1.A.115``) of a solute subclass. Among the held-out
gold proteins a unit's best-hit calls cover, ``false`` are the gold negatives (reviewed fungal proteins with an experimentally
evidenced non-transport function) and ``real`` the transporters (the gold positives and the target clade's curated transporters).
A unit is listed when ``false >= LIST_MIN_FALSE_CALLS`` and ``false / (false + real) >= LIST_MIN_FALSE_SHARE``; a *family* only when
its false calls come from at least ``LIST_FAMILY_MIN_SYSTEMS`` of its TCDB systems (the family itself holds the enzymes), else the
entries alone (one fusion entry of a family of real transporters: the family of ENT nucleoside transporters stays). Families whose TCDB
name says they move, insert or sort proteins or RNA (the machinery of T538's gold set) are listed by that name, and so are the
families whose TCDB entries are named as enzymes (:func:`enzyme_named_family`: at least ``ENZYME_NAMED_MIN_SHARE`` of the entries' names
end an enzyme name and at most ``ENZYME_NAMED_MAX_TRANSPORT_SHARE`` say transport; TCDB's own tables, independent of the gold set: it
lists a family such as 2.A.127, the "Enterobacterial Cardiolipin Transporter" family of phosphatases and LTA synthases, that no gold
protein happens to call). The record keeps the rule's cross-validation (the list derived without a fold and applied to it) and the effect
of other thresholds.

**ConTP** (the user's decision of 2026-10-29, after T540): a ConTP call votes through the same data, by its nearest TC prototype
(:meth:`TransportRules.prototype_verdict`): only a prototype of the solute subclasses that is not on the list, so a prototype of 4.C, 1.I or 3.D casts no vote
and one data source serves both votes.

**The waiver** (B, ``TOOL_DEFAULTS["bgc_annotate"]["tcdb_family_coverage_waiver_min_identity"]``) is the annotator's
(:func:`.tcdb.levels_reached`): a best hit at an identity of at least X gets its TC family whatever its coverages. X is chosen by
:func:`choose_waiver`: *do not miss a transporter* first, then precision.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

from ..consolidation.models import heuristic_method

#: ``method`` of the data and the record: a FunSuite measurement over DIAMOND's hits to TCDB.
METHOD = heuristic_method("tcdb-transport-calls")
RULES_FILE = ("tcdb", "transport_calls.yaml")
RECORD_FILE = ("tcdb", "transport_call_calibration.json")
RULES_FORMAT = "1"
RECORD_FORMAT = "1"

#: The feature type of ConTP's rows (T540); a ``called`` row is judged by its nearest TC prototype (:meth:`TransportRules.prototype_verdict`).
CONTP_FEATURE_TYPE = "transporter_contp"
#: The qualifiers reconciliation writes on its view of a ``transporter_tc`` row, and of a called ``transporter_contp`` row (the evidence row is unchanged).
#: The qualifier of the row's own, written by the ``tcdb`` annotator when the identity waiver of the coverage floors gave it its TC family.
WAIVED_QUALIFIER = "family_floors_waived"
VOTE_QUALIFIER = "tcdb_transport_vote"
BASIS_QUALIFIER = "tcdb_transport_basis"
REASON_QUALIFIER = "tcdb_transport_reason"

#: The bases a verdict states (``TransportVerdict.basis``).
SOLUTE_SUBCLASS = "solute_subclass"
PUTATIVE_CLASS = "putative_class"
EXCLUDED_ENTRY = "excluded_entry"
EXCLUDED_FAMILY = "excluded_family"
SUBCLASS_NOT_SOLUTE = "subclass_not_solute"
CLASS_NOT_TRANSPORT = "class_not_transport"
BASES = (SOLUTE_SUBCLASS, PUTATIVE_CLASS, EXCLUDED_ENTRY, EXCLUDED_FAMILY, SUBCLASS_NOT_SOLUTE, CLASS_NOT_TRANSPORT)
#: How an entry of the list got there.
BASIS_FALSE_CALLS = "false_calls"
BASIS_MACHINERY = "machinery_name"
BASIS_ENZYME_NAMED = "enzyme_named_entries"
BASES_LISTED = (BASIS_FALSE_CALLS, BASIS_MACHINERY, BASIS_ENZYME_NAMED)

#: The threshold for putting a unit on the list (see the module docstring). Stated, and measured: the record's ``threshold_sensitivity``.
LIST_MIN_FALSE_CALLS = 5
LIST_MIN_FALSE_SHARE = 0.75
LIST_FAMILY_MIN_SYSTEMS = 2
#: The rule for a family whose TCDB entries are named as enzymes: at least this share of its entries have a name that ends an enzyme name
#: (``-ase``, ``synthase``, ``synthetase``) and no word of transport, at most this share have a name that says transport, and it has at least this
#: many entries. Read from TCDB's own tables (``tcdb.refs.tsv``), never from the gold set.
ENZYME_NAMED_MIN_SHARE = 0.5
ENZYME_NAMED_MAX_TRANSPORT_SHARE = 0.10
ENZYME_NAMED_MIN_ENTRIES = 5
TRANSPORT_WORDS = re.compile(
    r"transport|permease|channel|carrier|exchanger|pump|efflux|influx|symport|antiport|uniport|translocase|translocator|porin|importer|exporter|"
    r"facilitator|\bABC\b|\bMFS\b|ATPase|flippase|scramblase|uptake|ionophore|pore|nucleoside",
    re.IGNORECASE,
)
ENZYME_WORDS = re.compile(r"ase\b|synthase|synthetase", re.IGNORECASE)
#: The identity waiver's rule: a point is eligible when its end-to-end precision is within this of the precision without the waiver
#: (T538's ``PRECISION_TIE``), and the waiver is on only when an eligible point calls more transporters than no waiver.
WAIVER_PRECISION_TIE = 0.005
WAIVER_IDENTITY_GRID = (0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.70, 0.80)


class TransportRulesError(ValueError):
    """The transport-call data or its record break their layout (a maintainer script wrote them wrongly, or they were edited by hand)."""


# --------------------------------------------------------------------------- the rule for the list and for the waiver


def unit_listed(false_calls: int, real_calls: int, min_false: int = LIST_MIN_FALSE_CALLS, min_share: float = LIST_MIN_FALSE_SHARE) -> bool:
    """Whether a unit with these gold calls is put on the list (the rule of the module docstring, without the family condition)."""
    total = false_calls + real_calls
    return false_calls >= min_false and total > 0 and false_calls / total >= min_share - 1e-12


def entry_name_kind(name: str | None) -> str:
    """How a TCDB entry's name reads: ``transport`` (a word of transport), ``enzyme`` (it ends an enzyme name and says no transport) or ``other``."""
    text = name or ""
    if TRANSPORT_WORDS.search(text):
        return "transport"
    return "enzyme" if ENZYME_WORDS.search(text) else "other"


def enzyme_named_family(entries: int, transport_named: int, enzyme_named: int) -> bool:
    """Whether a family with this many entries, of which this many are named for transport and this many as enzymes, is a family whose TCDB
    entries are enzymes (the rule of the module docstring)."""
    return (
        entries >= ENZYME_NAMED_MIN_ENTRIES
        and enzyme_named / entries >= ENZYME_NAMED_MIN_SHARE - 1e-12
        and transport_named / entries <= ENZYME_NAMED_MAX_TRANSPORT_SHARE + 1e-12
    )


def choose_exclusions(
    units: Sequence[Mapping[str, Any]],
    machinery: Collection[str] = (),
    min_false: int = LIST_MIN_FALSE_CALLS,
    min_share: float = LIST_MIN_FALSE_SHARE,
    family_min_systems: int = LIST_FAMILY_MIN_SYSTEMS,
) -> list[tuple[str, str]]:
    """The ``(scope, id)`` of the units the rule lists, from the record's unit table (each ``{scope: "family"|"entry", id, family,
    false, real, systems_with_false_calls}``), sorted: a family that meets the rule with false calls in at least
    :data:`LIST_FAMILY_MIN_SYSTEMS` of its systems; else each entry of it that meets the rule on its own. ``machinery`` are the
    families already listed by their TCDB name (and so left out here, with their entries)."""
    skip = {str(f) for f in machinery}
    families = {
        str(u["id"])
        for u in units
        if u["scope"] == "family"
        and str(u["id"]) not in skip
        and unit_listed(u["false"], u["real"], min_false, min_share)
        and u["systems_with_false_calls"] >= family_min_systems
    }
    chosen = {("family", fam) for fam in families}
    chosen |= {
        ("entry", str(u["id"]))
        for u in units
        if u["scope"] == "entry" and str(u["family"]) not in families | skip and unit_listed(u["false"], u["real"], min_false, min_share)
    }
    return sorted(chosen)


@dataclass(frozen=True)
class WaiverPoint:
    """A point of the waiver's grid as the rule reads it: the identity, and the end-to-end counts of the proteins it calls."""

    identity: float | None  # None: no waiver
    true_calls: int  # gold transporters with a transmembrane helix called
    false_calls: int  # gold negatives with a transmembrane helix called

    @property
    def precision(self) -> float:
        n = self.true_calls + self.false_calls
        return 1.0 if n == 0 else self.true_calls / n


def choose_waiver(points: Sequence[WaiverPoint]) -> float | None:
    """The identity the rule chooses, or ``None`` (no waiver): among the points whose end-to-end precision is within
    :data:`WAIVER_PRECISION_TIE` of the precision without the waiver, the one that calls the most transporters (do not miss one), then
    the highest identity; ``None`` when no such point calls more transporters than no waiver."""
    base = next(p for p in points if p.identity is None)
    eligible = [p for p in points if p.identity is not None and p.precision >= base.precision - WAIVER_PRECISION_TIE - 1e-12 and p.true_calls > base.true_calls]
    if not eligible:
        return None
    return max(eligible, key=lambda p: (p.true_calls, p.identity or 0.0)).identity


# --------------------------------------------------------------------------- the data


@dataclass(frozen=True)
class Exclusion:
    """One entry of the list: a TCDB family or protein that gives no transport vote, with its reason and what was measured."""

    scope: str  # "family" | "entry" (a TCDB protein, its ref_id: "<TC number>|<accession>")
    id: str
    name: str | None
    basis: str  # BASIS_FALSE_CALLS | BASIS_MACHINERY
    reason: str
    measured: Mapping[str, Any]


@dataclass(frozen=True)
class TransportVerdict:
    """Whether one TCDB row counts as a transport vote, and why."""

    vote: bool
    basis: str
    reason: str | None = None  # why it does not vote (``None`` when it does)


@dataclass(frozen=True)
class TransportRules:
    """The transport-call data as reconciliation reads it."""

    version: str
    curation_status: str
    transport_classes: tuple[str, ...]
    solute_subclasses: tuple[str, ...]
    putative_classes: tuple[str, ...]
    exclusions: tuple[Exclusion, ...]
    sha256: str
    document: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_entries", {e.id: e for e in self.exclusions if e.scope == "entry"})
        object.__setattr__(self, "_families", {e.id: e for e in self.exclusions if e.scope == "family"})

    def verdict_of(self, tc_class: str | None, subclass: str | None, family: str | None, ref_id: str | None, subclass_name: str | None = None) -> TransportVerdict:
        """The verdict for a TCDB hit of this class (``2``), subclass (``2.A``), family (``2.A.1``) and entry (``2.A.1.3.68|Q9XYZ1``)."""
        tc_class = None if tc_class is None else str(tc_class)
        if tc_class not in set(self.transport_classes) | set(self.putative_classes):
            return TransportVerdict(False, CLASS_NOT_TRANSPORT, f"TCDB class {tc_class} is no transport class (an accessory factor or not a transport system)")
        entry = self._entries.get(str(ref_id))  # type: ignore[attr-defined]
        if entry is not None:
            return TransportVerdict(False, EXCLUDED_ENTRY, f"TCDB entry {ref_id} is on the list of entries that hold an enzyme or machinery: {entry.reason}")
        family_entry = self._families.get(str(family))  # type: ignore[attr-defined]
        if family_entry is not None:
            return TransportVerdict(False, EXCLUDED_FAMILY, f"TCDB family {family} is on the list of families that hold enzymes or machinery: {family_entry.reason}")
        if tc_class in self.putative_classes:
            return TransportVerdict(True, PUTATIVE_CLASS)
        if subclass in self.solute_subclasses:
            return TransportVerdict(True, SOLUTE_SUBCLASS)
        label = f"TCDB subclass {subclass}" + (f" ({subclass_name})" if subclass_name else "")
        return TransportVerdict(False, SUBCLASS_NOT_SOLUTE, f"{label} names no solute transport system (only {', '.join(self.solute_subclasses)} do)")

    def verdict(self, qualifiers: Mapping[str, Any]) -> TransportVerdict:
        """The verdict for a ``transporter_tc`` row, from its qualifiers (``tc_class``, ``tc_subclass``, ``tc_family`` and ``ref_id``: the
        best hit's TC number and the TCDB protein it names, the same on the family and the subfamily row)."""
        tc_class, subclass, family, ref_id = (qualifiers.get(key) for key in ("tc_class", "tc_subclass", "tc_family", "ref_id"))
        tc_id = qualifiers.get("tc_id")
        if ref_id is None and tc_id and qualifiers.get("accession"):
            ref_id = f"{tc_id}|{qualifiers['accession']}"
        if family is None and tc_id:
            family = ".".join(str(tc_id).split(".")[:3])
        if subclass is None and family:
            subclass = ".".join(str(family).split(".")[:2])
        return self.verdict_of(tc_class, subclass, family, ref_id, qualifiers.get("tc_subclass_name"))

    def prototype_verdict(self, feature_id: str) -> TransportVerdict:
        """The verdict for a TC *prototype* ConTP names (``feature_id`` its TC number, ``2.A.1.2``): the same data as a TCDB row, by the prototype's class,
        subclass and family; a prototype is an entry of the list only when its id is one (``<TC number>|<accession>``), which a ConTP prototype never is."""
        number = str(feature_id).split("|")[0]
        parts = number.split(".")
        family = ".".join(parts[:3]) if len(parts) >= 3 else None
        subclass = ".".join(parts[:2]) if len(parts) >= 2 else None
        return self.verdict_of(parts[0], subclass, family, str(feature_id) if "|" in str(feature_id) else None)

    def prototype_qualifiers_for(self, feature_id: str, qualifiers: Mapping[str, Any]) -> dict[str, Any]:
        """``qualifiers`` of a ConTP row and the vote, its basis and reason (as :meth:`qualifiers_for` adds to a TCDB row)."""
        verdict = self.prototype_verdict(feature_id)
        extra: dict[str, Any] = {VOTE_QUALIFIER: verdict.vote, BASIS_QUALIFIER: verdict.basis}
        if verdict.reason:
            extra[REASON_QUALIFIER] = verdict.reason
        return {**qualifiers, **extra}

    def qualifiers_for(self, qualifiers: Mapping[str, Any]) -> dict[str, Any]:
        """``qualifiers`` and what reconciliation adds to its view of a ``transporter_tc`` row: the vote, its basis and, without a vote, the reason."""
        verdict = self.verdict(qualifiers)
        extra: dict[str, Any] = {VOTE_QUALIFIER: verdict.vote, BASIS_QUALIFIER: verdict.basis}
        if verdict.reason:
            extra[REASON_QUALIFIER] = verdict.reason
        return {**qualifiers, **extra}


def parse_rules(raw: bytes | str) -> TransportRules:
    """The data as written. Raises :class:`TransportRulesError` when the layout is wrong."""
    import yaml  # PyYAML is a base dependency; imported here so importing the module reads nothing

    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    try:
        document = yaml.safe_load(data.decode("utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise TransportRulesError(f"the TCDB transport calls are not YAML: {exc}") from exc
    if not isinstance(document, dict) or str(document.get("format")) != RULES_FORMAT or document.get("method") != METHOD:
        raise TransportRulesError(f"the TCDB transport calls are not format {RULES_FORMAT} with method {METHOD}")
    for key in ("transport_classes", "solute_subclasses", "putative_classes"):
        value = document.get(key)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value) or (key != "putative_classes" and not value):
            raise TransportRulesError(f"the TCDB transport calls' {key} is a list of strings")
    classes = set(document["transport_classes"])
    if any(sub.split(".")[0] not in classes for sub in document["solute_subclasses"]):
        raise TransportRulesError("a solute subclass is not in a transport class")
    if set(document["putative_classes"]) & classes:
        raise TransportRulesError("a putative class is also a transport class")
    exclusions = []
    for index, entry in enumerate(document.get("excluded") or ()):
        where = f"excluded[{index}]"
        if not isinstance(entry, dict) or entry.get("scope") not in ("family", "entry") or not isinstance(entry.get("id"), str):
            raise TransportRulesError(f"{where} has a scope (family or entry) and an id")
        if entry.get("basis") not in BASES_LISTED or not str(entry.get("reason") or "").strip():
            raise TransportRulesError(f"{where} has a basis ({', '.join(BASES_LISTED)}) and a reason")
        number, _bar, accession = entry["id"].partition("|")
        parts = number.split(".")
        if len(parts) != (3 if entry["scope"] == "family" else 5) or (entry["scope"] == "family") == bool(accession) or parts[0] not in classes | set(document["putative_classes"]):
            raise TransportRulesError(f"{where}: {entry['id']} is not a TC {'family number' if entry['scope'] == 'family' else '<TC number>|<accession> entry'} of a transport class")
        exclusions.append(
            Exclusion(entry["scope"], entry["id"], entry.get("name"), entry["basis"], str(entry["reason"]).strip(), dict(entry.get("measured") or {}))
        )
    ids = [(e.scope, e.id) for e in exclusions]
    if len(ids) != len(set(ids)):
        raise TransportRulesError("an entry of the list is repeated")
    return TransportRules(
        version=str(document.get("version")),
        curation_status=str(document.get("curation_status")),
        transport_classes=tuple(document["transport_classes"]),
        solute_subclasses=tuple(document["solute_subclasses"]),
        putative_classes=tuple(document["putative_classes"]),
        exclusions=tuple(exclusions),
        sha256=hashlib.sha256(data).hexdigest(),
        document=document,
    )


def _resource(parts: tuple[str, ...]) -> bytes | None:
    node = resources.files("funsuite_bgc_np").joinpath("resources")
    for part in parts:  # chained: Traversable.joinpath takes several arguments only from Python 3.11
        node = node.joinpath(part)
    return node.read_bytes() if node.is_file() else None


def rules_bytes() -> bytes:
    """The package's transport-call data as written. A missing file is an error: reconciliation needs it."""
    data = _resource(RULES_FILE)
    if data is None:
        raise TransportRulesError(f"the package has no resources/{'/'.join(RULES_FILE)}")
    return data


def load_rules() -> TransportRules:
    """The package's transport-call data, parsed."""
    return parse_rules(rules_bytes())


# --------------------------------------------------------------------------- the record


def parse_record(raw: bytes | str) -> dict[str, Any]:
    """The record as written (a mapping). Raises :class:`TransportRulesError` when the layout is wrong."""
    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise TransportRulesError(f"the TCDB transport-call record is not JSON: {exc}") from exc
    if not isinstance(record, dict) or record.get("format") != RECORD_FORMAT or record.get("method") != METHOD:
        raise TransportRulesError(f"the TCDB transport-call record is not format {RECORD_FORMAT} with method {METHOD}")
    for key in ("gold", "units", "machinery_families", "enzyme_named_families", "waiver", "evaluation", "cross_validation"):
        if key not in record:
            raise TransportRulesError(f"the TCDB transport-call record has no {key}")
    return record


def record_bytes() -> bytes | None:
    """The package's record as written, or ``None`` when there is none."""
    return _resource(RECORD_FILE)


def waiver_points(record: Mapping[str, Any]) -> list[WaiverPoint]:
    """The waiver grid of a record as the rule reads it (no waiver first)."""
    grid = record["waiver"]["grid"]
    return [WaiverPoint(p["identity"], int(p["counts"]["tp_tm"]), int(p["counts"]["fp_tm"])) for p in grid]


def record_problems(record: Mapping[str, Any], rules: TransportRules) -> list[str]:
    """What is inconsistent between the record and the data (empty: nothing): the list is the rule's choice on the record's units
    (machinery entries aside) and the machinery entries are the record's machinery families."""
    problems: list[str] = []
    machinery_ids = [str(f["family"]) for f in record["machinery_families"]]
    enzyme_ids = sorted(
        str(f["family"]) for f in record["enzyme_named_families"] if enzyme_named_family(f["entries"], f["transport_named"], f["enzyme_named"]) and str(f["family"]) not in machinery_ids
    )
    chosen = set(choose_exclusions(record["units"], [*machinery_ids, *enzyme_ids]))
    listed = {(e.scope, e.id) for e in rules.exclusions if e.basis == BASIS_FALSE_CALLS}
    if chosen != listed:
        problems.append(f"the rule lists {sorted(chosen - listed)} that the data lacks and the data lists {sorted(listed - chosen)} that the rule does not")
    machinery = {("family", fam) for fam in machinery_ids}
    named = {(e.scope, e.id) for e in rules.exclusions if e.basis == BASIS_MACHINERY}
    if machinery != named:
        problems.append(f"the data's machinery families differ from the record's: {sorted(machinery ^ named)}")
    enzymes = {("family", fam) for fam in enzyme_ids}
    enzyme_listed = {(e.scope, e.id) for e in rules.exclusions if e.basis == BASIS_ENZYME_NAMED}
    if enzymes != enzyme_listed:
        problems.append(f"the data's families of enzyme-named entries differ from the rule's on the record: {sorted(enzymes ^ enzyme_listed)}")
    if tuple(record["rule"]["solute_subclasses"]) != rules.solute_subclasses:
        problems.append("the record's solute subclasses are not the data's")
    return problems
