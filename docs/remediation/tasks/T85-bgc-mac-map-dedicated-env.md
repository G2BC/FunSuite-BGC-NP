# T85 · BGC-MAC / BGC-MAP in their own environment (subprocess driver)

Phase 3 · effort M · depends on: T43 · reviewed 2026-09-28 · spec: every third-party tool in a dedicated env (split from branch `dedicated-tool-envs`)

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

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Still open. `workflow/envs/bgc_mac_map.yaml` already exists (env `funsuite-bgc-mac-map`, `-e ../..[ml,bgcmac]`) as the Step 3 rule env (`step_03_chemical_classification.smk:15`), but there is no `TOOL_ENVS["bgc_mac_map"]` (`setup_envs.py:123-176`). `SetupStep("bgc_mac_map", rule_envs=("raichu.yaml","bgc_mac_map.yaml"))` (`setup_tools.py:203`) has neither `env` nor `helpers`. The package probe `check_bgc_annotation_assets` uses the in-process `find_spec` (`bgc_mac_map.py:260-280`). The in-process call sites are `step2_structure_predictor.py:2853-2865` and `step3_chemical_classifier.py:411-417`. The torch stack is still in `environment.yml` (`pytorch>=2.0`, `-e .[ml,bgcmac,structure,dev]`) and `raichu.yaml` (`pytorch>=2.0`, `[ml,structure,bgcmac]`).

Added by the review:
- **rdkit (from T52, closed).** rdkit reaches the root env only through the `bgcmac` extra. ClassyFire runs in-process in Step 3 from the root env (CLI and web runner) and needs it for InChIKeys (`classyfire.py:617-623,1041-1049`). Dropping `bgcmac` from `environment.yml` would break its pre-flight. rdkit is a library FunSuite's own code calls, not a wrapped tool, so it is declared directly in `environment.yml` (conda-forge `rdkit`, as `classyfire.yaml` does; **decided by the user on 2026-09-28**), and the hints at `classyfire.py:1046-1048` and `setup_tools.py:959` ("bgcmac extra") are updated to name `environment.yml`.
- **The `ml` extra stays:** `fbgm.yaml` installs `[ml,web]`. Only `bgcmac` and `pytorch` leave.
- **Web runner Step 3 belongs to this card, not T86.** `pipeline_runner.py:665-670` reaches BGC-MAC through `Step3ChemicalClassifier`, so the driver covers it once `FUNSUITE_BGC_MAC_MAP_ENV` is stored in the root env and in `funsuite-raichu` (`CondaEnvSpec.variable`, stored by `funsuite setup` in every funsuite env).
- **Templates.** `corefinder_driver` is only a partial model: it runs with `sys.executable`, once per GenBank (`corefinder.py:720-751`). For `env_python` + `module_status`, copy `fbgm.py:120-124,250-255`, `bigscape.py:109` or `maspr.py:192,384`. `run_upstream_predict` is at `bgc_mac_map.py:559`.
- **Coordinate with T87** (web runner Step 2 in `funsuite-raichu`): BGC-MAP runs wherever Step 2 runs.
- Docs: `README.md:372` (the T85 mention), the `bgcmac` comment in `pyproject.toml`, the `environment.yml` header, the `CLAUDE.md` Layout line ("BGC-MAC/MAP is still imported in-process, T85").

## Task card

**T85 · Run BGC-MAC / BGC-MAP in `funsuite-bgc-mac-map` through a driver** — M · depends T43
Files: `src/funsuite_bgc_np/bgc_mac_map.py`, a new `src/funsuite_bgc_np/bgc_mac_map_driver.py`,
`src/funsuite_bgc_np/step2_structure_predictor.py` (`_bgc_map_runner`),
`src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/setup_envs.py`
(`TOOL_ENVS`), `src/funsuite_bgc_np/setup_tools.py` (`SetupStep("bgc_mac_map")`, health),
`environment.yml`, `workflow/envs/bgc_mac_map.yaml`, `workflow/envs/raichu.yaml`, `src/funsuite_bgc_np/classyfire.py` (hint text only), `tests/`, `README.md`.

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
- Add conda-forge `rdkit` to `environment.yml` (decided 2026-09-28) before dropping `bgcmac` there, so ClassyFire keeps it in the root env.

Verify: `python -m pytest -m "not integration" -q`; the BGC-MAC fixture test through the driver
with `FUNSUITE_BGC_MAC_MAP_ENV` set; `funsuite classify results/GCA_014839625.1` from the root env
with the same `bgc_mac` values as before; `funsuite setup --check-only` from the root env reports `classyfire` ready after `bgcmac` is gone.

Done when: no BGC-MAC/BGC-MAP package is installed in the root env and Steps 2 and 3 run it from
`funsuite-bgc-mac-map`.

Commit: `refactor(bgc-mac-map): run BGC-MAC/BGC-MAP from its dedicated environment through a driver`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional
Commits message, and the status update in `docs/remediation/README.md`.
