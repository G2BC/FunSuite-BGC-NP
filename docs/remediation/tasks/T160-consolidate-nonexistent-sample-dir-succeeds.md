# T160 · `funsuite consolidate <a directory that does not exist>` creates it, reports "Consolidated 0 BGC(s) across 0 tool(s)" and exits 0 (found in T129)

Phase 4 · effort S (one check in one command, one test per command) · depends on: — · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: a missing input is a loud failure, never a silent empty result; anything marked *unverified* is measured, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, found while checking T129's mistyped-sample case)

From any directory, `funsuite consolidate /path/results/NC_0071991 --skip-bigscape --skip-mibig-blast --skip-corefinder` where `NC_0071991` is a mistyped sample name (the directory does not exist) prints `Consolidated 0 BGC(s) across 0 tool(s).`, `Run complete`, exits 0, and **makes** `/path/results/NC_0071991/consolidated/`. The same on the base commit before T129 (`e20238d`), so it predates the log-directory work. A user who mistypes a sample name gets a success and an empty directory instead of "no such sample directory". `funsuite classify` and `funsuite bioactivity` already refuse a missing input with exit 2 (T136); `funsuite structure` too. Not yet checked for `funsuite bigscape` and `funsuite mibig-blast` (their `--only` check names a missing directory, T133/T148, but a missing `input_path` itself was not tried).

## Task card

**T160 · A sample directory that does not exist is a usage error** — S · spec —

Files: `src/funsuite_bgc_np/cli.py` (the `consolidate`, `bigscape`, `mibig-blast` handlers: the check goes before the reporter, as `_only_argument` does), `tests/test_tools.py` (or `tests/test_log_directory.py`).

Do:
1. For each of `consolidate`, `bigscape`, `mibig-blast`: when `sample_dir` / `input_path` is not an existing directory, `parser.error(...)` (exit 2) naming the path, before the reporter, the pre-flight or any work, and make nothing. Try all three first and write down which ones really accept a missing directory.
2. A test per command that runs it on a missing directory and asserts the exit code 2, the message, and that the directory was not made.

Verify:

```bash
cd "$(mktemp -d)" && funsuite consolidate ./no-such-sample --skip-bigscape --skip-mibig-blast --skip-corefinder; echo "exit $?"; ls -A   # exit 2, nothing made
python -m pytest -m "not integration" -q
ruff check src workflow tests
```

Done when: the three commands refuse a missing sample directory with exit 2 and leave nothing behind, and the unit tier passes.

Commit: `fix(cli): consolidate, bigscape and mibig-blast refuse a sample directory that does not exist`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
