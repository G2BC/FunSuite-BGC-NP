# T806 · Web: the `Clusters` view, one table from four

**Status:** todo

**Feature:** Web app · the genome part of stage 4

TypeScript · effort L · depends on: T797 · spec: `docs/redesign/proposal.md` §6.3, §6.5 (where today's panels go) and stage 4 of §9; mock-ups `a3` and `a10`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

A genome's clusters are listed in four tables today (the BGC Explorer, the BGC Annotate page, the Chemical Classification page and the
Bioactivity & Properties page), each with its own columns, sort and filter. The approved design has one view, `Clusters`, with three sets
of columns.

## What to do

1. One table from `BgcDataGrid`, `BgcAnnotateTable` and the two chemistry tables, with three column sets chosen by a switch whose choice
   is in the address: overview, annotation, chemistry. The rule that a column no cluster has a value for is not drawn stays.
2. The filters of the Explorer, with their values in the address. The pager fix of the proposal: the page stays in range when a filter
   narrows the list.
3. The id of a cluster is the link to it. Every cell keeps its one reader (`knownCluster`, `evidenceTier`, `annotationRecord`,
   `structureRoute`, `toolStates`), and the columns the user removed on 2026-11-08 do not come back.
4. `BGC Explorer` is now the view `Clusters` (default 11 of the proposal).

## Files

`web/src/pages/ExplorerPage.tsx`, `components/explorer/BgcDataGrid.tsx`, `FacetedFilters.tsx`, `components/annotation/BgcAnnotateTable.tsx`,
`pages/DiscoveryPage.tsx`, `ClustersWithoutStructure.tsx`, `context/BgcDataContext.tsx`.

## Tests

The Explorer, BGC Annotate and chemistry blocks of `frontendGuidelines.test.mjs`, `resultStates.test.mjs`, `annotateStates.test.mjs`,
rewritten for the one table. A test of the pager over a filter that empties a page.

## Done when

The view matches mock-up `a3` and holds 81 rows of the *Fusarium* genome without a sideways page scroll at 1280 px (mock-up `a10`).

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
