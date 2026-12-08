"""A protein class for an E1 reference the evidence gives none for (T534, board decision 56 Q2; ``docs/bgc_annotate.md`` §6.2 P1).

A gene whose strongest evidence is a characterized reference (E1) can have no protein class: the class map names a family by the Pfam,
InterPro or antiSMASH identifiers of its rows, and a reference to an enzyme of a family the map has no class for (the gliotoxin
thioredoxin reductase GliT, the scytalone dehydratase Arp1, the trypacidin enzymes TpcI, TpcK and TpcL ...) leaves the gene at level E1 with
the role ``unknown_conserved``. P1 may name its class from the reference, by two routes, in this order, and only for a gene with no class
of its own:

1. **The reference's EC number.** A class names the EC numbers that *define* it (``ec_defines`` of the class map: the EC group whose
   IUBMB name is the protein class itself, ``2.1.1.`` methyltransferases, ``2.4.`` glycosyltransferases, ``3.4.`` peptidases ...; it is
   not ``ec_prefixes``, the allow-list of the class-consistency check, which lists ``3.`` for the alpha/beta-hydrolase class and
   ``4.2.3.`` for the terpene cyclase and would give every hydrolase and every C-O lyase those classes). The ECs are the reference's ECs
   that transfer (a shown activity, ``ec_transferable``), as the ENZYME release normalised them (T489); each EC maps to the class with
   the longest defining prefix that opens it, and the reference gives a class only when all its ECs that map at all agree.
2. **A signed row of** ``resources/refhits/reference_name_to_class.tsv``, the project's table of Swiss-Prot Fungi entries
   and their protein class. A row is ``proposed`` (a seed, from the entry's own SIMILARITY line) until it is signed
   (``status`` ``signed`` with ``signed_by`` and ``signed_on``); **no class comes from an unsigned row**. A seed that was read and that no
   class of the class map fits is ``no_class``: it names no class and carries no signature, and the report shows it beside the entry it
   leaves classless, so a reader sees that the entry was read and why it gives none. The table states its own review status
   (``curation_status``: ``proposed`` or ``reviewed``); in a ``reviewed`` table no proposed row names a class, so nothing in it waits for
   a signature.

Neither route gives a role: the class does, through the class map, as it does for a class the rows match (and T348's review of the class
map applies). The pipeline lists the E1 references that got no class, and the proposed rows that would have given one, in the report's
``metadata.reconciliation.reference_class`` (the unmapped entries), so a reader sees what is left to sign.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from importlib import resources
from typing import Any

from .. import ec_nomenclature as ecn

#: The table, relative to the package's ``resources/``.
TABLE_PARTS = ("refhits", "reference_name_to_class.tsv")
TABLE_NAME = "refhits/reference_name_to_class.tsv"
#: The reference database the routes read (the other databases carry their own roles: MIBiG's gene-function category, MITE's reactions).
DATABASE = "Swiss-Prot Fungi"
COLUMNS = ("database", "accession", "entry_name", "reference_name", "ec", "protein_class", "status", "signed_by", "signed_on", "basis", "note")
#: The status of a row: ``proposed`` (a seed, not yet decided), ``signed`` (it names its class, who signed it and when) or ``no_class`` (read: no class of the
#: class map fits the entry's family; it names no class and carries no signature).
STATUSES = ("proposed", "signed", "no_class")
#: The review status of the table itself (its ``# curation_status:`` line). ``reviewed``: every row was read, and no proposed row names a class.
TABLE_STATUSES = ("proposed", "reviewed")
#: How a class was given.
ROUTE_EC = "ec"
ROUTE_NAME_TABLE = "name_table"
METHOD_NAME = "funsuite-heuristic:class-from-reference"
_COMMENT = re.compile(r"^#\s*(?P<key>[a-z_]+)\s*:\s*(?P<value>.*?)\s*$")


class ReferenceClassError(ValueError):
    """The name-to-class table (or a class map's ``ec_defines``) breaks its rules."""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- the EC route


@dataclass(frozen=True)
class DefiningPrefix:
    """One EC group that defines a class: its fields (``2.1.1.`` is ``("2", "1", "1")``) and the class."""

    fields: tuple[str, ...]
    class_id: str

    @property
    def text(self) -> str:
        return ".".join(self.fields) + ("." if len(self.fields) < 4 else "")


def parse_defining_prefix(value: Any, class_id: str) -> DefiningPrefix:
    """``2.1.1.``, ``2.4.`` or a complete ``2.7.8.7`` as the fields it names; anything else is an error."""
    text = str(value).strip()
    body = text[:-1] if text.endswith(".") else text
    parts = tuple(body.split("."))
    if not parts or not all(part.isdigit() for part in parts) or len(parts) > 4 or (len(parts) == 4 and text.endswith(".")):
        raise ReferenceClassError(f"class {class_id}: ec_defines {text!r} is not an EC group (2.1.1., 2.4. or a complete 2.7.8.7)")
    return DefiningPrefix(parts, class_id)


def defining_prefixes(classes: Iterable[tuple[str, Sequence[str], Sequence[str]]]) -> tuple[DefiningPrefix, ...]:
    """The defining prefixes of the class map, checked: ``classes`` are ``(id, ec_defines, ec_prefixes)``. A defining group must lie inside the
    class's own allow-list (an EC the class could not be consistent with defines nothing), and no two classes define the same group."""
    found: list[DefiningPrefix] = []
    taken: dict[tuple[str, ...], str] = {}
    for class_id, defines, allowed in classes:
        for value in defines:
            prefix = parse_defining_prefix(value, class_id)
            if not any(prefix.text.startswith(allow) for allow in allowed):
                raise ReferenceClassError(
                    f"class {class_id}: ec_defines {prefix.text} is outside the class's ec_prefixes {list(allowed)}: a reference of the group would not be class-consistent"
                )
            if prefix.fields in taken:
                raise ReferenceClassError(f"ec_defines {prefix.text} is claimed by {taken[prefix.fields]} and {class_id}")
            taken[prefix.fields] = class_id
            found.append(prefix)
    return tuple(found)


def class_of_ec(ec: str, prefixes: Sequence[DefiningPrefix]) -> DefiningPrefix | None:
    """The class whose defining group opens ``ec`` (the longest group; ``None``: no class defines it). An EC the pinned numbering does not
    parse, or a partial one shorter than the group, matches nothing."""
    fields = ecn.parse_ec(ec.removeprefix("EC:").strip())
    if fields is None:
        return None
    fields = tuple(fields)
    best: DefiningPrefix | None = None
    for prefix in prefixes:
        if fields[: len(prefix.fields)] == prefix.fields and (best is None or len(prefix.fields) > len(best.fields)):
            best = prefix
    return best


@dataclass(frozen=True)
class EcClass:
    """What the EC route found for one reference: the class and the ECs that gave it, or ``why_not``."""

    class_id: str | None
    ecs: tuple[str, ...] = ()
    prefixes: tuple[str, ...] = ()
    why_not: str | None = None


def class_from_ecs(ecs: Iterable[str], prefixes: Sequence[DefiningPrefix]) -> EcClass:
    """One class for the ECs of a reference, or none. Every EC that some class defines must name the same class; an EC no class defines is
    left out (it says nothing), and ECs that name two classes give none, with the reason."""
    by_class: dict[str, list[tuple[str, DefiningPrefix]]] = {}
    for ec in dict.fromkeys(ecs):
        prefix = class_of_ec(ec, prefixes)
        if prefix is not None:
            by_class.setdefault(prefix.class_id, []).append((ec, prefix))
    if not by_class:
        return EcClass(None, why_not="no class of the class map defines the EC group of the reference's EC numbers")
    if len(by_class) > 1:
        return EcClass(None, why_not="the reference's EC numbers belong to groups that define different classes: " + ", ".join(sorted(by_class)))
    class_id, hits = next(iter(by_class.items()))
    return EcClass(class_id, tuple(ec for ec, _ in hits), tuple(sorted({prefix.text for _, prefix in hits})))


# --------------------------------------------------------------------------- the name-to-class table


@dataclass(frozen=True)
class NameRow:
    """One row of ``reference_name_to_class.tsv``: a reference entry and the protein class proposed or signed for it."""

    database: str
    accession: str
    entry_name: str
    reference_name: str
    ec: str
    protein_class: str | None
    status: str
    signed_by: str | None
    signed_on: str | None
    basis: str
    note: str

    @property
    def signed(self) -> bool:
        return self.status == "signed" and self.protein_class is not None


@dataclass(frozen=True)
class NameTable:
    """The parsed table: its rows by ``(database, accession)``, its version and the sha256 of its text."""

    version: str
    curation_status: str
    sha256: str
    rows: tuple[NameRow, ...]
    by_key: Mapping[tuple[str, str], NameRow] = field(default_factory=dict)

    def counts(self) -> dict[str, int]:
        return {
            "rows": len(self.rows),
            "signed": sum(1 for row in self.rows if row.signed),
            "proposed": sum(1 for row in self.rows if row.status == "proposed"),
            "proposed_with_a_class": sum(1 for row in self.rows if row.status == "proposed" and row.protein_class),
            "no_class": sum(1 for row in self.rows if row.status == "no_class"),
        }


def parse_table(text: str, class_ids: Iterable[str]) -> NameTable:
    """The table, checked against the class map's class ids (``ReferenceClassError``). The ``#`` lines before the header carry ``version`` and
    ``curation_status`` (``proposed`` or ``reviewed``); a ``signed`` row names its class and who signed it and when; a ``proposed`` row has no
    signature, and names no class in a ``reviewed`` table; a ``no_class`` row names no class and has no signature."""
    known = set(class_ids)
    meta: dict[str, str] = {}
    body: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            found = _COMMENT.match(line)
            if found and found.group("key") not in meta:
                meta[found.group("key")] = found.group("value")
        elif line.strip():
            body.append(line)
    for key in ("version", "curation_status"):
        if not meta.get(key):
            raise ReferenceClassError(f"{TABLE_NAME}: no '# {key}: ...' line before the header")
    if meta["curation_status"] not in TABLE_STATUSES:
        raise ReferenceClassError(f"{TABLE_NAME}: curation_status is one of {', '.join(TABLE_STATUSES)}, not {meta['curation_status']!r}")
    reader = csv.reader(io.StringIO("\n".join(body)), delimiter="\t")
    header = next(reader, None)
    if tuple(header or ()) != COLUMNS:
        raise ReferenceClassError(f"{TABLE_NAME}: the header must be {' '.join(COLUMNS)}")
    rows: list[NameRow] = []
    by_key: dict[tuple[str, str], NameRow] = {}
    for number, cells in enumerate(reader, start=1):
        where = f"{TABLE_NAME} row {number}"
        if len(cells) != len(COLUMNS):
            raise ReferenceClassError(f"{where}: {len(cells)} columns, not {len(COLUMNS)}")
        cell = dict(zip(COLUMNS, (value.strip() for value in cells), strict=True))
        if cell["database"] != DATABASE or not re.fullmatch(r"[A-Z0-9]{6,10}", cell["accession"]):
            raise ReferenceClassError(f"{where}: a {DATABASE} entry is named by its UniProt accession")
        if cell["status"] not in STATUSES:
            raise ReferenceClassError(f"{where}: status must be one of {STATUSES}")
        protein_class = cell["protein_class"] or None
        if protein_class is not None and protein_class not in known:
            raise ReferenceClassError(f"{where}: {protein_class!r} is no class of the class map")
        signed_by, signed_on = cell["signed_by"] or None, cell["signed_on"] or None
        if cell["status"] == "signed":
            if protein_class is None or signed_by is None or signed_on is None:
                raise ReferenceClassError(f"{where}: a signed row names its class, who signed it and when")
            try:
                date.fromisoformat(signed_on)
            except ValueError as exc:
                raise ReferenceClassError(f"{where}: signed_on is an ISO date ({signed_on!r})") from exc
        elif signed_by is not None or signed_on is not None:
            raise ReferenceClassError(f"{where}: a {cell['status']} row carries no signature")
        if cell["status"] == "no_class" and protein_class is not None:
            raise ReferenceClassError(f"{where}: a no_class row names no class ({protein_class!r}): sign it, or empty the class")
        if not cell["basis"]:
            raise ReferenceClassError(f"{where}: every row states its basis")
        key = (cell["database"], cell["accession"])
        if key in by_key:
            raise ReferenceClassError(f"{where}: {cell['accession']} is listed twice")
        row = NameRow(
            cell["database"], cell["accession"], cell["entry_name"], cell["reference_name"], cell["ec"], protein_class,
            cell["status"], signed_by, signed_on, cell["basis"], cell["note"],
        )
        rows.append(row)
        by_key[key] = row
    waiting = [row.accession for row in rows if row.status == "proposed" and row.protein_class is not None]
    if meta["curation_status"] == "reviewed" and waiting:
        raise ReferenceClassError(
            f"{TABLE_NAME}: a reviewed table has no proposed row that names a class ({', '.join(waiting)}): sign the row, empty its class, "
            "or state curation_status: proposed"
        )
    return NameTable(meta["version"], meta["curation_status"], _sha256(text), tuple(rows), by_key)


def empty_table() -> NameTable:
    """A table with no row (the default of a ``Resources`` built without one)."""
    return NameTable("0", "none", _sha256(""), ())


@cache
def package_table_text() -> str:
    """The table the package ships (``resources/refhits/reference_name_to_class.tsv``)."""
    return resources.files("funsuite_bgc_np").joinpath("resources").joinpath(TABLE_PARTS[0]).joinpath(TABLE_PARTS[1]).read_text(encoding="utf-8")


# --------------------------------------------------------------------------- what a gene got


@dataclass(frozen=True)
class ReferenceClass:
    """The class P1 named from a reference: which class, by which route, from which reference row, and the words for the summary."""

    class_id: str
    route: str
    reference: Any  # the reconcile.Row of the reference
    words: str
    ecs: tuple[str, ...] = ()
    prefixes: tuple[str, ...] = ()


def reference_summary(
    table: NameTable,
    genes: Sequence[Mapping[str, Any]],
    prefixes: Sequence[DefiningPrefix],
) -> dict[str, Any]:
    """``metadata.reconciliation.reference_class``: the routes in force, the genes that got a class from a reference, and the unmapped entries
    (an E1 reference of a gene with no class, by entry, with the genes it leaves classless and the row of the table that would give it a
    class once signed). ``genes`` are the per-gene facts :func:`reconcile._reference_class_facts` collects."""
    given = [gene for gene in genes if gene["given"]]
    unmapped: dict[str, dict[str, Any]] = {}
    for gene in genes:
        if gene["given"] or gene["reference"] is None:
            continue
        reference = gene["reference"]
        entry = unmapped.setdefault(
            reference["accession"],
            {
                "database": reference["database"],
                "accession": reference["accession"],
                "name": reference["name"],
                "organism": reference["organism"],
                "ec": reference["ec"],
                "shown_activity": reference["shown_activity"],
                "best_identity": reference["identity"],
                "genes": [],
                "table_row": None,
            },
        )
        entry["genes"].append(gene["locus_tag"])
        entry["best_identity"] = max(entry["best_identity"] or 0.0, reference["identity"] or 0.0)
        entry["shown_activity"] = entry["shown_activity"] or reference["shown_activity"]
        row = table.by_key.get((reference["database"], reference["accession"]))
        if row is not None:
            entry["table_row"] = {
                "status": row.status,
                "protein_class": row.protein_class,
                "would_give": row.protein_class if row.status == "proposed" else None,
            }
    entries = sorted(unmapped.values(), key=lambda entry: (-len(entry["genes"]), entry["accession"]))
    for entry in entries:
        entry["genes"] = sorted(entry["genes"])
        entry["best_identity"] = round(entry["best_identity"], 4) if entry["best_identity"] is not None else None
    return {
        "method": METHOD_NAME,
        "routes": [
            {"route": ROUTE_EC, "defining_ec_groups": {p.text: p.class_id for p in sorted(prefixes, key=lambda p: p.fields)}},
            {"route": ROUTE_NAME_TABLE, "file": TABLE_NAME, "version": table.version, "curation_status": table.curation_status, "sha256": table.sha256, **table.counts()},
        ],
        "genes_given_a_class": len(given),
        "given_by_route": {route: sum(1 for gene in given if gene["route"] == route) for route in (ROUTE_EC, ROUTE_NAME_TABLE)},
        "given_by_class": {class_id: sum(1 for gene in given if gene["class_id"] == class_id) for class_id in sorted({gene["class_id"] for gene in given})},
        "genes_given": sorted(gene["locus_tag"] for gene in given),
        "unmapped_entries": len(entries),
        "unmapped_genes": sum(len(entry["genes"]) for entry in entries),
        "unmapped": entries,
        "proposed_would_give": sum(len(entry["genes"]) for entry in entries if (entry["table_row"] or {}).get("would_give")),
        "note": (
            "the E1 references whose gene has no protein class and that the two routes (the EC group that defines a class, and a signed row "
            f"of {TABLE_NAME}) left without one; sign a row (status signed, signed_by, signed_on) to give the gene its class (a row no_class was read: no class "
            "of the class map fits the entry's family, and a class for it is a change of the class map)"
        ),
    }
