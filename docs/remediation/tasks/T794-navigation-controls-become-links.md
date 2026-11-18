# T794 · Web: every control that goes to another place is a link

**Status:** done (t794-navigation-controls-become-links, one commit on top of main df9a3ad2; every navigation control of the inventory is a real link, the new scan and its list of buttons on purpose are in `frontendGuidelines.test.mjs`; `npm --prefix web test` 97 files and 3,641 tests pass, the build and the web job of `scripts/local_ci.py` pass; 104 rendered pairs of the base and the branch compared at 1280 and 390 px, light and dark, with the tab stops of the 52 light ones; 1440, 1920 and 320 px, the GCF drawer's link, the no-BGC notice and the Progress page's Home link were not run in a browser, see Outcome)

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

## Outcome

**What changed.** The tabs of the navigation strip, the header's links (brand, running job, About FunSuite-BGC-NP, How to Use), Back, Prev BGC and Next BGC, every "Go to Home" and "Back to Home" control, the Inspect / View / Open controls of the Explorer, the top hits, BGC Annotate's table, the chemistry tables, the gallery, the curated cards, a gene's BGC ids, the BGC Annotate card, the GCF drawer's Inspect and Explore buttons, and the points of the chemical-space plot are real `<a href>` built by `bgcLinkProps` and `pageLinkProps` of `web/src/utils/openBgc.ts` (new: the `from: 'strip'` option, `clickedControl`; gone: `pageOpener`, `openPage`). A clickable row or card keeps its pointer click, which gives way to the link inside it, and loses its own tab stop; the keyboard has the row's one link, named as the row was. At the first or the last cluster Prev and Next are links with no address and `aria-disabled`. A scatter point is an `<a>` in the SVG with the project's three-stroke ring layer; the export's reference instance draws the circle alone, so the exported SVG is byte for byte the same as before (compared on the genome: 14,695 bytes both, equal but for the date, no link in the file).

**Buttons on purpose** (they also change something): View results and Start Pipeline (a request, then a page), a completed run of the Home page (loads the sample), the class filter of the donut, the gene and tab selectors. The list is `BUTTONS_ON_PURPOSE` in `frontendGuidelines.test.mjs`; its T794 scan (`navigationFindings`, with mutants of the real sources) fails any other button, `role="button"` element or figure shape whose click handler navigates, and any row that is both a tab stop and a navigation. Rule WB-8 of `docs/features_and_rules.md`, a bullet in `docs/web_app.md` and a paragraph in `CLAUDE.md` say it.

**Checked.**
- `npm --prefix web test`: 97 files, 3,641 tests, 0 failures (each file run alone). `npm --prefix web run build` passes. `python scripts/local_ci.py --ref t794-navigation-controls-become-links --jobs web`: npm ci, npm test, npm run build passed. `ruff check src workflow tests` 0 findings; the 21 Python test files that read the docs or `CLAUDE.md` (1,310 tests, `-m "not integration"`) pass. No Python source changed, so the rest of the unit tier was not run.
- Base against branch, in headless Chrome 157, both served from git-less copies of the same tree (ports 8796 and 8797, scratch upload directories), the genome `GCA_012959155.1` and the Starships `SSB002279.1` and `SSB000683.1`, 26 pages (Home, Dashboard, BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties, Explorer pages 1 and 2, GCF network, BGC pages and their tabs, Gene Prediction, Help, and the pages with no dataset) at 1280 and 390 px, light and dark: 104 pairs. Document size equal in all; the text of the page equal in all (two pairs differed because the dataset had loaded in one capture and not in the other, and were equal on a second capture); the boxes of every element that is not a link or a button equal within 0.3 px, except the Chemical Structure gallery, whose six cluster ids became links (the count of non-control elements drops by six); no 4 x 4 block of any screenshot differs by more than 60 of 255 (the remaining pixel differences are text anti-aliasing: a build captured twice differs the same way); no sideways page scroll; no console error.
- Tab stops, 52 light pairs: the count and the names of every stop equal in all (one pair, Help at 390 px, differed through the same load race and was equal on a second capture: 23 stops both). A stop with no computed ring in the branch: the 11 points of the scatter, whose ring is the SVG layer, not a box shadow (checked on all 11: the three-stroke ring is drawn on each point, centred on it, the box outline off).
- Real keys and mouse (`Input.dispatchKeyEvent`, `Input.dispatchMouseEvent`) on the genome: Tab reaches the row's id link and Enter opens the cluster at the top of the page; a click on a cell of the row opens it; the Inspect and Export controls of a row (Export stays a button); a middle click on an id opens a new page at the cluster's address and leaves the page where it was; Prev BGC at the first cluster has no address and takes no focus; Next BGC by Enter with the window at 600 px leaves it at 600 px and keeps the focus on the link; Prev by Enter; a click on the strip's BGC Explorer tab from 600 px lands at the top; Tab reaches a scatter point and Enter opens its cluster.

**Changes a person can notice.** A link answers Enter, not Space: the Explorer row, the gallery card and the scatter point opened on Space before. The focus ring of an Explorer row moved from the row to its cluster id (the global outline inside the link), and that of a gallery card to the id on the card.

**Not run in a browser.** 1440, 1920 and 320 px; the GCF network's drawer link and Explore link (the datasets have one genome, so no family); the zero-BGC notice (no dataset has a loaded sample with no BGC); the Progress page's "Start Pipeline on Home" link (without a job the page leaves for Home). The source scan and the rendered-markup tests cover them.

