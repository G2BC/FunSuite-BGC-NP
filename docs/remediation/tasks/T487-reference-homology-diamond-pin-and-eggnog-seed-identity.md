# T487 · Provenance: an exact DIAMOND pin for reference homology, eggNOG seed identity beside every KO statistic, the DIAMOND 2.1.24 exception

**Status:** todo

**Feature:** BGC Annotate · reproducibility · annotation pack 2026-10-28, lane Provenance, position 1

Python · effort S · depends on: coordinate with T450 (locked envs: an env-file change renames Snakemake envs) · spec §17, §18 · comparison rows A17, A21, A16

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
- The external validation genome comes from the multi-genome benchmark (T441), not from *R. edulis* (D6 not done).

## Why this card exists

- **DIAMOND is only loosely pinned.** `refhits` searches with whatever DIAMOND the env resolves (`diamond>=2.1.21`).
- **Af293 statistics are best cases.** 25 of 37 E1 references are self-hits, and the median eggNOG seed identity on P4-flagged genes is 1.0, so every Af293 statistic needs its seed identity alongside it.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A17 · Reference-homology DIAMOND version not pinned.** FunSuite today: refhits runs the funsuite-mibig-blast env's diamond, pinned only as 'diamond>=2.1.21'. The pre-flight checks that DIAMOND exists and records diamond_version_at_build, but does not require the runtime version to equal it. The version is in the cache key and in method, so provenance is kept, but two installs may search with different DIAMOND releases.
  Code: workflow/envs/mibig_blast.yaml:19-20; src/funsuite_bgc_np/refhits_db.py:1340-1372; src/funsuite_bgc_np/refhits_db.py:867-875; docs/bgc_annotate.md:1955-1957
- **A21 · Validation genome for orthology and reference rules: self-reference circularity.** FunSuite today: refhits has a leakage-free benchmark mode (95 % neighbours removed). eggNOG-mapper has none. All the spec's measurements are on Af293, whose proteins are Swiss-Prot entries and eggNOG seeds.
  Measured: Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): 25 of 37 Swiss-Prot E1 references behind reaction classes are self-hits (identity ≥0.99). The median eggNOG seed identity of P4 KO rows on flagged genes is 1.0.
  Code: docs/bgc_annotate.md:471-474; docs/bgc_annotate.md:1918-1927; docs/bgc_annotate.md:2142-2148
- **A16 · eggNOG-mapper version, options and DIAMOND.** FunSuite today: Same tag and data, every file pinned by size and sha256 at setup, and the same options written out (also --donor_pool closest, --annot_evalue 0.001, --dmnd_algo auto, --report_dropped). DIAMOND is 2.1.24, upstream's Apptainer image pin. Determinism measured across CPU counts and chunks.
  Code: src/funsuite_bgc_np/defaults.py:122-140; workflow/envs/eggnog.yaml:19-35; src/funsuite_bgc_np/eggnog.py:76; docs/bgc_annotate.md:1994-2004; docs/bgc_annotate.md:2025-2046

## Task

1. **Pin DIAMOND.** `diamond==2.2.8` exactly in the env `refhits` uses. The pre-flight fails when the runtime DIAMOND differs from the manifest's `diamond_version`, so the `.dmnd` files get rebuilt. Batch the env-file change with T450 if T450 is open.
2. **Seed identity.** The eggNOG summary reports the seed-identity distribution beside every P4 and KO statistic.
3. **DIAMOND 2.1.24 exception.** Record eggNOG-mapper's DIAMOND 2.1.24 (upstream's container pin) as a justified exception to the latest-release rule, in the report and the docs.

## Files

`workflow/envs/mibig_blast.yaml` · `src/funsuite_bgc_np/refhits_db.py` (pre-flight) · `src/funsuite_bgc_np/bgc_annotate/eggnog.py` (summary) · `tests/test_refhits_db.py` · `docs/bgc_annotate.md` §17, §18 · `README.md`

## Verify

```bash
python -m pytest tests/test_refhits_db.py -q
```

## Acceptance

A manifest with another `diamond_version` raises the pre-flight error.

Commit: `chore(bgc-annotate): exact DIAMOND pin and eggNOG seed identity in statistics (T487)`
