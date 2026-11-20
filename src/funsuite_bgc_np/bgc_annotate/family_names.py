"""The names of the families a report cites (T791, ``docs/bgc_annotate.md`` §6.3; data dictionary §8.O).

A gene summary names a family by its id only (``GeneAnnotation.subclass``: a regulator's InterPro accession, a transporter's TCDB number, a P450's PANTHER
subfamily, a peptidase's MEROPS family, a CAZy family) and so does a BGC summary (``tf_families``, ``tc_families``). The name is in the evidence rows of the
run, and the server serves a gene's rows only where its summary cites them: a dashboard of 81 clusters would ask 81 times and still lack the name of a family
whose row nobody cites. This module reads the names once, after reconciliation, from **every row of the run** (cited or not) and from the package's list of
transcription-factor families, and writes one :class:`~funsuite_bgc_np.consolidation.models.FamilyNameEntry` for each family id the report names, the parent of
a subfamily and the six CAZy classes (``metadata.reconciliation.family_names``). It is pure: the runner hands it the summaries, the rows, the table that says
which feature type a class's subclass comes from and the list; it reads no file, runs no tool and asks no server.

What an entry holds is what a source recorded, nothing more. A regulator's name is its row's ``feature_label``, else the list's ``current_name``, else its
``name_user``. The list names valid accessions only since card T816, so a family of a run made with it is ``current``; a family that a row written before
names by an accession the list ``replaces`` (an InterPro accession the release no longer holds, e.g. IPR007087, which IPR013087 stands for) is ``deleted``,
with the release the list was checked against. A TCDB family's is the ``tc_family_name`` of any ``transporter_tc`` row that names the family (TCDB names no subfamily: a subfamily has no name,
only a ``parent``); a P450's PANTHER family's is the ``family_name`` of its ``cyp_clade`` row (InterProScan records no name of a PANTHER subfamily either); a
MEROPS family's is the row's ``family_name`` (``null`` as MEROPS' own scan library leaves it), with the catalytic type and clan the row records; no row records the
name of a CAZy family, so none is written. An id no source names has an entry with ``name: null``. Nothing is made up and nothing is read from the network.
The block is derived on every run and is never cached.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any, Protocol

from ..consolidation.models import FamilyNameEntry, FamilyNameKind, FamilyNamesRecord
from .cazy_families import CAZY_CLASS_NAMES, CAZY_CLASS_NAMES_SOURCE, class_of_family

#: The key of ``metadata.reconciliation`` that holds the record (BGC Annotate's report, and the dataset after the server's merge).
FAMILY_NAMES_SUMMARY_KEY = "family_names"

#: The feature type whose ``feature_id`` a class's subclass is (the class map's ``subclass_from``) -> the kind of family that id names.
KIND_OF_SUBCLASS_FEATURE: Mapping[str, FamilyNameKind] = {
    "tf_dbd_family": "tf_family",
    "transporter_tc": "tc_family",
    "cyp_clade": "panther_family",
    "peptidase_family": "merops_family",
    "cazy_family": "cazy_family",
}

#: The order the entries come in.
KIND_ORDER: tuple[FamilyNameKind, ...] = ("tf_family", "tc_family", "panther_family", "merops_family", "cazy_family", "cazy_class")

#: The ``source`` of a regulator's name that the package's list of transcription-factor families gave where no row did (the list is read by ``tf.load_tf_list``).
TF_LIST_SOURCE = "resources/tf/tf_domains.tsv"


class _Row(Protocol):
    evidence_id: str
    feature_type: str
    feature_id: str
    feature_label: str | None
    method: str
    db_version: str | None
    qualifiers: dict[str, Any]


class _TfEntry(Protocol):
    accession: str
    name: str
    status: str
    interpro_release: str
    #: The obsolete accession of the PI's workbook the entry stands for (card T816), empty for every other entry.
    replaces: str


#: The ``status`` of a family id that the list ``replaces``: InterPro no longer holds the accession (the web says "deleted from InterPro").
DELETED_STATUS = "deleted"


def _text(value: Any) -> str | None:
    """A recorded string, or ``None`` for an absent or blank one."""
    return value.strip() or None if isinstance(value, str) else None


def _natural(identifier: str) -> list[tuple[int, int, str]]:
    """Sort key that reads the numbers of an id as numbers (``1.A.4`` before ``1.A.11``, ``GT2`` before ``GT10``)."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.findall(r"\d+|\D+", identifier)]


