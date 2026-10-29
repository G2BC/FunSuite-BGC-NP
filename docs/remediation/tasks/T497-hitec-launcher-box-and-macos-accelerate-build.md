# T497 · HIT-EC in the launcher (a box that turns it off, a readiness notice) and a faster macOS build of its environment

**Status:** done (t497-hitec-launcher-box-and-macos-env, wip 86b20da5 and this commit; launcher box with readiness notice rendered in headless Chrome light/dark at 1280 and 390 px; Accelerate measured on 150 windows: osx-arm64 4.7x and osx-64 under Rosetta 1.55x faster, 0 of 690,300 threshold decisions differ; Af293 HIT-EC 3 min 12 s against 14.8 min, identical counts; `hitec_macos.yaml` wired through `CondaEnvSpec.macos_file`, no Snakemake rule names it; `hitec.yaml` untouched, its header line owed to T450; full gates run by the orchestrator at merge; not verified: a native Intel Mac; follow-up card T527)

**Feature:** BGC Annotate (web) and setup · split off from T471 (annotation pack 2026-10-28, lane EC)

Frontend + Python · effort S–M · depends on: T471 · spec `docs/bgc_annotate.md` §26.6 and §26.9

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec section it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; the frontend follows `AGENTS.md`'s
accessibility, dual-theme, typography and testing rules and `web/src/tests/frontendGuidelines.test.mjs` is extended for every new
element; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Why this card exists

T471 built the HIT-EC annotator (`ec_predictor_hitec`, default on) on the three paths. Its backend half of the web path is done: a
web job takes the JSON boolean `hitec` (`true` unless sent as `false`), records `metadata.parameters.bgc_annotate.ec_predictor_hitec`
(`requested`, version, commit, checkpoint sha256, options) and `GET /api/tools/availability` answers `hitec: {ready, errors}`. No
frontend reads either, so a user whose HIT-EC is not installed sees a job fail at its pre-flight, and nobody can turn the annotator
off from the launcher. T471 also measured that conda-forge's osx-arm64 torch (OpenBLAS) scores a window in 0.74 s where
`libblas=*=*accelerate` scores it in 0.17 s with the same probabilities, and kept one spec file for the three platforms.

## Task

1. **Launcher.** In `web/src/pages/HomePage.tsx` add a checkbox "HIT-EC EC predictor" (checked by default, like PARAS's), sent as
   `hitec: false` when unticked and omitted otherwise, with the explanatory line of the other boxes (what it does, 445 MB checkpoint,
   a CPU, minutes; it only votes in the EC consensus) and the readiness notice from `/api/tools/availability`
   (`web/src/services/api.ts`: add `hitec` to the availability type; the notice names `funsuite setup --tools hitec` and the
   recorded errors, as the CUPP and PARAS boxes do). A box that is ticked while HIT-EC is not ready says the job will stop at its
   pre-flight. 16 x 16 px box with `w-4 h-4 shrink-0`, 24 px row (`min-h-6 py-0.5`), the focus ring pair, dual theme.
2. **Progress and results.** The BGC Annotate card of the job already lists the annotators from the report; check that
   `ec_predictor_hitec` appears with its tool run and, when left out, as "Not requested" with the reason the report records (decision
   52: a tool that did not run is said, never an empty component). The evidence drawer already shows any row of a known feature type:
   confirm `ec_prediction` rows (complete and partial, `level_probabilities`, `windowed`) are legible and add a line to the T432 block
   of `frontendGuidelines.test.mjs` if a component is added.
3. **Tests.** `frontendGuidelines.test.mjs` pins the box (type, label, checked default, the submitted field) over mutated sources;
   `npm --prefix web test` and `npm --prefix web run build` pass; render the launcher in headless Chrome, light and dark, 1280 and
   390 px.
4. **A faster macOS environment (decision for the user).** Measure `libblas=*=*accelerate` on osx-arm64 and osx-64 and, if it holds
   on both, add `workflow/envs/hitec_macos.yaml` through `CondaEnvSpec.macos_file` (the starfish pattern: `for_host` picks it on
   darwin) with the pin; otherwise leave the single spec and document the measured gap. Keep `HITEC_PINNED_VERSIONS` equal to both
   files (`tests/test_hitec.py` reads the spec).

## Files

`web/src/pages/HomePage.tsx` · `web/src/services/api.ts` · `web/src/tests/frontendGuidelines.test.mjs` ·
`src/funsuite_bgc_np/setup_envs.py` · `workflow/envs/hitec_macos.yaml` (only if step 4 holds) · `tests/test_hitec.py` ·
`tests/test_workflow_patterns.py` (the env-file table) · `README.md`, `docs/bgc_annotate.md` §26

## Verify

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_hitec.py tests/test_setup.py tests/test_workflow_patterns.py -q
funsuite view results --upload-dir /tmp/uploads --host 127.0.0.1 --port 8497 --no-browser   # then the launcher in headless Chrome
```

## Acceptance

- The launcher sends `hitec: false` only when the box is unticked, says whether HIT-EC is ready, and a job with the box unticked
  records `ec_predictor_hitec: {requested: false}` and runs without the annotator.
- Step 4 is decided on measured numbers (the time of 150 windows on 3 threads, both builds, same probabilities).

Commit: `feat(web): HIT-EC box and readiness notice in the launcher (T497)`


## Decided

Step 4, board decision 61 (the user, 2026-10-29): option A. Measured 2026-10-29 (150 windows, 3 threads, same probabilities to 1e-5, 0 of 690,300 threshold
decisions differ): osx-arm64 OpenBLAS 0.674 / 0.705 s a window against Accelerate 0.150 / 0.142 s (4.7 times); osx-64 under Rosetta 2 MKL 1.021 / 1.163 s against
Accelerate 0.657 / 0.735 s (1.55 times; no native Intel Mac was available). It holds on both, so `workflow/envs/hitec_macos.yaml` (the pins of `hitec.yaml` plus
`libblas=*=*accelerate`) is wired through `CondaEnvSpec.macos_file`; `workflow/envs/hitec.yaml` is untouched (its header still says "the spec stays one file for the
three platforms": for T450's batch of env-file comment edits). A real `funsuite bgc-annotate` with `ec_predictor_hitec` on the Af293 tree in the Accelerate env took
3 min 12 s for the whole command (3 threads) against T471's 14.8 min, with identical counts (950 rows on 877 genes, 196 complete, 681 partial, 78 windowed).
