# T265 · BGC Annotate: the Step 2 skeleton — strategy, command, rule, runner, pre-flight

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 1 · effort L · depends on: T263; merged with the renumbering train · spec: `docs/bgc_annotate.md` (written by T262) §1–3, §8

**Order.** After T263; merged together with T250–T254 and T266 so `main` shows five steps only when Step 2 exists.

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

`AGENTS.md` requires a swappable strategy per step (`workflow/scripts/strategies/`, selected in `config/config.yaml`), adapters for external tools and the factories (`workflow/scripts/factory.py`); the package `ToolRegistry` (`base.py`) and the workflow `ToolAdapterFactory` are separate registries (CLAUDE.md). Step 2 has no strategy, rule, command or runner yet. Every annotator card after this one only adds a tool to this skeleton.

## Task card

**T265 · Add the annotation strategy, command, rule and the runner every annotator plugs into** — L · spec `docs/bgc_annotate.md` (written by T262) §1–3, §8 —

Files: `workflow/scripts/strategies/base.py` (`BgcAnnotateStrategy`), `workflow/scripts/strategies/annotation_strategies.py` (new: `EnsembleAnnotationStrategy`), `workflow/scripts/factory.py` (strategy `ensemble`), `workflow/rules/bgc_annotate.smk` (new rule `bgc_annotate`: input the consolidated report and the Step 1 outputs it ingests; output `results/{sample}/bgc_annotate/`; no Step 3–5 rule waits for it until a card makes one read its exports), `workflow/Snakefile` (include; `bgc_annotate` and `chemical_structure` both start after Step 1 and run in parallel, decision 30), `workflow/scripts/run_bgc_annotate.py` (dual-mode rule script), `src/funsuite_bgc_np/bgc_annotate/` (new package: `runner.py` — scope from the consolidated report, translations via `genome_io`, sequence-key dedup, per-tool cache manifest of tool version + database version + parameters, `no_hit` records, chunks over `workflow.cores`), `src/funsuite_bgc_np/cli.py` (`funsuite bgc-annotate`, decision 30), `tests/test_annotation_runner.py`.

**Split.** (a) strategy, factory, rule, rule script; (b) the runner package and the CLI command, if (a) reaches ten files.

Do:
0. Check T262 decided and T263 merged.
1. The runner runs a tool once per distinct sequence key and cache key; a re-run with nothing changed invokes no tool (tested with a stand-in tool in tests only).
2. Failed chunks leave no partial output; a re-run retries them. No-hit sequences are recorded as such.
3. Pre-flight: `required_tools_for_step("bgc_annotate")` lists the enabled annotators; the `onstart` gate and `funsuite setup --check-only` verify them (CLAUDE.md, "Setup & preflight").
4. `tools.bgc_annotate` in the config lists the annotators (empty until T267); with an empty list the step writes an empty, valid `BgcAnnotateReport` that says no annotator ran, never placeholder values.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
snakemake -n --configfile .tests/integration/config/config.yaml | grep bgc_annotate
python -m pytest tests/test_annotation_runner.py -q
```

Done when: Step 2 exists as a strategy, a rule, a command and a runner on the CLI and Snakemake paths; a second run invokes no tool; the standard gates pass.

Commit: `feat(annotation): add the Step 2 functional annotation strategy, command, rule and runner`

## Outcome

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
