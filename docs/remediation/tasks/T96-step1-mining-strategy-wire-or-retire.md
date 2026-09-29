# T96 · Step 1 strategy: wire `ConsensusMiningStrategy` into `bgc_consolidation`, or retire it

Phase 4 · effort S · depends on: T63 · spec: C4.4; split from T63, 2026-09-28

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Findings (2026-09-28, branch `t63-ruff-selection-dead-code`)

- **No production caller.** `StrategyFactory.get_mining_strategy` (`workflow/scripts/factory.py`) and `ConsensusMiningStrategy` (`workflow/scripts/strategies/mining_strategies.py`) are only instantiated by `tests/test_workflow_patterns.py::test_strategy_factory_mining`. The `bgc_consolidation` rule (`workflow/rules/step_01_bgc_mining.smk`) runs `workflow/scripts/run_consolidation.py`, which calls `consolidate_sample` in-process. No config key selects a mining strategy, while Steps 2–4 have `step2.engine`, `step3.method` and `step4.model`.
- **The class does not fit the rule's contract.** `mine(genome_path, output_dir, config, threads, log_file)` runs `funsuite consolidate <genome_path>`, but that command takes a sample results directory. It ignores `output_dir` and `threads` and forwards neither `starship_cutoff` nor the sample-sheet metadata (`organism`, `strain`, `taxonomy`, `tax_id`) that `run_consolidation.py` passes. It also shells out to `funsuite`, while the rule script runs in-process.
- **Why T63 kept it.** The T63 card allowed "delete or wire". Deleting it would leave Step 1 without the config-selectable strategy that `AGENTS.md` ("Strategy Pattern": Steps 1–4) requires, and the project skill names `ConsensusMiningStrategy` as the Step 1 strategy. Wiring it changes the production consolidation path, which is design work outside a lint card. `factory.py` has a comment pointing here.

## Task card

**T96 · Step 1 strategy wired or retired** — S · spec C4.4 · depends T63
Choose one of these:
- **(a) Wire it. No user decision needed.** Add a `consolidation.strategy: "consensus"` key to `config/config.yaml` and `config/README.md`, passed as a rule param. `run_consolidation.py` gets the strategy from `StrategyFactory.get_mining_strategy`, so an unknown name raises `ValueError` naming the valid choices. The strategy calls `consolidate_sample` in-process with every argument the script passes today: sample dir, output dir, overlap thresholds, skip flags and sample metadata, plus `starship_cutoff` until T90 removes it. Rename `genome_path` to what it is, the sample results directory. Its output must equal the current rule's output byte for byte, apart from timestamps.
- **(b) Retire it. Only with the user's go-ahead.** Delete `MiningStrategy`, `ConsensusMiningStrategy`, `get_mining_strategy`, the factory test and the skill lines. Amend `AGENTS.md` to say that Step 1 is the tool Adapters plus the consolidation rule script. This is a change to a user rule, so ask first.

Files: `workflow/scripts/strategies/{mining_strategies.py,base.py,__init__.py}`, `workflow/scripts/factory.py`, `workflow/scripts/run_consolidation.py`, `workflow/rules/step_01_bgc_mining.smk`, `config/config.yaml`, `config/README.md`, `tests/test_workflow_patterns.py` (the mining-strategy test and the `run_consolidation_job` tests that mock `consolidate_sample`), `.claude/skills/snakemake-workflow-best-practices/SKILL.md`; `AGENTS.md` only for (b).
Coordinate with T88 (threads honoured in `mining_strategies.py`) and T90 (removes `starship_cutoff`), which touch the same code.
Verify: `python -m pytest tests/test_workflow_patterns.py -q`; `python -m pytest -m "not integration" -q`; `ruff check src workflow tests` (0 findings); `snakefmt --check workflow Snakefile`; `snakemake -n --configfile .tests/integration/config/config.yaml`. For (a), also a live `bgc_consolidation` job whose consolidated JSON matches the one written before the change.
Commit: (a) `refactor(workflow): run the Step 1 consolidation through its strategy`; (b) `refactor(workflow): retire the unused Step 1 mining strategy`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
