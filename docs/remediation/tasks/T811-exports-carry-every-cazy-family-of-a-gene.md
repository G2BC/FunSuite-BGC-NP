# T811 · BGC Annotate exports: every CAZy family of a gene, CBM modules included

**Status:** todo

**Feature:** BGC Annotate · exports

Python · effort S · depends on: T810 (`GeneAnnotation.cazy_families`) · spec: `docs/bgc_annotate.md` §28 (the exports), `docs/data_dictionary.md`
§8.K; rule BA-40 of `docs/features_and_rules.md`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**.

## Why this card exists

The user decided on 2026-11-18 that "both catalytic family (GH, CE, PL or AA) AND CBM are important to be presented". T810 put every CAZy
family of a gene in its summary (`GeneAnnotation.cazy_families`: the catalytic families first, then the CBM modules) and made the catalytic
family the gene's `subclass`. The exports still write `fs_subclass` only, so a file opened outside the app (GFF3, GenBank, the gene tables)
shows the catalytic family and loses the module.

## What to do

1. The annotated gene table (`bgc_annotate/exports/fungi_bgc_annotated_genes.tsv`), the annotated GFF3 and the per-BGC GenBank files gain
   `cazy_families` / `fs_cazy_families`: the families in the recorded order, comma separated; empty for `[]` and left out for `None` (an
   attribute with no value is not written, the rule of the exports).
2. The final output's `genes.tsv` gains the same column, and its final GFF3 and GenBank the same attribute and qualifier.
3. `ANNOTATION_FEATURE_COLUMNS` / `GENE_ANNOTATION_EXPORT_FIELDS` (or wherever the field lists live) name the field once; a test keeps the
   lists equal where they must be.
4. The written GFF3 still passes `gt gff3validator` where the existing tests run it.
5. Docs: `docs/data_dictionary.md` §8.K and the final-output section, `docs/bgc_annotate.md`, rule BA-40, `docs/results.md` if it lists the
   columns, `CLAUDE.md`.

## Files

`src/funsuite_bgc_np/bgc_annotate/export.py`, `final_output.py`, `final_genes.py`, `final_gff3.py` (where it writes gene attributes),
`docs/data_dictionary.md`, `docs/bgc_annotate.md`, `docs/features_and_rules.md`, `CLAUDE.md`, `tests/test_annotation_export.py`,
`tests/test_final_output*.py`.

## Tests

A gene with a catalytic family and a module, one with none (`[]`), one from a report written before T810 (`None`): the table cell, the GFF3
attribute and the GenBank qualifier of each. A golden of the exports that changes only by the new column.

## Done when

On the replayed *Fusarium* tree (T810's replay) the gene HG530_003977 has `GH55,CBM50` in the annotated gene table, the GFF3 and its
cluster's GenBank file, and `genes.tsv`; a gene with no CAZy family has an empty cell and no attribute.

## Verify

```bash
python -m pytest -m "not integration" -q tests/test_annotation_export.py tests/test_final_output*.py
ruff check src workflow tests
```
