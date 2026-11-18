# T797 · Web: one view menu by scope and kind, with the More rule

**Status:** done (t797-one-view-menu-by-scope-and-kind, wip commits and one final commit on top of t796; `npm --prefix web test` 3,912 pass, 0 fail, 18 skipped as at the base (3,868 passed before); `tsc` and `npm --prefix web run build` pass; the Python tests that read docs or web sources (985) pass; the page was run in headless Chrome 157 on the genome `GCA_012959155.1` and the Starships `SSB002279.1` and `SSB000683.1`, 144 states at 1920 to 320 px in both themes; not run in Firefox or Safari)

**Feature:** Web app · the view menu of stage 5

TypeScript · effort M to L · depends on: T796 · spec: `docs/redesign/proposal.md` §6.1 (the views of each kind and when a view is offered), §6.2, §6.7 (the More rule) and stage 5 of §9; mock-ups `a1`, `a3`, `a8`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Today a sample's pages are in the header strip (which scrolls sideways at every desktop width) and a cluster's views are in a second
strip of tabs. The approved design has one menu under the context bar, whose items depend on the scope and on the kind of input.

## Read first

**Taken as approved with the mock-ups (decision 5 of the proposal):** the dashboards replace today's whole-sample step pages. The pages
stay reachable until T808 retires them.

## What to do

1. New `ViewMenu.tsx`, the second row of the header:
   - whole genome: `Dashboard`, `Clusters`, and `Compounds` and `GCF Network` only for a sample that has something to show there;
   - whole Starship: `Dashboard`, `Genes`, `Gene Prediction`;
   - one cluster: the five steps by badge and title (`[3] Chemical Structure`, named in full for screen readers), `Starship Machinery`
     (a genome's cluster only), `MIBiG & FunBGCs Synteny`.
2. The rule "a view is offered when" of §6.1 is one pure function over the dataset, tested alone.
3. The More rule of §6.7 as a pure function: the items that do not fit go into a `More` menu, in order, and the current view is never
   inside it. The widths are measured, never typed.
4. Every item is a link to its address (T795). The current item carries `aria-current="page"`.
5. **No page is retired in this card.** Until its dashboard exists, a kind's menu keeps today's whole-sample pages as its views: the
   genome's menu lists today's step pages after `Clusters`, and `Dashboard` appears when T801 and T804 land. The header strip and the
   cluster's tab strip are removed, and the tests that pinned them (the compact step tabs, the strip that scrolls and brings the current
   tab into view) are retired with them.
6. `Home` and `BGC Visualizer` are no longer items: the wordmark goes Home, and a cluster is chosen in its picker (default 11).

## Files

New `web/src/components/layout/ViewMenu.tsx`, new pure `utils/viewMenu.ts`, `components/layout/Navbar.tsx`, `pages/VisualizerPage.tsx`, `App.tsx`,
`utils/steps.ts`, `utils/focusScroll.ts`.

## Tests

New tests of the two pure functions (which views a dataset offers, for the six real datasets of `resultStates.test.mjs` and the two
Starships; what goes into `More` at each measured width). The strip and tab blocks of `frontendGuidelines.test.mjs`, rewritten.
`bgcRoute.test.mjs`, `focusScroll.test.mjs`.

## Done when

The menu matches mock-ups `a1`, `a3` and `a8`: at 1280 px nothing scrolls sideways, at 1100 and 1024 px the last items are in `More`.
A genome with no structure shows two whole-sample items plus today's pages; a Starship shows its three.

## Verify

