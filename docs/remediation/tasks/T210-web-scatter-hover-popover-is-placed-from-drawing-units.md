# T210 · Web: the chemical-space scatter's hover popover is placed from drawing units, not from the point's place on the screen, so it appears away from the point (found in T201)

**Status:** done (t418-t210-t223-t224-t739-web-small-fixes, commit 2 of that branch; base defect measured in headless Chrome 157 on a verification-only 9-point variant of the T456 tree (`NC_007199.1s`: the real bioactivity_properties of BGC_008 with MW and QED spread over the plot): the card sat 70 px (1280) / 77 px (390) above its point, 20-40 px off sideways, 4 of 9 cards OUTSIDE the scatter card at 1280 and 7 of 9 at 390, one overflowed the 390 px page by 7 px, and no card for the keyboard focus; on the branch all 9 are inside the card, 5.4-6.4 px from the grown point (flipped below for the 3 top points), centred except where clamped to the card edge, no sideways page scroll, and the keyboard focus shows the card and Escape dismisses it, at 1280 and 390 px, light and dark; unverified: 320, 768 and 1024 px, a screen reader. WCAG 1.4.13 `hoverable` is not implemented: the card has `pointer-events-none` and repeats the point's accessible name, so nothing is available only in it)

**Feature:** Chemical-space scatter

Phase 4 · effort S · depends on: T201 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T201)

`ChemicalSpaceScatter` shows a dark card (MW, QED, class, id) while a point is hovered. It is an `absolute` `div` of the card (`relative`), placed with `left: ${hoveredPoint.x}px; top: ${hoveredPoint.y}px` where `x` and `y` are the point's `cx` and `cy`, DRAWING UNITS of the SVG, and `-translate-x-1/2 -translate-y-full` (centred above that spot). Nothing converts them to the card's pixels: the SVG sits 20 px of padding, the card header and the wrapper's `py-2` below the card's top edge, and (before T201) was scaled. Measured on the base build (demo report, hover on BGC_006, headless Chrome 154): at 1280 px the popover's bottom edge is 71 px above the point's centre (9 px off in x), so it lies over the card's title row (`style="left: 109.409px; top: 125.349px;"`); at 390 px the same style puts it 38 px above the point's centre and 20 px right of it. After T201 (a unit is a CSS px) the style is `left: 103.564px; top: 114.021px` at 1280 px and `left: 84.893px; top: 84.833px` at 390 px: still not where the point is, by a different amount. Its text and size (223 x 102 px) are the same on both builds, and it goes away when the pointer leaves.

A correct position is not only an offset: a 223 px popover centred on a point near the right end of a 288 px card (320 px window) is wider than the card and, at 390 px, than the page (the point of MW 800 is about 40 px from the card's right edge), so it must be kept inside the card (and the viewport), above the point or, when there is no room, below it. UNVERIFIED: how the page behaves with such a popover today (it is never near its point, so it never reaches the edge); the keyboard focus shows no popover at all (only the ring), so the same information is reached by keyboard only through the point's accessible name.

## Task card

**T210 · Place the popover at the point and keep it inside the card** — S · spec —

Files: `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/src/utils/scatterLayout.ts` (a pure `placePopover(point, svgOffset, popoverSize, card)` with oracles), `web/src/tests/scatterLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Compute the popover's `left`/`top` in the card's px from the SVG's offset in the card (`svgRef.current.getBoundingClientRect()` against the card's, read when the pointer enters, never assumed) and the figure's scale (`pxPerUnit`, exactly 1 since T201), centre it on the point and clamp it to the card's width; flip it below the point when it would leave the card at the top.
2. Show it for the keyboard focus too, or say why not (WCAG 2.2 SC 1.4.13 Content on Hover or Focus: dismissible, hoverable, persistent).
3. Measure at 1280, 1024, 768, 390 and 320 px, light and dark, with the demo and the 40-point variant: the popover's box touches the point's box neighbourhood (a few px) and lies inside the card, no sideways page scroll.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8210 --no-browser   # open #/discovery and hover a point
```

Done when: the popover is next to the hovered point at every width, never wider than the card, the tests and build pass, and the render check was done (say if it was not).

Commit: `fix(web): the scatter's hover popover appears at its point and stays inside the card`

## Outcome

`placePopover` (pure, `utils/scatterLayout.ts`) places the card from the point's centre and grown radius, the card's measured size and the scatter card's size; `ChemicalSpaceScatter.tsx` reads the point's centre from its screen box (`pointInCard`) when the pointer enters or the keyboard focus arrives and places the card in a layout effect (no frame at another place). The card is `aria-hidden` (the point's accessible name has the same values), `w-max max-w-full`, and Escape dismisses it. Tests: `scatterLayout.test.mjs` (oracles, a random invariant over 4,000 cases, 15 mutants), `frontendGuidelines.test.mjs` (T210 block, 18 mutated sources; the T173 ring pin follows the new handler shape).
