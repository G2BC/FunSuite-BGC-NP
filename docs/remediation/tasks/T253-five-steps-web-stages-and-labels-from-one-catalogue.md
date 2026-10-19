# T253 · Five steps: web stages and labels from one catalogue

**Status:** todo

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

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
