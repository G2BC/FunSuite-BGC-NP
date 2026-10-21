# T266 · BGC Annotate: the web runner and the Step 2 stage of a job

**Status:** done (t266-bgc-annotate-the-web-runner-and-stage, this commit; verified: unit 4152 passed (base 4137), ruff 0, snakefmt and snakemake -n clean, web 990 passed / 18 skipped / 0 failed and build; two real web jobs on this host (a completed one on a 120 kb slice of NC_007199.1 with both stages running at once and the report merged; a cancel while both ran on the full chromosome), memory of the overlap measured, Progress page rendered from the live records at 1280/390/320 px light and dark against the base build; unverified: an annotator's own memory and run time (none is built), a live failure of either branch (unit tests with real process groups only))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort M · depends on: T265, T253 · spec: `docs/bgc_annotate.md` (written by T262) §8

**Order.** Merged together with T253 and T265.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The web runner runs Steps 1, 3 and 4 in process and Step 2 (structure) as a `funsuite structure` subprocess in `funsuite-raichu` (CLAUDE.md, Architecture); the progress page reads its stages from `GET /api/pipeline/tools` (T122). Decision 21: the web runs the documented defaults and records them.

## Task card

**T266 · Run Step 2 from a web job and show its stage** — M · spec `docs/bgc_annotate.md` (written by T262) §8 —

Files: `src/funsuite_bgc_np/server/pipeline_runner.py` (Step 2 starts with Step 3 after Step 1, in parallel: decision 30; the job ends when every step has ended), `src/funsuite_bgc_np/server/job_manager.py` (stage 2 "BGC Annotate" in the step map; timed as one stage), `src/funsuite_bgc_np/server/app.py` (the job's annotation outputs in the ZIP and API), `web/src/utils/steps.ts` (from T253, no change expected), `web/src/components/` launcher and progress page if they need a card for the stage, `tests/test_pipeline_runner.py`, `tests/test_server.py`.

Do:
0. Run the same strategy the CLI runs, concurrently with the Step 3 subprocess (bound total threads so the two do not oversubscribe the host; decision 17 says use every core: split them and record the split); record `metadata.parameters` of the annotation step (T126 pattern).
1. A job whose annotators are not installed fails at the pre-flight with the names, as other tools do.
2. Render the progress page and a finished job in light and dark at 1280/390/320 px.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_pipeline_runner.py tests/test_server.py -q
```

Done when: a web job runs Step 2 with the documented defaults, records them, shows the stage, and the frontend checks pass.

Commit: `feat(web): run the functional annotation step in web jobs and show its stage`

## Outcome

**What a web job does now (decision 30).** After BGC Mining the runner (`server/pipeline_runner.py`) marks BGC Annotate and
Chemical Structure running together, starts `funsuite bgc-annotate <consolidated json> --output <sample>/bgc_annotate/bgc_annotate.json
--cpus N --log-dir <run>/bgc_annotate` with the server's own interpreter (`bgc_annotate_python()`: the root environment, where the
CLI and the rule `bgc_annotate` run it) in a thread of its own (`_AnnotateBranch`), and runs Chemical Structure → Chemical
Classification → Bioactivity & Properties in the worker (`_run_chemical_steps`, the old inline code moved, unchanged but for the
stop switch and the end-of-step checks). No `--annotators` (the defaults, decision 21), no `--timeout-min` (the command bounds
itself by `timeouts.bgc_annotate`; the runner's `TimeLimit` is the same table value). Each of the two gets the job's whole
`--cpus` (decision 39, T249 §7 Q4; the card's older "split them" is superseded). The job ends when both branches have ended and
merges the reports once, after both (`enrich_consolidated_json(..., bgc_annotate_json_path=...)`; a report that breaks the
contract fails the job as the other reports do).

- **Failure.** The two branches share one `reporting.ProcessStop` (new, with `CommandStopped`; `run_command(..., stop=)`): a
  failure in either terminates the other's subprocess group at once (tested with real process groups: the stand-in worker pid
  is gone). An in-process step (Chemical Classification, Bioactivity & Properties) cannot be stopped midway: a BGC Annotate
  failure during one of them fails the job when it ends, and Bioactivity & Properties does not start. The job fails with the
  reason of the branch that failed first; the stopped branch's cards turn `failed` with the usual interrupted snippet, and both
  stages stay in `running_stages` (where the job stopped).
- **Cancel** keeps its rule: the steps that are running finish, no other starts, nothing is merged. A cancel that arrives during
  the last step no longer lets the job end `completed` (the old code merged and completed after Bioactivity & Properties
  whatever the cancel); it stays `cancelled`. Whether a cancel should now terminate the running subprocesses is decision card
  T305.
- **Pre-flight.** The annotators' tools (`required_tools_for_step("bgc_annotate")`, `[]` while none is built) are verified
  before BGC Mining starts (log line "Pre-flight verification (Step 2/5): ..."), and again by the command when it starts. A
  job whose default annotator's tool is missing fails there, naming the tool and `funsuite setup` (tested with a stand-in
  default annotator that needs CHAMOIS).
- **Record (T126 pattern).** `metadata.parameters.bgc_annotate` = `{annotators: default_annotator_names(), runs_beside:
  "chemical_structure", cpus}`; data dictionary §1.C, `JobParameters` in `bgc.ts`, `dataIngestion.test.mjs` updated together.
- **Stage and card.** `job_manager.ALL_PIPELINE_TOOLS` has one BGC Annotate card, `bgc_annotate` ("Annotation runner (FunSuite:
  scope, per-protein cache, evidence tables)"), set running by the reporter (`_map_tool_id`) and completed with
  `bgc_annotate_card(report)`: which annotators ran and on how many proteins, or "No annotator ran: none is built yet (cards
  T267-T279 build them); the report says so (status no_annotator_run)", plus the scope; it is stage-timed. Every stage has a card
  now, so the Progress page says "5 of 5 pipeline steps run in a web job" and no stage is "Not run in a web job" (the generic rule
  stays in `progressCards.stageRuns`). Launcher, About page and the completion dialog say a job runs BGC Annotate beside Chemical
  Structure and that no annotator is built yet. `app.py`: the start response's message names the five steps; the ZIP already
  archives `bgc_annotate/` whole and `GET /api/results` merges the report (both now tested).

**Live check (2026-10-19, branch code, `funsuite view` on port 8266, every `FUNSUITE_*_ENV` passed on the command line, the
`funsuite-raichu` and `funsuite-bgc-mac-map` interpreters shimmed to the worktree's `src`; tools `antismash`, `--cpus 8`).**

1. A 120 kb slice of NC_007199.1 (2,300,001-2,420,000, 37 CDS): completed in 3 min 23 s (BGC Mining 1m15s, BGC Annotate 1s,
   Chemical Structure 1s: its one BGC is Class only, Chemical Classification 2m06s, Bioactivity & Properties 1s). The job record
   held `running_stages: ["bgc-annotate", "chemical-structure"]` for 0.5 s; the report (`no_annotator_run`, scope 1 BGC, 32 genes,
   32 distinct proteins) was merged ("Merged the BGC Annotate report (bgc_annotate.json, status no_annotator_run, 0 gene and 0
   BGC summaries) into the dataset."), every `annotation` of the dataset stays `null`, `metadata.parameters.bgc_annotate` is
   `{annotators: [], runs_beside: chemical_structure, cpus: 8}`, `GET /api/results` serves it and the ZIP carries
   `bgc_annotate/bgc_annotate.json` and the step's logs.
2. The full NC_007199.1 chromosome (3.78 Mb, 1,248 CDS), cancelled 0.14 s after both stages appeared: BGC Annotate ended 0.4 s
   later (6 BGCs, 142 genes, 142 distinct proteins), Chemical Structure ran to its end 2 min 4 s later (1 Assembled, 2 Partial,
   3 Class only; RAIChU and BGC-MAP on the Assembled one), no later step started, the job stayed `cancelled` with both stages
   stopped, and the log ends "Pipeline aborted after Step 3/5 — Chemical Structure.".

**Memory of the overlap (spec §7 Q4, process trees sampled every 0.1 s with `ps`).** BGC Annotate's process tree peaked at 90
MiB (slice) and 107 MiB (chromosome) and lived under a second, so both subprocess trees were alive together in one sample per
job: whole job tree 223 MiB and 385 MiB then. Chemical Structure alone peaked at 11.0 GiB on the chromosome (BGC-MAP's ESM-2),
the job tree at 11.2 GiB; summed, the two branches stay near 11.4 GiB even if they overlapped entirely, well under this 32 GB
host. The overlap will grow with the annotators: each annotator card should measure its own peak and add it to Chemical
Structure's (DeepLoc 2.1's ESM-1b and eggNOG-mapper are the ones to watch).

**Render (headless Chrome 155, base build `d8e0250` on port 8267 against the branch).** The Progress page for the live records
(both running, the cancel's both-running moment, completed, cancelled) and a failed-in-BGC-Annotate record built by the real
`JobManager`, the launcher and the About page, at 1280 px and at 390 and 320 px in desktop and mobile emulation, light and dark:
140 states (80 branch, 60 base), 0 sideways scroll, smallest text 12.33 px, 0 console errors; the completion dialog in 10 more
states, 0 sideways scroll. The base build shows BGC Annotate as "Not run in a web job" and "4 of 5"; the branch shows its card
running beside Chemical Structure and "5 of 5". The live Progress page itself polls every 1.5 s and missed the 0.5 s overlap of
job 1 (a watcher found 0 frames with both running); the overlap is shown from the record captured live.

**Not verified.** An annotator's memory and time (none is built); a live failure of either branch (unit tests with real process
groups cover it: both directions, and a BGC Annotate failure during Chemical Classification). The stage time of a step a cancel
caught stops at the cancel (existing rule), though its process ran on.

**New cards.** T304 (the completion dialog's fixed sentence claims structures and molecular weights a job may not have
produced), T305 (decision: should a cancel stop the running subprocesses now that `ProcessStop` exists; recommendation A). The
renumbering train T250-T254 + T265 + T266 is complete with this card.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
