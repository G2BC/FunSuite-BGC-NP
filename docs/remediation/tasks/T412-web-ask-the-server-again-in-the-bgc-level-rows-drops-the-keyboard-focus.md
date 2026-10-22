# T412 · Web: "Ask the server again" in the BGC-level rows drops the keyboard focus

**Status:** done (t412-bgc-rows-retry-keeps-the-focus, <this commit>, off t352 8eed9a48; `npm --prefix web test` 1154 pass / 0 fail / 18 skipped (the base's count), `npm --prefix web run build` clean, ruff 0; headless Chrome 155 with real Tab / Enter / Space and a real mouse click on the NC_007199.1 tree: base leaves the focus on BODY in 16 of 16 light / dark x 1280 / 390 px x 900 / 600 px states, the branch puts it on the section in 16 of 16 and no frame or DOM mutation after the key finds it on BODY; not verified: a screen reader, Firefox / Safari)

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

## Outcome

**Done on 2026-10-22** (branch `t412-bgc-rows-retry-keeps-the-focus`, off T352's `8eed9a48`).

- `BgcEvidenceRows` is the focus target (the first option of the card, not a prop on `RowsStateNote`, which stays the one place a rows
  state is drawn and is unchanged): its `<section>` takes `ref`, `tabIndex={-1}` (no tab stop; named by its heading through the
  `aria-labelledby` it already had, so a screen reader announces the same region), and the ring pair of the gene drawer
  (`focus-visible:ring-2 ... ring-offset-2 dark:...ring-offset-dark-900 focus-visible:outline-none`, `scroll-m-4`). It is the root of every
  state, so it stays mounted through loading, refusal, none and rows. `askAgain` calls the hook's `retry`, then `sectionRef.current?.focus()`,
  in the same event; the section is handed to the note as `onRetry={askAgain}`.
- A refusal (`role="alert"`), "loading" (`role="status"`, polite) and the rows are untouched, so a screen reader hears the same words;
  only the focus moves.
- `frontendGuidelines.test.mjs`: `rowsFetchFindings` (T350's scan) pins the ref, `askAgain` (ask first, then focus), the note's `onRetry={askAgain}`,
  the section as the root with `tabIndex={-1}`, its heading, its ring pair and offset, and that only `askAgain` calls the retry; 12 mutants
  (a retry that leaves the focus on the button that goes, a focus move without the ask, the focus moved before the ask, the bare
  retry handed on, a second path to the retry, no `tabIndex`, `tabIndex={0}`, no ref, no heading link, no ring, no dark ring, the global
  outline kept beside the ring) each fail the scan. The older component scan's regex follows (`onRetry={askAgain}`).
- Docs: `CLAUDE.md` (the T350 / T352 bullet), `README.md` (the T350 bullet) and `docs/bgc_annotate.md` (item 5) say where the focus goes.

**Live check** (headless Chrome 155, port 9412; the branch build on port 8412 and T352's tip on 8414 from the same scratch tree of
NC_007199.1, BGC_006 -- `consolidated/` + `bgc_annotate/bgc_annotate.json` only; the first `annotation-context` request rewritten to a
400 for a real refusal, the retry's request held 1.5 s through CDP `Fetch` so "loading" is observable; scripts in the card's scratch
directory `T412/retry_focus.mjs` and `T412/extra.mjs`):

| build | focus after Enter, in loading, with the rows | frames / DOM mutations after the key with the focus on BODY | ring (`:focus-visible`, box-shadow) |
| --- | --- | --- | --- |
| base (T352) | BODY, BODY, BODY in 8 of 8 states | 117-121 of 117-121 frames, 2 of 2 mutations | none |
| branch | SECTION, SECTION, SECTION in 8 of 8 states | 0 of 117-121 frames, 0 of 2 mutations | cyan-700 (light) / cyan-400 (dark) with the white / dark-900 offset, in 8 of 8 |

The 8 states are light / dark x 1280 / 390 px x 900 / 600 px high windows, the button put at the middle of the window, the key
sequence a real Tab (so `:focus-visible` is true), `button.focus()`, a real Enter (`text: '\r'`). The ring's top is clear of the sticky
header (155 px at 1280, 110 px at 390) and its bottom inside the window in all 8, and no scroller or overflow ancestor clips it. The
section is the last block of the page, so the page cannot scroll further to put the button under the header: the focus move scrolls
nothing (the page's scroll changes by the same 58 / 118 px on the base and the branch, the section being shorter in "loading" than in the
refusal). Also checked on the branch: Space does the same as Enter (focus on the section, ring); a pointer click moves the focus to the
section with no ring (`:focus-visible` false, the way the drawer behaves); a retry that is refused again leaves the focus on the section,
the button is back, the next Tab reaches it and a second Enter asks again with the focus back on the section.

Not verified: a screen reader (the announcements follow from the unchanged `role`s and the unchanged `aria-labelledby`), Firefox and Safari.
