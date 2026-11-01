# FunSuite-BGC-NP readiness for the curated-Starship run (Mycology Nordics 2026)

**Date:** 2026-11-01. **Code reviewed:** FunSuite-BGC-NP `main` at `2bfe90fead4b6c9f607edfaa266a3f58ab72beff`
(2026-11-01 04:26 CET; 112 PRs merged since 2026-10-29). **Input set:** Starbase 0.4.0-pre (sha256 `3edbf09b…7e77`).
This set has 368 curated accessions (375 live curated records). Four curated records have no sequence and cannot run:
records 714 Foxy-1_Fusoxy_F207, 732 StarshipR_Psp, 741 Hephaestus and 3480 Phoenix.

**Evidence used:**

1. Static reading of the code and documentation at HEAD.
2. The six Starship runs in `results/`: SSB000029.1, 034.1, 082.1, 352.1, 684.1 and 756.1. Only SSB000034.1 involves a curated
   record. Only SSB000756.1 (auto_created) was started after HEAD; it finished at 07:16 UTC on 2026-11-01 and was re-checked (update 1).
3. Starbase metadata of the curated set.

The test suite was not run.

## Verdict

**Not ready yet.** One bug makes Step 0 fail on exactly the Starships with the best evidence. On single-Starship input,
BGC Mining calls near-zero-score single genes (a transposase, an ankyrin-repeat protein) as BGCs, and a whole-sequence
CoreFinder label can name their class (§1b, from SSB000756.1). Two reporting gaps would make the batch irreproducible and its
BGC counts wrong. The code fixes look small, but the f-BGM floor needs a calibrated value, which is your decision. After that,
and after a short pilot, the outputs can support a poster if the claims stay within the limits in §4.

## 1. Blocker

**B1: Step 0 crashes when host-model curation applies and a starfish-family locus has a host conflict.**

- **Cause.** In `gene_prediction/strategies.py`, `run_combined_strategy` binds `host` to the `HostModelsResult` (line 490).
  The family-site loop rebinds the same name to a per-site `curation.HostModel` (line 677). Line 695 then reads
  `host.lifted`.
- **Two failure modes.** If the last conflicting site returns a host model, Step 0 raises
  `AttributeError: 'HostModel' object has no attribute 'lifted'`. If it returns `None`, the host-annotation defect records
  (T565 rule 7) are silently dropped.
- **Observed** in `results/SSB000684.1` (2026-10-31 09:02). The element had placed on its host GCA_040142855.1 at identity
  1.0000, with 12 models lifted and 12 intact. The traceback ends at the same statement, which is line 695 at HEAD.
- **Not tested.** `tests/test_family_choice.py` tests `host_conflict` without a host stage. The curation tests never combine a
  host stage with a family-site conflict.
- **Exposure.** Curation applies only when the element places on its host. That is most likely among the 244 curated
  Starships with an NCBI host assembly (217 GCA, 27 GCF), which are the best-supported cases.
- **Fix.** Rename the loop variable (e.g. `site_host`). Add a regression test with a host stage plus a domain-incomplete host
  model at a YR locus. Re-run SSB000684.1.

## 1b. BGC calls on single Starships (update 1, from the finished SSB000756.1 run)

- **N1 (high, scientific): f-BGM's relative threshold makes single-gene false-positive BGCs on Starship input.**
  - FunSuite runs f-BGM with `pred_score_top_ratio = 0.01` and no absolute threshold (`defaults.py`; the run manifest agrees).
    Upstream then sets the threshold to the 0.99 quantile of the input's own peptide scores
    (`third_party/fbgm/source/src/model/fbgm/bgc_prediction.py:53`). On a 35-gene Starship that is the top-scoring gene,
    whatever its absolute score.
  - SSB000756.1: the only BGC is f-BGM's `BGC_1`. It is one gene (g00090) whose domains are HTH_32, HTH_33 and DDE_3 (a DDE
    transposase), with no core enzyme and a maximum score of 0.0006.
  - SSB000352.1 (earlier code): the only BGC is f-BGM's one-gene call on an ankyrin-repeat protein (Ank domains only, score
    0.0022).
  - Both became consolidated BGCs (tier Low) and are counted in `genome_summary.tsv`.
  - Fix (a threshold policy, so your decision): for Step 0 inputs, give f-BGM an absolute `--pred_score_threshold`, or add a
    consolidation floor for single-detector f-BGM calls with no core enzyme. Derive the value by calibration (for example the
    absolute score that top-1% selection gives on whole reference genomes). No value is proposed here.
