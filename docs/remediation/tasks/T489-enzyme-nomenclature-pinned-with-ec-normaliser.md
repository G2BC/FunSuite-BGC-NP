# T489 · ExPASy ENZYME pinned by `funsuite setup`, with an EC normaliser and the IUBMB accepted names

**Status:** todo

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
