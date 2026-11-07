# T535 · Taxon relation follow-ups: exclude a taxon for benchmarks, the MIBiG search's relation, exports and dashboard counts

**Status:** done (t535-taxon-relation-follow-ups, this commit, off t441a-holdout-mode-and-minimum-n 23d1f209; items 2-5 built, item 1 was T441 (a)'s, item 6 is the PI's; unit tier about 12,500 passed (10,164 up to tests/test_starbase_batch.py, then 2,362 for the 35 files from it on) with only the two known timing Ctrl-C tests of test_starbase_batch failing under load and passing alone, ruff 0, `npm --prefix web test` 2,886 tests / 2,868 pass / 18 skipped / 0 fail, web build ok, snakefmt and `snakemake -n` ok; live: `funsuite refhits --tax-id` on three real Af293 proteins with the installed databases and taxonomy, the relation of the 3,173 installed MIBiG entries to Af293, headless Chrome on a real merged dataset at 1280 and 390 px, light and dark; unverified: the whole-Af293 base-against-branch on the cached tree (it no longer exists) and a KnownClusterBlast row of a real genome tree stamped end to end; leftovers are T731)

**Feature:** BGC Annotate · `reference_homology`, exports, web · scientific audit plan rows 8 and 9 · issue C03 · decisions 56 and 57

Python + web · effort M · depends on: T437 · board decisions 56 and 57

This file is self-contained. Board protocol as for every card (one worktree, one commit, no download at run time, numbers in `TOOL_DEFAULTS`, old reports load).

## Task

1. **`--exclude-reference-taxon <taxid>`** (decision 56, "for benchmarks"; repeatable): `funsuite bgc-annotate`, the Snakemake key
   `bgc_annotate.exclude_reference_taxon` (checked at parse time, `CONFIG_SECTION_KEYS`), not a web option (decision 21). A reference whose lineage contains an excluded taxid
   is left out of the rows when they are read (so it enters `reading_parameters`, no search repeated), and the report says which taxa were excluded and how many hits
   it removed. Reuse `taxon_relation.TaxonResolver`; no new taxonomy reader.
