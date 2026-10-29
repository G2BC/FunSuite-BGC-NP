# T503 · MIBiG label rule: the query-coverage denominator (decision for the user) and the readers of `label_eligible` beyond Step 3

**Status:** done (t503-mibig-floor-on-core-extent, wip e5c6f06c and this commit; option B decided by the user, board decision 61: the 0.20 query-coverage floor judged on the core extent, both counts recorded, `metadata.mibig_label_rule` version 2; Af293 14 of 27 KnownClusterBlast top hits eligible on the core, 10 on the envelope; Chemical Classification gives no class from a hit that may not name its BGC; the web's Novel tile and isNovelCandidate replaced by the decision 56 statuses through utils/knownCluster.ts; T480's basis flipped to core; gates at the wip commit: ruff 0, pytest 7,590 passed, web 1,902 passed, build, headless Chrome light/dark 1280/390; follow-up card T524)

**Feature:** BGC Mining consolidation · `consolidation/mibig_label.py`; Chemical Classification; web · split from T479

Python + web · effort M · depends on: T479 · related: T444 (the remainder: `self_match` / `conspecific_match`, `data_version` per hit, the translation fallback, the per-BGC search status), T439, T440 (class precedence), T443 (core extent)

This file is self-contained. Board protocol as for every card (one task = one branch = one commit in its own worktree; no download at run
time; every number lives in `TOOL_DEFAULTS` and a change to a number is a change of the record in `metadata.mibig_label_rule`).

## Why this card exists

T479 (decisions 56 and 58) made a MIBiG KnownClusterBlast hit name its BGC only under a rule (`consolidation/mibig_label.py`): a reference of at
least 3 genes, a core gene hit, at least 20 % of the BGC's genes hit (`mibig_label_min_query_coverage`, decision 56, provisional) and at least
50 % of the reference's genes matched one-to-one (decision 58). It stopped at Step 3: `analog_hit` lists no hit that may not name the BGC. Two
things were left.

### 1. The query-coverage floor, read on the whole BGC, drops four clear hits of *A. fumigatus* Af293

`query_genes_in_bgc` is the number of genes of the consolidated BGC, which since T443 is the **envelope** (the union of the tools' spans: 26 to
38 genes on Af293, the same genes as the antiSMASH region). On the 27 BGC top hits of the unsplit consolidation:

