# T421 · Web: the completion dialog in a window under 400 px high scrolls as a whole and takes its Close button with it

**Status:** done (t421-web-completion-dialog-short-window, this commit; the defect was still there and is fixed, measured in headless Chrome 157 with a completed job served by the real JobManager: 5 sizes x light and dark x mobile true and false x 3 job variants = 60 runs, all green; the limit below about 260 px high or narrow and short is T729)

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

**Verified against the current code first.** T415's fixed header, title and actions and its one scroller were still as the card describes, and T629 and T630
changed nothing in the dialog's size. Rendered on the base (the `ProgressPage` of T219's commit, a completed job with five warnings): at 640 x 360 the dialog
was 373 px of content in 320 and at 568 x 320 372 px in 284, so it scrolled as a whole (UA `overflow: auto`), Close was out of view after the dialog was
scrolled to its end (light and dark, 4 of 4 runs of each size), and a Tab to the list scrolled the header away (87 px at 568 x 320). At 1280 x 800 and
390 x 844 (and 320 x 640) it did not scroll. The defect was real; the card was not closed as already fixed.

**The fix** (`web/src/pages/ProgressPage.tsx`, classes only, under the app's one short-window query `[@media(max-height:500px)]`, the sticky header's): the
dialog takes `max-h-[calc(100dvh-1rem)]` (it keeps `max-h-[90dvh]` elsewhere), the padded column `gap-2 p-4`, the 48 px status icon (decorative,
`aria-hidden`; the badge says the state in words) is `hidden`, the two actions are `flex-row flex-wrap gap-2` with a `flex-auto` Download button and `py-2`
buttons (36 px targets; in a narrow window the pair wraps, never the words), and the list is `min-h-16` (it keeps `min-h-24` elsewhere). That is the layout
of T219's Fullscreen dialog (a header that does not scroll, one labelled scroller in a padded column) made compact for a short window. Tailwind draws an
arbitrary `[@media(...)]` variant after `sm:`, so the short-window rule wins at 640 x 360 (the test asks the installed engine).

**Measured after** (the card's sizes plus 667 x 375, 1280 x 800 and 390 x 844; the three job variants: clean, five warnings, a failed card and five
warnings with the longest heading; light and dark; `mobile` true and false; real `Input.dispatchKeyEvent` keys; scratch probe, may be wiped): Close, the
title and both actions in view at rest and after the dialog and the list are scrolled to their ends (60 of 60), the dialog does not scroll
(`scrollHeight == clientHeight`), the list keeps 85 to 114 px at 568 x 320 and 117 to 150 px at 640 x 360, no sideways scroll and `innerWidth` unchanged under `mobile: true`, the
smallest target 36 px, no text under 12.33 px, Tab walks Close, Download, Explore, the list and wraps; Shift+Tab from Close wraps to the list (in view); the
list's ring has 18 px of room on every side while it has the focus (`:focus-visible`); Escape closes it and the focus goes to `<main id="main-content">`.
At 1280 x 800 and 390 x 844 every rectangle of the dialog, header, buttons and list equals the base's (8 of 8 runs of the five-warnings job). Smallest height at which the dialog
does not scroll (steps of 20 px): 568 px wide 260 (280 with the longest heading), 480 px wide 300 (340), 360 px wide 340. Below that the UA's own scroll
is the fallback, as before: card T729.

**Tests:** a T421 block in `web/src/tests/frontendGuidelines.test.mjs` (the query equals the header's in `Navbar.tsx` and `index.css`, each class of the dialog, the
column, the icon, the actions, the two buttons and the list, nothing else hidden, one scroller, the order Close / title / actions / list; 26 mutants; and a test
that asks the Tailwind engine for the order and values of the short-window rules); the T415 scan's layout strings and the T304 content-box pattern follow the
new class strings. No dependency, no contract change.
