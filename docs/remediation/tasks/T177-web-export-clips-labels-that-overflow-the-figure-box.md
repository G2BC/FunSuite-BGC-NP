# T177 · Web: the SVG/PNG export clips a label that lies outside its figure's box (the radar's "Immunosuppressive (41%)" loses its first letter on the left edge of the sheet) (found in T165)

Phase 4 · effort S · depends on: T165 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified (render it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, after T165)

T165 made every exported figure legible whatever the page theme and measured each export's texts against the white sheet. Its render also showed one thing that is the same in light and dark and on the base build: the radar figures (`web/src/components/bioactivity/BioactivityRadar.tsx`, `web/src/components/discovery/GenomeBioactivityRadar.tsx`) draw their `<svg width=280 height=280 class="overflow-visible">` with the axis labels outside the box, and `buildPublicationSvgDocument` (`web/src/utils/exportUtils.ts`) places the figure's children at `translate(48, headerHeight)` with a sheet width taken from the box, not from what the figure draws. The left-hand label "Immunosuppressive (41%)" is centred at x = 30 in the figure, that is x = 78 on the sheet (padding 48 + 30), so a label wider than 156 px reaches past the sheet's left edge, and this one does: the first letter is cut in the rasterised export, light and dark alike (seen on a scratch sample with the five bioactivity scores set, `discovery-radar2` and `radar-bgc003` of the T165 scratch; the on-screen figure shows it whole because the SVG is `overflow-visible`). Any figure whose marks lie outside its box has the same exposure (a label beyond the right edge is clipped by the sheet's right edge only when the figure is wider than the 1200 px minimum content width).

## Task card

**T177 · Size the sheet from what the figure draws, not from its box** — S · spec —

Files: `web/src/utils/exportUtils.ts`, `web/src/utils/exportSheet.ts` (a pure helper for the shift and the width, so it is tested without a browser), `web/src/tests/exportSheet.test.mjs`, and only if the figures need it the two radar components.

Do:
1. Measure the figure's drawn extent (`getBBox()` of the live `<svg>`, which includes overflowing children) and shift the body group right by the part that lies at negative x, and widen the sheet by the part that lies past the right edge, with the existing 48 px padding kept.
2. A pure function from (box, drawn extent, padding) to (shift, width) with a `node:test` unit test; a rendering check that no `<text>` of any exported figure has its box outside the sheet (the T165 probe measures each text's `getBoundingClientRect` against the sheet).
3. Compare the exports of the figures that did not overflow before: they must be unchanged.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendering: Export > SVG of each figure, every text inside the sheet; light and dark page
```

Done when: no text of any exported figure lies outside the sheet (the radar label whole), figures that already fit export exactly as before, and the tests and build pass.

Commit: `fix(web): size the export sheet from what the figure draws so overflowing labels are not clipped`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
