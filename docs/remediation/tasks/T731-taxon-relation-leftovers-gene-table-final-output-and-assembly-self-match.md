# T731 · What T535 left of the taxon relation: `level_independent` in the gene table and the final output, "same assembly" for `self_match`, KnownClusterBlast hits under the hold-out

**Status:** items 1, 3 and 4 done (branch t731-t737-t723-holdout-kcb-own-strain-min-n, the `T731 item 4` commit; item 1 and the offline half of item 3 are the earlier commit of branch t512-t507-t510-reference-reading-small-follow-ups; item 4 is board decision 83, the user's decision of 2026-11-07; verified by `tests/test_kcb_holdout.py` (13 tests, 8 mutants killed) and the neighbouring suites, not on a real tree); item 2 (the web's E1 line on a Step 0 input) done on branch t729-t731-web-small-batch, the `T731 item 2` commit (the card's first option: `e1.in_bgcs` / `e1.outside_bgcs` recorded apart; verified by `TestDonorIndependence` (12 tests, 3 new, one with 5 mutants of the split), the real-record web tests (16 mutants of the reader, 7 new) and the guideline block (6 new mutants), and a headless-Chrome render at 1280 and 390 px, light and dark, base against fix; not run on a real Step 0 tree); what remains of item 3 is another contig of the same assembly or another assembly of the same BioSample, which needs an NCBI assembly lookup at setup and is not built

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
   `same_locus_record`. **The user confirms** that a shared record id counts, and whether it makes the relation `R0` or leaves the relation to the taxa. *(Decided 2026-11-07, board decision 83: it counts, and the relation is `R0`; see the Outcome.)*
4. **KnownClusterBlast hits are not held out.** T441 part (a) lists them in `not_held_out`: `consolidation`'s `mibig_top_hit`, `context_ingest`'s `mibig_hit` rows and the analogue reconciliation picks. They carry the relation now,
   so `--holdout species|genus` (and `--exclude-reference-taxon`) can leave out the rows of an excluded relation or taxon before the analogue is chosen, as T607's rule does for the curated entries. Chemical Structure's analog hit
   reads `mibig_top_hit` of BGC Mining and cannot be held out from BGC Annotate; say so in the record, or take the user's decision on whether the hold-out stops at BGC Annotate's rows.

## Verify

`python -m pytest -m "not integration" -q` · `ruff check src workflow tests` · `npm --prefix web test` · `npm --prefix web run build`

## Outcome

*Items 1 and 3, 2026-11-07.*

**Item 1 (done).** `level_independent` is in the gene table (`AnnotationFeature.level_independent` and `ANNOTATION_FEATURE_COLUMNS`, right after `level`; `exports/fungi_bgc_annotated_genes.tsv`) and in the final output:
`<sample>.genes.tsv` (`GENE_COLUMNS`, after `level`) and `<sample>.bgc_summary.tsv` (`annotation_level_counts_independent`, after `annotation_level_counts`: `E1=n;E3=n` for the levels with a gene, the same form; empty when any gene of the BGC was not
assessed). An empty cell is "not assessed" or a report from before T437, never a copy of `level`. The final GenBank and GFF3 carry `fs_level_independent` since T535. The contract needs no change (the fields exist in `models.py`,
`bgc.ts` and the dictionary); `docs/data_dictionary.md` §8.K and §16 and `docs/bgc_annotate.md` (the T535 bullet) are updated. The tests that pin the column lists compare with the constants and move with them.

**Item 3 (done, the offline half; user's decision of 2026-11-07, board decision 83).** The user decided that "same assembly / BioSample" counts as a self-match, and confirmed that the relation is `R0` ("Keep R0": T437 defines R0 as the genome's own record).
`kcb_entry_taxon.entry_taxon_qualifiers` compares the entry's locus accessions (`loci[].accession` of the curated MIBiG table) with the genome's own record ids, the scaffolds of the BGCs in the run's scope
(`runner._stamp_kcb_entry_taxa` passes them to `CuratedMatchAnnotator.stamp_kcb_hit_taxa`), the version suffix taken off on both sides. A shared record gives `taxon_relation` `R0` (`own_record`), `taxon_relation_basis` `same_locus_record`,
`non_independent` true, `self_match` true with the new `self_match_basis`, `same_locus_record` (the matched loci) and `taxon_relation_by_taxa` (what the taxa said); it needs no taxonomy, so a genome with no taxon is `R0` too. The summary
`mibig_hit_taxon_relation` counts `rows_self_match_same_locus_record` and its `rule_version` is 2. `taxon_relation.BASIS_SAME_LOCUS_RECORD` joins `SELF_MATCH_BASES`. A change of a stamp on the rows the runner writes: no search, no cache key or reading key moves.
On Af293 it changes nothing today: the gliotoxin entry BGC0003307 is curated on `AY838877.1` and the RefSeq records are `NC_0071xx`, so its relation stays the taxa's `R1`.

*What remains of item 3:* another contig of the same assembly, or another assembly of the same BioSample, is not matched. It needs an NCBI assembly lookup at setup (the assembly's records and the BioSample's assemblies, pinned by content like T609's retired
entries) and a lookup of each entry's locus accession against them; it is not built, and a card for it needs the user's go because it adds a setup-time download.

**Item 4** (KnownClusterBlast hits under the hold-out) waited for the user's decision on whether the hold-out stops at BGC Annotate's rows; see below.

*Item 4, 2026-11-07 (board decision 83: `--holdout species|genus` stays a benchmark-only mode, off in every normal run, and also removes KnownClusterBlast's MIBiG hits of the excluded relation or taxon before the analogue is chosen; Chemical Structure's analog hit, read from BGC Mining, cannot be held out and says so).*

**Item 4 (done).** Under `--holdout species|genus` and `--exclude-reference-taxon` the `mibig_hit` rows of `context_ingest` whose MIBiG entry has an excluded taxon relation (or lies in an excluded taxon) are left out
**by the one rule of `reference_holdout.py`**: `HoldoutFilter.kcb_verdict` is `HoldoutFilter.taxon_verdict` on the entry's relation and taxid (`kcb_entry_taxon.entry_taxon_qualifiers`, so an entry on one of the genome's own
records is `R0` and goes with the mode), and `HoldoutFilter.verdict` (the DIAMOND path) calls the same `taxon_verdict` before its neighbour rule (a test checks the two agree for every relation and taxon). `kcb_entry_taxon.hold_out_rows` applies it in two places:
`curated_match` on the rows it reads (`CuratedMatchAnnotator.hold_out_kcb_rows`, before `decide_bgc`) and the runner once the taxon relation is written (`_stamp_kcb_entry_taxa`), which removes the same rows from `context_ingest`'s
table and from what reconciliation reads, so `mibig_analogue` is chosen among the rows that stay. The tally is T441 (a)'s (`HoldoutTally.note`, shared with the DIAMOND path; a *query* is a BGC) and the record is
`annotator_summaries.context_ingest.mibig_hit_holdout` (`HoldoutFilter.kcb_record`: `applied`, the request, the tally, `bgcs_left_without_a_row`, `neighbour_rule` = not applicable, since a hit has no identity, `limits`, `not_held_out`).
`not_held_out` now says that BGC Mining's own `mibig_top_hit`, which Chemical Structure's analog hit reads, cannot be held out from BGC Annotate. If `curated_match` did not finish the rows cannot be judged and stay, recorded as `applied: false` with the reason (never an
empty tally). `HOLDOUT_RULE_VERSION` is 2. Production (`none`) writes no key and the tables are the same bytes (a test). A limit, recorded: a BGC that loses its row does not gain the hit ranked second, which `context_ingest` never wrote as a row, so a held-out
KnownClusterBlast result is a lower bound. `context_ingest`'s own `known_cluster` summary describes BGC Mining's hits as made and is not recomputed.

