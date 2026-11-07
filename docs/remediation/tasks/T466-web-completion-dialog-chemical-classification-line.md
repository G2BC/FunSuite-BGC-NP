# T466 · Web: the completion dialog has a line for Chemical Classification again

**Status:** done (t213-t220-t221-t211-t466-t467-t436-t222-web-follow-ups, this commit; `npm --prefix web test` and `run build` green, rendered in headless Chrome at 1280 and 390 px, light and dark, from two DERIVED job states built with the real `JobManager` and the runner's own card writers: both classifier lines in the dialog; a failed ClassyFire gives `Execution Finished, 1 tool failed` and its failed line; found by T455, 2026-10-28)

**Feature:** Chemical Classification (web)

## Why this card exists

- The completion dialog and the banner of a finished job (`CompletionResults`, `utils/completionSummary.ts`, T304) print one line for each of the **result cards**: `RESULT_CARD_IDS` = `consensus`, `bgc_annotate`, `tractability`, `raichu`, `pikachu` since T455. Until T455 the Chemical Classification step was represented by the `bgcmac` card ("N BGC-MAC attention scored").
- T455 retired BGC-MAC from the web (decision 55), so the card and its line are gone, and **Chemical Classification now has no line** in the dialog of a finished job unless one of its cards failed or an opt-in card (CHAMOIS) was asked for. The sentence "Steps finished: ..." still names the step, but not what it produced.
- NP-Classifier (`npclassifier`) and ClassyFire (`classyfire`) are the cards that carry the step's result: `_report_npclassifier_status` and `_report_classyfire_status` write their `logSnippet` from the report (`N BGC(s) classified, M SMILES failed`, or `No predicted SMILES to classify`).

## Task

- Decide which of `npclassifier` and `classyfire` joins `RESULT_CARD_IDS` (one line for the step, or one for each), keeping T304's rule: the line is the card's own `logSnippet`, never parsed, never a claim of the page.
- Update `completionSummary.test.mjs` (the six-card oracle, the `serverCards()` order and the mutants) and `frontendGuidelines.test.mjs` (T304 block).
- Touches `web/src/utils/completionSummary.ts` and its tests only; T452 (step status levels) reads the same cards, so start after it merges.

## Verify

```bash
npm --prefix web test && npm --prefix web run build
```

## Decided (the user, 2026-11-07, board decision 84)

"One per tool": `npclassifier` and `classyfire` both join `RESULT_CARD_IDS` (each line is the card's own `logSnippet`, never parsed: T304's rule).

## Outcome

`web/src/utils/completionSummary.ts`: `RESULT_CARD_IDS` is now `consensus`, `bgc_annotate`, `tractability`, `raichu`, `paras`, `npclassifier`, `classyfire`, `pikachu` (the board review's list was stale: PARAS had joined in T453). `job_manager.py` already has both cards in the Chemical Classification stage (the test reads it). A completed job's dialog and banner print `NPClassifier: 1 BGC(s) classified, 0 SMILES failed` and `ClassyFire: 1 BGC(s) classified, ...` as the runner wrote them; a tool with no whole SMILES to classify says `did not run: No predicted SMILES to classify`, and a ClassyFire server that failed is a failed line under no success heading (`completionHeading` already counts failed cards). `completionSummary.test.mjs`: the oracle list, the expected-stage map, the fixtures (shaped as `_report_npclassifier_status` / `_report_classyfire_status` write them; the shape test reads `pipeline_runner.py`), a new check for the two lines, the ordering checks and 5 new mutants; `frontendGuidelines.test.mjs`: the T304 block pins the two ids with 2 mutants. CLAUDE.md's T304 bullet lists the cards.
