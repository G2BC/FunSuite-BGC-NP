# T43 · BGC-MAC/MAP: upstream featurisation

Phase 3 · effort M · depends on: T02 · spec: C3.3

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

**T43 · BGC-MAC/MAP: upstream featurisation** — M · spec C3.3 · depends T02
Files: `src/funsuite_bgc_np/bgc_mac_map.py:15,172-178,299-373,380-428,496-510,704-713,780-795`, `workflow/scripts/adapters/bgc_mac_map.py` (new), `workflow/scripts/factory.py`, `workflow/envs/bgc_mac_map.yaml` (+rdkit), `src/funsuite_bgc_np/step3_chemical_classifier.py:345-353,385-386`, `src/funsuite_bgc_np/step2_structure_predictor.py:1765-1789`, `tests/test_bgc_mac_map.py:71-95,97-134`, `tests/fixtures/bgc_mac/*`.
Do: bootstrap also fetches `esm2_t33_650M_UR50D-contact-regression.pt` and verifies md5s; delete `extract_bgc_sequences`; sequences from the clone's `Bgc(gbk, database='new').get_enzyme_list()`; remove `strict=False` and the blanket `except`; `None` instead of `Other`/0.0; warnings recorded in report metadata; `method: upstream:bgc-mac@zenodo-20688675`.
Verify: `pytest tests/test_bgc_mac_map.py -q`; compare one prediction against `experiment/predict_new.py` output on the same GBK (subprocess ground truth).
Done when: FunSuite's probabilities equal upstream's for the same input.
Commit: `fix(bgc-mac-map): use upstream featurisation and strict checkpoint loading`

## Specification (from the audit report, Section C3.3)

- **C3.3 BGC-MAC / BGC-MAP — effort M.** Bootstrap must also fetch `esm2_t33_650M_UR50D-contact-regression.pt`; verify checkpoint md5s. Delete `extract_bgc_sequences` (:394-428) and its test; derive sequences from the clone's own `Bgc(gbk, database='new').get_enzyme_list()` so featurisation is upstream's; remove `strict=False` (:508) and the blanket `except` (:500); return `None` instead of `Other`/0.0 (:704-713) and `match_score 0.0` (:780-795); turn the debug-level skips in `step3:345-353,385-386` and `step2:1765-1789` into recorded warnings; add `BgcMacMapAdapter`; keep a `predict_new.py` subprocess mode as ground truth (parse `MAC_<stem>_<ts>.csv` with columns `NRP, Other, Polyketdie` [upstream typo], `RiPP, Saccharide, Terpene`; `MAP_…csv` with `Gbk_file, Prospective Product, Probability`). Cite Lu et al. 2025, JCIM, DOI 10.1021/acs.jcim.5c02082; Zenodo 10.5281/zenodo.20688675.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
