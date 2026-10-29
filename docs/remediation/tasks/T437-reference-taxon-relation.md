# T437 · Every reference hit gets a taxon relation; E-levels are reported with and without the same-species donors

**Status:** done (t437-reference-taxon-relation, off `6d5bba36`, one commit after a wip checkpoint; unit tier and web tests green, ruff 0, web build ok; Af293 base-against-branch on the cached T468 tree with no search and no heavy annotator run: E1 77 genes, of the 76 assessed 33 stay E1 without same-strain or same-species donors, no level, role, class or flag changes, 13 genes gain a four-field EC, 9 predicted names become an ENZYME name; unverified: the web views in a browser (contract, text and the two small display lines only), the export columns and `--exclude-reference-taxon` (card T535))

**Feature:** BGC Annotate · `reference_homology` (T270), the EC consensus (P17, T474), predicted names (P18, T476), reconciliation (T279) · scientific audit 2026-10-23 plan row 8 · issue C03 · decisions 56 and 57

Python (+ a small web contract) · effort L · depends on: T458 (the pinned NCBI taxdump), T474, T476, T468 · spec §17 item 15, §6.2 P1, P17 and P18 · board decisions 56 and 57

This file is self-contained. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main
checkout; no download or configuration at run time (`funsuite setup` does all of it); a missing binary, package, weight or database is a
loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, a FunSuite rule
`method: funsuite-heuristic:<name>`; every number lives in `TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps
the policy version; reports written before the card load unchanged.

## Why this card exists

Audit C03 (`audit_2026-10-23/scientific_assessment_report.md`): on Af293 most "experimental" E1 annotations and many MIBiG "known" calls are the genome's own database
entries. 51 of the 72 E1 genes cite an *Aspergillus fumigatus* reference, 41 of them Af293 itself, and 43 would not be E1 without it. No taxon relation
was recorded anywhere, so the EC depth table (decision 56) and the naming floors (P18) took their most conservative row for every hit
(`reference_relation()` returned `not_assessed`), and a benchmark on Af293 overstated what a novel genome gets.

## Decided (board decisions 56 and 57, development plan §7 "Q4")

- Tiers: `R0_own_record` (the same strain-level taxid, identity >= 0.98, both coverages >= 0.95), `R1_same_strain` (the same taxid; can be a paralogue), `R2_same_species`,
  `R3_same_genus`, `R4_same_family_order`, `R5_other`. Lineages come from the pinned NCBI taxdump (T458); synonyms from `names.dmp` plus a small reviewed
  `taxon_synonyms.tsv` with a reason per row; MITE and FunBGCs carry no taxid and are resolved by name; `ref_taxid_source` is recorded.
- **Same-strain and same-species hits count by default, flagged `non_independent`; both numbers are shown** ("E1: 72 (29 with non-self donors)").
  `--exclude-reference-taxon <taxid>` for benchmarks is part of the decision; it is the card T535's (below).

## What was built

1. `src/funsuite_bgc_np/taxon_relation.py` (new, pure): `TaxonResolver` (a taxid, or an organism name: the whole name, then the name without a strain label,
   then its binomial, then its genus; a cut name is never a strain; the reviewed synonym table first), `relate()` (the six tiers, plus `not_assessed` with its basis
   when the genome's taxon is not recorded or the reference's does not resolve), `RelationContext` (the genome's taxon from the consolidated report's `tax_id`, else
   `organism` + `strain`; the qualifiers a row gains; the record the reading key holds). `resources/refhits/taxon_synonyms.tsv` (`curation_status: proposed`, four rows, each
   verified in the pinned taxdump: the *P. chrysogenum* / *P. rubens* species pair of Houbraken et al. 2011 and three spelling variants FunBGCs uses).
   Numbers in `TOOL_DEFAULTS["bgc_annotate"]`: `taxon_own_record_min_identity` 0.98, `taxon_own_record_min_coverage` 0.95, `reference_non_independent_relations` R0, R1, R2.
2. `reference_homology` (`ROWS_VERSION` 5): every `ref_hit` row carries `taxon_relation`, `taxon_relation_name`, `taxon_relation_basis`, `non_independent`, `ref_taxid`,
   `ref_taxid_source`, `ref_taxon_name`, `ref_species`, `taxon_relation_method`, `taxonomy_snapshot`; the relation is made when the rows are read, so it is in the **reading key**
   (the genome's taxon, the taxonomy archive, the synonym table's sha256, the rules): a reading change, **not a rebuild** (`funsuite setup --tools refhits` is not run
   again, no DIAMOND search repeated). `required_tools` gains `taxdump` (the pre-flight verifies the installed index); `AnnotationScope.sample_taxon` and
   `AnnotatorContext.sample_taxon` carry the report's `tax_id`, `organism`, `strain`. The summary counts rows by relation and the E1 candidates with and without
   independent donors.
3. P17's REF family and P18's rung N3 read the real relation (`ec_consensus.reference_relation`); the proposal's note says the row and relation; a FunSuite-named CDS cites a
   non-independent donor as INSDC's `similar to AA sequence (same species):UniProtKB:...`.
4. Reconciliation (policies 1.27.0): a second reading of each gene without the `non_independent` hits gives `GeneAnnotation.level_independent` (null = not assessed, never
   inferred equal), `BgcAnnotationSummary.level_counts_independent`, `metadata.reconciliation.donor_independence` and a log line and `reconciliation_line` text. The first
   numbers are unchanged.
5. The BGC-level `mibig_entry_similarity` rows (T480) fill the `non_independent` that T480 left `null` for this card, with the entry's `taxon_relation` and `entry_taxid`; the
   `MibigAnalogueHit` carries both.
6. Contract: `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` (§8.B, §8.E, §8.E2, §8.J1, new §8.J3) -> `dataIngestion.test.mjs` (checked by it); the web
   reads `level_independent` in `utils/annotationRecord.ts` only and says the lower level in words in the gene table and the evidence drawer; older reports load unchanged.

## Not done (card T535, reserved)

`self_match` / `conspecific_match` on KnownClusterBlast's MIBiG 4.0 hits (T444 reads the MIBiG search's taxon); `--exclude-reference-taxon <taxid>` (CLI, Snakemake key,
reading key); `fs_level_independent` in the GFF3 / GenBank / TSV exports; dashboard tiles for both numbers; `funsuite refhits --tax-id` for the standalone command; the
PI's review of `taxon_synonyms.tsv`.

## Outcome

Af293 (`GCF_000002655.1`, 1,066 genes, taxid 330879 recorded in its report), base main `6d5bba36` against this branch on copies of the cached T468 tree (every other annotator from its
cache, DIAMOND not run: three chunks re-read, 71 s for the whole step; `$SCRATCH/T437/scripts/run.sh`, `compare437.py`):

| | |
| --- | --- |
| gene rows by relation | R0 357, R1 590, R2 261, R3 6,279, R4 3,316, R5 12,310, not assessed 10 |
| E1 genes | 77 with every hit; 76 assessed; **33 stay E1 without same-strain or same-species donors** (13 become E2, 30 E3); 1 not assessed; 44 genes have a lower level without them |
| E1 candidate rows' genes | 272; 154 with a donor of another species, 118 only same-strain or same-species donors |
| gene levels, roles, classes, flags, conflicts | unchanged (byte for byte) |
| EC | 13 genes gain a four-field EC (own record at >= 0.98 or same species at >= 0.70) |
| predicted names | 9 become the ENZYME name of that EC (N1); 29 genes cite a same-species donor in `/inference` |
| MIBiG 5.0rc1 entry rows | 392: 23 non-independent (BGC0003307, Af293's gliotoxin, is R0 on BGC_044), 369 of another species; analogues unchanged |
