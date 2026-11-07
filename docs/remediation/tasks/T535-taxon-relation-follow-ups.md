# T535 · Taxon relation follow-ups: exclude a taxon for benchmarks, the MIBiG search's relation, exports and dashboard counts

**Status:** todo (split off T437, which built the relation on every `ref_hit` row, `GeneAnnotation.level_independent` and the BGC-level MIBiG 5.0rc1 relation)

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
