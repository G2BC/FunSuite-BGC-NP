# T811 · BGC Annotate exports: every CAZy family of a gene, CBM modules included

**Status:** done (t811-exports-carry-every-cazy-family-of-a-gene; `fs_cazy_families` in the annotated and final GFF3 and GenBank, `cazy_families` in the annotated gene table and the final `genes.tsv`; replay of the kept Fusarium run: HG530_003977 `GH55,CBM50` in all six files, the exports differ from the base by the field alone; unit tier 14,509 passed, 6 failed in 2 unrelated files that pass alone; web `npm test` 3,757 passed; `gt gff3validator` valid; the web UI was not rendered, no page changed)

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

## Outcome

Built on the branch `t810-cazymes-record-catalytic-family-and-cbm-modules` (348da0b2), branch `t811-exports-carry-every-cazy-family-of-a-gene`.

- **One name, one function.** `consolidation/models.py` gains `GENE_ANNOTATION_EXPORT_FIELDS` `fs_cazy_families` right after `fs_subclass`, and `cazy_families_text()` (`CAZY_FAMILIES_SEPARATOR` `,`), the one place the list becomes text. `gene_annotation_export_facts` writes
  the value only for a non-empty list, so a gene with none (`[]`) and a gene with none assessed (`null`, a report written before T810) write nothing, as the exports' rule says (an attribute with no value is not written).
  That one change reaches every file that writes a gene's summary: the annotated GFF3 (`etl.py`), the per-BGC GenBank files and the final GenBank (`genome_io.add_gene_annotation_qualifiers`), and the final GFF3 (`final_gff3.gene_lines` copies every `fs_*`
  qualifier of the final GenBank). In the GFF3 the value is one attribute with the comma percent-escaped (`GH55%2CCBM50`), exactly as `fs_ec` is.
- **The two tables.** `bgc_annotate/export.py`: `ANNOTATION_FEATURE_COLUMNS` gains `cazy_families` right after `subclass` and `AnnotationFeature.cazy_families` (`tuple | None`: the reader keeps `()` and `None` apart; `cells()` writes the text, empty for both).
  `final_output.py`: `GENE_COLUMNS` gains `cazy_families` right after `protein_class` (`genes.tsv`), and the README lines (`final_genes.readme_lines`) say what the column and the qualifier are.
- **A choice the card left open: the separator.** The gene tables join their other lists with `;`, the card asks for `GH55,CBM50` in the table, the GFF3, the GenBank and `genes.tsv` ("Done when"), so the table cell is comma separated too, the one list of those tables that is
  (so the value reads the same in every file; no family id holds a comma or a semicolon). Said in the data dictionary (§8.K, the reader's column) and in the README line.
- **Docs.** `docs/data_dictionary.md` (§8.K: the `fs_cazy_families` row, the reader's `cazy_families` column, the final-output paragraph), `docs/bgc_annotate.md` §6.3 item 5 (the exports paragraph) and the exports item, `docs/cli.md`, `docs/features_and_rules.md` BA-40,
  `docs/results_layout.md`, `CLAUDE.md`.
- **Tests.** `TestTheCazyFamiliesInTheExports` of `tests/test_annotation_export.py` (6, plus an `integration` twin that runs `gt gff3validator` on the annotated GFF3): the field is named once in the three lists next to its subclass; a gene with a catalytic family and a module
  (`GH55,CBM50`), one with none (`[]`) and two from a report written before T810 (`null`): the table cell, the GFF3 attribute and the GenBank qualifier of each; the reader keeps `()` and `None`; **the exports of the report equal those of the same report with
  `cazy_families` unrecorded but for the column, the attribute and the qualifier** (the BGC table byte for byte). `test_the_final_output_carries_every_cazy_family_of_a_gene_t811` of `tests/test_final_output_genes.py` (genes.tsv, the final GenBank, the final GFF3 and the
  README). `web/src/tests/dataIngestion.test.mjs` (the T280 block pins the name list of `GENE_ANNOTATION_EXPORT_FIELDS`, and that every reader column is documented).
- **Live check (the replay of T810, not a re-run).** `runner._reconcile` on the read-only copy of the kept *Fusarium avenaceum* tree (1,685 genes, 81 BGCs, 25 s), the replayed report written to scratch with `write_annotation_exports` and, over a sample tree made from it, `export_final_output`
  (21 s). **HG530_003977 has `GH55,CBM50` in the annotated gene table, in the annotated GFF3 (`fs_cazy_families=GH55%2CCBM50`, `fs_subclass=GH55`), in its cluster's GenBank (`BGC_049_JABCRA010000003.1.gbk`, `/fs_cazy_families="GH55,CBM50"`, `/fs_subclass="GH55"`), in the final `genes.tsv`,
  the final GenBank and the final GFF3**; the three other CBM genes read `CE1,CBM1`, `GH15,CBM20` and `GH142,CBM13`; 76 genes carry a value in every file (T810's 76) and a gene with none (HG530_000574) has an empty cell and no attribute or qualifier. Base commit 348da0b2 against this branch on
  the same report: the same 85 files, 40 byte-identical (the BGC table among them), the gene table equal but for the column, the annotated GFF3 equal once the 76 attributes are removed, and all 81 cluster GenBank files equal once the qualifier is removed. `gt gff3validator` (GenomeTools 1.6.6,
  `funsuite-minimap2`) says "input is valid GFF3" for the annotated and the final GFF3 (its `##sequence-region` warnings for the annotated file are the consolidation writer's, unchanged).
- **Verify.** `ruff check src workflow tests` 0 findings. `pytest -m "not integration"` over `tests` (root env, `PYTHONPATH=<worktree>/src`, 34 min): 14,509 passed, 236 deselected, **6 failed**, none in a file this card touches: 4 of `tests/test_funvfpred_retrain.py::TestTheOverlapOfQueries`
  (each hit its own 10-minute `ToolTimeoutError` inside the full run) and 2 of `tests/test_starbase_batch.py` (the Ctrl-C tests); both files pass alone on this branch (`97 passed`, 35 s). The files of the card and the export and final-output tests
  (`test_annotation_export.py`, `test_final_output*.py`, `test_final_gff3_matches.py`, `test_consolidated_gff3.py`, `test_features_and_rules.py`, the product-name, resistance, virulence and taxon-relation export tests): 659 passed. `npm --prefix web test`: 3,775 tests, 3,757 passed, 0 failed, 18 skipped
  (the same as T810). Not run: `npm run build` (no web source changed), `scripts/local_ci.py` (not in the card's Verify), the Snakemake gates (no workflow file changed).
