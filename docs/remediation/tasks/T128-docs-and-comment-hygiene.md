# T128 · Docs and comment hygiene: six stale statements and two missing ones (found in T60, T93, T82, T42, T40, T65, T77 and the end-to-end runs)

Phase 4 · effort S · depends on: T65 (CLAUDE.md edits), T103, T118 (`workflow/Snakefile`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

Six small statements that no longer match the code (all read today; none was fixed by a later commit), and two that the code makes true but no document says (g, h, added on 2026-09-30 from the end-to-end runs):

- **(a) `CLAUDE.md:83`**: "The frontend tests are static source scans (nothing is rendered)". Two of them import and run TypeScript helpers of the app through Node's type stripping: `web/src/tests/dataIngestion.test.mjs:7-16` (`utils/bigscapeNetwork.ts`, `utils/novelty.ts`; "loaded through Node's TypeScript type stripping (Node >= 23.6; CI runs Node 24)") and `frontendGuidelines.test.mjs:8` (`utils/boundaryProvenance.ts`). Nothing is *rendered* (the conclusion holds), but the sentence should say the pure helpers are executed.
- **(b) `CLAUDE.md:35`** says the `bgc_consolidation` and `step4` rules reference the root `environment.yml` by name. Only `bgc_consolidation` does (`workflow/rules/step_01_bgc_mining.smk:220-221`, `"funsuite-bgc-np"`); the Step 4 rule runs in `../envs/admet_ai.yaml` (`workflow/rules/step_04_bioactivity_and_properties.smk:15-16`). `CLAUDE.md` also never mentions T93's Step 2 gate (`workflow/Snakefile:216-228`, `ensure_tools_ready_with(step2_python(), step2_gate, ...)` from `FUNSUITE_RAICHU_ENV`), which the setup section should list next to the other `FUNSUITE_*_ENV` reaches.
- **(c) `workflow/Snakefile:166`**: "`tools.step2` selects the TARGET (line 72 accepts "structure" or the legacy "maspr")": the check is now at `:79` (`if "structure" in STEP2_TOOLS or "maspr" in STEP2_TOOLS:`). Refer to the condition, not a line number.
- **(d) Env-file header comments.** `workflow/envs/corefinder.yaml:1-4` ends "so run `funsuite corefinder` inside this env": stale since `508cb2f` (the driver runs with `FUNSUITE_COREFINDER_ENV`'s interpreter from the root env, `corefinder.py:18-19,179`). `workflow/envs/admet_ai.yaml:5-6` says Step 4 "runs here so that the upstream `admet_predict` command is on PATH": true for the Snakemake rule, stale for the CLI (`admet_ai.py:39,128-133` reach the binary through `FUNSUITE_ADMET_AI_ENV`). `workflow/envs/antismash.yaml:20-21` is accurate.
- **(e) `.gitignore:84`**: `!src/funsuite_bgc_np/data/**` un-ignores a directory T65 (`10022c5`) removed; the line came from `d3c8c7d`.
- **(f) `docs/data_management_plan.md:21`**: `├── starfish/         # Raw Starfish mobile element predictions & cargo` contradicts the single-genome scope (decision 7, `285372f`): the run produces candidate captains, families and sketch neighbourhoods, no element predictions or cargo.
- **(g) A dry run does not check tools (missing).** Snakemake 9.27 skips the `onstart` hook in a dry run: `snakemake/workflow.py:1500-1501` reads `if not self.dryrun and not self.execution_settings.no_hooks: self._onstart(...)`. So `snakemake -n` passes with every `FUNSUITE_*` variable unset and with tools missing (end-to-end runs: default config, one sample, 12 jobs planned; T118's Verify note says the same), and a stale shell only finds out in a real run. `README.md:1176-1178` presents "Dry-run execution against default configuration" and `config/README.md:36` says every listed name "is verified by the Snakemake `onstart` pre-flight before any job runs"; neither says that a dry run does not run it (nor that `--no-hooks` skips it).
- **(h) Running rules side by side has no example (missing).** T100's docs name the mechanism (`config/README.md:71`, `README.md:1236`: a `threads:` key under a tool's section of `config/config.yaml`, read by `rule_cpus`, `workflow/rules/common.smk:53-68`; `config/config.yaml:119-124` comments it) but show none. With `--cores 10` every heavy rule asks for all ten (`threads` is `workflow.cores`), so on the default demo f-BGM (37.8 min at `n_submodel` 16 on NC_007199.1) holds every core while FunBGCeX, which needs one, waits behind it: the default Snakemake run took 87 min end to end, largely serial.

**Why (d) is different.** Snakemake names a rule environment by the md5 of the env file's raw bytes plus its post-deploy and pin files (`snakemake/deployment/conda.py` `_get_hash`: `md5hash.update(self.content)`, where `content` is `sourcecache.open(self.file, "rb").read()`, verified in the Snakemake of the `funsuite-bgc-np` env on 2026-09-29). A comment-only edit therefore changes the hash and points every rule at an environment that does not exist yet: `funsuite setup` phase 3 pre-builds them, and without a rerun Snakemake would build the environment at run time, which `AGENTS.md` forbids (the `funsuite setup` spec fingerprint strips comments, so only Snakemake's copy is affected). Corefinder and ADMET-AI envs also hold torch: minutes to tens of minutes to rebuild.

## Task card

**T128 · Fix the stale statements** — S · spec — · depends T65 (after T103, T118)

Files: `CLAUDE.md`, `workflow/Snakefile` (one comment), `.gitignore`, `docs/data_management_plan.md`, `README.md` and `config/README.md` (items 6 and 7); **not** `workflow/envs/corefinder.yaml` and `workflow/envs/admet_ai.yaml` (see item 4).

Do:
1. (a) `CLAUDE.md`: say that the frontend tests are static source scans plus a few pure helpers run through Node's type stripping, and that nothing is rendered, so a UI behaviour change is only verified by building and running the app (keep the last clause and its "say so").
2. (b) `CLAUDE.md`: only `bgc_consolidation` references the root env by name; add T93's Step 2 gate (`FUNSUITE_RAICHU_ENV`, `ensure_tools_ready_with(step2_python(), ...)`) to the paragraph that lists how each env is reached; check the remaining paragraphs of that file against the code while there (T65 edited it; T103/T118 change the container and gate text, so do this card after them).
3. (c) `workflow/Snakefile`: name the condition instead of a line number.
4. (d) **Do not edit the two env files in this card.** Record in the commit message that both header comments are stale and why they were left (a comment-only edit changes Snakemake's env hash and forces every host to rerun `funsuite setup` or build the env at run time); the next card that has a real reason to change `corefinder.yaml` or `admet_ai.yaml` fixes the header then, in the same rebuild. Put the correct statement where it can be edited safely: the CoreFinder and ADMET-AI paragraphs of `docs/step_01_bgc_mining.md` and `docs/step_04_bioactivity_and_properties.md` and the `README.md` env table say which interpreter the CLI and the Snakemake rule use. Before deciding, confirm the hash claim yourself: `snakemake -n --use-conda --list-conda-envs` (or the `.snakemake/conda` directory names) before and after a comment-only edit in a scratch copy of the repository. If the confirmation fails (the hash does not change), edit the two files and say so.
5. (e) delete the `.gitignore` line; (f) fix the tree in `docs/data_management_plan.md` (starfish holds the single-genome outputs: captains, families, sketch neighbourhoods, `funsuite_starfish_run.json`; read `docs/step_01_bgc_mining.md` §starfish for the exact files).
6. (g) `README.md` (the Snakemake commands, `:1176-1188`) and `config/README.md` (`:36`): say that `snakemake -n` shows the plan only and does not run the `onstart` gate (`--no-hooks` skips it too), and put `funsuite setup --check-only` before the first command ("the same gate, no jobs; a real run stops at the gate before any job"). Keep the dry-run example, with that sentence next to it.
7. (h) `config/README.md` ("Threads") and `README.md` (`:1236`): one worked example. With `threads: 9` under `fbgm:` in `config/config.yaml` and `--cores 10`, f-BGM takes nine cores and FunBGCeX its one starts beside it; add `--resources mem_mb=<RAM in MB>` so the rules that run together stay within the host's memory. Verify the example against `rule_cpus` before writing it (below).

Verify:

```bash
python -m pytest -m "not integration" -q        # docs only: nothing may change
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
git diff --stat                                  # CLAUDE.md, workflow/Snakefile (comment), .gitignore, README.md, config/README.md, docs
git check-ignore -v src/funsuite_bgc_np/data/x 2>&1 | head -2
# (h) the example does what the text says: a scratch copy of the config with `threads: 9` under `fbgm:`
D=$(mktemp -d); cp config/config.yaml "$D/config.yaml"       # add `threads: 9` under `fbgm:` in the copy
snakemake -n -p --cores 10 --snakefile workflow/Snakefile --configfile "$D/config.yaml" | grep -A8 -E '^rule (fbgm_mining|funbgcex_mining)' | grep -E '^rule|threads'   # `threads: 9` under fbgm_mining; no line for funbgcex_mining (Snakemake omits `threads: 1`); -A6 is too short to reach the line
```

Done when: each of the six statements matches the code (or, for (d), the reason it was left is recorded and the truth is in the docs), the two missing ones (a dry run does not check tools; how to run rules side by side) are in `README.md` and `config/README.md`, and the workflow parses as before.

Commit: `docs: correct stale statements in CLAUDE.md, the Snakefile, .gitignore and the data management plan; say that a dry run skips the tool check and how to run rules side by side`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
