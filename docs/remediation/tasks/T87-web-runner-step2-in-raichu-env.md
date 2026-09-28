# T87 · Web runner: run Step 2 inside `funsuite-raichu`

Phase 4 · effort M · depends on: T70 · coordinate with T85 · spec: every third-party tool in a dedicated env (split from T86, 2026-09-28)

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

The web runner (`server/pipeline_runner.py`) runs every step in the environment `funsuite view` runs in: the root environment. Step 2 imports RAIChU in-process (`step2_structure_predictor.py:1770-1777`), and RAIChU 1.0.2 exists only in `funsuite-raichu` (`workflow/envs/raichu.yaml`: its `biopython==1.76` pin conflicts with antiSMASH's, so it cannot join the root env). `required_tools_for_step(2)` is `stachelhaus_nn`, `raichu` and `bgc_mac_map`. In the root env only `raichu` fails, so **every web job stops at the Step 2 pre-flight after Step 1 completed** (seen live in T70: "Tool 'raichu' failed pre-flight verification").

`.claude/rules/backend.md`: a tool imported in-process runs inside its env (`SetupStep.env`). The Snakemake rule already does this: `step2_structure_prediction` runs in `raichu.yaml`, and its strategy (`workflow/scripts/strategies/structure_strategies.py`) calls `funsuite structure`. The web runner calls `Step2StructurePredictor().process_sample(...)` directly (`pipeline_runner.py:612-632`).

## Task card

**T87 · Web runner: Step 2 inside `funsuite-raichu`** — M · depends T70 · coordinate with T85
Files: `src/funsuite_bgc_np/server/pipeline_runner.py` (Step 2 block `:612-640`; `_preflight` `:337-354`), `src/funsuite_bgc_np/setup_envs.py` (`variable="FUNSUITE_RAICHU_ENV"` on the `raichu` spec, `:174`), `src/funsuite_bgc_np/tool_envs.py` (only if a helper is missing), `src/funsuite_bgc_np/setup_tools.py` (a pre-flight for Step 2 run inside that env, as `check_tool_health_in_env` / `verify_tool` do at setup), `tests/test_pipeline_runner.py`, `tests/test_server.py`, `README.md` § "Web platform" and "Isolated Tool Environments", `docs/step_02_structure_prediction.md`.
Do:
- Run Step 2 as `funsuite structure <sample> ...` with the interpreter of `funsuite-raichu` (`tool_envs.env_python`, found through `FUNSUITE_RAICHU_ENV`), with the same arguments the web runner passes today (`skip_raichu=False`, `skip_bgc_map=False`, `skip_ripp=False`, the antiSMASH dir, the SVG dir), and read the files it writes: `structures/step2_predictions.json` and the TSV. Stream its log lines into the job log as the other steps do.
- The job's Step 2 pre-flight verifies `required_tools_for_step(2)` inside that env, not in the root env. A missing env fails the pre-flight with the `funsuite setup` hint; no silent skip.
- Keep the stage-card status updates (`tractability`, the matcher, `ripp`, `raichu`, `bgcmap`) truthful: derive them from the report the subprocess writes, not from assumptions.
- BGC-MAP runs wherever Step 2 runs. If T85 has landed, it reaches `funsuite-bgc-mac-map` through its driver from inside `funsuite-raichu`; if not, `raichu.yaml` still carries `bgcmac`. Either way this card does not change BGC-MAP.
Verify: `python -m pytest tests/test_pipeline_runner.py tests/test_server.py -q`; `python -m pytest -m "not integration" -q`; rerun `funsuite setup --tools raichu` to store the variable; launch `funsuite view --host 127.0.0.1 --port 8080 --no-browser` from the root env and complete Steps 1-4 of a run on `data/genomes/NC_007199.1` (with T86, a default run; without it, a run without FunBGCeX and without ADMET-AI).
Done when: a web job passes the Step 2 pre-flight and completes Step 2 from the root env, with the same `step2_predictions.json` as `conda run -n funsuite-raichu funsuite structure` on the same sample.
Commit: `feat(web): run Step 2 inside the funsuite-raichu environment`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
