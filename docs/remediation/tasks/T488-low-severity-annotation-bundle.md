# T488 · Low-severity bundle from the comparison (tests, labels, small rules)

**Status:** todo

**Feature:** BGC Annotate · annotation pack 2026-10-28, lane Provenance, position 2 (last)

Python · effort M (split if it exceeds about ten files) · depends on: T477 (B12 part) · comparison rows B04, B07, B09, B10, B18, B22, B26, C11, C20, A01

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.

## Why this card exists

These are the low-severity items of the accepted package that are not folded into another card. Each is small; take them in the order listed.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B04 · P8 sm_overlap family list omits AA4 (vanillyl-alcohol oxidase).** FunSuite today: SM_OVERLAP_FAMILIES = {AA1, AA3, AA7} and P8 cazy_families [AA1, AA3, AA7]. The class map's own sm_oxidoreductase class vao_bbe_flavin_oxidase is "flavin oxidase of the vanillyl-alcohol oxidase / berberine bridge enzyme family" (PF08031, PF01565), i.e. the CAZy AA4 (VAO) fold as well as AA7.
  Measured: Computed here: of 80 R. edulis dbCAN3 AA calls, every AA7 (20) is on FAD_binding_4/BBE, every AA3 (17) on GMC_oxred, every AA1 (4) on Cu-oxidase, and both AA4 calls (REDUTMP_013470, REDUTMP_092650) on FAD_binding_4 + FAD-oxidase_C. Neither AA4 call had CUPP or eggNOG support.
  Code: src/funsuite_bgc_np/bgc_annotate/cazy_families.py:15; src/funsuite_bgc_np/resources/annotation_policies.yaml:208; src/funsuite_bgc_np/resources/annotation_class_map.yaml:165-173; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1312-1328
- **B07 · CAZy subfamily rule.** FunSuite today: No CAZy subfamily is asserted as class or subclass: subclass_from cazy_family uses the family feature_id (GH16), and CAZy subfamilies appear only as the cazy_subfamilies qualifier (from dbCAN HMM subfamily models and DIAMOND names). The cazy_subfamily feature type is a dbCAN-sub eCAMI group (GH3_e265), not a CAZy subfamily.
  Measured: Computed here: 292 R. edulis pairs carry a dbCAN3 subfamily call, but only 72 pass the CUPP-equality rule; dbCAN HMM and DIAMOND subfamilies conflict in 1 pair.
  Code: src/funsuite_bgc_np/bgc_annotate/cazy.py:255-260; src/funsuite_bgc_np/bgc_annotate/cazy.py:270-299; src/funsuite_bgc_np/resources/annotation_class_map.yaml:416-434
- **B09 · MEROPS M77 ("tryptophanyl aminopeptidase") on DMATS prenyltransferases.** FunSuite today: The pinned library holds four M77 units named "tryptophanyl aminopeptidase 7-DMATS/FgaPT1/FtmPT1/cdpNPT-type peptidase" (A. fumigatus, clan MV). Best hits to them give peptidase_family M77 rows; class precedence keeps dmats_prenyltransferase, and "peptidase" is named as another class.
  Measured: None from R. edulis (no M77 hit). FunSuite Af293 run: 7 M77 rows (AFUA_2G17990, 2G18040, 3G12930, 7G00170, 8G00210, 8G00250, 8G00620, several at 100 % identity). Every DMATS gene checked has "Other classes in its evidence: peptidase".
  Code: src/funsuite_bgc_np/resources/annotation_class_map.yaml:119; src/funsuite_bgc_np/resources/annotation_class_map.yaml:405-415; results/GCF_000002655.1/bgc_annotate/evidence/merops.tsv (run output); results/GCF_000002655.1/bgc_annotate/bgc_annotate.json (run output)
- **B10 · MEROPS DIAMOND sensitivity and target count.** FunSuite today: TOOL_DEFAULTS["merops"]: --sensitive, E 1e-5, --max-target-seqs 5, --max-hsps 1; best hit by bitscore, then E-value, then MERNUM.
  Measured: Not measured here (no like-for-like rerun).
  Code: src/funsuite_bgc_np/defaults.py:177-182; docs/bgc_annotate.md:2377-2383
- **B18 · P450 definition: PF00067 GA vs InterProScan PF00067/IPR001128.** FunSuite today: Candidate = InterProScan Pfam PF00067 match or any signature integrated in IPR001128 (PF00067, PRINTS PR00385); candidate_by records the signatures.
  Measured: Computed here on the R. edulis InterProScan 6.0.3.0 TSV: 59 proteins with IPR001128, 59 with PF00067, 44 with PR00385, 0 PRINTS-only. FunSuite's rule selects exactly the report's 59.
  Code: src/funsuite_bgc_np/bgc_annotate/p450.py:116-117; docs/bgc_annotate.md:2610-2616
- **B22 · P450 heme-thiolate Cys integrity.** FunSuite today: catalytic rule p450_heme_thiolate: the PF00067 heme-thiolate Cys at its match state (references P450nor Cys352, P450 BM3 Cys401). E2 for cyp_clade needs it competent.
  Measured: R. edulis: Cys present at HMM 411 in 57/59, 2 not covered (truncated domains); canonical FxxGxRxCxG in 45/59 (14 non-canonical with Cys present).
  Code: docs/bgc_annotate.md:1723; src/funsuite_bgc_np/resources/annotation_policies.yaml:282-283
