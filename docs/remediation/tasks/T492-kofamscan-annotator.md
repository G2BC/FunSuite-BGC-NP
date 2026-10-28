# T492 · KofamScan annotator: KEGG orthologs under KO-specific adaptive thresholds

**Status:** done (t492-kofamscan-annotator, merged with main of round 13 (vocabulary 1.8.0, policies 1.11.0, spec §27); the setup bootstrap, the pre-flight and the annotator ran for real on a scratch install of the KOfam release 2026-09-01 and on the 1,065 BGC proteins of Af293, the unit tier (6,715 passed on the tree merged with main of round 13), ruff, snakefmt, Snakemake's dry run, the web tests and build are green; `funsuite setup --tools kofamscan` as a whole, a Linux build of the env and a web job were not run; the licence reading is flagged for the user's decision, card T500)

**Feature:** BGC Annotate · new annotator `kofamscan` · annotation pack 2026-10-28, lane EC, position 4

Python · effort M · depends on: T265 · prerequisite of T493 (S1 support, specificity), T474 (ORTH vote) · spec §18, §6.2 P4 ·
comparison rows A08, A09

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.
- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- KofamScan and eggNOG-mapper are both KEGG/eggNOG orthology, and they agreed on 98.3% of proteins with a complete EC in *R. edulis* (Methods Report v2 §12). They therefore form **one** orthology vote in P17, not two. KofamScan's value is the KO-specific adaptive threshold: it corroborates or contradicts an eggNOG KO (T493) and sharpens the ORTH vote.

## Why this card exists

- *R. edulis* §13: of 1,848 proteins whose KOs came from eggNOG only, 684 had independent support.
  - 251 eggNOG-only pathway-specific protein × KO pairs were flagged; 234 of them had no support.
  - Examples: four helvolic-acid P450 KOs on each of 20 P450s, and compound-specific PKS KOs on 19 PKS.
- On Af293 BGC genes, 38 genes carry 31 KOs of the *R. edulis* flagged list. K20981 (LovB) sits on 4 HR-PKS in 4 BGCs.
- FunSuite has no second KO source to corroborate any of them.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A08 · eggNOG KO over-propagation: pathway- or compound-specific KOs.** FunSuite today: Every KEGG_ko value becomes an E3 kegg_ko row (confidence recorded, unread). There is no KofamScan, no specificity flag and no support check. A KO sets no class (the class map has no kegg_ko identifier) and a role only through P4 (A09). It informs the level.
  Measured: R. edulis §13: R1-R4 flagged 251 eggNOG-only pairs (89 proteins, 68 KOs); 234 pairs (73 proteins, 54 KOs) had no support. Examples: four helvolic-acid P450 KOs on each of 20 P450s, and compound-specific PKS KOs on 19 PKS/PKS-NRPS. Cross-check on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix) against the R. edulis flagged-KO union table (Redulis_v6_eggNOG_only_pathway_specific_KOs_UNION.tsv, 66 KOs): 38 Af293 BGC genes carry 31 of these KOs, and 21 of those KOs sit in more than one BGC. K15394 (ACE1) is on 7 genes in 7 BGCs. K21445, K22726, K22727 and K22728 (HelB1-4 P450s) are each on 6 genes in 5 BGCs. K15390 (PsoA) is on 5 genes in 5 BGCs. K20981 (LovB, lovastatin nonaketide synthase) is on 4 HR-PKS in 4 BGCs.
  Code: src/funsuite_bgc_np/bgc_annotate/eggnog.py:240-242; src/funsuite_bgc_np/resources/annotation_class_map.yaml:36-50; src/funsuite_bgc_np/bgc_annotate/reconcile.py:691-698; docs/bgc_annotate.md:2153-2158

## Task

1. **Environment `funsuite-kofamscan`:** KofamScan 1.3.0 (latest tag, 2020-05-17; on 2026-10-27 GitHub `master` was ahead by a README-only commit), HMMER 3.4, ruby and GNU parallel, from bioconda/conda-forge.
2. **Setup tool `kofamscan`.**
   - `profiles.tar.gz` and `ko_list.gz` from `https://www.genome.jp/ftp/db/kofam/`, pinned by size and sha256 of the release current at implementation, extracted at setup.
   - For reference, the *R. edulis* download of 27 Oct 2026 had 27,981 HMMs, profiles md5 `bc68ad2a52ed48812b5496d15c215a7d`.
   - **Licences (not verified by Claude Science):** read and record KofamScan's code licence and KEGG's terms for the KOfam files, and flag them for decision 13 (AGPL review). Never redistributed. If KEGG's terms rule out a default download, make the tool opt-in from the user's own download (as for SignalP 6) and say so in the Outcome.
