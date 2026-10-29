# T518 · Web: an SVG `<rect>` gets a negative width at 320 px on the BGC page (console error)

**Status:** todo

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
