# T101 · Web: CHAMOIS in the runner and the Step 3 views

Phase 3 · effort M · depends on: T51 · spec: — (split from T51)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T101 · Web: CHAMOIS** — M · split from T51 · depends T51.

T51 (branch `t51-chamois-integration`) wired CHAMOIS into Step 3 for the CLI (`funsuite classify`, `funsuite chamois`) and Snakemake (the `step3_chemical_classification` rule, `step3.chamois.enabled`), in conda env `funsuite-chamois` reached through `FUNSUITE_CHAMOIS_ENV`, with a `chamois` block (`ChamoisPrediction`: `method`, `genbank_file`, `record_name`, `genes`, `information_content`, `probability_threshold`, `classes` = `[{chemont_id, name, probability}]`) in every `ChemicalClassification` and the run summary in the report's `metadata.chamois` / `chamois_classified` / `chamois_skipped` / `chamois_warnings`. The data contract is already typed in all three places (`models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`).

The web runner does not run it yet: `server/pipeline_runner.py` calls `Step3ChemicalClassifier().process_sample(..., skip_chamois=True)` and pre-flights `required_tools_for_step(3, skip_chamois=True)`, so every `chamois` block of a web job is `null`, and no web view shows the block of a CLI or Snakemake sample.

To do:
1. Runner: drop `skip_chamois=True` and the pre-flight exclusion (CHAMOIS runs from the root env through `FUNSUITE_CHAMOIS_ENV`, like ADMET-AI; it takes ~2 s per sample), add a `chamois` tool card to `server/job_manager.py` (Step 3 stage, next to `bgcmac` / `npclassifier` / `classyfire`) and a `_report_chamois_status` from the report metadata (`bypassed` when skipped, `failed` when the run failed as a whole, `completed` with "N BGC(s) predicted, M miss(es)" otherwise). Decide with the user whether the launcher gets a CHAMOIS checkbox (it is on by default in the CLI and Snakemake).
2. Progress page: the stage card (`web/src/pages/ProgressPage.tsx`, the Step 3 tools list and the completion texts).
3. Views: the CHAMOIS classes of the selected BGC in the Chemotaxonomy inspector (`web/src/components/inspector/ChemicalDiscoveryCockpit.tsx` and/or `web/src/components/classification/ChemotaxonomyTree.tsx`), kept apart from ClassyFire's labels (a different input: the genes, not the SMILES), with the method label, the probabilities, the information content and an About line citing Larralde & Zeller 2025 (doi:10.1101/2025.03.13.642868). A BGC without a block shows a truthful dual-theme empty state ("CHAMOIS not run" / "no unambiguous region file", from `metadata.chamois_warnings`), never a placeholder.
4. Frontend tests: `web/src/tests/frontendGuidelines.test.mjs` rules for the new controls, and a `dataIngestion.test.mjs` check that the view reads `chamois` and nothing else.

Files: `src/funsuite_bgc_np/server/pipeline_runner.py`, `src/funsuite_bgc_np/server/job_manager.py`, `web/src/pages/ProgressPage.tsx`, `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx`, `web/src/components/classification/ChemotaxonomyTree.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_pipeline_runner.py`, `README.md` (web runner paragraph and the Step 3 page), `docs/step_03_chemical_classification.md`.

Verify: `python -m pytest tests/test_pipeline_runner.py tests/test_server.py -q`; `python -m pytest -m "not integration" -q`; `npm --prefix web test`; `npm --prefix web run build`; a real web job (or the runner's Step 3 on a copy of a sample) with `FUNSUITE_CHAMOIS_ENV` set, and the inspector rendered on a sample whose Step 3 report holds `chamois` blocks (headless Chrome).

Commit: `feat(web): run and show CHAMOIS in Step 3`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
