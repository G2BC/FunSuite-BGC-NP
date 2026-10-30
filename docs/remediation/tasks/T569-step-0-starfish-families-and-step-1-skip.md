# T569 · starfish in Step 0 for its six families; Step 1 skips starfish when Step 0 ran it

**Status:** done, except what needs the combined strategy (branch `t569-step0-starfish-families`, this commit; verified: 39 new tests (`tests/test_starfish_step0.py`) plus the changed ones, 23 mutants of the family finder, the link rule, the hand-off, BGC Mining's skip, the consolidation and Step 2 all killed; the chain with the latest MetaEuk 7.bba0d80 / HMMER 3.4 / bedtools 2.31.1 run for real on Af293 (with and without gene models) and on two Starbase Starships; a live Snakemake run Step 0 + FunBGCeX + consolidation; NOT verified: the Linux toolkit's post-deploy script, the Apptainer image (card T583), the web job's runner end to end (T553 owns Step 0's stage), the combined strategy's call (T559) and the family-domain choice (T570))

**Feature:** Step 0 · Gene Prediction · lane Families

Python + Snakemake + web · effort L · depends on: T568 (decided), T546, T551, T559

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that starfish stays in Step 1, also runs in Step 0 when Step 0 is requested, and is skipped
in Step 1 when Step 0 ran it. In Step 0 it finds the family loci (YR captains at 91.8% of the benchmark captain loci; 5
family loci that no predictor modelled) and labels captain families. Its MetaEuk models are never written as genes
(T568).

## Evidence

- **FunSuite's starfish chain** (`src/funsuite_bgc_np/starfish.py`, unchanged from `main` `64d8d4a3` to `1797e4c6`): `annotate -i tyr` with
  `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa` → `consolidate` → `sketch` → family `hmmsearch`.
  - The toolkit is starfish 1.1.0 (MetaEuk 6.a5d39d9, HMMER 3.3.2, bedtools 2.30.0), with a macOS route through osx-64
    builds (Rosetta).
  - Assets come from clone `37a0544`.
  - Only the YR family is run today.
- **starfish's `db/`** also holds `duf3723.hmm`/`duf3723.mycoDB.faa`, `fre.hmm`/`fre.mycoDB.faa`, `myb.hmm`/`myb.SRG.fa`,
  `nlr.hmm`/`nlr.mycoDB.faa` (NACHT, HET) and `plp.hmm`/`plp.mycoDB.faa` (Patatin).
- **`consolidate`** replaces every overlapping existing model with the MetaEuk model, so Step 0 never runs it.
- **Captain families in Step 1:** `hmmsearch --noali --notextw -E 0.001 --max` (`STARFISH_FAMILY_HMMSEARCH_OPTIONS`)
  of the candidate captains against the 14 profiles of `YRsuperfams.p1-512.hmm`. The family is the lowest full-sequence
  E-value per captain, picked by `consolidation/parsers/starfish.py:select_family_hits`; a captain without a hit at
  E ≤ 0.001 keeps `captain_family` null.
- **Measured** (Claude Science, 2026-10-29; MetaEuk 7 + HMMER 3.4 reproduction of `annotate`, 103 benchmark Starships):
  Step 1's search and parser give every starfish YR protein a family (96 of 96). At 66 captain structures, starfish's
  family equals the host captain protein's (66 of 66).
- **Downstream use:** Step 2 reads captains through `bgc_annotate/context_ingest.py` (decision 36). The captain gene is
  the input gene it overlaps.

## Task

0. **Toolkit versions** (T568 S6: "try to use the latest version always, step 0 and 1. if is not possible, use version 6").
   - Check the latest MetaEuk (7-bba0d80 on 2026-10-29), HMMER and bedtools releases at card time.
   - Build the starfish toolkit env with them, for Step 0 and Step 1 alike: `workflow/envs/starfish_toolkit.yaml` and the
     macOS env/post-deploy route.
   - Run the full chain on `tests/fixtures/starfish` (Af293, with and without gene models, as T31) and on T554's fixtures.
     It must give the closing "done" line of every step, the same output files, and a parseable `.filt` set.
   - If any step fails or its output differs in format, both steps fall back to MetaEuk 6.a5d39d9 (the starfish package's
     pin). Record the failure in `starfish.py`'s docstring and the report. Never mix versions between the steps.
