# T794 · Web: every control that goes to another place is a link

**Status:** todo

**Feature:** Web app · stage 1 of the redesign

TypeScript · effort M · depends on: nothing · spec: `docs/redesign/proposal.md` §4 (the inventory), §6.2 and stage 1 of §9

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Today most controls that open a cluster, a page or a tab are buttons with a click handler, or whole rows and figure points with one. They
cannot be opened in a new tab, copied or bookmarked, and a screen reader announces a button where a link is meant. The redesign rests on
addresses, so this comes first. Nothing looks different after this card.

## What to do

1. Every control whose only effect is to go to another place becomes a real `<a href>` built by the helpers that exist (`bgcLinkProps`,
   `pageOpener` of `utils/openBgc.ts`). The landing rules of that file stay as they are (where the window lands, when it stays).
2. Where a whole row, card or figure point is the target today, the id inside it becomes the link and the row keeps its pointer click, so a
   click anywhere on the row still works and the keyboard has one tab stop with a name.
3. An SVG point that opens a cluster is a link (`<a>` inside the SVG) with the focus ring the project already draws for SVG shapes.
4. A control that changes something on the page (a filter, a disclosure, a switch) stays a button.
5. The scans of `frontendGuidelines.test.mjs` are extended: a navigation control that is not a link fails, with the list of the controls
   that are buttons on purpose.

## Files

`web/src/utils/openBgc.ts`, `components/layout/Navbar.tsx`, `pages/VisualizerPage.tsx` (Back, Prev, Next), `components/explorer/BgcDataGrid.tsx`,
`components/annotation/BgcAnnotateTable.tsx`, `components/dashboard/TopHitsTable.tsx`, the gallery and the structure cards
(`MoleculeGallery.tsx`, `ClustersWithoutStructure.tsx`, `CuratedClusterCard.tsx`, `CuratedPropertyRows.tsx`), `ChemicalSpaceScatter.tsx`,
`SequenceGenesSection.tsx`, `GeneRoleTable.tsx`, `GcfNetworkGraph.tsx`, and the five pages that hand them the opening function.

## Tests

`openBgc.test.mjs`; the button and link scans of `frontendGuidelines.test.mjs`; the tests that pin Enter and Space on an Explorer row.

## Done when

Every place of the inventory of §4 that goes somewhere can be opened in a new tab with the middle button and shows its address on hover.
The rendered pages are pixel for pixel the pages before, at 1280 and 390 px, light and dark. Tab order and the count of tab stops are
unchanged (`docs/redesign/tools/count_tab_stops.js` gives the count before and after).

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
