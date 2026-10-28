"""Trim a real ``merops`` run and the MEROPS download to the fixture of the annotator (T273).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/merops/trim_merops_fixture.py <results>/<sample> <proteome.faa> <proteome table> \\
        <meropsscan.lib> <family.sql> tests/fixtures/annotation/merops

``<results>/<sample>`` holds the BGC Mining report, its GenBank and a ``funsuite bgc-annotate`` run with ``merops``
(``bgc_annotate/raw/merops/<chunk>/diamond_merops.tsv``, one directory a chunk of 500 proteins; the sample of T477 is the
whole of Af293, ``GCF_000002655.1``, which holds every :data:`KEEP_BGC` protein); ``<proteome.faa>`` and ``<proteome table>`` are a protein FASTA
named by locus tag and ``funsuite merops --fasta``'s DIAMOND table for it (``<output>/raw/diamond_merops.tsv``);
``<meropsscan.lib>`` and ``<family.sql>`` are the two pinned files of ``merops_db`` as downloaded.

The fixture keeps (README.md says why each one):

* ``proteins.fasta``: the proteins of :data:`KEEP_BGC` and :data:`KEEP_PROTEOME`, named by locus tag;
* ``bgcs.json``: the consolidated BGCs of the :data:`KEEP_BGC` proteins (their ids and members among them);
* ``diamond_merops.tsv``: DIAMOND's own rows for those proteins, unchanged but for the query of a proteome protein, which
  is named by its sequence key as the annotator names every query;
* ``meropsscan.sample.lib``: the records of ``meropsscan.lib`` those rows name, and those of :data:`SPECIAL_HEADERS`,
  byte for byte and in the library's order but for the line ends: MEROPS writes CRLF, the fixture LF (a checkout's
  ``core.autocrlf`` would rewrite them; the parser reads both, and a test feeds it the CRLF form);
* ``family.sample.sql``: the statements of ``family.sql`` of those records' families and the ``DEL`` rows, likewise.

The same input gives the same bytes.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import load_scope
from funsuite_bgc_np.merops_db import LIBRARY_ENCODING, parse_header

_STATEMENT = re.compile(r"^INSERT INTO family \([^)]*\) VALUES \('([^']*)'", re.IGNORECASE)

#: BGC proteins of A. fumigatus Af293 (README.md says what each one shows): seven of chromosome 6 and, since T477, the three
#: whose best hit is a MEROPS non-peptidase homologue (identifier X.9nn): S33.971 (an epoxide hydrolase), C56.972 (an FGAM
#: synthase) and S09.979 (an acetylcholinesterase).
KEEP_BGC: tuple[str, ...] = (
    "AFUA_4G03270",
    "AFUA_5G02720",
    "AFUA_6G00310",
    "AFUA_6G08640",
    "AFUA_6G09520",
    "AFUA_6G09600",
    "AFUA_6G09630",
    "AFUA_6G09650",
    "AFUA_6G09800",
    "AFUA_7G01180",
)
#: Proteins of the whole Af293 proteome outside any BGC: a kexin (S08, the KEX2-type peptidase of the card) and an
#: inhibitor unit's best hit.
KEEP_PROTEOME: tuple[str, ...] = ("AFUA_3G14940", "AFUA_4G12970")
#: Library records kept for their header's shape alone (README.md).
SPECIAL_HEADERS: tuple[str, ...] = (
    "MER0000269",  # togavirin (): an empty organism
    "MER0000321",  # peptidase Vpr: a unit of two ranges
    "MER0002627",  # ubiquitin-specific peptidase 13: "690--727"
    "MER0018320",  # peptidase B inhibitor (fungus): an inhibitor unit, a name holding parentheses
    "MER0030140",  # ubiquitin-specific peptidase 43 [misleading]: brackets inside the name
    "MER0134112",  # antigen Epi p 1: an unsequenced peptidase's code, S9G
    "MER0694553",  # stanniocalcin-1: the Windows-1252 en dash of "34–247"
)


def _fasta(path: Path) -> dict[str, str]:
    records: dict[str, str] = {}
    name = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0]
            records[name] = ""
        elif name is not None:
            records[name] += line.strip()
    return records


def _library(path: Path) -> list[tuple[str, bytes]]:
    """The library's records as ``(MERNUM, the record's bytes)`` in its order."""
    records: list[tuple[str, bytes]] = []
    for chunk in path.read_bytes().replace(b"\r\n", b"\n").split(b"\n>"):
        record = chunk if chunk.startswith(b">") else b">" + chunk
        mernum = record[1:].split(b" ", 1)[0].decode("ascii")
        records.append((mernum, record.rstrip(b"\n") + b"\n"))
    return records


def main(sample: Path, proteome: Path, proteome_table: Path, library: Path, family_sql: Path, out: Path) -> None:
    scope = load_scope(sample / "consolidated" / "fungi_bgc_consolidated.json")
    proteins = {tag: scope.proteins[scope.genes[tag].seq_key].translation for tag in KEEP_BGC}
    others = _fasta(proteome)
    proteins.update({tag: others[tag] for tag in KEEP_PROTEOME})
    bgcs: dict[str, list[str]] = {}
    for tag in KEEP_BGC:
        for bgc in scope.genes[tag].bgc_ids:
            bgcs.setdefault(bgc, []).append(tag)

    chunks = sorted((sample / "bgc_annotate" / "raw" / "merops").glob("*/diamond_merops.tsv"))
    tables = [line for chunk in chunks for line in chunk.read_text(encoding="utf-8").splitlines()]
    by_tag = {tag: sequence_key(seq) for tag, seq in proteins.items()}
    # the rows of each BGC protein in the order of KEEP_BGC (the order of the tables does not depend on the chunking)
    rows = [line for tag in KEEP_BGC for line in tables if line.split("\t")[0] == by_tag[tag]]
    for line in proteome_table.read_text(encoding="utf-8").splitlines():
        query, rest = line.split("\t", 1)
        if query in KEEP_PROTEOME:
            rows.append(f"{by_tag[query]}\t{rest}")
    subjects = {line.split("\t")[1] for line in rows}

    kept = [(mernum, record) for mernum, record in _library(library) if mernum in subjects or mernum in SPECIAL_HEADERS]
    families = {parse_header(record.split(b"\n", 1)[0].decode(LIBRARY_ENCODING)).family for _m, record in kept} | {"DEL"}
    statements = [
        line
        for line in family_sql.read_bytes().replace(b"\r\n", b"\n").splitlines(keepends=True)
        if (match := _STATEMENT.match(line.decode(LIBRARY_ENCODING))) and match.group(1) in families
    ]

    out.mkdir(parents=True, exist_ok=True)
    (out / "proteins.fasta").write_text("".join(f">{tag}\n{proteins[tag]}\n" for tag in sorted(proteins)), encoding="utf-8")
    (out / "bgcs.json").write_text(json.dumps({k: sorted(v) for k, v in sorted(bgcs.items())}, indent=2) + "\n", encoding="utf-8")
    (out / "diamond_merops.tsv").write_text("".join(f"{line}\n" for line in rows), encoding="utf-8")
    (out / "meropsscan.sample.lib").write_bytes(b"".join(record for _m, record in kept))
    (out / "family.sample.sql").write_bytes(b"".join(statements))
    print(f"{len(proteins)} proteins, {len(rows)} DIAMOND rows, {len(kept)} library records, {len(statements)} family statements")


if __name__ == "__main__":
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    main(*(Path(arg) for arg in sys.argv[1:]))
