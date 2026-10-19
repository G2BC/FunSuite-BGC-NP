# T249 · Five steps: inventory, names and migration plan (decision card)

**Status:** done, approved by the user on 2026-10-19 (decision 39: §7 Q2–Q4 as recommended, Q5 changed: card T292 renames BGC-MAC/BGC-MAP's `bgc_annotation` names) (t249-five-steps-inventory-names-and-migration-plan, this commit; `docs/pipeline_five_steps.md` written on the current tree `c492334`: inventory 5,881 tokens in 189 files by class and area, rename table for every class (b) and (c) name with its owner card, CLI table, DAG, legacy policy, merge train; open questions 2-5 carry recommendations and do not block the approval; docs-only, so the Verify gates were run unchanged and pass; T292 runs next, then T250)

**Feature:** Five steps

Five steps, phase 0 · effort M · depends on: none (the user's go) · spec: this card writes it

**Order.** First card of the feature. T250–T254 start only after the user approves the plan this card writes. Open cards that touch Step 2 files (T243 in progress, T244, T245) merge or are rebased before T251 renames those files.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **37 (D8)** the annotation card pack v1.4.1 is superseded by board cards T249–T291; its rules live on only where a card restates them.
- **Answers to this card (2026-10-19).** (1) Numbers only in UI badges, stage order and docs titles; code, config keys, files and rules named by function. (2) The function names, in code and interface: step ids `bgc-mining`, `bgc-annotate`, `chemical-structure`, `chemical-classification`, `bioactivity-properties` (kebab-case for CLI commands and web ids; snake_case `bgc_mining`, `bgc_annotate`, `chemical_structure`, `chemical_classification`, `bioactivity_properties` for config keys, modules, rule files, rules, output directories and files; display titles BGC Mining, BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties). (3) Retired numeric names (`tools.stepN`, `timeouts.stepN`, top-level `stepN:`, CLI aliases `step1`–`step4`, `annotate`) are **simply removed**: no alias, no dedicated refusal message. (4) Step 2 command: `funsuite bgc-annotate`. (5) Step 3 (chemical-structure) runs in parallel with Step 2 (bgc-annotate); both start after Step 1. Old results and web jobs need not load.
- **Answer to open question 1 (the user, 2026-10-19, asked before the card ran).** `consolidate`, `mine-consolidate` and the per-tool commands (`funsuite antismash`, `smips`, `maspr`, …) **keep their names**: they name a tool or an action, not a step number. Only the step commands and the numeric names change.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

The pipeline has four steps; Step 2 (structure prediction) is the most developed part of the code (T204–T245). Decision 30 makes it five steps, with the new BGC Annotate as Step 2. On base `f1f9320`, **110 tracked files outside `docs/remediation/` carry 1,739 step-number tokens**: 27 package modules, 12 web source groups (374 "Step N" strings), 10 workflow scripts, 4 rule files, 2 config files, ~30 test files, 10 docs. Step numbers are not only labels:

- **Config keys:** `tools.step1..step4`, `timeouts.step2..step4`, top-level `step2:`, `step3:`, `step4:` (`config/config.yaml` L54–80, L111–113, L330, L351, L420; the same in `.tests/integration/config/config.yaml`).
- **CLI aliases:** `mine` = `step1`, `structure` = `step2`, `classify` = `step3`, `bioactivity` = `step4` (`cli.py` L695, L1494, L1729, L1802); `annotate` is a deprecated alias of Step 1 consolidation (L1866).
- **File and class names:** `step2_structure_predictor.py`, `step3_chemical_classifier.py`, `step4_bioactivity_properties.py`; `workflow/rules/step_0N_*.smk`; rules `step2_structure_prediction`, `step3_chemical_classification`, `step4_bioactivity_and_properties`; `Step2StructureReport`, `Step3ClassificationReport`, `Step4BioactivityReport`; web `step2Record.ts`, `step2Problems.ts`, `Step2RoutingPanel.tsx`.
- **Persisted data:** `structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json`; the report field `step2_warnings`; web jobs keep a numeric `step` (`server/job_manager.py` `PIPELINE_STEPS`, `STAGE_TIMED_STEPS = {2, 3, 4}`).
- **Docs:** `docs/step_0N_*.md` (7 files), cited by about 240 historical task cards that are never edited again.

A numeric name that changes meaning is worse than a stale one: an old config with `tools.step2: [structure]`, or a script calling `funsuite step2`, must never run the annotation step silently.

## Task card

**T249 · Write the five-step inventory, the naming rule and the migration plan; ask for approval** — M · spec this card writes it —

Files: `docs/pipeline_five_steps.md` (new, the spec of this feature). Read only: `config/config.yaml`, `.tests/integration/config/config.yaml`, `workflow/Snakefile`, `workflow/rules/*.smk` (rule names, inputs, outputs), `src/funsuite_bgc_np/cli.py` (parser names and aliases only), `src/funsuite_bgc_np/server/job_manager.py` (`PIPELINE_STEPS`), `src/funsuite_bgc_np/consolidation/models.py` (class and field names containing a step number), `web/src/App.tsx`, `web/src/components/layout/Navbar.tsx`, and `git grep -c` counts for the rest.

Do:
0. Check the answers above are still current.
1. Inventory: `git grep -n -E '[Ss]tep[ _-]?0?[1-5]\b|step_0[1-5]|step[1-5]_' -- . ':!docs/remediation'`; classify every hit as (a) orchestration number (UI badge, docs heading, progress order), (b) code or config name, (c) persisted name (file, JSON field, job record), (d) prose; write counts per class and area into the spec.
2. Rename table, applying the decided names to every (b) and (c) item: config `tools.bgc_mining|bgc_annotate|chemical_structure|chemical_classification|bioactivity_properties`, `timeouts.<same>`, top-level sections `chemical_structure:`, `chemical_classification:`, `bioactivity_properties:`, `bgc_annotate:`; modules `step2_structure_predictor.py` → `chemical_structure.py`, `step3_chemical_classifier.py` → `chemical_classification.py`, `step4_bioactivity_properties.py` → `bioactivity_properties.py`; rule files and rules `bgc_mining`, `bgc_annotate`, `chemical_structure`, `chemical_classification`, `bioactivity_properties`; result directories `consolidated/` (unchanged: consolidation output inside bgc-mining), `bgc_annotate/`, `chemical_structure/` (was `structures/`), `chemical_classification/` (was `classification/`), `bioactivity_properties/` (was `bioactivity/`); report files `chemical_structure.json`, `chemical_classification.json`, `bioactivity_properties.json`; classes `ChemicalStructureReport`, `ChemicalClassificationReport`, `BioactivityPropertiesReport`, `BgcAnnotateReport`; field `step2_warnings` → `chemical_structure_warnings`; web utils `chemicalStructureRecord.ts`, `chemicalStructureProblems.ts`.
3. CLI: step commands become `funsuite bgc-mining`, `bgc-annotate`, `chemical-structure`, `chemical-classification`, `bioactivity-properties`; list every current name and alias they replace (`mine`, `step1`, `structure`, `predict-structure`, `step2`, `classify`, `classify-chemical`, `step3`, `bioactivity`, `predict`, `predict-bioactivity`, `step4`, `annotate`) and mark them removed. Tool-level commands (`funsuite antismash`, `smips`, …) and `consolidate`/`mine-consolidate` keep their names unless the user says otherwise (open question 1 below).
4. DAG: Step 2 and Step 3 both depend only on Step 1; Steps 4 and 5 keep their current inputs. The web runner starts Steps 2 and 3 together.
5. Merge train: T250 → T251 → T252 → T253 → T254 merged together with T265 and T266, so `main` shows five steps only when bgc-annotate exists.
6. Write the table into `docs/pipeline_five_steps.md`. Open question for the user, only if the inventory finds it: (1) whether `consolidate` / `mine-consolidate` and the per-tool commands also change names.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: the spec lists every step-number name of classes (b) and (c) with its new name, the legacy policy and the merge train, and the user has approved them.

Commit: `docs(pipeline): inventory the step numbers and plan the five-step renumbering by function`

## Outcome

Run on 2026-10-19 on branch `t249-five-steps-inventory-names-and-migration-plan` (off
`docs-board-five-steps-and-bgc-annotate-cards` `c492334`). The deliverable is `docs/pipeline_five_steps.md`.

- **Answers still current.** Decision 30 and this card's Decided section (including open question 1) were checked
  against `docs/remediation/README.md`. Nothing has changed.
- **Inventory on the current tree.**
  - The card's expression, run with PCRE: 5,134 tokens, 3,870 lines, 189 files.
  - The same on `f1f9320`: 4,770 tokens in 184 files.
  - The card's 110 files and 1,739 tokens cannot be reproduced. `git grep -E` on macOS does not treat `\b` as a word
    boundary and gives 98 files and 1,380 tokens on `f1f9320`.
  - The expression misses CamelCase names (535 tokens), upper-case `STEPn_*` constants (213 tokens, 22 files) and
    steps held as integers (99 lines). With the first two added: 5,881 tokens in 189 files.
  - By class: (a) 196, (b) 2,072, (c) 564, (d) 3,049. The spec gives the counts per area.
- **Rename table.**
  - §3.1: a mechanical fragment rule for the identifiers not listed by name.
  - §3.2–§3.9: named tables with the owner card of each row (T250 config, T251 code, rules and CLI, T252 persisted
    names, T253 web and the job record, T254 docs).
  - Persisted names found beyond the card's list: `metadata.step2_warnings_by_stage`, `paras_domain.step2_start` /
    `step2_end` (T243), the `substrate_source` values `step2-domain-call` / `step2-first-drawable-call`,
    `metadata.parameters.step1`–`step4`, and the run-log directories `step_0N_*` (`reporting.STEP_DIR_NAMES`).
- **Found and written as open questions with recommendations** (none blocks the approval):
  - (2) The entries of the step tool lists (`structure`, `classify`, `bioactivity`; legacy `maspr`, `predict`).
  - (3) An old `tools.stepN` or top-level `stepN:` would be silently ignored, so the defaults would run in its place.
    Recommended: the generic unknown-key check `timeouts:` already has, extended to `tools:` and the top-level keys.
  - (4) Decision 17 gives each rule every core, so Snakemake overlaps Steps 2 and 3 only with a `threads:` override.
    The web runner's overlap needs a memory measurement in T266.
  - (5) `bgc_annotation` already names BGC-MAC/BGC-MAP's upstream clone and `bootstrap-bgc-annotation`.
  - Also a constraint for T262/T280: BGC Annotate must not rewrite `consolidated/fungi_bgc_consolidated.json`, which
    Step 3 reads in parallel.
- **Verify** (docs-only change; all gates pass):
  - `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH` on the worktree): 3,840 passed, 64 deselected,
    462 subtests passed.
  - `ruff check src workflow tests`: 0 findings.
  - `uvx snakefmt==2.0.3 --check workflow Snakefile`: 7 files unchanged.
  - `snakemake -n --configfile .tests/integration/config/config.yaml`: 12 jobs, exit 0.
  - `npm --prefix web test`: 982 tests, 964 passed, 0 failed, 18 skipped.
  - `npm --prefix web run build`: built.


## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
