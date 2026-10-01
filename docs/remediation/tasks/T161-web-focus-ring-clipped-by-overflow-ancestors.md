# T161 · Web: the keyboard focus ring is drawn but clipped by an `overflow` ancestor on 3 of its 4 sides in the launcher's run list, the Help accordions, the table rows, the Progress terminal and the narrow navbar (found in T143's live sweep; the same on the base build)

Phase 4 · effort S-M · depends on: T143 (the ring and its scan) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T143)

T143 moved the focus ring to 3:1 (cyan-700 on light, cyan-400 on dark) and checked it in headless Chrome 154 by tabbing through every page with real key events and reading the indicator from a screenshot (the pixel next to each side of the focused element, composited, against the surface 9 px away). 503 of 509 HTML tab stops (1280 px, light, the demo sample `NC_007199.1`) measured under 3:1 on the base build and 12 on the branch (19 at 390 px, in dark mode too: the same set); the ones that remain are not a colour problem. In each, the ring (a box-shadow) and the global outline are drawn in the right colour but an ancestor with `overflow: hidden/auto/scroll` clips them, so only one side (or none) is visible, the same on the base build. `box-shadow` and `outline` are painted outside the border box and an `overflow` ancestor clips everything outside its own padding box (an `overflow-y: auto` also clips on x). WCAG 2.2 SC 2.4.11 (Focus Not Obscured, AA) and the 3:1 of SC 1.4.11 both fail for a focus indicator that is mostly cut off. Measured instances, light and dark, 1280 px unless noted:

- **Launcher, "Completed Runs" list** (`web/src/pages/HomePage.tsx`, the `space-y-1.5 max-h-32 sm:max-h-36 overflow-y-auto scrollbar-thin pr-1` div around the `Load completed run for sample ...` buttons): ring visible on the right only (1:1 on the other three sides).
- **Help page accordions** (`web/src/pages/HelpPage.tsx:252-258`, a `rounded-2xl overflow-hidden` card around a full-width `<button>`): 6 buttons, ring visible on at most one side.
- **Table rows with `tabIndex`** (`<tr>` in `explorer/BgcDataGrid.tsx:87`, `structure/CatalyticDomainTable.tsx:72`, `inspector/GeneFeatureTable.tsx:202`): inside an `overflow-x-auto` wrapper that touches the rows, only the top (or bottom) edge shows.
- **Progress terminal** (`web/src/pages/ProgressPage.tsx`, the `h-80 overflow-y-auto` log scroller inside the `overflow-hidden rounded-3xl` console): Chrome focuses a keyboard-reachable scroller and its outline shows on the top edge only.
- **Navbar at 390 px** (`web/src/components/layout/Navbar.tsx:196`, `<nav ... overflow-x-auto ...>`): the tabs that sit in the scrolled strip show no ring above and below (measured on "Step 2", "Step 4").

## Task card

**T161 · Make the focus ring of those controls visible all around** — S-M · spec —

Files: the files named above (`HomePage.tsx`, `HelpPage.tsx`, `BgcDataGrid.tsx`, `CatalyticDomainTable.tsx`, `GeneFeatureTable.tsx`, `ProgressPage.tsx`, `Navbar.tsx`), `web/src/tests/frontendGuidelines.test.mjs`.

Do (the options are the card's, decide per instance by looking at the render; each must keep every element's bounding box, so no padding is added to a scroller unless the layout A/B stays at 0 moved):
1. **`focus-visible:ring-inset`** (an inset box-shadow, painted inside the border box so no ancestor can clip it) on the full-width children of a clipping container: the Help accordion buttons and the launcher's run buttons. `ring-offset-*` does not combine with `ring-inset`.
2. **Table rows**: an inset ring on the `<tr>` (verify that Chrome, Firefox and Safari paint a `<tr>` box-shadow; if not, move the focus ring to the first cell or make the row's first/last `<td>` carry it), or `outline-offset: -2px` on the row.
3. **Terminal scroller and the navbar strip**: an inset ring too, or `outline-offset` negative; for the navbar give the strip `py-1` room only if no element moves.
4. Extend the test scan: an element with a focus ring whose nearest `overflow-*` ancestor in the same file clips (`overflow-hidden`, `overflow-x/y-auto`) must use `ring-inset` (a static check cannot see the ancestor in another file: say so in the test and list those by hand).

Verify:

```bash
npm --prefix web test && npm --prefix web run build
# rendering: Tab to each control in headless Chrome and read the indicator on all four sides from a screenshot (T143's ringsweep recipe: the pixel 3 px outside each side midpoint against the surface 9 px away); every side >= 3:1, light and dark, 1280 and 390 px
```

Done when: every instance above shows a ring on all four sides at 3:1, light and dark, 1280 and 390 px, with 0 elements moved against the base build, and the tests and the build pass. Say what was not checked (Safari/Firefox paint of a `<tr>` shadow).

Commit: `fix(web): keyboard focus ring no longer clipped by overflow ancestors (inset ring on full-width controls)`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
