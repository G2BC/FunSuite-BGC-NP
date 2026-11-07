# T487 · Provenance: an exact DIAMOND pin for reference homology, eggNOG seed identity beside every KO statistic, the DIAMOND 2.1.24 exception

**Status:** done (the env-file pin, `diamond==2.2.8`, was made by T450 on 2026-11-07); the original status follows: done except the env-file pin (t487-diamond-pin-and-eggnog-seed-identity, this commit; the pre-flight of the four DIAMOND databases, the eggNOG seed-identity distributions and the DIAMOND 2.1.24 exception are done and tested; `workflow/envs/mibig_blast.yaml` `diamond>=2.1.21` -> `diamond==2.2.8` is **owed to T450** on the orchestrator's instruction, because any edit of that file renames Snakemake's env on every host, and is written out exactly in the plan's T450 row; ruff 0, pytest -m "not integration" 7,571 passed (127 integration tests deselected); live: `funsuite setup --check-only` passes here and fails on a scratch manifest of another version, Af293 A/B from caches changes only the eggNOG summary; not run: snakefmt/snakemake -n (no workflow file changed), the web (no web file changed), an integration test)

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

## Outcome

Branch `t487-diamond-pin-and-eggnog-seed-identity`, based on `origin/main` `12812f3c` (main 1.20.0). **No policy or vocabulary version moves**
(`annotation_policies.yaml` and `annotation_vocab.yaml` are untouched: 1.20.0 and 1.12.0 stay; the reconciliation section of the Af293 report is identical
to the base's). The card is S and touches the files below plus the tests of the four databases; it was not split. T520 (reserved) holds the one follow-up.

| Task | What was done |
|---|---|
| 1. DIAMOND pin | **Pre-flight, done.** `mibig_blast.diamond_build_problem(tool, root, recorded, runtime, setup_hint)` (pure) is called by `check_refhits_health`, and by the same checks of `merops`, `tcdb` and `tf_known_regulators` (below): they run `diamond version` of `funsuite-mibig-blast` and fail, naming both versions, `funsuite setup --tools <tool>` and `FUNSUITE_MIBIG_BLAST_ENV`, when it differs from the manifest's `diamond_version` or the manifest records none (or the version cannot be read). `bootstrap_<tool>` keeps an installation only when its health check is ready, so setup builds the databases again with the DIAMOND now installed (a test shows it). The checks report `diamond_version` (runtime) beside `diamond_version_at_build`. **Env file, owed to T450** (below). |
| 2. Seed identity | `eggnog_mapper` summary `seed_identity` (`bgc_annotate/eggnog.py` `seed_identity_summary`, `identity_distribution`): five distributions (`genes_with_row`, `genes_with_kegg_ko`, `kegg_ko_rows`, `genes_with_p4_kegg_ko`, `p4_kegg_ko_rows`) of the seed ortholog's DIAMOND identity, each with `n`, `no_identity`, `min`, `q1`, `median`, `q3`, `max`, `mean`, `bands` (edges `TOOL_DEFAULTS["bgc_annotate"]["eggnog_seed_identity_edges"]` 0.30 0.50 0.70 0.90 0.99, the last A21's self-hit identity) and the share at or above it, `method` `funsuite-heuristic:seed-identity-distribution`; also one run-log line. P4's list is read by `ko_evidence.primary_metabolism_kos()`. The edges are a report-only entry of `TOOL_DEFAULTS["bgc_annotate"]`, so a web job's `metadata.parameters.bgc_annotate.thresholds` lists them too (documented in `docs/data_dictionary.md` §1.C; the three tests of `test_pipeline_runner.py` that pin that record, and the thresholds test of `test_annotation_tf.py`, name the new key). The identity is read from the rows, so it needs no raw file and is made on every run, cache included: **a summary-only change** (cache key and reading key unchanged: a cached tree runs and re-reads nothing because of it; the Af293 re-run below read the chunk from its kept files only because the tree predates an earlier reading change, in the base too). |
| 3. DIAMOND 2.1.24 exception | `eggnog.DIAMOND_PIN_EXCEPTION`, written into every summary as `eggnog_mapper.diamond_pin` (not into `parameters`: that is the cache key) and in `docs/bgc_annotate.md` §18 item 2. Source fetched and cited, not guessed: `https://github.com/eggnogdb/eggnog-mapper/blob/v3.0.0-beta6/apptainer/eggnog-mapper.def`, `%arguments` line 8 `DIAMOND_VERSION=2.1.24`, git blob `9181ad0`, raw file sha256 `dc8da6e8d559...` (the tag's commit is the pinned `b3757a6`); the tag's README and `setup.cfg` state no DIAMOND version and `common.py` only prints the one it finds. DIAMOND's newest release was 2.2.8 (2026-09-20) when read. The record also says what is **not** known: whether a later DIAMOND changes eggNOG-mapper's output was not measured. |

### What T450 must change (batched with T488's deferred C11; also written in the plan's T450 row)

1. `workflow/envs/mibig_blast.yaml`: `diamond>=2.1.21` -> `diamond==2.2.8`, and the header comment (lines 4-9, "diamond >= 2.1.21 is the bound the root environment…") rewritten to say the exact pin and why (four DIAMOND databases are searched only by the DIAMOND that built them). `README.md` and `docs/third_party_licenses.md` already say "owed to T450": change them to the exact pin then.
2. T488's C11 in the same commit: the comment of `workflow/envs/deeploc2.yaml` on the `setuptools` / `pkg_resources` boundary (>= 82, not >= 81).
3. Not an env change but a consequence: a host whose env is rebuilt with 2.2.8 while its databases were built with another DIAMOND fails the new pre-flight until `funsuite setup` rebuilds `refhits` (about 112 MB downloaded), `merops`, `tcdb` and `tf_known_regulators`. This host's four manifests already record 2.2.8, the runtime of its `funsuite-mibig-blast`: nothing rebuilds here. The eggNOG env keeps 2.1.24.

### The other DIAMOND databases (card text: "check whether merops, tcdb and tf_known_regulators record and need the same check")

All three record `diamond_version` in their `manifest.json` (merops builder 2, tcdb 1, tf_known_regulators none) and all three are searched by the same `funsuite-mibig-blast` DIAMOND, so the check was applied the same way, in each module's own health check (each has its own `diamond_version` function, which the tests patch). `dbcan` and `eggnog` already require their pinned DIAMOND exactly (`DIAMOND_VERSION`, 2.2.6 and 2.1.24) and were left alone; KnownClusterBlast (`mibig_blast`) records no DIAMOND version of a build and was left alone.

### Verified

- `ruff check src workflow tests`: 0 findings. `pytest -m "not integration"`: 7,571 passed, 127 deselected, no failure. New tests: the pre-flight of each of the four databases (the build's version passes; another runtime version, another or no recorded version, an unreadable version fail; no DIAMOND is reported once and no version is probed), setup rebuilding when only the DIAMOND differs (`test_annotation_refhits.py`), `diamond_build_problem`, the exception's record against the env file and the spec, the five distributions on hand-worked lists (bands, quartiles, empty, no identity, one protein at two loci, P4's pool), the summary on the real eggNOG fixture (every one of its twelve proteins is an eggNOG seed: identity 1.0, the best case), and that the cache and the evidence table do not change. A mutant that makes `diamond_build_problem` always pass fails 6 of them.
- Live, `funsuite setup --check-only --tools refhits` (read only, scratch cwd, `PYTHONPATH` the worktree): ready on this host (`manifest.json` records 2.2.8, `funsuite-mibig-blast` prints 2.2.8); on a scratch directory of links with a manifest copy that says 2.1.24 it prints `NOT ready` with "built with DIAMOND 2.1.24, but the DIAMOND of the env 'funsuite-mibig-blast' is 2.2.8 ... Run 'funsuite setup --tools refhits' ...". `merops`, `tcdb` and `tf_known_regulators` are ready.
- Af293 (`GCF_000002655.1`, T484's tree cloned with `cp -c -R`, `funsuite bgc-annotate` with every annotator's tool forbidden but `context_ingest,p450,catalytic_integrity,antismash_harvest,merops,tcdb,transcription_factors`, 4 CPUs, a 6 GB watchdog; main's code from `git archive 12812f3c src` against the worktree's; the eggNOG search and InterProScan never ran): 44.5 s and 42.4 s, 1.9 GB at most. Genes, BGC summaries, every evidence table, export and table, the flags, conflicts and the reconciliation section are identical; the reports differ in `annotator_summaries.eggnog_mapper` (`seed_identity`, `diamond_pin`) and in wall times only. **The seed identity of Af293's statistics**: 1,026 genes with an eggNOG row, median 1.0, 886 (86.4 %) at 0.99 or above; 535 genes with a KEGG ortholog, median 1.0, 459 (85.8 %) at 0.99 or above, minimum 0.476; 801 KO rows, 678 (84.6 %); P4's pool, 105 genes, median 1.0, 91 (86.7 %), 111 rows, 97 (87.4 %), minimum 0.659. The comparison's "median seed identity of P4 KO rows is 1.0" is reproduced. Numbers are in `docs/bgc_annotate.md` §18 item 9 and beside the Af293 count of §6.2 P4.

### Not done, and noticed

- **The env-file pin** (above): not done on instruction.
- **P4 is the candidate pool in the eggNOG summary, not the genes P4 flagged.** The eggNOG annotator finishes before reconciliation, which alone knows a gene's core calls, BGC edge and KofamScan support; A21 quotes "P4 KO rows on flagged genes". The distribution of those genes belongs in `metadata.reconciliation.ko_evidence`: **T520** (todo, XS), kept apart because `reconcile.py` is a hot spot of the parallel cards.
- **No view shows the eggNOG summary** (the web reads no `annotator_summaries` field), so nothing in the web changed; the numbers are in the report, the run log and the docs.
- **The exception rests on upstream's pin alone.** A search of the 23 GB eggNOG database with DIAMOND 2.2.8 (about 40 minutes for Af293's 1,065 proteins) would say whether the output differs; the spec names it as the way to revisit the exception.
- Not run: `snakefmt` and `snakemake -n` (no workflow file changed), `npm test` (no web or contract file changed: `annotator_summaries` is a free-form dictionary), the integration tests.

Exact commands to run and test (from a scratch directory, not the checkout):

```bash
conda activate funsuite-bgc-np
funsuite setup --check-only --tools refhits,merops,tcdb,tf_known_regulators      # each prints "ready" when its manifest's DIAMOND is the runtime's
funsuite bgc-annotate results/GCF_000002655.1 --annotators eggnog_mapper --cpus 4 --log-dir logs/t487   # on a tree whose eggNOG chunk is cached
python -c "import json; s=json.load(open('results/GCF_000002655.1/bgc_annotate/bgc_annotate.json'))['metadata']['annotator_summaries']['eggnog_mapper']; print(s['seed_identity']['genes_with_kegg_ko']); print(s['eggnog_mapper']['diamond_pin'])"
python -m pytest tests/test_refhits_db.py tests/test_annotation_refhits.py tests/test_annotation_merops.py tests/test_annotation_tcdb.py tests/test_annotation_tf.py tests/test_annotation_eggnog.py -q -m "not integration"
```
