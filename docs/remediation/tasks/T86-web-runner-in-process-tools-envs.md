# T86 · Web runner: reach FunBGCeX, CoreFinder, RAIChU and ADMET-AI from the root environment

Phase 4 · effort M · depends on: T70, T85 · spec: every third-party tool in a dedicated env (found in T70, 2026-09-25)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field. Efforts: S < 1 day, M 1–3 days.

## Background

The web runner (`server/pipeline_runner.py`) runs every step in-process, in the environment `funsuite view`
runs in: the root environment. T70 made the two perl stacks of CASSIS and SMIPS reachable from there
(`FUNSUITE_CASSIS_ENV`, `FUNSUITE_SMIPS_ENV`); antiSMASH, DIAMOND, BiG-SCAPE, f-BGM, MEME, MASPR and the
starfish toolkit already were. Four tools still exist only in their own environment and are imported
in-process, so the root environment reports them not ready (`check_tool_health`, 2026-09-25, this host):

- `funbgcex` (Step 1, **selected by default in the launcher**): `funbgcex==1.0.1`, TensorFlow, `diamond`,
  `hmmscan`/`hmmfetch`/`hmmpress` only in `funsuite-funbgcex`. A default launch fails its Step 1 pre-flight.
- `corefinder` (Step 1, optional): only in `funsuite-corefinder` (transformers 4.41.2).
- `raichu` (Step 2, required by `required_tools_for_step(2)` with the default ensemble engine): only in
  `funsuite-raichu`. Every web job stops at the Step 2 pre-flight, after Step 1 completed.
- `admet_ai` (Step 4): only in `funsuite-admet-ai` (`admet_predict`, chemprop, lightning).

Seen live in T70: a SMIPS + CASSIS web job (no FunBGCeX) completed Step 1 and then failed at
"Tool 'raichu' failed pre-flight verification".

## Task card

**T86 · Web runner reaches the in-process tools through their environments** — M · depends T70, T85
Files: `src/funsuite_bgc_np/server/pipeline_runner.py`, `src/funsuite_bgc_np/setup_envs.py` / `tool_envs.py`
(the prefix of each named env: a variable, or `find_env_prefix`), `src/funsuite_bgc_np/setup_tools.py`
(`check_tool_health` of these tools through their env, as `check_tool_health_in_env` does at setup),
`tests/test_server.py`, `README.md` § "Isolated Tool Environments" and "Web platform",
`docs/step_01_bgc_mining.md`.
Do: run each of the four as the Snakemake adapters do, `funsuite <tool>` (`funbgcex`, `corefinder`,
`structure`, `bioactivity`) inside its named environment in a subprocess, reading the same output files;
the job's pre-flight verifies each tool inside that environment; no silent skip, and a tool whose
environment is missing fails the pre-flight with the `funsuite setup` hint. Share the driver with T85 if
T85 lands first.
Verify: `pytest tests/test_server.py -q`; launch `funsuite view --host 127.0.0.1` from the root env and
complete a default run (antiSMASH + FunBGCeX + icsbgc, Steps 1-4) on `data/genomes/NC_007199.1`.
Done when: a default web run completes Steps 1-4 from the root environment.
Commit: `feat(web): run FunBGCeX, CoreFinder, RAIChU and ADMET-AI from their environments`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
