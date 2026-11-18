# T799 · Web: sub-views, filters and the page of a table in the address, and one switch component

**Status:** todo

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
