# T126 · The web runner accepts no per-job thresholds (found in T62)

Phase 4 · effort S (was M) · depends on: T62; after T100, T95, T101 (launcher, `app.py`, `pipeline_runner.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: decided (decision 21, 2026-09-30): option A.** The user answered "Accept all recommendations", so this card runs option A only (no web thresholds; record the thresholds each job ran with). The decision is recorded in `docs/remediation/README.md` (Decisions list, number 21); the unchosen options' work items were removed from this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- T62 defined every threshold once (`defaults.py` `TOOL_DEFAULTS`, then the CLI flags, the adapters and the Snakemake config). The CLI and Snakemake can change them per run (`--bigscape-cutoff`, `--bigscape-classify`, `--mibig-evalue`, `--min-overlap-bp`, `--min-overlap-fraction`, `--icsbgc-evalue`, the antiSMASH and f-BGM options, ...). The web runner cannot: `_handle_pipeline_start` (`server/app.py:678-840`) accepts `sample_name`, `input_folder`, `tools`, `cpus`, the CoreFinder/BiG-SCAPE/MIBiG switches, the SMIPS/CASSIS/icsBGC inputs and nothing numeric besides `cpus`; `run_pipeline_job` calls `discover_bgcs(...)` with the library defaults.
- Consequence: a web job always runs at the documented defaults. That is reproducible and small, but a user who wants another BiG-SCAPE cutoff or E-value must leave the web app; and the web report does not say which thresholds it used, except `metadata.bigscape.cutoff` (typed since T64).
- The server is unauthenticated and bound to localhost (`AGENTS.md`/CLAUDE.md: every new endpoint keeps the allow-list, body caps and Host/Origin guard); every accepted field is validation surface and UI (with the accessibility tests) that has to be maintained.

## Decision (user, 2026-09-30)

**Option A: no thresholds in the web; record the ones used** (decision 21; the card's recommendation, taken as written). The launcher stays as it is; the README and the About page state that the web app runs the documented defaults and that other thresholds are for the CLI and Snakemake; the effective thresholds of a job are added to its report metadata (a `parameters` record with the tool defaults in force), so a web result says what it used. Accepted cost: small (record, docs, test); users needing another value use `funsuite mine` and then open the results in the web (which already works).

Not chosen: **B** (an "Advanced" panel with an allow-listed set of numeric options: a launcher section with labelled, keyboard-operable inputs in both themes, server validation and a 400 for anything else, runner plumbing and headless-Chrome checks, on a server that has no authentication, and a list to keep in step with the CLI) and **C** (a config-file upload: parsing untrusted YAML, deciding which keys are honoured, path handling; it duplicates Snakemake).

Effort: **M becomes S**, following option A's own cost line in the card ("small (record, docs, test)").

## Task card

**T126 · Web thresholds: record what each job ran with** — S · spec — · depends T62 (after T100, T95, T101)

Files: `src/funsuite_bgc_np/server/pipeline_runner.py` (record the parameters), `src/funsuite_bgc_np/consolidation/models.py` + `web/src/types/bgc.ts` + `docs/data_dictionary.md` + `web/src/tests/dataIngestion.test.mjs` (if the record is typed; together), `README.md`, `web/src/pages/AboutPipelinePage.tsx`, `tests/test_pipeline_runner.py`.

Do: the report of a web job records the thresholds in force, read from the same defaults/config the runner passes (never a second copy of the numbers); the docs say web = defaults; nothing else changes.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_pipeline_runner.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
```

Done when: a web job's report states the thresholds it ran with, and the docs say the web app runs the documented defaults and does not let the user set thresholds.

Commit: `feat(web): record the thresholds each job ran with`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
