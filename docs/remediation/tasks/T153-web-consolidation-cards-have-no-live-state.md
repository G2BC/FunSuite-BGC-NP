# T153 · The progress page's consolidation cards (FunSuite Consensus Merger, BiG-SCAPE, CoreFinder) have no live state: they read "waiting" until the whole consolidation ends (found in T122)

Phase 4 · effort S · depends on: T122 (`server/job_manager.py`, `server/pipeline_runner.py`, `ProgressPage.tsx`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T122)

`discover_bgcs` (`mining.py:877-926`) runs the Step 1 mining tools one after another and calls `reporter.start_tool` / `complete_tool` for each, so the progress page times and words each mining card by its own run (T122). It then calls `consolidate_sample` (`mining.py:929-961`), which does the FunSuite consensus merge, the MIBiG DIAMOND search, BiG-SCAPE and CoreFinder, and reports only `reporter.progress(...)` lines: no `start_tool`. The runner therefore cannot tell the web when each of those starts, and the `consensus`, `bigscape` and `corefinder` cards stay `pending` (since T122: "Waiting for an earlier tool of this stage") until `discover_bgcs` returns and the runner marks them `completed` (`pipeline_runner.py`, after the "Mark the Step 1 tools" loop). BiG-SCAPE and CoreFinder can take minutes to tens of minutes (f-BGM and CoreFinder 14-38 min on the demo run), during which their card says it is waiting although it is the thing running.

## Task card

**T153 · Give the consolidation cards a live state** — S · spec —

Files: `src/funsuite_bgc_np/consolidation/etl.py` (or `mining.py`), `src/funsuite_bgc_np/server/pipeline_runner.py`, `tests/test_pipeline_runner.py`, `web/src/tests/frontendGuidelines.test.mjs` (only if the page text changes), `README.md` (web section).

Do:
1. Choose the smallest honest hook and say which in the commit: either `consolidate_sample` calls `reporter.start_tool` / `complete_tool` around each search it makes (the CLI then also shows them, which `funsuite consolidate` already does for its own stages in `cli.py:2713-2823`), or `JobPipelineReporter` marks the consolidation cards `running` when the last selected mining tool completes (state-based, no string matching of progress messages). Never infer a start from a log line.
2. A card is `running` only while its search runs, with the duration the reporter gives it (Step 1 cards are timed per tool, `STAGE_TIMED_STEPS` does not include Step 1); BiG-SCAPE and CoreFinder that are skipped stay `bypassed` from the start (T122's `_mark_cards_that_will_not_run`).
3. Tests with the `worker` fixture of `tests/test_pipeline_runner.py`: the card is `running` while a stand-in consolidation runs and `completed` with its own duration after.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_pipeline_runner.py tests/test_server.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
```

Done when: during the consolidation of a web job, the card of the search that is running reads `running`, and each finished one shows its own run time.

Commit: `fix(web): the consolidation cards turn running and completed with their own search, not at the end of Step 1`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
