# T86 · Reach FunBGCeX, CoreFinder and ADMET-AI from any environment (`FUNSUITE_<TOOL>_ENV`)

Phase 4 · effort M · depends on: T70 (do T74 first) · spec: every third-party tool in a dedicated env (found in T70, 2026-09-25; narrowed 2026-09-28, RAIChU split to T87)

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

## Review (2026-09-28, `origin/main` `cb5c3ea`): narrowed; RAIChU split to T87

Nothing is done. The original card ran all four tools as `funsuite <tool>` subprocesses in their envs. How the web runner invokes them today makes that heavier than needed:
- **funbgcex** runs through `discover_bgcs` (`pipeline_runner.py:495-510`) → `run_funbgcex`, already a **subprocess** of the current interpreter (`[sys.executable, "-m", "funsuite_bgc_np.funbgcex_launcher"]`, `funbgcex.py:94-95,371-421`). Its checks look in the current interpreter (`funbgcex.py:172-201`: `shutil.which`, `find_spec`).
- **corefinder** runs inside consolidation (`etl.py:330` → `:564-`) → `annotate_with_corefinder`, already a **subprocess** (`sys.executable -m funsuite_bgc_np.corefinder_driver`, `corefinder.py:720-751`). It is not a separate web step, so running `funsuite corefinder` apart would mean splitting consolidation.
- **admet_ai**: Step 4 runs in-process (`pipeline_runner.py:700-705`), and `run_admet_predict` launches `shutil.which("admet_predict")` as a **subprocess** (`admet_ai.py:304-310`). Its package check runs in the current interpreter (`setup_tools.py` ≈`:783-797`).
- **raichu** is the only real in-process import (`step2_structure_predictor.py:1770-1777`). It moves to **T87**.

All three subprocess tools can take the rule `.claude/rules/backend.md` already states for launch-only wrappers: reach the tool through `FUNSUITE_<TOOL>_ENV` (`tool_envs.py`, strict when set). Their `TOOL_ENVS` entries exist (`setup_envs.py:172-175`) but have no `variable`. This also fixes `funsuite mine` and `funsuite bioactivity` from the root env. The helpers exist: `tool_envs.env_python` / `env_bin_dir` / `module_status` / `distribution_version` / `tool_subprocess_env` (`tool_envs.py:44-133`), `setup_envs.check_tool_health_in_env` (`:573-608`), `setup_tools.verify_tool` (`:1157-1176`).

T85 is not a dependency: none of the three needs it.

## Task card

**T86 · FunBGCeX, CoreFinder and ADMET-AI through `FUNSUITE_<TOOL>_ENV`** — M · depends T70; after T74
Files: `src/funsuite_bgc_np/setup_envs.py` (`variable=` on the `funbgcex`, `corefinder` and `admet_ai` specs: `FUNSUITE_FUNBGCEX_ENV`, `FUNSUITE_COREFINDER_ENV`, `FUNSUITE_ADMET_AI_ENV`), `src/funsuite_bgc_np/funbgcex.py` (launcher interpreter and the `diamond`/`hmmscan`/`hmmfetch`/`hmmpress` lookup from that env), `src/funsuite_bgc_np/corefinder.py` (driver interpreter), `src/funsuite_bgc_np/admet_ai.py` (`admet_predict` from that env's `bin/`), `src/funsuite_bgc_np/setup_tools.py` (the three health branches probe that env with `module_status` / `distribution_version`; `SetupStep` `env=` → `helpers=` where the tool no longer needs to run inside it), `tests/test_funbgcex.py`, `tests/test_corefinder.py`, `tests/test_step4.py` / `tests/test_setup.py`, `README.md` § "Isolated Tool Environments" and "Web platform", `docs/step_01_bgc_mining.md`.
Do: follow the bigscape/fbgm pattern (strict when the variable is set; the same lookup inside the tool's own env, where Snakemake runs the rule). A missing env fails the pre-flight with the `funsuite setup` hint; no silent skip. The job pre-flight (`pipeline_runner.py:337-354`) needs no change if `check_tool_health` becomes env-aware for these three. Update the `CLAUDE.md` Layout sentence that lists the `FUNSUITE_*_ENV` variables.
Verify: `python -m pytest tests/test_funbgcex.py tests/test_corefinder.py tests/test_step4.py tests/test_setup.py tests/test_server.py -q`; `python -m pytest -m "not integration" -q`; rerun `funsuite setup --tools funbgcex,corefinder,admet_ai` to store the variables, then from the root env `funsuite setup --check-only` reports the three ready and `funsuite funbgcex data/genomes/NC_007194.1 --output-dir results` runs (T47: 7 BGCs in ~48 s); launch `funsuite view --host 127.0.0.1 --port 8080 --no-browser` from the root env and complete Step 1 of a default run (antiSMASH + FunBGCeX + icsbgc) on `data/genomes/NC_007199.1`. Steps 2-4 of that run need T87.
Done when: FunBGCeX, CoreFinder and ADMET-AI pass their pre-flight and run from the root env, the web runner included.
Commit: `feat(envs): reach FunBGCeX, CoreFinder and ADMET-AI through FUNSUITE_<TOOL>_ENV`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
