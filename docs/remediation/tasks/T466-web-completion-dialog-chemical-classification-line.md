# T466 · Web: the completion dialog has a line for Chemical Classification again

**Status:** todo (found by T455, 2026-10-28)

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

## Outcome

(empty until the card is run)
