# T202 · Web: the SVG export of a figure whose texts follow its scale depends on the width of the window it is taken from (found in T187)

**Status:** todo (decided 2026-10-07: option B, draw the figure at one reference scale for the export)

Phase 4 · effort S · depends on: T187 (`utils/svgText`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Option B: re-draw the figure at scale 1 for the export** (the card's recommendation): the figure takes an `exportMode` for the instant of the export (set through an optional `prepare()` callback of `ExportButton` and cleared in a `finally`, as `withLightTheme` does for the theme), draws its texts and placement with `svgTextMetrics(1)`, and the exporter clones that frame. A (leave it) and C (scale the stamped sizes, rejected in the card) are not taken. The user's decision names the figure whose texts follow its scale (the GCF network); the card also lists the Track and the scatter "with T197 and T201", whose exports now follow the window only through the plot's width (the numbers are in the card's "Why"), and its "Done when" (the export of the same report taken at 1280 and at 390 px is the same file but for the date) covers every figure it lists: say in the report what was done for each.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T187)

`ExportButton` -> `utils/exportUtils.ts` clones the live figure, stamps the computed `font-size` of every element on the clone and places the clone, at its `viewBox` size (1100 units for the GCF network, 980 for the Track), on a sheet at least 1,200 px wide: the file shows the figure at scale 1. Until T187 the network's texts were `12.33` drawing units whatever the page, so the exported file was the same from any window. Since T187 a text is `12.33 / pxPerUnit` units, where `pxPerUnit` is the live figure's scale, and its layout is that of the live page, so the exported file carries the page's scale. Measured in T187 (`NC_007199.1m`, a node selected, the SVG export read from the Blob, headless Chrome 154):

| page the export is taken from | scale | `font-size` stamped on every family and id label | on the base build |
| :--- | :--- | :--- | :--- |
| 1280 px | 0.78 | 15.81 units | 12.33 |
| 390 px | 0.2709 | 45.51 units | 12.33 |

From a laptop the labels come out 28 % larger than before against the same figure, which reads well. From a phone-width window the labels are 3.7 times the base's, 4.1 % of the figure's width each (a 19-character id spans 47 % of the 1100-unit canvas): legible, in proportion to what the phone showed, and out of proportion for a figure that goes into a paper. T187's card accepted this ("a size in units that follows the live scale exports as the size it had on the page"); this card exists so the user can decide whether it should stay. T197 (the Track) will have the same property once its texts follow the scale, and so will every figure that adopts `svgTextMetrics`.

T197 (done) measured the Track, which does it differently: its canvas is as wide as its card, so a unit is a CSS px at every width and its texts keep their size, and the export is the live figure's own viewBox. From a 1280 px page the file is the base's (303 of 331 elements byte-identical, the other 28 `<text>` elements with the same attributes in another order; 83,079 bytes both). From a 390 px window it is the figure at that window's width: a 314-unit canvas (viewBox 314 x 453) centred on the 1296 px sheet, texts at 13.33 px, 77,995 bytes, where the base's file was the 980-unit figure from any window (83,079 bytes from 1280 and from 390 px). For the Track option B is one number: the export frame would draw `canvasWidth` 980 (`canvasWidthFor(null)`) instead of the window's, the way `withLightTheme` swaps the theme for the instant of the read.

T201 (done) measured the chemical-space scatter, drawn like the Track (the canvas is as wide as its card, up to 512 units, a unit is a CSS px): the base's export was the same file from any window (a 500 x 280 viewBox on a 1296 x 622 sheet, 11,930 bytes, texts 12.33 and 14.33 units). Now the file has the same 55 elements (23 `<text>`, 11 `<rect>`, 8 `<line>`, 5 `<circle>`), the same stamped `font-size` on every text (12.33 and 14.33 exactly: the scale is exactly 1), the same anchors and the same sheet width and figure offset (48, 112), but the figure is the card's size: from a 1280 px page a 448 x 250.95 viewBox on a 1296 x 593 sheet (12,445 bytes), from a 390 px window 316 x 190 on a 1296 x 532 sheet (12,287 bytes, the same from a dark page). The texts keep their size in the file; what follows the window is the plot's width and height.

## Task card

**T202 · Export a figure whose texts follow the scale at one reference scale, not the window's** — S · spec —

Files: `web/src/utils/exportUtils.ts`, `web/src/components/common/ExportButton.tsx`, `web/src/components/network/GcfNetworkGraph.tsx` (and, with T197 and T201, `GenomicTrackCanvas.tsx` and `ChemicalSpaceScatter.tsx`), `web/src/tests/exportSheet.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Options (a recommendation, open to the user):
- **A. Leave it** (today): the export is the figure as the window showed it. Nothing to do; the card is closed as decided.
- **B. Re-draw the figure at scale 1 for the export** (recommended): the figure takes an `exportMode` for the instant of the export (a state the `ExportButton` sets through an optional `prepare()` callback and clears in a `finally`, as `withLightTheme` does for the theme), draws its texts and placement with `svgTextMetrics(1)`, and the exporter clones that frame. The file is then the same from any window, with 12.33-unit labels placed for scale 1.
- **C. Scale the stamped sizes in the file**: the exporter divides the stamped `font-size` of a text by the live scale and re-places nothing. Rejected: the placement was computed for the live label size, so the labels would overlap.

Do (for B): 1. make the figure's text metrics and placement a function of a scale it is given (the live one, or 1 while exporting); 2. have the exporter wait for that frame, clone it and restore the live one; 3. export the same sample from 1280, 768 and 390 px windows and compare the three files (identical but for the date) and the rendered PNGs; 4. extend `frontendGuidelines.test.mjs` with the `prepare` / restore pair and its `finally`.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
```

Done when: the export of the same report taken at 1280 and at 390 px is the same file (but for the date), or the user chose A.

Commit: `fix(web): the export of a figure whose texts follow the scale is drawn at one reference scale`
