# T44 · RAIChU: honest inputs, version pin

Phase 3 · effort M · depends on: T01 · spec: C3.4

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

**T44 · RAIChU: honest inputs, version pin** — M · spec C3.4 · depends T01
Files: `src/funsuite_bgc_np/step2_structure_predictor.py:70-82,1179-1192,1202,1228,1321-1325,1357-1381,1468-1475`, `pyproject.toml`, `workflow/envs/mamba_env.yaml:38`→`environment.yml`, `workflow/scripts/adapters/raichu.py`, `docs/step_02_structure_prediction.md:144`, `README.md:787`, `tests/test_step2.py`.
Do: pin `raichu==1.0.2`; keep RAIChU's `**Unknown**`/`WILDCARD` sentinels; no alanine/`MALONYL_COA` defaults; no synthetic TE; harvest KR/DH/ER; per-module `substrate_source`; raise on import failure; delete stub methods; delete or wire `RaichuAdapter`; fix acronym and tailoring claim.
Verify: `pytest tests/test_step2.py tests/test_ripp.py -q`.
Done when: every SMILES carries provenance for each substrate.
Commit: `fix(step2): stop defaulting substrates and injecting domains before RAIChU`

## Specification (from the audit report, Section C3.4)

- **C3.4 RAIChU inputs — effort M.** Pin `raichu==1.0.2` in `pyproject` and the env (1.0.3/1.0.4 need Python <3.10); stop overwriting `load_antismash_gbk`'s `**Unknown**`/`WILDCARD` sentinels; drop alanine/`MALONYL_COA` defaults (:1202,1228,1357,1369); stop injecting a synthetic TE (:1372-1381); harvest KR/DH/ER; record per-module `substrate_source`; raise loudly on import failure; retract the fabricated acronym (`docs/step_02:144`) and "simulates enzymatic tailoring" (`README.md:787`); delete or wire `RaichuAdapter`. Cite Terlouw et al. 2024, J Cheminform, DOI 10.1186/s13321-024-00898-x.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
