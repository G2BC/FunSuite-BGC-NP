# T65 · Licensing

Phase 4 · effort S · depends on: — · spec: C4.5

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

**T65 · Licensing** — S · spec C4.5
Files: `LICENSE` (new), `NOTICE` (new), `pyproject.toml:12`, `src/funsuite_bgc_np/data/README.md` (new: source, commit, sha256, licence per file), `README.md`.
Do: choose the package licence compatible with shipped AGPL-3.0 starfish DBs and the GPL-3.0 SMIPS table, or fetch those at setup instead of shipping them; attribute every bundled file.
Verify: `python -m build` includes LICENSE/NOTICE; `git ls-files src/funsuite_bgc_np/data` all listed in the data README.
Commit: `chore(license): add LICENSE and NOTICE; document bundled data provenance`

## Specification (from the audit report, Section C4.5)

- **C4.5 Licensing.** Add `LICENSE` + `NOTICE`; either drop AGPL-3.0 starfish DBs and the GPL-3.0 SMIPS table from the wheel (fetch at setup) or change the package licence; record source, commit and licence for every file under `data/`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
