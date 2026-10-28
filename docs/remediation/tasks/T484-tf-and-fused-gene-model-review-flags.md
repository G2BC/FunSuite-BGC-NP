# T484 · Transcription-factor and fused-gene-model review flags (no level change)

**Status:** todo

**Feature:** BGC Annotate · `transcription_factors` (T276), reconciliation flags · annotation pack 2026-10-28, lane Families, position 1

Python · effort M · depends on: none · spec §15, §23 · comparison rows B23, B24, B27, B21

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- **U7** Not done: capping orthology-only genes at E4 (D2), capping MHR-only TF calls at E4 (D3), using *R. edulis* as a validation genome (D6).
- D3 not done: MHR-only TF calls keep E3. This card adds review flags only. B24's superfamily rule is a switch left at today's behaviour until the PI decides.

## Why this card exists

- **MHR-only TF models.** In the *R. edulis* verification of 15 MHR-only models:
  - 6 had a gene-model or assembly problem (4 become tier 1 after a fix);
  - 4 had a canonical Zn2Cys6 below the Pfam gathering threshold, and 1 a divergent one still pending;
  - 2 had a degenerate Zn2Cys6, and 2 are Zn2Cys6-less.

  FunSuite's `tf_specific_non_dbd` flag on PF04082/PF11951 is read by no code.
