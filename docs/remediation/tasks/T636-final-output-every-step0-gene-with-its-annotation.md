# T636 · Final output: every Step 0 gene with its annotation and CoreFinder label in `genes.tsv`, the GenBank and the GFF3

**Status:** done (t636-final-output-every-gene, see the commit of T636; unit tests, ruff, `gt gff3validator` and a live merge-reports + export on a copy of SSB000756.1; the SSB000034.1 case is covered by a synthetic test: that tree no longer exists)

**Feature:** Final output (`final_output.py`, `final_gff3.py`, `h_final_output/`) · T614 (every Step 0 protein annotated) · T612 (complete final output)

The user's requirement: "ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2" (the user, 2026-11-01).

T614 annotates every Step 0 gene in BGC Annotate, and CoreFinder labels every gene of a sequence of at most 127 CDS. The **final output does not carry that annotation for genes outside the BGCs.** `gene_rows` (`final_output.py:298`) loops over `bgcs[].genes` only. The GenBank/GFF3 writer (`write_final_genbank_and_gff3`, line 118) writes the gene models of all genes but the annotation qualifiers of BGC genes only. No file carries a CoreFinder label.

## Evidence (SSB000756.1, run at `main` `2bfe90fe` (2026-11-01 04:26 CET), finished 2026-11-01 07:16 UTC)

- Step 0 kept 35 genes. `d_step2_bgc_annotate/bgc_annotate.json` holds 35 `GeneAnnotation`s, 34 with empty `bgc_ids` (roles: starship_machinery 3, regulation 4, tailoring 2, other_enzymatic 1, unknown_conserved 16, unknown 9).
- `metadata.corefinder.sequences[0]`: `cds_count` 35, `status` ran, `genes_labelled` 35 (1 in BGCs, 34 outside).
- The merged JSON has `genes_outside_bgcs` = 34.
- `h_final_output/SSB000756.1.genes.tsv` has **1 row** (g00090, the gene of BGC_001). It has no CoreFinder column.
- `h_final_output/SSB000756.1.gff3`: 35 `gene` lines. The BGC gene reads `ID=SSB000756.1_g00090;locus_tag=SSB000756.1_g00090;bgc=BGC_001_SSB000756.1`; an outside gene reads `ID=SSB000756.1_g00020;locus_tag=SSB000756.1_g00020` and nothing else.
- `h_final_output/SSB000756.1.gbk`: 35 CDS. g00090 carries `/fs_role`, `/fs_level`, `/fs_integrity`, `/fs_method`, `/note`, `/product`; g00020 carries only `/locus_tag`, `/codon_start`, `/transl_table`, `/translation`. The same holds for all 34 outside genes.

## Task

1. **`genes.tsv`**: one row per Step 0 gene for a Step 0 input. A gene in a BGC keeps its row per BGC as today. A gene outside every BGC gets one row with `bgc_id` empty. Add the columns `in_bgc` (`yes`/`no`), `corefinder_label` (BGC-Finder's per-CDS label: `biosynthetic`, `biosynthetic-additional`, `other`, `regulatory`, `transport`; empty with a reason column `corefinder_status` when not labelled) and `corefinder_scope` (`sequence`, or `window` after T637). A genome input (no Step 0) writes the table as today plus the new columns, empty.
2. **GenBank and GFF3**: every annotated gene gets the same qualifiers/attributes as a BGC gene (`fs_role`, `fs_level`, `fs_integrity`, `fs_method`, `product`, `gene` when named, the `note`), whether or not a BGC lists it, plus the CoreFinder label (a qualifier name consistent with the existing `fs_*` naming, for example `fs_corefinder_label`, decided in the PR and documented). Region features are unchanged.
3. `README.txt` of `h_final_output`, `docs/data_dictionary.md` and `docs/results_layout.md` describe the rows, the columns and the qualifiers.
4. Reports written before the card still export (AGENTS.md constraint 6): a report without `genes_outside_bgcs` writes BGC genes only and says so in `README.txt`.
5. Tests (unit tier): a tiny synthetic Step 0 report with 3 genes (1 in a BGC, 2 outside): `genes.tsv` has 3 gene rows with the right `bgc_id`/`in_bgc`/CoreFinder cells; the GenBank and GFF3 carry the annotation attributes on all 3; a genome report is unchanged apart from the new empty columns.

## Files

`src/funsuite_bgc_np/final_output.py`, `src/funsuite_bgc_np/final_gff3.py` (or the module that writes the gene lines), `tests/test_final_output*.py`, `docs/data_dictionary.md`, `docs/results_layout.md`.

## Acceptance

`funsuite merge-reports` then `funsuite export` on a **copy** of `results/SSB000756.1` (no tool re-run): `genes.tsv` lists 35 genes (34 with empty `bgc_id`). The GenBank and GFF3 carry `fs_role`, `fs_level`, `product` and the CoreFinder label on all 35. The counts equal Step 0's kept genes (35) and `bgc_annotate.json`'s `GeneAnnotation`s (35). A copy of `results/SSB000034.1` (whole-sequence BGC) lists its 30 genes as before, now with the CoreFinder columns.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Decided

- The qualifier and GFF3 attribute of CoreFinder's label is `fs_corefinder_label` (beside BGC Annotate's `fs_*`), written when CoreFinder labelled the gene and never otherwise.
- The new `genes.tsv` columns end the table (`in_bgc`, `corefinder_label`, `corefinder_status`, `corefinder_scope`), so a reader by position still reads the old ones. `corefinder_label` is `GeneFeature.annotations["corefinder_function"]`, the label `etl.apply_corefinder_labels` recorded (BGC-Finder's own words); `corefinder_status` is `labelled` or `<state>: <reason>` from `metadata.corefinder` (`skipped` with the sequence's reason, `failed`, `not_labelled`, `not_run`); `corefinder_scope` is `sequence` for a Step 0 run, `bgc` for a per-BGC run, empty without a label (T637 will write `window`).
- A genome input: the columns are filled only where the report records a CoreFinder label (a per-BGC run: scope `bgc`); a genome report that records no CoreFinder run has them empty, as the card asked. CoreFinder is opt-in there, so its absence says nothing; for a Step 0 input the same absence is `not_run`.

