# T799 · Web: sub-views, filters and the page of a table in the address, and one switch component

**Status:** done (t799-sub-views-in-the-address; 4,076 web tests and the build green; the pages run in headless Chrome 157 at 1920, 1440, 1280, 768, 390 and 320 px in both themes on `GCA_012959155.1` and on the Starships `SSB002279.1` and `SSB000683.1`; not run: Firefox, Safari, a screen reader, a GCF network with real families)

**Feature:** Web app · stage 8 of the redesign

TypeScript · effort M · depends on: T798 · spec: `docs/redesign/proposal.md` §6.6 (the query names) and stage 8 of §9

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Several choices inside a view are lost on reload and cannot be linked: which compounds are shown, which reference the synteny figure
compares, which gene's evidence is open, which columns and filters a table has. The same kind of two-or-three-way switch is written four
times.

## What to do

1. The query names of §6.6 (`show`, `ref`, `genes`, `gene`, `columns`, and a table's filters and page) are read and written through
   `utils/viewRoute.ts`. Each has a default that is left out of the address.
2. One `SegmentedControl.tsx` (a group of buttons with `aria-pressed`, the ring pair, 24 px targets) replaces the switches of the curated
   chemistry panel, the synteny source, the gene tables and the track's colour mode.
3. Back and Forward step through the choices; a link with a choice opens on it.

## Files

New `web/src/components/common/SegmentedControl.tsx`, `CuratedChemistryPanel.tsx`, `SyntenySourceParts.tsx`, `AllGenesSection.tsx`,
`GenomicTrackCanvas.tsx`, `GcfNetworkGraph.tsx`, `FacetedFilters.tsx`, `BgcDataGrid.tsx`, `context/BgcDataContext.tsx`, `utils/viewRoute.ts`.

## Tests

New tests for the query helpers (each name, its default, an unknown value). The switch blocks of `frontendGuidelines.test.mjs`.

## Done when

Each choice survives a reload and a copied link. The four switches look and behave alike.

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

"keep both as built": the two readings this card took are confirmed. A click on a switch option or on the pager adds a history entry, and
the switch is made of links with `aria-current`, not buttons with `aria-pressed`.

## Outcome

**What was built.** What a person chooses inside a view is in the address, and the app has one switch. `utils/viewRoute.ts` holds the query (`CHOICE_SPECS`: `columns`, `show`, `ref`, `entry`, `genes`, `gene`, `track`, `colour`, `layout`, `q`, `scaffold`, `class`, `tier`, `label`, `source`, `basis`, `score`, `page`; each with its words and a default that is left out; `choiceOf`, `patchQuery`, `routeWithQuery`, `carriedQuery`). `utils/hashRoute.ts` makes the address an external store and is the one file that replaces a history entry (it also fires the `hashchange` that `replaceState` does not). `utils/useViewChoices.ts` and `utils/useSelectedGene.ts` are what a view asks. `components/common/SegmentedControl.tsx` replaced the curated chemistry's `Show`, the synteny `Compare with`, the genes' `All genes / Outside every BGC`, the track's `Colour by` and the network's `Orbits / Grid`. The full-track choice of T798 is `track=full` (and its way back a link); the cluster table's filters (`BgcDataContext` keeps its API but reads the address, only in the `clusters` view, through `utils/explorerFilters.ts`) and its page (`BgcDataGrid`, a pager of two links) are the address's; the open gene (`gene`) is the address's on the cluster page, the genes' tables and the outside list; the dashboard's class button opens `clusters?class=<class>`; `sampleViews.ts` reads `columns` through `choiceOf`. Links to another cluster or another view carry `track` and `colour` and drop the rest (`openBgc.ts` `setLinkedCarry`, the view menu's `carried`).

