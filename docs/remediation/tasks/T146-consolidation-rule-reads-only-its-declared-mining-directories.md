# T146 · `bgc_consolidation` parses every tool directory under the sample, not the mining tools the rule declares (found in T133)

Phase 4 · effort S · depends on: T133 (`funsuite bigscape --only`, which this mirrors), T134 (both edit `consolidation/etl.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T133)

T133 made the `bigscape_clustering` rule read only the mining directories it declares (`funsuite bigscape --only`, passed by `workflow/scripts/run_bigscape.py` from `smk.input`), and left the same question open for consolidation (its item 3): does `extract_predictions` read only the tools listed in `tools.step1`? Measured on 2026-09-30 with real outputs (Af293 `GCF_000002655.1`: antiSMASH region files, FunBGCeX and a leftover icsBGC directory from an earlier run; `tools.step1: [antismash, funbgcex, bigscape, consolidate]`; the `bgc_consolidation` rule from a scratch `-d`): the consolidation log says `Parsed 44 prediction(s) from antiSMASH_8`, `Parsed 57 ... FunBGCeX`, **`Parsed 4 ... icsbgc`**, so a tool that is no longer active is read as a current result.

Verified in the code: `ConsolidationEngine.extract_predictions` (`consolidation/etl.py`) takes every directory directly under the sample (and one level below it) whose name is not in `base.NON_MINING_RESULT_DIRS` as a candidate and parses the ones a parser matches by name; `workflow/scripts/run_consolidation.py` hands it `Path("results") / sample` and the rule declares `get_sample_mining_dirs` (mining directories plus `corefinder/`, `mibig_blast/`, `bigscape/`), so the rule does not read what it declares only.

## Decision (taken in T133, 2026-09-30)

**Yes for the Snakemake rule**: a workflow rule reads what it declares. Same mechanism as `funsuite bigscape`, so one option means one thing in both commands: `funsuite consolidate <sample> --only <dir>[,<dir>...]` (directory names below the sample, or paths relative to it; a missing directory is an error naming it, never skipped; absent, every directory is read as today), `consolidate_sample(only=...)` → `extract_predictions(only=...)`, `ConsensusMiningStrategy` forwarding a `config["only"]` list as `--only`, and `run_consolidation.py` computing it from `smk.input` (a directory name relative to the sample, as `run_bigscape.declared_subdirectories` does; move that helper, and `bigscape.declared_directories`, to one shared place instead of copying them).

**Not changed by this card, and a decision for the user**: `funsuite consolidate <dir>` with no `--only`, `funsuite mine` and the web runner keep reading every tool directory present. Interactive use is often incremental (mine with antiSMASH, later with FunBGCeX, consolidate both), so restricting `mine`/the web runner to the tools of the invocation is a behaviour change: propose it, do not make it unasked. Say in the docs that they read every directory present.

## Task card

**T146 · The rule consolidates what it declares** — S · spec — · depends T133, T134

Files: `src/funsuite_bgc_np/consolidation/etl.py` (`extract_predictions`, `consolidate_sample`, `CONSOLIDATE_SAMPLE_OPTIONS` follows the signature), `src/funsuite_bgc_np/cli.py` (`consolidate`), `workflow/scripts/strategies/mining_strategies.py`, `workflow/scripts/run_consolidation.py`, `workflow/scripts/run_bigscape.py` and `src/funsuite_bgc_np/bigscape.py` (only to share the helper), `tests/test_consolidation.py`, `tests/test_workflow_patterns.py`, `docs/step_01_bgc_mining.md`, `config/README.md`, `README.md`.

Do:
1. Add `only` to `extract_predictions` (candidate directories limited to the named ones and, as today, their immediate subdirectories) and thread it through `consolidate_sample`, the `consolidate` command and `ConsensusMiningStrategy`; `mining.discover_bgcs` (`mine`, web) passes nothing.
2. `run_consolidation.py` passes the directories of `smk.input` that are mining tools' (`corefinder/`, `mibig_blast/`, `bigscape/` are in `NON_MINING_RESULT_DIRS` and are skipped anyway); check the `TestConsolidationRuleScript` parity tests (every rule param reaches the command).
3. Tests: a sample tree with `antismash/` and a leftover `icsbgc/` (or `fbgm/`) parses only the first with `only=["antismash"]`; without `only` both are parsed; a wrong `--only` fails before any work.

Verify: the tests above; the real recipe of this card's evidence (a scratch sample with a leftover `icsbgc/`: the consolidation log no longer says `Parsed 4 ... icsbgc`); `ruff check src workflow tests`, `snakefmt --check workflow Snakefile`, `python -m pytest -m "not integration" -q`, `snakemake -n --configfile .tests/integration/config/config.yaml`.

Commit: `fix(consolidation): the bgc_consolidation rule parses only the mining directories it declares`
