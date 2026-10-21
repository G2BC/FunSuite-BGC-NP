# T253 · Five steps: web stages and labels from one catalogue

**Status:** done (t253-five-steps-web-stages-and-labels-from-one-catalogue, <this commit>; pytest 3955 passed + ruff 0, web 989 passed / 18 skipped (base 964 / 18) + build, snakemake -n and snakefmt clean; headless Chrome 155 renders of base and branch at 1280/390/320 px, light and dark: navbar, the four step pages, three BGC tabs, the progress page as running / completed / failed / two stages running / an old job record (job records from the real JobManager of each tree, served through CDP interception), 0 sideways overflow, 0 console errors, no text under 12.33 px but the 12 px nav tabs; not verified: a real web job, Firefox/Safari, a keyboard sweep of the new stage group; the nav strip no longer fits at 1366/1440 px: card T303)

**Feature:** Five steps

Five steps, phase 1 · effort L · depends on: T252 · spec: `docs/pipeline_five_steps.md` (written by T249) §orchestration numbers

**Order.** After T252; merged with T266, which adds the BGC Annotate stage itself.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **Answer of 2026-10-19 (decision 39).** A web job without `pipeline_layout` (written before the renumbering) gets the one generic "predates the five-step layout; re-run it" message, not "no special handling".

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The web job has four stages (`server/job_manager.py` `PIPELINE_STEPS`, badges "Step 1".."Step 4"; `STAGE_TIMED_STEPS = {2, 3, 4}`), and web sources carry 374 "Step N" strings across about 20 components (`Navbar.tsx`, `App.tsx`, `structure/*`, `classification/*`, `bioactivity/*`, `common/Step2Problems.tsx`, `common/BypassedNotice.tsx`, …), plus `web/src/utils/step2Record.ts`, `step2Problems.ts`, `web/src/tests/step2Record.test.mjs`. T122 already made the progress page read its stages from the backend; the other labels are literals. Jobs on disk under `uploads/` were recorded with the four-stage numbering; they need not load (the user, 2026-10-19).

## Task card

**T253 · Five web stages from the backend catalogue; labels from one place** — L · spec `docs/pipeline_five_steps.md` (written by T249) §orchestration numbers —

Files: `src/funsuite_bgc_np/server/job_manager.py` (`PIPELINE_STEPS` from the T251 step map, a `pipeline_layout: 5` field on new jobs), `src/funsuite_bgc_np/server/pipeline_runner.py`, `web/src/utils/steps.ts` (new: the only place the web reads a step number or title, from `GET /api/pipeline/tools`), `web/src/components/layout/Navbar.tsx`, `web/src/App.tsx`, `git mv` of `web/src/utils/step2Record.ts` → `chemicalStructureRecord.ts` and `step2Problems.ts` → `chemicalStructureProblems.ts` (and their test), `web/src/tests/frontendGuidelines.test.mjs` (a pin: no literal "Step [0-9]" outside `steps.ts`).

**Split.** (a) backend catalogue, `steps.ts`, Navbar, App, the two renamed utils; (b) the remaining component labels (mechanical) as a follow-up card if (a) already reaches ten files.

