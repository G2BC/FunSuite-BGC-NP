# T415 · Web: the completion dialog is not a dialog, and a cancelled or failed job says nothing of what it produced

**Status:** done (t415-completion-dialog-is-a-modal-and-cancelled-failed-jobs-summarise, this commit; web test 1,218 tests / 1,200 pass / 18 skipped as on the base / 0 fail, build ok, ruff 0, pytest -m "not integration" 5,381 pass; live render in headless Chrome 155 with real Tab / Shift+Tab / Escape / Enter / Space key events and a real mouse click, base (T304) against branch, 6 window configurations x light, dark x 9 stubbed job states; not verified: a screen reader, Firefox, Safari, a real web job, in a window under 400 px high Close is in view only at scroll 0, card T421)

**Feature:** Five steps (web)

Web, phase 1 · effort S · depends on: T304 (its branch) · found by T304's live check (2026-10-22)

## Why this card exists

T304 made the completion dialog and the banner of a finished job say what the job produced, from its record (`CompletionResults`,
`utils/completionSummary.ts`). Its live check found three things it did not change, because each is a decision or a separate
accessibility repair:

1. **The "dialog" is a `div`.** `ProgressPage.tsx` renders it as `div.fixed.inset-0.z-50 > div.relative`: no `role="dialog"` or
   `aria-modal`, no accessible name, no focus moved into it when it opens (the focus stays on `<body>`), no focus trap (Tab goes
   to the skip link and on through the page behind the overlay) and no Escape. The Close button is the only way out and, being
   `absolute` inside the scrolling box, it scrolls out of view in a short window (320 x 640 px: the box is 90 % of the height and
   its content scrolls). This is how the base behaves too (measured on origin/main 03395c26 with the same job records).
2. **A cancelled or failed job shows no summary.** The dialog opens for a `completed` job only. A failed job has its error banner
   and a cancelled job its status pill and its `stopped` cards (T305), but neither says in one place which steps finished and
   what they produced before the job ended. `CompletionResults` already words every card status, including `stopped` and
   `failed`, and `stepAccount` says which steps have no recorded end, so a panel for those two states is a small addition.
