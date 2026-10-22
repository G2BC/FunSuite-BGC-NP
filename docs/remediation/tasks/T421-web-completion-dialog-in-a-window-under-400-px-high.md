# T421 · Web: the completion dialog in a window under 400 px high scrolls as a whole and takes its Close button with it

**Status:** todo

**Feature:** Five steps (web)

Web, phase 1 · effort S · depends on: T415 (its branch) · found by T415's live check (2026-10-22)

## Why this card exists

T415 made the completion dialog a native modal `<dialog>` whose header (icon, status badge, Close button), title and two actions do
not scroll and whose list of what the job produced is the one scroller (`role="region"`, `min-h-24`). At 320 x 640 px (the case the
decision named) and at every size from 390 x 844 to 1280 x 900 that holds: the Close button was in view in 70 of 70 runs after the
list was scrolled to its end. In a window under about 400 px high (a phone held sideways: 640 x 320 measured) the fixed part (a 48 px
header row, the title and sample, the actions, the paddings and gaps) plus the region's 96 px minimum is taller than the dialog's
`max-h-[90dvh]` (288 px at 320), so the dialog's own `overflow: auto` (the UA default) scrolls and the header scrolls with it: Close
is in view at scroll 0 and out of view after scrolling to the end (14 of 14 runs at 640 x 320, light and dark). It is still reachable
(Escape, Tab to it scrolls it into view, scrolling back up), so T415 left it; the base behaved the same way (its Close button was
`absolute` inside the scrolling box).

## Task card

Keep the Close button in view in a window under `@media (max-height: 500px)` (the number the app's other short-window rule uses:
`index.css` and `Navbar.tsx`, pinned by `frontendGuidelines.test.mjs`) without making the dialog smaller than it needs to be elsewhere.
Candidate, to be measured: under that query hide the decorative icon, take `p-4` and `gap-2`, and let the region shrink to `min-h-16`,
so the fixed part is about 220 px and the region keeps 64 px or more at 320 px of height; or make the title and the actions part of
the scroller in that query and keep only the header row (Close) fixed. Either one: no sideways scroll at 640 x 320, 568 x 320 and
667 x 375, the 12.33 px floor, 24 px targets, light and dark, the focus ring of the region still with room (T161), and the dialog still
scrolls nowhere at the sizes T415 measured. Extend `frontendGuidelines.test.mjs` (the classes) and re-measure with real key events
(Tab to the last control, Escape, Shift+Tab) as T415 did.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web): keep the completion dialog's Close button in view in a short window`

## Outcome

(empty until the card is run)
