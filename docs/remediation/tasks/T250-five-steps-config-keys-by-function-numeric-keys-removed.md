# T250 · Five steps: config keys by function; numeric keys removed

**Status:** todo

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T249 (approved plan) · spec: `docs/pipeline_five_steps.md` (written by T249) §rename table, §legacy policy

**Order.** Merge train T250 → T251 → T252 → T253 → T254, merged with T265/T266.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`config/config.yaml` and the integration config select tools with `tools.step1..step4`, bound jobs with `timeouts.step2..step4` and configure Steps 2–4 under top-level `step2:`, `step3:`, `step4:`. After decision 30, `step2` names the annotation step; an old config read as-is would run the wrong step. Decision 30 removes the numeric keys outright (no alias, no dedicated message).

## Task card

**T250 · Rename the config keys by function and remove the numeric ones** — M · spec `docs/pipeline_five_steps.md` (written by T249) §rename table, §legacy policy —

Files: `config/config.yaml`, `.tests/integration/config/config.yaml`, `config/README.md`, `workflow/rules/common.smk` (parse-time checks), `workflow/Snakefile`, the rule scripts that read `config.get("stepN")` (`workflow/scripts/run_structure_prediction.py`, `run_chemical_classification.py`, `run_bioactivity_prediction.py`), `src/funsuite_bgc_np/defaults.py` (timeouts keys), `tests/test_workflow_patterns.py`, a new `tests/test_config_step_keys.py`.

Do:
0. Check T249 decided; branch off the T249 branch.
1. Apply the T249 table: `tools.bgc_mining`, `tools.bgc_annotate` (empty list until T265), `tools.chemical_structure`, `tools.chemical_classification`, `tools.bioactivity_properties`; `timeouts.<same names>`; top-level `chemical_structure:`, `chemical_classification:`, `bioactivity_properties:` (and `bgc_annotate:` reserved).
2. Remove every reader of `tools.stepN`, `timeouts.stepN` and top-level `stepN:` (decision 30: simply removed). Measure what an old config does now and write it in the Outcome; it must not run a step with another step's settings (a parse error from an existing unknown-key check, or the key being ignored with the tool list empty, are both acceptable; running the wrong step is not).
3. The CLI and web runner read the same keys through the existing helpers (`TOOL_DEFAULTS`, `job_parameters`); update them, never retype a value.
4. Update `config/README.md`.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
snakemake -n --configfile <a copy of the integration config with tools.step2>   # record the result: never runs a step with another step's settings
```

Done when: every config key is named by function, no code reads a numeric key, an old config never runs the wrong step, and the standard gates pass.

Commit: `refactor(config): name step config keys by function and remove the numeric ones`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
