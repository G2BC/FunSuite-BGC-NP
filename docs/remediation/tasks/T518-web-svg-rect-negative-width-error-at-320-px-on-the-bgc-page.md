# T518 · Web: an SVG `<rect>` gets a negative width at 320 px on the BGC page (console error)

**Status:** done (t518-web-svg-rect-negative-width, this commit; reproduced in headless Chrome 157 at 320 px on every BGC tab, fixed at its cause and in the pure helper, 0 console errors on the same matrix after; web tests 2909 (2891 pass, 18 skipped for lack of a local results tree), `npm run build` passes; the Af293 BGC_044 page of the card was not available here, see Outcome)

**Feature:** web · BGC page figures (genomic track / mini-map), found while checking T505 · small, no decision needed

Web · effort S · depends on: none

This file is self-contained. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout; the running frontend never shows mock data; every UI change keeps the dual-theme, typography and accessibility rules of `AGENTS.md` and extends `web/src/tests/frontendGuidelines.test.mjs`; set this file's `**Status:**` line.

## What was seen

In headless Chrome at a 320 px window (mobile emulation), opening the BGC page of `BGC_044_NC_007199.1` of the Af293 tree (`#/bgcs/BGC_044_NC_007199.1?tab=annotate`, GCF_000002655.1, served by `funsuite view`) logs, at load, two console errors:

```
Error: <rect> attribute width: A negative value is not valid. ("-99.31147540983602")
Error: <rect> attribute width: A negative value is not valid. ("-5.176470588235304")
```

It is **not** caused by T505: the same two errors appear on the base build (`origin/main` `12812f3c`, built from `git archive` into a scratch directory and rendered in the same Chrome), the T505 components draw no SVG, and the page is 320 px wide with no sideways scroll (`scrollWidth` 320). It is not seen at 390 and 1280 px. By the time the page has settled no `<rect>` with a negative `width` attribute is left in the DOM, so it is a first-frame value (a layout read before the canvas width is measured, T197).

## Task

1. Find the rect: the candidates are the `<rect>` elements of `components/visualizer/GenomicTrackCanvas.tsx` (lines 448, 490, 1255, 1267, 1275, 1326 at `12812f3c`) and `MiniMap.tsx`. Record a `Runtime.evaluate` / MutationObserver capture that names it.
2. Clamp the width where it is computed (`Math.max(0, ...)`), or fix the first-frame read, in the pure helper that owns the number (`utils/trackLayout.ts`) with an oracle in `trackLayout.test.mjs`.
3. `frontendGuidelines.test.mjs`: a scan that fails a `<rect width={...}>` whose expression is a subtraction with no `Math.max(0, ...)` in the same file, with mutants.

## Verify

```bash
npm --prefix web test
npm --prefix web run build
```

Render at 320, 390 and 1280 px (light and dark) and read the console: no `<rect> attribute width` error.

Commit: `fix(web): no negative SVG rect width at 320 px (T518)`

## Outcome

