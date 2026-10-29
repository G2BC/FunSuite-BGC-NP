"""Write the InterPro 110.0 state of the deleted accessions of the PI's transcription-factor list (T488, comparison row B26).

Usage (from the repository root, with the funsuite package importable)::

    python tests/fixtures/annotation/transcription_factors/trim_interpro_resolution.py \
        <InterProScan install>/data/interpro/110.0/entries.json \
        tests/fixtures/annotation/transcription_factors/interpro_110_resolution.tsv

``entries.json`` is the InterPro 110.0 catalogue that InterProScan 6.0.3.0's ``funsuite setup`` installs (accession ->
``name``, ``description``, ``type``, ``integrated``, ``database``; 501,564 entries and member signatures). The fixture keeps,
for each accession of ``tf_domains.tsv`` whose ``status`` is ``deleted``, whether the release still holds it, and for each
accession it ``match_accessions`` lists (the entries and signatures a deleted entry now matches through) what the release says
of it. Nothing is computed: every value is the catalogue's. ``tests/test_annotation_tf.py`` reads the TSV in the unit tier
(no network, no install) and its integration twin re-derives the rows from an installed release and compares.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

COLUMNS = ("accession", "in_interpro_110", "database", "type", "name", "description", "integrated_in")


def wanted(tf_domains: Path) -> tuple[list[str], list[str]]:
    """The deleted accessions of the list and the accessions they match through, each in file order, once."""
    with open(tf_domains, encoding="utf-8", newline="") as handle:
        deleted_rows = [row for row in csv.DictReader(handle, delimiter="\t") if row["status"] == "deleted"]
    deleted = [row["accession"] for row in deleted_rows]
    through: list[str] = []
    for row in deleted_rows:
        through.extend(a for a in row["match_accessions"].split(";") if a and a not in through)
    return deleted, through


def rows_for(entries: dict, deleted: list[str], through: list[str]) -> list[dict[str, str]]:
    rows = []
    for accession in [*deleted, *through]:
        entry = entries.get(accession)
        rows.append(
            {
                "accession": accession,
                "in_interpro_110": "yes" if entry else "no",
                "database": (entry or {}).get("database") or "",
                "type": (entry or {}).get("type") or "",
                "name": (entry or {}).get("name") or "",
                "description": (entry or {}).get("description") or "",
                "integrated_in": (entry or {}).get("integrated") or "",
            }
        )
    return rows


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    entries = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    tf_domains = Path(__file__).resolve().parents[4] / "src" / "funsuite_bgc_np" / "resources" / "tf" / "tf_domains.tsv"
    deleted, through = wanted(tf_domains)
    with open(argv[2], "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows_for(entries, deleted, through))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