- **Fused gene models.** 4 of 59 *R. edulis* P450s carry a second enzyme or transporter domain. FunSuite flags only P450–reductase fusions.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B23 · TF: fungal MHR domains (PF04082, PF11951) counted as DNA-binding.** FunSuite today: tf_domains.tsv gives PF04082 and PF11951 tf_role dbd with flag tf_specific_non_dbd (PI-confirmed). tf_candidate = tf when any non-discounted dbd family matches; the flag is not read by code (no reference in bgc_annotate/*.py). P12 gives regulation at E3.
  Measured: MHR-only verification (15 models; artifact 81273e61, corrected by lead 2026-10-28 after reviewer finding): 4 model correct with a canonical Zn2Cys6 below Pfam GA (REDUTMP_014190, 044520, 053350, 055970); 1 divergent Zn2Cys6 pending confirmation (REDUTMP_048570); 6 gene-model or assembly problems (004390, 054800, 056740, 076800, 090630, 111540; 4 tier 1 after fix); 2 degenerate Zn2Cys6 (001590, 008060); 2 genuinely Zn2Cys6-less (044100, 078820). Replay of FunSuite's TF rule on the R. edulis InterProScan TSV (provisional, no TE discount): 279 tf vs 287 report tier 1 (272 shared). 6 of the 7 FunSuite-only calls are MHR-only, and 5 of those 6 are verified defects (REDUTMP_004390 5' truncation, 056740 split gene, 076800 frame error, 090630 contig end, 111540 assembly split). FunSuite Af293 run: 10 of 66 BGC tf genes are MHR-only, all regulation.
  Code: src/funsuite_bgc_np/resources/tf/tf_domains.tsv:140; src/funsuite_bgc_np/resources/tf/tf_domains.tsv:167; src/funsuite_bgc_np/bgc_annotate/tf.py:576-584; docs/bgc_annotate.md:682-685 (P12); docs/bgc_annotate.md:1641-1645
- **B24 · TF: homologous superfamilies counted as DBD alone.** FunSuite today: Five superfamilies carry tf_role dbd: IPR008917, IPR008967, IPR010919, IPR016032 (flag superfamily_suspected) and IPR025659 (Tubby C-terminal-like, no flag). Decision 42 kept all 14 superfamilies as they are, and the code does not read superfamily_suspected.
  Measured: Replay (provisional): 1 FunSuite-only TF call from a superfamily alone (REDUTMP_022960, IPR025659 only).
  Code: src/funsuite_bgc_np/resources/tf/tf_domains.tsv:60-61; src/funsuite_bgc_np/resources/tf/tf_domains.tsv:68; src/funsuite_bgc_np/resources/tf/tf_domains.tsv:77; src/funsuite_bgc_np/bgc_annotate/tf.py:576-580; docs/tf_list_validation.md:117-122
- **B27 · TF: Zn2Cys6 without canonical cysteine motif (audit F35).** FunSuite today: tf_subtype records cysteine_spacing.canonical (E4) and catalytic rule zn2cys6_zinc_cluster checks the six Cys of PF00172. tf_candidate does not use either, so IPR001138 from any member gives tf/E3.
  Measured: R. edulis MHR-only verification: both F35 proteins have "Zn2Cys6 degenerate in genome". The replay shows FunSuite would also call both tf (IPR001138 + PF04082). FunSuite Af293 run: 3 BGC Zn2Cys6 proteins with non-canonical spacing all get regulation (2 at E3, 1 at E1) with no flag.
  Code: src/funsuite_bgc_np/bgc_annotate/tf.py:627; src/funsuite_bgc_np/bgc_annotate/tf.py:576-580; docs/bgc_annotate.md:1731; docs/bgc_annotate.md:1645
- **B21 · P450 fusions and merged gene models beyond P450-reductase.** FunSuite today: cyp_fusion only when PF00067 co-occurs with PF00258/PF00667/PF00175 (P450-reductase). cytochrome_p450 precedes vao_bbe_flavin_oxidase and mfs_transporter, so a P450 merged with another gene keeps the P450 class/tailoring, and the other class is only listed in the summary.
  Measured: Computed here: 4 of 59 R. edulis P450s carry another Pfam domain: REDUTMP_053340 FAD_binding_1+Flavodoxin_1+NAD_binding_1 (self-sufficient P450-CPR; FunSuite detects it), REDUTMP_041970 An_peroxidase+p450 (~1,071 aa; PPO-type architecture), REDUTMP_044840 FAD_binding_4+p450 (~915 aa; also labelled AA7 by dbCAN), and REDUTMP_060920 MFS_1+p450 (~948 aa). Whether the last two are merged gene models was not verified.
  Code: src/funsuite_bgc_np/bgc_annotate/p450.py:120; src/funsuite_bgc_np/bgc_annotate/p450.py:486-508; src/funsuite_bgc_np/resources/annotation_class_map.yaml:145; docs/bgc_annotate.md:2693-2704

## Task

1. **MHR-only flags (B23).** When only `tf_specific_non_dbd` families give the TF call, write `dbd_detected: false` and `tf_basis: tf_specific_non_dbd`, and add the gene flag `tf_without_dbd_check_gene_model`. Add `possible_split_tf` when the adjacent same-strand gene carries a Zn2Cys6 DBD without an MHR.
2. **Non-canonical Zn2Cys6 (B27).** Flag `dbd_motif_noncanonical` when the only DBD is Zn2Cys6, its spacing is non-canonical and its `zn2cys6_zinc_cluster` integrity is not competent.
3. **Superfamily-only DBDs (B24).** Switch `tf_superfamily_only_counts_as_dbd` (default **true**, today's behaviour; the PI decides). When false, a DBD family whose entries are all homologous superfamilies counts only together with another DBD family.
4. **Fused models (B21).** Reconciliation flag `possible_fused_gene_model` for two enzyme or transport classes on non-overlapping domain spans. Cited natural fusions are excluded: P450–CPR (`cyp_fusion`), An_peroxidase–P450 (PPO), PKS/NRPS modules. The flag never changes a role or level.
5. **Tests** on synthetic proteins of the four *R. edulis* architectures and the REDUTMP_056730/056740 split pair (as synthetic fixtures, no *R. edulis* data).

## Files

`src/funsuite_bgc_np/bgc_annotate/tf.py` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` · `src/funsuite_bgc_np/annotation_vocab.yaml` (flags) · `src/funsuite_bgc_np/defaults.py` · `tests/test_transcription_factors.py` · `tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` §15, §23

## Verify

```bash
python -m pytest tests/test_transcription_factors.py tests/test_annotation_reconcile.py -q
```

## Acceptance

- No Af293 level or role changes.
- The Outcome counts each new flag on Af293.

Commit: `feat(bgc-annotate): TF and fused-gene-model review flags (T484)`
