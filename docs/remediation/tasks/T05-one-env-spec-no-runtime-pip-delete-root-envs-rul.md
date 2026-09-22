# T05 · One env spec; no runtime pip; delete legacy copies

Phase 1 · effort M · depends on: T04 · spec: C0.4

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

**T05 · One env spec; no runtime pip; delete legacy copies** — M · spec C0.4 · depends T04
Files: `environment.yml`, `workflow/envs/mamba_env.yaml`, `src/funsuite_bgc_np/setup_tools.py:38-74,548`, `src/funsuite_bgc_np/mining.py:34-74`, root `envs/` (delete), root `rules/` (delete), `pyproject.toml:58`, `README.md:201,236-259,832`, `config/README.md`.
Do: keep `environment.yml` only (pins: `python>=3.11`, `antismash=8.0.4`, `biopython=1.81`, `pyhmmer>=0.12`, `bigscape=2.0.3`; no unpinned tensorflow); raichu/funbgcex/admet-ai/corefinder live only in their own envs; delete `install_missing_packages` and `ensure_nrpys_ready` runtime pip (setup-only, pinned); delete root `envs/`, `rules/`; fix README/pyproject references.
Verify: `conda env create -n funsuite-test-root -f environment.yml` solves (then remove); `pytest tests/test_tools.py tests/test_mining.py -q`; `grep -rn "pip install" src/` returns only setup-time code.
Done when: no code path pip-installs at runtime and one root env spec exists.
Commit: `build(env): single pinned environment spec, remove runtime pip and legacy env/rule copies`

## Specification (from the audit report, Section C0.4)

- **C0.4 One environment spec.** Resolve `environment.yml` vs `mamba_env.yaml` (same name, conflicting pins): keep one, pin `antismash=8.0.4`, `python>=3.11`, `biopython=1.81`, `pyhmmer>=0.12`, `bigscape=2.0.3`; move raichu, funbgcex, admet-ai, corefinder into their own envs (their biopython/python pins are mutually exclusive: raichu 1.0.2 == 1.76, funbgcex ≥ 1.85, antismash == 1.81). Delete `install_missing_packages` runtime pip (`setup_tools.py:38-74`) and `ensure_nrpys_ready` runtime pip (`mining.py:34-74`); setup-only, pinned, with hashes. Delete root `envs/` and root `rules/`; fix `README.md:201,236-259,832`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