**Item 2 (done, 2026-11-07, branch t729-t731-web-small-batch; the card's first option).** `reconcile._independence_summary` writes, beside the four E1 counts of the whole run (unchanged), the same four for the genes of the BGCs
(`donor_independence.e1.in_bgcs`) and for the genes no BGC lists (`e1.outside_bgcs`, from `GeneAnnotation.bgc_ids`; a Step 0 input annotates them too, T614; all zeros for a genome input), through the new `_e1_counts`. The web's one reader,
`utils/annotationRecord.ts` `donorIndependence()`, counts the clusters' genes when the report records them apart (`scope` `clusters`: the line sits beside the lists of the clusters' genes, "Genes per evidence level") and adds, only where the
run has an E1 gene outside every cluster, "· outside the clusters: E1 30 · 10 without same-strain or same-species donors" from `outside_bgcs`; the tooltip says the numbers are the clusters' (`DONOR_INDEPENDENCE_TITLE_CLUSTERS`). A report written
before the split has neither key, reads as the whole run (`scope` `run`) with the old tooltip, and nothing else about it changes. Reproduced first: on a Step 0 style record of five E1 genes (two in a BGC, three outside) the base build printed
"E1: 5 · 2 without ..." on the dashboard card and the BGC Annotate page at 1280 and 390 px, light and dark, for a cluster that holds two; the fix prints "E1: 2 · 1 without ... · outside the clusters: E1 3 · 1 without ... · 1 not assessed" (no sideways
scroll at 390 px, 13.33 px text, slate-800 / slate-200), the same record with the two groups taken out prints the old line, and a genome record prints what it did. `docs/bgc_annotate.md` (T535 item 4), the data dictionary (J3) and CLAUDE.md say it;
`donorIndependence.records.json` is regenerated by the real reconciliation (the five old cases equal the old file but for the two new keys; a new `step_zero_clusters_and_outside` case); the donor-independence web test, the T535 block of
`frontendGuidelines.test.mjs` (the helper reads `in_bgcs`, no component does) and `TestDonorIndependence` (a split case, a genome case with zeros, five mutants of the split) pin it. `tests/test_annotation_reconcile.py`'s `run()` now accepts a gene `bgcs` does not list (a gene outside every BGC).