**Decisions to read.** (1) **History.** `docs/redesign/proposal.md` §6.2 says every sub-view choice, filter, page and the gene shown REPLACE the history entry; this card says Back and Forward step through the choices. The options of a switch, the pager and the track's two links are real links (new entries, Back steps through them, the page does not move); typed words, filters chosen from a list and the gene whose evidence is open replace the entry. One place decides it (`useViewChoices` `hrefWith` against `replace`). To follow the proposal to the letter, the switch and pager would call `replace` too. (2) **Links, not pressed buttons.** The card says "a group of buttons with `aria-pressed`"; §6.2 and §6.8 say sub-view switches are links with `aria-current`. The switch is a link, so Ctrl or Cmd click opens a choice in another tab, and `aria-pressed` stays on a filter or a toggle only (a test lists the three files). (3) `track` and `colour` are carried by the links to another cluster or view (the T798 behaviour, kept: the figure stays open while Prev, Next and the view menu are used); `show`, `ref`, `entry`, `gene` and `genes` are dropped, as §6.2 says. (4) A value the dataset does not have for a facet (a class no cluster has) reads `All` and the select shows `All`; a page past the end shows the last page and Previous goes to the one before the page shown. (5) The `Show the full track` toggle became a link (`aria-expanded` kept); Back and Forward never move the focus (`toggledByPerson` is spent once the change is drawn, and only a plain click marks it).

**Tests.** New: `viewChoices.test.mjs` (names, defaults, values, patches, carried, 22 mutants), `hashRoute.test.mjs` (a stand-in window, 11 mutants), `explorerFilters.test.mjs` (the six real clusters of Af293 chromosome 6, 16 mutants), `choicesRender.test.mjs` (the switch markup, the genes of a real Gene Prediction sample, the pager over 35 clusters, the filters, the network's layout, `class` and `q`), a T799 block of `clusterPageRender.test.mjs` (the real `App`: `track=full`, `colour`, carried links, the open gene) and of `frontendGuidelines.test.mjs` (the one component, the five places, the states that are gone, 33 mutants). Rewritten because their pinned markup changed: the switch checks of `curatedChemistryRender`, `syntenyRender`, `ruleLinksRender`, `bgcRoute`, `openBgc` and the T606, T639, T771, T795, T797 and T798 blocks.

**Browser checks.** `funsuite view` on port 8799 from this branch (the genome linked from the main checkout's results, the batch folder opened as a results folder), headless Chrome 157 on its own port. Real keys and clicks: typing in the search (the address gets `?q=`, no history entry, the focus stays); a class and a tier chosen, Reset; the pager (`page=2`, Back and Forward step through pages, `page=99` shows the last, junk values read as defaults); the dashboard's class button; the curated chemistry switch (`show=predicted`, Back, reload); the synteny switch and the entry chooser (`ref=funbgcs&entry=FBGC00330`, kept by a reload); `Show the full track` (focus on the track card, then the colour switch, Next cluster and the view menu carrying `track=full&colour=mining`, Back x3 back to the strip with the focus left alone, forward x2, reload); a gene opened in BGC Annotate (`gene=`, reload keeps the drawer and the strip's outline, Close removes it) and a gene clicked on the full track from BGC Mining (opens BGC Annotate with the gene and the track carried); a Starship's genes (`genes=outside`, `gene=`, reload, back to all drops the gene). A matrix of 11 places x 6 widths (1920, 1440, 1280, 768, 390, 320) x 2 themes = 132 states: no sideways page scroll, no text under 12.33 px, every switch inside the window. Screenshots of the switch, the colour switch, the pager and the focus ring in both themes at 1280 and 390 px were read; the ring is the project's pair (cyan-700 / cyan-400, 2 px).

**Not verified.** Firefox and Safari; a screen reader (the names and states are pinned by the render tests, not heard); the GCF network with real families (no sample here has them: the layout switch, `class` and `q` are rendered from the mining scenario `full`); `columns` has no switch yet (T806 draws the table whose sets it names).

**Docs.** Rule WB-13 of `docs/features_and_rules.md` (new) and WB-6, WB-8, WB-9 and WB-12 (changed), `docs/web_app.md`, the How to Use page's gene strip entry, `CLAUDE.md`.

**Follow-ups.** T806: the `columns` switch (a `SegmentedControl` over `hrefWith({ columns })`). The gene table's own search box and the Chemical Structure page's route filter keep component state; both go with the pages T806 and T808 retire. Decision for the user: whether the switch and the pager should replace the history entry as the proposal says (item 1 above).
