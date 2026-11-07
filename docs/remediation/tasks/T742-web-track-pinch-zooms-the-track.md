# T742 · Web: a two-finger pinch over the genomic track zooms the page, not the track (split off from T209)

**Status:** closed (the user's answer of 2026-11-07, board decision 84: option A, the track keeps T209's one-finger pan and its zoom buttons and keys; nothing built)

**Feature:** Genomic track

Phase 4 · effort S · depends on: T209 · decision for the user (below)

## Why this card exists

T209 made the genomic track pan with one finger (Pointer Events; the box has `touch-action: pan-y pinch-zoom`). The card's second half, "two pointers zoom about
their midpoint", was left out on purpose (the orchestrator's brief: one finger): with `pinch-zoom` kept in `touch-action`, a two-finger gesture over the track is
the browser's page zoom, the browser sends `pointercancel` and the track's drag ends, so a pinch does not zoom the track. The zoom buttons and the `+` / `-` / `0`
keys (a physical keyboard) do.

## Decision needed

A track pinch means giving up the page's own pinch-zoom over the track's box (`touch-action: pan-y` alone: the browser then hands both pointers to the handlers),
and WCAG 2.2 SC 1.4.4 (Resize Text) is why T209 kept it. Options: (A) leave it as T209 built it (the track zooms with its buttons; the page pinch-zooms over it);
(B) `touch-action: pan-y`, a two-pointer zoom about the midpoint with the span limits of `handleZoom` (`ZOOM_MIN_SPAN_BP`, four times the cluster), a pure
`pinchView(view, startDistancePx, distancePx, midpointPx, canvasWidth, limits)` in `utils/trackLayout.ts` with oracles and mutants, and the page's zoom still
reachable from the browser's own zoom controls; (C) B only inside the card once it has the focus. Recommendation: A, unless the user wants the gesture.

## Files (for B or C)

`web/src/components/visualizer/GenomicTrackCanvas.tsx`, `web/src/utils/trackPointer.ts` (a second holder), `web/src/utils/trackLayout.ts`, `web/src/tests/trackPointer.test.mjs`,
`web/src/tests/trackLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs` (the T209 block pins `touch-pinch-zoom`).

## Decided (the user, 2026-11-07, board decision 84)

The user's answer: "A". The track is left as T209 built it: one finger pans it, its buttons and the `+` / `-` / `0` keys zoom it, and a pinch over it is the
page's own zoom (`touch-action: pan-y pinch-zoom`, WCAG 2.2 SC 1.4.4). Options B and C are not built.