Do:
0. Check T252 merged into the train branch.
1. Backend: stage list = the step map (display titles BGC Mining, BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties); Steps 2 and 3 run at the same time (decision 30), so the progress page shows both running; a new job records `pipeline_layout: 5`; a job without it is not supported (decision 30: old jobs need not load; no special handling).
2. Web: every badge and stage title comes from `steps.ts`; replace the literals in components (mechanical; part (b) below if it exceeds the budget).
3. Pin test: no `Step [0-9]` literal outside `steps.ts`.
4. AGENTS.md frontend rules: light and dark, contrast, ≥ 11 px, 1280/390/320 px; render the job page and a BGC page before and after.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
npm --prefix web test -- --test-name-pattern "steps"
```

Done when: the web shows the stages the backend sends, no step-number literal is left outside `steps.ts`, and the frontend checks pass at three widths in both themes.

Commit: `refactor(web): read step numbers and titles from one catalogue `

## Outcome

Run on 2026-10-19 on `t253-five-steps-web-stages-and-labels-from-one-catalogue` (base `t252` `176d400`). Step 0: T252 is the base of
the branch (and T251, T250 below it).

**Backend (§3.7).** `server/job_manager.py`: `PIPELINE_STAGES` (five entries `{id, order, badge, title, after, alsoRuns}`) built from
`pipeline_steps.STEPS`, with the new `pipeline_steps.step_badge()` ("Step 3"); a card's `stage` (kebab id; no `step`, no `stageName`);
`STAGE_TIMED_STAGES`; `Job.pipeline_layout = 5`, `running_stages`, `stage_started` / `stage_durations` by id; `set_stage_running()` /
`set_stage_done()` replace `set_current_step()`, and `JOB_STAGE_OF_STEP` is gone. `GET /api/pipeline/tools` sends `{pipeline_layout, tools,
stages}`, the status sends the new fields, `GET /api/pipeline/logs` sends `running_stages` instead of `current_step`. Read where the table
was silent: a stage has finished when it has a time and is not running (no separate list); `fail_job` / `cancel_job` close the running
stages' times and leave them in `running_stages`, so the page says where the job stopped; once a job is not running the two setters change
nothing (its worker may still finish a step). The runner's stage banners read `▶ STEP 3/5 — CHEMICAL STRUCTURE PREDICTION & RIPP`
(`step_heading`), and the job texts the progress page shows that named a step by its old number now name it by its title: the card
snippets ("see the BGC Mining log"), the merge labels ("Chemical Classification report ... cannot be merged"), the job errors, the opt-in
pre-flight lines and the completion lines ("Every step of this job completed successfully!"; a web job runs four of the five steps). The
rest of the server's prose (docstrings, comments) is T300's.

**Web catalogue (§3.8).** `web/src/utils/steps.ts` is the one place of `web/src` that spells a step number: `STEPS` (equal to
`pipeline_steps.py`, `steps.test.mjs` reads the Python file), `stepBadge` / `stepTitle` / `stepLabel`, the routes `#/bgc-mining`
(`#/dashboard` kept), `#/chemical-structure`, `#/chemical-classification`, `#/bioactivity-properties` (BGC Annotate has no page until T281,
so the navigation lists four steps), `readStages()` for the server's stages, `predatesFiveSteps()` and the one message of decision 39
(`This job predates the five-step layout; re-run the pipeline on this sample.`, keyed on `pipeline_layout` of the job and of the catalogue),
and `stageColumns()`. The old routes `#/step1`-`#/step4`, `#/structures`, `#/classification`, `#/bioactivity` fall to the Home page (measured).

**Progress page.** The server's five stages in columns by `after`: BGC Mining, then BGC Annotate and Chemical Structure in one labelled
group ("Both start after BGC Mining and run side by side.", `role="group"`, 12.33 px, 9.45:1 light / 12.92:1 dark), then the two others.
Several stages can run at once (`utils/progressCards.ts` `stageState`, `followedStage`, `finishedStages`; a card waits for the stages its own
stage starts after, not for a smaller number). BGC Annotate has no card and no runner: it shows its badge and title, "Not run in a web job",
a minus icon and the outline of a stage that has not started, and its tool panel says "Not run: the server runs no tool for this step, so a
web job skips it." (no fake stage, no mock data). The header says "4 of 5 pipeline steps run in a web job", the completion texts name the
steps a web job does not run, and each stage button carries its state in words for a screen reader. A job or catalogue without
`pipeline_layout` gets the one message instead of any stage.

