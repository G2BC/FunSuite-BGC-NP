"""The signed name tables of the protein-signature rungs of policy P18 (T778; spec ``docs/bgc_annotate.md`` §29 item 15).

Three kinds of protein signature give a protein no name by InterPro's own entry name, and each has a table the principal investigator signs:

* ``resources/naming/superfamily_names.tsv``: the **homologous-superfamily entries** of InterPro (``Homologous_superfamily``: a structural fold shared by
  proteins of different functions: "Protein kinase-like domain superfamily", "SKP1/BTB/POZ domain superfamily"). The name is **written by hand** from the
  entry, in the Guidelines' form ("protein kinase-like domain-containing protein"), or ``none`` with the reason (a broad fold such as a P-loop NTPase names no
  function). Rung ``N6b_superfamily_name``.
* ``resources/naming/cdd_panther_names.tsv``: the signatures of **CDD and PANTHER that InterPro has not integrated into an entry**. Same form: a name
  written by hand from the model, or ``none``. PANTHER's own family names are never copied (they are the name of the founding member, end in "-RELATED", carry
  locus tags and include wrong transfers). Rung ``N6a_signed_member_name``.

A row is ``proposed`` (a name or a ``none`` with its basis) until it is signed (``status`` ``signed``, with ``signed_by`` and
``signed_on``): **a name comes only from a signed row**, as no class comes from an unsigned row of ``reference_name_to_class.tsv``. A signed ``none`` is the
decision that the signature gives no name; the report lists it as such. Both files carry ``# version`` and ``# curation_status`` lines before the header and
are part of ``reconciliation_version`` and of the reconciliation tool run's databases. The whole table says ``reviewed`` only when every row is signed, as both
do since their version 1.1.0; a row added later is ``proposed`` and the table says ``proposed`` again until it is signed.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date

SUPERFAMILY_FILE = "naming/superfamily_names.tsv"
MEMBER_FILE = "naming/cdd_panther_names.tsv"
SUPERFAMILY_COLUMNS = ("accession", "entry_name", "name", "status", "signed_by", "signed_on", "basis", "note")
MEMBER_COLUMNS = ("database", "accession", "signature_name", "kind", "name", "status", "signed_by", "signed_on", "basis", "note")
STATUSES = ("proposed", "signed")
#: The status of a whole table: ``reviewed`` only when every row is signed (a row added later is ``proposed`` and the table with it).
TABLE_STATUSES = ("proposed", "reviewed")
KINDS = ("domain", "family")
#: The value of ``name`` for a signature that gives no name.
NO_NAME = "none"
SUPERFAMILY_METHOD = "funsuite-heuristic:superfamily-name"
MEMBER_METHOD = "funsuite-heuristic:member-signature-name"
#: A name written by hand takes one of the Guidelines' forms (3.A c, 3.B): "xxx family protein", "xxx domain-containing protein", "xxx repeat-containing protein", "xxx-like protein".
NAME_FORM = re.compile(r"^.+(?:\sfamily protein|-containing protein|-like protein)$")
_COMMENT = re.compile(r"^#\s*(?P<key>[a-z_]+)\s*:\s*(?P<value>.*?)\s*$")


class SignatureTableError(ValueError):
    """A signed name table breaks its own rules."""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SignatureRow:
    """One signature of a table: its key (an InterPro accession; or a database and an accession), the name (``None``: ``none``) and the signature of the PI."""

    key: tuple[str, ...]
    label: str
    name: str | None
    status: str
    signed_by: str | None
    signed_on: str | None
    basis: str
    note: str
    kind: str | None = None

    @property
    def signed(self) -> bool:
        return self.status == "signed"

    @property
    def gives_name(self) -> bool:
        """A name comes only from a SIGNED row that has one."""
        return self.signed and self.name is not None

    def as_signed(self) -> SignatureRow:
        """The row as if the PI had signed it (a measurement of what the proposals would give, never used by a run)."""
        return replace(self, status="signed", signed_by="measurement", signed_on="1970-01-01") if self.status == "proposed" else self


@dataclass(frozen=True)
class SignatureTable:
    """A parsed table: its rows by key, its version, curation status and the sha256 of its text."""

    file: str
    version: str
    curation_status: str
    sha256: str
    rows: tuple[SignatureRow, ...]
    by_key: Mapping[tuple[str, ...], SignatureRow] = field(default_factory=dict)

    def get(self, *key: str) -> SignatureRow | None:
        return self.by_key.get(key)

    def counts(self) -> dict[str, int]:
        return {
            "rows": len(self.rows),
            "signed": sum(1 for row in self.rows if row.signed),
            "signed_with_a_name": sum(1 for row in self.rows if row.gives_name),
            "signed_none": sum(1 for row in self.rows if row.signed and row.name is None),
            "proposed": sum(1 for row in self.rows if not row.signed),
            "proposed_with_a_name": sum(1 for row in self.rows if not row.signed and row.name is not None),
        }

    def all_proposals_signed(self) -> SignatureTable:
        """The table as if every proposed row were signed: ONLY for the audit's third number (``tests/benchmark/product_name_audit.py``)."""
        rows = tuple(row.as_signed() for row in self.rows)
        return replace(self, rows=rows, by_key={row.key: row for row in rows})


