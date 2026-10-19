# T304 · Web: the completion dialog says what the job produced, from its record

**Status:** todo

**Feature:** Five steps (web)

Web, phase 1 · effort S · depends on: T266 (its branch) · found by T266's live check (2026-10-19)

## Why this card exists

The Progress page's completion dialog (`web/src/pages/ProgressPage.tsx`, "Every step this job runs has completed: BGC
coordinates consolidated, the BGC Annotate report written, 2D RAIChU chemical structures synthesized, BGC-MAC biosynthetic
classes predicted, and PIKAChU molecular weights computed for the predicted SMILES.") is a fixed sentence. T266's live web
job on a 120 kb slice of NC_007199.1 (one BGC, route Class only) completed with no structure, no SMILES and no molecular
weight, and the dialog still said that RAIChU structures were synthesized and molecular weights computed. T266 only added
"the BGC Annotate report written" (true for every completed job); the rest of the sentence predates it.

## Task card

Word the sentence from the job record (the cards' own snippets or counts the server already sends: `raichu`, `bgcmac`,
`pikachu`, `bgc_annotate`), never from a fixed claim; a step that produced nothing says so. Extend
`frontendGuidelines.test.mjs` and render the dialog at 1280 / 390 / 320 px, light and dark, on a job with structures and on
one without.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
```

Commit: `fix(web): word the completion dialog from what the job produced`

## Outcome

(empty until the card is run)
