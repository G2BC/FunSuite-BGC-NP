# T104 · `funsuite mine --icsbgc-evalue`; `discover_bgcs` refuses an option no tool takes (found in T62/T97)

Phase 4 · effort S · depends on: T97 · spec: C4.4

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why (from T62 and T97, 2026-09-29)

- `funsuite mine` has no `--icsbgc-evalue`: the PF05141 anchor-scan threshold (`TOOL_DEFAULTS["icsbgc"]["evalue"]`) is reachable from `funsuite icsbgc` and Snakemake only (noticed in T62, listed by T97 outside its scope). `icsbgc.icsbgc_options_from_kwargs` already maps an `icsbgc_evalue` key of the `discover_bgcs` options to `evalue_threshold`, so only the flag and its forwarding are missing.
- `mining.discover_bgcs(**kwargs)` hands one bag of every Step 1 tool's options to every `Tool.run`, and each tool ignores what is not its own (`FBGMTool.run` → `run_fbgm(**kwargs)`, `FunBGCeXTool.run` → `run_funbgcex(**kwargs)`, `AntiSMASHTool.run` → `run_antismash(**kwargs)`, `ICSBGCTool` through `_ICSBGC_KWARG_MAP`, `CoreFinderTool` → `annotate_with_corefinder(**kwargs)`). T97 made `consolidate_sample` strict (no `**kwargs`; `discover_bgcs` forwards only `consolidation.etl.CONSOLIDATE_SAMPLE_OPTIONS` to it), but a misspelt tool option passed to `discover_bgcs` (the `funsuite mine` call in `cli.py`, the web runner in `server/pipeline_runner.py`, tests) is still swallowed silently, and the tool then runs on its default.

## Task card

Files: `src/funsuite_bgc_np/cli.py` (the `mine` parser and its `discover_bgcs` call), `src/funsuite_bgc_np/mining.py` (`discover_bgcs`, `AntiSMASHTool`), `src/funsuite_bgc_np/{fbgm,funbgcex,icsbgc,corefinder,cassis,smips,starfish}.py` (each tool's `run`), `tests/test_workflow_patterns.py` (`_CLI_THRESHOLD_FLAGS`), `tests/test_mining.py`, `README.md`.
Do: add `funsuite mine --icsbgc-evalue` (default read from `TOOL_DEFAULTS["icsbgc"]["evalue"]` at parser build, forwarded as `icsbgc_evalue`) and its `_CLI_THRESHOLD_FLAGS` entry, so the sentinel test covers it. Give each Step 1 tool the set of option names its `run` takes (the `_ICSBGC_KWARG_MAP` pattern) and make `discover_bgcs` raise `TypeError` naming a key that neither a tool nor `CONSOLIDATE_SAMPLE_OPTIONS` accepts; every existing caller (`funsuite mine`, `funsuite antismash`, the web runner, the tests) keeps working. No default value changes.
Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `funsuite mine --help | grep -- --icsbgc-evalue`; a unit test where `discover_bgcs(..., pred_score_top_rato=0.1)` raises `TypeError` before any tool runs.
Commit: `feat(mining): funsuite mine --icsbgc-evalue; discover_bgcs refuses unknown options`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
