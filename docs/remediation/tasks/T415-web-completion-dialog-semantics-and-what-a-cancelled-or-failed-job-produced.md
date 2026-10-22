# T415 · Web: the completion dialog is not a dialog, and a cancelled or failed job says nothing of what it produced

**Status:** todo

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

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web): make the completion dialog a modal dialog and summarise cancelled and failed jobs`

## Outcome

(empty until the card is run)
