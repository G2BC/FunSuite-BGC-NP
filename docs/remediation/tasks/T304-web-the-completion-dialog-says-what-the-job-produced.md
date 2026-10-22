# T304 · Web: the completion dialog says what the job produced, from its record

**Status:** done (t304-completion-dialog-says-what-the-job-produced, 749e85ca; web test 1,161 pass / 18 skipped as on the base / 0 fail, build ok, pytest -m "not integration" 5,381 pass, ruff 0; live render of 7 stubbed job states at 1280 / 390 / 320 px, light and dark, base against branch; the live web job and a real RAIChU structure were not run, see Outcome)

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

**What changed.** The fixed sentence is gone from both places that carried it: the completion dialog ("Every step this job runs has completed:
... structures synthesized ... molecular weights computed") and the banner under the header ("Consolidated dataset generated with 2D RAIChU chemical
structures, BGC-MAC ... and PIKAChU molecular weights"). Both render the new `components/common/CompletionResults.tsx`, which prints what the pure
`utils/completionSummary.ts` takes from the job record and the tool cards the server sent, and from nothing else:

- `Steps finished: ...` from `stepAccount()` (the job record gives the step a time and no longer lists it as running, `stageState`), `Steps with no
  recorded end: ...` and `Not run in a web job: ...` for the others;
- one line per result card, `<Step title> . <card name>: <words>`, in the server's order: `consensus`, `bgc_annotate`, `tractability` (the routing card,
  which carries the count of BGCs and of structures), `raichu`, `bgcmac`, `pikachu` (`RESULT_CARD_IDS`; a test reads `job_manager.py` and fails an id it does
  not list), an opt-in card the job asked for (the server's `optIn` flag and a status other than `bypassed`: the page's `OPTIONAL_TOOL_LABELS` is gone) and any
  card that `failed` or was `stopped`;
- a finished card's words are its own `logSnippet` as the runner wrote it, trimmed and never parsed (`0 SMILES and 0 product SVG(s) for 0 Assembled BGC(s)`,
  `0 molecular weight(s) from predicted SMILES`); a card that produced nothing says so in a word of its status (`did not run`, `failed`, `stopped`, `no result
  recorded`) followed by the reason it gave (`the card records no reason` when it gave none). The icon is decorative; the words carry the state.

T266's job (one BGC, route Class only) now reads, in the dialog and the banner: `Chemical Structure . Structure routing: 1 BGC(s) routed: 1 Class only; 0 of 1
carry a structure`, `Chemical Structure . RAIChU Enzymatic Synthesis: 0 SMILES and 0 product SVG(s) for 0 Assembled BGC(s)`, `Bioactivity & Properties .
PIKAChU: 0 molecular weight(s) from predicted SMILES`. The dialog's two actions moved above the list (see below); the banner says `The job wrote its
consolidated dataset.` only when the job record has `results_path`.

**Tests.** `web/src/tests/completionSummary.test.mjs` (new, 33 tests): the helper against `job_manager.py` (ids, steps, opt-in flags), against the shapes
`pipeline_runner.py` writes, against hand-written job records (the T266 job, a job with structures, did not run / failed / stopped / never started / running
cards, an unknown status, opt-in cards asked for and not asked for, a cancelled and a failed job, a step a web job does not run) and 28 mutants.
`frontendGuidelines.test.mjs` (T304 block, 3 tests, 25 mutated sources): no claim of a result in the page or the component, both places render
`CompletionResults` with the job's record and cards, the component's classes (dark pairs, `[overflow-wrap:anywhere]`, no opacity, no `shrink-0` on a wrapping
row), and the dialog's other parts; three older assertions that pinned the removed sentence and `OPTIONAL_TOOL_LABELS` were rewritten.

**Live check** (headless Chrome 155 over CDP, the real `funsuite view` of this branch on port 8304 and of origin/main on 8314, scratch results and uploads, job
records from the real `JobManager` served through `Fetch` interception: completed with no structure (T266's job), with a structure, with two warnings, with a
failed RAIChU and a failed BiG-SCAPE card plus PARAS asked for, with an 87-character sample name and unbroken paths, a REAL `cancel_job` with six `stopped`
cards, and a failed job). 70 branch configurations (7 states x 1280 / 390 mobile / 390 / 320 mobile / 320 x light, dark): no sideways page scroll in 70 of 70
(base 40 of 40), no list row wider than its box, smallest text 12.33 px, lowest text contrast 7.61:1 and lowest icon contrast 5.2:1 measured from the rendered
colours, no console error. The dialog opened in all 50 completed-job configurations and in none of the 20 cancelled / failed ones (as on the base: those two states
keep the error banner, the status pill and the `stopped` cards). Focus: it stays on `<body>` when the dialog opens, Tab goes to the skip link behind the
overlay and the Close click leaves it there, identical to the base in 40 of 40 configurations (the dialog has never moved the focus: see T415).

**Cost, and what it led to.** The truthful content is longer: the dialog is 810 px high at 1280 x 900 (527 on the base) and 760 at 390 x 844 (599), the banner
380 px at 1280 (108) and 735 at 390 (243), so the dialog now scrolls where it did not. With the actions last they were in view without scrolling in 4 of 50
configurations (12 of 20 on the base), so the two actions now come before the list. Re-rendered after that change (the three longest states, 10
configurations each, 30 in all): the Close button and both actions are in view without scrolling in 30 of 30, no sideways scroll, smallest text 12.33 px, lowest
text contrast 7.61:1. The banner is the price of the truthful content: it is taller (380 px at 1280, 735 at 390, 1,033 at 320 for T266's job) and the page below it
moves down by the difference; nothing is clipped.

**Not done, left as it is (card T415).** The dialog is a `div` with no role, focus handling or Escape (as on the base); a cancelled or failed job shows no summary;
and a completed job whose runner set a card `failed` (RAIChU failed on every BGC, BiG-SCAPE produced no result) keeps the server's "Execution Finished
Successfully!" heading above the rose `failed` line, because the job record says `completed` with no warning. T415 lists the three with a recommendation.

**Not verified.** No full web job was run (the cards are the runner's own strings, checked against `pipeline_runner.py` by a test, but the render used stubbed
records, not a run that wrote them); a screen reader was not used; the banner's `role="status"` now announces a longer text when the job completes (not measured).
