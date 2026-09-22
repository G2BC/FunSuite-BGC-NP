# T42 · CoreFinder: pin, loud failures, prefetch

Phase 3 · effort M · depends on: T02,T15 · spec: C3.1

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

**T42 · CoreFinder: pin, loud failures, prefetch** — M · spec C3.1 · depends T02,T15
Files: `workflow/envs/corefinder.yaml`, `pyproject.toml` (extra), `src/funsuite_bgc_np/corefinder.py:105-120,443-450,469`, `src/funsuite_bgc_np/consolidation/etl.py:547-552`, `src/funsuite_bgc_np/setup_tools.py:114`, `src/funsuite_bgc_np/server/pipeline_runner.py:365`, `tests/test_corefinder.py`.
Do: `transformers<5` (upstream 4.41.2), `biopython==1.83`, pandas; assert `unexpected_keys == []` at load, else raise; setup prefetch `facebook/esm2_t33_650M_UR50D` into `HF_HOME=third_party/corefinder/huggingface`; narrow the `except`; pickle mismatch raises; document the 128-position cap; replace the in-place `annotate.py` patch with a kwarg; remove the `corefinder_tokens.tsv` phantom; `method: upstream:bgc-finder@<sha>`.
Verify: `pytest tests/test_corefinder.py -q`; in the corefinder env, load the checkpoint and print `unexpected_keys` (must be empty).
Done when: the executed network equals the published checkpoint.
Commit: `fix(corefinder): pin transformers, fail loudly on checkpoint mismatch`

## Specification (from the audit report, Section C3.1)

- **C3.1 CoreFinder — effort M.** Pin `transformers<5` (upstream 4.41.2), `biopython==1.83`, pandas in `envs/corefinder.yaml` and `pyproject`; assert `unexpected_keys == []` at load and fail loudly; prefetch `facebook/esm2_t33_650M_UR50D` at setup into `HF_HOME=third_party/corefinder/huggingface`; narrow `etl.py:547` `except Exception` and record a `failed` status; make the pickle read (`corefinder.py:443-450`) raise instead of `product='Unknown'`; enforce `len(gene_function)+1 == len(gene_name)` (:469) instead of padding; document the 128-position input cap; replace the in-place patch of `third_party annotate.py` (:105-120) with a runtime kwarg; fix `pipeline_runner.py:365` `corefinder_tokens.tsv` phantom. Depends on C1.10(2) so it embeds real translations. Cite Kang et al. 2025, bioRxiv 10.1101/2025.04.29.651206 v2. **Unverified:** whether pinning restores published numbers (no golden fixture).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