3. **Run.** `exec_annotation -f detail-tsv` on the sequence-key FASTA of the BGC proteins, against all profiles.
   - Keep every row with its score and its KO threshold; rows marked `*` are assigned.
   - *R. edulis* gotcha: `-r` (reannotate) with an emptied `tmp` directory writes an empty mapper. Build the mapper from the detail table.
4. **Rows.** `kegg_ko` rows with `source: kofamscan`.
   - Qualifiers: `score`, `threshold`, `score_ratio`, `assigned`, `ko_definition`, and `ec_from_definition` (the `[EC:...]` of the definition, normalised by T489).
   - `method: upstream:kofamscan@1.3.0`.
   - Assigned rows are hinted E3, like eggNOG's KO rows. Unassigned rows never inform the level; they exist only as T493's S1 support.
5. **Wiring and tests.** Cache, the three paths, setup, the README row and the data dictionary. A fixture of 3 tiny HMMs with a synthetic `ko_list` (unit tier).

## Files

`src/funsuite_bgc_np/kofamscan.py` · `src/funsuite_bgc_np/bgc_annotate/kofamscan.py` · `workflow/envs/kofamscan.yaml` ·
`workflow/scripts/adapters/kofamscan.py` · `src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/annotation_vocab.yaml` ·
`tests/test_kofamscan.py` · `docs/bgc_annotate.md` (new section, §8, §9) · `docs/third_party_licenses.md`, `NOTICE`, `README.md`

## Verify

```bash
funsuite setup --tools kofamscan && funsuite setup --check-only --tools kofamscan
python -m pytest tests/test_kofamscan.py -q
funsuite bgc-annotate --annotators kofamscan <Af293 run dir>   # runtime, peak RSS, assigned KOs, agreement with eggNOG KOs
```

## Acceptance

The Outcome tabulates, for Af293 BGC proteins, the per-protein KO agreement between eggNOG and KofamScan: identical, overlap, conflict, KofamScan-only and eggNOG-only, as in *R. edulis* §13.

Commit: `feat(bgc-annotate): KofamScan annotator with KO-specific thresholds (T492)`

## Outcome

### What was built

- **Environment** `workflow/envs/kofamscan.yaml` (`funsuite-kofamscan`, `FUNSUITE_KOFAMSCAN_ENV`): bioconda's noarch `kofamscan` 1.3.0, HMMER 3.4, Ruby 3.4.8 (conda-forge) and GNU parallel 20260922; no funsuite package, no post-deploy; solved for osx-arm64 (built and run), linux-64 and osx-64.
- **Setup tool** `kofamscan` (`src/funsuite_bgc_np/kofamscan.py`, `FUNSUITE_KOFAMSCAN_DIR`, default `third_party/kofamscan`): downloads `profiles.tar.gz` (1,565,093,840 bytes, sha256 `6f5e69cd...`) and `ko_list.gz` (915,450 bytes, `4131a8ae...`) of the dated release directory `archives/2026-09-01` of GenomeNet's KOfam directory, resumable, size- and sha256-pinned (two independent downloads of the profiles gave the same sha256), unpacked (members read by name; a path outside `profiles/`, a `..` or a link is refused), archives removed, `funsuite_kofamscan_manifest.json` last; the pre-flight checks the manifest, `ko_list`'s sha256, the 27,930 profile names and sizes and the four programs' versions. The licence notice is printed before the download.
- **Annotator** `kofamscan` (`bgc_annotate/kofamscan.py`, default, between `eggnog_mapper` and `dbcan`): `exec_annotation -f detail-tsv` of every profile on chunks of 2,000 proteins, KofamScan's defaults written out (`TOOL_DEFAULTS["kofamscan"]`), only the detail table kept in `raw/` (`Kofamscan.reread` makes the rows again from it), `reads_rows = ("eggnog_mapper",)` for the summary's KO comparison. A hit KofamScan marks `*` is a `kegg_ko` row (E3); every other hit is a `kegg_ko_candidate` row (E4); both carry `score`, `threshold`, `score_ratio`, `assigned`, `score_type`, `rank_by_score`, `ko_definition`, `ec_from_definition`, `upstream:kofamscan@1.3.0`.
- **Contract and policies**: vocabulary 1.8.0 (the annotator, `kegg_ko_candidate`, KofamScan as the second emitter of `kegg_ko`; 1.7.0 is T471's), policies 1.11.0 (`kegg_ko_candidate` in `never_informs_level`; `kegg_ko` in P14's `same_term_feature_types`), spec §4.1, §6.2 P4 and P14, §7, §8, §9 and the new §27 (it was §25 until T489's ENZYME section and T471's HIT-EC section took §25 and §26 on main), data dictionary §1.C and §8, the web's annotator list and the launcher and About texts.
- **Wiring**: `funsuite kofamscan` (CLI, `--cpus`, `--timeout-min`, `--log-dir`), `KofamscanAdapter` in `ToolAdapterFactory`, `timeouts.kofamscan`, the default lists of `common.smk`, both configs, the web job's `metadata.parameters.bgc_annotate.kofamscan`, `setup_envs`, `setup_tools`, README, CLAUDE.md, `config/README.md`, `NOTICE`, `docs/third_party_licenses.md`.
- **Tests**: `tests/test_annotation_kofamscan.py` (named as the other annotator tests are; the card says `tests/test_kofamscan.py`; 52 unit, 2 integration) on real KofamScan output for a tiny synthetic KOfam-format database (`tests/fixtures/annotation/kofamscan/`: four profiles made by the real `hmmbuild`, invented KO names, no KEGG data), 7 tests in `test_annotation_reconcile.py`, and the existing lists of the runner, setup, CPU, log-directory, workflow, config, pipeline-runner and web tests.

