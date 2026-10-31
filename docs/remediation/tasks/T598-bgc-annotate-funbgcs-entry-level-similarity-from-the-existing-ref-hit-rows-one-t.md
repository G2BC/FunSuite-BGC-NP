# T598 · BGC Annotate: FunBGCs entry-level similarity from the existing `ref_hit` rows (one-to-one, per BGC part), beside T480's MIBiG similarity

**Status:** done (branch `t598-funbgcs-entry-similarity`, this commit; `funbgcs_entry_similarity` BGC rows, the third analogue source, vocabulary 1.20.0, the web wording and the docs; unit tier, web tests, build and a headless-Chrome render green; NC_007199.1 acceptance re-derived on a copy of the real tree from its cached rows with no search; acceptance 2 (FBGC00287 on the two T443c parts) NOT verified: no current split Af293 tree on this host; pack id T587, renumbered at import)

**Feature:** BGC Annotate · `reference_homology` · curated pack 2026-10-30, lane Curated

Python · effort M · depends on: T596, T480, T473

## Why this card exists

FunBGCs reaches a BGC only through FunBGCeX's "Similar BGC" (`funbgcs_similar_bgc`, level E4), which `context_ingest` "does not judge" and Chemical Classification never reads (`chemical_classification.py:54`). FunBGCeX 1.0.1 computes that call as `mean identity × (reference genes hit / reference gene number)` over hits with identity ≥ 45 % and alignment ≥ 50 % of the reference length (`SimilarBGCfinder.py`), one call per FunBGCeX cluster. The score mixes identity and completeness (a value of 50 has no single reading), and the per-gene `known_homologue` table keeps only each gene's best homologue, which loses paralogue-prone genes.

Measured on the run of NC_007199.1 (2026-10-29, before T473 merged):
- BGC_007b, the 6-gene terpene part split from the gliotoxin locus, carries FBGC00058 (gliotoxin, 98.8) inherited from FunBGCeX cluster BGC8. Grouping Step 2's own FunBGCs `ref_hit` rows by entry gives FBGC00426 (sesterfisheric acid, 2/2 genes, mean identity 0.81). This run predates T473's merge. By T473's documented rule a part still inherits the FunBGCeX cluster that holds its anchor (`funbgcs_similar_bgc_from`), and T473's outcome records that flag on Af293's gliotoxin parts `BGC_044a/b`, so the defect is expected to remain wherever one FunBGCeX cluster spans two parts. This is inferred from T473's text and not re-measured on a post-T473 run; the acceptance test below checks it.
- BGC_005 passes FBGC00814 (asperpentyn, score 5.1) to Chemical Structure as an analogue with no judgement.
- The same grouping reproduces FunBGCeX's strong calls with full detail: FBGC00189 fumisoquin 7/7 (mean identity 0.998), FBGC00058 gliotoxin 12/12 (0.988), FBGC00343 fumiquinazoline 5/5 (0.993), FBGC00001 pyripyropene A 9/9 (0.999), every one with |Kendall τ| = 1.0 on FunBGCs gene positions.

## Task

