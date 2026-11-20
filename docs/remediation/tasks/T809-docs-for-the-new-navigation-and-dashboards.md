# T809 · Docs and the two help pages for the new navigation and the dashboards

**Status:** done (t809-docs-for-the-new-navigation-and-dashboards; `npm --prefix web test` 4,857 tests, 4,839 pass, 18 skipped as before, 0 fail; `npm --prefix web run build` green; the Python tests that read the docs and the web sources pass (427); the two help pages read in headless Chrome 157 on a server of this branch at 1280 and 390 px, light and dark; not verified: Firefox, Safari and a screen reader)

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

## Outcome

**Rules (`docs/features_and_rules.md`).** Section 6.3 lists the pages by kind of input. Five new rules for what the dashboards decide: WB-16 (a sample opens on its dashboard, in the seven numbered sections, and a dashboard is a chart with a summary, not a table of records; which sections each kind has), WB-17 (a panel is drawn only when the result has records for it; null is never zero; the web computes no statistic), WB-18 (the virulence panel charts the supported genes only; the self-resistance summary follows the release gate), WB-19 (a strip of measured values: the break of a Deep-PK strip) and WB-20 (one mark for each compound). WB-3, WB-6, WB-7, WB-8, WB-11, WB-14, WB-15 and RS-6 lost the sentences that described a retired page (the Dashboard's top hits, the BGC Annotate step page, the funnel, the gallery) and say the cluster's views, not tabs. No WB rule was retired: WB-9 and WB-11 already say what replaced the step pages. **The numbers the dashboard rules state are checked:** a token `` `web:<module>.<NAME> = <value>` `` is read from `web/src/utils/<module>.ts` by `tests/test_features_and_rules.py` (`stripScale.MIN_FOR_BREAK` 5, `BREAK_MADS` 10, `LOG_RATIO` 1000, `compoundMarks.FEW_COMPOUNDS` 6, `genomeBgcPrediction.ATLAS_MAX_CLUSTERS` 40, `clusterTable.CLUSTER_PAGE_SIZE` 50, `starshipGenes.GENES_PAGE_SIZE` 100; a test lists the seven and fails an unknown name).

**Help pages.** How to Use has nine sections: launcher, open results, Progress, where you are (the address, the bar, the view menu), the dashboards, the other views of a sample, one cluster, exports, keyboard. About names no retired page (four sentences changed). `aboutHelpPages.test.mjs` pins each section's content, fails a retired page named outside the sentence that says where those pages went, and fails a number (fifty rows, a hundred genes, 40 clusters) that the code does not hold; nine pins in `frontendGuidelines.test.mjs`, `resistanceRender.test.mjs` and `virulenceRender.test.mjs` that quoted the old sentences were moved to the new ones (the sentences that were still true were kept word for word).

**`docs/web_app.md`.** New bullets: the dashboards (parts, one reader for each fact, counting, colour and marks), the sections of each dashboard, the Genes view. The three bullets about tool states of pages that no longer exist became one; the phone-header, scroll-padding, strip and step-tab bullets say what the header is now (two rows, sticky from 1100 px); the compact-step-tabs bullet is gone; the run commands use the new addresses. `README.md` and `docs/development.md` name the new views.

**`CLAUDE.md`.** One new note on the dashboards' frame (`DashboardSection`, `Panel`, the charts, `dashboardTallies`, the tokens, the `web:` numbers). The notes that described the header strip, the tab strip, the step pages, the BGC Explorer, the funnel and the gallery were rewritten (T351, T456 landing rule, T431 to T435 tool states, T630, the cluster's views, the retired TEMPORARY tails of T797, T795 and T806); every rule that still holds was kept. `.claude/rules/frontend.md` had two sentences on the strip and the compact header; they say the view menu now.

**`CHANGELOG.md`.** Two entries under [Unreleased] (the redesign; the dataset blocks it needs). No version or date.

**Not done.** `docs/bgc_mining.md`, `docs/bgc_annotate.md` and the other step guides keep per-card history that names the retired pages; `docs/pipeline_five_steps.md` is history. T813 (written by T808) holds the dead exports of `web/src/utils/` and three panels for the user to decide; it was not touched.

**Check it:** `npm --prefix web ci && npm --prefix web run build`, then `funsuite view --port 8809 --no-browser` and open `http://127.0.0.1:8809/#/help` and `#/pipeline`.
