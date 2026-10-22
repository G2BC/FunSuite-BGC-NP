# T412 · Web: "Ask the server again" in the BGC-level rows drops the keyboard focus

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T350 (its endpoint and the hook), T352 (`RowsStateNote`, the one place the refusal is drawn)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the two components it names.

## Why this card exists (found by T352 on 2026-10-22)

The BGC Annotate tab asks the server for a BGC's BGC-level evidence rows when it shows the BGC (T350,
`utils/useBgcContextRows.ts`). When the server refuses, the rows section says so in the server's words and offers a button,
"Ask the server again" (`components/annotation/RowsStateNote.tsx`, drawn by `BgcEvidenceRows`). Pressing it asks again and the
section turns to "loading"; **the button is not drawn in that state, so the element that had the keyboard focus leaves the
page and the focus falls on `<body>`** (WCAG 2.2 SC 2.4.3 Focus Order: a keyboard user is back at the top of the page after
the key press).

Measured by T352 in headless Chrome 155 on the NC_007199.1 tree, BGC_006, the `annotation-context` answer rewritten to a 400
for the first request: after `button.focus(); button.click()` and the rows arriving, `document.activeElement` is `BODY`, on
T350's tip and on T352's branch alike (so it predates T352).

T352 gave the same button the drawer of a gene's evidence (`AnnotationEvidenceDrawer`) and fixed it there: `GeneRoleTable`
passes `askAgain`, which calls the hook's `retry` and then `drawerRef.current?.focus()`, because the drawer is a
`tabIndex={-1}` section that stays through every state. The BGC-level rows section (`BgcEvidenceRows`) is a plain
`<section aria-labelledby>` with no focus target of its own, so the same fix needs one.

## Task

Give the BGC-level rows' retry a place to put the focus that stays through loading, error and rows, and move the focus there
when "Ask the server again" is activated, the way T352 did for the drawer. The container is the section itself
(`tabIndex={-1}`, named by its heading, `focus-visible` ring pair; it is no tab stop, nothing to operate, the `<main>` and
track-card precedent of T179 / T206, and `frontendGuidelines.test.mjs`'s list of the elements that may drop the outline would
gain it), or `RowsStateNote` takes the focus target through a prop. Either way:

- the focus is on the section after the click, and still there when the rows arrive (no frame in which it is on `<body>`);
- a refusal, "loading" and the rows are unchanged to a screen reader apart from the focus move;
- extend `frontendGuidelines.test.mjs` (T350's `rowsFetchFindings` and its mutants) and check with a real key press (`Enter`
  on the button, `Input.dispatchKeyEvent`) in both themes at 1280 and 390 px, as T352's `ui_states` did for the drawer.

Not in scope: the drawer (done by T352), the hooks (they already answer correctly), a whole-genome measurement.