3. **A completed job can hold a failed tool card under a success heading.** The runner sets a card `failed` and lets the job
   complete in a few cases (RAIChU failed on every BGC it was given, BiG-SCAPE produced no result), with no job warning, so
   the heading reads "Execution Finished Successfully!" (the server's own word: `complete_job` logs "successfully completed")
   above a rose "failed" line.

## Task card

Decisions for the user (recommendation first):

- **Dialog semantics:** make it a modal `role="dialog"` named by its heading, with the focus moved to the heading or the first
  control, kept inside (Tab and Shift+Tab wrap), Escape closing it, and the focus handed back to the element that had it. (Alternative:
  stop it covering the page and make it a non-modal `role="status"` banner only.)
- **Cancelled and failed jobs:** show `CompletionResults` in a `role="status"` panel under the header for both, headed by the job's
  status word (recommended; no popup), or leave them as they are.
- **Failed tool under a success heading:** word the heading from the cards too (amber, "Execution Finished, N tool(s) failed")
  when a card of a completed job failed, or keep the server's word.

## Decided

Board decision 49 (2026-10-22): the user answered all three points.

1. **Dialog semantics:** the completion dialog becomes a modal `role="dialog"` with `aria-modal="true"`, named by its heading
   (`aria-labelledby`). The focus moves into it when it opens, to the heading or the first control (pick one and justify it in the
   Outcome). It stays inside: Tab and Shift+Tab wrap. Escape closes it. The focus goes back to the element that had it before it
   opened, or to a sensible target if that was `<body>` (say which). The Close button must stay reachable in a short window
   (320 x 640 px). Check the `modern-web-guidance` skill for the current best practice on modal dialogs before choosing between a
   native `<dialog>` with `showModal()` and an ARIA div; state the choice and why (the app's other overlays, the T170 sticky-header
   scroll padding, and `inert` on the page behind).
2. **Cancelled and failed jobs:** show `CompletionResults` in a `role="status"` panel under the header for both states, headed by
   the job's status word. No popup. Keep the error banner, the status pill and the `stopped` cards as they are.
3. **A failed tool under a success heading:** a completed job's heading is worded from its cards too. When a card failed it is
   amber, "Execution Finished, N tool(s) failed", built by a pure helper in `completionSummary.ts`, never parsed from text. The
   success heading stays only when no card failed. Use the same amber pair the app already uses for warnings and measure it at
   4.5:1 in both themes.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web): make the completion dialog a modal dialog and summarise cancelled and failed jobs`

## Outcome

**The three decisions, as built.**

1. **A native modal `<dialog>`** (`showModal()`, `utils/useModalDialog.ts`), not an ARIA `div`. The `modern-web-guidance` guide (`html`, section 4) says to use `<dialog>` + `showModal()` for a modal (focus trap, `::backdrop`, Escape) and `inert` only for a custom modal; `closedby` is Limited availability and was left out (no light dismiss was decided). The app has no other modal (the export menu's click-catcher and the structure viewer's full-screen mode are not dialogs and were not touched), so there was no pattern to match. The choice rests on three things. **The top layer:** the dialog sits above the sticky header whatever the z-index, so T170's `scroll-padding-top` (the header's height) does not apply to it, a control in it is never behind the header, and the page keeps no `fixed` / `z-50` class for it (the T170 list of fixed bars lost its Progress entry). **The page behind:** the browser makes everything outside the dialog inert, the skip link, the navbar and the footer included; with a `div` inside `<main>` the same needs a portal and an `inert` on every landmark. Measured from the accessibility tree: 0 nodes outside the dialog are exposed in 84 of 84 runs. **Less code to get wrong:** the element gives the dialog role, the modal state and Escape. The hook adds what it does not do. The element carries `aria-labelledby` its heading and `aria-modal="true"` and no redundant `role="dialog"` (the live tree reads role dialog, modal, name = the heading in 84 of 84 runs).
   - **Focus on open: the heading** (`h2 tabIndex={-1}` with the ring pair), not the first control. The dialog opens on a poll, not on a click, so the first control (Close) would take an Enter or Space the person was pressing for something else, and a long dialog starts at its name, which a screen reader reads from the focus. Tab from the heading is the first control.
   - **Tab and Shift+Tab wrap** (`tabWrap`, pure): the browser leaves a modal dialog for its own chrome after the last control. Shift+Tab from the heading goes to the last control (the content region). Escape (the `cancel` event) and the Close button go through one `close`, so the focus goes back in one place.
   - **Focus back: to the element that had it** when it is still in the document, not `<body>` and not disabled (`returnsToOpener`); **else to `<main id="main-content">`**, the skip link's target (T179, `tabIndex={-1}`, no outline, no new exception to the focus scan), with `preventScroll` so a long page does not jump. The dialog opens on a poll, so the usual case is the second: the Cancel Job button the job replaced, or `<body>`. Measured: Autoscroll button back in 4 of 4, Cancel Job (replaced) to main in 4 of 4, no opener (body) to main in 84 of 84, the scroll position unchanged in 84 of 84.
   - **Close is in a header that does not scroll** (icon, status badge, Close; then the title, then the two actions, all `shrink-0`); the one scroller is the content box, `role="region"` + `aria-label` + `tabIndex={0}` + the ring (T154), in a padded column so its ring has room (T161). The old `absolute` Close inside the scrolling box is gone. The status badge is `rounded-xl` now (a three-line `rounded-full` pill at 320 px was an oval, T203).
2. **A cancelled or failed job** (the job record's own status, not the page's local one) shows `CompletionResults` in a `role="status"` panel named by its heading, `Job cancelled` / `Job failed` (`endedHeading`, the status word), under the header and after the failure banner. Amber for cancelled (the pill's colour), rose for failed, both with `dark:` pairs. No popup: the dialog still opens for a completed job only (a test pins the one `setShowCompletionAlert(true)` on the completed branch). The error banner (`role="alert"`), the status pill and the `stopped` cards are untouched.
3. **A completed job is headed from its cards too:** `failedCardCount(tools)` counts the cards whose status is `failed`; `completionHeading(warnings, failedCards)` (pure) gives the tone, the badge and the two headings. A failed card gives amber, **"Execution Finished, N tool(s) failed"** (worded "1 tool failed" / "2 tools failed", with ", With M warning(s)" when the job has warnings too), badge "Pipeline Complete With Failures"; the success headings stand only when no card failed and there is no warning; warnings alone keep their T116 words. The page words no heading of a finished job any more. The amber pair is the warnings' own (`text-amber-900 dark:text-amber-200`).

**Tests.** `modalFocus.test.mjs` (new, 14 tests: a table, a sampler over 400 random dialogs and 13 mutants), `completionSummary.test.mjs` (+22 tests: the new checks of the count, the headings and the ended heading join its one battery, and 22 new mutants), `frontendGuidelines.test.mjs` (a T415 block: 3 tests over 69 mutated sources of the page, the hook, App.tsx and the helper; the T304 scan now expects three renderings of `CompletionResults` and the ended panel in order; the T116 test reads the clean wording from the helper; the T170 list of fixed bars lost the Progress page). Base 1,179 tests, branch 1,218; pass 1,161 to 1,200, skipped 18 and 18, fail 0 and 0.

**Live check** (headless Chrome 155 over CDP, real `funsuite view` of the branch on 8415 and of the base, T304's tree, on 8416, scratch results and uploads, job records from the real `JobManager` served through `Fetch` interception: completed with no structure, with a structure, with two warnings, with a failed RAIChU and a failed BiG-SCAPE card, with one failed RAIChU card, with a failed card and a warning, with an 87-character name, a REAL `cancel_job` and a failed job; a running record swapped for a completed one for the opener scenarios). 1280 x 900, 390 x 844 and 320 x 640 (each mobile-emulated and not) and 640 x 320, light and dark: 84 completed-job runs, 24 ended-job runs and 8 opener scenarios per build, real key events (`Input.dispatchKeyEvent`: Tab, Shift+Tab, Escape, Enter, Space) and a real mouse click. The branch figures are from the final build, the base's from T304's.

| | base (T304) | branch |
|---|---|---|
| focus when it opens | `<body>` 84 / 84 | the heading 84 / 84 |
| Tab | leaves the dialog for the skip link and the navbar 84 / 84 | stays inside, wraps (Close, Download, Explore, the content region, Close) 84 / 84, 0 stops outside |
| the page behind | a script focus on the skip link takes it 84 / 84 | 0 / 84; a real click on the navbar leaves the route and the dialog as they were 84 / 84 |
| Escape | closes nothing 0 / 84 | closes 84 / 84, focus on the opener or `main#main-content`, scroll unchanged |
| Enter / Space on Close | n/a | closes, focus on main, 24 / 24 each |
| Close in view after the list is scrolled to its end | 6 / 84 | 70 / 84: all but 640 x 320 (card T421) |
| the dialog box scrolls itself | 80 / 84 | 14 / 84: 640 x 320 only |
| heading of a completed job with a failed RAIChU card | "Execution Finished Successfully!" (2 states) | amber, "Execution Finished, 2 tools failed" / "1 tool failed" / "1 tool failed, With 1 warning" |
| cancelled / failed job | no panel 0 / 24 | the panel 24 / 24, no dialog 24 / 24, "Job cancelled" / "Job failed", the error banner and the pill as before |

