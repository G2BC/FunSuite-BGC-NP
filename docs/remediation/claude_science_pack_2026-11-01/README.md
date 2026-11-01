# Claude Science pack of 2026-11-01: Step 0 Starships, every gene annotated and shown, and readiness for the curated-Starship run

Claude Science's readiness review of FunSuite-BGC-NP for the run on the 368 curated Starships of Starbase 0.4.0-pre (Mycology Nordics 2026, 26–27 November). It was written against `main` `2bfe90fe` (2026-11-01 04:26 CET) and the runs in `results/`. The run SSB000756.1 at HEAD (finished 2026-11-01 07:16 UTC) was re-checked. The pack has 12 task cards, T635–T646.

- **Ids.** Imported on 2026-11-01 with the ids unchanged: T635–T646 were free. T633 is on no card in the repository and was not used.
- **Assessment.** `funsuite_curated_readiness_review.md` (version 2), in this directory. It also covers Starbase-side items (the EXP-01 export of all 368 Starships, record defects) that are not FunSuite cards.
- **Method.** Static reading of the code and documents at HEAD, plus the outputs of the Starship runs in `results/` (SSB000029.1, 034.1, 082.1, 352.1, 684.1, 756.1). The test suite was not run by Claude Science.

## The user's requirement of 2026-11-01

"ensure that all predicted genes for each starship (only when Step 0 run) will be annotated (corefinder + step 2 bgc annotate) and all genes will be showed on the web interface step 1 and 2" (the user, 2026-11-01).

| Part of the requirement | State at HEAD (measured on SSB000756.1, 35 Step 0 genes) | Card |
|---|---|---|
| BGC Annotate annotates every Step 0 gene | Met by T614: 35 `GeneAnnotation`s, 34 of them outside every BGC | (T638 checks it on every run) |
| CoreFinder labels every Step 0 gene | Met at 127 CDS or fewer (35 of 35). A longer sequence is skipped (T614 decision 3); 30–74 of the 368 curated Starships are expected to be longer | **T637** (decision card) |
| The annotation reaches the final output | **Not met.** `genes.tsv` has 1 row; GBK/GFF3 carry no annotation on the 34 outside genes; no CoreFinder label anywhere | **T636** |
| Coverage is checked, not assumed | Not done | **T638** |
| Every gene shown on the web, Step 1 | **Not met.** Step 1 shows BGC genes only (1 of 35) | **T639** |
| Every gene shown on the web, Step 2 | Mostly met by T614 (BGC genes plus "Genes outside every BGC"). The CoreFinder label is missing on BGC genes, and there are no reconciled counts and no all-genes list | **T640** |

## Findings of the review and their cards

| Review id | Finding | Card |
|---|---|---|
| B1 | Step 0 crashes, or silently drops host defects, when host curation applies and a family site has a host conflict (`host` rebound in `run_combined_strategy`) | T635 |
| N1 | f-BGM's relative top-1% threshold calls near-zero single genes as BGCs on Starships (a transposase at 0.0006, an ankyrin protein at 0.0022) | T641 (decision) |
| N2 | CoreFinder's whole-sequence class names a one-gene BGC's class ("Terpene") | T642 (decision; revisits T614 decision 5) |
| N3 | `bgc_summary.tsv` `tools` is always empty | T643 |
| R1 | No FunSuite commit in the outputs | T645 |
| R2 | The summaries count the whole-sequence BGC as a BGC | T644 (decision) |
| G1 | No gene-cluster-family networking across Starships (T616 skips BiG-SCAPE with Step 0) | T646 |
| G2 | Step 0 is untested on Starships of 100 kb or more (151 of 368 curated) | existing **T588** (golden for SSB000001.1) |
| R3 | CHAMOIS failed on the whole-sequence BGC | resolved by T631, verified on SSB000756.1 |

## Decisions the user is asked for

- **T637** D1–D4: how CoreFinder covers more than 127 CDS (recommended: overlapping windows of 127 CDS, stride 64, each gene labelled from its most central window), what happens to the window classes, and whether shorter sequences stay as they are.
- **T641** D1–D3: f-BGM's threshold for Step 0 inputs (recommended: an absolute threshold calibrated on whole reference genomes, for Step 0 inputs only). No value is proposed before the calibration.
- **T642** D1: CoreFinder's class on a BGC smaller than CoreFinder's input (recommended: evidence only).
- **T644** D1: new detected-only summary columns (recommended) or a change of meaning of the existing ones.
- **T638** item 3: a coverage shortfall makes the final output `degraded` (recommended) rather than `failed`.

## Lane order (before the curated batch, unless marked)

1. **T635** (blocker) ∥ **T643** ∥ **T645**: independent fixes.
2. **T641** and **T642** decided, then implemented. Re-consolidate copies of SSB000756.1 and SSB000352.1.
3. **T644**, then **T636**, then **T637** (decided), then **T638**. These are the final output and coverage cards. T636 adds the `corefinder_scope` column that T637 fills with `window`.
4. **T639** ∥ **T640** (web; they read T636/T638's fields).
5. Existing **T588**, plus a pilot of six curated Starships run by the user: SSB000003.1, SSB000475.1, SSB000235.1, SSB000599.1, SSB000909.1, SSB000637.1. The six cover a RefSeq host, a GenBank host, 100 kb or more, a JGI-only host, no host assembly, and the largest Starship.
6. Batch of the 368 curated Starships at one tagged commit (T645 records it).
7. **T646** after the batch: networking of the detected BGCs across Starships.
