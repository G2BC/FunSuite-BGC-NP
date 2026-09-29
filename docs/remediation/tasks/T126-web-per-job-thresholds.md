# T126 · The web runner accepts no per-job thresholds (found in T62)

Phase 4 · effort M · depends on: T62; after T100, T95, T101 (launcher, `app.py`, `pipeline_runner.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: needs the user's decision.** This card cannot run until the user has decided (see **Decision needed**). Whoever picks it up first checks that the decision is recorded in `docs/remediation/README.md` (Decisions list); if it is not, stop and hand the question back instead of choosing.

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

## Decision needed

- **Option A (recommended): no thresholds in the web; record the ones used.** Keep the launcher as is, state in the README and the About page that the web app runs the documented defaults and that other thresholds are for the CLI/Snakemake, and add the effective thresholds of a job to its report metadata (a `parameters` record with the tool defaults in force) so a web result says what it used. Cost: small (record, docs, test); users needing another value use `funsuite mine` and then open the results in the web (which already works).
- **Option B: an "Advanced" panel with an allow-listed set of numeric options** (BiG-SCAPE cutoff and classify, MIBiG E-value, consensus overlap bp/fraction, icsBGC E-value), validated on the server against ranges taken from `TOOL_DEFAULTS` and the tools' documented domains, defaults shown, values recorded in the report. Cost: a launcher section with labelled, keyboard-operable inputs in both themes, server validation and a 400 for anything else, runner plumbing, tests, and headless-Chrome checks; more surface on a server that has no authentication; the list must be kept in step with the CLI.
- **Option C: accept a config file upload** (YAML of the Snakemake config subset). Cost: the largest surface (parsing untrusted YAML, deciding which keys are honoured, path handling) and it duplicates Snakemake; not recommended.

## Task card

**T126 · Web thresholds (after the decision)** — M · spec — · depends T62 (after T100, T95, T101)

Files (option A): `src/funsuite_bgc_np/server/pipeline_runner.py` (record the parameters), `src/funsuite_bgc_np/consolidation/models.py` + `web/src/types/bgc.ts` + `docs/data_dictionary.md` + `web/src/tests/dataIngestion.test.mjs` (if the record is typed; together), `README.md`, `web/src/pages/AboutPipelinePage.tsx`, `tests/test_pipeline_runner.py`. Option B adds `server/app.py`, `web/src/pages/HomePage.tsx`, `web/src/services/api.ts`, `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_server.py`.

Do (per the chosen option):
- **A:** the report of a web job records the thresholds in force, read from the same defaults/config the runner passes (never a second copy of the numbers); the docs say web = defaults; nothing else changes.
- **B:** as A, plus the allow-listed fields: each validated server-side (type, finite, range; anything else a 400 naming the field), each labelled with a `<label htmlFor>` and its default and unit, dual-theme, focus rings, 24 px targets; values reach only the parameters that exist on the CLI with the same names; the job's parameters are recorded. `AGENTS.md`'s frontend rules and a headless-Chrome check (light and dark) apply.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_server.py tests/test_pipeline_runner.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
```

Done when: a web job's report states the thresholds it ran with (and, for option B, the launcher passes only validated ones), and the docs say what the web app does and does not let the user set.

Commit: `feat(web): record the thresholds each job ran with` (or `feat(web): allow-listed threshold controls in the launcher`)

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
