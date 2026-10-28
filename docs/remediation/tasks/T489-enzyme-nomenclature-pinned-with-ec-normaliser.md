# T489 · ExPASy ENZYME pinned by `funsuite setup`, with an EC normaliser and the IUBMB accepted names

**Status:** done (branch t489-enzyme-nomenclature, this commit, off origin/docs-board-annotation-pack-2026-10-28; verified: the unit suite, ruff, the installed release in a scratch directory, and an Af293 re-run from the cache with no tool searching and InterProScan not run; unverified: `reference_homology` live on Af293 (the host's refhits install is the earlier builder's), the web (no web change), the Snakemake dry run (no workflow change); one decision card split off: T495, the pin that ExPASy's next release breaks)

**Feature:** BGC Annotate (shared data asset) · annotation pack 2026-10-28, lane EC, position 1

Python · effort S–M · depends on: none · prerequisite of T474 (EC consensus) and T476 (product names) · spec `docs/bgc_annotate.md`
§18, §23 · comparison rows A18, A10

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.
- **U3** Product naming is a high-priority feature, after EC. Enzyme names come from a specialised enzyme database; the other products are named by a ranked scientific method. **A product already annotated in the input (anything other than 'hypothetical protein' / 'uncharacterized protein') keeps its original product and gene name.**
- ENZYME licence: CC BY 4.0 (verified 2026-10-28: `ftp.expasy.org/databases/enzyme/enzyme.get` states the data are "distributed under the Creative Commons Attribution (CC BY 4.0) License"; the Expasy resource page says the same). Downloaded at setup, never vendored; attribution in `NOTICE`.

## Why this card exists

- eggNOG-mapper's ECs reach `GeneAnnotation.ec` as written. Nothing checks whether an EC is active, transferred, deleted or preliminary.
- The *R. edulis* annotation (Methods Report v2 §12) normalised every EC against the ENZYME release of 2 September 2026:
  - a transferred EC was followed to a single active target;
  - an ambiguous (several targets) or deleted EC was dropped;
  - a partial EC was kept when its sub-subclass exists.
- The consensus (T474) needs the EC hierarchy: parent, descendant, depth.
- The product names (T476) need the IUBMB accepted name of an EC. That is ENZYME's `DE` line, a specialised enzyme-nomenclature database (U3).

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A18 · EC normalisation to ENZYME (transferred/deleted).** FunSuite today: No ENZYME table is used. eggNOG ECs are written as given. Swiss-Prot ECs come from the pinned release, which UniProt keeps in step with ENZYME.
  Measured: Measured on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix) against R. edulis's enzyme.dat (2 Sep 2026): all 445 eggNOG EC tokens are active (0 transferred, 0 deleted). eggNOG 7 integrates KEGG of July 2024 (spec §18 item 8), so stale ECs can appear for other genomes or later releases.
  Code: src/funsuite_bgc_np/bgc_annotate/eggnog.py:260-269; src/funsuite_bgc_np/refhits_db.py:631-643

## Task

1. **Setup tool `enzyme`.** A `SetupStep` with bootstrap and health check, asset root `FUNSUITE_ENZYME_DIR` (default `third_party/enzyme`, strict when set, like every asset root). It downloads `enzyme.dat` and `enzclass.txt` from `https://ftp.expasy.org/databases/enzyme/`, pinned by size and sha256 of the release current at implementation, with the release date read from `enzyme.dat`'s header into the manifest (written last). Document the refresh procedure as T458 did.
2. **A pure reader `src/funsuite_bgc_np/ec_nomenclature.py`** (standard library only):
   - `status(ec)` → `active | transferred:[targets] | deleted | preliminary | unknown` (preliminary = an `n` serial, e.g. EC 3.5.1.n3);
   - `normalise(ec)` → `(active_ec | None, reason)`: follow a single transfer target, chains included; several targets → `None, "ambiguous_transfer"`;
   - `accepted_name(ec)` (the `DE` line) and `class_name(partial_ec)` from `enzclass.txt`;
   - `depth(ec)`, `parent(ec, depth)`, `is_ancestor(a, b)`.
3. **Normalise at ingestion, without deleting rows.** Every EC FunSuite reads gets qualifiers `ec_status`, `ec_normalised` and `enzyme_release`. The EC sources are:
   - eggNOG `ec_number` rows (`bgc_annotate/eggnog.py`);
   - the EC qualifiers of CUPP and dbCAN-sub rows (`bgc_annotate/cazy.py:280`, `:651`);
   - Swiss-Prot reference ECs (`refhits`).
