# T251 · Five steps: code, rules and CLI named by function; numbers only in orchestration

**Status:** todo

**Feature:** Five steps

Five steps, phase 1 · effort L · depends on: T250 · spec: `docs/pipeline_five_steps.md` (written by T249) §rename table

**Order.** After T250; before T252.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Step modules, rule files, rule names and report classes carry the old step numbers (see T249). The CLI aliases `step1..step4` would change meaning after decision 30; decision 30 renames the step commands to `bgc-mining`, `bgc-annotate`, `chemical-structure`, `chemical-classification`, `bioactivity-properties`. Reporter calls pass the step number as the first argument (`reporter.start_tool(1, …)` in the mining modules and `cli.py`, `reporter.start_tool(2, …)` in `server/pipeline_runner.py` L1688).

## Task card

**T251 · Rename step modules, rule files and rules by function; rename the step commands** — L · spec `docs/pipeline_five_steps.md` (written by T249) §rename table —

Files: `git mv` of `src/funsuite_bgc_np/step2_structure_predictor.py` → `chemical_structure.py`, `step3_chemical_classifier.py` → `chemical_classification.py`, `step4_bioactivity_properties.py` → `bioactivity_properties.py`; `workflow/rules/step_01_bgc_mining.smk` → `bgc_mining.smk`, `step_02_structure_prediction.smk` → `chemical_structure.smk`, `step_03_chemical_classification.smk` → `chemical_classification.smk`, `step_04_bioactivity_and_properties.smk` → `bioactivity_properties.smk` (rules renamed per T249); `workflow/Snakefile` (includes, `rule all`); `src/funsuite_bgc_np/cli.py` (imports, step commands renamed, old names removed); `src/funsuite_bgc_np/server/pipeline_runner.py` and the reporter call sites (the step index comes from one map, not a literal); import updates in tests.

**Split.** Pure renames touch many files; the ~10-file budget counts the files whose logic changes (`cli.py`, `steps.py`, `pipeline_runner.py`, `workflow/Snakefile`, the rule files). If import updates exceed one screen of diff per area, split tests into a second commit card.

Do:
0. Check T250 merged into the train branch.
1. Pure renames first (`git mv`), then import updates; no behaviour change in the same hunk.
2. One step map in the package (`src/funsuite_bgc_np/steps.py`: snake id → kebab id → step number → display title) is the only place a step number lives in Python; reporter calls and the web catalogue read it.
3. CLI: the step commands become `funsuite bgc-mining`, `chemical-structure`, `chemical-classification`, `bioactivity-properties` (and `bgc-annotate` in T265); the old names and aliases listed in T249 are removed (decision 30: simply removed, no hidden refusal parser).
4. Rule names by function; `rule all` asks for the same outputs (T252 renames files).
5. DAG (decision 30): `chemical_structure` depends on Step 1 outputs only, so it runs in parallel with `bgc_annotate`; record the before/after `snakemake -n --dag` in the Outcome.
6. Run the unit tier on base and branch: same counts (only renamed test ids).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite step2 --help; echo $?          # non-zero: invalid choice
funsuite chemical-structure --help      # the renamed command
```

Done when: no module, rule, class or CLI name carries a step number, the old step command names and aliases are gone, the step map is the only place numbers live, and the unit tier passes with the same count as the base.

Commit: `refactor(pipeline): name step modules, rules and commands by function and rename the step commands`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
