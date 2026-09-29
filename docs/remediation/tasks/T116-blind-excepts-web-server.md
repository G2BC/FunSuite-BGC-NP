# T116 · No silent fallback: blind `except` sweep, part 3 (`server/app.py`, `server/pipeline_runner.py`) (found in T63, T61)

Phase 4 · effort M · depends on: T63, T61; after T65 (source offer in `app.py`), T100, T95 and T101 (same files) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

Part 3 of 3 of the blind-except sweep (see T114 for the rule and the source of the findings). The web server is what users watch, so a swallowed failure here reads as "completed".

`server/pipeline_runner.py` (11 findings):
- `:224` `enrich_consolidated_json` cannot load the consolidated JSON: `logger.warning` and `return`. `:276, :291, :304, :311` (reading a RAIChU SVG file: `except Exception: pass`). `:317, :329, :341`: the merge of Step 2, Step 3 or Step 4 outputs into the dataset fails, `logger.warning` to the server log only. The function then writes `consolidated_p.write_text(...)` (`:344`) and the job goes on to `complete_job` (`:1095`) with "All 4 pipeline steps completed successfully!". The web app reads that merged file, so the user gets a "successful" job whose Step 2/3/4 tabs are empty and no message says why.
- `:20`, `:734` (matplotlib backend probe, best-effort), `:1092` (persisting run logs to the results directory: a warning is right, but it goes to the server log only, not the job log).
`server/app.py` (6 findings): `:31` (backend probe); `:312` (a JSON request body that does not parse: a 400 with the error is right, the catch is too wide); `:641` (archive extraction: a 400 "Refused archive" is right for a bad archive, but `except Exception` also turns programming errors into a 400); `:884` (reading a consolidated JSON to list organism/strain for `/api/samples`: on failure the sample is listed without them, silently); `:929`/`:934` (enrichment and reading the JSON of a sample for `/api/results`: logged, and the page is then served without Step 2-4 or as `None` with only a log line).
`tests/test_server.py:551` collects a worker thread's exception in a list to assert on it afterwards: that is legitimate, keep it and give it its one-line reason.

Seen on the way, not part of this card: `GET /api/results` calls `enrich_consolidated_json` (`server/app.py:929`, `pipeline_runner.py:344`), which rewrites `consolidated/fungi_bgc_consolidated.json` in place with the Step 2-4 outputs merged in, so merely opening a sample in the web changes the Step 1 file the CLI wrote. Whether that is wanted (it makes `fungi_bgc_consolidated.json` differ from the pure Step 1 output) is worth a decision; if the runner of this card agrees it is a problem, it writes it up as a new card rather than changing it here.

## Task card

**T116 · Blind-except sweep, part 3: web server and runner** — M · spec — · depends T63, T61 (after T65, T100, T95, T101; merge one at a time with T123, which also edits `app.py`)

Files: `src/funsuite_bgc_np/server/pipeline_runner.py`, `src/funsuite_bgc_np/server/app.py`, `src/funsuite_bgc_np/server/job_manager.py` (a job warning list, if needed), `web/src/pages/ProgressPage.tsx` (show job warnings, if added), `tests/test_pipeline_runner.py`, `tests/test_server.py`, `web/src/tests/frontendGuidelines.test.mjs` (if the page changes).

The rule for every site in this card: **a failure is loud, or it is recorded with its reason where the reader of the output will see it** (the report's metadata, a warning entry, the job log), and in both cases the code catches the specific exceptions the operation can raise, not `Exception`. A `logger.debug` line is not a record: the default level hides it. A site that is legitimately best-effort (a plotting backend probe) narrows its `except` to what that call raises and says why in a comment. Do not add `# noqa: BLE001` to make a finding go away; a blind catch that stays needs a one-line reason next to it.

Do:
1. **A job that cannot merge its own outputs is not "completed".** If `enrich_consolidated_json` cannot load the consolidated JSON or fails to merge Step 2, 3 or 4, the job is failed with the reason (`fail_job`, the message names the step and the error), or, where the missing part is genuinely optional (an SVG file that is not there), the job finishes with a **job warning** shown on the progress page and kept in the job state. Decide per site and write the choice in the commit message. Only a file that does not exist may be skipped without a warning; an existing file that cannot be read is a warning at least.
2. Narrow the excepts: JSON parsing `(ValueError, UnicodeDecodeError)`; file reads `OSError`; archive extraction `(zipfile.BadZipFile, tarfile.TarError, ValueError, OSError)` (whatever `extract_zip`/`extract_tar_gz` raise: read them) and let anything else become a 500 with a server-log traceback, not a 400 that blames the user's archive.
3. `/api/samples` marks a sample whose consolidated JSON cannot be read (`unreadable: true` and the error), and the launcher/home list shows it as such instead of listing it as a normal sample without organism.
4. Log-persistence failure (`:1092`) is appended to the job log as well.
5. Matplotlib probes: `except ImportError` (or the narrowest set `matplotlib.use` raises) with the reason comment.
6. Tests: a runner run whose Step 3 output is unparseable ends failed (or warned, per the decision) and never "completed successfully"; a corrupt sample JSON is listed as unreadable; a non-archive upload is a 400, an internal error a 500.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_pipeline_runner.py tests/test_server.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
ruff check --isolated --select BLE001,S110,S112 src/funsuite_bgc_np/server tests/test_server.py --output-format concise   # each remaining site carries its reason
npm --prefix web test && npm --prefix web run build      # if the progress page changed
```

Done when: the web runner never reports success for a job whose Step 2-4 results did not reach the dataset, an unreadable sample is shown as unreadable, and every remaining `except` names what it catches and why.

Commit: `fix(server): fail or warn when a job's results cannot be merged; narrow the blind excepts`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
