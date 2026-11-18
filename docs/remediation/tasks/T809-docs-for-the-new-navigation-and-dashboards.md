# T809 · Docs and the two help pages for the new navigation and the dashboards

**Status:** todo

**Feature:** Web app and docs · closes the redesign

TypeScript and Markdown · effort M · depends on: T808 · spec: `docs/redesign/proposal.md` §6; `docs/web_app.md`; `docs/features_and_rules.md` (the `WB-` rules)

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Each card updates the docs it touches, as the project's rules require. What is left is the text that describes the web app as a whole,
which is true only when the last page has moved.

## What to do

1. `docs/web_app.md` and the web part of the README: the address, the two kinds of input, the context bar, the views, the dashboards.
2. `docs/features_and_rules.md`: the `WB-` rules rewritten for the new navigation, and new ones for what the dashboards decide: a panel is
   drawn only with records; a dashboard shows a chart with a summary and no table of records; the virulence panel charts the supported
   genes only; the break of a Deep-PK strip, with its number written as a checked constant; which views a sample offers. The rule ids are
   stable: a retired rule keeps its id and says what replaced it.
3. The How to Use page and the About page: the sections on the pages, the track and the tabs, the keyboard, rewritten from the rules
   document, with no card, task or decision number in them.
4. `CLAUDE.md`: the `Frontend stack` notes that describe the header strip, the tab strip and the step pages are replaced by notes on the
   new modules, each with its one-reader rule.
5. `CHANGELOG.md`: the entry of the release that carries the redesign.

## Files

`docs/web_app.md`, `README.md`, `docs/features_and_rules.md`, `web/src/pages/HelpPage.tsx`, `web/src/pages/AboutPage.tsx`, `CLAUDE.md`,
`CHANGELOG.md`, `tests/test_features_and_rules.py` (if a constant is added), `web/src/tests/aboutHelpPages.test.mjs`, `rulesDocument.test.mjs`.

## Tests

`tests/test_features_and_rules.py`, `tests/test_docs_layout.py`, `tests/test_step_words.py`; `aboutHelpPages.test.mjs`; `rulesDocument.test.mjs`
(every `RuleLink` id of the app exists in the document).

## Done when

A person who reads `docs/web_app.md` and the How to Use page can find every view of both kinds of input, and no sentence describes a
page that no longer exists.

## Verify

```bash
python -m pytest tests/test_features_and_rules.py tests/test_docs_layout.py tests/test_step_words.py -q
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```
