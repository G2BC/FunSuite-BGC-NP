# T636 · Final output: every Step 0 gene with its annotation and CoreFinder label in `genes.tsv`, the GenBank and the GFF3

**Status:** todo (gap against T614 and T612; part of the user's requirement of 2026-11-01; proposed by Claude Science against `main` `2bfe90fe` (2026-11-01 04:26 CET))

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

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
