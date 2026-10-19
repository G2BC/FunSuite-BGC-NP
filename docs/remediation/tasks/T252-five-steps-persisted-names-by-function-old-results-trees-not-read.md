# T252 · Five steps: persisted names by function; old results trees not read

**Status:** todo

**Feature:** Five steps

Five steps, phase 1 · effort M · depends on: T251 · spec: `docs/pipeline_five_steps.md` (written by T249) §legacy policy

**Order.** After T251; before T253.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **30 (D1)** five steps: 1 bgc-mining, 2 bgc-annotate (new), 3 chemical-structure, 4 chemical-classification, 5 bioactivity-properties; numbers only in UI badges, stage order and docs titles; names by function in code and interface; numeric names removed outright; Steps 2 and 3 run in parallel; old results need not load.
- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **Answer of 2026-10-19 (decision 39).** Old results trees: one generic message from the report and job loaders ("predates the five-step layout; re-run it"), keyed on `pipeline_layout` or on the missing new names. This replaces "old names are not read and get no special message" in step 2 below; old names are still never read or aliased.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Three output files and one report field carry step numbers: `structures/step2_predictions.json`, `classification/step3_classification.json`, `bioactivity/step4_bioactivity.json` and `step2_warnings` (`docs/data_dictionary.md` §7.F). The result directories are already named by function (`consolidated/`, `structures/`, `classification/`, `bioactivity/`, `base.py` L116–139). The user decided on 2026-10-19 that results written before the renumbering need not load; the real trees on disk (`results/Rickiella_edulis`, `results/GCF_000219625.1`, `results/GCF_000585535.1`) are re-run after the train merges.

## Task card

**T252 · Write function-named outputs and directories; old trees are not read** — M · spec `docs/pipeline_five_steps.md` (written by T249) §legacy policy —

Files: `src/funsuite_bgc_np/consolidation/models.py` (class renames `ChemicalStructureReport`, `ChemicalClassificationReport`, `BioactivityPropertiesReport`; `chemical_structure_warnings` replaces `step2_warnings`, no alias), `src/funsuite_bgc_np/chemical_structure.py`, `chemical_classification.py`, `bioactivity_properties.py` (writers), `src/funsuite_bgc_np/cli.py` (report path resolution, L270 today), `src/funsuite_bgc_np/base.py` (result directory names, L116–139), `src/funsuite_bgc_np/server/app.py` (loaders, ZIP), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, a new `tests/test_report_names.py`.

Do:
0. Check T251 merged into the train branch.
1. Writers emit `chemical_structure.json`, `chemical_classification.json`, `bioactivity_properties.json` (names from the T249 table) and `chemical_structure_warnings`.
2. Readers (CLI, Snakemake inputs of later steps, web server, ZIP) read only the new names and directories (`chemical_structure/`, `chemical_classification/`, `bioactivity_properties/`, `bgc_annotate/`); old names are not read and get no special message (decision 30).
3. Snakemake outputs use the new names; on an old tree Snakemake sees missing outputs and re-runs those steps; state it in `docs/pipeline_five_steps.md` and in the runbook line of `README.md`.
4. Re-run one real sample on the branch: its new tree loads in the CLI and the web.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_report_names.py -q
```

Done when: new runs write function-named files and fields, and the data contract is changed in its four places together.

Commit: `refactor(reports): name step outputs by function`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
