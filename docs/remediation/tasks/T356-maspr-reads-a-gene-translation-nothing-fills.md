# T356 · MASPR's protein lookup reads a gene translation that nothing fills (`_extract_gene_translation`)

**Status:** todo

**Feature:** Chemical Structure (cleanup noticed by T309)

Chemical Structure / MASPR · effort S · depends on: T261 · spec: decision 34 (`GeneFeature.annotations` holds CoreFinder's labels only since T261)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (noted by T309, 2026-10-21, base `origin/main` 5769ba7)

`StachelhausNnRunner._extract_gene_translation` (`src/funsuite_bgc_np/chemical_structure.py`) reads
`GeneFeature.annotations["translation"]`, and `MasprRunner._gene_protein` asks it first for a gene's protein before
the parent CDS translation of the antiSMASH harvest (`harvested_proteins`). No producer has ever written a
`translation` key into `GeneFeature.annotations` (since T261 the field holds CoreFinder's labels only), so in a real run
the first branch is always empty and MASPR's protein window always comes from the harvest. Only the unit tests fill the
key by hand (`tests/test_chemical_structure.py`, the MASPR tests that build `GeneFeature(annotations={"translation":
...})`), so they exercise a path the pipeline never takes. T309 did not touch this area (its card asked to remove or
rewire it only if the area was touched).

## Task card

Files: `src/funsuite_bgc_np/chemical_structure.py` (`_extract_gene_translation`, `MasprRunner._gene_protein`),
`tests/test_chemical_structure.py` (the MASPR tests that set `annotations["translation"]`), `docs/chemical_structure.md`
§4.3 if it mentions the consolidated translation.

Do:
1. Remove `_extract_gene_translation`; `_gene_protein` returns the harvested parent CDS translation (or `None`).
2. Rewrite the MASPR tests to give the protein through the antiSMASH harvest (`antismash_data` entries with `protein`),
   as a real run does; keep every assertion about windows and retries.
3. A/B on the demo NC_007199.1 with `--engine maspr` is optional (MASPR needs `funsuite-maspr`): the calls must be
   identical, since the removed branch never fired.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_chemical_structure.py && ruff check src workflow tests
```

Done when: no code reads `GeneFeature.annotations["translation"]` and the MASPR tests feed proteins the way the
pipeline does.

## Outcome

(empty until the card is run)
