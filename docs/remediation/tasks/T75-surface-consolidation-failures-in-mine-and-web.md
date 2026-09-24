# T75 · Surface consolidation failures in `discover_bgcs` and the web runner (split from T48)

Phase 3 · effort S · depends on: T48 · spec: C3.7

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Context (found during T48)

Since T48, `ConsolidationEngine.consolidate_sample` lets a BiG-SCAPE failure propagate (no GCFs are written silently), and `funsuite consolidate` and the Snakemake `bgc_consolidation` rule fail with it. Two layers above still hide it:

- `mining.discover_bgcs(consolidate=True)` wraps `consolidate_sample` in `except (RuntimeError, ValueError, KeyError, OSError)` and only calls `reporter.warn("Consolidation failed ...")` (`src/funsuite_bgc_np/mining.py`, the `if consolidate:` block at the end). `funsuite mine` / `mine-consolidate` and the web worker call it this way, so a failed consolidation (BiG-SCAPE, MIBiG, parser errors) ends as a warning.
- The web worker (`run_pipeline_worker` in `src/funsuite_bgc_np/server/pipeline_runner.py`) then looks for `fungi_bgc_consolidated.json` in the sample directory, in other name variants, and finally takes the newest `results/*/consolidated/fungi_bgc_consolidated.json` of **any** sample. A stale dataset from an earlier run, or another sample's, can be carried into Steps 2–4 while the job reports success.

## Task card

**T75 · Surface consolidation failures** — S · spec C3.7 · depends T48
Files: `src/funsuite_bgc_np/mining.py` (the `if consolidate:` block of `discover_bgcs`), `src/funsuite_bgc_np/server/pipeline_runner.py` (consolidated-JSON lookup after Step 1 in `run_pipeline_worker`), `tests/test_mining.py`, `tests/test_server.py` (or a new `tests/test_pipeline_runner.py`), `README.md` / `docs/step_01_bgc_mining.md` (failure behaviour).
Do: after reporting, re-raise the consolidation error from `discover_bgcs` (or collect per-genome failures and raise at the end with all messages); in the web worker, accept only the JSON this job's consolidation wrote (the job's sample directory, written after the job started) and drop the cross-sample `fresh_matches` fallback; the job fails with the consolidation's message.
Verify: `pytest tests/test_mining.py tests/test_server.py tests/test_bigscape.py -q`; a test where `consolidate_sample` raises makes `discover_bgcs` raise and the web job end `failed`, also when an older consolidated JSON exists.
Commit: `fix(consolidation): surface consolidation failures in mine and the web runner`