1. A `funbgcs_entry_similarity` BGC row per (BGC part, FBGC entry), built exactly as `mibig_entry_similarity` (T480): pairs from `ref_hit` rows of the `funbgcs` database (identity ≥ `funbgcs_entry_min_identity`, provisional 0.30), maximum one-to-one matching, `similarity_one_to_one` over the entry's gene count from T596, matched-gene floor (2), T479 eligibility, T503's core-extent query coverage. No new search.
2. Each row records the synteny pairs with FunBGCs positions (T599's schema) and the FunBGCeX call, when one exists, as `funbgcex_similar_bgc` for comparison (the detector output stays in Step 1 unchanged).
3. FunBGCs rows join the candidate set of `choose_analogue` (T480) so the BGC's analogue can come from either database; the release of each source is recorded.
4. Search limits are reported as in T480 (`search_limits`): a pair outside a protein's 25 best FunBGCs hits is not seen.

## Acceptance

1. NC_007199.1: BGC_007b's top FunBGCs row is FBGC00426, not FBGC00058; BGC_005 has no eligible FunBGCs row; BGC_003, BGC_007a, BGC_008 and BGC_009 have eligible rows with the counts above.
2. Af293 whole genome: FBGC00287 (21-gene fumagillin/pseurotin supercluster) gives two rows on the two T443c parts, each with the other pathway's genes listed as missing (T600 handles the label).
3. Older reports without the new rows load unchanged.

Verify: unit tier; Af293 Step 2 re-run from cached Step 1 (only `reference_homology` and the BGC rows change).

## Outcome

Built on branch `t598-funbgcs-entry-similarity` (base `t597-curated-compound-structures`).

### What was built

- **`bgc_annotate/funbgcs_entry_similarity.py`** (new): the FunBGCs side of T480's method. A pair is a `ref_hit` of the `funbgcs` database at `funbgcs_entry_min_identity` 0.30 and query coverage 0.25 (new `TOOL_DEFAULTS["bgc_annotate"]` constants, with `_min_matched_genes` 2 and `_query_coverage_basis` `core`, provisional, no option); the entry's genes and positions are the curated FunBGCs table of T596 (`curated_bgc.load_funbgcs_clusters`); the maximum one-to-one matching, the metrics and T479's label rule are T480's functions (`mibig_entry_similarity.judge_entry`, made public; one rule for both sources). One `funbgcs_entry_similarity` BGC row per BGC or part of a split BGC and entry with at least 2 matched genes (E4, `funsuite-heuristic:funbgcs-entry-coverage`, vocabulary **1.20.0**); the entries left out are counted (`floor`, `rows_left_out_by_bgc`) and count as hits judged for `known_cluster` exactly as T523 does for MIBiG. Rows are derived on every run, never cached (a new constant or a new curated table costs no search and no re-read).
- **Row content**: the pairs with both sides' positions in a **draft shape** (`pairs_schema` `funsuite-curated-synteny-pair/0-t598-draft`: query locus, `query_index`, coordinates and strand; reference `PROT` id, entry, `reference_order`, `reference_start/end/strand`, symbol, NCBI protein id; DIAMOND's numbers) that **T599 defines for both databases and adopts or renames**; `ref_genes_unmatched` (the entry's genes no pair reaches, with positions: the supercluster case); `ref_genes_not_searchable`; `funbgcex_similar_bgc` and `funbgcex_call_is_this_entry` (FunBGCeX's call as the consolidated report records it, with `shared_with_other_parts_from`, recorded beside the row and never recomputed); the entry's GenBank taxon id, PMID and DOI; the summary adds `funbgcex_comparison` per BGC, `search_limits`, `proteins_at_the_target_cap`, `hits_to_fprot_entries`, `curated_tables` (builder version, sha256, data-repository commit).
- **The analogue has a third source** (`funbgcs_entry`; `MIBIG_ANALOGUE_SOURCES`, `choose_analogue`, reconciliation and runner plumbing). The field keeps its contract name `mibig_analogue`. The tie order is KnownClusterBlast, MIBiG 5.0rc1 entries, FunBGCs. `MibigAnalogue` accepts the three-key or the old two-key shape per-source records (an older report loads unchanged, written back as it was read, and says nothing of FunBGCs); a mixture is refused. `BgcInput` carries `gene_coordinates` and `funbgcex_similar_bgc` (not in any cache fingerprint).
- **Pre-flight and failure behaviour**: `reference_homology.required_tools` now lists `curated_bgc`, so `funsuite bgc-annotate`, a web job and the Snakemake gate (`required_tools_for_step`) stop upfront naming `funsuite setup --tools curated_bgc`; an annotator that meets a missing table or a `PROT` id the table does not know (or knows in another entry) fails naming the same command and writes no rows. No silent fallback, no run without the FunBGCs rows. (Standalone `funsuite refhits` on a FASTA derives no BGC rows and needs no table.)
- **Web**: the analogue's FunBGCs source and release are worded as FunBGCs (`analogueReleaseWords`: `FunBGCs 2026-10-02+654b43f`; source words "FunBGCs entries (reference_homology)"), never as MIBiG or KnownClusterBlast; `NamedReference.sourceId` and `curatedMatchSources()` (the one reader); the none-eligible and not-assessed sentences name the three sources for a summary that names FunBGCs and keep their words for an older one; the dashboard tile is "Curated Matches & GCFs" and says how many matches a FunBGCs entry names; the column "MIBiG reference match" is "Curated reference match" (dashboard, Explorer, GCF drawer) and the tab heading "Curated analogue (MIBiG and FunBGCs)". `types/bgc.ts`, `docs/data_dictionary.md` (§8.E1, E2, J, new J1a, §15, job parameters), `docs/bgc_annotate.md` (§4.1 row, §17 item 16, §23 item 14), `README.md`, `CLAUDE.md` and `dataIngestion.test.mjs` follow.

### Design decisions to review