## Outcome

- `src/funsuite_bgc_np/final_genes.py` (new): `corefinder_facts(data)` (label, status, scope by locus tag, read from the report, never inferred) and `readme_lines(data)`. `final_output.gene_rows` lists the genes of the BGCs (one row per BGC) and then `genes_outside_bgcs` (empty `bgc_id`, `in_bgc` `no`) with the four new columns; `write_final_genbank_and_gff3` adds `/fs_corefinder_label` to each labelled CDS (the GFF3 takes every `fs_*` value of the CDS, so the attribute follows); `export_consolidated_genbank` now also reads the summaries of `genes_outside_bgcs` (the consolidation's own report carries none, so BGC Mining's GenBank keeps its bytes); `final_gff3.gene_lines` writes `fs_note` when the CDS has `fs_role` (it keyed on any `fs_*`, which the CoreFinder label alone would now satisfy).
- A report with no `genes_outside_bgcs` (a genome input, or a Step 0 report written before T614) exports the BGC genes alone and `README.txt` says so; `README.txt`, `docs/data_dictionary.md` §16, `docs/results_layout.md` and `CLAUDE.md` describe the rows, columns and qualifiers.
- Tests (`tests/test_final_output_genes.py`, `tests/final_genes_testkit.py`, a 3-gene synthetic sample, 0.15 s): 3 gene rows with the right `bgc_id` / `in_bgc` / CoreFinder cells; GenBank and GFF3 carry `fs_role`, `fs_level`, `fs_integrity`, `product`, the note and `fs_corefinder_label` on all 3 genes, `bgc=` on the BGC gene only; a gene CoreFinder did not label, a skipped sequence, a failed run and an unrecorded run say why; a genome report keeps its rows with the new columns empty; a per-BGC CoreFinder run has scope `bgc`; an older Step 0 report exports BGC genes and says so; the whole-sequence BGC (T589, the SSB000034.1 case) lists every gene once and nothing is outside.
- Live check (no tool re-run, this branch's code, `PYTHONPATH` on the worktree): a copy of `results/SSB000756.1`, `funsuite merge-reports` then `funsuite export`: `genes.tsv` 35 rows (1 with `BGC_001_SSB000756.1`, 34 with empty `bgc_id`), every row `labelled` / `sequence` (g00100 and g00280 `biosynthetic-additional`, the rest `other`); the GenBank has 35 CDS with `/fs_role`, `/fs_level`, `/product` and `/fs_corefinder_label`; the GFF3 has 35 genes whose first CDS line carries `fs_role`, `fs_level`, `product` and `fs_corefinder_label`; `gt gff3validator`: input is valid GFF3. Before: 1 row, no CoreFinder column, annotation on one CDS.
- Not done: the window labels of a sequence over 127 CDS (T637); the coverage count and its status (T638).

- **Integration (2026-11-01, branch `release-2026-11-01-starships`):** with T637 merged, a gene a window of a long Step 0 sequence labelled (`annotations.corefinder_window`) prints `corefinder_scope` `window`; the run-level `metadata.corefinder.scope` stays `sequence` (`final_genes.corefinder_facts`, test `test_a_gene_a_window_labelled_has_the_window_scope`).
