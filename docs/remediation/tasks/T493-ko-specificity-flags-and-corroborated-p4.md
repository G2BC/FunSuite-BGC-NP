# T493 · KEGG KO specificity flags (R1–R4), KO support (S1/S2) and a corroborated P4

**Status:** todo (S2 dropped by decision 59: S1 only)

**Feature:** BGC Annotate · reconciliation P4 · annotation pack 2026-10-28, lane EC, position 5

Python · effort M · depends on: T490 (KO cross-references), T492 (KofamScan) · prerequisite of T474, T476 · spec §6.2 P4, §18, §23 item
10 · comparison rows A08, A09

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
- Orthology-only genes keep their current level (D2 not done). This card changes how a KO is **used**, not the level rule.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A09 · P4 primary-metabolism filter relies on uncorroborated eggNOG KOs.** FunSuite today: P4 reads any eggNOG kegg_ko on the 2,900-KO list. It flags housekeeping_candidate and, at a BGC edge, sets role housekeeping_likely unless the gene's own class gives a role at E3. eggNOG confidence is not read, and no KofamScan or Swiss-Prot corroboration is required.
  Measured: R. edulis §13 numbers above. FunSuite's own measured false positives (spec §23 item 10): K00002 from an aldo-keto reductase on a zinc ADH (AFUA_6G00510), K01593 on a transposase-domain protein (AFUA_6G09470), K01113 on a zinc ADH (AFUA_6G09590). On Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 95 genes flagged housekeeping_candidate and 29 housekeeping_likely. 40 of the 101 P4-list KO rows on flagged genes have eggNOG confidence 'low'; 5 of the 29 housekeeping_likely genes rest on a 'low' KO. Af293's own proteins are eggNOG seeds (median seed identity 1.0), so these figures are a best case for a novel genome.
  Code: src/funsuite_bgc_np/resources/annotation_policies.yaml:93-106; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1661-1678; docs/bgc_annotate.md:530-555; docs/bgc_annotate.md:3018-3025; src/funsuite_bgc_np/resources/primary_metabolism_kos.yaml:1-20
- **A08 · eggNOG KO over-propagation: pathway- or compound-specific KOs.** FunSuite today: Every KEGG_ko value becomes an E3 kegg_ko row (confidence recorded, unread). There is no KofamScan, no specificity flag and no support check. A KO sets no class (the class map has no kegg_ko identifier) and a role only through P4 (A09). It informs the level.
  Measured: R. edulis §13: R1-R4 flagged 251 eggNOG-only pairs (89 proteins, 68 KOs); 234 pairs (73 proteins, 54 KOs) had no support. Examples: four helvolic-acid P450 KOs on each of 20 P450s, and compound-specific PKS KOs on 19 PKS/PKS-NRPS. Cross-check on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix) against the R. edulis flagged-KO union table (Redulis_v6_eggNOG_only_pathway_specific_KOs_UNION.tsv, 66 KOs): 38 Af293 BGC genes carry 31 of these KOs, and 21 of those KOs sit in more than one BGC. K15394 (ACE1) is on 7 genes in 7 BGCs. K21445, K22726, K22727 and K22728 (HelB1-4 P450s) are each on 6 genes in 5 BGCs. K15390 (PsoA) is on 5 genes in 5 BGCs. K20981 (LovB, lovastatin nonaketide synthase) is on 4 HR-PKS in 4 BGCs.
  Code: src/funsuite_bgc_np/bgc_annotate/eggnog.py:240-242; src/funsuite_bgc_np/resources/annotation_class_map.yaml:36-50; src/funsuite_bgc_np/bgc_annotate/reconcile.py:691-698; docs/bgc_annotate.md:2153-2158

## Task

1. **KO specificity table** `resources/kegg/ko_specificity.tsv`, built by a maintainer script `resources/kegg/build_ko_specificity.py` through the KEGG REST API. Use the same route and recording as `primary_metabolism_kos.yaml`: every query and its response sha256 are kept, with the date. Flag the table for decision 13 (KEGG-derived data). Columns: `ko`, `definition`, `R1`, `R2`, `R3`, `R4`. The flags follow *R. edulis* §13:
   - **R1:** every non-overview map of the KO is a secondary-metabolite map;
   - **R2:** member of BRITE ko01008;
   - **R3:** a compound-specific definition (versioned pattern list, PI-reviewed);
   - **R4:** member only of secondary-metabolite modules.
2. **Qualifiers on every `kegg_ko` row** (eggNOG and KofamScan):
   - `ko_specificity` (the R flags it carries);
   - on eggNOG rows, `ko_support`:
     - **S1:** a KofamScan row for the same KO with score ≥ `ko_support_min_score_ratio` × threshold (0.5; below that it is no support, *R. edulis* audit F20);
     - ~~**S2:** a Swiss-Prot Fungi `ref_hit` whose `kegg_ko` contains the same KO.~~ **Dropped by board decision 59 (2026-10-28):** UniProt no longer writes KO cross-references (T490, T496), so S1 (KofamScan) is the only KO support.
3. **An unsupported, specificity-flagged eggNOG-only KO** never informs the level, never feeds the ORTH vote of P17 (T474) and never gives a name (T476). It stays as evidence, with the reason.
4. **P4** gets `require_ko_support: true`. A KO moves an edge gene's role to `housekeeping_likely` only when it is corroborated (KofamScan assigned the same KO, or S2). Otherwise the gene keeps its role and only gets the flag, with reason `uncorroborated eggNOG KO`.
5. **Policy version bump** with unit tests on synthetic evidence. The tests must show:
   - spec §23 item 10's false positives keep their role: K00002 on AFUA_6G00510, K01593 on AFUA_6G09470, K01113 on AFUA_6G09590;
   - the supported glutamine synthetase AFUA_6G03530 stays `housekeeping_likely`.

## Files

`src/funsuite_bgc_np/resources/kegg/build_ko_specificity.py` · `src/funsuite_bgc_np/resources/kegg/ko_specificity.tsv` ·
`src/funsuite_bgc_np/bgc_annotate/eggnog.py` · `src/funsuite_bgc_np/bgc_annotate/kofamscan.py` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` ·
`src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/defaults.py` · `tests/test_annotation_reconcile.py` ·
`docs/bgc_annotate.md` §6.2 P4, §18, §23

## Verify

```bash
python -m pytest tests/test_annotation_reconcile.py -q -k "P4 or ko_support or ko_specificity"
funsuite bgc-annotate <Af293 run dir>   # reconcile only on cached rows
```

## Acceptance

The Outcome reports, on Af293:
- `housekeeping_candidate` and `housekeeping_likely` counts before (95 / 29) and after;
- the flagged KO rows, among them K20981 on the 4 HR-PKS and the HelB1–4 P450 KOs.

Commit: `feat(bgc-annotate): KO specificity and support, P4 needs a corroborated KO (T493)`
