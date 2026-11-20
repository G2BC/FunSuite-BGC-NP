# T808 · Web: retire the whole-sample step pages and the components only they used

**Status:** done (t808-retire-the-whole-sample-step-pages; 4,854 web tests pass, 18 skipped for want of local results as before, 0 fail (4,938 before: 88 tests of retired pages removed or pointed at the new views, 4 added), and the build green and smaller (JS 1,477.37 to 1,402.36 kB, CSS 120.02 to 112.62 kB); `local_ci --jobs web` passed; the Python tests that read the docs and the web sources pass (1,001); §6.5 checked panel by panel in the running app before a file went, every old address of the redirect table run in headless Chrome 157 on a genome with compounds, a genome with none and the two Starships; 13 places swept at 1920, 1440, 1280, 1100, 768, 390 and 320 px in both themes (182 views: no sideways page scroll, no text under 12.33 px, no console error); three panels have a smaller home than the page they replace and are answered by the user in T813; Firefox, Safari and a screen reader not run)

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

## Decided (the user, 2026-11-20)

The layout of the `Compounds` view was approved as built (T807's Outcome says so: "follow recommendation and continue"), so the whole-sample pages it replaces could go.

## Outcome

**What went.** Pages: `DashboardPage`, `BgcAnnotatePage`, `DiscoveryPage`. Components only they used: `KpiBanner`, `ClassDistribution`, `ToolOverlapMatrix`, `TopHitsTable`, `MobilomeRadar`, `BgcAnnotateCard`,
`SequenceGenesSection`, `SequenceTrack`, `TractabilityFunnel`, `MoleculeGallery`, `CuratedClusterCard`, `ClustersWithoutStructure`, `BgcAnnotateTable`, `ReferenceFamilyTable`, `FinalOutputCard`, `NearestCaptainCell`,
`StereoFreeClassCaption`, `ConsensusBadge` (with `TIER_CONFIG`), `BioactivityNotComputed`, `utils/sequenceTrack.ts`, and, inside shared files, `ConsensusCell`, `VirulenceRunLine`, `ResistanceRunLine`,
`MiningStateLines`, `NoQedCell`, `StarfishStateStatement`, `PartialStructureSummary`, `RouteNotRecordedNote`, `StageToolState`. `NetworkPage` and `GcfNetworkGraph` lose their no-dataset, no-family and loading states and
`GenePredictionPage` its "absent" state: the view menu offers a view only where the sample has something to show, so none is drawn empty. Routing: the temporary tail of T797's menu (`INTERIM_STEP_PAGES`,
`detectedClusterCount`), T795's `pageOfWholeSampleView` and `STEP_PAGE_VIEWS`, T797's `OpenedFrom` `'strip'` landing and `stepRoute` are gone; `App.tsx` `renderPlace` is one `switch` of the six whole-sample views.
The four step views of the interim menu (`…/all/bgc-annotate|chemical-structure|chemical-classification|bioactivity-properties`) are `viewRoute.ts` `RETIRED_STEP_VIEWS`, which `sampleViews.ts` `decideRoute` reads as the old
address of the same step, with whatever query, and no line. T804's `StarshipHead` copy of `StepAlerts` is gone; T798's Starship Machinery tab keeps the starfish captains of the contig and is a genome's alone
(`clusterViewProblem` already gave a Starship's cluster no such view), so its element, components and captain-family sections, which exist only for a Gene Prediction input, left with the Starship-only fields of
`utils/starshipMachinery.ts`. The two older scans T261 (`go_terms`) and T451 (`.reference_set`) were not touched and stay as they were.

**Where each panel went (`proposal.md` §6.5, checked in the running app before the file went, then again after).** The tiles, the class chart, the tool matrix, the top hits, the captains and the BGC Annotate card are the
dashboards' sections (T801, T804); the Final output card is the dashboards' `Files` menu; the table of every cluster's summary, the annotated TSV/GFF3/GenBank and the Chemical Classification and Bioactivity & Properties tables
are `Clusters`' Annotation and Chemistry sets; the gallery, the curated cards, the funnel's route filter, the scatter and the radar are `Compounds` and the route filter of `Clusters` (T807, T812); a Starship's gene tables are
`Genes`. **Built here, because §6.5 gives it a home that no card had built:** the annotated TSV, GFF3 and GenBank of a Starship are a strip of `Genes` (`pages/StarshipGenesPage.tsx`, the same `AnnotationExportsCard` the
`Clusters` view draws after its Annotation set; six links on SSB002279.1, each with the ring pair and none under the header; a test and a guideline pin). **Not built, and said in T813 for the user to decide:** (1) the
reference-family fact of a single genome (the page that held `ReferenceFamilyTable` is gone, the `MIBiG reference family` column of `Clusters` holds it, no dashboard line counts it); (2) the host-context chip and the
resistance value with their tooltips (the dashboards print the host context only when declared and the counts as data); (3) a report written before the step status has no line for a tool that failed (the new views draw
the status chip and a line only for a tool that lacks a result). None of the three holds data the new views lack.

**The redirect table (§6.6), run live.** `#/bgc-mining`, `#/dashboard`: dashboard; `#/bgcs`: `Clusters` (genome), dashboard (Starship); `#/bgc-annotate`: `Clusters` with the Annotation columns, `Genes` for a Starship;
`#/chemical-classification`, `#/bioactivity-properties`: `Clusters` with the Chemistry columns, dashboard for a Starship; `#/chemical-structure`, `#/discovery`, `#/molecules`: `Compounds` for the genome that has one,
`Clusters` with the Chemistry columns for a genome with none, dashboard for a Starship; `#/gene-prediction`: dashboard with the line for a genome, `Gene Prediction` for a Starship; `#/gcf-network`: dashboard with the line (no
local genome reports a family, and the view itself was drawn on a scratch copy with two families); `#/visualizer`: dashboard when the tab remembers no cluster. The four retired `…/all/<step>` views with `?columns=chemistry&page=3`
went to the same places. 4 samples x 16 addresses, 0 console errors. `sampleViews.test.mjs` holds the same table for the facts of a genome with compounds, one with none, a genome with families and a Starship with and without a
detected cluster.

**Tests (4,938 to 4,854).** Removed or pointed at the new views, by file: `structureGalleryRender` 11 (the file), `resultStates` 19 (the whole-sample sweeps; the cluster-level and Clusters/Compounds renders stay), `sequenceGenes` 14
and `sequenceGenesRender` 10 (the dashboard's section and its track; the reader of the genes stays), `starshipMachinery` 8 (components and captain-family genes), `viewMenu` 6 and `openBgc` 5 and `sampleViews` 1 (the interim
tail and the strip landing), `frontendGuidelines` 5 (net; the file lost 969 lines and gained 288: the pins and mutants of the retired pages deleted from inside the tests that stay, each block re-pointed at the new page or file; no rule that still has a file to read was weakened: the T794,
T799, T803, T429 to T432, T451, T455, T462, T503, T589, T687, T695 and T768 scans keep every rule that still has a file to read), `genePrediction` 3 and `genePredictionPage` 1 (the absent state), `annotateStates` 2,
`virulenceRender` 2, `structureScopeRender` 1. Added: a scan that no retired file is back, imported or routed (2 tests, with mutants), the `Genes` strip (1), the step-status render of a REST service (1), the retired step
views in the route table (2). `captainWords.test.mjs` and `starshipMachineryRender.test.mjs` were re-pointed (no count change).

**Build.** `npm --prefix web run build`: JS 1,477.37 to 1,402.36 kB (75.01 kB, 5.1 % smaller; gzip 390.55 kB), CSS 120.02 to 112.62 kB.

**Browser checks** (own `funsuite view` on port 8808 with a scratch upload directory, the batch folder opened, headless Chrome 157 on its own port; scratch copies of the genome's results, one without the three chemistry
reports and, for the network, with two families). 13 places at 1920, 1440, 1280, 1100, 768, 390 and 320 px, light and dark: the genome's dashboard and `Clusters` in its three sets, the `GCF Network` of the scratch copy,
the two Starships' dashboards, `Genes` and `Gene Prediction`, a genome cluster's Starship Machinery view and a Starship cluster's BGC Annotate view: 182 views, no sideways page scroll, nothing wider than its box, no text
in `main` under 12.33 px, no console error. Real Tab over the strip of `Genes` at 1280 px light and 390 px dark: six stops, each with the 2 px outline and the ring, none under the sticky header.

**Not verified.** Firefox, Safari and a screen reader; the `GCF Network` on a real genome with families (none local); a Starship with a curated Starbase element in the final output's summary (the Starship dashboard's
element block is T801's); the tab titles and the live line on a slow server.

**Docs.** `docs/features_and_rules.md` WB-9, WB-11 and WB-14; `docs/web_app.md` (the five step pages are one bullet that says where the views are; the BGC Annotate step page is gone from the cluster-view bullet);
`CLAUDE.md` (one bullet; the T807 bullet no longer says the step pages stay). T809 words About, How to Use and the rest of CLAUDE.md for the new navigation; `docs/pipeline_five_steps.md` is history and is not edited.

**Follow-ups.** T813: the 30 exports of `web/src/utils/` that only the retired files read, with their tests, the locals `GcfNetworkGraph.tsx` kept, and the three panels above for the user. T809: About, How to Use, CLAUDE.md.