```bash
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

Then build and run the app (`funsuite view --host 127.0.0.1 --port <a free port, never 8080> --no-browser`) and check the changed pages in a
real browser at 1280, 1440 and 1920 px and at 390 and 320 px, light and dark, on the genome `GCA_012959155.1` and on the Starships
`SSB002279.1` (one cluster) and `SSB000683.1` (no cluster) of the opened batch folder: no sideways page scroll, nothing wider than its box,
every text at 12.33 px or more, a visible focus ring on every control. If a page was not run in a browser, say so in the Outcome.


## Outcome

**What was built.** The header's second row is the view menu of the approved mock-ups. `components/layout/ViewMenu.tsx` draws it: a `<nav>` of real links named by its scope (`Views of <cluster id>`, `Views of the whole genome`, `Views of the whole Starship`), a number in a box before each step and the full name (`Step 3: Chemical Structure`) for a screen reader, a break before the first view that is no step, the current view bold with a 2 px bar and `aria-current="page"`, and a `More` button (`aria-expanded`, `aria-controls`) that opens the same links. `utils/viewMenu.ts` is pure and holds every decision: the rule "a view is offered when" (`wholeSampleViewProblem`, `clusterViewProblem`, `isViewOffered`), the items (`viewMenuItems`), the More rule (`fitViews`, `rowWidth`) and the keys of the More list (`moreKeyAction`). The widths are measured, never typed: the component keeps an `aria-hidden`, invisible, absolutely positioned copy of every item, break and `More` button with the real classes, reads its boxes, the gap and the row's width in a layout effect (the first frame is fitted), again from a ResizeObserver and when the fonts are ready; the bold width of each title is reserved by its own hidden `::after`, so the row is as wide whichever view is current. The header's strip and the cluster page's tab strip are removed, with `Home` and `BGC Visualizer`, `stepsWithPages`, `wholeSampleViewOfStep`, `stripTabOfPlace`, `revealInStrip` and `stripScrollFor`; the strip's pins (`compactStepTabFindings`, `stripFindings`, the T180 blocks that read the header and the cluster page, the T303 and T351 strip tests) are rewritten or deleted, and the new block of `frontendGuidelines.test.mjs` pins the menu.

**Readings and decisions, to read before T798 and T800.** (1) `decideRoute` applies the same rule as the menu (the lead's note: every view was valid for both kinds): an address of a view the place does not offer opens the dashboard with one line, `.../all/clusters` of a Starship, `.../all/genes` of a genome, `compounds` of a genome with no compound, `gcf-network` with no family, `gene-prediction` with no record, and `.../<cluster>/starship-machinery` of a Starship. (2) Until T808 the whole-sample menu ends, after a break, with today's step pages (BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties, `INTERIM_STEP_PAGES`), each offered when a detector called a cluster (the whole-sequence BGC of a Starship is none), and a Starship has no BGC Annotate item because that page is its `Genes`; so a genome with no structure shows `Dashboard`, `Clusters` and the four pages, a Starship with no cluster shows its three (`Dashboard`, `Genes`, `Gene Prediction`) and nothing else. (3) `Dashboard` points where `decideRoute` sent it, BGC Mining's page. (4) The old cluster tabs' counts and amber marks (structure held, QED at least 0.5, a known-cluster hit) are not in the approved menu and are gone. (5) The Starship dashboard (BGC Mining's page until T801) had a class filter that opened `clusters`, a list a Starship no longer has: a class now opens its first cluster (`DashboardPage.handleSelectClass`). (6) The More rule keeps the current view and lets the others leave from the end, so on a cluster's synteny view at 390 px the row is `MIBiG & FunBGCs Synteny` and `More`. (7) A More list left open is closed by a change of place (the component is keyed by it) and by the focus leaving. (8) The mock-ups' own width rules were written with the 24 px padding of the wide bar and a 17 px classic scrollbar, so below 1100 px the app, which measures the row it has, keeps an item up to 16 px of window longer than they do; at and above 1100 px it equals them to the pixel (the test reads their thresholds from `a8` and `a4`). (9) `openBgc.ts` keeps `from: 'strip'`, which only the old BGC Visualizer tab used; nothing calls it now (a candidate for T808).

**Tests.** New `viewMenu.test.mjs` (52 tests, 48 mutants: the rule over seven real or derived datasets, the items, the More rule over the widths the mock-ups measured with the counts the proposal states for 1280, 1152, 1100, 1024, 768, 390 and 320 px, the thresholds of `a8` and `a4`, a 300-case property test against a reference, the keys) and `viewMenuRender.test.mjs` (12: the real `App` over a genome, a Starship with one cluster and one with none, the More list drawn open from the fit of the measured widths). Rewritten: the strip and tab blocks of `frontendGuidelines.test.mjs` (T154, T143, T161, T162, T180, T303, T351, T456, T553, T794, T795 and the CASSIS card's place), `sampleViews.test.mjs`, `resultsPlaceRender.test.mjs`, `contextBarRender.test.mjs`, `bgcRoute.test.mjs`, `viewRoute.test.mjs`, `steps.test.mjs`, `openBgc.test.mjs` and `focusScroll.test.mjs` (now two tests: `revealFocused` is all that is left). The new scan caught a real slip while I wrote the rule (`only('Starship')` compared a kind to a word).

**Browser checks.** Headless Chrome 157, the app built from this branch and served by `funsuite view` on port 8797, the genome copied from the main checkout's results (the sample tree without `z_work`, the tools and the logs) and the batch folder opened as a results folder. 9 views (genome dashboard, Clusters, a cluster's BGC Mining, synteny and Bioactivity views, Starship with one cluster whole and its synteny view, Starship with none whole and `genes`) at 1920, 1440, 1280, 1100, 1024, 768, 390 and 320 px in light and dark (144 states): no sideways page scroll, the menu never wider than its row, exactly one current item in the row, every item 40 px high with 13.33 px text, no header text under 12.33 px. A genome's cluster keeps 7 items at 1280 and 1440, 5 and `More` at 1100 and 1024, 4 at 768, 2 at 390 and 1 at 320 px, as the proposal states (a classic 17 px scrollbar was assumed there; the app's own scrollbar is 6 px and the browser read 5 at 1100); a Starship's cluster keeps 6 down to 1100 px. The measured item widths are the mock-ups' (`Dashboard` 87.1, `Clusters` 70.8 px). Keyboard: Tab walks the items in order with a visible ring on each in both themes (cyan-700 / cyan-400), `More` opens with ArrowDown and moves with ArrowDown, ArrowUp, Home and End, Escape closes it and returns the focus to the button, Tab out closes it. Clicks: a view lands at the top from a scrolled page, Back restores the previous view, Next cluster keeps the view, the scope link opens the whole-genome menu with `Dashboard` current. The More list stays inside the window at 390 px (it spans the row) and hangs from its button at 1100 px.

**Not verified.** Firefox and Safari; a screen reader (names and states are pinned by the render test, not heard); the web fonts refused (system fonts: the measuring reads the fonts the browser has, so it adapts, but I did not render it); a results folder with a Starship that holds Gene Prediction but no whole-sequence BGC; the header height at the widths where the bar wraps (90 px from 1100 px, 166 to 246 px below: T796's rows plus 40 px, not compared with the mock-ups there).

**Docs.** Rule WB-11 of `docs/features_and_rules.md` (and WB-8, WB-9, WB-10 and the pages line say "view menu" where they said strip), `docs/web_app.md`, `CLAUDE.md` (the T303 and T351 strip bullets are replaced by the view-menu bullet), and the Help page's three sentences about the strip. The How to Use and About pages keep their other words for T809.

**Follow-ups.** T798 removes the Starship Machinery view of a Starship's cluster from `VisualizerPage` (its address already redirects) and draws the cluster heading once; T801 and T804 make `Dashboard` the dashboards; T806 and T807 the `Clusters` and `Compounds` views; T808 deletes `INTERIM_STEP_PAGES`, the menu's tail, `from: 'strip'` of `openBgc.ts` and the Starship dashboard's class filter exception.
