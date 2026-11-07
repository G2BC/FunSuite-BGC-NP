# T211 · Web: the scatter's molecular-weight ticks stop at 800 Da whatever the axis' end, and a point centred on an axis covers a tick label (found in T201)

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; `npm --prefix web test` and `run build` green, rendered in headless Chrome at 1280 and 390 px, light and dark, on the real Af293 points and on two DERIVED scratch copies (the card's three-point variant, a 40-point 150-1,450 Da variant): no tick label under a point, ticks 0 to 1,400 at 1280 px and 0, 400, 800, 1,200 at 390 px, every text 12.33 px)

**Feature:** Chemical-space scatter

Phase 4 · effort S · depends on: T201 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T201)

Two properties of `ChemicalSpaceScatter`'s axes that T201 measured and left alone (both are the base build's):

1. The x ticks are the constant `X_TICKS = [0, 200, 400, 600, 800]` while the axis runs to `max(800, the largest MW)`: for a 1,450 Da cluster the right 45 % of the axis has no tick or label (T201's 40-point variant). With the labels at 12.33 px a regular 200 Da scale would need `thinTicks` (`utils/scatterLayout.ts`, T201: every second label when two would touch; at 320 px a 1,450 Da axis keeps 0, 400, 800) to stay readable.
2. A point is drawn at its data position with a radius of 5 to 10 px (13 px grown), so a point whose centre is within about 13 px of an axis covers the tick label next to it: QED below about 0.04 (the x labels sit 7 px under the axis) or MW below about 30 Da on an 800 Da axis (the y labels end 7 px before it). No real product comes near it (the demo's smallest is 58 Da, QED 0.41-0.52; a 40-point variant with QED 0.05-0.95 and MW 150-1,450 has 0 text-over-point overlaps at all five widths), but a synthetic variant with points at (MW 5, QED 0.0), (20, 0.02), (700, 0.0) has 2 / 4 / 1 / 4 / 3 text-over-point overlaps at 1280 / 1024 / 768 / 390 / 320 px (the base: 1 at every width, the tick `0` under the point at MW 20).

## Task card

**T211 · Ticks to the end of the axis, and room between an axis and the data** — S · spec —

Files: `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/src/utils/scatterLayout.ts`, `web/src/tests/scatterLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Make the x ticks every 200 Da up to the axis' end (or a round step that keeps about five), left to `thinTicks` when they would touch; keep `data-left-out-texts` counting what was left out.
2. Decide how a point near an axis stays clear of the labels: pad the plotted domain by the point's reach (an axis that starts a little under 0, which is a statement about the scale: say it in the figure), or draw the labels clear of the reach (more margin), or leave it and keep this card as a note. Measure the three-point variant again and the 40-point one.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8211 --no-browser   # open #/discovery on a sample with a MW above 800
```

Done when: every part of the axis has a tick or the figure says it does not, no text lies under a point of any realistic MW and QED, the tests and build pass, and the render check was done (say if it was not).

Commit: `fix(web): the scatter's molecular-weight ticks reach the end of the axis`

## Decided (the user, 2026-11-07, board decision 84)

Part 1 as written: the x ticks reach the axis' end, not 800 Da whatever the axis. Part 2: "margin": the tick labels are drawn clear of a point's reach (more margin), not by padding the plotted domain below 0 (an axis that starts under 0 would be a statement about the scale).

## Outcome

`web/src/utils/scatterLayout.ts` gains `mwTickValues(axisEnd)` / `mwTickStep` (every 200 Da from 0 to the last multiple the axis holds, at most 10 intervals, then 500, 1000, 2000 ...; an 800 Da axis keeps its five ticks) and `axisGapFor(pointReach)` (the biggest point's grown radius and half its stroke, rounded up, plus 2 px: 16 px, 7 before); `scatterPlotArea` and `placeScatterTexts` take the gap as a required argument and `placeScatterTexts` leaves out, and counts, a tick label whose ink would pass the canvas edge. `ChemicalSpaceScatter.tsx` computes `TICK_LABEL_GAP` from `MAX_POINT_RADIUS * FOCUS_SCALE + POINT_STROKE_PX / 2` and draws the points with that stroke; the axes still start at 0. Cost, stated: the plot loses 9 px at the left and at the bottom (121 px high in the narrowest card, 130 before; the canvas heights, so the page, do not change). `scatterLayout.test.mjs`: oracles for the ticks and the gap, 1,200 random layouts with points centred on each axis (none under a label, a title or the edge), the 7 px gap shown to fail it, 16 mutants of the module; `frontendGuidelines.test.mjs`: the wiring with 9 mutants. The three-point and 40-point variants (DERIVED scratch copies of the Af293 bioactivity report) were measured once in headless Chrome at 1280 and 390 px, light and dark: 0 tick labels under a point, the canvas heights (so the page) unchanged.
