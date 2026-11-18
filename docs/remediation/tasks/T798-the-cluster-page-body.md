# T798 · Web: the cluster page says its place once and opens on a one-row gene strip

**Status:** todo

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
