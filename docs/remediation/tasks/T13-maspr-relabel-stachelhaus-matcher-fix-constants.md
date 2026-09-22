# T13 · MASPR: relabel Stachelhaus matcher

Phase 2 · effort M · depends on: T01 · spec: C1.6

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

**T13 · MASPR: relabel Stachelhaus matcher** — M · spec C1.6 · depends T01
Files: `src/funsuite_bgc_np/step2_structure_predictor.py:420-606,661-760,1034-1080,1876-1890`, `tests/test_step2.py:327-370,693-706`, `docs/step_02_structure_prediction.md:138-141`, `README.md:784`, `src/funsuite_bgc_np/setup_tools.py:380-390`.
Do: rename `MasprDeepLearningEngine` → `StachelhausNearestNeighbour`, `tool="Stachelhaus-NN"`, `method: funsuite-heuristic:stachelhaus-nn`; delete the dead ESM-2 loader; `is_available()` checks the reference TSV; remove the antiSMASH-consensus override at 1.0 and the "antiSMASH+MASPR" co-credit; replace the 0.90 Malonyl-CoA default with `null` + `not_computed`; output file `stachelhaus_nn_predictions.tsv`; validate 21 fields per TSV row and drop the truncated row; docs say 891 records.
Verify: `pytest tests/test_step2.py -q`; `grep -rn "MASPR" src/ docs/ README.md` → none except T37 placeholder note.
Done when: nothing in outputs or docs claims MASPR ran.
Commit: `fix(step2): relabel the Stachelhaus matcher; stop attributing results to MASPR`

## Specification (from the audit report, Section C1.6)

**C1.6 MASPR — effort L.** `envs/maspr.yaml` + `bootstrap_tool('maspr')`: clone github.com/abhinadduri/MASPR at a pinned SHA (no releases) into `third_party/maspr`, `pip install -r requirements.txt`; `maspr_model.pt` (6,176,124 B) and both `aden_predict` binaries ship in the tree; ESM-2 650M must be prefetched. Wrapper `adapters/maspr.py`: run `maspr_server.py` (FastAPI) in the maspr env and `POST /predict {"sequence","k"}` per gene → `{"predictions": [[label,…],…]}` (`maspr_server.py:155-167`); map labels to SMILES via upstream `substrate_smiles.py`. Do not parse `process_adomain.py` stdout. Delete `MasprDeepLearningEngine` (`step2:420-606`) and the dead ESM-2 loader, or rename to `StachelhausNearestNeighbour` with `tool="Stachelhaus-NN"`; never co-credit "antiSMASH+MASPR" (:1071/1075); fix the 0.90 Malonyl-CoA/`antiSMASH_PKSPredictor` invention (:1034-1040) and the 1.0 ensemble constant (:1070-1071); fix `docs/step_02:138-141`, `tests/test_step2.py:696-706`; drop or fully re-vendor the truncated TSV. Cite Adduri et al. 2025, bioRxiv 10.1101/2025.01.13.632878. **Unverified:** darwin/CPU end-to-end run of `maspr_server.py`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