**Labels and prose.** The navigation, the BGC page's step tabs ("Step 3: Chemical Structure" ...), the Discovery headings and the funnel's
stage badges (which printed `Step {st.step}` with the old numbers 1, 2, 4, 4), the launcher's overview (five cards; BGC Annotate "Not run
yet"), the opt-in boxes, the About page (five step cards, the tool table's stage badge and filter from the catalogue) and the footer read
the catalogue. Every web sentence that named a step by its old number names it by its title in one pass (a TypeScript-AST pass over
strings, JSX text and comments, reviewed by hand): "The Chemical Structure step did not predict a structure for this cluster.", "Reason
recorded by the Chemical Structure step: ", "No Chemical Structure record", "Chemical Structure guide, section 2.1" ...; the guide's §2.3
quotes them, so it moved with them, and `bypassNote()` lower-cases the sentence after the route's word ("Class only: the Chemical
Structure step did not ..."). The six web texts that named a removed command name `funsuite bgc-mining`, `chemical-structure --paras`,
`chemical-classification --chamois` and `bioactivity-properties --deeppk`. Renamed by function: `chemicalStructureRecord.ts`,
`chemicalStructureProblems.ts`, `ChemicalStructureProblems.tsx` (`ChemicalStructureProblemsNotice`), `ChemicalStructureRoutingPanel.tsx`,
`chemicalStructureRecord.test.mjs`, `ChemicalStructureWarning` (and its data-dictionary section), `CHEMICAL_STRUCTURE_STAGE_LABELS`,
`NO_CHEMICAL_STRUCTURE_RECORD`, `PARTIAL_STRUCTURE_CONSEQUENCE.chemicalStructure` ..., `BGC_MINING_EXTENSION_GROUPS` ... of the launcher,
`stageFocus` of the Discovery page, the two test ids. Left: the `docs/step_0N_...` paths in comments and test readers (T254 moves the
files) and the BGC page's tab ids (`structure`, `classification`, `bioactivity`: no number).

**Tests.** `steps.test.mjs` (new: the catalogue against `pipeline_steps.py` and the catalogue `job_manager.py` builds, routes, `readStages`,
the layout, the columns; 18 mutants). `frontendGuidelines.test.mjs`: no `Step <digit>`, `Steps <digit>`, `step<digit>` or run-time
`Step {...}` in any app file but `utils/steps.ts` (with mutants), the labels from the catalogue, the progress page's stages, group, not-run
stage, old-job message and completion texts; the T122 card and stage tests rewritten for stage ids. pytest: the job record, the catalogue
endpoint, the runner's stage times and texts, `step_badge`.

**Measured (headless Chrome 155, demo NC_007199.1 re-run by T252 into the five-step layout, a scratch copy).** Base `176d400` and the branch
served side by side from archive copies, 1280 / 390 / 320 px, light and dark: no state of either scrolls the page sideways (0 of 66 base,
0 of 78 branch), 0 console errors, no text under 12.33 px but the 12 px navigation tabs. What moved: the navigation strip is 106 px wider
(1318 against 1212 at 1280 px): it already scrolled by 4 px at 1280 px and below, and now also scrolls at 1366 and 1440 px where the base fit
(card T303, a decision); the header's height is unchanged at 1280 / 1024 / 768 px (155 / 155 / 210 px). The BGC page's tab strip is 51 px
wider at 1280 px (it scrolls on both). The progress page is 155 to 236 px taller (the two-stage column); the structure tab 20 to 43 px taller
at 390 and 320 px (the longer sentences); the Chemical Classification page 22 and 42 px taller at 390 and 320 px (its heading
wraps). Home, About and Help fit
at the three widths in both themes. The progress page states were rendered from job records built with each tree's own `JobManager` and
served through CDP interception (`scratchpad/t253/jobs.py`): running (Chemical Structure running, BGC Annotate not run), completed (with and
without the completion dialog), failed in Chemical Structure (its stage stopped, its time kept), a verification-only record where BGC
Annotate and Chemical Structure both run (a card added to that record only, as T266 will make it: both spin), and the base code's record
served to the new page (the one message).

**Not verified.** A real web job (nothing ran a tool); Firefox and Safari; a Tab sweep of the new group (the buttons are unchanged
`<button aria-pressed>` with the T143 ring); the launcher's configuration studio after an upload (its three opt-in headings now
read `Step 3: Chemical Structure — optional A-domain predictor` ...: an upload through CDP answered "Failed to fetch" on the scratch
server, so only the landing view, with the five-step overview, was rendered). `npm --prefix web test -- --test-name-pattern "steps"` runs every test (the option after the
globs does not filter); the named tests pass. New card: T303 (the navigation strip at 1366/1440 px).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
