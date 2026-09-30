# T151 · Opening a sample in the web rewrites the Step 1 dataset (`GET /api/results` enriches `fungi_bgc_consolidated.json` in place) (found in T116)

Phase 4 · effort S · depends on: T116 (same functions: `enrich_consolidated_json`, `_load_sample_results`), T123 (same file, `server/app.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T116)

`GET /api/results?sample=<id>` calls `enrich_consolidated_json(<results>/<id>/consolidated/fungi_bgc_consolidated.json)` (`server/app.py`, `_load_sample_results`), which merges the Step 2-4 reports of the sample into that file and **writes it back**. So merely opening a sample in the web changes the file Step 1 wrote (the web runner does the same once, at the end of a job, which is intended: the job's own dataset). T116 made that write atomic (`os.replace` of a temporary file, so a concurrent reader never sees a cut file) and made it loud when a Step 2-4 report cannot be merged, and left the behaviour itself alone. It is a problem for four reasons:

1. **Snakemake sees a newer input.** `workflow/rules/step_02_structure_prediction.smk` and `step_03_chemical_classification.smk` take `results/{sample}/consolidated/fungi_bgc_consolidated.json` as an input, and Snakemake's default rerun trigger is the modification time, so a sample produced by `snakemake` and then opened in the web has an input newer than the Step 2-4 outputs: the next `snakemake` run would redo Step 2 (RAIChU, BGC-MAP), Step 3 and Step 4. Evidence on the demo tree (read-only `ls -l`, 2026-09-30): in `~/funsuite-demo/results-full/NC_007199.1/`, `consolidated/fungi_bgc_consolidated.json` is dated 15:05, after `structures/step2_predictions.json` (14:25), `classification/step3_classification.json` and `bioactivity/step4_bioactivity.json` (14:37). Not reproduced with a `snakemake -n` run.
2. **The Step 1 product is no longer the Step 1 product.** `fungi_bgc_consolidated.json` holds Step 2-4 payloads and embedded SVGs (about 1.1 MB for the 9 BGCs of the demo, of which most is the Step 1 data), so its checksum, its size and its contents depend on who opened it.
3. **A read request mutates state**, on a server that answers concurrent requests from threads (`ThreadingHTTPServer`): two opens of one sample write the same file at the same time (atomic since T116, so neither reads a cut file, but the later write wins and both do the work).
4. A read-only results directory (a shared or archived results tree) cannot take the write: T116 serves the merged dataset anyway and logs the failed save at WARNING (`Enrichment.save_error`), and a web job whose final save fails is `failed`.

## Task card

**T151 · Merge the Step 2-4 reports in memory when a sample is opened; write the dataset only at the end of a web job** — S · spec — · depends T116 (after T123)

Files: `src/funsuite_bgc_np/server/pipeline_runner.py`, `src/funsuite_bgc_np/server/app.py`, `tests/test_server.py`, `README.md` (the note under "Results & Directory Storage" and the `GET /api/results` description).

Do:
1. Split `enrich_consolidated_json` into a pure merge (`merge_step_reports(data, sample_dir, ...) -> Enrichment`, no file written) and the write the web job makes once at its end. `GET /api/results` calls the merge and serves the result; it writes nothing.
2. Keep T116's behaviour: a report that exists and cannot be merged is a failure (500 on GET, a failed job), an unreadable diagram is a warning, a missing report is a step that has not run, the dataset that cannot be read is an error naming the file.
3. Keep "a finished older web run keeps showing its data": a payload already embedded in the JSON is kept when no report is found.
4. Tests: opening a sample leaves `fungi_bgc_consolidated.json` byte-identical (content and mtime) and serves the merged dataset; the web job's final write still embeds Steps 2-4 (if kept, item 5); a read-only results directory opens without a warning about a save that was never attempted.
5. Decide whether the job's final write should remain (it makes `results/<sample>/consolidated/fungi_bgc_consolidated.json` the single file the web app needs) or whether the web job should also stop writing it, leaving one code path (merge on read). State the choice and why.

Verify: the tests above; `ruff check src workflow tests`; `python -m pytest -m "not integration" -q`; `snakemake -n` over a results tree that was opened in the web reports nothing to do for Steps 2-4 (scratch copy only).

Done when: opening a sample in the web changes no file under `results/<sample>/`.

Commit: `fix(server): merge Step 2-4 reports in memory when a sample is opened instead of rewriting the Step 1 dataset`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
