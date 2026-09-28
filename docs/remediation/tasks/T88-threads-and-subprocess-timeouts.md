# T88 · Threads honoured; a timeout on every subprocess call

Phase 4 · effort M · depends on: — · spec: C4.4 (split from T62, 2026-09-28)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (measured 2026-09-28 at `cb5c3ea`)

- **Threads.** `workflow/scripts/strategies/mining_strategies.py:25` accepts `threads` and never uses it: the command at `:35-43` passes no cpus flag and ignores `output_dir`. `run_consolidation.py`, `run_structure_prediction.py`, `run_chemical_classification.py` and `run_bioactivity_prediction.py` never read `snakemake.threads`.
- **Timeouts.** An AST walk finds 63 subprocess call sites; 44 have no `timeout`. In `src/`, 28 of 47 `subprocess.run` calls, plus both `Popen` calls (`reporting.py:173`; `maspr.py:722` has its own startup deadline). In `workflow/scripts/`, all 14 (`adapters/base.py:123,132` and every strategy). A hung tool therefore hangs a CLI run, a web job or a Snakemake job forever. `config.yaml` has only tool-specific timeouts (`:253,281,307,311`).

## Task card

**T88 · Threads honoured; a timeout on every subprocess call** — M · spec C4.4
Files: `workflow/scripts/strategies/mining_strategies.py`, `workflow/scripts/run_{consolidation,structure_prediction,chemical_classification,bioactivity_prediction}.py`, `workflow/scripts/adapters/base.py`, `src/funsuite_bgc_np/reporting.py` (`run_command`), `config/config.yaml` + `config/README.md` (a `timeouts:` section: per tool, in minutes, with a generous default for long tools such as antiSMASH), `tests/test_workflow_patterns.py`, `tests/test_tools.py`.
Do: pass Snakemake's `threads` through to the tool's own CPU flag wherever one exists; route every `subprocess.run` / `Popen` in `workflow/scripts/` through `adapters/base.py` with a timeout from config; give every `src/` call site a timeout, through `reporting.run_command` where possible. A timeout fails loudly and names the tool and the config key. If the `src/` sites exceed the budget, do `workflow/scripts/` and `reporting.py` here and split the rest per module.
Verify: `python -m pytest tests/test_workflow_patterns.py tests/test_tools.py -q`; `python -m pytest -m "not integration" -q`; the AST count of subprocess calls without `timeout` is reported before and after; `snakemake -n --configfile .tests/integration/config/config.yaml`.
Commit: `fix(workflow): honour threads and time out every subprocess call`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
