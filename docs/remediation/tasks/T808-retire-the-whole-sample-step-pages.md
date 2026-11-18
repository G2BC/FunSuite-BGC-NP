# T808 · Web: retire the whole-sample step pages and the components only they used

**Status:** todo

**Feature:** Web app · the rest of stage 5

TypeScript · effort M to L · depends on: T801 to T807 · spec: `docs/redesign/proposal.md` §6.5 (where today's panels go) and stage 5 of §9

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Once both dashboards and their lists exist, today's whole-sample pages show nothing a person cannot reach in the new views. Keeping
them would keep two navigations.

## What to do

1. `DashboardPage.tsx`, `BgcAnnotatePage.tsx`, the whole-sample half of `DiscoveryPage.tsx`, and the empty states of `NetworkPage.tsx` and
   `GenePredictionPage.tsx` retire, with the components only they used (`KpiBanner.tsx`, `ClassDistribution.tsx`, `ToolOverlapMatrix.tsx`,
   `TopHitsTable.tsx`, `MobilomeRadar.tsx`, `BgcAnnotateCard.tsx`, `TractabilityFunnel.tsx`).
2. Before a file goes, the table of §6.5 is checked row by row against the running app: every panel of the page is in a new view, or is
   one of the things the user removed. A panel with no new home stops the card.
3. The old addresses of these pages redirect to the new views (T795's table switches from "old page" to "new view").
4. The view menu drops the temporary items of T797.
5. The tests that pinned the retired pages are removed or pointed at the new views; no guideline scan is weakened to make room.

## Files

The retired files above, `App.tsx`, `utils/viewRoute.ts`, `utils/viewMenu.ts`, `utils/steps.ts`, and their tests (`homePage.test.mjs`,
`miningStates.test.mjs`, `resultStates.test.mjs`, the strip, Explorer and step-page blocks of `frontendGuidelines.test.mjs`).

## Tests

The redirect table of T795, complete. A scan that no source file imports a retired component.

## Done when

The app has one navigation. Every old address opens a new view. `npm --prefix web run build` is smaller than before, and the count of
tests that pin the retired pages is reported in the Outcome with where each went.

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
