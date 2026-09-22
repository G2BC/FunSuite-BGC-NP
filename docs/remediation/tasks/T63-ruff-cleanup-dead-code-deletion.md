# T63 · ruff cleanup + dead code

Phase 4 · effort S · depends on: T05 · spec: C4.4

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

## Task card

**T63 · ruff cleanup + dead code** — S · spec C4.4 · depends T05
Files: per `ruff check --select F,E9,B,PLE,S602,S603,S605,S607 src workflow`; `src/funsuite_bgc_np/consolidation/etl.py` (`from typing import Any`), `src/funsuite_bgc_np/consolidator.py` (delete), `scripts/run_step1_etl.py` (delete + README refs :81,394,397), `nrpys` gitlink (remove), `workflow/scripts/strategies/mining_strategies.py` (delete unused strategies or wire them).
Verify: `ruff check src workflow tests` clean; `pytest tests -q`.
Commit: `chore: remove dead modules and fix lint errors`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `toucan.py:694` and `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
