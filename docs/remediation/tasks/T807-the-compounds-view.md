# T807 · Web: the `Compounds` view of a genome

**Status:** done (t807-the-compounds-view; 4,901 web tests pass, 18 skipped for want of local results as before, 0 fail, and the build green; `local_ci --jobs web` passed; the Python tests that read the docs and the web sources pass (859 + 317); the view run in headless Chrome 157 at 1920, 1440, 1280, 1100, 768, 390 and 320 px in both themes on the genome `GCA_012959155.1` (12 compounds) and checked for the menu item on a genome with no structure and on the Starships `SSB002279.1` and `SSB000683.1`; the layout is this card's own, shown in the screenshots of the Outcome for the user to review)

**Feature:** Web app · the genome part of stage 4

TypeScript · effort M · depends on: T806 · spec: `docs/redesign/proposal.md` §6.1 (when the view is offered), §6.5 and stage 4 of §9

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The gallery of structures, the chemical-space scatter and the radar live on the whole-sample halves of today's step pages. In the
approved design they are one view of a genome, offered only when some cluster holds a predicted structure or a curated compound. The
mock-ups describe the view and do not draw it: this card designs its layout from today's components.

## Read first

This is the one view of the plan with no approved mock-up. Its layout is shown to the user before T808 retires the pages it replaces.

## What to do

1. New `pages/CompoundsPage.tsx`: the gallery, the scatter and the radar of `DiscoveryPage.tsx`, with the route filter and the curated
   facets, on one page. Nothing new is computed.
2. The scatter and its export keep every rule they have (the reference frame, the focus ring layer, the pathway colours).
3. The view is offered by the rule of T797; a genome without a structure has no such item.

## Files

New `web/src/pages/CompoundsPage.tsx`, `pages/DiscoveryPage.tsx`, `components/discovery/MoleculeGallery.tsx`, `ChemicalSpaceScatter.tsx`,
`utils/chemicalSpace.ts`, `utils/structureGallery.ts`, `utils/viewMenu.ts`.

## Tests

`chemicalSpace.test.mjs`, `pathwayColours*.test.mjs`, the chemistry blocks of `resultStates.test.mjs`, pointed at the new page.

## Done when

On `GCA_012959155.1` the view shows the 12 structures of record and its scatter; on a genome with no structure the menu has no
`Compounds` item. Because no mock-up of this view was approved, the Outcome carries screenshots at 1280 and 390 px for the user.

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

The layout of the `Compounds` view was approved as built ("follow recommendation and continue"), so T808 may retire the whole-sample pages it replaces.

## Outcome

**For the user to review: the layout is this card's own** (no mock-up was approved), so the pictures come first. Real records of the genome `GCA_012959155.1` (81 clusters, 12 structures of record: six curated compounds of S2 analogues and six predicted core scaffolds), served by `funsuite view`, headless Chrome 157.

| 1280 px, light | 1280 px, dark | 390 px, light |
|---|---|---|
| ![Compounds, 1280 px, light](../../redesign/compounds/compounds-genome-1280-light.png) | ![Compounds, 1280 px, dark](../../redesign/compounds/compounds-genome-1280-dark.png) | ![Compounds, 390 px, light](../../redesign/compounds/compounds-genome-390-light.png) |

**The layout, top to bottom.** (1) The heading `Compounds` with the sample, organism and strain and the numbers (`12 compounds`, `6 curated compounds`, `6 predicted scaffolds`, `12 clusters`), in the words of the `Clusters` heading. (2) The filters in one panel, as `Clusters` draws its own: a list for each facet of the compounds that has two values or more (the cluster's biosynthetic class, the basis of its structure of record, its structure route, the curated match's label and source, each value with its number of compounds), a count (`Showing 12 of 12 compounds`) and `Reset Filters` while one is on. (3) Two columns from 1100 px: on the left the chemical-space scatter (and, where a predictor scored the compounds, the bioactivity radar), on the right a card for each compound under the panel title `Structures of record` (rule CJ-1). The plots are the components the Chemical Structure and Bioactivity & Properties pages had, unchanged, with every rule they have (the reference frame of their export, the focus ring in its own layer, the pathway colours, the BGC-MAP caveat); the left column keeps its place while the cards scroll in a window at least 1100 px wide and 760 px high (`.compounds-space` in `index.css`, `COMPOUNDS_STICKY_QUERY`), and below 1100 px the plots come first and the cards follow. (4) The cards (3 a row at 1280 px, 4 at 1440 and 1920, 1 at 390): the pipeline's drawing, the compound's mark and name, formula and mass (a predicted scaffold: its monomers), the cluster it comes from (the card's one link, to its Chemical Structure view) with its class, the basis of a curated structure (`Curated analogue (S2)`) or the `Core scaffold` chip of a predicted one (and `Partial` for the wildcard fragment BGC_067a), where it came from, the classes each classifier answered (a dagger where ClassyFire's class is of the compound without stereochemistry, with one footnote), the properties a tool computed (QED, LogP, TPSA, Lipinski) and the structure route. A value no record holds is no line: the partial scaffold has no property, and no dash or 0 stands for it. (5) What is wrong with Chemical Structure, Chemical Classification and Bioactivity & Properties is said after the cards, as on the `Clusters` view's Chemistry set.

**Nothing new is computed.** `utils/compoundsView.ts` is the one reader. The compounds are the genome dashboard's own cards (`chemicalStructuresDashboard.ts` `structureCards` over `genomeClusters`), so a compound has the same name, drawing and mark here as on the dashboard; each is joined by its key to the classes and properties the Chemistry set of `Clusters` reads (`clusterChemistry.ts` `chemistryRow`). A compound's mark is decided by its place among ALL twelve, so a filter never changes it. The filters select clusters (a cluster with several curated compounds keeps all of them), the plots follow the same clusters, and the choices are the address's: `class`, `basis`, `label` and `source` are the names the cluster table already has, and **`route` is new in `utils/viewRoute.ts` `CHOICE_SPECS`** (after `basis`; `BgcDataContext` does not read it, so the `Clusters` table is unchanged). An address that names a value the dataset does not have, or a facet that cannot change the list, reads as `All`: it hides no compound. A choice replaces the entry (history length unchanged in the browser).

**Offered when.** `Compounds` is in the menu of `GCA_012959155.1`; a scratch copy of its results without the Chemical Structure, Chemical Classification and Bioactivity & Properties reports (`GCA_nostruct.1`) has no such item and its `…/all/compounds` address opens its dashboard; the Starships `SSB002279.1` (one cluster) and `SSB000683.1` (no cluster) have none and the same address opens their dashboards. The rule is T797's (`utils/viewMenu.ts`, unchanged).

**Decisions to read.** (1) The card is not the dashboard's whole-card link: it has ONE link (the cluster id), so the drawing, the chips and the classes are plain content and a screen reader reads the card as an article named by the compound. (2) The status notes are at the end, not above the data (they are three tall amber boxes on this genome: 250 px before the first plot at 1280 px); the `Clusters` view puts the same notes above its table. (3) The route filter is the card's: the funnel's six route buttons are not drawn, a facet is, and the route is also a line of each card; for a curated compound it is the route of the cluster's PREDICTION (`Class only` says what the Chemical Structure step did, not how the compound was found). (4) A facet that cannot change the list is not drawn: here the label and the source are (three values each), on a genome whose compounds share one label they would not be. (5) `components/dashboard/sections/ChemicalStructuresSection.tsx` exports its `Drawing` (the `<img>` of T246) for the card; no other change to the dashboard. (6) The old whole-sample `DiscoveryPage` (`focus: 'all'`) is no longer reached by any address; T808 deletes it with `MoleculeGallery`, `TractabilityFunnel`, `ClustersWithoutStructure` and `CuratedClusterCard`, which only it used. (7) T812 (the route filter of the `Clusters` view) can use the name `route`: its first item, the choice in `CHOICE_SPECS`, is done; what remains is the reader in `explorerFilters.ts`, the context and the select in `FacetedFilters.tsx`.

**Tests.** New: `compoundsView.test.mjs` (20: the reader over the real GCA_012959155.1 records of `genomeDashboard.records.json.gz`: the twelve compounds against the dashboard's cards, the raw oracles of every class and property, the marks, the five facets with their counts, the address, an older report, the stylesheet's window), `compoundsPage.test.mjs` (19: the page rendered: heading, cards, one link each, drawings as images, chips, classes, the two columns and `data-sticky`, the legend and footnote, the filters with a choice, none left, one column, the empty cases, the status after the data, no empty component) and the T807 block of `frontendGuidelines.test.mjs` (the sources, 53 mutants). Changed: `sampleViews.test.mjs` (`compounds` is its own page), `viewChoices.test.mjs` (`route`), the three heading pins of `frontendGuidelines.test.mjs`.

**Browser checks.** `funsuite view` on port 8807 with a scratch upload directory and a scratch copy of the genome's results (the curated join and BGC Annotate's blocks as T805 prepared them), the batch folder opened as a folder; headless Chrome 157 on its own port. The genome at 1920, 1440, 1280, 1100, 768, 390 and 320 px in both themes: no sideways page scroll, nothing wider than its box, no text under 12.33 px, 12 cards (1, 3, 4 and 4 a row at 390, 1280, 1440 and 1920 px), no console error; the contrast of every text node of the page, computed from the rendered colours, is at least 4.5:1 (3:1 for large text) at 1280 and 390 px in both themes (321 nodes each). Sticky: at 1280 x 900 the plot column stays 8 px under the header (top 98 against a header of 90) at every scroll position until the cards end, at 1280 x 700 it scrolls away (`static`). Interaction: the menu item opens the view; choosing a route, a class and a second facet narrows the cards and the scatter's points (11, 2, 1, 0 and, for `basis=predicted&route=A_ASSEMBLE`, 6 cards and 5 points: the partial scaffold has no point), `Reset Filters` clears the address, a stale address (`?route=SKIP&class=Polyketide&label=S1`) shows all twelve. Real Tab and Shift+Tab at 1280 px light and 390 px dark over 50 to 60 stops: every filter, card link and button shows the project's ring and none is under the header; the scatter's points are SVG links whose ring is the figure's own layer (as on the pages it came from) and are 11 to 18 px, as they were.

**Not verified.** Firefox and Safari (`position: sticky` in a grid cell is standard, not seen there); a screen reader; the radar, the one-column layout and the `label`-only and `source`-only filters on live data (this genome has no bioactivity score and its labels and sources have three values: the cases are rendered over the real records edited in `compoundsPage.test.mjs`); a genome with the curated-join step run before the fix of T805's predicted drawings (the cards read the dashboard's reader, so they show what it shows).

**Docs.** Rule WB-15 and the page list and WB-13 of `docs/features_and_rules.md`; the `Compounds` entry of `docs/web_app.md`; one bullet of `CLAUDE.md`. The About and How to Use pages do not name the view (T809 words the new navigation).

**Follow-ups.** T808 deletes the step pages and the components only they used; T812 finishes the route filter of `Clusters`; T809 words `Compounds` in About and How to Use.