**Cause (the card's guess, "a first-frame value, a layout read before the canvas width is measured", was right in kind and wrong in place).** The rect is the clip path of Track 3's data area in `GenomicTrackCanvas.tsx` (`<clipPath id="track3-data-area-...">`, `width={canvasWidth - toolDataMinX}`); a `setAttribute` hook installed before load names it (`parent` the clip path, `x` equal to `toolDataMinX`, the stack ends in React's `commitUpdate`: an UPDATE of an existing rect, not its creation). `useSvgPxPerUnit` kept the last reading whatever the `deps` it was taken under. The first render draws the 980-unit viewBox in a 244 px card (a reading of 0.249); the layout effect then gives the canvas the card's 244 units; the render that follows, which the browser never paints but whose DOM React commits, has `canvasWidth` 244 and the scale of 980: `svgTextMetrics` makes a monospace character 32 units wide instead of 8, `toolDataStart` is `14 + 9 x 32.13 + 8 = 311.18` for the 9 characters of "antiSMASH", and `244 - 311.18 = -67.18032786885243`, the logged value (the denominators of the values, 61 and 17, are those of a 244 px and a 238 px card: -67.18 = -4098/61, -80.47 = -1368/17; the card's own -99.31 is -6058/61). The layout effect then reads the scale again (1.0) and the settled DOM is right, which is why no negative `width` was left in the DOM. At 390 px it needs a tool name of 12 characters or more (scale 0.32, 25 units a character), at 1280 px the canvas stays 980 and the first reading is already 1.

**Fix.** (1) `utils/svgScaleReading.ts` (new, pure): a reading carries the `deps` it was taken under and `scaleUnder(reading, deps)` answers 1 for any other (the hook's own documented value before its first reading); `utils/useSvgPxPerUnit.ts` stores `{ scale, deps }` and returns `scaleUnder(...)`, so no commit draws a new viewBox at the previous viewBox's scale (the GCF network and the scatter use the hook too: their settled SVG is byte for byte the base's, below). (2) `utils/trackLayout.ts` `dataAreaRect(canvasWidth, dataMinX)` owns the clip rect and its width is `Math.max(0, ...)`: a tool name longer than the canvas (a 36-character name in a 244-unit canvas, `-66` in the DOM at settle on a verification variant) leaves a data area of no width, which is not an error. (3) `frontendGuidelines.test.mjs` fails a `<rect width={...}>` that is a subtraction with no `Math.max(<literal >= 0>, ...)` (an identifier is followed to its `const`); `RECT_WIDTH_ALLOWED` lists the two that are safe by construction (a tool-evidence bar `pw`, x2 >= x1 + 4; a sequence-track band, x2 >= x1 + `BOX_MIN_PX`), each with the guard line pinned in its file. The card's `height` is not scanned (MiniMap's `height - 2` is a prop with default 34).

**Console errors and warnings seen, per tab and width** (headless Chrome 157 via CDP, `Log.entryAdded` + `Runtime.consoleAPICalled` + `exceptionThrown`, a React DEVELOPMENT build so its warnings would show, the demo `NC_007199.1` tree of 9 BGCs served by `funsuite view`, BGC_001 / BGC_003 / BGC_008, tabs `consensus` (Step 1), `annotate`, `structure`, `classification`, `bioactivity`, `mobilome` (Starship Machinery), `synteny`, each a fresh load, light): BEFORE, 320 px: exactly one error on each of the 21 loads in mobile emulation (`-67.18032786885243`) and each of the 21 in desktop emulation (`-80.47058823529414`, a 238 px canvas: the 6 px scrollbar), the same on all seven tabs (the figure is above the tabs); 390 px and 1280 px: 0 of 42 and 0 of 42; no other error or warning on any tab or width. A width sweep of BGC_001 and BGC_002 (consensus, 240 to 1024 px): errors at 240, 260, 280, 300, 320, 340, none from 360 px up. AFTER (same matrix): 0 errors on 126 of 126 light loads, 63 of 63 dark loads (320, 390, 1280 px, mobile emulation), 27 of 27 loads of all 9 BGCs, and 0 of 26 on the sweep, 0 negative `width` set by `setAttribute` in any of them. A verification-only variant (tool names of 21 and 36 characters) failed before at 390 px (`-232`, `-606`) and at 320 px (`-452`, `-934` and the persistent `-66`) and is clean after, light and dark, mobile and desktop emulation. The only other console message anywhere is a 404 `Failed to load resource` on `#/dashboard` of this tree (no final-output file), the same before and after, not this card.

**Layout A/B** (base build and fix build served from two trees, same Chrome, 320 / 390 / 768 / 1280 px, `main svg` outer HTML with `useId` normalised and the rect of every element of `main`): BGC page (Step 1 and Step 2 tabs), GCF network, Bioactivity & Properties and Discovery pages (with a scatter: 7 verification-only MW / QED values on a scratch copy), Dashboard: every SVG identical, 0 elements moved (one GCF network state at 390 px moved 5 boxes once and 0 on a repeat with 2 runs of each build). Mutants on the real sources, each caught by the tests: the hook back to the held number, the clip rect back to the subtraction, `dataAreaRect` without its floor.

**Unverified.** The Af293 `BGC_044_NC_007199.1` page of the card (the Af293 results tree is not in this worktree's reach): the card's second value (`-5.17647...`, a 272 px canvas) was not reproduced, the demo tree gives one error a page; by the mechanism no frame, transient or settled, has a negative clip width now, but the claim for that page rests on the mechanism and the helper's floor, not on a render of it. Firefox and Safari (Chrome-only measurement; the fix is in React state, not in a browser API). The PNG/SVG export (its reference instance does not use the hook).
