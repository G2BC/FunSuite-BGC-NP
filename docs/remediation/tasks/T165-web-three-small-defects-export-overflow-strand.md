# T165 · three small web defects found while rendering (found in T141 and T159)

Phase 4 · effort S · depends on: T159 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified (read the code, render it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T159)

Three defects, each seen once while another card rendered the app. Each is **verify first** (reproduce on the base build, then fix); none is a data-contract change.

1. **SVG/PNG export from a dark page.** `web/src/utils/exportUtils.ts` (header comment: it converts dark-mode class values to the light palette because the export sheet is white). T159 saw that the export of the synteny figure taken from a DARK page keeps its `dark:fill-*` labels in a light colour on the forced-white sheet (screenshot `export-BGC_009-base-from-dark-page.png` in the T159 scratch; the base had it too), so the labels are unreadable on the exported image. Probably affects every figure the `ExportButton` exports (tracks, the GCF network, charts). Check each exported figure from a dark page; the export must be legible whatever the page theme.
2. **The Chemotaxonomy tab overflows at 390 px.** T141 measured `#/bgcs/BGC_003_NC_007199.1` 51 px wider than the viewport at 390 px on the base build, T159 measured the page pushed to 435 px by a `CHEMONTID` chip in the Chemotaxonomy tab. T124 measured 0 overflow for the inspector tabs, so reproduce it with the same conditions as T124 (mobile emulation on and off, both themes) before changing anything. Fix at the source (a chip that cannot wrap: `break-words`/`[overflow-wrap:anywhere]`/`min-w-0`), never `overflow-x: hidden` on the page.
3. **A gene with strand 0 is drawn as a forward gene.** `web/src/components/visualizer/GenomicTrackCanvas.tsx` lines about 78 and 854: `const strand = gene.strand || 1;`. `models.py` types the BGC's gene strand as a plain `int` (about line 84; `Literal[1, -1]` is used for other records), so a gene with strand 0 (unknown) is possible in a report, and the track silently shows an arrowhead on the right. The dictionary says strand is `1` or `-1`. Decide with the evidence (what the parsers write for an unknown strand: grep `strand` in `consolidation/parsers/`): either draw an unknown strand without an arrowhead and say "strand not recorded" in its tooltip, or, if no parser can emit 0, make the type `Literal[1, -1]` (contract in three places) and drop the default.

## Task card

**T165 · Legible exports from a dark page, no overflow in the Chemotaxonomy tab, no invented strand** — S · spec —

Files: `web/src/utils/exportUtils.ts`, `web/src/components/classification/*.tsx` (the Chemotaxonomy chips: find the `CHEMONTID` chip), `web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/tests/frontendGuidelines.test.mjs`, and only if the type changes `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`.

Do:
1. Reproduce each defect on the base build (headless Chrome, memory note `headless-chrome-app-check.md`, scratch copy of `~/funsuite-demo/results/NC_007199.1`, a port that is not 8080), fix it, and re-measure: the exported SVG of each exportable figure from a dark page is legible (compute the contrast of each exported text against the sheet); `scrollWidth <= innerWidth` on the Chemotaxonomy tab of every BGC at 390 and 320 px in both themes; an unknown strand is not drawn as forward.
2. Tests: a static scan for the chip's wrapping classes; a pure helper for the strand (`utils/`) with a `node:test` unit test; the export check as far as a test can run it (a string-level test of the SVG conversion on a fixture SVG string that carries `dark:fill-*` classes: the converted output has no light text on the white sheet).

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# rendering: funsuite view <scratch copy of the results> --host 127.0.0.1 --port <not 8080> --no-browser
```

Done when: the three defects are reproduced on the base and gone on the branch with numbers, and a test guards each.

Commit: `fix(web): legible SVG export from a dark page, a Chemotaxonomy tab that fits 390 px, and no forward arrowhead for an unknown strand`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