- **N2 (medium, scientific): CoreFinder's whole-sequence label renames a sub-region BGC.**
  - `corefinder_names_the_class` (`consolidation/etl.py:342`) lets any CoreFinder class other than Other replace a BGC's class
    "Other". Since T614 this also applies to CoreFinder's label for the whole sequence.
  - The label "Terpene", computed over all 35 genes of SSB000756.1, became the class of the one-gene transposase call
    (`class_replaced: true`). The final outputs therefore report "Terpene=1".
  - Fix: when CoreFinder's scope is the whole sequence and the BGC covers only part of it, keep the label as evidence only, as
    T611 already does for the whole-sequence BGC.
- **N3 (bug, reporting): the `tools` column of `bgc_summary.tsv` is always empty.** `final_output.py:256` reads `p.get("tool")`,
  but `ToolEvidence` stores `tool_name`. SSB000756.1 lists f-BGM in `metadata.tools` yet has an empty `tools` cell.
- **R3 resolved.** Step 4 completes on the HEAD run of SSB000756.1. The 31 Oct run of the same ship (older code) had failed
  in CHAMOIS.
- **Stable Step 0.** The two SSB000756.1 runs (31 Oct and 1 Nov) kept the same 35 genes, rejected 44 and found the same two
  prometheusFam captains (one intact, one disrupted). Step 0 was `degraded` in both, because Starbase records no host assembly.

## 2. Must fix (or decide) before the batch

- **R1: the FunSuite commit is not recorded.** The outputs state only `funsuite_version 0.1.0`, which has not changed across
  the 112 PRs. `final_report` has no code identity; `git rev-parse` is used only for CASSIS. A publishable batch needs the
  commit and a dirty-tree flag in every run, and one frozen, tagged commit for all 368 runs.
- **R2: the whole-sequence pseudo-BGC is counted as a BGC.** T589 creates `BGC_001_<ship>` when no detector calls anything.
  This is by design: it lets Steps 2–5 run on every gene.
  - However, `genome_summary.tsv` counts it in `bgcs`, `tier_low`, `classes` (`Other`) and `genes_in_bgcs`
    (`final_output.py` lines 330–332).
  - SSB000034.1 therefore reports `bgcs = 1`, `classes = Other=1` and `tier_low = 1`, with no detection at all.
  - Only `bgc_summary.tsv` (column `whole_sequence`) and the web front-end tell the two apart.
  - Fix: report detections separately (e.g. `bgcs_detected`), or have the aggregation filter on `whole_sequence = true`.
    Every poster count must use detections only.
- **R3: Step 4 failed on the whole-sequence BGC. Resolved** by T631, verified on SSB000756.1 (§1b).
- **G1: no gene-cluster-family networking with Step 0.**
  - T616 skips BiG-SCAPE whenever Step 0 runs, by the user's instruction of 2026-10-31. Yet the submitted abstract promises
    "gene-cluster-family networking".
  - `funsuite bigscape <directory>` can cluster staged GenBank files, but no command stages the detected BGCs of many samples.
    `merge-reports` and `export` work on one sample only.
  - Needed: (a) a cross-Starship BiG-SCAPE over detected BGCs only, never whole-sequence pseudo-BGCs; (b) a cross-sample
    aggregation table. Both can be built on the Starbase side from `h_final_output`.
  - BiG-SCAPE seeding is already handled (PYTHONHASHSEED = 0 and the numpy seed, recorded in the manifest).
- **G2: Step 0 is untested on Starships of 100 kb or more.**
  - 151 of the 368 curated Starships are at least 100,080 bp, the length at which Tiberius chunks; 14 are over 500 kb. The
    runs so far cover only 53–78 kb.
  - T588 (a golden test on SSB000001.1) is still open.
  - Pilot before the batch: SSB000637.1 (697,938 bp, the largest; host GCA_028828895.1) and SSB002167.1 (299,009 bp, no
    host assembly, likely over the CoreFinder cap).
- **G4: compute time.**
  - SSB000034.1 (53 kb, 30 genes) took 25.5 min. Step 2 took 16 min of that, and InterProScan alone 672 s for 30 proteins,
    because its member images run emulated (amd64 on arm64).
  - SSB000756.1 (62 kb, 35 genes) took 27.5 min: Step 0 6.0, Step 1 3.3 and Step 2 18.1 min.
  - A linear fit through the two runs gives about 13.5 min per ship plus 0.40 min per gene. For 368 ships and about
    18,000–30,000 genes, that is roughly 205–281 h (8.5–11.7 days) sequential on the Mac. Two points only, so treat this as
    a rough figure.
  - That leaves room for one full pass before 26 November, at a frozen commit, unless Pelle or a reduced InterProScan member
    set is used (your decision).

