# T630 · Every other page shows data first, and the home page fits one screen

**Status:** todo (after T629)

**Feature:** web · Dashboard, BGC Explorer, step pages (Gene Prediction, BGC Annotate, Chemical Structure ...), GCF Network, home page · board decision 73

The user, 2026-11-01: "Clean the web pages: There's to much informative text polluting the pages. Focus on data." and "In home page, clean the text of each step to standardize size of each card. Correct complete run canvas. Organize everything in one page without scrollbar."

## Decided (board decision 73)

- The text rule of T629 (data first; a failed tool keeps one short line; no not-requested lines, method sentences, explanations or help paragraphs on a data page).
- **Home page fits a 1440 x 900 window and larger with no vertical scroll** (smaller windows and phones may scroll).
- **The step cards have one size:** each step's text is short and of similar length (Step 2's paragraph is ten times Step 1's today).
- **The "Completed runs" box** (the user's screenshot: a dark-theme home page with six datasets): the runs list is an inner scroller about 2.5 rows tall that cuts the third run (NC_007199.1) in half while most of the box below stays empty. The list fills its box: whole rows, scrolling inside only when the runs do not fit the box.

## Task

1. **Home page:** the hero, the step cards (equal size, short texts), the upload box and the completed-runs box fit 1440 x 900 without a vertical scrollbar (measure `document.documentElement.scrollHeight <= innerHeight` at 1440 x 900 and 1920 x 1080, light and dark, with 1 and 6 runs); the runs list fills its box (no half-cut row while the box has room; a scroll region with its label and ring when it overflows, T154). The env-variables warning, when shown, may push the page (it is an error state). The upload configuration screen keeps working.
2. **Other pages:** the same text rule on the Dashboard, BGC Explorer, the step pages, the GCF Network and the About-page links they point to (an explanation moved off a page goes to the About or How to Use page, or a tooltip, only when it is worth keeping).
3. **Tests:** update the pins that assert removed sentences (keep the failure checks), new pins for the home page's equal cards and the runs list; render checks at 1440 x 900 and 390 / 320 px.

Verify: `npm --prefix web test`; `npm --prefix web run build`.
