# T11 · Step 4: remove fake ADMET/QED/bioactivity values

Phase 2 · effort M · depends on: T01 · spec: C1.9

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

**T11 · Step 4: remove fake ADMET/QED/bioactivity values** — M · spec C1.9 · depends T01
Files: `src/funsuite_bgc_np/step4_bioactivity_properties.py:44-55,97-143,209-319,517-521`, `src/funsuite_bgc_np/prediction.py:24-31`, `src/funsuite_bgc_np/cli.py:1827`, `tests/test_step4.py`, `src/funsuite_bgc_np/server/job_manager.py:35-37`, `src/funsuite_bgc_np/server/pipeline_runner.py:472-485`, `web/src/pages/ProgressPage.tsx:193,201`, `docs/step_04_bioactivity_and_properties.md:40-46`, `README.md:433`.
Do: delete logP/QED/TPSA formulas, `MonomerFallback`, `ClassFallback`; physchem fields `null` unless computed by a real library (PIKAChU MW only, labelled `upstream:pikachu`); bioactivity scores removed or `heuristic_class_prior_*` with `method: funsuite-heuristic:class-prior`; `prediction.py` non-JSON branch raises; delete ADMET-AI/Deep-PK/Riedling tool cards; retract Wildman-Crippen/Ertl/QED claims.
Verify: `pytest tests/test_step4.py tests/test_server.py -q`; `npm --prefix web run build`; `grep -rni "admet\|deep-pk\|deeppk\|riedling" src/ web/src` → only T21-tracked doc strings.
Done when: no numeric step-4 value lacks an honest label.
Commit: `fix(step4): remove fabricated ADMET/QED values and phantom tool cards`

## Specification (from the audit report, Section C1.9)

**C1.9 ADMET-AI (+ Step 4 engine) — effort M.** `envs/admet_ai.yaml` with `python>=3.11`, `pip: admet-ai==2.0.1` (weights ship in the wheel; no download). `AdmetAiAdapter` writes a SMILES CSV and runs `admet_predict --data_path in.csv --save_path preds.csv --smiles_column smiles` in that env (or imports `ADMETModel` inside it); parse `preds.csv` columns (verified in `admet_ai/physchem.py`): `molecular_weight, logP, hydrogen_bond_acceptors, hydrogen_bond_donors, Lipinski` (count satisfied, 0–4), `QED, stereo_centers, tpsa, PAINS_alert, BRENK_alert, NIH_alert`; there is no rotatable-bonds column. BGCs without SMILES get **no** ADMET row. Delete the logP (:122), QED (:136-143), TPSA (:97-119) formulas, `MonomerFallback` (:209-243), `ClassFallback` (:245-286); relabel the five propensity scores (:288-319) `heuristic_class_prior_*` or remove them; delete `prediction.py:24,27-31` and make `cli.py:1827` raise; delete `ChempropBioactivityStrategy` and the `chemont`/`npclassifier` aliases (`classification_strategies.py:50-92`, `bioactivity_strategies.py:51-66`, `factory.py:152`, `config.yaml:142,151`); remove ADMET-AI/Deep-PK/Riedling from `job_manager.py:35-37`, `pipeline_runner.py:472-485`, `ProgressPage.tsx:193,201`; retract `docs/step_04:40-46`, `README.md:433`. Cite Swanson et al. 2024, Bioinformatics, DOI 10.1093/bioinformatics/btae416. **Unverified:** exact `admet_predict` flag spelling (run `--help` in the new env first).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
