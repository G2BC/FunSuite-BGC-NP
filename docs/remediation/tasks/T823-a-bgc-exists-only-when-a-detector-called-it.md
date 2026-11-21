# T823 — A BGC exists only when a BGC Mining detector called it

**Status:** in progress (branch t823-a-bgc-exists-only-when-a-detector-called-it; backend and tests done, web, docs and live checks follow). Builds on main ab34279d, which holds T825 and T826 (built as T817 and T818 and renumbered; merged in #560 and #561).

## The user's rule (2026-11-21, verbatim)

> When I started the development of starship analyses, I considered the each whole starship sequence as a cluster, just to run the annotation downstream analyses for each gene. This was a terrible choice, because now some gaps/issues in the rules are related to this, considering the whole starship as a bgc, even when no bgc was found in the sequence. I think P13 contain one of this issues. let's review everything to solve all related problems.
>
> BGC only can be found by a BGC prediction tool
>
> starships without BGCs are just sequences with genes to be annotated.

And: "keep older results as they are, changes just for new runs. doesn't need to open old results in the new frontend".

This reverses T589's rule of 2026-10-30 ("the downstream analysis must run normally considering the whole sequence as a BGC"). T614 made it unnecessary: BGC Annotate annotates every Gene Prediction gene, in a BGC or not (`genes_outside_bgcs`).

## Measured on the kept EBC batch (368 curated Starships, v0.2)

- 344 of 368 Starships (93 %) have only the whole-sequence BGC; 22,315 genes (88 %) are analysed as genes of a BGC. 24 have a detected cluster (652 genes in clusters, 2,327 outside).
- P13 `membership_support_weak`: 17,051 of 25,294 genes; 16,617 of them in no detected cluster (15,839 on CoreFinder's `other` alone). Every gene of a whole-sequence BGC with no anchor is an "edge" gene (`reconcile._edge`).
- P4 `housekeeping_likely`: 75 genes, all at the "edge" of a whole-sequence BGC.
- Curated match: 73 of the 344 whole-sequence BGCs carry an S4 record (the element reported as `weak_similarity` to a curated cluster); none reached S1/S2, so no curated structure of record came from it on this batch. The rule has no locality test on the Starship side, so it could.

## What changes (new runs only)

### BGC Mining
1. Delete the rule: `consolidation/whole_sequence.py`, `ConsensusMerger.whole_sequence_bgcs`, the block in `etl.py` (~1116-1151, 1237), `TOOL_DEFAULTS["whole_starship_bgc"]` (and its `FIXED_SECTIONS` entry), `WholeSequenceBgc`, `WholeStarshipRuleMetadata`, `ConsolidatedBGC.whole_sequence`, `metadata.whole_starship_bgc`, the `no_detector` tier (`EvidenceTier`, `evidence_tier.py`, the tier validator), the `whole_sequence` branch of `corefinder_evidence.evidence_only_reason`.
2. Move `from_step_0` / `STEP_0_INPUT` out of `whole_sequence.py` (they gate all Gene Prediction handling; `captain_words.reads_step_zero` already holds the same test) and keep the sync test with `gene_prediction.hand_off`.
3. `fbgm_evidence.py`: its set-aside no longer hands over to the rule (docstring, the `fbgm_evidence_only` count of the record).
4. `bgc_mining.gff3` of a Gene Prediction input writes the genes outside every BGC (`write_consolidated_gff3(include_outside_genes=True)`), else a zero-BGC Starship's GFF3 has no gene.
5. Text: `cli.py` `--asked-tools` help and the two workflow comments that name `whole_sequence.detectors_asked` (`asked_tools` itself stays: `mining_status` reads it).
6. **CoreFinder runs only on predicted BGCs, never on a whole Starship (D1).** A Gene Prediction input takes the genome's cluster-scope path (one cluster GenBank per consolidated BGC; nothing runs when there is no BGC). Removed: `run_and_integrate_corefinder(sequence_scope=True)`, `export_sequence_genbanks` (`consolidated/sequences/`), the windows of T637 (`corefinder_windows.py`, `TOOL_DEFAULTS["corefinder"]["window_cds_max"]`, `CorefinderWindow`), `CorefinderSequenceRun` / `metadata.corefinder.sequences`, the sequence version of `corefinder_names_the_class` and `class_kept_as_evidence` (T642), the `whole_sequence` / `window` `metadata.scope` of a CoreFinder tool prediction (`COREFINDER_WHOLE_SEQUENCE_SCOPE`, `COREFINDER_WINDOW_SCOPE`, `structure_routing.corefinder_votes`' skip), the whole-Starship `cand_cluster` GenBank feature, and **the T614 rule that forces CoreFinder on with Gene Prediction** on every path (`--skip-corefinder` refused, `discover_bgcs(from_gene_prediction=True)` refusing `skip_corefinder`, `common.smk`'s refusal and gate, the web job forcing it and the launcher's fixed box): CoreFinder is switched as for a genome. Genes outside every BGC carry no CoreFinder label: `context_ingest` (`source.scope` `sequence`), `final_genes` (`corefinder_label` / `corefinder_status` / `corefinder_scope`, T638's `genes_corefinder_labelled` must not count an outside gene as a shortfall), the final GenBank/GFF3 `fs_corefinder_label`, and the web's CoreFinder column of the Genes view follow.

### BGC Annotate
7. Remove the whole-sequence plumbing: `BgcInput.whole_sequence`, `go_summary` exclusion, `context_ingest` / `starship_cargo` `whole_sequence` qualifier and `whole_sequence_bgcs` summary, `virulence_axis.bgc_cargo`'s copy, `BgcStarshipCargo.whole_sequence` (make the model ignore the old key rather than forbid it).
8. P4 / P9 / P13: no policy text changes; they are right once the stand-in is gone (`is_edge` needs a BGC). **T825's P4 `detected_clusters_only`, T826's P13 `detected_clusters_only`, `BgcContext.whole_sequence` and the `p4_whole_sequence` / `p13_whole_sequence` counts are removed** (they exist only for the stand-in). P20 `outside_cluster` / P1 `cluster_membership` read "a BGC lists the gene" again. Ordering: **decision D4.**
9. **P12 `possible_split_tf` reads adjacency on the sequence (D2)** for every gene, in a BGC or not: `GeneInScope` / `GeneInput` carry scaffold, start and end (`load_scope` already has them), and the flag's wording names the neighbouring gene, not a BGC.
10. Self-resistance with zero BGCs: today `no_bgcs` -> tool run `done` -> `rb.run_state` says "assessed, none". It must say not assessed (no BGC gene to test), never a negative.
11. **No new annotated GenBank (D3):** the final output's `<sample>.gbk` is the annotated GenBank of a Starship with no BGC; BGC Annotate keeps writing per-BGC files only (its GFF3 and genes TSV already list every gene).
12. Check `donor_independence.e1.in_bgcs` / `outside_bgcs` and `summary.scope` read right for a zero-BGC Starship (they should: the outside genes are counted apart).

### Chemistry steps
13. They run and write valid empty reports on zero BGCs and end `complete` (verified by reading `step_status`). Fix: Chemical Classification's "not started" branch for CHAMOIS and BGC-MAC (`if records and all(...)`, ~1271, ~1295) must also take `not records`, so a zero-BGC run records them skipped instead of a pre-flight and an empty batch.
14. Cosmetic: the structure card's `route_count_words` on all-zero counts ("0 BGC(s) routed: ; ...").

### Final output
15. `final_detection.py`: drop `whole_sequence_bgc` and the README sentence; `no_bgc_detected` stays (true with zero BGCs). `final_output.py`: drop `bgc_summary.whole_sequence` and `tier_no_detector`; `starship.py` drops `bgcs[].whole_sequence`. `final_report.schema.json` follows.
16. Final GFF3: no blank line when there is no BGC line (`final_output.py` ~212).

### Web
17. Remove the whole-sequence readers: `utils/wholeSequence.ts`, `components/common/WholeSequenceNote.tsx` and their uses (`ClusterHeading`, `ClusterTierCell`, `ClusterTableParts`, `GenomicTrackCanvas` export subtitle, `NoBgcNotice` rule line), the special cases in `contextBar.ts` (`clusterEntries` filter, `unofferedCurrent`), `sampleViews.ts` (`wholeSequenceIds`), `sequenceGenes.ts` (`inWhole`, `splitWords`), `starshipGenes.ts` / `dashboardGenes.ts` (`clusterIds` / `isDetected` filters), `starshipDashboard.ts` (`detectedClusters`), `genomeBgcPrediction.ts`, the `no_detector` tier word, the types in `bgc.ts`.
18. The Starship dashboard says "No detector called a cluster on this element" from the BGC Mining tool runs (`miningToolState`, already computed as `ran`), not from the stand-in's count (`starshipDashboard.ts` ~204, ~428), so the BGC Prediction section and its chip stay for a zero-BGC Starship.
19. Old trees are not opened by the new frontend (the user's answer): no compatibility reader is kept.

### Docs and tests
20. `docs/features_and_rules.md` (the whole-sequence rule and every rule that names it), `docs/bgc_mining.md`, `docs/gene_prediction.md` §3.1, `docs/bgc_annotate.md` (P4/P13 text, cargo, GO groups), `docs/data_dictionary.md` (§1.M, §2.I, the cargo field), `docs/results.md`, CLAUDE.md's paragraphs on T589 / T611 / T644 / the GO record. Tests: `test_whole_starship_bgc.py` becomes the test of the new rule (a no-detector Starship has zero BGCs, every gene outside, annotated); the other pinned tests follow; web fixtures regenerated.
21. A/B on the kept batch by reconcile replay with the stand-in's genes moved outside every BGC: expected P13 on 434 genes and P4 `housekeeping_likely` on 0 Starship genes beyond detected clusters; Fusarium unchanged gene for gene.

## Decisions (the user's answers of 2026-11-21)

- **D1 — CoreFinder:** "corefinder must run only for predicted BGCs, never for whole starships." (item 6; this also ends T614's forced CoreFinder and T637's windows). Confirmed the same day: on a Starship with a BGC, CoreFinder is switched on and off exactly as for a genome; it is no longer forced on.
- **D2 — P12 outside a BGC:** read adjacency on the sequence (item 9).
- **D3 — GenBank of a zero-BGC Starship:** the final output's `<sample>.gbk` (item 11).
- **D4 — Order:** built after T826 (done); this card removes T825's and T826's `detected_clusters_only` switches (item 8).
- Older results: kept as they are; the new code and the web need not read them (item 19).
