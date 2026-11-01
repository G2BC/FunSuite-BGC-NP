# T638 · A Step 0 run records and checks that every kept gene is annotated (BGC Annotate and CoreFinder) and exported

**Status:** done (t636-final-output-every-gene, see the commit of T638; unit tests, ruff and a live merge-reports + export on a copy of SSB000756.1, with and without T636; the web job's warning is not exercised by a test)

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

## Decided

- 2026-11-01: the user first answered "failed" (item 3), then said the question was misread; the recommended `degraded` applies (orchestrator, on the user's correction). A coverage shortfall makes the final output `degraded`, names the missing locus tags, writes every file and leaves the exit code unchanged. The level is the one constant `final_genes.GENE_COVERAGE_SHORTFALL_LEVEL`.

## Outcome

- `final_genes.gene_coverage` (+ `step0_kept_genes`, `coverage_cells`, `coverage_readme_lines`, `coverage_line`): for a Step 0 input (`metadata.input_from_step` `gene_prediction`) `funsuite export` counts the genes Step 0 kept (its own `gene_prediction.json` `genes`) against the report's `GeneAnnotation`s with a role, CoreFinder's labels, the rows of `genes.tsv` and the two written files, which are read back (a CDS counts as annotated when it carries `fs_role` and, for a labelled gene, `fs_corefinder_label`). The record (`step0_kept`, `step2_annotated`, `corefinder_labelled`, `genes_tsv`, `gbk_annotated`, `gff3_annotated`, `missing` locus tags per count, `corefinder_reasons`, `complete`, `status`, `summary`) is `final_report.gene_coverage` of `<sample>.json` (schema `$defs/geneCoverage`, `docs/data_dictionary.md` §16), and the four columns `genes_kept`, `genes_annotated`, `genes_corefinder_labelled`, `gene_coverage_complete` are in `genome_summary.tsv` and (but `genes_kept`, which it already had) `starship_summary.tsv`; `README.txt` says what they are and, for this run, the summary. A genome input has no `gene_coverage` and empty columns; a final JSON written before T638 loads unchanged. Step 0's report missing from the tree is a shortfall too (`step0_kept` null: the check cannot be made).
- A shortfall: `funsuite export` prints `⚠ Final output degraded — Gene coverage incomplete: ...` (the icon and shape of the end-of-step lines; the first 8 locus tags of each shortfall, counts that lack the same genes named once; the whole list is `missing`) and exits 0; a web job (`pipeline_runner.py`) adds the same line to its log and warnings; the files are written and kept. Snakemake's `final_output` rule needs nothing: the exit code is 0. What I found about exit codes: a step with a recorded `failed` level and written output exits 1 only for Step 0 and BGC Annotate (`docs/data_dictionary.md` §13: "Exit codes are unchanged" for the others); `degraded` exits 0 everywhere. I added no exit rule for `degraded`; the CLI branch `failed -> exit 1` exists so that flipping the constant has the Step 0 / BGC Annotate behaviour (Snakemake would then also have to keep the files of a failed rule, which it removes: not built, because the decision is `degraded`).
- `genome_summary.tsv` is now written after the GenBank and GFF3 (it needs the coverage); its manifest position moved, its content apart from the new columns did not.
- Tests (`tests/test_final_output_coverage.py`, the tiny 3-gene Step 0 tree of `final_genes_testkit`, 0.4 s): complete -> `gene_coverage_complete` true everywhere, schema-valid, exit 0; one `GeneAnnotation` removed -> `degraded` naming `S_g3` in the three counts that lack it (the GenBank and GFF3 are read back), the line printed, files written, exit 0; a report that records no outside genes (T636 reverted) -> genes_tsv / gbk / gff3 1 of 3 naming the 2 tags; a skipped CoreFinder sequence -> `corefinder_reasons` with the recorded reason; Step 0's report missing -> cannot be checked; a genome input -> no `gene_coverage`, empty columns; the schema catches a broken block.
- Live check (no tool re-run, this branch's code): a copy of `results/SSB000756.1`, `funsuite merge-reports` then `funsuite export`: `gene_coverage` 35 / 35 / 35 / 35 / 35 / 35, `complete` true, `status` `complete`, `genome_summary` `35 35 35 true`. The same copy with T636 reverted in a scratch copy of the source (no outside rows, no outside annotation in the GenBank): `genes_tsv` 1, `gbk_annotated` 1, `gff3_annotated` 1, `step2_annotated` 35, `corefinder_labelled` 35, `degraded`, `missing` 34 locus tags in each of the three, exit 0.
- Not done: nothing the card lists. The SSB000034.1 / SSB000352.1 trees no longer exist: a synthetic whole-sequence report covers the case (`tests/test_final_output_genes.py`).
- Gates: `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q`: 10951 passed, 219 deselected, 800 subtests passed (T643 and T636 included, 8 min). `corefinder_scope` prints `metadata.corefinder.scope` as recorded (`sequence` today; T637's `window` will print as is; none recorded is `bgc`), a one-line change to `final_genes.corefinder_facts` made here for that.