2. **The MIBiG search's relation** (T444): `self_match` / `conspecific_match` on KnownClusterBlast's MIBiG 4.0 hits, from the entry's `taxonomy.ncbiTaxId` and the genome's taxon,
   with `MibigAnalogueHit.taxon_relation` / `non_independent` filled for that source too (T437 fills them for `reference_homology`'s hits only).
3. **Exports:** `fs_level_independent` beside `fs_level` in the GFF3 / GenBank gene summaries and `annotation_level_independent_E1..E5` in the BGC table
   (`GENE_ANNOTATION_EXPORT_FIELDS`, `BGC_ANNOTATION_EXPORT_FIELDS`, the dictionary §8.K, `dataIngestion.test.mjs`, `annotationExports.ts`).
4. **Web:** the dashboard and the BGC Annotate page show both numbers ("E1: 77, 33 without same-strain or same-species donors") from
   `metadata.reconciliation.donor_independence` and `BgcAnnotationSummary.level_counts_independent`, through `utils/annotationRecord.ts` only; a report with none says "not recorded".
5. **`funsuite refhits --tax-id <taxid>`** for the standalone command on a FASTA (it has no genome, so it writes no relation today).
6. The principal investigator reviews `resources/refhits/taxon_synonyms.tsv` (`curation_status: proposed`).

## Verify

`python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, `npm --prefix web test`, `npm --prefix web run build`, and an Af293 base-against-branch on a copy of
the cached tree (every other annotator from its cache).

## Board review (2026-11-04)

Item 1 (`--exclude-reference-taxon`) moves to T441, the same hold-out mechanism. Items 2-5 stay here: `self_match` / `conspecific_match` (absent from `src`), `fs_level_independent` in the exports, the dashboard tiles, `funsuite refhits --tax-id`. Item 6 is the PI's (one session with T348).

### Update (2026-11-07, T441 part (a), branch `t441a-holdout-mode-and-minimum-n`)

Item 1 is built there (`--exclude-reference-taxon`, with `--holdout`; `bgc_annotate/reference_holdout.py`, `docs/bgc_annotate.md` §17 item 17). Item 5 is half done as a by-product: `funsuite refhits --tax-id <taxid>` exists
(for `--fasta`, accepted only with it) and the hold-out reads the genome's relation from it, but the standalone table still writes no relation columns (`taxon_relation`, `non_independent`); that part stays here.

### Update (2026-11-07, items 2-5 built; branch `t535-taxon-relation-follow-ups`)

Items 2, 3, 4 and 5 are built (item 1 is T441 part (a)'s, item 6 the PI's). What was left outside the card's list is T731. **No reading key and no cache key moves** (the production bytes of every annotator's rows, of
`reference_homology`'s reading key and of `context_ingest`'s cache are what they were; what changes is listed in the Outcome).

## Outcome

**Item 2, the MIBiG entry a KnownClusterBlast hit names (the audit's `self_match` / `conspecific_match`).** `bgc_annotate/kcb_entry_taxon.py`: each `mibig_hit` row gains `entry_taxid`, `entry_organism`, `entry_taxid_source`
(`curated_mibig_entry`), `taxon_relation` / `_name` / `_basis`, `non_independent`, `self_match`, `conspecific_match`, `taxon_relation_method` and `taxonomy_snapshot`, so `MibigAnalogueHit.taxon_relation` and
`non_independent` are filled for the KnownClusterBlast source too. KnownClusterBlast's own data records no organism, so the entry's NCBI taxid is the curated MIBiG table's (`taxonomy.ncbiTaxId` of
`funsuite setup --tools curated_bgc`, followed to its current taxid), related to the genome's taxon by `taxon_relation.relate` (one function for every source). `self_match` is the same NCBI taxid (basis `same_taxid*`),
`conspecific_match` the same species (R0-R2; every `self_match` is one); both are `null`, never `false`, when the relation was not assessed. A KnownClusterBlast hit has no per-hit identity, so R0 is never reached
(the genome's own strain is R1). **Where it is made:** by the runner after every annotator is done, in place on `context_ingest`'s rows (`runner._stamp_kcb_entry_taxa`, the pattern of T493 and T605), with the curated
table and the taxonomy that `curated_match` already opened; `context_ingest` still reads the consolidated report alone and needs no taxonomy, and **its cache and its cache key are untouched**; the cache never holds the
qualifiers. A run without `curated_match` leaves the rows as they were and `metadata.annotator_summaries.context_ingest.mibig_hit_taxon_relation` says why (with the counts when it ran). Nothing else moves: no level, role,
class, EC, name or `known_cluster` reads it.

**Item 3, the exports.** `fs_level_independent` beside `fs_level` (GFF3 `CDS` line, cluster GenBank; written only for a gene that has a `level_independent`) and `annotation_level_independent_E1..E5` right after
`annotation_level_E5` in the BGC table (empty cells when any gene of the BGC is not assessed); `models.py` -> data dictionary §8.K -> `dataIngestion.test.mjs`. The annotated BGC TSV's header gains five columns; the gene table
and the final output are T731's.

**Item 4, the web.** `utils/annotationRecord.ts` `donorIndependence()` (the run's `metadata.reconciliation.donor_independence`) and `BgcSummaryView.levelsWithoutDonors` (`level_counts_independent`), drawn by
`components/annotation/DonorIndependence.tsx`: the dashboard's BGC Annotate card and the BGC Annotate page print "E1: 77 · 33 without same-strain or same-species donors" (+ "· 1 not assessed"), "... not assessed"
with the recorded reason as the tooltip, or "E1 without same-strain or same-species donors: not recorded" for a report written before T437; the page's table lists a cluster's levels without those donors under its own.
Board decision 73: the definition and the reasons are tooltips (with `sr-only` descriptions), never a sentence of the page.

**Item 5, `funsuite refhits`.** The table ends with `taxon_relation`, `taxon_relation_name`, `taxon_relation_basis`, `non_independent`, `ref_taxid`, `ref_taxid_source`, `ref_taxon_name` when a genome taxon is known (a
sample's report, or `--tax-id <taxid>` of a FASTA), `refhits.json` has `taxon_relation` (the genome's taxon, taxonomy, synonym table, rules, hits by relation); a `--tax-id` the taxonomy does not know exits 2; a FASTA with no
`--tax-id` has empty columns and says why in the record; the Snakemake adapter passes `config["tax_id"]` for a FASTA. The earlier columns are byte for byte what they were.

**Verified.** The unit tier, ruff, `npm --prefix web test` and the build (counts in the Status line). New tests: `tests/test_taxon_relation_followups.py` (30: the flags over a synthetic NCBI taxonomy, the stamp
counted by hand over a synthetic curated MIBiG table, the analogue reading it, the exports in the GFF3 / GenBank / BGC table, the standalone table over DIAMOND 2.2.8's real tables of nine Af293 proteins with the
expected relations counted in the test, the CLI for a FASTA, a sample and a bad taxid, the adapter), `tests/test_curated_match_annotator.py` (the runner stamp end to end: table, summary, analogue, no stamp without
`curated_match`, nothing in the cache), `web/src/tests/donorIndependence.test.mjs` (18: the reader over `donorIndependence.records.json`, which holds the real reconciliation's records of five cases made by a script from
the hand-made rows of `test_annotation_reconcile.py`; SSR of the card, the page and the table; nine mutants of the helper) and a block of `frontendGuidelines.test.mjs` (the T281 scan lists `donor_independence`; the pins and
mutants of the component and the wiring). **Live, real assets read-only:** (a) `funsuite refhits --fasta` of three real Af293 proteins (gliZ AFUA_6G09630, AFUA_6G13950, AFUA_6G12080; DIAMOND 2.2.8, the installed refhits
databases, the installed taxdump, 2 CPUs, 16 s) with `--tax-id 330879`: 156 hits, relations R0 7, R1 3, R2 1, R3 65, R4 27, R5 53 (11 non-independent; gliZ's own Swiss-Prot record Q4WMK0 is R0, identity 1.0, basis
`same_taxid_own_record`), the earlier 31 columns identical row by row to a run without `--tax-id` (whose seven columns are empty and whose record says why), `--tax-id 999999999` exits 2 and writes nothing; (b) the
relation of every entry of the installed curated MIBiG table (3,173 entries) to Af293: R1 13, R2 7, R3 169, R4 89, R5 2,895; the conspecific entries include BGC0000355 and BGC0003307 (Af293's gliotoxin cluster, active) as
R1 `same_taxid`, `self_match` true, and BGC0003354 (A1163) as R2, which agrees with T437's measurement on the `ref_hit` rows (BGC0003307 R0, BGC0003354 R2); (c) headless Chrome on a real merged dataset of Af293
(`annotateStates.scenarios.json`'s `normal`, the recorded run DERIVED by setting the real reconciliation record and one cluster's counts): the line, the tooltip, the table cell and the "not assessed" / "not recorded" words render in
light and dark at 1280 and 390 px with no sideways scroll beyond the page's own.

**Not verified.** The whole-Af293 base-against-branch on the cached tree of the card's Verify line: that tree (T437's scratch) no longer exists, and a rebuild is a full pipeline run, which the card does not
require; the production bytes are shown unchanged by the unit tests (a run without `curated_match` writes the rows as before; the cache holds none of the qualifiers). A KnownClusterBlast row of a real genome tree was
not stamped end to end (the live check (b) runs the function on the real tables; the runner is tested with a stand-in `context_ingest` that writes real-shaped rows).

**Left (T731).** `level_independent` in the gene table and the final output, the Step 0 split of the web's E1 line, "same assembly" for `self_match`, KnownClusterBlast rows under the hold-out.
