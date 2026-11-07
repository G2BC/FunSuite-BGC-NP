# T729 · Web: the completion dialog in a window under about 260 px high, or narrow and short, still scrolls as a whole

**Status:** todo

**Feature:** Five steps (web)

Web, phase 1 · effort S · depends on: T421 (its branch) · split from T421 (2026-11-07)

## Why this card exists

T421 made the completion dialog's fixed part compact under `[@media(max-height:500px)]` (no decorative icon, `gap-2 p-4`, the actions in
one row that wraps, `py-2` buttons, a list of `min-h-16`, a dialog of `max-h-[calc(100dvh-1rem)]`), so that Close, the title and the two
actions are in view and the dialog does not scroll as a whole at 640 x 360, 568 x 320 and 667 x 375. It stops where the fixed part plus the
list's 64 px no longer fit the dialog. Measured on T421's build (headless Chrome 157, a scratch sweep in steps of 20 px of height: a completed job served by the real
`JobManager`, light theme, the smallest height at which `dialog.scrollHeight <= clientHeight`):

| window width | clean job | five warnings | a failed card and five warnings (longest heading) |
| --- | --- | --- | --- |
| 568 px | 260 | 260 | 280 |
| 480 px | 300 | 300 | 340 |
| 360 px | 340 | 340 | 340 |

Below those heights the dialog's own `overflow: auto` (the UA default) scrolls it as a whole and the header scrolls with it: Close is in view
at scroll 0 and out of view after scrolling to the end, as it was at 640 x 320 before T421. It is still reachable (Escape, Tab, scrolling back
up). Two real cases are under the line: iOS Safari in landscape on a small iPhone, where the visible viewport is under 260 px high with the
toolbars shown, and a phone in portrait with the browser's chrome and an on-screen keyboard from another app.

## Task card

Decide, by measuring, how the dialog behaves under those heights. Options: (a) under `max-height: 300px`, make the title block and the
actions part of the one scroller and keep only the header row (badge and Close) fixed; (b) let the list shrink to `min-h-0` there (a list of
under 64 px is still a labelled region with a tab stop, and Close and the actions never leave the view); (c) a sticky header row inside the
dialog's own scroll, which T170's list of sticky bars must then name. Whatever is chosen: Close in view after the dialog and the list are
scrolled to their ends at 568 x 240, 480 x 280 and 360 x 300, light and dark, no sideways scroll, the 12.33 px floor, 24 px targets, the focus
ring of the list with room (T161), Tab wrapping, and every rectangle at 1280 x 800, 390 x 844, 640 x 360, 568 x 320 and 667 x 375 equal to
T421's. Extend the T421 block of `frontendGuidelines.test.mjs`.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web)(T729): keep the completion dialog's Close button in view in a very short or narrow window`
