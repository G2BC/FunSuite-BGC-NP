# T493 · KEGG KO specificity flags (R1–R4), KO support (S1/S2) and a corroborated P4

**Status:** done (t493-ko-specificity-and-corroborated-p4, this commit; the specificity table was built for real against KEGG's REST API (2026-10-28, release 120.0), the unit tier, ruff and the Af293 A/B on T492's cached tree are green; the R3 pattern list and the secondary-metabolite classes are a proposal for the PI's review (decision 13 flag), no web change, `reference_homology` and `merops` were left out of the Af293 runs because their host installs predate their builder versions)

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


## Outcome

### What was built

- **The table** `resources/kegg/ko_specificity.tsv`, by the maintainer script `resources/kegg/build_ko_specificity.py` (the helpers and the
  recording of `build_primary_metabolism_kos.py`: eight queries, each with the sha256 of its answer, the KEGG release and the date in the
  header; nothing queries KEGG at setup or run time; flagged for decision 13 in the header, `NOTICE` and `docs/third_party_licenses.md`). Run for
  real on 2026-10-28 (KEGG Release 120.0): **1,770 of 28,558 KOs flagged** (R1 1,524, R2 541, R3 145, R4 695); only flagged KOs are written. The
  script stops when KEGG places a map, module or category it does not, or no longer gives a fact the card cites (LovB K20981 is R1+R2+R4, ACE1
  K15394, PsoA K15390 and K15391 are R2, the four helvolic-acid P450 KOs are R3, K00002, K01593, K01113 and K01915 carry no flag).
  R3's compound-specific patterns are `ko_specificity_patterns.yaml`, **`curation_status: proposed`**: one template ("`<product> biosynthesis ...`") and
  the products it must not flag (cell walls, O-antigens, flagella, ubiquinone, cofactors, tRNA modifications ...), each with its reason; the table
  records the file's sha256. Two choices for the PI to review: map00900 and the "Terpenoid backbone biosynthesis" modules are **not**
  secondary-metabolite (the mevalonate pathway makes sterols and ubiquinone too), and "Chemical structure transformation maps" count as overview maps.
- **`bgc_annotate/ko_evidence.py`**: the table reader, the policies' `ko_evidence` rule and `assess()`, the one function that decides each `kegg_ko`
  row's flags and support, called by reconciliation and (as `stamp_qualifiers`) by the runner, so the tables and the summaries cannot differ.
- **Qualifiers** on the evidence rows, written by the runner once every annotator is done (a KofamScan row supports an eggNOG row, and eggNOG runs
  first) and never stored in a cache, so a new table or ratio costs no tool run: `ko_specificity` on every `kegg_ko` row of eggNOG-mapper and KofamScan;
  on eggNOG-mapper's rows `ko_support` (`kofamscan_assigned`, `kofamscan_score_ratio`, `none`), `ko_support_reason`, `ko_support_evidence_id` and `ko_withheld`.
- **Reconciliation** (policies **1.12.0**, new `ko_evidence` section, `TOOL_DEFAULTS["bgc_annotate"]["ko_support_min_score_ratio"]` 0.5,
  inclusive; the KofamScan summary's band now reads the same number): (a) an eggNOG KO that carries a flag and has no support is **withheld**: it informs no
  level, is not a support item, stays in `evidence_ids`, and the summary says why; `ProteinCall.ko_assessments` is what T474's orthology vote and T476's
  naming must read to leave it out; (b) **P4 `require_ko_support: true`**: an unsupported KO leaves the gene its role, the flag stays with the reason "uncorroborated
  eggNOG KO: K00002 (KofamScan has no hit for K00002)", P13 still flags an edge gene; (c) the table is the fourth database of the `annotation_reconcile` tool
  run and part of `reconciliation_version`; (d) `metadata.reconciliation.ko_evidence` (spec §27.9, data dictionary §8).
- Docs: spec §6.2 P4, §18, §27.8-9, data dictionary §8, `NOTICE`, `docs/third_party_licenses.md`, `README.md`, `CLAUDE.md`. No web change: the web
  reads none of these fields (the qualifiers show in the evidence rows like any other).

### Decisions taken here

1. **A KO KofamScan cannot judge is unsupported** (T492's open follow-up: KOfam gives 1,866 of its 28,453 KOs no threshold, LovB's K20981 among them; their
   hits have no ratio). The conservative reading; the row's reason says "KofamScan has a hit for K20981, but KOfam gives the KO no threshold, so KofamScan cannot
   judge it". On Af293 it makes LovB (4 HR-PKS), PsoA (5) and K15391 (4) withheld. Nothing else changes for those genes (see below). It is data (`ko_evidence`), not a
   hard-coded list: a KO list of "judge by another source" would be a later card.
2. **When KofamScan did not run, nothing is supported**: flagged eggNOG KOs are withheld and P4 moves no role (the reason says "kofamscan did not run in this step run").
3. **One notion of support for the level and for P4** (S1: assigned, or a hit at >= 0.5 of the threshold). The card's wording of item 4 ("KofamScan assigned the
   same KO") could be read as assigned-only; it is S1 here because the card's key is `require_ko_support`. The alternative, assigned-only, would also take
   `housekeeping_likely` from five genes whose KO is at 0.64 to 0.99 of its threshold on Af293 (AFUA_2G17460 K23234, AFUA_2G17850 K17741, AFUA_4G00290 K01900,
   AFUA_5G14690 K00988, AFUA_8G02300 K11517), i.e. 24 instead of 29 `housekeeping_likely`; it is one more qualifier test in `ko_evidence.assess` if the PI prefers it.
4. The card's file list names `eggnog.py` and `kofamscan.py` for the qualifiers; they are written by the runner instead (eggNOG-mapper cannot read a row of KofamScan,
   which runs after it, and writing them into the annotators' rows would change their cache). `kofamscan.py` only reads the ratio from `TOOL_DEFAULTS`.

### Verification

- `python -m pytest -m "not integration" -q` on the tree merged with `origin/main` `3ac33b25` (T482), in three processes over disjoint file groups because the host was at a load of 40: 2,550 + 2,286 + 1,975 = **6,811 passed, 0 failed**; `ruff check src workflow tests`: 0 findings; no workflow, web or `models.py` change, so snakefmt, Snakemake's dry run and the web suite were not run. Four tests needed the new threshold: the three that pin the job record's `thresholds` and the dictionary's documentation of each key (`test_pipeline_runner.py`, `test_annotation_tf.py`), and the runner's list of reconciliation databases. New tests: `tests/test_ko_specificity_build.py` (33: the script's functions on KEGG-shaped answers,
  a whole offline build from a cache, `--check`, the stop conditions), `tests/test_annotation_reconcile.py` (`TestKoSpecificityTable`, `TestKoSupport`,
  `TestKoWithheldFromTheLevel`, `TestP4CorroboratedKo` with five mutants of `reconcile.py`; the P4 tests of T346/T392/T395 now give the KO KofamScan's row) and
  `tests/test_annotation_runner.py` (`TestTheKoQualifiers`: tables, cache holds none, rerun identical, no KofamScan, no KO row).
- **Af293** (`GCF_000002655.1`, T492's cached tree cloned with `cp -c -R`, KofamScan install and env of `$SCRATCH/T492`, ENZYME release of `$SCRATCH/T489`; all
  annotators served from their caches, `context_ingest` and `p450` allowed to run (MMseqs2 only), InterProScan forbidden; `reference_homology` and `merops` left
  out of both runs because the host installs predate builder versions 4 and 2; base `origin/main` `6480a2f8` against this branch, 41 s and 1.8 GB a side):

  | | `housekeeping_candidate` | `housekeeping_likely` | levels | classes |
  |---|---|---|---|---|
  | card (23 Oct tree, policies 1.5.1) | 95 | 29 | | |
  | base (this tree, policies 1.11.0) | 101 | 31 | E2 27, E3 1001, E5 38 | |
  | branch (policies 1.12.0) | 101 | **29** | E2 27, E3 1001, E5 38 | unchanged |

  Two genes change: AFUA_5G02580 (K02147, map00190; no KofamScan hit) and AFUA_7G01240 (K03103, map00010; a hit at 0.49 of its threshold) keep `unknown_conserved`.
  27 genes carry "uncorroborated eggNOG KO" in the flag's reason. The false positives of spec §23 item 10 (K00002 on AFUA_6G00510, K01593 on AFUA_6G09470, K01113 on
  AFUA_6G09590) keep their role (as under T392) and say why; the glutamine synthetase AFUA_6G03530 (K01915, KofamScan assigns it: score 300.8, threshold 32.6) stays
  `housekeeping_likely`.
- **The flagged KO rows** (eggNOG-mapper's 801 (gene, KO) rows: 321 assigned, 102 at >= 0.5, 378 unsupported = 228 under half + 50 with no threshold + 100 no hit):
  243 `kegg_ko` rows sit on a flagged KO, 168 of them eggNOG's on 114 genes (60 assigned, 17 at >= 0.5, **91 withheld on 38 genes, 41 KOs**; no level changes: every one of the 38
  has other informative rows). LovB K20981 on its 4 HR-PKS (AFUA_1G01010, AFUA_2G01290, AFUA_3G01410, AFUA_3G02530): withheld, no threshold. PsoA K15390 (5 genes) and
  K15391 (4): withheld, no threshold. ACE1 K15394 (7 genes): withheld on 6 (hits at 0.11 to 0.42), supported on AFUA_6G13930 (0.58). K21445, K22726, K22727 and K22728 (HelB1-4,
  6 genes each): withheld on 5 (hits at 0.03 to 0.12 of the threshold), assigned on AFUA_4G14780, 14790, 14810 and 14830 (BGC_027). The table to reproduce these lists is in
  `evidence/eggnog_mapper.tsv` (`ko_specificity`, `ko_support`, `ko_support_reason`, `ko_withheld`).

### Not verified / left

- The R3 pattern list and the secondary-metabolite classes are *proposed*; the PI should read `ko_specificity_patterns.yaml` and the table's header.
- `ko_support` is not shown specially in the web (the qualifiers appear in the evidence rows as any other); T474 and T476 must read `ProteinCall.ko_assessments`.
- The table is a KEGG snapshot of 2026-10-28; `build_ko_specificity.py --check` compares with today's answers.
- A reference-based support (S2) does not exist (decision 59); an eggNOG KO on a protein KofamScan cannot judge (no threshold) can only be supported by a later source.