| Rule | eligible (`true`) | borderline |
| --- | --- | --- |
| *R. edulis* rule (3 genes, 50 % one-to-one, a core gene; the card's "14 of 27") | 14 | 1 (asperipin 2a, a RiPP, 2 of 4 genes) |
| + decision 56's query coverage 0.20 on the **envelope** (T479 as built) | 10 | 1 |
| + the same floor on the **core extent** of T443 b (paired genes inside the core extent over the genes of the core extent; the one-to-one similarity as built) | 14 | 1 |

The four hits the envelope floor drops (`label_failed` is `query_coverage_below_min` alone):

| BGC | Reference | Reference genes matched one-to-one | BGC genes hit / genes of the BGC | on the core extent |
| --- | --- | --- | --- | --- |
| BGC_002 | nidulanin A (BGC0001699.4) | 3 of 4 | 3 / 38 = 0.08 | 3 / 8 = 0.38 |
| BGC_045 | fumiquinazoline A (BGC0000355.5) | 5 of 5 | 5 / 27 = 0.19 | 5 / 5 = 1.00 |
| BGC_047 | hancockinone A (BGC0002646.3) | 5 of 6 | 5 / 31 = 0.16 | 5 / 19 = 0.26 |
| BGC_052 | sartorypyrone A (BGC0002604.2) | 6 of 6 | 6 / 31 = 0.19 | 6 / 17 = 0.35 |

A 5-of-5 or 6-of-6 reference with the backbone hit is a strong analogue, and an envelope that holds 20 to 30 flanking genes should not veto it.
The floor's number was calibrated on *R. edulis* with antiSMASH regions as the denominator, which is the envelope here too, so T479 followed the
card to the letter and records the choice; it is the principal investigator's to revise.

**Decision needed (principal investigator):**

- **A.** Keep the envelope and 0.20 (T479 as built): four of the Af293 analogues are lost.
- **B (recommended).** Judge the floor on the **core extent** (`ConsolidatedBGC.core`, T443 b: the genes the detectors agree on), recording both
  counts (`query_genes_in_bgc` and `query_genes_in_core`). The consolidation computes the core after the top hit today, so the order of
  `ConsolidatedBGC` assembly changes; the number stays 0.20.
- **C.** Keep the envelope and lower the number (0.15 keeps nidulanin A out and lets the other three in; 0.08 lets all four in).

### 2. The readers of `label_eligible` beyond Step 3

`label_eligible`, `known_cluster` and the metrics are in the consolidated report, in BGC Annotate's `mibig_hit` rows and in `analog_hit`. Nothing
else reads them:

- **Chemical Classification** copies the top hit's `cluster_type` into `mibig_chemical_class` whatever the hit (`mibig_class_of_hit`), so the
  gliotoxin BGC's two-gene sesterfisherol hit still gives BGC_044b the class `terpene`. Decision 56 says a hit propagates a class or a product
  only when it may name the BGC: `mibig_class_of_hit` must give no class for a hit with `label_eligible` `false` and say why (the T439 / T440 class
  precedence, `known_structure_class` > backbone rule > `mibig_chemical_class`, is the other half and is not this card's).
- **The web** shows `mibig_top_hit` in the dashboard's top-hits table, the BGC Explorer, the MIBiG Synteny tab and the Dashboard's "Novel" tile
  (`isNovelCandidate`: a BGC with no `mibig_top_hit`). Decision 56: "no novelty claim anywhere; the 'Novel' rate goes", the statuses are
  `curated_match`, `weak_similarity` and `no_reference_match` with the wording of `consolidation.mibig_label.known_cluster_wording`. The words
  come from `known_cluster` (BGC with a hit) and BGC Annotate's summary `sources.mibig.known_cluster` (BGC without one, only when the report
  records that the search ran). This is T444's web part; one reader (`utils/…`, the T281 / T193 pattern), `frontendGuidelines.test.mjs` extended,
  a headless-Chrome check.
- **Exports**: the TSV, GFF3 and GenBank of the consolidation write `mibig_hit=<accession>` of the top hit; whether they should say `weak_similarity`
  is part of the same decision.

## Decided

**Board decision 61 (the principal investigator, 2026-10-29): option B.** The 0.20 query-coverage floor of decision 56 is judged on the **core
extent** of the BGC (`ConsolidatedBGC.core`, T443 part b), not on the envelope; both counts are recorded (`query_genes_in_bgc` and
`query_genes_in_core`); the number stays 0.20 (`TOOL_DEFAULTS["bgc_annotate"]["mibig_label_query_coverage_basis"]` is `core`, rule version 2).
The exports' `mibig_hit=` wording is part of the same decision (the user left the choice): the export keeps naming the best hit **as
evidence** and says its status beside it, in `mibig_known_cluster`.

## Task

1. Record the decision of section 1 and apply it (B changes `merger._build_bgc`: the core extent before the top hit).
2. `mibig_class_of_hit`: no class from a hit whose `label_allows` is `False`; `mibig_chemical_class_reason` says the rule's reason.
3. The web: one reader of `label_eligible` / `known_cluster`, the "Novel" tile and `isNovelCandidate` replaced by the statuses, the top-hits table and
   the Explorer worded from them, `types/bgc.ts` and the tests.
4. Docs: `docs/data_dictionary.md` §5 and §1.L, `docs/bgc_annotate.md` §13.9, `docs/chemical_classification.md`, `docs/bgc_mining.md`.

## Verify

```bash
python -m pytest tests/test_mibig_label.py tests/test_chemical_classification.py tests/test_annotation_context.py -q
npm --prefix web test && npm --prefix web run build
```

## Acceptance

- The decision of section 1 is recorded with the Af293 numbers re-measured.
- No ineligible hit gives a class in Chemical Classification, and no view of the web counts a BGC without a hit as novel.

## Outcome

**Built.**

- **The denominator (task 1).** `merger._build_bgc` computes the core extent **before** the MIBiG analogue (`judge_mibig_hits(..., core_extent_genes)`; `core_extent_genes_of`). `mibig_label.kcb_metrics` writes both pairs of counts on every hit (`query_genes_hit` / `query_genes_in_bgc` / `query_gene_coverage` for the envelope, `query_genes_hit_in_core` / `query_genes_in_core` / `query_gene_coverage_core` for the core) and `query_coverage_basis`, the pair the floor was read on; `label_decision` reads that pair. `LabelRule.query_coverage_basis` (`core` | `envelope`, `mibig_label_query_coverage_basis`) is recorded in `metadata.mibig_label_rule` and `MIBIG_LABEL_RULE_VERSION` is `2`. A BGC whose report records no core extent, or an empty one, is **not assessable** (`label_eligible` `null`, `label_detail` says so): an empty core is never the envelope (none on Af293). BGC Annotate's `antismash_harvest` reads the same core extent from the consolidated report for the KnownClusterBlast rows it judges (`HARVEST_VERSION` 4; the extent is in the scope fingerprint). **T480's constant** `mibig_entry_query_coverage_basis` is `core` too (`defaults.py` only; `mibig_entry_similarity.py` is untouched, so the card T523 that adds its min-matched-genes constant merges cleanly there; `test_mibig_entry_similarity.py` and three defaults-pinning tests were edited for the new default, and a test keeps the two constants equal).
- **Chemical Classification (task 2).** `mibig_class_of_hit` gives no class for a hit whose `label_allows` is `False`; `mibig_chemical_class_reason` is `the MIBiG top hit <accession> (<description>) may not name this BGC (<label_reason>: <failed check in words> (<check>); ...); it is kept as evidence and gives no class (board decision 56)` (`mibig_label.label_refusal`). A hit that records no eligibility, or that the rule could not assess, keeps the class it always gave (nothing is inferred). The T439 / T440 class precedence is not touched.
- **The web (task 3).** One reader, `web/src/utils/knownCluster.ts` (`knownCluster()`, `knownClusterCounts()`, `knownClusterHit()`; `toolStates.mibigSearchContext` gives it what the report records of the MIBiG search): statuses `curated_match`, `weak_similarity`, `no_reference_match` (only when `metadata.mibig_blast.status` is `completed`), `funbgcs_entry_only`, `not_assessed`, `not_recorded`, with `known_cluster_wording`'s sentences mirrored and pinned against `mibig_label.py`. `utils/novelty.ts`, `isNovelCandidate`, `NoMibigHitCell`, `noMibigHitWords`, `noveltyIsComputable` and the "% Novel" tile are gone: the tile is "MIBiG Matches & GCFs" ("15 of 61 curated", the other statuses, the sentence that denies novelty); `components/common/KnownClusterCell.tsx` is the cell of the top-hits table, the BGC Explorer ("MIBiG reference match") and the network's drawer; the Synteny tab shows the status chip, the sentence, the coverage counts and the checks the rule found, names the compound and draws the similarity pill only for a hit that may name the BGC. `types/bgc.ts`, `dataIngestion.test.mjs`, `frontendGuidelines.test.mjs` (a one-reader scan, the T431 scans re-pointed, 14 mutants), `knownCluster.test.mjs` (real Af293 records, 35 tests, 20 mutants), `miningStates.test.mjs` and `resultStates.test.mjs` follow.
- **The exports.** `mibig_hit=` / `top_mibig_hit` keep naming the best hit as evidence; `mibig_known_cluster` (`curated_match` | `weak_similarity`) is one more TSV column (after the core extent's, written only when some hit records a status), a GFF3 attribute and a GenBank qualifier; empty or absent for a BGC with no hit and for a hit that records none. The annotated TSV is still the consolidated one plus its columns.
- **Docs.** `docs/data_dictionary.md` (§1.L, §5, the JobParameters row, §8 analogue and `mibig_entry_*` rows, `analog_hit`), `docs/bgc_annotate.md` §13.9 and §17 item 13, `docs/bgc_mining.md`, `docs/chemical_classification.md` §2.2, `README.md`, `CLAUDE.md`. Policies (1.21.0) and vocabulary (1.12.0) are **not** bumped: reconciliation reads no new field, and `context_ingest` copies the hit's keys (its cache key holds the report's sha256).

**Measured on *A. fumigatus* Af293** (`results/GCF_000002655.1` cloned to a scratch tree, `funsuite consolidate --only antismash,fbgm,funbgcex,icsbgc,starfish --skip-bigscape --skip-corefinder` with this branch, the T443 split on and off; `funsuite chemical-structure --skip-raichu --skip-bgc-map --skip-ripp --no-paras`; `funsuite bgc-annotate --annotators context_ingest,antismash_harvest`; `funsuite chemical-classification --skip-classyfire --skip-npclassifier`, BGC-MAC off; nothing heavy ran, no BGC-MAC/MAP, no search):

- **The 27 BGC top hits of the unsplit consolidation (53 BGCs): 14 `true` and the borderline asperipin 2a on the core extent, against 10 `true` and the borderline one on the envelope** (the 14 are exactly the *R. edulis* rule's 14: no hit is lost to the coverage alone). The four the envelope vetoed pass: nidulanin A (3 of 8 core genes, 3 of 38 envelope genes), fumiquinazoline A (5 of 5, 5 of 27), hancockinone A (5 of 19, 5 of 31) and sartorypyrone A (6 of 17, 6 of 31). No BGC has an empty core or no core.
- **The split consolidation (61 BGCs): 29 hits, 14 `true`, 1 `borderline`, 14 `false`** (T479: 11, 1, 17). `analog_hit`: 15 BGCs carry a MIBiG analog hit (12 with the envelope floor): BGC_002b nidulanin A, BGC_045 fumiquinazoline A and BGC_052 sartorypyrone A regain theirs; no route changed (0 of 61).
- **Chemical Classification:** 15 of 61 BGCs get `mibig_chemical_class`, 0 of the 14 ineligible hits gives one; BGC_044b (the sesterfisherol hit, 2 reference genes) has none and says why, as do BGC_010 (YWA1), BGC_030 and BGC_044a.
- **Exports:** the consolidated TSV has `mibig_known_cluster` for 29 of 61 BGCs (15 `curated_match`, 14 `weak_similarity`), the GFF3 and GenBank 29 each; BGC Annotate's `context_ingest` summary groups the BGCs as 15 `curated_match`, 14 `weak_similarity`, 15 `no_reference_match`, 17 `funbgcs_entry_only`; its 165 KnownClusterBlast rows (`antismash_harvest`) all say `query_coverage_basis` `core`.
- **Web (headless Chrome 155 against `funsuite view` on that tree, port 8503, light and dark, 1280 and 390 px):** the dashboard tile reads "15 of 61 curated", the top-hits table and the Explorer ("MIBiG reference match") draw 15 cells with the four statuses, the Synteny tab of BGC_045 names fumiquinazoline A with a "Curated match" chip and that of BGC_044b shows "BGC0002162.3" with a "Weak similarity" chip, the sentence, the counts and "Checks not met: the reference cluster has too few genes", no page text says "novel" outside the denying sentence, no sideways page scroll (`scrollWidth` 1274 / 384 in a 1274 / 384 px window), 0 console errors. The GCF network drawer was checked on a **verification-only variant** of the scratch tree (a two-genome BiG-SCAPE record and four `gcf_id` written into its scratch copy, because the real run skipped BiG-SCAPE): the drawer says "Curated match" for BGC_045 and "Weak similarity, evidence only: BGC0002162.3" for BGC_044b.

**Left, with reasons.** The G3 nominators of Chemical Structure still read the top hit's accession (T479's note: routes are unchanged, 0 of 61); BGC Annotate's `mibig_analogue` (MIBiG 4.0 and 5.0rc1) is not read by any web view; both are card **T524**. A web job end to end and the Snakemake path were not run (the contract is additive and no workflow file changed).

**Commands:**

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_mibig_label.py tests/test_chemical_classification.py tests/test_annotation_context.py tests/test_mibig_entry_similarity.py tests/test_annotation_antismash_harvest.py tests/test_consolidation.py -q
npm --prefix web test && npm --prefix web run build
funsuite consolidate results/GCF_000002655.1 --assembly data/genomes/GCF_000002655.1/GCF_000002655.1.gbff --only antismash,fbgm,funbgcex,icsbgc,starfish --skip-bigscape --skip-corefinder
funsuite chemical-structure results/GCF_000002655.1 --skip-raichu --skip-bgc-map --skip-ripp --no-paras
funsuite bgc-annotate results/GCF_000002655.1 --annotators context_ingest,antismash_harvest
funsuite chemical-classification results/GCF_000002655.1 --skip-classyfire --skip-npclassifier
funsuite view results --host 127.0.0.1 --port 8080 --no-browser   # Dashboard "MIBiG Matches & GCFs", BGC Explorer "MIBiG reference match", BGC page > MIBiG Synteny
```
