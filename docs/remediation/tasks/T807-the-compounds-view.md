# T807 · Web: the `Compounds` view of a genome

**Status:** todo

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
