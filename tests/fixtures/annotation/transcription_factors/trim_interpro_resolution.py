"""Write the InterPro 110.0 state of the obsolete accessions of the PI's transcription-factor list (T488, comparison row B26; T816).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/transcription_factors/trim_interpro_resolution.py \
        <InterProScan install>/data/interpro/110.0/entries.json \
        <InterPro 110.0's ParentChildTreeFile.txt> \
        tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv

``entries.json`` is the InterPro 110.0 catalogue that InterProScan 6.0.3.0's ``funsuite setup`` installs (accession ->
``name``, ``description``, ``type``, ``integrated``, ``database``; 501,564 entries and member signatures).
``ParentChildTreeFile.txt`` is the release's own hierarchy of entries
(``https://ftp.ebi.ac.uk/pub/databases/interpro/releases/110.0/ParentChildTreeFile.txt``, the file
``build_tf_resources.py`` pins by size and sha256; the install holds no hierarchy). The fixture keeps, for each accession a
row of ``tf_domains.tsv`` ``replaces`` (an accession of the PI's workbook the release no longer holds), whether the release
still holds it; for each accession such a row ``match_accessions`` lists (the valid accession, the other entries and
signatures the obsolete entry's former signatures are in now) and for **every entry below an entry a row of the list matches
through** (its subfamilies, the ones the list matches and the ones it leaves out alike, with the entry itself) what the release
says of it: the catalogue's own values and its ``parent`` in the hierarchy (empty at the top and for a member signature).
Nothing is computed. ``tests/test_annotation_tf.py`` reads the TSV in the unit tier (no network, no install) and its
integration twin re-derives the catalogue's columns from an installed release and compares.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

COLUMNS = ("accession", "in_interpro_110", "database", "type", "name", "description", "integrated_in", "parent")
#: The columns the installed catalogue gives (the integration twin compares these; ``parent`` is the hierarchy file's).
CATALOGUE_COLUMNS = COLUMNS[:-1]


def wanted(tf_domains: Path, parent_of: dict[str, str]) -> tuple[list[str], list[str]]:
    """The obsolete accessions the list replaces, and the accessions of the release the fixture describes, each in file order,
    once: what a resolved row matches through, and every row that has entries below it with all of those entries."""
    with open(tf_domains, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    children: dict[str, list[str]] = {}
    for child, parent in parent_of.items():
        children.setdefault(parent, []).append(child)

    def below(accession: str) -> list[str]:
        found: list[str] = []
        for child in sorted(children.get(accession, ())):
            found += [child, *below(child)]
        return found

    obsolete = [row["replaces"] for row in rows if row["replaces"]]
    through: list[str] = []
    for row in rows:
        subfamilies = [a for a in row["subfamilies"].split(";") if a]
        homes = [a for a in row["match_accessions"].split(";") if a and a not in subfamilies]
        described = [*homes, *(a for home in homes for a in below(home))] if row["replaces"] or any(below(home) for home in homes) else []
        through.extend(a for a in described if a not in through)
    return obsolete, through


def parents(tree_text: str) -> dict[str, str]:
    """``child -> its parent`` of InterPro's ``ParentChildTreeFile.txt`` (``<dashes><accession>::<name>::``, two dashes a level)."""
    out: dict[str, str] = {}
    path: list[str] = []
    for line in tree_text.splitlines():
        if not line.strip():
            continue
        body = line.lstrip("-")
        depth = (len(line) - len(body)) // 2
        accession = body.split("::", 1)[0]
        path = path[:depth]
        if path:
            out[accession] = path[-1]
        path.append(accession)
    return out


def rows_for(entries: dict, obsolete: list[str], through: list[str], parent_of: dict[str, str] | None = None) -> list[dict[str, str]]:
    """The fixture's rows; without ``parent_of`` (the integration twin: an install holds no hierarchy) the ``parent`` column is left out."""
    rows = []
    for accession in [*obsolete, *through]:
        entry = entries.get(accession)
        row = {
            "accession": accession,
            "in_interpro_110": "yes" if entry else "no",
            "database": (entry or {}).get("database") or "",
            "type": (entry or {}).get("type") or "",
            "name": (entry or {}).get("name") or "",
            "description": (entry or {}).get("description") or "",
            "integrated_in": (entry or {}).get("integrated") or "",
        }
        if parent_of is not None:
            row["parent"] = parent_of.get(accession, "")
        rows.append(row)
    return rows


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__)
        return 2
    entries = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    parent_of = parents(Path(argv[2]).read_text(encoding="utf-8"))
    tf_domains = Path(__file__).resolve().parents[4] / "src" / "funsuite_bgc_np" / "resources" / "tf" / "tf_domains.tsv"
    obsolete, through = wanted(tf_domains, parent_of)
    with open(argv[3], "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows_for(entries, obsolete, through, parent_of))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