- **B26 · TF list: obsolete InterPro IDs in InterPro 110.0.** FunSuite today: Six deleted accessions (IPR000005, IPR001808, IPR004022, IPR007087, IPR008895, IPR012294) match through the 110.0 entries integrating their former member signatures; IPR012294 matches through SSF55945 (integrated nowhere).
  Measured: R. edulis TF_list_Shelest2017_InterPro_tier_classification.tsv: 7 obsolete rows over the same 6 distinct IDs (IPR008895 maps to IPR046757 and IPR013272). Mappings differ in detail: the report maps IPR012294 -> IPR012295 and IPR000005 -> IPR018060, while FunSuite uses IPR018060, IPR018062 and IPR020449 for IPR000005.
  Code: docs/bgc_annotate.md:1555-1560; docs/tf_list_validation.md:96-100; src/funsuite_bgc_np/resources/tf/tf_domains.tsv (status deleted, match_accessions)
- **C11 · DeepLoc helper env: documented setuptools/pkg_resources boundary is wrong.** FunSuite today: workflow/envs/deeploc2.yaml comment says pkg_resources is "no longer" shipped by setuptools >= 81, and pins setuptools 75.8.2 (also torch 2.5.1, transformers 4.46.3).
  Measured: Checked here from the PyPI wheels: setuptools 80.9.0 and 81.0.0 contain pkg_resources/__init__.py; 82.0.0 does not. R. edulis ran DeepLoc Accurate with setuptools 81.0.0.
  Code: workflow/envs/deeploc2.yaml:25-26; workflow/envs/deeploc2.yaml:44; src/funsuite_bgc_np/deeploc2.py:127
- **C20 · P11 signal-peptide exception: SP source unspecified (policy not yet implemented).** FunSuite today: P11 (annotation_policies.yaml) keeps an unconfirmed-source or ORF-rescue gene ≤E4 unless its BGC holds PF11807 (DUF3328) and the gene has a signal_peptide row. The feature type, not a tool, is named, so SignalP, DeepTMHMM2 and Phobius SIGNAL_PEPTIDE rows would all qualify. reconcile.py has no P11 implementation (grep finds only the docstring mention), consistent with T283/T291 being unbuilt.
  Measured: Af293 SP agreement: SignalP-only 7, DeepTMHMM2-only 12 of 104 SP proteins (C02); R. edulis SignalP-only 24, TMbed-only 73.
  Code: src/funsuite_bgc_np/resources/annotation_policies.yaml:249-253; docs/bgc_annotate.md:680-681; src/funsuite_bgc_np/bgc_annotate/reconcile.py:21
- **A01 · InterProScan release, members, modes.** FunSuite today: Same release and data: INTERPROSCAN_VERSION 6.0.3.0 and INTERPRO_DATA_VERSION 110.0, with upstream's TreeGrafter fix 3c7942b installed at setup, sha256-pinned and in the cache key. Same command flags: --goterms --pathways --formats json,tsv --no-matches-api, NXF_OFFLINE. SignalP-Euk runs in licensed fast mode. FunSuite runs DeepTMHMM2 and SignalP 6 always, does not run TMbed (card T329) and has no Phobius installer.
  Measured: None needed: the two runs use the same software and data. The member differences (DeepTMHMM2 vs TMbed) concern localization, which belongs to the localization track.
  Code: src/funsuite_bgc_np/interproscan.py:6-19; src/funsuite_bgc_np/interproscan.py:108; src/funsuite_bgc_np/interproscan.py:119; src/funsuite_bgc_np/interproscan.py:376-379; docs/bgc_annotate.md:965-979; docs/bgc_annotate.md:1159-1172

## Task

1. **B04.** Add AA4 to P8's `cazy_families` and to `cazy_families.SM_OVERLAP_FAMILIES`; make one read the other, with a test that they stay equal.
2. **B07.** `feature_label` "eCAMI group <model> of <family>" on `cazy_subfamily` rows (label only).
3. **B09.** Regression test: a DMATS with an M77 row keeps `dmats_prenyltransferase`.
4. **B10.** MEROPS DIAMOND A/B on the Af293 proteome: `--sensitive`/5 targets against `--more-sensitive`/25. Change the constant only if a BGC gene changes family.
5. **B18.** A protein with PR00385 only is a P450 candidate whose summary says "PRINTS fingerprint only, no PF00067 match".
6. **B22.** `motif_canonical` qualifier on the heme-Cys integrity row.
7. **B26.** Test that each deleted InterPro accession of the TF list resolves to a current InterPro 110.0 entry or signature.
8. **C11.** Correct the DeepLoc env comment on the setuptools/`pkg_resources` boundary (≥ 82).
9. **C20.** Specify P11's `exception_gene_sources` (SignalP, then DeepTMHMM2 or Phobius only when SignalP did not run) before T283/T291 are built.
10. **A01.** Name 3c7942b as an unreleased upstream patch on top of InterProScan 6.0.3.0 in the report text. At each release check, test whether a tagged release contains PR #360.

## Files

`src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/bgc_annotate/cazy_families.py` · `src/funsuite_bgc_np/bgc_annotate/cazy.py` · `src/funsuite_bgc_np/bgc_annotate/p450.py` · `src/funsuite_bgc_np/bgc_annotate/catalytic.py` · `workflow/envs/deeploc2.yaml` (comment only) · `tests/` (one file per item) · `docs/bgc_annotate.md` §6.2 P8/P11, §12, §16, §19, §22

## Verify

```bash
python -m pytest tests -q -k "cazy or p450 or merops or tf_list or catalytic"
```

## Acceptance

Each item's test passes. B10's A/B result is in the Outcome.

Commit: `chore(bgc-annotate): low-severity items from the R. edulis comparison (T488)`
