# T734 · The web: a route opened from the navigation strip keeps the scroll offset of the page it leaves

**Status:** todo (split from T456, 2026-11-07; needs a decision, see below)

**Feature:** Web routing

Web · effort S · depends on: T456 (done: `web/src/utils/openBgc.ts`)

## Why

T456 made every link to a BGC's page land by one rule (`utils/openBgc.ts`, `bgcLanding`). The navigation strip's other tabs are not links to a BGC and were left alone: the app routes by
`location.hash`, a route change keeps the window's scroll offset, and the new page opens as far down as the old one was, clamped to its own height. Measured in headless Chrome 157 on a 9-BGC
tree (the one of T456, 1280 x 600 px, the strip's tabs clicked with a real mouse after scrolling to the bottom of the Dashboard):

| from | tab clicked | scroll offset before | after |
| --- | --- | --- | --- |
| Dashboard (`#/dashboard`) | BGC Explorer | 2,077 px | 1,120 px (the Explorer's own maximum) |
| Explorer | GCF Network | 1,120 px | 1,055 px |
| GCF Network | Step 2: BGC Annotate | 1,104 px | 1,039 px |

So a person who has read to the bottom of one page opens the next one at its bottom, with its head (the organism panel, the page's title and counts) out of view. Back and Forward are not
affected: the browser restores the offset of the entry it returns to, and must keep doing so.

## Decision needed

Whether a click on a tab of the strip lands at the top of the page it opens (the same rule T456 gave a link to a BGC), from every page, or keeps the offset when the person changes between two
pages of the same step (for example the Explorer and the Dashboard). The recommendation is the top, always: a different page has different content, and the strip is sticky, so a person who wants
to stay where they are has not clicked a tab. `bgcLanding`'s `stay` exists only for a sibling cluster on the page that is open (Prev / Next BGC, the track's keys).

## Task (after the decision)

1. One place that lands the window for the strip's tabs (`Navbar.tsx` `renderNavButton`'s click, `utils/openBgc.ts`'s module or a sibling `utils/landAtTop.ts` that `openBgc.ts` also uses), `scrollTo` instant, never
   from a route change (so Back and Forward keep their restored offset).
2. `frontendGuidelines.test.mjs`: T456's scan already fails a scroll of the window outside `utils/openBgc.ts`; extend its owners list or move the one `window.scrollTo` into the shared helper.
3. A render check of every tab of the strip at 1280 and 390 px, light and dark, against the base (the probe of T456's outcome: `web/src/tests/`-free, scratch only).

## Verify

`npm --prefix web test` · `npm --prefix web run build` · the render check of step 3.
