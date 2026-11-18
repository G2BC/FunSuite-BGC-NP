# T797 · Web: one view menu by scope and kind, with the More rule

**Status:** todo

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
