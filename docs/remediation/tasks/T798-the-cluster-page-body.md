# T798 · Web: the cluster page says its place once and opens on a one-row gene strip

**Status:** done (t798-the-cluster-page-body, one commit on top of t797; `npm --prefix web test` 3,970 pass, 0 fail, 18 skipped as at the base (3,912 passed before); `tsc` and `npm --prefix web run build` pass; the Python tests that read docs (594) pass; the page was run in headless Chrome 157 on the genome `GCA_012959155.1` and the Starships `SSB002279.1` and `SSB000683.1`, 192 states at 1920 to 320 px in both themes, and the export of the full track was compared byte for byte with the t797 base in 5 states; not run in Firefox or Safari)

**Feature:** Web app · stage 7 of the redesign

TypeScript · effort M · depends on: T797 · spec: `docs/redesign/proposal.md` §6.2, §6.12 and stage 7 of §9; mock-ups `a1`, `a6`, `b1`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

With the context bar and the view menu in place, the cluster page still repeats its heading, opens on the full three-track figure and
carries a card that belongs to one view.

## What to do

1. The heading of a cluster is drawn once.
2. The track is a one-row gene strip by default, with `Show the full track` (default 12 of the proposal). The full track keeps every
   rule it has today: its keys act only while the focus is in its card, the canvas is as wide as its card, the figure exports at its
   reference frame.
3. The CASSIS boundaries card moves into the BGC Mining view.
4. A Starship's cluster has no `Starship Machinery` view; the machinery is on the Starship dashboard.
5. The page width cap rises from 1,280 px to about 1,600 px on data pages (default 12).

## Files

`web/src/pages/VisualizerPage.tsx`, a wrapper around `components/visualizer/GenomicTrackCanvas.tsx`, `components/inspector/CassisBoundariesCard.tsx`, `utils/bgcRoute.ts`,
`index.css`.

## Tests

The block of `frontendGuidelines.test.mjs` that pins the track, the CASSIS card and the order of the views. `starshipMachinery*.test.mjs`.
The track tests are unchanged.

## Done when

A cluster page matches mock-up `a1` (and `a6` in the dark theme). `Show the full track` opens today's figure unchanged, and its export
is the same file as before.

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

**What was built.** Every view of a cluster has the same top, as in mock-up `a1` (`a6` in the dark theme): the cluster's id as the page's one visible `<h1>` with its class and swatch, evidence tier and how it was counted, place with length and gene count on one line, and under it the notes of this cluster alone (`components/visualizer/ClusterHeading.tsx` over the pure `utils/clusterHeading.ts`); then the track, by default a one-row gene strip (`ClusterGeneStrip.tsx` over the pure `utils/geneStrip.ts`: every gene on one axis, to scale, the drawing as wide as its box so one unit is one CSS px, coloured by `geneRole`, a legend that counts each role from the new `roleTally` of `utils/geneColour.ts`, an unknown gene a dashed outline (`isOpenRole`), the selected gene's heavy outline, a title on each shape, no text in the figure and no control but the button); then the view under its own title (`viewTitle` of `utils/viewMenu.ts`, the menu's words without the step number). `Show the full track` (`ClusterTrack.tsx`, the one `TrackToggle` button) opens `GenomicTrackCanvas` unchanged but for the removal of its own heading and two props (`onShowStrip`, which draws `Show the one-row strip`, and `focusOnMount`); the choice is the chooser's state, kept while the person moves between the clusters and the views of the page, never stored, and the focus moves only after the person's own click. The CASSIS boundaries card is part of BGC Mining's view, under the tool predictions. The page column is one variable: `--page-max` in `index.css` (80rem, `1600px` under `[data-page-width='data']`, which `App.tsx` sets for a place of the results and not for Home, Progress, About, How to Use or the rules), read by the context bar, the view-menu row, `<main>` and the footer.

