# T60 · Test infrastructure

Phase 4 · effort M · depends on: — · spec: C4.1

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

**T60 · Test infrastructure** — M · spec C4.1
Files: `tests/conftest.py` (new), `pyproject.toml` (`[tool.pytest.ini_options]`, markers), `.tests/integration/config/samples.tsv` (`git add -f`), `.github/workflows/ci.yml` (new), `tests/fixtures/README.md`.
Do: markers `unit`/`heuristic`/`integration`; skip-guards become explicit `integration` marks; CI runs pytest, ruff, snakefmt, `snakemake -n`, `npm test`, `npm run build`.
Verify: `pytest -m "not integration" -q`; CI config lints (`act` optional).
Commit: `test: add conftest, markers, tracked sample sheet and CI`

## Specification (from the audit report, Section C4.1)

- **C4.1 Tests.** Add `conftest.py` + markers (`unit`, `heuristic`, `integration`); commit one small real output per wrapped tool (antiSMASH JSON + region.gbk, BiG-SCAPE `.db`, f-BGM `putative_BGC.csv`, FunBGCeX `allBGCs.csv`, starfish `.elements.*`, CASSIS `_all_predictions.csv`, SMIPS `.anchor_genes.csv`; `git add -f` for ignored extensions) and bind parser tests to them; for every wrapper assert the real command line via a `subprocess.run` mock (including `-m big_scape cluster`, and the `reporter.run_command` path); delete every test that asserts fabricated behaviour (listed in B6); `git add -f .tests/integration/config/samples.tsv`; add a minimal CI (pytest, ruff, snakefmt, `snakemake -n`, `npm test`, `npm run build`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