No sideways page scroll in 84 of 84 (dialog open), 84 of 84 (banner) and 24 of 24 (panel); smallest text 12.33 px in the dialog, 13.33 px in the panel; no console error in 116 runs. Contrast measured from the rendered colours (gradient-filled buttons are not judged: they have no `backgroundColor`): the amber heading of the dialog 9.07:1 light and 15.41:1 dark, of the banner 8.75 and 14.37:1, of the panel 8.71 and 13.42:1 (the lower of the cancelled and failed panels); badge 6.78 and 7.88:1; the lowest text 5.24 and 7.48:1, the lowest icon 4.84 and 7.32:1. The same build ran under Vite's dev server (React StrictMode runs every effect twice): the dialog opens once, focus on the heading, Escape closes it, no console error.

**Left, with a card.** In a window under about 400 px high (640 x 320 measured) the fixed part plus the region's 96 px minimum is taller than 90dvh, so the dialog scrolls as a whole and its header goes with it: Close is in view at scroll 0, out of view at the end (Escape and Tab to it still work; the base did the same). Card T421 (todo).

**Not verified.** No screen reader (VoiceOver, NVDA, JAWS): the accessibility tree was read through CDP only, so the announcement of the dialog's name, of the `role="status"` panel (a longer text than the banner's) and of the heading focus is unheard. Chrome only: Firefox and Safari were not run (`<dialog>` + `showModal()` is Baseline widely available). Touch input was emulated, not used. The job records were the real `JobManager`'s but stubbed, not written by a web job; no mouse click on Close or on the backdrop was made (Enter and Space were, and there is no light dismiss).
