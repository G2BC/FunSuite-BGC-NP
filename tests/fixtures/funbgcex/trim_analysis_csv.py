"""Trim a real FunBGCeX ``<genome>_analysis.csv`` to the fixture beside this file (T327; README here).

Usage (from the repository root; only the standard library is needed)::

    python tests/fixtures/funbgcex/trim_analysis_csv.py <funbgcex output dir> tests/fixtures/funbgcex

It reads ``<funbgcex output dir>/allBGCs.csv`` and the one ``results/<genome>_results/CSVs/<genome>_analysis.csv``
below it, and writes ``results/<genome>_results/CSVs/<genome>_analysis.csv`` under the fixture directory with the rows
of the proteins of every BGC's span (on its scaffold, wholly inside ``Start position`` .. ``End position``, the rule of
upstream's ``BGfinder.DefineBoundary``) and the protein just before and just after each span, in the file's order and
with upstream's index, and the columns ``KEPT_COLUMNS`` only, in upstream's order (the ``sequence``, the homologue's
source and metabolite, and the conservation, duplication and housekeeping columns are left out; T372 added the RiPP
precursor's repeat and count and the homologue's name, id and identity). Every value kept is the one FunBGCeX wrote;
the same input gives the same bytes.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

KEPT_COLUMNS = (
    "", "locus_tag", "scaffold", "start", "end", "length", "BP", "core", "domain_organization",
    "repeated_sequence", "repeat_count", "Pfam",
    "known_homologue_identity", "known_homologue full name", "known_homologue FBGC or FPROT ID",
)


def trim(funbgcex_dir: Path, out_dir: Path) -> None:
    with open(funbgcex_dir / "allBGCs.csv", encoding="utf-8", newline="") as handle:
        spans = [(row["Scaffold"], int(row["Start position"]), int(row["End position"])) for row in csv.DictReader(handle)]
    (analysis,) = sorted(funbgcex_dir.glob("results/*/CSVs/*_analysis.csv"))
    with open(analysis, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    keep: set[int] = set()
    for scaffold, start, end in spans:
        inside = [i for i, row in enumerate(rows) if row["scaffold"] == scaffold and start <= int(row["start"]) + 1 and int(row["end"]) <= end]
        if not inside:
            raise SystemExit(f"no protein inside {scaffold}:{start}-{end}")
        keep.update(inside)
        keep.update(i for i in (inside[0] - 1, inside[-1] + 1) if 0 <= i < len(rows) and rows[i]["scaffold"] == scaffold)
    target = out_dir / analysis.relative_to(funbgcex_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(KEPT_COLUMNS)
        for i in sorted(keep):
            writer.writerow([rows[i][column] for column in KEPT_COLUMNS])
    print(f"kept {len(keep)} of {len(rows)} proteins ({sum(1 for i in keep if rows[i]['core'] != 'none')} core) in {target}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    trim(Path(sys.argv[1]), Path(sys.argv[2]))
