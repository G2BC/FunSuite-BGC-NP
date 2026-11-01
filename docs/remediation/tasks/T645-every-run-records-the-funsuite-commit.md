# T645 · Every run records the FunSuite commit it ran (and whether the tree had uncommitted changes)

**Status:** todo (reproducibility; needed before the curated-Starship batch; proposed by Claude Science 2026-11-01 against `main` `2bfe90fe` (2026-11-01 04:26 CET))

**Feature:** run provenance (`final_output.py` `final_report`, `results_manifest.json`, `i_logs/run-*/initialization.log`, the summaries; CLI, Snakemake and web runner alike)

The outputs identify the code only as `funsuite_version 0.1.0` (`pyproject.toml`). That string has not changed across the 112 PRs merged since 2026-10-29, so a result cannot be traced to the code that made it. `git rev-parse HEAD` is used only for CASSIS (`cassis.py` lines 2045-2084, which already handles the Xcode `git` shim and timeouts).

## Evidence

- SSB000756.1 (run at `main` `2bfe90fe` (2026-11-01 04:26 CET)): `final_report` keys are `schema_version`, `layout_version`, `created`, `method`, `sample`, `step_status`, `files`. `genome_summary.tsv` has `funsuite_version = 0.1.0`. `initialization.log` records Python and platform only.
- No output of SSB000034.1 or SSB000756.1 contains a FunSuite commit.

## Task

1. A shared helper (moved out of `cassis.py`) returns `funsuite_commit` (40 hex), `funsuite_dirty` (true/false, with the count of modified tracked files) and `funsuite_version`. In a tree without git it returns `not_available`, with the reason. It never fails a run. If a build stamp exists (a file written at install), it is read first.
2. Record these fields in `results_manifest.json`, `final_report`, `genome_summary.tsv`, `starship_summary.tsv`, `README.txt`, each step's run record and the first lines of `initialization.log`. This applies on every path: CLI, Snakemake and the web runner.
3. A run with `funsuite_dirty = true` says so in one log line and in `README.txt`.
4. Tests (unit tier): a temporary git repo gives the commit and dirty flags; a git-less copy gives `not_available` with the reason. The report schema and `docs/data_dictionary.md` are updated.

## Files

`src/funsuite_bgc_np/cassis.py` (the helper moves), a new `src/funsuite_bgc_np/provenance.py` (or similar), `src/funsuite_bgc_np/final_output.py`, `src/funsuite_bgc_np/results_layout.py` (writes `results_manifest.json`), `src/funsuite_bgc_np/server/pipeline_runner.py`, `workflow/rules/common.smk`, `tests/`, `docs/data_dictionary.md`.

## Acceptance

`funsuite export` on a copy of `results/SSB000756.1` writes the commit of the checkout and the dirty flag into `final_report` and the summaries. A fresh web run of a small Step 0 input records them in `results_manifest.json` and `initialization.log`.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`.

## Outcome

(Written by the implementer: what was built, the tests, the live check on a copy, what was not done.)