## 3. Starbase-side items for the run

- Only 12 Starships have been exported so far (`uploads/`). The EXP-01 exporter (`starbase_core` 5ba824e8) must write all 368.
- **Host assembly per curated ship:** 217 GCA, 27 GCF, 19 JGI portal codes only (e.g. Aspwel1, Pennal1), 105 none.
  - Without an INSDC accession, Step 0 falls back to assemblies of the same species. Starships are strain-specific, so placement
    usually fails (SSB000756.1: GCF_000002655.1, GCA_058970245.1 and GCA_040126065.1 all below identity 0.99).
  - Step 0 then runs `degraded`, without host models.
  - This is correct behaviour. It does make the gene-model evidence differ between ships, so report each ship's host-model
    status.
- **Ships with known record defects** keep their Starbase taxonomy, which then drives host lookup and related-species
  evidence. Flag their results rather than drop them:
  - SSB000662.1–667.1: taxonomy disagrees with the names and captains, and the sequences are absent from the stated hosts.
  - SSB003769.1: C. globosum vs C. tenue.
  - One curated ship has no taxid.
- Duplicate and multi-status records (SSB000034.1, 093.1, 217.1, 274.1, 524.1) are merged correctly into the export comment
  (seen in SSB000034.1).

## 4. Scientific gaps that limit what the poster can claim (not blockers)

- **S1: the accuracy of the combined gene models is not measured.**
  - Benchmark v1 measured single predictors on 108 loci (best gene F1 0.42, Tiberius; the union of all five still misses
    4.3% of genes). Benchmark v2 of the combined default was withdrawn (user, 2026-10-29).
  - The abstract's claim that predictors were benchmarked is true. The poster should not state the accuracy of the final
    models.
  - Option for your decision: a small pre-registered check on the truth loci with host models switched off. The host models
    are the truth annotations, so leaving them on would be circular.
- **S3: annotation and chemistry calibration is still open.**
  - Open cards: T282 (annotation benchmark and thresholds), T507 (EC calibration), T470 (CHAMOIS and BGC-MAC read the envelope,
    not the core), T619 (curated-match validation, blocked on the PI's truth sets).
  - Step 5 activity scores are `not_computed`, so say "bioactivity-related and physicochemical properties", as the abstract does.
  - Predicted structures are NRPS backbones without modelled tailoring (`tailoring_modelled`), so present them as scaffolds.
- **G3: CoreFinder skips any sequence with more than 127 CDS** (documented). About 30–74 of the largest curated Starships will
  have no CoreFinder evidence. Report this coverage.

## 5. Checked and fine

- **Starbase metadata reaches the final output.** Captain (T632), family and boundary rows appear in
  `starship_summary.tsv`. On SSB000034.1, the captain g00020 is hephaestusFam and intact.
- **Host lookup order:** CLI option → sample sheet → DBLINK → Starbase `Host-Assembly` → organism name, with an
  identity ≥ 0.99 placement gate. Models from a strain that lacks the element are therefore never adopted.
- **Every Step 0 gene is annotated in Step 2 (T614).** Genes outside BGCs carry empty `bgc_ids` and are excluded from the
  per-BGC counts.
- **Final-output manifest:** real 64-hex SHA-256 values.
- **Step 0 size limit:** 1,192,580 bp, above the largest curated Starship.

## 6. Minimum path to a publishable curated run

1. Fix B1, add its regression test, and re-run SSB000684.1. Fix N3. Decide and calibrate the f-BGM floor (N1) and the
   CoreFinder scope rule (N2), then re-run SSB000756.1 and SSB000352.1. Neither should report a BGC unless a detector
   supports one.
2. Record the FunSuite commit and dirty flag in every run (R1), then tag the release used for the batch.
3. Fix or decide R2, and confirm R3 on SSB000756.1.
4. Run a pilot of six curated ships, one per regime:
   - SSB000003.1: 39,936 bp, GCF host, a truth-set ship.
   - SSB000475.1: 84,347 bp, GCA host, near the median.
   - SSB000235.1: 140,069 bp, GCF host, ≥ 100 kb.
   - SSB000599.1: JGI portal host only.
   - SSB000909.1: no host assembly.
   - SSB000637.1: 697,938 bp, the largest.

   Check the step statuses, gene counts and run times, and refine the compute estimate.
5. Export all 368 Starships, run the batch at the frozen commit, and keep a per-ship status table.
6. Run the cross-Starship BiG-SCAPE and the aggregation, using detected BGCs only.
7. Write the poster within the limits of §4.

The findings are also listed in `funsuite_curated_readiness_findings.tsv`.
