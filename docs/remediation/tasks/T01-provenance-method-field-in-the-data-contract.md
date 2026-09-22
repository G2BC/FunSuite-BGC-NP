# T01 · Provenance/`method` field

Phase 1 · effort S · depends on: — · spec: C0.1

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

**T01 · Provenance/`method` field** — S · spec C0.1
Files: `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `src/funsuite_bgc_np/consolidation/parsers/base.py`.
Do: add optional `method: str | None` to `ConsolidatedBGC`, `MibigHit`, `ToolEvidence`/`RawBGC`, step-2/3/4 records; vocabulary `upstream:<tool>@<version>` | `funsuite-heuristic:<name>` | `not_computed`; `to_evidence()` copies it; update the three schema copies and the ingestion test together.
Verify: `pytest tests/test_consolidation.py tests/test_consolidator.py -q`; `npm --prefix web test`; `npm --prefix web run build`.
Done when: all four places agree and existing outputs still load (field optional).
Commit: `feat(models): add method/provenance field across the data contract`

## Specification (from the audit report, Section C0.1)

- **C0.1 Provenance field.** Add `method` / `provenance` to `ConsolidatedBGC`, `MibigHit`, step-2/3/4 records (`consolidation/models.py` → `web/src/types/bgc.ts` → `docs/data_dictionary.md` → `web/src/tests/dataIngestion.test.mjs`, changed together). Values: `upstream:<tool>@<version>` or `funsuite-heuristic:<name>`. Every relabel in C1–C3 writes into this field.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