**Readings and decisions, to read before T799 and T801.** (1) `App.tsx` draws its screen-reader `<h1>` for every place except a cluster's: the cluster page passes the heading id (`PLACE_HEADING_ID`, still named by `App.tsx` alone) to its own visible heading, so a cluster place has one top heading and the focus rule of T795 (the heading takes the focus when the link that was on the page has gone) still works; after a keyboard follow the heading shows the global ring, after a mouse click it does not. (2) The full track is kept open across clusters AND views while the page stays (the track's Left and Right keys go to the next cluster with it still open); the card says "the choice ends with the page". T799 may put it in the address (`?show=`) if the sub-view rule wants it there. (3) A cluster with no gene record draws no figure: one line (`No gene records for this BGC`, the track's own words, a test keeps them equal) and the button, because the full figure holds the tool evidence. (4) A page of prose is every route that is not a place of the results (`place.stage === 'none'`): Home, Progress, About, How to Use and the rules keep 80rem. (5) The Starship Machinery view of a Starship's cluster: `decideRoute` and the menu (T797) already remove it, and `VisualizerPage` holds no Starship-only code of its own to delete (its one line draws the tab for the views the address names, which are a genome's now). `StarshipMachineryTab` and its readers keep their element, component and captain-family-gene sections, which only a Starship has and which nothing can reach now: T801 draws the machinery on the Starship dashboard and should move or delete them there, with `starshipMachinery*.test.mjs` (the readers' tests are over a real Starship record and stay true). (6) The mock-up's tool-predictions panel is its simplified drawing; the page keeps today's `ToolConsensusMatrix`.

**Tests.** New `geneStrip.test.mjs` (31 tests, 26 mutants of the module: the axis, 1-based inclusive geometry, the arrows and their heads, the legend and its counts and order, the two sources, the selected gene, the empty cluster, the width), `clusterHeading.test.mjs` (14 tests, 13 mutants), `clusterPageRender.test.mjs` (10: the real `App` over real clusters, the one visible heading, the strip's markup, the view titles, the CASSIS card in BGC Mining's view only, a Starship's cluster, the whole-sequence BGC, a cluster with no gene, the full track's card with no heading of its own, the width marker), the T798 block of `frontendGuidelines.test.mjs` (39 mutants of the page, the heading, the strip, the toggle, the chooser, the track card, the CSS variable and the three components that read it) and a `viewTitle` test in `viewMenu.test.mjs`. Changed: the blocks that pinned the track's header (the heading, the anchor-only note, the split and whole-sequence notes), the CASSIS card's place, the scaled-figure scan (the strip is a scaled figure with no text), the mining-folder registry, the T795 heading block (a second heading is a mutant now) and the page-width pins of the bar, the menu row and `openBgc.test.mjs`.

**Browser checks.** Headless Chrome 157, the app built from this branch and served by `funsuite view` on port 8798 (the genome copied from the main checkout's results, the batch folder opened as a results folder); the t797 base built in a detached worktree and served on another port for the export comparison. 12 pages (a genome cluster's six views, a cluster with a CASSIS list, the genome dashboard, a Starship's cluster in two views, the whole-sequence cluster of a Starship, its dashboard and About) at 1920, 1440, 1280, 1100, 1024, 768, 390 and 320 px in light and dark (192 states), and nine whole-sample pages at 1920, 1440, 1280 and 390 px: no sideways page scroll, nothing wider than the window outside a scroller, no text under 12.33 px, one `<h1>`, the page column 1,600 px at 1920 (1,280 on About), the bars and the page lined up to the pixel, the strip at scale 1.000 with one shape for each gene, its button at least 24 px high. Keyboard (both themes): the Tab walk of the page (21 and 24 stops) has a visible ring on every stop (cyan-700, cyan-400); Enter on `Show the full track` opens the figure and gives the focus to its card; ArrowRight with the focus in the card opens the next cluster with the figure still open, and does nothing with the focus on the body or on a menu link; the figure stays open across a change of view; Enter on `Show the one-row strip` returns the focus to the strip's button. **The export of the full track is the same file as before**: the SVG exported by the t797 base and by this branch (the figure opened with the button) is byte for byte identical for a genome's cluster at 1440 light, 1280 dark and 390 light, and for a Starship's cluster at 1920 light and 320 dark.

**Not verified.** Firefox and Safari; a screen reader (the names and states are pinned by the render test, not heard); the PNG export (the SVG file is the one compared; the PNG is drawn from the same sheet); a cluster page in a window under 320 px.

**Docs.** Rule WB-12 of `docs/features_and_rules.md`, `docs/web_app.md` (the cluster page and the CASSIS card), the Help page's section on one BGC, and `CLAUDE.md`.

**Follow-ups.** T801: move or delete the Starship-only sections of `StarshipMachineryTab` (item 5). T799: decide whether the full track belongs in the address. T808: nothing from this card.

