# T85 · BGC-MAC / BGC-MAP in their own environment (subprocess driver)

Phase 3 · effort M · depends on: T43 · spec: every third-party tool in a dedicated env (split from branch `dedicated-tool-envs`)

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

Project rule (user, 2026-09-25): every third-party tool is installed in a dedicated conda
environment, never in the root `environment.yml`. Branch `dedicated-tool-envs` moved antiSMASH,
DIAMOND, BiG-SCAPE and f-BGM out of the root env: each has a `setup_envs.TOOL_ENVS` entry and a
`FUNSUITE_<TOOL>_ENV` variable (`src/funsuite_bgc_np/tool_envs.py`) through which the wrapper
launches the tool's binary or interpreter from any funsuite environment.

BGC-MAC / BGC-MAP (the upstream `EvoCatalysis/BGC_annotation` clone in
`third_party/bgc_annotation/`) could not follow in that branch: `BgcMacMapRunner`
(`src/funsuite_bgc_np/bgc_mac_map.py`) puts the clone on `sys.path` and imports its modules
in-process, and Step 2 (`step2_structure_predictor._bgc_map_runner`, in `funsuite-raichu`) and
Step 3 (`step3_chemical_classifier`, in the root env for the CLI and the web runner) call it
in-process. Its packages (the `ml` and `bgcmac` extras: torch, fair-esm, hydra-core,
rotary-embedding-torch, rdkit, tensorboard, gradnorm-pytorch) therefore stay in the root env and
in `workflow/envs/raichu.yaml`. The only subprocess path is `run_upstream_predict`
(`predict_new.py`, behind `--upstream-cli`).

## Task card

**T85 · Run BGC-MAC / BGC-MAP in `funsuite-bgc-mac-map` through a driver** — M · depends T43
Files: `src/funsuite_bgc_np/bgc_mac_map.py`, a new `src/funsuite_bgc_np/bgc_mac_map_driver.py`,
`src/funsuite_bgc_np/step2_structure_predictor.py` (`_bgc_map_runner`),
`src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/setup_envs.py`
(`TOOL_ENVS`), `src/funsuite_bgc_np/setup_tools.py` (`SetupStep("bgc_mac_map")`, health),
`environment.yml`, `workflow/envs/bgc_mac_map.yaml`, `workflow/envs/raichu.yaml`, `tests/`.

Do:
- Add `TOOL_ENVS["bgc_mac_map"]` (`workflow/envs/bgc_mac_map.yaml`, `funsuite-bgc-mac-map`,
  variable `FUNSUITE_BGC_MAC_MAP_ENV`) and `helpers=("bgc_mac_map",)` on its setup step.
- A driver (`python -m funsuite_bgc_np.bgc_mac_map_driver`, as `corefinder_driver`) that loads the
  ensembles and ESM-2 once and scores a whole batch (JSON in, JSON out), run with the interpreter
  of that env (`tool_envs.env_python`). Step 2 and Step 3 collect their inputs and call it once per
  sample instead of per BGC; the results they record stay identical (compare on the
  `tests/fixtures/bgc_mac/` region against the in-process runner before removing it).
- Probe the packages in that interpreter (`tool_envs.module_status`), as f-BGM does.
- Then drop the `bgcmac` extra and torch from `environment.yml` and `raichu.yaml` if nothing else
  there imports them.

Verify: `python -m pytest -m "not integration" -q`; the BGC-MAC fixture test through the driver
with `FUNSUITE_BGC_MAC_MAP_ENV` set; `funsuite classify results/GCA_014839625.1` from the root env
with the same `bgc_mac` values as before.

Done when: no BGC-MAC/BGC-MAP package is installed in the root env and Steps 2 and 3 run it from
`funsuite-bgc-mac-map`.

Commit: `refactor(bgc-mac-map): run BGC-MAC/BGC-MAP from its dedicated environment through a driver`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional
Commits message, and the status update in `docs/remediation/README.md`.
