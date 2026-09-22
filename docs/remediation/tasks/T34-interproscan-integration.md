# T34 · InterProScan integration

Phase 3 · effort M · depends on: T02,T06 · spec: C2.3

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

**T34 · InterProScan integration** — M · spec C2.3 · depends T02,T06
Files: `workflow/containers/interproscan.def` (new), `config/config.yaml` (`interproscan.executable`), `src/funsuite_bgc_np/setup_tools.py`, `docs/step_01_bgc_mining.md`, `README.md`.
Do: container or config-named executable (linux-64 only); preflight check; document DB download (size/runtime unverified).
Verify: `funsuite setup --check-only` shows interproscan status; `snakemake -n --use-apptainer`.
Done when: SMIPS has a real annotator to consume.
Commit: `feat(setup): add InterProScan container and preflight`

## Specification (from the audit report, Section C2.3)

- **C2.3 InterProScan — effort M (blocks C1.4).** bioconda `interproscan` 5.59_91.0 is linux-64 only: container or remote executor on this host; config key naming the executable (`smips.pl` resolves `which('interproscan')` or `-p`); preflight check. **Unverified:** member-DB download size/runtime.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