1. **Assets:** extend the pinned starfish assets (sha256 at clone `37a0544`) to the family files of T568 S5. Setup copies
   them as it copies the YR files today.
2. **Step 0 runner** (`gene_prediction/starfish_families.py`), reusing `starfish.py`'s toolkit lookup, chain environment
   and failure checks (the closing "done" lines; the no-YR-gene case):
   - one `annotate` per family on the guarded sequence, without `-g` (no input models), with `-i <family tag>`. Write the
     family loci (coordinates, strand, family, profile, coverage) and starfish's proteins as evidence;
   - no `consolidate`.
3. **Captain calls, as Step 1 makes them** (the user, 2026-10-29: "step 1 run starfish for this task and step 0 should
   do the same"):
   - after the final models exist (T559 → T565 → T570), run `sketch` on Step 0's final GFF3, and the family `hmmsearch`
     with Step 1's command (`STARFISH_FAMILY_HMMSEARCH_OPTIONS`, `YRsuperfams.p1-512.hmm`), parsed by Step 1's
     `select_family_hits`. Import both from Step 1's modules; write no second search or selection rule;
   - the candidate captains are the proteins of Step 0's kept models at YR loci, and starfish's own YR protein at each YR
     locus with no kept model (T570 step 4). One search per input, as Step 1 runs one per genome;
   - write `report.starfish_captains` with Step 0 locus tags, `captain_family`, `family_evalue`, `family_bitscore` and
     the neighbourhood, in the shape Step 1 writes today. A captain at an empty locus has `gene_origin: "predicted"` and
     starfish's coordinates, as in Step 1, and links to T570's uncurated feature; it is never written as a gene.
4. **Skip in Step 1:**
   - `mining.py`, the `bgc_mining.smk` starfish rule and `server/pipeline_runner.py` check for a Step 0 report with a
     `starfish` block for the same input sha256;
   - when present, Step 1 records starfish as `skipped (ran in Step 0)` and carries Step 0's captain records into its
     report and the consolidation;
   - otherwise Step 1 runs starfish exactly as today (whole genomes, annotated input).
5. **Step 2:** `context_ingest.py` reads the same captain records. With Step 0 the captain gene is Step 0's own gene
   (`coord_source: "Step 0 gene model"`), so no overlap renaming is needed.
6. **Tests:**
   - Step 1 skips starfish only when a matching Step 0 starfish block exists (sha256 mismatch → it runs);
   - all six families run on a fixture;
   - Step 0 and Step 1 give the same `captain_family` for the same captain protein (one parser);
   - no MetaEuk model appears as a gene;
   - Step 1's existing starfish tests (T31, T79) still pass unchanged.

## Files

`src/funsuite_bgc_np/starfish.py` · `src/funsuite_bgc_np/gene_prediction/starfish_families.py` · `src/funsuite_bgc_np/mining.py` · `workflow/rules/bgc_mining.smk` ·
`workflow/rules/gene_prediction.smk` · `src/funsuite_bgc_np/server/pipeline_runner.py` · `src/funsuite_bgc_np/bgc_annotate/context_ingest.py` ·
`src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/consolidation/parsers/starfish.py` (import only) ·
`tests/test_starfish_step0.py` · `docs/gene_prediction.md`

## Verify

```bash
python -m pytest tests/test_starfish_step0.py tests/test_starfish.py -q
```

## Acceptance

- A Step 0 run writes starfish family loci for all six families and captain records on Step 0 genes.
- The following Step 1 run reports starfish as skipped and carries the same captains.
- A Step 1 run without Step 0 is unchanged.

Commit: `feat(gene-prediction): starfish families in Step 0; Step 1 skips starfish after Step 0 (T569)`

## Outcome

Built on `origin/main` a0717e88 (policy 1.5.0 there); this card takes **policy 1.8.0** (T578 takes 1.6.0, T558 1.7.0: the orchestrator renumbers, and regenerates `web/src/tests/genePrediction.report.json` with
`PYTHONPATH=src:tests python tests/gene_prediction_testkit.py`, which holds the policy version).

**What was built**

- **The toolkit (task 0, U28).** MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1 in `starfish_toolkit.yaml` (Linux) and `starfish_toolkit_macos.yaml`. The `egluckthaler::starfish` 1.1.0 package pins the older three
  *exactly*, so the latest cannot sit beside it: Linux now replays the package recipe as macOS always did (new `starfish_toolkit.post-deploy.sh`, `gxx_linux-64` for CNEFinder). **The chain runs with them** (this Mac,
  osx-64 under Rosetta 2, a scratch env, the user's `funsuite-starfish-toolkit` untouched): Af293 with gene models and from the FASTA alone give the 15 candidate captains of `tests/fixtures/starfish` with the same names,
  coordinates, origins, families and E-values (`.filt_intersect.gff`, `.filt.old2new.ids` and the BED identical; `.ids`, `.new2overlap.ids`, `.fas` identical as sets, Perl's hash order; one bit score 554.1 against 554.2, HMMER 3.4);
  SSB000002.1 gives byte-identical `.filt.fas`, `.filt.gff` and `--tblout` rows with MetaEuk 6 and 7. So **no fallback to MetaEuk 6 was needed**. 71 s and 1.5 GB for Af293 at 4 CPUs. Linux: only the solve
  (`CONDA_SUBDIR=linux-64 mamba create --dry-run`, 233 packages) was checked. A spec fingerprint change makes `funsuite setup` rebuild the named env on every host; `workflow/envs/starfish.yaml` (the rule env) is
  untouched on purpose (a comment-only edit would rename Snakemake's env: T128), so its header still names the old pins (card T583).
- **Assets (task 1).** The ten family files join the two YR files in `STARFISH_ALL_ASSET_SHA256` (sha256 of clone `37a0544`, checked against the clone and the user's `~/.funsuite/starfish/db`); `bootstrap_starfish` pins and checks
  all twelve. Step 1's pre-flight still needs the YR pair only; Step 0's `--starfish` pre-flight needs all twelve (`verify_starfish_dependencies(families=True)`).
- **Phase 1, the family loci (task 2)**: `gene_prediction/starfish_families.py` `run_starfish_families`. **A finding that changed the design:** `starfish annotate` treats `<outdir>/metaeukData/<genome>.fas` as "MetaEuk already ran"
  (`main/annotate:101`), so running two families into one `-o` re-uses the first family's MetaEuk output. Measured on Af293: in a shared directory FRE, MYB, NLR and PLP found 0 genes; in their own, 17, 12, 28 and 6 (DUF3723 8 either
  way). Each family therefore has its own directory (`geneFinder/` for `tyr`, `families/<family>/`). No `-g`, no `consolidate` (a fake that raises if it is run, and a mutant). A family with no gene is a valid answer.
  "Coverage" in the card's list of what a locus carries is not something `annotate`'s files hold (its table is `--tblout`, no domain coordinates): the loci carry MetaEuk's score and the profile's E-value and score; domain coverage is T570's.
- **Phase 2, the captain calls (task 3)**: `call_starfish_captains`, run by `finish_step(starfish=...)` once the genes are final. YR loci are the candidates; a YR locus a kept model overlaps on its strand is that model
  (`link_loci_to_models`, `funsuite-heuristic:starfish-locus-overlap`, the largest overlap, then the lowest start, then the lowest tag; one number, `starfish_captain_link.min_overlap_bp` = 1), else starfish's own protein (`predicted`).
  `starfish sketch` (Step 1's `-m`) runs on a GFF read from Step 0's GenBank by `build_starfish_inputs` (the code that reads Step 1's input) plus the empty loci's starfish YR models verbatim; the family search is
  `hmmsearch` with `STARFISH_FAMILY_HMMSEARCH_OPTIONS` and `select_family_hits`; the captains are read back by `StarfishParser` from a run directory in Step 1's layout. The only files FunSuite writes where starfish would are
  `.filt_intersect.ids` / `.new2overlap.ids` (the manifest says so). `report.starfish` (`StarfishStepRecord`, `StarfishFamilyLocus`) and `report.starfish_captains` (`StarfishCaptain`) are in `models.py`, `bgc.ts`, the dictionary (§14.AA)
  and `dataIngestion.test.mjs`; the `genePrediction.report.json` golden gained a starfish member. A failed phase is a failed `family_finder` run (the step is `degraded`, never `failed`).
- **The skip (task 4).** `resolve_hand_off` gives `HandOff.starfish` when the report's block records the report's own input (file and sequence sha256) and the run manifest still has the block's sha256 (`starfish_hand_off`; a mismatch is
  not an error: starfish runs in BGC Mining as before, said in the log). `discover_bgcs` skips the tool and its pre-flight; `funsuite bgc-mining --from-gene-prediction` and `funsuite consolidate --from-gene-prediction` skip it;
  `consolidate_sample(starfish_dir=...)` reads the captains from Step 0's run with the same parser and records `metadata.starfish_from_step`, `starfish_run_sha256` and `tool_runs.starfish` (`ran_in_step`, `run_dir`, the
  sentence `skipped in BGC Mining: starfish ran in Step 0 ...`); the step status says it; the web job's starfish card is `bypassed` with the same words (`starfish_skipped_words`, unit-tested only: the web job runs no Step 0 until T553
  passes `from_gene_prediction`, and the skip is decided in `discover_bgcs`, which the runner calls). **Snakemake:** `gene_prediction.starfish: true` (needs `enabled: true`, else the parse stops) passes `--starfish`, plans no
  `starfish_mining` job, leaves starfish out of BGC Mining's gate and targets, and the rule script stops the sample if the report holds no starfish record; `bgc_consolidation` needed no change (`--from-gene-prediction` reads the run).
  A `starfish/` directory of an earlier BGC Mining run is not read when Step 0's is. The captains are carried even if `--tools` did not list starfish.
- **Step 2 (task 5).** `context_ingest` already read `starfish_captains` by locus tag; with `starfish_from_step` the `starship_captain` row's `coord_source` is `Step 0 gene model`. A `predicted` captain gives no row (as before).
- **Tests (task 6).** `tests/test_starfish_step0.py` (39; the fake chain is `tests/starfish_step0_testkit.py`, which writes the files in the formats the real run was read from), plus changes in `test_workflow_config.py`,
  `test_config_step_keys.py`, `test_workflow_patterns.py`, `test_setup.py`, `test_starfish.py`, `test_annotation_context.py`, `test_gene_prediction_report.py`. Step 1's starfish tests (T31, T79) pass unchanged but for the toolkit-file
  test and the fake-clone helper (they pin the Linux toolkit spec and the pinned assets). "sha256 mismatch -> Step 1 runs" is tested at the hand-off (`starfish_hand_off`, four spoilings) and through `discover_bgcs`.

**Real runs (2026-10-30, `funsuite gene-prediction --strategy geneml --starfish`, ~40 s each at 4 CPUs).**

| Starship | Family loci | Captain |
| --- | --- | --- |
| SSB000002.1 (Prometheus, *P. flavigenum*, 32,787 bp) | `tyr` 1,532-3,783 (+), `prometheusFam`; `nlr` 18,386-19,180 (-), NACHT, on the kept gene `SSB000002.1_g00050` | `tyr1`, `predicted`, `prometheusFam` (E 1.6e-33, score 102.1), 1,532-3,783 (+). geneML modelled no gene at the YR locus, so it is starfish's own protein |
| SSB000004.1 (Hephaestus, *P. roqueforti*, 19,953 bp) | none of the six families | **none.** starfish 1.1.0 finds no YR gene with MetaEuk 6 or 7 (the Step 1 chain, too); miniprot of the YR references finds a degraded copy at 981-2,352 (+; 5 frameshifts, 2 stops) |

A live Snakemake run (rule `gene_prediction` with `starfish: true`, FunBGCeX, `bgc_consolidation` with `--from-gene-prediction`; no `starfish_mining` job, no `results/<sample>/starfish/`) gave the same captain in the consolidated report.

**For the combined strategy (T559) and T570.** Call `run_starfish_families(guard, output_dir, cpus=, limit=, required=False)` before the combination and pass the result to `finish_step(..., starfish=result)`; phase 2 follows on the genes
it keeps. `StarfishFamiliesResult.loci` and `link_loci_to_models` are what T570 reads for "a locus no kept model overlaps on its strand is empty"; a repair that gives a YR locus a model turns its captain `predicted` into `existing` by itself.
`required_tools_for_step("gene_prediction", ..., starfish=True)` adds the `starfish` tool. Whether `combined` runs it by default is a one-line decision there (the member is opt-in so far, as asked).

**Not done / follow-ups.** T583: the Linux toolkit's post-deploy and `starfish.def` on the latest versions (the image still installs the package, MetaEuk 6; a run that mixes the image and the host toolkit would mix versions). The web launcher's starfish box
and the web job's call of `discover_bgcs(from_gene_prediction=True)` are T553's. The family-domain choice and the uncurated family domains are T570's. `annotate`'s MetaEuk options (`-s 7.5 --max-intron 2000 --metaeuk-tcov 0.25 ...`) are starfish's own defaults and are not set by FunSuite.

**State at hand-over (2026-10-30; branch `t569-step0-starfish-families`, based on `origin/main` a0717e88, commits `e6ae47aa`, `c4a336f8`, `61749b82`, `59cb66a6`, `bb0bfbf1` + this one; `origin/main` has since moved to 41b90378 with T558, so a merge needs the policy version renumbered and the golden regenerated).**

- *Gates, all green on the last commit:* `ruff check src workflow tests` 0; full unit tier `9311 passed, 178 deselected, 785 subtests` (6 min 35 s); `uvx snakefmt==2.0.3 --check workflow Snakefile` clean; `snakemake -n --configfile .tests/integration/config/config.yaml` 14 jobs as before (and, with Step 0 + `starfish: true`, no `starfish_mining`); `npm --prefix web test` 2096 tests, 0 failed; `npm --prefix web run build` ok.
- *Built:* everything of tasks 0-6 above except what needs `combined` (T559) and the family-domain choice (T570).
- *Left:* T583 (Linux toolkit post-deploy run, Apptainer image); T553 passes `from_gene_prediction=True` from the web job; T559 calls the family finder; T570 uses the loci.
- *Hook for T559:* `run_starfish_families(guard, output_dir, *, cpus, limit, required=False)` before the combination, then `finish_step(..., starfish=result)` (it runs phase 2 on the kept genes). T570: `StarfishFamiliesResult.loci`, `link_loci_to_models`.
- *Merge notes:* regenerate `web/src/tests/genePrediction.report.json` (`PYTHONPATH=src:tests python tests/gene_prediction_testkit.py`) after renumbering `defaults.py` `policy_version` (here 1.8.0); `tests/test_gene_prediction_report.py` lists `starfish` last among the complete report's predictors; `defaults.py` comments of T578/T558 touch the same block.
- *Scratch (kept):* worktree `$SCRATCH/wt-t569`; toolkit with the latest versions `$SCRATCH/T569/env-latest` (osx-64; the user's `funsuite-starfish-toolkit` is untouched and still MetaEuk 6); inputs `$SCRATCH/T569/in/SSB00000{2,4}.1/`; real outputs `$SCRATCH/T569/gp-prom/`, `gp-heph/`, `res/`, `smk/` (Snakemake run), `af-v7/`, `af-fa/`, `af-fam/` (Af293 chain and families); scripts `gp.sh` (Step 0 from the worktree), `fs.sh` (Step 1 starfish), `smk-run.sh`, `mutants.py` (23 mutants; copy of the tree in `mut/`); logs `full-unit-2.log`, `web-test2.log`.
- *Next command (the user's):*

```bash
conda activate funsuite-bgc-np
funsuite setup --tools starfish        # rebuilds funsuite-starfish-toolkit with MetaEuk 7.bba0d80 / HMMER 3.4 / bedtools 2.31.1 and the 12 pinned db/ files
funsuite gene-prediction data/genomes/SSB000002.1 --strategy geneml --starfish --output-dir results/SSB000002.1/gene_prediction
funsuite bgc-mining data/genomes/SSB000002.1 --tools antismash,starfish --from-gene-prediction --output-dir results   # starfish skipped: Step 0 ran it
jq '.starfish.families, .starfish_captains' results/SSB000002.1/gene_prediction/gene_prediction.json
```

**Merged with origin/main 2e4cfba8 (T553, T580, T581; 2026-10-30).** Policy 1.11.0 (the miniprot section kept §4.9, this card is §4.10, dictionary §14.AA). The web job's runner already passed `from_gene_prediction=gene_prediction is not None` (T553), so the skip happens by itself when Step 0 ran starfish; no launcher option was added (the card asks for none), so a web job's Step 0 does not run starfish yet. Goldens regenerated (`genePrediction.report.json`, `.summary.json`; the options fixture is untouched). Gates after the merge: ruff 0, unit tier 9538 passed, snakefmt clean, `snakemake -n` 14 jobs without Step 0 and no `starfish_mining` with `starfish: true`, web 2178 tests 0 failed, build ok.