1. **The entry's gene count is every gene of the entry in T596's table** (including the 2 whose `proteins.csv` sequence has an internal stop and that no search can match: `ref_genes_not_searchable`), not the proteins in the search database. Alternative: count only searchable genes.
2. **A FunBGCs analogue makes the BGC a `curated_match`**, as the card says (the same chooser). T600 owns what a match may claim; until it lands, BGC_003 of Af293 chromosome 6 turns from `weak_similarity` to `curated_match` (FBGC00189, the genome's own record, `non_independent`) in the BGC Annotate tab, the Explorer and the dashboard. Chemical Structure does not read it (decision 30).
3. **Names kept**: `mibig_analogue`, `annotation_mibig_analogue*` export columns, `MibigAnalogue*` models (only the source says FunBGCs). A rename is a contract break and belongs to T600.
4. **Thresholds** are T480's written again (0.30, 0.25, 2, `core`), so T441 and T600 can move each source alone; FunBGCeX's own 45 % identity is a different number and is not used.

### Measured (2026-10-31, `NC_007199.1` re-derived on a COPY of the user's tree from its cached reference_homology rows, no search: `$SCRATCH/T598/scripts/live_rederive.py`, code of this worktree, the curated tables of T597's scratch build)

73 rows for 5 of the 10 BGCs (72 entries; 363 more entries below the floor; 22 hits to FPROT entries; 35 of 177 proteins have exactly 25 FunBGCs hits, the search's cap). **BGC_007b**: best row **FBGC00426** (sesterfisheric acid, 2 of 2, mean identity 0.81; not eligible: a 2-gene reference), no pair of its six genes reaches the gliotoxin entry FunBGCeX called (`same_entry` false). **BGC_005**: no FunBGCs row (FBGC00814 is matched by 1 gene, below the floor: "pairs 1 gene(s) ... below the floor"). **FBGC00189 7/7 (BGC_003), FBGC00058 12/12 (BGC_007a), FBGC00343 5/5 (BGC_008), FBGC00001 9/9 (BGC_009)**: each the best row of its BGC, eligible, the entry FunBGCeX called, identity 0.998 / 0.988 / 0.993 / 0.999, |Kendall tau| = 1 on the entry's positions. Of the 6 BGCs with a FunBGCeX call the best row is its entry for 4 and another for 1 (BGC_007b); BGC_005's has no row. **The analogue changes for one BGC**: BGC_003 `none_eligible` -> `chosen` FBGC00189 (100 %, `curated_match`); the other BGCs keep theirs (KnownClusterBlast wins ties) and gain FunBGCs entries as alternatives. The BGC-rows table grows 0.14 -> 0.53 MB (pairs with positions). BGC_007b's analogue remains MIBiG's BGC0001528 betaestacin (`borderline`, 2 of 4): unchanged by this card.

**Af293 whole genome, acceptance 2: NOT verified.** No current whole-genome tree with the T443c split and served cache exists on this host (T538's is unsplit, 53 BGCs, older reading key). The pure function applied to its kept DIAMOND tables (no search; no core extent recorded, so labels are not assessable) gives BGC_050 FBGC00287 20 of 21 genes (FBGC00043 8 of 8) and BGC_044 FBGC00058 12 of 12; the two-part rows with the other pathway's genes listed as missing are covered by a synthetic unit test only.

### Verify

`python -m pytest -m "not integration" -q` (`PYTHONPATH=<worktree>/src`): **10,219 passed, 1 failed, 217 deselected**; the failure, `test_gene_prediction_fixtures.py::TestTheMiningGolden::test_the_tools_read_the_genes_of_step_0_and_the_numbers_are_consistent`, is on the base too (T597 recorded it: its golden asserts 0 whole-sequence BGCs and T589's merge, PR #431, fixes it on `main`): not this card's. `ruff check src workflow tests`: 0. `npm --prefix web test`: 2,220 tests, 0 failed (18 skipped); `npm --prefix web run build` ok; headless Chrome (served from a scratch copy, 1280 and 390 px, light and dark; dashboard, Explorer and the BGC tab of BGC_003, BGC_007a, BGC_005): tile, header, cell and analogue block word the source and release as FunBGCs, no horizontal scroll, no console error. No workflow file changed (Snakemake and snakefmt not run). Tests: `tests/test_funbgcs_entry_similarity.py` (86), real fixture `tests/fixtures/funbgcs_entry/` (DIAMOND's FunBGCs hits for the BGC proteins of NC_007199.1 and the 76 curated entries they hit), 7 mutant tests of the plumbing; web `mibigAnalogue.test.mjs` (real records `funbgcsAnalogue.records.json`, 5 new mutants).

### Follow-ups noticed, not done

- T599: define the synteny pair for both sources and adopt or rename the draft `pairs` shape; T600: the label (the `non_independent` of an own-record entry, supercluster FBGC00287, merging the two databases' records of one locus).
- 35 of 177 proteins sit at the search's 25-target cap, so a pair to an entry outside their 25 best FunBGCs hits is not seen (said in the summary); T441/T600 may want a larger `--max-target-seqs` for the `funbgcs` database.
- The BGC Annotate cells of the Explorer and dashboard still draw FunBGCeX's own entry chip (`FunbgcsEntryChip`) beside the new analogue; reconciling the two presentations is T606's.
