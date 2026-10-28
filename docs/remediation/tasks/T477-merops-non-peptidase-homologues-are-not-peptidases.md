# T477 · MEROPS non-peptidase homologues (X.9nn) are not peptidases; S10 becomes an E2 source

**Status:** todo

**Feature:** BGC Annotate · `merops` (T273) and reconciliation · annotation pack 2026-10-28, lane Bugs, position 1

Python · effort M · depends on: none · spec §20, §6.2 P16 · comparison rows B08, B11, B12, B29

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

- This is a confirmed misclassification on Af293. A carboxylesterase (AFUA_7G01180, S09.979, whose own EC is 3.1.1.7), an FGAM-synthase homologue (AFUA_5G02720, C56.972) and an epoxide-hydrolase homologue (AFUA_4G03270, S33.971 at 29.5% unit coverage) are all classed `peptidase`.
- S09 and S33 are α/β-hydrolase folds, which are common tailoring enzymes in BGCs.
- FunSuite's installed library holds 465 X.9nn units of 5,098: 350 in peptidase families and 115 in inhibitor families.
- *R. edulis* (§15) separated 62 non-peptidase homologues from 209 peptidases and 5 inhibitors.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B08 · MEROPS non-peptidase homologues (identifier X.9nn) counted as peptidases.** FunSuite today: merops_db parses merops_id and sets inhibitor = (unit_kind == "inhibitor"). No NPH flag exists (grep for non-peptidase/homologue in merops_db.py, merops.py, class map and reconcile.py: no hit). The class map peptidase class matches any peptidase_family row with inhibitor false (role other_enzymatic, EC 3.4.).
  Measured: R. edulis: 62 of 271 peptidase-unit best hits are NPH (S09 16, T01 proteasome alpha 10, S33 epoxide hydrolases/lipases 8, C26 amidotransferases 6, M38 5, ...). FunSuite's own installed library (third_party/merops/merops.refs.tsv, computed here) holds 465 X.9nn units of 5,098: 350 "peptidase unit" with inhibitor false (e.g. S33.971 epoxide hydrolase, S33.990 haloalkane dehalogenase, S09.951 brefeldin A esterase, C26.957 GMP synthase) and 115 in inhibitor families. In the FunSuite Af293 run (results/GCF_000002655.1, 2026-10-23), 5 of 29 MEROPS best hits are NPH: AFUA_7G01180 (S09.979 acetylcholinesterase, 94.6 % unit; only PF00135 COesterase) -> class peptidase (S09), other_enzymatic, E3; AFUA_5G02720 (C56.972 FGAM synthase, 97 % unit) -> class peptidase (C56), other_enzymatic, E3, with a P1 conflict (EC 6.3.5.3); AFUA_4G03270 (S33.971, 29.5 % unit) -> class peptidase (S33).
  Code: src/funsuite_bgc_np/merops_db.py:214; src/funsuite_bgc_np/merops_db.py:260-262; src/funsuite_bgc_np/merops_db.py:375-376; src/funsuite_bgc_np/resources/annotation_class_map.yaml:405-415; docs/bgc_annotate.md:2384-2396; results/GCF_000002655.1/bgc_annotate/evidence/merops.tsv (run output)
- **B11 · MEROPS unit-coverage floor 0.5: class still named from the capped row.** FunSuite today: reconcile_merops_min_unit_coverage 0.5 (decision 42, T340): a peptidase_family row under the floor counts at most E4, gives no role and is never an E2 source. The protein class is still chosen from it.
  Measured: Same 0.5 floor in both pipelines (report: flag; FunSuite: E4 cap). FunSuite Af293 run: AFUA_4G03270 has no InterProScan Pfam/IPR domain row; its only class source is the S33.971 (epoxide hydrolase NPH) hit covering 29.5 % of the unit. The gene record reads "Unknown, conserved (E3). Class: peptidase (S33)".
  Code: src/funsuite_bgc_np/defaults.py:109; docs/bgc_annotate.md:705-711 (P16); src/funsuite_bgc_np/bgc_annotate/reconcile.py:1031-1037; results/GCF_000002655.1/bgc_annotate/bgc_annotate.json (AFUA_4G03270)
- **B12 · MEROPS inhibitor units.** FunSuite today: inhibitor = unit_kind == "inhibitor" (header "{inhibitor unit: ...}"); the peptidase class excludes inhibitor rows; no inhibitor class exists, so an inhibitor hit gives no class.
  Measured: Report: 5 inhibitors of 276 best hits. FunSuite library: 683 inhibitor units (§20.8); 115 NPH units belong to inhibitor families and carry inhibitor true.
  Code: src/funsuite_bgc_np/merops_db.py:375-376; src/funsuite_bgc_np/resources/annotation_class_map.yaml:415
- **B29 · Catalytic integrity: S10 rule exists but cannot give E2.** FunSuite today: serine_carboxypeptidase_triad (PF00450, T334/T388) is an active rule, but P16 e2_sources lists peptidase_family only for S08 (PF00082) and S09 (PF00326); the spec table still says S8 and S9 only.
  Measured: Not applicable to R. edulis. FunSuite Af293: AFUA_6G00310 (S10.014 carboxypeptidase O, 79.6 %) and AFUA_5G14610 (S10) are BGC S10 genes that could reach E2 if competent.
  Code: src/funsuite_bgc_np/resources/annotation_policies.yaml:282-285; docs/bgc_annotate.md:1735; docs/bgc_annotate.md:736

## Task

1. **Flag the homologues in `merops_db`.** Add metadata `non_peptidase_homologue` = the identifier matches `^[A-Z]\d+[A-Z]?\.9\d\d$`, in peptidase **and** inhibitor families. **Verify this convention against MEROPS's own identifier documentation before coding**; Claude Science did not reach that page. Bump the builder version and rebuild from the pinned `meropsscan.lib` at setup.
2. **Rows.** An NPH row gets `feature_label` "<family> non-peptidase homologue", qualifier `non_peptidase_homologue: true` and level hint E4.
3. **Class map.** `peptidase` (and the inhibitor class) match only `non_peptidase_homologue: [false]`. P16 `e2_sources` never take an NPH row.
4. **S10 as an E2 source (B29).** Add `S10: [PF00450]` to P16 `e2_sources`, with a test that AFUA_6G00310 reaches E2 when PF00450 integrity is `competent`.
5. **Capped rows name no class (B11).** When the only rows naming a class are capped by the MEROPS unit-coverage floor (T340), the gene gets no class from them. Switch `reconcile_class_from_capped_rows: false`.
6. **Policy and class-map version bumps.** Tests on fixture units S33.971, C56.972 and S09.979.

## Files

`src/funsuite_bgc_np/merops_db.py` · `src/funsuite_bgc_np/bgc_annotate/merops.py` · `src/funsuite_bgc_np/resources/annotation_class_map.yaml` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` · `src/funsuite_bgc_np/defaults.py` · `tests/test_merops.py` · `tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` §20, §6.2 P16

## Verify

```bash
funsuite setup --tools merops
python -m pytest tests/test_merops.py tests/test_annotation_reconcile.py -q
funsuite bgc-annotate <Af293 run dir>
```

## Acceptance

- AFUA_7G01180, AFUA_5G02720 and AFUA_4G03270 are no longer class `peptidase`.
- The Outcome lists the class each one now gets.
- The Af293 count of NPH rows (5 of 29 MEROPS best hits) is reproduced.

Commit: `fix(bgc-annotate): MEROPS non-peptidase homologues are not peptidases (T477)`