def _split(text: str, file: str) -> tuple[dict[str, str], list[str]]:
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
            raise SignatureTableError(f"{file}: no '# {key}: ...' line before the header")
    return meta, body


def _parse(
    text: str,
    file: str,
    columns: tuple[str, ...],
    key_of: Callable[[Mapping[str, str]], tuple[str, ...]],
    label_of: Callable[[Mapping[str, str]], str],
    check_row: Callable[[str, Mapping[str, str]], None],
    qc: Callable[[str], str | None] | None,
) -> SignatureTable:
    meta, body = _split(text, file)
    reader = csv.reader(io.StringIO("\n".join(body)), delimiter="\t", quoting=csv.QUOTE_NONE)
    header = next(reader, None)
    if tuple(header or ()) != columns:
        raise SignatureTableError(f"{file}: the header must be {' '.join(columns)}")
    rows: list[SignatureRow] = []
    by_key: dict[tuple[str, ...], SignatureRow] = {}
    for number, cells in enumerate(reader, start=1):
        where = f"{file} row {number}"
        if len(cells) != len(columns):
            raise SignatureTableError(f"{where}: {len(cells)} columns, not {len(columns)}")
        cell = dict(zip(columns, (value.strip() for value in cells), strict=True))
        check_row(where, cell)
        if cell["status"] not in STATUSES:
            raise SignatureTableError(f"{where}: status must be one of {STATUSES}")
        signed_by, signed_on = cell["signed_by"] or None, cell["signed_on"] or None
        if cell["status"] == "signed":
            if signed_by is None or signed_on is None:
                raise SignatureTableError(f"{where}: a signed row says who signed it and when")
            try:
                date.fromisoformat(signed_on)
            except ValueError as exc:
                raise SignatureTableError(f"{where}: signed_on is an ISO date ({signed_on!r})") from exc
        elif signed_by is not None or signed_on is not None:
            raise SignatureTableError(f"{where}: a proposed row carries no signature")
        if not cell["basis"]:
            raise SignatureTableError(f"{where}: every row states its basis")
        name: str | None = cell["name"]
        if name == NO_NAME:
            name = None
            if not cell["note"]:
                raise SignatureTableError(f"{where}: a signature that gives no name says why (note)")
        else:
            if not NAME_FORM.match(name):
                raise SignatureTableError(f"{where}: {name!r} is none or a name of the Guidelines' forms ('xxx family protein', 'xxx domain-containing protein', 'xxx repeat-containing protein', 'xxx-like protein')")
            refusal = qc(name) if qc else None
            if refusal:
                raise SignatureTableError(f"{where}: the name {name!r} fails the cleaning rules' QC ({refusal})")
        key = key_of(cell)
        if key in by_key:
            raise SignatureTableError(f"{where}: {' '.join(key)} is listed twice")
        row = SignatureRow(key, label_of(cell), name, cell["status"], signed_by, signed_on, cell["basis"], cell["note"], cell.get("kind") or None)
        rows.append(row)
        by_key[key] = row
    if meta["curation_status"] not in TABLE_STATUSES:
        raise SignatureTableError(f"{file}: curation_status must be one of {TABLE_STATUSES}")
    if meta["curation_status"] == "reviewed" and not all(row.signed for row in rows):
        raise SignatureTableError(f"{file}: curation_status is 'reviewed' only when every row is signed ({sum(1 for row in rows if not row.signed)} proposed)")
    return SignatureTable(file, meta["version"], meta["curation_status"], _sha256(text), tuple(rows), by_key)


def parse_superfamilies(text: str, qc: Callable[[str], str | None] | None = None) -> SignatureTable:
    """``superfamily_names.tsv``: one row per InterPro homologous-superfamily entry (``IPR`` accession), checked."""

    def check(where: str, cell: Mapping[str, str]) -> None:
        if not re.fullmatch(r"IPR[0-9]{6}", cell["accession"]):
            raise SignatureTableError(f"{where}: an InterPro entry is named by its IPR accession ({cell['accession']!r})")
        if not cell["entry_name"]:
            raise SignatureTableError(f"{where}: the InterPro entry's name is recorded")

    return _parse(text, SUPERFAMILY_FILE, SUPERFAMILY_COLUMNS, lambda c: (c["accession"],), lambda c: c["entry_name"], check, qc)


def parse_members(text: str, databases: tuple[str, ...], qc: Callable[[str], str | None] | None = None) -> SignatureTable:
    """``cdd_panther_names.tsv``: one row per CDD or PANTHER signature InterPro has not integrated, checked (``databases`` are the member databases the policy lists)."""

    def check(where: str, cell: Mapping[str, str]) -> None:
        if cell["database"] not in databases:
            raise SignatureTableError(f"{where}: database must be one of {databases}")
        pattern = r"cd[0-9]{5}" if cell["database"] == "CDD" else r"PTHR[0-9]{5}"
        if not re.fullmatch(pattern, cell["accession"]):
            raise SignatureTableError(f"{where}: {cell['accession']!r} is no {cell['database']} accession")
        if cell["kind"] not in KINDS:
            raise SignatureTableError(f"{where}: kind must be one of {KINDS}")

    return _parse(text, MEMBER_FILE, MEMBER_COLUMNS, lambda c: (c["database"], c["accession"]), lambda c: c["signature_name"], check, qc)