def _first(rows: Iterable[_Row], *, wanted: Any = None) -> _Row | None:
    """The row of ``rows`` that ``wanted`` accepts with the smallest evidence id (the choice is the same on every run), or ``None``."""
    candidates = [row for row in rows if wanted is None or wanted(row)]
    return min(candidates, key=lambda row: row.evidence_id) if candidates else None


def build_family_names(
    genes: Iterable[Any],
    bgcs: Iterable[Any],
    rows: Iterable[_Row],
    subclass_feature_of_class: Mapping[str, str],
    tf_list: Iterable[_TfEntry],
) -> FamilyNamesRecord:
    """The record of ``metadata.reconciliation.family_names`` (module docstring).

    ``genes`` are the gene summaries (``protein_class``, ``subclass``, ``cazy_families``), ``bgcs`` the BGC summaries (``tf_families``, ``tc_families``), ``rows`` every evidence
    row of the run, ``subclass_feature_of_class`` the class map's ``subclass_from`` of each class that has one (class id -> feature type) and ``tf_list`` the
    entries of the package's list of transcription-factor families (``accession``, ``name``, ``status``, ``interpro_release``).
    """
    cited: dict[tuple[FamilyNameKind, str], None] = {}
    for gene in genes:
        protein_class, subclass = getattr(gene, "protein_class", None), getattr(gene, "subclass", None)
        kind = KIND_OF_SUBCLASS_FEATURE.get(subclass_feature_of_class.get(protein_class or "", ""))
        if kind is not None and subclass:
            cited[(kind, subclass)] = None
        for family in getattr(gene, "cazy_families", None) or ():  # T810: every CAZy family of a gene, the modules (CBM) too, whatever its class
            cited[("cazy_family", family)] = None
    for bgc in bgcs:
        for family in getattr(bgc, "tf_families", None) or ():
            cited[("tf_family", family)] = None
        for family in getattr(bgc, "tc_families", None) or ():
            cited[("tc_family", family)] = None

    by_id: dict[tuple[str, str], list[_Row]] = {}  # (feature type, feature id) -> the rows
    tc_by_family: dict[str, list[_Row]] = {}  # a TCDB family -> the rows that name it in their tc_family qualifier (a subfamily's row too)
    panther_by_family: dict[str, list[_Row]] = {}  # a PANTHER family -> the cyp_clade rows of it (a subfamily's row too)
    for row in rows:
        if row.feature_type not in KIND_OF_SUBCLASS_FEATURE:
            continue
        by_id.setdefault((row.feature_type, row.feature_id), []).append(row)
        if row.feature_type == "transporter_tc" and _text(row.qualifiers.get("tc_family")):
            tc_by_family.setdefault(str(row.qualifiers["tc_family"]), []).append(row)
        if row.feature_type == "cyp_clade" and _text(row.qualifiers.get("family")):
            panther_by_family.setdefault(str(row.qualifiers["family"]), []).append(row)
    tf_list = list(tf_list)
    tf_entries = {entry.accession: entry for entry in tf_list}
    # an obsolete accession -> the entry that replaces it (T816): a row written before the list was resolved names its family by the obsolete one
    tf_replaced = {replaced: entry for entry in tf_list if (replaced := _text(getattr(entry, "replaces", None))) is not None}

    entries: dict[tuple[str, str], FamilyNameEntry] = {}

    def add(entry: FamilyNameEntry) -> None:
        entries.setdefault((entry.kind, entry.id), entry)

    def tf_family(family: str) -> FamilyNameEntry:
        row = _first(by_id.get(("tf_dbd_family", family), ()), wanted=lambda r: _text(r.feature_label) is not None)
        listed = tf_entries.get(family)
        name = _text(row.feature_label) if row is not None else None
        source = row.method if row is not None else None
        if name is None and listed is not None and _text(listed.name):
            name, source = _text(listed.name), TF_LIST_SOURCE
        replaced_by = tf_replaced.get(family) if listed is None else None
        if replaced_by is not None:  # the list replaces this accession: InterPro no longer holds it; no name is taken from the entry that stands for it
            return FamilyNameEntry(
                id=family, kind="tf_family", name=name, source=source, release=_text(replaced_by.interpro_release), status=DELETED_STATUS
            )
        # what the list says of the accession itself, whichever source named it
        return FamilyNameEntry(
            id=family,
            kind="tf_family",
            name=name,
            source=source,
            release=_text(listed.interpro_release) if listed is not None else None,
            status=_text(listed.status) if listed is not None else None,
        )

    def tc_family(family: str) -> list[FamilyNameEntry]:
        own = _first(by_id.get(("transporter_tc", family), ()), wanted=lambda r: _text(r.qualifiers.get("tc_family")) is not None)
        parent = str(own.qualifiers["tc_family"]) if own is not None and str(own.qualifiers["tc_family"]) != family else None
        if parent is not None:  # a subfamily: TCDB names the family, not its subfamilies
            return [FamilyNameEntry(id=family, kind="tc_family", parent=parent), *tc_family(parent)]
        named = _first(tc_by_family.get(family, ()), wanted=lambda r: _text(r.qualifiers.get("tc_family_name")) is not None)
        return [
            FamilyNameEntry(
                id=family,
                kind="tc_family",
                name=_text(named.qualifiers["tc_family_name"]) if named is not None else None,
                source=named.method if named is not None else None,
                release=_text(named.db_version) if named is not None else None,
            )
        ]

    def panther_family(family: str) -> list[FamilyNameEntry]:
        own = _first(by_id.get(("cyp_clade", family), ()), wanted=lambda r: _text(r.qualifiers.get("family")) is not None)
        parent = str(own.qualifiers["family"]) if own is not None and str(own.qualifiers["family"]) != family else None
        if parent is not None:  # a subfamily: InterProScan records the name of its family only
            return [FamilyNameEntry(id=family, kind="panther_family", parent=parent), *panther_family(parent)]
        named = _first(panther_by_family.get(family, ()), wanted=lambda r: _text(r.qualifiers.get("family_name")) is not None)
        return [
            FamilyNameEntry(
                id=family,
                kind="panther_family",
                name=_text(named.qualifiers["family_name"]) if named is not None else None,
                source=named.method if named is not None else None,
                release=(_text(named.qualifiers.get("panther_release")) or _text(named.db_version)) if named is not None else None,
            )
        ]

    def merops_family(family: str) -> FamilyNameEntry:
        rows_of = by_id.get(("peptidase_family", family), ())
        named = _first(rows_of, wanted=lambda r: _text(r.qualifiers.get("family_name")) is not None)
        typed = _first(rows_of, wanted=lambda r: _text(r.qualifiers.get("catalytic_type")) is not None or _text(r.qualifiers.get("clan")) is not None)
        recorded = named or typed  # the row the entry's facts were read from
        return FamilyNameEntry(
            id=family,
            kind="merops_family",
            name=_text(named.qualifiers["family_name"]) if named is not None else None,
            source=recorded.method if recorded is not None else None,
            release=_text(recorded.db_version) if recorded is not None else None,
            catalytic_type=_text(typed.qualifiers.get("catalytic_type")) if typed is not None else None,
            clan=_text(typed.qualifiers.get("clan")) if typed is not None else None,
        )

    for kind, family in cited:
        if kind == "tf_family":
            add(tf_family(family))
        elif kind == "tc_family":
            for entry in tc_family(family):
                add(entry)
        elif kind == "panther_family":
            for entry in panther_family(family):
                add(entry)
        elif kind == "merops_family":
            add(merops_family(family))
        elif kind == "cazy_family":
            add(FamilyNameEntry(id=family, kind="cazy_family", parent=class_of_family(family)))
    for class_id, class_name in CAZY_CLASS_NAMES.items():
        add(FamilyNameEntry(id=class_id, kind="cazy_class", name=class_name, source=CAZY_CLASS_NAMES_SOURCE))

    class_order = list(CAZY_CLASS_NAMES)  # the six classes come in the order cazy.org lists them, not alphabetically
    ordered = sorted(
        entries.values(),
        key=lambda entry: (KIND_ORDER.index(entry.kind), [(0, class_order.index(entry.id), "")] if entry.kind == "cazy_class" else _natural(entry.id)),
    )
    return FamilyNamesRecord(families=ordered)
