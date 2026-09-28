# T93 · Snakemake `onstart` gate: check the Step 2 tools with `funsuite-raichu`'s interpreter

Phase 4 · effort S · depends on: T87 · coordinate with T85 · spec: every third-party tool in a dedicated env (found in T87, 2026-09-28)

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

The `onstart:` block of `workflow/Snakefile` runs in the Snakemake driver, i.e. the root environment (`environment.yml`). It passes `step2_gate` (`required_tools_for_step(2, engine=...)`: `stachelhaus_nn`, `raichu`, `bgc_mac_map` for the default ensemble engine) to `preflight_check_tools`, which calls `ensure_tool_ready` in that process. RAIChU 1.0.2 exists only in `funsuite-raichu` / the `raichu.yaml` rule env (its `biopython==1.76` pin cannot join the root env), so on a root env built from `environment.yml` `check_tool_health("raichu")` reports "Missing Python package: raichu" and **every real `snakemake --use-conda` run that includes Step 2 aborts at `onstart`**, although the `step2_structure_prediction` rule itself runs in the raichu rule env. `snakemake -n` does not run `onstart`, so the CI dry run never sees it. Verified in T87 on 2026-09-28 (root env re-created from `environment.yml` that day): `preflight_check_tools(tools={"step2": required_tools_for_step(2)})` in the root env fails on `raichu`, also with `FUNSUITE_RAICHU_ENV` set; `check_tool_health` of the three tools inside `funsuite-raichu` is ready. `config/README.md` (environments paragraph) says "RAIChU's packages are verified inside its own env", which the code does not do. Earlier live Snakemake runs passed only because the old root env had drifted and carried raichu.

T87 added what the fix needs (`src/funsuite_bgc_np/setup_tools.py`): `FUNSUITE_RAICHU_ENV` (a `CondaEnvSpec.variable`, stored by `funsuite setup --tools raichu`), `step2_python()` (that env's interpreter, else this one), `raichu_env_hint()`, and `ensure_tools_ready_with(python, tools, hint=...)`, which evaluates `check_tool_health` of every tool in one probe run by that interpreter (`setup_envs.check_tools_health_with`). The web runner uses them for its Step 2 pre-flight.

## Task card

**T93 · Snakemake gate: Step 2 tools checked where Step 2 runs** — S · depends T87 · coordinate with T85
Files: `workflow/Snakefile` (the `onstart:` block, `step2_gate`), `tests/test_workflow_patterns.py` (or a unit test of the gate's helper), `config/README.md` (environments paragraph), `README.md` (§ Snakemake preflight / Isolated Tool Environments, if they describe the gate), `docs/step_02_structure_prediction.md` (§ Pre-flight: "the Snakemake pre-flight checks the composite `structure` entry").
Do:
- In `onstart`, verify `step2_gate` with `ensure_tools_ready_with(step2_python(), step2_gate, hint=raichu_env_hint())` instead of passing it to `preflight_check_tools`; Steps 1, 3 and 4 stay as they are. Without `FUNSUITE_RAICHU_ENV`, `step2_python()` is the running interpreter, so the gate behaves exactly as today (no silent skip).
- Keep `step2.engine` handling: `maspr` gates only `maspr` (its helper env is reached through `FUNSUITE_MASPR_ENV` from any interpreter).
- The gate checks the named env `funsuite-raichu`, while the rule runs in Snakemake's copy of `raichu.yaml`: both are built from the same spec by `funsuite setup` (phases 1 and 3), as for the tools T86 moved to variables. Say so in the docs.
- If T85 has landed, BGC-MAP runs in `funsuite-bgc-mac-map` through its driver; re-check which tools `required_tools_for_step(2)` returns then.
Verify: `uvx snakefmt==2.0.3 --check workflow Snakefile`; `snakemake -n --configfile .tests/integration/config/config.yaml`; `python -m pytest -m "not integration" -q`; a real `snakemake --use-conda` run (or at least its `onstart`) from the root environment with `FUNSUITE_RAICHU_ENV` set passes the Step 2 gate, and without it fails naming `FUNSUITE_RAICHU_ENV` and `funsuite setup --tools raichu`.
Done when: a real Snakemake run started from a root env built from `environment.yml` passes the `onstart` gate for Step 2.
Commit: `fix(workflow): check the Step 2 tools with the funsuite-raichu interpreter in the onstart gate`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