4. **Interim reconcile change.** Until T474 lands, `reconcile.py` (about lines 1358–1382) already keeps deleted, ambiguous and unknown ECs out of `GeneAnnotation.ec`, and writes the normalised form. Bump the policy version.
5. **Tests.**
   - A synthetic `enzyme.dat` fixture covering active, single-target transfer, multi-target transfer, chained transfer, deleted, `n` serial and partial ECs.
   - One integration test on the installed file.

## Files

`src/funsuite_bgc_np/enzyme_db.py` (setup) · `src/funsuite_bgc_np/ec_nomenclature.py` · `src/funsuite_bgc_np/setup_tools.py` ·
`src/funsuite_bgc_np/tool_assets.py` · `src/funsuite_bgc_np/bgc_annotate/eggnog.py` · `src/funsuite_bgc_np/bgc_annotate/cazy.py` ·
`src/funsuite_bgc_np/bgc_annotate/reconcile.py` · `src/funsuite_bgc_np/annotation_vocab.yaml` · `tests/test_ec_nomenclature.py` ·
`docs/third_party_licenses.md`, `NOTICE`, `README.md` (asset row), `CLAUDE.md` (asset-root row)

## Verify

```bash
funsuite setup --tools enzyme && funsuite setup --check-only --tools enzyme
python -m pytest tests/test_ec_nomenclature.py tests/test_annotation_reconcile.py -q
ruff check src workflow tests
```

## Acceptance

- Every EC of a Step 2 run on Af293 carries `ec_status`. The Outcome tabulates the eggNOG ECs by status. *R. edulis* found all 1,277 distinct eggNOG EC tokens active in ENZYME 2 Sep 2026, so few changes are expected; report the actual count.
- `accepted_name("2.3.1.161")` returns ENZYME's accepted name for that EC (lovastatin nonaketide synthase).

Commit: `feat(enzyme): pinned ExPASy ENZYME, EC normaliser and accepted names (T489)`


## Outcome

**What was built.**

- `src/funsuite_bgc_np/enzyme_db.py`: the setup tool `enzyme` (`SetupStep`, `KNOWN_TOOLS`, `check_tool_health`, `bootstrap_tool`, asset root `FUNSUITE_ENZYME_DIR`, default `third_party/enzyme`).
  - It installs `enzyme.dat` (9,595,340 bytes, sha256 `6e1f553f...`) and `enzclass.txt` (20,806 bytes, sha256 `a7e77777...`) of the release of **02-Sep-2026** byte for byte, with `manifest.json` last.
  - The pre-flight checks both files by size and sha256 (25 ms).
  - The licence statement is CC BY 4.0. It was read in `enzyme.get`, in the `README` and in the header of `enzyme.dat`; the Expasy resource page agrees. The setup refuses a download whose header stops saying so.
  - ExPASy keeps no archive, so the pin dies at the next release. The failure message names the release now served, and the refresh procedure is in the module. The decision it needs is **T495**.
- `src/funsuite_bgc_np/ec_nomenclature.py` (standard library only):
  - `Nomenclature.status`, `normalise`, `check`, `accepted_name` and `class_name`;
  - `depth`, `parent`, `is_ancestor`, `parse_ec`, `canonical` and `find_ecs`;
  - `stamp_row`.
  - Statuses are `active`, `preliminary`, `partial`, `transferred`, `deleted` and `unknown`. A partial EC is kept when its class exists in `enzclass.txt`.
  - A transfer is followed only through single targets.
  - Reasons for a dropped EC: `ambiguous_transfer`, `transfer_target_deleted`, `transfer_target_unknown`, `transfer_cycle`, `deleted`, `unknown`.
- Where an EC is checked is **the runner, not each annotator**, which differs from the card's file list (`eggnog.py`, `cazy.py`).
  - `Annotator.ec_fields` declares where the rows carry ECs: `eggnog_mapper` `ec_number`, `dbcan` `cazy_subfamily`, `cupp` `cupp_group`, `reference_homology` `ref_hit`. Each of the four requires `enzyme`.
  - `_AnnotatorRun._ec_checked` stamps `ec_status`, `ec_normalised`, `ec_reason`, `enzyme_release` and `ec_check_method` (`funsuite-heuristic:enzyme-ec-normalise`) each time it assembles the rows, cached chunks included.
  - Reason: the cache holds what the tool said and is never rewritten, so no cache key changes. A new ENZYME release re-checks a finished run with no tool (eggNOG-mapper is 37 minutes, InterProScan 82). Later EC sources (T474) get the check by declaring a place.
  - The EC as written is untouched and no row is removed.