### Licences (the card's point 2, for decision 13)

KofamScan is MIT (`LICENSE.txt` of `v1.3.0`). The KOfam profiles and `ko_list` are **KEGG data, copyrighted by Kanehisa Laboratories**: the KOfam `README` says academic and non-academic use is subject to KEGG's licensing terms and "Commercial users are required to obtain appropriate authorization from KEGG"; KEGG's Copyright and Disclaimer page says academic users may freely use KEGG and non-academic use needs a commercial licence. GenomeNet's KOfam directory is public (no registration, no agreement). I read that as **not ruling out** the default download (nothing forbids an academic user's), built it as a default like the other databases with reservations, print the commercial-use sentence before the download and never redistribute, and **wrote the decision card T500** (default download, or an opt-in from the user's own copy as SignalP 6: options A, B, C). If the user chooses B, the annotator and tests stay; the installer changes.

### Deviations from the card

1. **Unassigned hits are `kegg_ko_candidate` rows, not `kegg_ko` rows with `assigned: false`.** The level and P4 are decided by feature type; a `kegg_ko` row with `assigned: false` would have informed the level and P4 until reconciliation learned a qualifier-based exclusion. The separate type needed one line of data (`never_informs_level`) and no reconciliation code; T493's S1 reads both types of the annotator `kofamscan`. The `assigned` qualifier is on both.
2. **The release is the dated archive directory `archives/2026-09-01`**, not "the release current at implementation" (the top-level `profiles.tar.gz` of 2026-10-27 is replaced every month and cannot be pinned). It is the newest archive, published 2026-10-27.
3. **No E-value and no position on the rows**: the detail table has no domain coordinates, and HMMER's E-value is against the number of proteins in the chunk, so it would make a protein's rows depend on its neighbours. It stays in the kept table.
4. **`ec_from_definition`** is a list of the numbers in the definition's `[EC:...]` (incomplete ones kept). T489 was not merged when the card was built; after the merge of round 13 the annotator declares `ec_fields = {"kegg_ko": ("qualifiers.ec_from_definition",)}` and requires `enzyme`, so the runner stamps `ec_status`, `ec_normalised` and `enzyme_release` on a `kegg_ko` row (a candidate is not checked).
5. **P4 reads the KOs KofamScan assigns** (the card says "assigned rows are hinted E3, like eggNOG's KO rows"; P4 reads the feature type). Measured below: 6 genes of 1,066 change.
6. **P14 counts a KO eggNOG and KofamScan both name once** (`same_term_feature_types`), a declared overlap (§7).

### Verification

- `PYTHONPATH=$WT/src python -m pytest -m "not integration" -q`: 6,715 passed, 0 failed on the tree merged with main of round 13 (6,396 before the merge, 6,342 at the card's base); `ruff check src workflow tests`: 0; `uvx snakefmt==2.0.3 --check workflow Snakefile`: unchanged; `snakemake -n --configfile .tests/integration/config/config.yaml`: 14 jobs planned; `npm --prefix web test`: 1,878 tests, 1,860 passed, 0 failed, 18 skipped, and `npm --prefix web run build`: built; `python -m pytest -m integration tests/test_annotation_kofamscan.py` with `FUNSUITE_KOFAMSCAN_ENV` set: 2 passed (the real tool's table equals the fixture's, byte for byte).
- Setup, for real, in a scratch directory (`FUNSUITE_KOFAMSCAN_DIR=$SCRATCH/T492/kofam`, never `funsuite setup`, never `third_party/`): `bootstrap_kofamscan()` downloaded `ko_list.gz` through the real `urllib` path (pin matched), verified the pre-fetched profile archive (the 1.5 GB was fetched in 12 ranged `curl` pieces because the server gives about 0.2 MB/s per connection), unpacked 27,932 files in 19 s and wrote the manifest; `check_tool_health("kofamscan")` was ready with KofamScan 1.3.0, HMMER 3.4, Ruby 3.4.8, GNU parallel 20260922. The env was built with `mamba env create -p <scratch>/env-kofamscan -f workflow/envs/kofamscan.yaml`.
- Live run on Af293 (`GCF_000002655.1`, a `cp -c` clone of the 2026-10-23 tree, read-only original; all other annotators served from their caches under a guard that raises on any other search, so InterProScan did not run; `reference_homology` left out; 4 CPUs, a 6 GB watchdog): see spec §27.7. **465 s, peak 3.3 GB resident** (whole process tree), 59,977 rows on 945 of 1,066 genes; the second run served everything from the cache (byte-identical table), a changed reading re-read it in 10 s (identical).

### Acceptance: KO agreement between eggNOG-mapper and KofamScan on the Af293 BGC proteins (per distinct protein, N = 1,065)

| identical | overlap | conflict | KofamScan only | eggNOG only | neither |
|---|---|---|---|---|---|
| 292 | 29 | 15 | 33 | 199 | 497 |

(535 proteins carry an eggNOG KO, 369 a KofamScan-assigned one; of eggNOG's 801 (protein, KO) pairs KofamScan assigns 321, has a hit at half of the threshold or more for 102, under half for 228, a KO with no threshold for 50, nothing for 100.) The *R. edulis* audit's KOs: the four helvolic-acid P450 KOs are assigned on 1 of 6 genes each, ACE1 on 0 of 7, and LovB, PsoA and K15391 are KOs with no threshold. The false positives of spec §23 item 10: K00002 (AFUA_6G00510) and K01593 (AFUA_6G09470) have no KofamScan hit, K01113 (AFUA_6G09590) a hit at 0.75 of its threshold, and the glutamine synthetase AFUA_6G03530 (K01915) is assigned.

### Reconciliation effect (same cached rows, with and without the annotator)

Levels unchanged; 6 genes change, all through P4: AFUA_1G00890 (carbonic anhydrase, K01673), AFUA_3G02470 (amidase, K01426) and AFUA_8G02270 (4-hydroxy-tetrahydrodipicolinate synthase, K01714) become `housekeeping_likely`, and AFUA_2G17500, AFUA_3G02550 and AFUA_8G01630 gain the `housekeeping_candidate` flag; none had an eggNOG KO in P4's list.

### For card T493 and others

- S1 cannot support a KO that has no threshold (1,866 of KOfam's 28,453 KOs, among them LovB's K20981): T493 should say what it does with an eggNOG-only KO of that kind.
- The unassigned rows are 99 % of the rows (59,588 of 59,977; 86 % of all rows under half of their threshold): 28 MB of evidence table for one genome. Decision 58 keeps them; a floor on `score_ratio` would be one setting in `TOOL_DEFAULTS["kofamscan"]` and a reading-key change, for a later card.
- Not run: `funsuite setup --tools kofamscan` through `setup_all_tools` (the env creation and the bootstrap were run by hand, each for real), a linux-64 build of the env (dry-run solves for linux-64 and osx-64 pass), a web job, and the web pages in a browser (the web change is the annotator list and two texts, covered by the node tests).
