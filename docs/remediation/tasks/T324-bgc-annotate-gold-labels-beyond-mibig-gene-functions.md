# T324 · BGC Annotate: gold labels beyond MIBiG's gene functions

**Status:** todo (decided 2026-10-21, decision 42: option 1, a second source curated by the user, as future work)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort M · depends on: T264 (and the user's review of its gold labels) · spec:
`docs/bgc_annotate.md` §4.3, §5 rule 5, §10

## Decided (the user, 2026-10-21, decision 42)

- Option 1 (the sheet's A, "Add a second source, curated by you"), with the user's note: "future work". The card is not run
  now: T282, unblocked by T264's answered review, runs on the MIBiG gold set, in which `resistance_immunity` and
  `other_enzymatic` have no gold label. When it is run, its Task card applies as written (each role assigned or confirmed by the
  user, never by keyword).

## Why this card exists (T264, 2026-10-20)

T264 built the gold set from MIBiG 4.0 gene functions (`tests/fixtures/annotation/`). MIBiG 4.0 records a gene function
for 151 genes of 32 active fungal entries only, and for 5 genes of the card's 13 compounds (viriditoxin; gliotoxin's only
entry is retired, fumigermin and xanthocillin have none, the other nine entries record no gene function). No fungal gene
carries `Resistance/immunity` or `Other`, so `resistance_immunity` and `other_enzymatic` have no gold label; and MIBiG
records no gene function for the lovastatin, compactin, mycophenolic acid, aspterric acid or fellutamide B entries.

## Decision needed

1. Whether to add labels from a second source. Candidate: Swiss-Prot reviewed fungal proteins of these clusters whose
   `FUNCTION` / `PATHWAY` comments carry experimental evidence (ECO:0000269), each role assigned by the user (or proposed
   by the card and confirmed by the user), never by keyword; `curation_status=confirmed` only after that review.
2. Or keep the MIBiG-only gold set and let T282 report `resistance_immunity` and `other_enzymatic` as not benchmarked.

## Task card (if 1 is chosen)

Files: `tests/fixtures/annotation/make_gold_set.py` (a third source with its pins), `gold/gold_expected.tsv`,
`gold/leakage.tsv`, `README.md`, `tests/test_annotation_fixtures.py`, `docs/bgc_annotate.md` §10.

Do: pin each Swiss-Prot entry by accession and entry version (UniSave), record its evidence code and the sentence the
role rests on, add the rows with `label_source=uniprot` and `curation_status=auto`, and stop for the user's review again.

Verify:

```bash
python -m pytest tests/test_annotation_fixtures.py -q && python -m pytest -m "not integration" -q && ruff check src workflow tests
```

## Outcome

(empty until the card is run)