- `reconcile._gene_ecs`: `GeneAnnotation.ec` is the normalised form. An EC that is deleted, ambiguous, unknown or transferred to a deleted or unknown EC is left out, with a note in the gene's summary. Policies 1.6.0 -> **1.6.1**; the orchestrator resolves the version string against T477.
- Docs and licences: README (setup bullet, asset table, pre-flight table, tools table), `CLAUDE.md`, `docs/bgc_annotate.md` (new §25, §9 row, two pointers), `docs/data_dictionary.md` (§8.A, §8.B `ec`, §8.I summary), `docs/third_party_licenses.md`, `NOTICE`.
- Tests: `tests/test_ec_nomenclature.py` and `tests/enzyme_testkit.py` (a synthetic release; the unit tier reads it through an autouse fixture, as it does for the Stachelhaus table); `TestTheEcChecks` in `tests/test_annotation_runner.py`; the `ASSET_ROOTS` row; the four expected tool lists that now name `enzyme`.

**Acceptance.**

- `accepted_name("2.3.1.161")` is `lovastatin nonaketide synthase`. The integration test reads the installed file and passes.
- All 6,980 accepted names of the release equal the `prefLabel` of ENZYME's own `enzyme.rdf`, and the 410 class names equal too (checked once, not committed).
- The transfers of the release: 1,206 end at one active or preliminary EC, 102 are `ambiguous_transfer`, 6 `transfer_target_deleted`, none loops, none has a target the release lacks.
- **Every EC of the Af293 run carries `ec_status`** (`GCF_000002655.1`, 1,065 proteins, the tree of 23 October cloned and re-run with `funsuite bgc-annotate`, tools disabled by a guard that raises if an annotator would search):
  - 0 proteins searched by the 10 annotators that were re-assembled (`antismash_harvest`, `interproscan_ingest` ("0 chunk(s) run now"), `eggnog_mapper`, `dbcan`, `cupp`, `merops`, `tcdb`, `localization`, `transcription_factors`, `catalytic_integrity`);
  - a second run wrote byte-identical evidence tables (md5 of the five EC-bearing tables).

| EC source | rows with an EC | distinct ECs | active | preliminary | partial | transferred | deleted | unknown |
|---|---|---|---|---|---|---|---|---|
| eggNOG-mapper `ec_number` | 445 | 274 | 274 | 0 | 0 | 0 | 0 | 0 |
| dbCAN-sub `cazy_subfamily` | 7 | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| CUPP `cupp_group` (`ec_best`, `ec_full`) | 18 | 15 | 13 | 0 | 0 | 0 | 0 | 2 (`1.10.3.0`, `2.4.1.0`: a `0` serial) |
| reference hits (the old tree's table stamped offline) | 6,816 | 436 | 352 | 1 (`1.14.19.n5`) | 83 | 0 | 0 | 0 |

- `GeneAnnotation.ec` is unchanged on all 1,066 genes (332 have an EC). The card expected few changes, and there are none.

**Not changed, on purpose.** `annotation_vocab.yaml` (the card lists it): no feature type, evidence class, role or flag is added, the new keys are free-form qualifiers (data dictionary §8.A), so its version stays 1.6.0. `consolidation/models.py` and `web/src/types/bgc.ts` are untouched for the same reason.

**What did not run.**

- `reference_homology` could not be re-read: the host's `third_party/refhits` is the earlier builder's (T445 made it builder 2), so its pre-flight refuses it and its cache key has changed. The same holds for `context_ingest` and `p450` in the clone: their cache keys changed since 23 October, and `p450` also reads the rows of the annotator left out of the run. The guard stopped them ("WOULD SEARCH"), so nothing searched. The reference hits were stamped offline from the old tree's table instead (last table row).
- No web view reads the new qualifiers (they show in the evidence rows' qualifiers behind their button, unchanged code), so the web gates were not run.

**Decisions and follow-ups.** T495: the pin that ExPASy's next release breaks (decision), P1's class-consistency check still reads a reference's ECs as written, CUPP's `0` serials, preliminary names for T476.
