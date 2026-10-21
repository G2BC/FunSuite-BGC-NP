"""Trim a real ``tcdb`` run and the TCDB downloads to the fixture of the annotator (T274).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/tcdb/trim_tcdb_fixture.py <results>/<sample> <proteome.faa> <proteome table> \\
        <tcdb FASTA> <families.tsv> <substrates.tsv> <browse.html> tests/fixtures/annotation/tcdb

``<results>/<sample>`` holds the BGC Mining report, its GenBank and a ``funsuite bgc-annotate`` run with ``tcdb``
(``bgc_annotate/raw/tcdb/<chunk>/diamond_tcdb.tsv``); ``<proteome.faa>`` and ``<proteome table>`` are a protein FASTA
named by locus tag and ``funsuite tcdb --fasta``'s DIAMOND table for it (``<output>/raw/diamond_tcdb.tsv``); the next four
are the four pinned downloads of ``tcdb_db`` (``/public/tcdb``, ``families.py``, ``getSubstrates.py``, ``browse.php``)
as downloaded.

The fixture keeps (README.md says why each one):

* ``proteins.fasta``: the proteins of :data:`KEEP_BGC` and :data:`KEEP_PROTEOME`, named by locus tag;
* ``bgcs.json``: the consolidated BGCs of the :data:`KEEP_BGC` proteins (their ids and members among them);
* ``diamond_tcdb.tsv``: DIAMOND's own rows for those proteins, unchanged but for the query of a proteome protein, which is
  named by its sequence key as the annotator names every query;
* ``tcdb.sample.fasta``: the records of the TCDB FASTA those rows name and those of :data:`SPECIAL_RECORDS`, byte for
  byte and in the FASTA's order;
* ``families.sample.tsv`` / ``substrates.sample.tsv``: the lines of the two tables for those records' families and
  systems, and the substrate lines of :data:`SPECIAL_SUBSTRATE_IDS`, unchanged and in the tables' order (the substrate
  script writes its lines in another order at each request: the order is not data);
* ``browse.sample.html``: the lines of the TC-System page that name a class or a subclass, and two family lines
  (:data:`PAGE_FAMILIES`), unchanged.

The same input gives the same bytes.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import load_scope

_HEADER = re.compile(r"^>gnl\|TC-DB\|\s*([^|\s]+)\s*\|([^\s|]+)")
_PAGE = re.compile(r'class="tcid name"[^>]*>\s*&nbsp;(\d+(?:\.[A-Z]+)?(?:\.\d+)?):&nbsp;')

#: BGC proteins of A. fumigatus Af293 chromosome 6 (README.md says what each one shows).
KEEP_BGC: tuple[str, ...] = (
    "AFUA_6G00440",
    "AFUA_6G03470",
    "AFUA_6G08480",
    "AFUA_6G09630",
    "AFUA_6G09710",
    "AFUA_6G09760",
    "AFUA_6G12170",
    "AFUA_6G13880",
)
#: Proteins of the whole Af293 proteome outside any BGC: the subfamilies the card names (an ABC-G/PDR, an ABC-B, an ABC-C,
#: a DHA1), with substrates.
KEEP_PROTEOME: tuple[str, ...] = ("AFUA_3G01400", "AFUA_4G01140", "AFUA_5G00340", "AFUA_5G06070")
#: FASTA records kept for their header's shape alone (README.md), by ``(accession, TC number)``.
SPECIAL_RECORDS: tuple[tuple[str, str], ...] = (
    ("1CN3_F", "1.A.83.1.5"),  # a PDB chain
    ("OLS27678", "3.A.1.157.1"),  # written twice, under a tab and under a space
    ("OLS27679", "3.A.1.157.1"),  # likewise
    ("P00387", "5.B.1.2.11"),  # a space after the accession
    ("P22609", "3.A.15.2.1"),  # an old Swiss-Prot description, "NAME - Organism."
    ("Q39253", "1.A.1.9.2.3"),  # a TC number of six components
    ("Q8I5I0", "2.A.89.1.13"),  # its substrate line writes the id with a space after it
    ("WP_133465347", "1.B.162.1.4"),  # a family the family table does not name, and a space after the accession
)
#: Substrate lines kept for their system id alone: one is no TC number, one has a space after it.
SPECIAL_SUBSTRATE_IDS: tuple[str, ...] = ("1.A.165.1..1", "2.A.89.1.13 ")
#: Family lines of the TC-System page kept to show the parser skips them (one holds markup).
PAGE_FAMILIES: tuple[str, ...] = ("1.A.2", "2.A.1")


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


def _records(path: Path) -> list[tuple[tuple[str, str], bytes]]:
    """The TCDB FASTA's records as ``((accession, TC number), the record's bytes)`` in its order."""
    records: list[tuple[tuple[str, str], bytes]] = []
    for chunk in path.read_bytes().split(b"\n>"):
        record = chunk if chunk.startswith(b">") else b">" + chunk
        match = _HEADER.match(record.split(b"\n", 1)[0].decode("utf-8"))
        assert match, record[:200]
        records.append(((match.group(1), match.group(2)), record.rstrip(b"\n") + b"\n"))
    return records


def main(
    sample: Path, proteome: Path, proteome_table: Path, fasta: Path, families: Path, substrates: Path, page: Path, out: Path
) -> None:
    scope = load_scope(sample / "consolidated" / "fungi_bgc_consolidated.json")
    proteins = {tag: scope.proteins[scope.genes[tag].seq_key].translation for tag in KEEP_BGC}
    others = _fasta(proteome)
    proteins.update({tag: others[tag] for tag in KEEP_PROTEOME})
    keys = {sequence_key(sequence): tag for tag, sequence in proteins.items()}
    bgcs: dict[str, list[str]] = {}
    for tag in KEEP_BGC:
        for bgc in scope.genes[tag].bgc_ids:
            bgcs.setdefault(bgc, []).append(tag)

    (chunk,) = sorted((sample / "bgc_annotate" / "raw" / "tcdb").glob("*/diamond_tcdb.tsv"))
    rows = [line for line in chunk.read_text(encoding="utf-8").splitlines() if keys.get(line.split("\t")[0]) in KEEP_BGC]
    by_tag = {tag: sequence_key(seq) for tag, seq in proteins.items()}
    for line in proteome_table.read_text(encoding="utf-8").splitlines():
        query, rest = line.split("\t", 1)
        if query in KEEP_PROTEOME:
            rows.append(f"{by_tag[query]}\t{rest}")
    subjects = {tuple(reversed(line.split("\t")[1].split("|", 1))) for line in rows}

    kept = [(ident, record) for ident, record in _records(fasta) if ident in subjects or ident in SPECIAL_RECORDS]
    systems = {tc for (_acc, tc), _record in kept}
    fams = {".".join(tc.split(".")[:3]) for tc in systems}
    family_lines = [line for line in families.read_bytes().splitlines(keepends=True) if line.split(b"\t", 1)[0].decode() in fams]
    substrate_lines = [
        line
        for line in substrates.read_bytes().splitlines(keepends=True)
        if (key := line.split(b"\t", 1)[0].decode()) in systems or key in SPECIAL_SUBSTRATE_IDS
    ]
    page_lines = [
        line
        for line in page.read_bytes().splitlines(keepends=True)
        if (match := _PAGE.search(line.decode("utf-8"))) and (match.group(1).count(".") < 2 or match.group(1) in PAGE_FAMILIES)
    ]

    out.mkdir(parents=True, exist_ok=True)
    (out / "proteins.fasta").write_text("".join(f">{tag}\n{proteins[tag]}\n" for tag in sorted(proteins)), encoding="utf-8")
    (out / "bgcs.json").write_text(json.dumps({k: sorted(v) for k, v in sorted(bgcs.items())}, indent=2) + "\n", encoding="utf-8")
    (out / "diamond_tcdb.tsv").write_text("".join(f"{line}\n" for line in rows), encoding="utf-8")
    (out / "tcdb.sample.fasta").write_bytes(b"".join(record for _ident, record in kept))
    (out / "families.sample.tsv").write_bytes(b"".join(family_lines))
    (out / "substrates.sample.tsv").write_bytes(b"".join(substrate_lines))
    (out / "browse.sample.html").write_bytes(b"".join(page_lines))
    print(
        f"{len(proteins)} proteins, {len(rows)} DIAMOND rows, {len(kept)} FASTA records, {len(family_lines)} family lines, "
        f"{len(substrate_lines)} substrate lines, {len(page_lines)} page lines"
    )


if __name__ == "__main__":
    if len(sys.argv) != 9:
        sys.exit(__doc__)
    main(*(Path(arg) for arg in sys.argv[1:]))
