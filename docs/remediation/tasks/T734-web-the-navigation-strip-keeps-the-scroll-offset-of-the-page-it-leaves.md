# T734 · The web: a route opened from the navigation strip keeps the scroll offset of the page it leaves

**Status:** done (t418-t210-t223-t224-t739-web-small-fixes, commit 6 of that branch; DECIDED by the user on 2026-11-07, board decision 83: every tab of the navigation strip opens its page at the top, the card's recommendation; measured in headless Chrome 157 on the 9-BGC NC_007199.1 tree, from the bottom of the Dashboard (2,001 px at 1280, 3,499 px at 390), a real click on each of the 11 visible tabs, light and dark: the base landed at the page's clamped bottom (e.g. 1,020 for BGC Explorer, 1,179 for BGC Annotate, 1,808 for How to Use, 3,499 for About Pipeline at 390; only BGC Visualizer reached 0), the branch lands at 0 for all 11 in the four states; Back restored the Dashboard's offset and Forward the next entry's, as on the base; unverified: 320, 768 and 1024 px, a keyboard activation of a tab, which goes through the same onClick)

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

## Outcome

`utils/openBgc.ts` gained `openPage` / `pageOpener` (navigate, then the one `window.scrollTo`, instant) and an `OpenedFrom` argument of `openBgc` (`'strip'` lands at the top whatever `bgcLanding` says, so the BGC Visualizer tab lands at the top even on that cluster's own page). `Navbar.tsx` sends every strip tab and the header's own buttons (brand, run pill, About Pipeline, How to Use: the same pages as the two last tabs below md) through `goTo = pageOpener(navigate)`; Prev / Next BGC and the track's keys still use `bgcLanding`'s `stay`; nothing listens to the route, so Back and Forward keep the browser's restored offset. Tests: `openBgc.test.mjs` (the strip's rows, every page route, the browser path, 7 mutants), the T456 block of `frontendGuidelines.test.mjs` (the Navbar wiring: no direct `navigate(`, five `goTo` calls, 6 mutated sources; the T154 header pins follow `goTo`).
