# T254 · Five steps: docs renamed by function with stubs; rules and guides say five steps

**Status:** todo

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T253 · spec: `docs/pipeline_five_steps.md` (written by T249)

**Order.** Last card of the renumbering train.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **37 (D8)** the annotation card pack v1.4.1 is superseded by board cards T249–T291; its rules live on only where a card restates them.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

`AGENTS.md` mandates swappable strategies for "Steps 1–4"; `CLAUDE.md` (139 KB) and `README.md` (367 KB) describe four steps; `docs/step_01_bgc_mining.md`, `docs/step_02_structure_prediction.md`, `docs/step_02_structure_routing*.md` (3), `docs/step_03_chemical_classification.md`, `docs/step_04_bioactivity_and_properties.md` are cited by about 240 historical task cards, which are never edited again.

## Task card

**T254 · Rename the step docs by function, leave stubs, and update the rule files and guides** — M · spec `docs/pipeline_five_steps.md` (written by T249) —

Files: `git mv` of the seven `docs/step_0N_*.md` to function names (`docs/bgc_mining.md`, `docs/chemical_structure.md`, `docs/chemical_structure_routing.md`, `docs/chemical_structure_routing_impact.md`, `docs/chemical_structure_routing_mapping.md`, `docs/chemical_classification.md`, `docs/bioactivity_properties.md`; T262 writes `docs/bgc_annotate.md`) with a one-line stub left at each old path; `AGENTS.md` (Strategy rule: Steps 1–5), `CLAUDE.md` (architecture, layout, outputs), `README.md` (pipeline overview, outputs, commands), `config/README.md`, `docs/data_dictionary.md` (section titles only).

Do:
0. Check T253 merged into the train branch.
1. Rename, stub, then update headings so each doc says its step number once, in its title (orchestration).
2. Update the guides to five steps and the new names; do not rewrite history cards.
3. A test (or the existing doc-row test of `CLAUDE.md`/`README.md`) pins that every stub points to an existing file.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
git grep -n -E "Steps 1.4|Step [1-4]\b" -- AGENTS.md CLAUDE.md README.md config/README.md | wc -l   # only intended mentions remain
```

Done when: every guide describes five steps with function-named files, every old docs path resolves through a stub, and the standard gates pass.

Commit: `docs(pipeline): describe five steps and name the step docs by function`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
