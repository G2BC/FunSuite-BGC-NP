# T171 · Web: the Progress page of a completed job is wider than the page at 768 px (the actions row) and at 320 px (the warning chip), found by the T154 render check

Phase 4 · effort S · depends on: T154 (found by its overflow matrix; the same on the base build) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T154 done)

T154's overflow matrix (22 configurations, 526 page states, `documentElement.scrollWidth` against `clientWidth`, base against branch) found 12 rows that overflow, identical on the base build and on T154's. Ten are the Chemotaxonomy tab of `BGC_003_NC_007199.1` (435 px at 390 and 320 px, T165's). The other two are the Progress page, `#/progress`, of a **completed** job (the job state answered with `Fetch.fulfillRequest` from a `JobManager` built in a script: `complete_job` plus one warning from `add_warning`):

| Width | Scroll width / client width | Widest element not inside a scroller |
|---|---|---|
| 768 px, `mobile: false` (a 6 px scrollbar, client width 762) | 874 / 762 | the actions row `div.flex.flex-wrap.items-center.gap-3.shrink-0` ("Overall Progress 100%", "Download .zip", "View Results →"), right edge at 874: `shrink-0` stops it wrapping or shrinking next to the sample title |
| 320 px (client width 314 or 320) | 352 / 314 | the amber `span` "1 warning" next to the status chip (`rounded-full ... bg-amber-100 ...`), right edge at 352: the chip row does not wrap |

`ProgressPage.tsx` (the header block around lines 410 to 500). T124 checked the Progress phases at 390 and 320 px and found nothing in the states it stubbed; it did not stub a completed job that carries a warning, and did not measure 768 px for this page.

## Task card

**T171 · The Progress page of a completed job fits every width** — S · spec —

Files: `web/src/pages/ProgressPage.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce both rows on the base build (a completed job with one warning: `JobManager().create_job(...)`, `start_job`, `add_warning`, `complete_job`, `Job.to_dict()`; answer `*/api/pipeline/status*` and `*/api/pipeline/logs*` with it and set `sessionStorage` `funsuite_active_job_id` and `funsuite_job_alerted_<id> = 'true'` before the first load).
2. Let the actions row wrap under the title below `lg` (drop `shrink-0` or wrap the row in a column at that width) and let the status chips wrap (`flex-wrap`), without hiding a button.
3. Measure completed, failed and running states, with and without a warning, at 320, 360, 390, 430, 600, 640, 700, 768, 800 and 1024 px, `mobile: true` and `false`, light and dark: `scrollWidth <= clientWidth` and `innerWidth` = the device width in every one; bounding rects of the page at 1280 px unchanged against the base build.
4. A source test for the wrapping classes.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8171 --no-browser   # RESULTS = a copy of the demo results
```

Done when: the matrix above has 0 overflowing rows and the frontend tests and build pass. If the live render was not done, say so.

Commit: `fix(web): the Progress page of a completed job wraps its actions and chips instead of overflowing`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
