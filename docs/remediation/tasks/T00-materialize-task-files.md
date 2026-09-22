# T00 · Materialize task files

Phase 0 · effort S · depends on: — · spec: D0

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

**T00 · Materialize task files** — S · spec D0
Files: `docs/remediation/README.md` (new), `docs/remediation/tasks/T*.md` (new, one per card below), `README.md` (one link line).
Do: create the index with the D1 table plus a status column; for each card write `docs/remediation/tasks/<ID>-<slug>.md` containing: the D0 protocol (short), the card verbatim, and the matching Section C paragraph(s) copied in full (so the task file is self-sufficient). Keep each file under ~4 KB except T30/T32/T35/T37/T41 (may reach ~6 KB).
Verify: `ls docs/remediation/tasks | wc -l` = number of cards; every file names its spec paragraph; `npm --prefix web run build` unaffected.
Done when: a fresh session can execute any task from its file alone.
Commit: `docs(remediation): add context-independent remediation task cards`

## Specification (from the audit report, Section D0)

See the protocol above; this task has no separate specification.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
