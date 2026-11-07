# T731 · What T535 left of the taxon relation: `level_independent` in the gene table and the final output, "same assembly" for `self_match`, KnownClusterBlast hits under the hold-out

**Status:** todo (split off T535 on 2026-11-07, which built its items 2-5; nothing here is built; no decision is needed to start the first two items, the third and fourth are the user's to confirm)

**Feature:** BGC Annotate · exports, `kcb_entry_taxon`, hold-out · scientific audit C03 · decisions 56 and 57

Python + web contract · effort S · depends on: T535, T441 part (a)

This file is self-contained. Board protocol as for every card (one worktree, one commit, no download at run time, numbers in `TOOL_DEFAULTS`, old reports load).

## Why

T535 put the two numbers (`level` and `level_independent`) in the GFF3, the GenBank files and the BGC table, in the dashboard and in the BGC Annotate page, and the taxon relation on KnownClusterBlast's
hits and on the standalone `funsuite refhits` table. Four things next to them were outside the card's list and are left, each small:

1. **The gene table and the final output carry no `level_independent`.** `exports/fungi_bgc_annotated_genes.tsv` (`ANNOTATION_FEATURE_COLUMNS`, `AnnotationFeature`, the reader of the steps after BGC Annotate) has
   `level` and no `level_independent`, so the one gene-level export a spreadsheet user opens lacks the second number the GFF3 has. The final output (`h_final_output/<sample>.genes.tsv`, `<sample>.bgc_summary.tsv`'s
   `annotation_level_counts`) has neither the gene's nor the cluster's. Add `level_independent` after `level` (and `level_counts_independent` beside `annotation_level_counts`), through
   `models.py` -> `export.py` / `final_genes.py` / `final_output.py` -> `docs/data_dictionary.md` §8.K and §16 -> `dataIngestion.test.mjs`; the tests that pin the column lists
   (`test_annotation_export.py`, `test_resistance_block.py`, `test_product_names.py`, `test_final_output_genes.py`) move with them.
2. **The web's line counts every annotated gene of the run.** `metadata.reconciliation.donor_independence` is made over all genes (a Gene Prediction input's genes outside every cluster included), while the dashboard card's
   "Genes per evidence level" list is the clusters' genes. For a genome input they are the same genes; for a Step 0 input the E1 of the line can exceed the list's. Either record the clusters' E1 and the others' apart in the
   block (`e1.in_bgcs`, `e1.outside_bgcs`, reconciliation) or word the line "(all genes of the run)" in the Step 0 case; the tooltip says it today.
3. **`self_match` is the taxid half of the audit's flag.** The audit defines it as "the same NCBI taxid or the same assembly / BioSample". The entry's locus accession is in the curated MIBiG table (`loci[].accession`,
   `third_party/curated_bgc/mibig_entries.jsonl`) and the genome's record ids are in the consolidated report; a KnownClusterBlast hit to an entry whose locus lies on the genome's own record is the genome's own cluster
   whatever the entry's taxid says (an entry curated under a species name only). Compare the two (version suffix taken off) in `kcb_entry_taxon.entry_taxon_qualifiers` and set `self_match` true with the basis
   `same_locus_record`. **The user confirms** that a shared record id counts, and whether it makes the relation `R0` or leaves the relation to the taxa.
4. **KnownClusterBlast hits are not held out.** T441 part (a) lists them in `not_held_out`: `consolidation`'s `mibig_top_hit`, `context_ingest`'s `mibig_hit` rows and the analogue reconciliation picks. They carry the relation now,
   so `--holdout species|genus` (and `--exclude-reference-taxon`) can leave out the rows of an excluded relation or taxon before the analogue is chosen, as T607's rule does for the curated entries. Chemical Structure's analog hit
   reads `mibig_top_hit` of BGC Mining and cannot be held out from BGC Annotate; say so in the record, or take the user's decision on whether the hold-out stops at BGC Annotate's rows.

## Verify

`python -m pytest -m "not integration" -q` · `ruff check src workflow tests` · `npm --prefix web test` · `npm --prefix web run build`

## Outcome

*Written by the session that runs this card.*
