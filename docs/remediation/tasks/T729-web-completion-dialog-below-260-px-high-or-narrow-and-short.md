# T729 · Web: the completion dialog in a window under about 260 px high, or narrow and short, still scrolls as a whole

**Status:** done (branch t729-t731-web-small-batch, the `fix(web)(T729)` commit; option (c) chosen by measurement: the dialog's header row, badge and Close, is pinned with `sticky` as the dialog's first child; verified in headless Chrome 157 at 568 x 240, 480 x 280, 360 x 300 and 360 x 200, light and dark, a clean job, one with five warnings and one with a failed card, and the five reference sizes equal to T421's to 0.05 px; `npm --prefix web test` and `run build` in the final gates; not verified in Safari or Firefox, whose sticky and focus-scroll behaviour was not run)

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

## Outcome

*2026-11-07, branch t729-t731-web-small-batch.*

**Chosen: (c), a pinned header row, measured against (b) and (a).** The same sweep as the card's (headless Chrome 157, a completed job served by the real `JobManager`, steps of 20 px of height, the smallest height at which `dialog.scrollHeight <= clientHeight`) reproduced the card's table on T421's build. Then:

- **(b), the list shrunk to `min-h-0`, was refused.** The list is `p-4` inside a 2 px border, so it never shows less than 34 px of box; under 64 px it shows no line of text at all (a tab stop that shows nothing). From the measured fixed part (168 px of the 220 px at 568 x 240; about 250 px of the 280 px at 360 x 300 with five warnings) the list would have been about 52 px and about 30 px high, a box with no line of text in it.
- **(a), the title and the actions in the one scroller under a fixed header row, was refused.** It needs a second structure in the markup (the scroller would hold the dialog's heading under a region labelled "what the job produced", or the layout would change in the tall windows), and it moves the actions into the scroll where T304 and T421 keep them fixed.
- **(c), a sticky header row inside the dialog's own scroll, is the layout the dialog already has plus one pinned row.** `ProgressPage.tsx`: the header row (badge, Close; the decorative icon stays hidden in a short window) is lifted out of the padded column and is the dialog's first child, `sticky top-0 z-10 shrink-0`, opaque in the dialog's own pair (`bg-white dark:bg-dark-900`), padded by itself as the column was (`px-6 pt-6`, `sm:px-8 sm:pt-8`, short `px-4 pt-4`). Being a direct child of the scroller, sticky holds for the whole scroll whatever the column's height is (a header inside the column would have stopped sticking once the scroll exceeded the column's own height, which a window of 200 px reaches). `z-10` is needed because the Download button has a `transform` and so paints above an earlier z-auto sibling.

Two details the scroll needed, both found by measuring: (1) the 16 px under the list were the column's `pb`, and padding under a shrunk flex column is not scrollable overflow, so a list scrolled to the end sat flush with the dialog's border and its focus ring was cut (room 1 px); they are now an `after:block after:h-2 after:shrink-0` flex item of the column (8 px plus the gap above it equals the padding the column had at all three sizes), and the list's ring has 17 px of room; (2) `scroll-pt-24` (`scroll-pt-[4.5rem]` in a short window) is the header row plus the ring plus a wrapped badge, so a Tab to the Explore button or the list does not end under the pinned row (0 of 8 stops under it, light and dark, `mobile` true and false), and `scroll-pb-4` leaves a focused list its ring (before it the focus scroll left it flush with the bottom edge: the T421 build had `!` for the list stop).

**Measured** (final build): at 568 x 240, 480 x 280 and 360 x 300 (clean, five warnings, a failed card with five warnings; light and dark; `mobile` true and false) Close is in view at rest and after the dialog and the list are scrolled to their ends, the actions are in view after the scroll, no sideways scroll, no text under 12.33 px, the smallest target 36 px, Tab and Shift+Tab wrap with every stop in view and none under the pinned row, Escape returns the focus to `<main>`. At 360 x 200 Close is in view at both ends of the scroll (T421's build lost it), and at 360 x 160 the actions are reachable by scrolling. **Nothing moves where the dialog fits:** every named element's rectangle at 1280 x 800, 390 x 844, 640 x 360, 568 x 320 and 667 x 375, light and dark, three job variants (30 states, about 2,200 elements) equals T421's build's within 0.05 px; only the two wrapper boxes differ (the old padded column became the header row and the new column).

**Limit:** a window under about 140 px high at 360 px wide cannot hold even the pinned header row and a line of the dialog (not a case any device has; 400 % zoom of a laptop window is 320 x 256 CSS px).

`frontendGuidelines.test.mjs`: a new T729 block (the header row first, pinned, opaque in the dialog's pair, padded as the column was at the three sizes, the column's top padding the old gap, no padding below, the `::after` item arithmetic, the scroll paddings against the header row's height; 23 mutants; the installed Tailwind engine draws the pinned row, the scroll paddings and the `::after` rules after the variants they override), the T421 and T415 blocks follow the new class strings, and T170's list of sticky bars names the dialog's header row.
