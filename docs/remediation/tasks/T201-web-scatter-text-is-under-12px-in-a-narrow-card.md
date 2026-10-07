# T201 · Web: the chemical-space scatter's texts are drawn in drawing units and render 6.1-14.7 px high (8 of its 10 under the 12.33 px floor at 1280 px, 10 of 10 at 1024, 390 and 320 px) (found in T187)

Phase 4 · effort S · depends on: T187 (`utils/svgText` `svgTextMetrics`, the figure's measured scale; `utils/useSvgPxPerUnit`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-07, after T187)

`ChemicalSpaceScatter` draws its axes in a `viewBox` of 500 x 280 units inside `className="w-full max-w-lg overflow-visible"` (no `width` attribute): the SVG is as wide as its card up to 512 px, so its scale is the card's width over 500 and a text written as `fontSize="12.33"` (the ticks, 5 on the molecular-weight axis and 3 on the QED axis) or `"14.33"` (the two axis titles) renders at that many units times the scale. T187 measured it on the base build (`#/discovery`, the demo report, headless Chrome 154, `getComputedStyle(text).fontSize` times `svg.getScreenCTM().a`):

| window | scale | tick | title |
| :--- | :--- | :--- | :--- |
| 1280 px | 0.896 | 11.05 px | 12.84 px |
| 1024 px | 0.683 | 8.42 | 9.79 |
| 768 px | 1.024 | 12.63 | 14.67 |
| 390 px | 0.632 | 7.79 | 9.06 |
| 320 px | 0.492 | 6.07 | 7.05 |

So 8 of its 10 texts are under the 12.33 px floor of `AGENTS.md` at 1280 px and 10 of 10 at 1024, 390 and 320 px; at 768 px the card happens to be wider than 500 units. T187's scan (`scanScaledSvgText` in `frontendGuidelines.test.mjs`) now finds it and lists it in `SCALED_TEXT_ALLOWED` with this card's id (pinned at 4 `<text>` elements in the file).

The same repair as T187 does not drop in: the plot's margins (`padding = { top: 20, right: 30, bottom: 40, left: 50 }`) and the offsets of the ticks and titles (`height - padding.bottom + 16`, `padding.left - 8`, the rotated title at `x = -height / 2, y = 14`) are in drawing units too, so a tick that is 12.33 px high needs 12.33 / pxPerUnit units of room around it (at 390 px: 19.5 units for the tick, 22.7 for a title, against a left margin of 50 that holds a three-character tick label and a rotated title).

## Task card

**T201 · Draw the scatter's texts at 12.33 CSS px and give the plot the margins they need** — S · spec —

Files: `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/src/utils/svgText.ts` (reuse `svgTextMetrics`; add nothing unless the plot needs it), `web/src/utils/useSvgPxPerUnit.ts` (reuse), `web/src/tests/frontendGuidelines.test.mjs` (delete the scatter's `SCALED_TEXT_ALLOWED` entry), `README.md`.

Do:
1. Measure the scale with `useSvgPxPerUnit(svgRef)`, give every `<text>` `fontSize={metrics.fontSize}` (ticks) and `svgTextMetrics(pxPerUnit, 14.33).fontSize` (titles), and derive the plot's margins and the text offsets from the metrics (`metrics.lineHeight`, `metrics.charWidth`, `metrics.unitsPerPx`) so no tick or title is cut by the SVG's edge or lies over a point or an axis; or decide, with the render, that the figure keeps a fixed drawing size inside a scroll region below some width (the synteny tab's choice, T159), and say why.
2. Measure the rendered size of every text at 1280, 1024, 768, 390 and 320 px, light and dark (>= 12.33 for ticks, >= 14.33 for titles), that no text overlaps a point or another text, the focus ring layer of T173 still sits outside the points, the SVG export (`ExportButton`: it stamps the live figure's font sizes) and the bounding rects of every HTML element, base against branch: 0 moved.
3. Delete the scatter's entry from `SCALED_TEXT_ALLOWED`: the scan then holds for it.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8201 --no-browser   # open #/discovery
```

Done when: every text of the scatter renders at its size or more at every width down to 320 px, the entry is gone from `SCALED_TEXT_ALLOWED`, the frontend tests and build pass, and the render check was done (say so if it was not).

Commit: `fix(web): the chemical-space scatter's texts keep their size in CSS px on a narrow card`
