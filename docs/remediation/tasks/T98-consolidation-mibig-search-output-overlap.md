# T98 · Consolidation's MIBiG search writes into the `mibig_blast` rule's output (found in T73, handed over by T62)

Phase 4 · effort S · depends on: T73, T62 · spec: C3.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Problem (state at T62, 2026-09-28)

`ConsolidationEngine.consolidate_sample` (`src/funsuite_bgc_np/consolidation/etl.py:178-187`) runs its own MIBiG DIAMOND search and passes `output_dir=sample_dir / "mibig_blast"` to `annotate_raw_bgcs_with_mibig`, which writes `<sample>_mibig_blast.tsv` / `.json` there. That directory is the declared `directory()` output of the `mibig_blast` rule (`workflow/rules/step_01_bgc_mining.smk`), and `bgc_consolidation` depends on it when `mibig_blast` is in `tools.step1`, so the consolidation job overwrites files inside another rule's output. Seen live in T62: a `bgc_consolidation` run without the `mibig_blast` rule created `results/<sample>/mibig_blast/` itself.

What T62 already fixed: the search inside consolidation now takes the same E-value (`mibig_blast.evalue` → `run_consolidation.py --mibig-evalue` → `consolidate_sample(mibig_evalue=)`, CLI `funsuite consolidate --mibig-evalue`); before, it was fixed at 1e-5. What still differs between the two searches: the thread count (consolidation's `mibig_threads` default 4; the rule's `threads`), and the database directory reaches consolidation only through `FUNSUITE_MIBIG_DIR`, which the `onstart` block exports and a local job inherits (a cluster executor may not pass it on).

## Task card

Files: `src/funsuite_bgc_np/consolidation/etl.py`, `src/funsuite_bgc_np/mibig_blast.py` (only if the summary reader lives there), `workflow/rules/step_01_bgc_mining.smk`, `workflow/scripts/run_consolidation.py`, `src/funsuite_bgc_np/cli.py` (`consolidate` flags, if any change), `tests/test_mibig_blast.py`, `tests/test_workflow_patterns.py`, `docs/step_01_bgc_mining.md`, `config/README.md`.
Do: consolidation never writes into `results/<sample>/mibig_blast/`. Choose and document one: (a) when that summary exists and was made from the same raw predictions, database and E-value (record them in the summary), consolidation reads it instead of searching again; otherwise it searches and writes its summary under `consolidated/` (or a private directory); or (b) consolidation always writes its own summary elsewhere. Pass the database directory to the consolidation rule explicitly (a `mibig_db_dir` param from `mibig_blast.database_dir`), not only through the exported variable. Keep a MIBiG error fatal (T73).
Verify: `python -m pytest -m "not integration" -q`; a Snakemake run of `mibig_blast` then `bgc_consolidation` in a scratch `-d` leaves `results/<sample>/mibig_blast/` byte-identical after consolidation (`shasum` before/after); `funsuite consolidate` on a sample without that directory does not create it.
Commit: `fix(consolidation): keep the MIBiG search out of the mibig_blast rule's output`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
