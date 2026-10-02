# T173 · Web: three focus-indicator gaps T161's sweep measured and left: the Progress terminal's header buttons at 320 px, a ring that sits beyond the viewport edge, and the SVG shapes whose ring the pixel method cannot read

Phase 4 · effort S-M · depends on: T161 (its sweep and its technique), T170 (the sticky header's scroll padding) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. If the work grows beyond ~10 files, stop, split the remainder into a new card, and commit what is done and green.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, T161 done)

T161 made the keyboard focus indicator visible on all four sides wherever an `overflow` ancestor clipped it (the sweep: Tab through 28 page states (the launcher with and without a staged genome, the six result pages, the explorer, the GCF network, About, Help, the seven inspector tabs of one BGC, eight Progress job states) with real key events at 1280, 390 and 320 px in both themes, 868 stops per configuration, and read the indicator from a screenshot: the best contrast over the pixels from 4 px inside to 5 px outside each side of the focused box, of the focused page against the same page with that element's own ring and outline switched off; a stop is under 3:1 when any side is). At 1280 and 390 px, light and dark, 0 HTML stops are under 3:1. What is left is not a clipped ring in the T161 sense:

1. **The Progress terminal's header at 320 px** (`ProgressPage.tsx`, the `LIVE STREAMING TERMINAL CONSOLE` header row): the `Autoscroll: ON` button is 99 x 45 px (its label wraps to two lines) and overlaps the 24 x 24 px `Copy terminal logs` button; both end 3.3 px and 0.3 px beyond the console panel's right edge, which is `overflow-hidden`, so the right side of their ring is cut. 2 stops in each of the 8 job states with a terminal (16 stops per theme). The row does not wrap or shrink; it needs `flex-wrap` / `min-w-0` on the title and `shrink-0` on the buttons, and this changes layout at 320 px only (T171's overflow of the same page is the neighbour). The stage cards of the completed-with-warnings state at 320 px read 1.0:1 on their bottom side for the same reason T171 describes: the page's own horizontal scrollbar covers the bottom 8 px of the viewport.
2. **A ring that sits beyond the viewport edge.** Chrome stops scrolling a focused element as soon as it touches the viewport edge, so the 2-4 px of its ring on that side are off screen. Stops whose ring zone lies beyond the top / bottom edge (light, 868 stops each; the far sides of a table row wider than the screen are not counted): 8 / 54 at 1280 px, 54 / 73 at 390 px, 57 / 94 at 320 px. `html { scroll-padding: ... }` fixes it for every control at once and is the same lever as T170's `scroll-padding-top` for the sticky header (110 px from 320 to 767 px, 155-177 px above): set both together (top = the header's height + 6 px at each width, bottom = 6 px).
   **State after T170 (2026-10-02):** the root rule exists. `index.css` has `html { scroll-padding-top: calc(var(--header-height, 0px) + 0.5rem) }` (`Navbar` writes `--header-height` from a `ResizeObserver`; the gap is 8 px, not the 6 px above; it is 0 in a window under 500 px high and while a header control has the focus), so the top half of this item is done for the page header, and the gene table's sticky header row has its own `scroll-pt-[calc(var(--thead-height,0px)_+_0.5rem)]`. The bottom edge is untouched, and its count did not fall: over T170's 14 744-stop probe (15 page-state and viewport configurations) the stops whose ring lies beyond the bottom edge were 292 on the base and 335 after T170 (a far control that Chrome centres now lands 59 px lower at 390 px, the middle of the area below the header, so forward Tab meets the bottom edge a stop earlier: of 318 sweeps 20 had fewer such stops, 43 more, 255 equal, never more than 4 apart). Add `scroll-padding-bottom: 0.5rem` (no variable needed) to that same `html` rule and re-measure; the `html:has(header :focus-visible)` and short-window rules zero only the top.
3. **SVG shapes** read under 3:1 on some side in the pixel sweep and are not a clipped ring: 24 / 20 (light / dark) stops at 1280 px, 32 / 29 at 390, 46 / 35 at 320, the same on the base build. They are 148 unnamed `a` elements inside the generated structure diagrams (tiny links drawn over the artwork), 31 points of the Chemical-space scatter (`ChemicalSpaceScatter.tsx`: `circle role="button"` that takes the global outline of its bounding box and carries the dead `focus:scale-130`, T163) and 6 GCF network nodes (their own `SvgFocusRing` over a translucent family hull). T143 already said the pixel method cannot read these; read the computed outline or stroke instead, and decide per kind whether the indicator is needed (the structure links are decoration the node list reaches) or must be redrawn.

## Task card

**T173 · Close the three gaps** — S-M · spec —

Files: `web/src/pages/ProgressPage.tsx`, `web/src/index.css` (the root `scroll-padding`), `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/src/components/network/GcfNetworkGraph.tsx`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
1. Reproduce each on the base build with T161's sweep recipe (scratch copy of the demo `NC_007199.1`, Progress states from a real `JobManager` answered with `Fetch.fulfillRequest`, headless Chrome 154, real Tab key events, the screenshot method above).
2. Terminal header: let the row wrap under the title below `sm` and keep both buttons 24 x 24 px or larger and inside the panel; bounding rects at 1280, 1024 and 768 px unchanged against the base build.
3. `scroll-padding` on the root (with T170): the focused control keeps 6 px of room above and below its ring and is never left under the header; check Shift+Tab as well as Tab.
4. SVG shapes: read the computed outline/stroke of each kind in the render, then fix or document it.
5. A source test for each.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8173 --no-browser   # RESULTS = a copy of the demo results
```

Done when: no HTML stop is under 3:1 at 320 px and none has its ring beyond the viewport edge at 1280, 390 and 320 px, light and dark; the SVG kinds are each fixed or recorded with their measured indicator; the tests and the build pass. Say what was not checked.

Commit: `fix(web): focus ring room at the viewport edge and in the terminal header at 320 px`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
