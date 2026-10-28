"""Draw the validation sample of T445's claim categories from the pinned Swiss-Prot fungal division file.

A maintainer script (nothing imports it, no run reads the file it reads). Usage, with the funsuite package importable::

    python tests/fixtures/annotation/claims/build_validation_sample.py <uniprot_sprot_fungi.dat.gz> tests/fixtures/annotation/claims

It reads the division file of UniProtKB/Swiss-Prot release 2026_03 (``refhits_db.SWISSPROT_FUNGI``, sha256 pinned there), takes every
FUNCTION sentence of a reviewed fungal entry whose own evidence has ``ECO:0000269`` (the only sentences a category can matter
for: an E1 needs an experimentally evidenced claim), and draws, by a hash of (SEED, accession, sentence number), a stratified sample by the category the claim patterns give (``STRATA``). The sample is written
twice: ``validation_sample.tsv`` (with the patterns' category and pattern id, for the PI) and ``validation_sample.blind.tsv``
(the sentences and their evidence, with no category and no label, for the annotators). The labels and notes of an existing
``validation_sample.tsv`` are carried over by (accession, sentence number). The same file and patterns give the same
bytes. A stratum is drawn by sorting its sentences on ``sha256("<SEED>:<accession>:<sentence number>")`` and taking the first ones, so a
change of the patterns file moves only the sentences whose category moved: the sentences already read keep their place and
their labels (the final order of the file is the same hash order, not the draw's strata).
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import sys
from pathlib import Path

from funsuite_bgc_np import refhits_claims as claims
from funsuite_bgc_np import refhits_db as refdb

SEED = 445
#: stratum -> how many sentences are drawn. ``activity`` is the one the pass is judged on (precision of the label ``activity``);
#: ``other_with_verb`` holds sentences the patterns call ``other`` that hold a verb of the verb list (the possible misses),
#: ``other`` the rest of ``other``.
STRATA: dict[str, int] = {
    "activity": 150,
    "activity_hedged": 20,
    "pathway_membership": 25,
    "phenotype": 25,
    "localisation": 10,
    "other_with_verb": 30,
    "other": 15,
}
COLUMNS = (
    "sample_id",
    "accession",
    "entry_name",
    "sentence_number",
    "section",
    "sentence",
    "evidence_codes",
    "evidence_basis",
    "own_names",
    "stratum",
    "funsuite_category",
    "funsuite_pattern",
    "annotator1_label",
    "annotator2_label",
    "notes",
)
BLIND_DROP = {"stratum", "funsuite_category", "funsuite_pattern", "annotator1_label"}
LABEL_COLUMNS = ("annotator1_label", "annotator2_label", "notes")


def population(dat_gz: Path, patterns: claims.Patterns) -> list[dict[str, str]]:
    forms = set(patterns.forms)
    out: list[dict[str, str]] = []
    with gzip.open(dat_gz, "rt", encoding="utf-8") as handle:
        for entry in refdb._swissprot_entries(handle):
            if not refdb._is_fungal_lineage(" ".join(entry.get("OC", []))):
                continue
            accession = entry["AC"][0].split(";")[0].strip()
            entry_name = (entry["ID"][0].split() or [""])[0]
            names = claims.own_names(entry, patterns.own_name_min_length)
            number = 0
            for topic, text in claims.comment_blocks(entry.get("CC", [])):
                if topic != claims.FUNCTION:
                    continue
                for claim in claims.function_claims(text, names, patterns):
                    number += 1
                    if not claim.experimental:
                        continue
                    stratum = claim.category
                    if stratum == claims.OTHER:
                        words = {w.lower() for w in claim.text.replace(",", " ").replace(";", " ").split()}
                        stratum = "other_with_verb" if words & forms else "other"
                    out.append(
                        {
                            "accession": accession,
                            "entry_name": entry_name,
                            "sentence_number": str(number),
                            "section": claims.FUNCTION,
                            "sentence": claim.text,
                            "evidence_codes": ";".join(claim.eco),
                            "evidence_basis": claim.basis,
                            "own_names": "|".join(names),
                            "stratum": stratum,
                            "funsuite_category": claim.category,
                            "funsuite_pattern": claim.pattern,
                        }
                    )
    return out


def _rank(row: dict[str, str]) -> str:
    return hashlib.sha256(f"{SEED}:{row['accession']}:{row['sentence_number']}".encode()).hexdigest()


def carried_labels(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    """The labels and notes already written in ``path``, by (accession, sentence number): a regenerated sample keeps them."""
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {(r["accession"], r["sentence_number"]): {c: r.get(c, "") for c in LABEL_COLUMNS} for r in csv.DictReader(handle, delimiter="\t")}


def draw(rows: list[dict[str, str]], labels: dict[tuple[str, str], dict[str, str]] | None = None) -> list[dict[str, str]]:
    chosen: list[dict[str, str]] = []
    for stratum, wanted in STRATA.items():
        pool = sorted((r for r in rows if r["stratum"] == stratum), key=_rank)
        chosen += pool[:wanted]
    chosen.sort(key=_rank)  # the file's order hides the strata
    for index, row in enumerate(chosen, start=1):
        row["sample_id"] = f"S{index:03d}"
        row.update((labels or {}).get((row["accession"], row["sentence_number"])) or {c: "" for c in LABEL_COLUMNS})
    return chosen


def write(rows: list[dict[str, str]], path: Path, columns: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    patterns = claims.load_patterns()
    rows = population(Path(argv[1]), patterns)
    out = Path(argv[2])
    sample = draw(rows, carried_labels(out / "validation_sample.tsv"))
    write(sample, out / "validation_sample.tsv", COLUMNS)
    blind = [{**row, "annotator2_label": "", "notes": ""} for row in sample]
    write(blind, out / "validation_sample.blind.tsv", tuple(c for c in COLUMNS if c not in BLIND_DROP))
    counts = {s: sum(1 for r in sample if r["stratum"] == s) for s in STRATA}
    print(f"{len(rows)} experimentally evidenced FUNCTION sentences; drawn {len(sample)}: {counts} (patterns {patterns.version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
