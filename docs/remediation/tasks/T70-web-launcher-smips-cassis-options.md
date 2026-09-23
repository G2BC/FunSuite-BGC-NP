# T70 · Web launcher: make SMIPS (and CASSIS via its anchors) selectable

Phase 4 · effort S · depends on: T35, T33 · spec: C1.4 / C1.3 (split from T35)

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

T35 wrapped the upstream `smips.pl` (`funsuite smips`: InterProScan on the proteome, or a TSV computed elsewhere via `--interproscan-tsv`, then `smips.pl`; anchors in `results/<sample>/smips/<sample>_smips_anchors.txt`) and T32/T33 wrapped and parsed `cassis.pl` (`funsuite cassis --anchors-file ...`). The web launcher (`server/job_manager.py` card `cassis`, "CASSIS & SMIPS ... web launcher disabled") still shows one locked card for both tools because the launcher cannot supply what they need: an InterProScan location or TSV for SMIPS, anchor gene IDs (or the SMIPS anchors file) for CASSIS, and MEME's location for CASSIS. `pipeline_runner.py` still maps `smips` onto the `cassis` display id. T35 stayed within its file budget and did not touch `web/` or `server/`.

## Task card

**T70 · Web launcher: SMIPS and CASSIS options** — S · spec C1.4/C1.3 · depends T35, T33
Files: `src/funsuite_bgc_np/server/job_manager.py` (split the `cassis` card into `smips` and `cassis`; per-tool options), `src/funsuite_bgc_np/server/pipeline_runner.py` (`_map_tool_id`, `mining_candidates`, forward `smips_interproscan` / `smips_interproscan_tsv` / `cassis_anchors_file` / `cassis_meme_bin_dir` to `discover_bgcs`), `src/funsuite_bgc_np/server/app.py` (accept the new fields; keep the upload allow-list and path checks), `web/src/pages/HomePage.tsx` (unlock the two cards behind explicit inputs: InterProScan path or uploaded TSV; anchors file or "use SMIPS anchors"), `web/src/pages/ProgressPage.tsx`, `web/src/utils/colorScales.ts`, `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_server.py`, `README.md` § "Web platform", `docs/step_01_bgc_mining.md`.
Do: a card is selectable only when its inputs are given; a run without them fails at pre-flight exactly as the CLI does (no silent skip, no default anchors); "use SMIPS anchors" runs `smips` before `cassis` and passes `<sample>_smips_anchors.txt` as `cassis_anchors_file`.
Verify: `pytest tests/test_server.py tests/test_cassis.py -q`; `npm --prefix web test && npm --prefix web run build`; launch `funsuite view --host 127.0.0.1` and start a run with SMIPS + a supplied TSV on a host where the pre-flight passes.
Done when: SMIPS and CASSIS can be started from the launcher with their inputs, and are still refused without them.
