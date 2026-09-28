# T84 · Server: the web enrichment reads the Step 3/4 files the CLI and Snakemake write

Phase 4 · effort S · depends on: — · spec: none (found while verifying T67, 2026-09-25)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status updated in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## What is wrong

Two sets of names exist for the Step 3 and Step 4 outputs of one sample directory:

| Output | CLI (`funsuite classify` / `funsuite bioactivity`) and Snakemake | Web runner (`server/pipeline_runner.py`) |
|---|---|---|
| Step 3 JSON | `classification/step3_classification.json` (`step3_chemical_classifier.py:400`, `workflow/rules/step_03_chemical_classification.smk:10`) | `classification/step3_chemical_classifications.json` (`pipeline_runner.py:588`) |
| Step 4 JSON | `bioactivity/step4_bioactivity.json` (`step4_bioactivity_properties.py:350`, `workflow/rules/step_04_bioactivity_and_properties.smk:11`) | `bioactivity/step4_bioactivity_properties.json` (`pipeline_runner.py:627`) |
| Step 4 TSV | `bioactivity/bioactivity_predictions.tsv` | `bioactivity/step4_bioactivity.tsv` (`pipeline_runner.py:628`; `web/src/pages/ProgressPage.tsx:179`) |

`CLAUDE.md` documents the first set as the output contract. `enrich_consolidated_json()` (`pipeline_runner.py:119-165`), which `/api/results?sample=<id>` calls before serving (`server/app.py:490-498`), auto-discovers only the web runner's names. A sample produced by the CLI or by Snakemake therefore opens in the web with **no** Step 3 classification and **no** Step 4 record: the consolidated JSON is never enriched with them. Observed on the real GCA_014839625.1 Snakemake run (T82) and on a `funsuite bioactivity` run with ADMET-AI (T67 verification): both served zero `bioactivity_properties` until the files were copied to the web runner's names by hand.

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Still open; nothing is done. The line numbers in the table above predate T70 (`:588` is now `:655`, `:627-628` is now `:694-695`, `app.py:490-498` is now the launcher path-field refusal); the Files line below is current. Two more reasons to fix it: `funsuite bioactivity` reads `classification/step3_classification.json` (`step4_bioactivity_properties.py:321`), so a web-run sample cannot feed the CLI Step 4 either; and both paths write the same JSON keys, so a rename is enough.

## Task card

**T84 · Server: the web enrichment reads the Step 3/4 files the CLI and Snakemake write**: S · depends —
Files (line numbers re-checked 2026-09-28 at `cb5c3ea`): `src/funsuite_bgc_np/server/pipeline_runner.py` (`enrich_consolidated_json` `:119-254`, auto-discovery `:157-165`; the runner writes the old names at `:655` (Step 3) and `:694-695` (Step 4)), `src/funsuite_bgc_np/server/app.py` (`/api/results` route `:233-251`; `_load_sample_results` `:678-715` calls the enrichment at `:707`), `web/src/pages/ProgressPage.tsx:179`, `tests/test_server.py:508-618` (`test_enrich_consolidated_json_with_step2_3_4`, old names at `:561,580`), `tests/test_pipeline_runner.py`, `README.md:613-618` (results tree; `:723-735` and `:1021-1034` already use the contract names), `docs/data_management_plan.md:33-34`.
Do: make the web runner write the contract names (`step3_classification.json`, `step4_bioactivity.json`, `bioactivity_predictions.tsv`) and make `enrich_consolidated_json()` discover exactly those. Reading the old web-runner names as well, for results written before this card, is a decision to record in the card's report, not a silent second lookup: if kept, it must be an explicit legacy list, tested, and documented. Update `ProgressPage.tsx`'s Step 4 artifact path, the README results tree and `data_management_plan.md`. Extend `tests/test_server.py` with a sample directory laid out exactly as `funsuite bioactivity` / Snakemake write it and assert that `/api/results?sample=<id>` serves its Step 3 and Step 4 records.
Verify: `python -m pytest tests/test_server.py tests/test_pipeline_runner.py -q`; `python -m pytest -m "not integration" -q`; `npm --prefix web test`; `npm --prefix web run build`; serve a real CLI- or Snakemake-produced sample (`funsuite view <results dir> --host 127.0.0.1 --port 8080 --no-browser`) and confirm with `curl -s "http://127.0.0.1:8080/api/results?sample=<id>" | jq '[.bgcs[] | select(.bioactivity_properties != null)] | length'` that the Step 4 records are served with no hand-copied files.
Done when: a sample written by the CLI or Snakemake shows its Step 3 and Step 4 data in the web, and one set of file names is used everywhere.
Commit: `fix(server): enrich the web dataset from the Step 3/4 files the CLI and Snakemake write`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
