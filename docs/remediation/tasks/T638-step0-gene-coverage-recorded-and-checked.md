# T638 · A Step 0 run records and checks that every kept gene is annotated (BGC Annotate and CoreFinder) and exported

**Status:** todo (part of the user's requirement of 2026-11-01; proposed by Claude Science against `main` `2bfe90fe` (2026-11-01 04:26 CET))

**Feature:** Final output · step status (`final_output.py`, `final_report`, the step-status contract of T547)

The requirement "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2" (the user, 2026-11-01) needs a check that holds on every run, not only a property of today's code. Today nothing compares the number of genes Step 0 kept with the numbers BGC Annotate annotated, CoreFinder labelled and the final output wrote. T636 shows they can differ: SSB000756.1 has 35 kept, 35 annotated, 35 labelled and 1 in `genes.tsv`.

## Task

1. For a Step 0 input, compute `gene_coverage` when the final output is written. It records: `step0_kept`, `step2_annotated` (`GeneAnnotation`s with a role), `corefinder_labelled` (with the reason when a sequence was not labelled), `genes_tsv`, `gbk_annotated` and `gff3_annotated` (genes whose annotation qualifiers are present), and the locus tags missing from each count. Each count is set against Step 0's kept genes.
2. Write it into `final_report` (`SSB*.json`), `genome_summary.tsv` and `starship_summary.tsv` (columns `genes_kept`, `genes_annotated`, `genes_corefinder_labelled`, `gene_coverage_complete`), and `README.txt`.
3. When any count is short, the final output's status is `degraded`, with the reason naming the missing locus tags (the step-status contract of T547), and the run log says so in one line. Recommended: `degraded`, not `failed`, because every other result of the run is still valid.
4. A genome input writes no `gene_coverage` (not applicable), and older reports load unchanged.
5. Tests (unit tier): a synthetic 3-gene Step 0 tree that is complete gives `gene_coverage_complete = true`; the same tree with one `GeneAnnotation` removed gives `degraded`, naming that locus tag.

## Files

`src/funsuite_bgc_np/final_output.py`, `src/funsuite_bgc_np/consolidation/models.py` (the report fields), `tests/test_final_output*.py`, `docs/data_dictionary.md`.

## Acceptance

On a copy of `results/SSB000756.1` exported with T636 (and T637 if decided): `gene_coverage` = 35 / 35 / 35 / 35 / 35 / 35 and complete. The same copy exported with T636 reverted reports `genes_tsv` = 1 and `degraded`, naming the 34 locus tags.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
