# T479 · KnownClusterBlast analogue labels: eligibility, one-to-one similarity and the choice of analogue (from T444)

**Status:** done (t479-kcb-analogue-eligibility, this commit; full `pytest -m "not integration"` 6,762 passed and the 3 job-parameter tests it failed (they pin BGC Annotate's thresholds) fixed and re-run green, `ruff` 0, web tests 1,861 passed / 0 failed and the build green, Af293 consolidation, Chemical Structure and BGC Annotate re-run on a scratch clone; the decision of T503 (the query-coverage denominator) is open and the readers beyond Step 3 are T503's)

**Feature:** BGC Annotate · `context_ingest` (T269), `antismash_harvest` (T267); Step 3 reader · annotation pack 2026-10-28, lane MIBiG, position 2

Python · effort M · depends on: none · related: T444 (split), T439 · spec §11, §13; `docs/chemical_structure_routing.md` · comparison rows C15, C14, C16

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- **U4** MIBiG moves to MIBiG 5 (today 5.0rc1, a pre-release, flagged as such under the latest-release rule). Its reference protein set covers **fungal entries** (NCBI taxid 4751 in the lineage).
- This card takes over T444's KCB-metric and eligibility part, as decided 56: `ref_genes_total`, `ref_genes_hit/ref_genes_total`, `query_genes_hit/query_genes_in_bgc`, `core_gene_hit`; a hit propagates a class or product only when the backbone is hit, the reference has ≥ 3 genes and the query coverage is ≥ 0.20 (provisional); otherwise `weak_small_reference`. It adds the *R. edulis* one-to-one reference-coverage floor of 0.50, accepted with the package (U1).
- T444 keeps `self_match`/`conspecific_match`, the KCB `data_version` per hit, the translation fallback and the per-BGC search status.

## Why this card exists

- The BGC's MIBiG top hit is passed on with no gate on reference size, similarity or core-gene match, and Step 3 copies it into `analog_hit`.
- On Af293, 13 of 27 top hits fail the *R. edulis* label rule (≥ 3-gene reference, ≥ 50% one-to-one similarity, matched core gene).
- The gliotoxin BGC_044 is named after a 2-gene sesterfisherol reference at "100%".
- KCB similarity is the any-hit formula (upstream `core.py:518–540`). In *R. edulis* it overcounted 115 of 1,782 region × reference pairs and produced 2 false "alternapyrone-like" labels. On Af293 it overcounted 0 of 123, because KCB's own filters are stricter.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **C15 · MIBiG "-like"/analog label eligibility (single-gene references; gliotoxin BGC labelled sesterfisherol).** FunSuite today: context_ingest writes the BGC's mibig_top_hit as one mibig_hit row (E4, names only) with no size, similarity or core-gene gate. Step 3 copies it into analog_hit (name, class, similarity, basis) with no threshold. Within one prediction the top hit is KCB rank 1 (score = hits + core bonus 3 + core-gene hits + synteny).
  Measured: Af293 FunSuite run, 27 BGC top hits: 14 pass the R. edulis rule. Of the 13 that fail, 5 are 1- or 2-gene references at 100 % (YWA1, clavaric acid x2, choline, sesterfisherol) and 8 are <50 % or lack a core-gene match (e.g. chrysoxanthone 8 %, tauramamide 9 %). The gliotoxin BGC_044_NC_007199.1 (gliP AFUA_6G09660; 37 genes AFUA_6G09420-09800) has top hit sesterfisherol BGC0002162 (2 genes, 100 %, from AFUA_6G09760/09770 at 76/87 % identity). KCB ranked it 1st (score 8) above gliovirin (87 %, 7 hits, score 7, no core-gene hit) because gliotoxin is absent from the MIBiG 4.0 KCB set (C17). Step 3 docs give "MIBiG top hit is sesterfisherol (terpene, 100 %)" for demo BGC_007 of NC_007199.1 (chemical_structure_routing.md:305; _impact.md:123; the passage itself does not name gliotoxin). docs/bgc_annotate.md:2152 identifies BGC_007 of that Af293 chromosome-6 tree as the gliotoxin cluster.
  Code: src/funsuite_bgc_np/bgc_annotate/context_ingest.py:663-705; src/funsuite_bgc_np/mibig_blast.py:883-935; src/funsuite_bgc_np/mibig_blast.py:1496-1501; src/funsuite_bgc_np/structure_routing.py:479-515; docs/chemical_structure_routing.md:108; docs/chemical_structure_routing.md:305; docs/chemical_structure_routing_impact.md:123; docs/bgc_annotate.md:2152
- **C14 · MIBiG similarity formula: KnownClusterBlast any-hit vs one-to-one bipartite matching.** FunSuite today: Both MIBiG sources use the KCB formula similarity = int(100·|reference genes hit by any query|/|reference genes|): antiSMASH's own KnownClusterBlast (harvest mibig_similarity rows, E4) and FunSuite's port (mibig_blast.py, upstream:antismash-kcb-algorithm@8.0.4, context_ingest mibig_hit, E4). Confirmed in the installed upstream core.py:518-540. Reported as score_kind kcb_similarity_percent; no one-to-one value.
  Measured: Re-checked here from R. edulis harvest/final tables: 115 of 1,782 pairs have ref_genes_hit_any > ref_genes_hit (inflation ≤ 2 genes); the alternapyrone reference BGC0000012 (5 genes) went from 2/5 one-to-one (40 %) to 3/5 and 4/5 any-hit on Redu_c0068 and Redu_c0070. Af293 FunSuite run, one-to-one recomputed here from each row's recorded pairings: 0 of 123 KnownClusterBlast rows and 0 of 27 BGC top hits overcount. KCB's stricter filters (identity > 45 %, coverage > 40 %) leave few multi-hits on that genome.
  Code: src/funsuite_bgc_np/mibig_blast.py:34-38; src/funsuite_bgc_np/mibig_blast.py:817-852; src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py:1151-1182; src/funsuite_bgc_np/bgc_annotate/context_ingest.py:663-705; ~/.claude-science/conda/envs/antismash8/lib/python3.11/site-packages/antismash/modules/clusterblast/core.py:492-541 (upstream 8.0.4); docs/bgc_annotate.md:899-900; docs/bgc_annotate.md:1292
- **C16 · Choice of one MIBiG top hit per consolidated BGC (across predictions and multi-locus spans).** FunSuite today: Consolidation keeps one mibig_top_hit per consolidated BGC by highest similarity, then blast_score, across tool predictions (merger.py:213-227); mibig_blast stores each prediction's rank-1 hit plus up to 10 ranked hits in metadata. context_ingest emits only the single top hit as mibig_hit; the harvest separately emits every ranked KCB/ClusterCompare reference of the antiSMASH region (mibig_similarity, E4).
  Measured: Af293: BGC_044 spans both the gliotoxin genes and a sesterfisherol-like terpene cyclase + P450 pair; a single top hit can describe only one locus. Selecting by highest similarity across predictions favours small references, because a 1-gene reference gives 100 % from one hit (MIBiG 4.0 KCB set: 65 of 2,432 references have 1 gene, 53 have 2).
  Code: src/funsuite_bgc_np/consolidation/merger.py:41-49; src/funsuite_bgc_np/consolidation/merger.py:213-227; src/funsuite_bgc_np/mibig_blast.py:1496-1501; src/funsuite_bgc_np/bgc_annotate/context_ingest.py:663-705; docs/bgc_annotate.md:1342

## Task

1. **Coverage metrics (`funsuite-heuristic:kcb-coverage`).** Next to antiSMASH's unchanged score, write decision 56's metrics on every KCB row, both from the harvest and from `mibig_blast`.
2. **One-to-one similarity (`funsuite-heuristic:mibig-one-to-one`).** Qualifier `similarity_one_to_one`: a maximum bipartite matching over the gene pairs already recorded, computed with `scipy.sparse.csgraph.maximum_bipartite_matching` (Hopcroft & Karp 1973, doi:10.1137/0202019). Also write `overcount` = similarity − one-to-one similarity.
3. **Eligibility (`funsuite-heuristic:mibig-label-eligibility`).** `label_eligible: true | false | borderline` with a reason. The constants go in `TOOL_DEFAULTS`:
   - `mibig_label_min_ref_genes` 3;
   - `mibig_label_require_core_match` true;
   - `mibig_label_min_query_coverage` 0.20 (decision 56);
   - `mibig_label_min_similarity_one_to_one` 0.50.

   A hit exactly at 0.50 is `borderline`. For a RiPP reference, a matched precursor or DUF3328 gene stands in for the core match; otherwise the hit is flagged `ripp_core_rule_exempt`.
4. **Choice of analogue (C16).** Only eligible hits become the BGC's analogue, chosen by KCB score; every hit stays as evidence. Emit one `mibig_hit` per tool prediction's rank-1 hit (`tool_predictions_ranked_first`), not only the consolidated top hit.
5. **Status wording (decision 56).** `known_cluster: curated_match | weak_similarity | no_reference_match`, with the wording that absence of a match is not evidence of novelty.
6. **Step 3.** `structure_routing` reads `label_eligible`. An ineligible hit is never `analog_hit`.
7. **Tests.**
   - Af293 gives 14 of 27 eligible.
   - BGC_044's sesterfisherol hit is ineligible (2-gene reference).
   - A synthetic 1-gene hit at 100% is ineligible.
   - One query hitting two reference genes gives any-hit 2/n and one-to-one 1/n.
   - Af293 gives 0 of 123 overcounts.

## Files

`src/funsuite_bgc_np/bgc_annotate/context_ingest.py` · `src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py` · `src/funsuite_bgc_np/mibig_blast.py` (read the pairings only) · `src/funsuite_bgc_np/structure_routing.py` · `src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `tests/test_context_ingest.py` · `tests/test_structure_routing.py` · `docs/bgc_annotate.md` §11, §13 · `docs/chemical_structure_routing.md` · `docs/remediation/tasks/T444-…` (scope note, if the file exists)

## Verify

```bash
python -m pytest tests/test_context_ingest.py tests/test_structure_routing.py -q
funsuite bgc-annotate <Af293 run dir>
```

## Acceptance

- 14 of 27 Af293 top hits are eligible.
- No ineligible hit reaches Step 3's `analog_hit`.
- The Outcome lists each BGC whose analogue changed.

Commit: `feat(bgc-annotate): KCB analogue eligibility and one-to-one similarity (T479)`

## Outcome

**Built** (`consolidation/mibig_label.py`, shared by BGC Mining and BGC Annotate; data dictionary §5, §1.L, §7.S; `docs/bgc_annotate.md` §13.9):

- **Metrics and one-to-one similarity** (`funsuite-heuristic:kcb-coverage`, `funsuite-heuristic:mibig-one-to-one`): `ref_genes_total`, `ref_genes_hit`, `ref_genes_matched`, `similarity_one_to_one`, `overcount`, `query_genes_hit` / `query_genes_in_bgc` / `query_gene_coverage` (not the retired pre-T41 `query_coverage`), `core_gene_hit`, `pairs_outside_bgc`, from the hit's own recorded pairs, beside antiSMASH's unchanged `similarity` and `score`. A hit record needs the reference's gene count, which no pairing holds: `kcb_hit_record` and `_kcb_top_hit` now write `ref_genes_total` (`len(tags)`; `KCB_RECORD_FORMAT` 3, so a MIBiG summary written before is searched again). The scoring is untouched.
- **Eligibility** (`funsuite-heuristic:mibig-label-eligibility`): `label_eligible` `true` | `false` | `"borderline"` (exactly 0.50) | absent (a report written before: nothing inferred) with `label_reason`, `label_failed`, `label_flags` (`ripp_core_rule_exempt`) and `known_cluster` (`curated_match` | `weak_similarity`). The four numbers are `TOOL_DEFAULTS["bgc_annotate"]` `mibig_label_*` and `metadata.mibig_label_rule` records them. `annotation_policies.yaml` is not touched (reconciliation reads no MIBiG row), so its version stays.
- **Where it runs**: BGC Mining's merger (`judge_mibig_hits`), because Chemical Structure reads the consolidated report and never BGC Annotate (decision 30, T349). Each tool prediction's rank-1 hit is judged against the BGC's own genes and kept in its evidence (`metadata.mibig_hits[0]`; an antiSMASH prediction held none, so `tool_predictions_ranked_first` was empty for antiSMASH hits); `mibig_top_hit` is the hit that may name the BGC with the highest KnownClusterBlast score (else the best one as evidence, `false`). A hit that pairs none of a split part's genes is no hit of that part.
- **Step 3**: `structure_routing.analog_hits` lists no MIBiG hit whose `label_eligible` is `false`; `AnalogHit` carries `label_eligible` / `label_reason` (models, `bgc.ts`, dictionary, `dataIngestion.test.mjs`). The G3 nominators still read the top hit's accession (routes are unchanged: 0 of 61).
- **BGC Annotate**: `context_ingest` writes one `mibig_hit` row per accession a tool prediction ranked first (with `top_hit`) and the summary's `sources.mibig.known_cluster` (`curated_match`, `weak_similarity`, `no_reference_match` only when the report records that the search ran, else `not_assessed`; `funbgcs_entry_only`; `not_recorded` for an older report), worded "No qualifying match in MIBiG 4.0 or FunBGCs. Absence of a match is not evidence of novelty ..."; `antismash_harvest` judges every ranked KnownClusterBlast reference for each BGC that holds its region (ClusterCompare rows are another number and get none).
- scipy is declared in `environment.yml` (scikit-learn already brings it); it is imported inside the matching function only.

**Measured on *A. fumigatus* Af293** (`results/GCF_000002655.1` cloned to a scratch tree; `funsuite consolidate` with `origin/main` and with this branch, `--only antismash,fbgm,funbgcex,icsbgc,starfish --skip-bigscape --skip-corefinder`; `funsuite chemical-structure --skip-raichu --skip-bgc-map --skip-ripp --no-paras`; `funsuite bgc-annotate --annotators context_ingest,antismash_harvest`, so no InterProScan or any other search ran):

- **The card's "14 of 27"** reproduces on the tree the card measured (the T443 part (c) split switched off for the measurement only, 53 BGCs, 27 with a top hit): under the *R. edulis* rule (3 genes, 50 % one-to-one, a core gene) **14 are `true`** and a 15th (asperipin 2a, RiPP, 2 of 4 genes) is `borderline`; 12 fail, five of them references of one or two genes at 100 % (YWA1, clavaric acid twice, choline, sesterfisherol). **With decision 56's query-coverage floor of 0.20 on the whole BGC, which the card also lists, it is 10 `true` and the borderline one**: nidulanin A, fumiquinazoline A (5 of 5 reference genes), hancockinone A and sartorypyrone A (6 of 6) cover 8 to 19 % of the 26 to 38 genes of their BGC and fail on the coverage alone. The default numbers are the card's; whether the floor should be read on the core extent (all 14 and the borderline one pass) is the principal investigator's: card T503.
- **After the split (61 BGCs)**: base 33 BGCs with a top hit, branch 29 (a prediction that spans the parts of a split BGC gives the part that holds none of the paired genes no hit); of the 29, 11 `true`, 1 `borderline`, 17 `false`. The numbers differ from 14 of 27 because the split makes 6 more BGCs with a hit and the parts that hold a hit's genes (BGC_002b, 047a, 050b) are judged on their own genes.
- **Gliotoxin**: base gave both BGC_044a and BGC_044b the sesterfisherol hit (BGC0002162.3, two genes, "100 %") as their MIBiG analog. The hit pairs AFUA_6G09760 and AFUA_6G09770, which are genes of BGC_044b (the terpene part) only: BGC_044b judges it `false` (`reference_below_min_genes`; 2 of 2 genes matched), BGC_044a keeps its own FunBGCeX rank-1 hit BGC0002272.2 (6 genes, `false`). Neither has a MIBiG `analog_hit`; the FunBGCs entry FBGC00058 stays.
- **0 of 123** ranked KnownClusterBlast entries of the genome count a gene twice (any-hit equals one-to-one on all 123, and the pairs rebuild antiSMASH's `similarity` on all 123; in *R. edulis* 115 of 1,782 pairs overcounted). The 4,572 `mibig_similarity` rows of the BGC Annotate run hold none with `overcount` > 0.
- **No ineligible hit reaches `analog_hit`** (0 of 45 BGCs with an analog hit). **`analog_hit` changed on 21 BGCs**, each losing its MIBiG entry (the FunBGCs entry stays; the BGC has none left where noted):
  BGC_002a (no entry left), 002b, 005, 010, 012, 013a, 013b, 014, 025, 030, 033, 034, 037 (no entry left), 040, 044a, 044b, 045, 047b, 050a, 050c, 052. No route changed (0 of 61); 47 BGCs carried an analog hit, 45 do.
- **The BGC's `mibig_top_hit` (the analogue chosen by KnownClusterBlast score among the rank-1 hits)** changed its accession on 6 BGCs, all parts of a split BGC: 002a, 013a, 047b and 050c have none now (their prediction's hit pairs none of their genes), 044a takes BGC0002272.2 and 050a BGC0000818.5 (their own predictions' hits). No unsplit BGC changed its top hit.

**Left, with reasons:** T444's remainder (`self_match` / `conspecific_match`, `data_version` per hit, the translation fallback, the per-BGC search status) as the card says; no T444 task file exists, so no scope note. The readers of `label_eligible` beyond Step 3 (Chemical Classification's `mibig_chemical_class`, the web's top-hits table, the Explorer and the "Novel" tile) and the query-coverage denominator are **T503**. Candidates for the analogue are the rank-1 hits of the predictions (the card's wording): a rank-2 to rank-10 hit of a prediction is evidence in `mibig_hits` and in BGC Annotate's harvest rows but is not offered as the analogue. The RiPP rule uses the matched core genes of the tool prediction (antiSMASH's DUF3328-defined core, FunBGCeX's `RiPP PP` call): a RiPP hit with none is flagged and exempt. Unverified: a web job end to end (the contract is additive and `bgc.ts` only types the keys; no view reads them yet), and the Snakemake path (no workflow file changed).

**Commands:**

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_mibig_label.py tests/test_annotation_context.py tests/test_annotation_antismash_harvest.py tests/test_routing_analog_hint.py tests/test_mibig_blast.py -q
funsuite consolidate results/GCF_000002655.1 --assembly data/genomes/GCF_000002655.1/GCF_000002655.1.gbff --only antismash,fbgm,funbgcex,icsbgc,starfish --skip-bigscape --skip-corefinder
funsuite chemical-structure results/GCF_000002655.1 --skip-raichu --skip-bgc-map --skip-ripp --no-paras
funsuite bgc-annotate results/GCF_000002655.1 --annotators context_ingest,antismash_harvest
```
