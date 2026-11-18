# T796 · Web: the context bar with the sample picker, the scope and the cluster picker

**Status:** todo

**Feature:** Web app · stage 6 of the redesign

TypeScript · effort L · depends on: T795 · spec: `docs/redesign/proposal.md` §6.2 (one control per level), §6.7 (what happens when it does not fit), §6.8 (keyboard and focus), §6.9 and stage 6 of §9; mock-ups `a1`, `a2`, `a5`, `a9`, `a10`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Today the place is said five times (header strip, breadcrumb, Back, the organism card, the footer's step list) and changed in three
different ways. The approved design says it once, in one bar: which sample, the whole sample or one cluster, which cluster.

## What to do

1. `Navbar.tsx` is rewritten as the context bar of the mock-ups: the wordmark; the sample picker; for a results folder, Prev and Next in
   the folder's order (default 8 of the proposal); the scope (`Whole genome` or `Whole Starship`); the cluster picker with Prev and Next;
   `About`, `How to Use`, the theme switch; the running-job item.
2. New `SamplePicker.tsx` and `ClusterPicker.tsx`: a button that opens a panel with a search field and a list. The key handling is
   hand-written and tested as pure functions (arrows, Home, End, type to filter, Enter, Escape, focus back on the button). The panel is
   a native `<dialog>` or a popover that stays inside the window at every width (§6.7).
3. A Starship with no detected cluster has no cluster picker (default 6 of the proposal). A Starship's cluster has no Starship Machinery
   view (default 7).
4. The breadcrumb, the Back link, the organism card and the footer's step list go; the footer keeps its `Source code` link, which the
   licence requires.
5. Kept from today's header: the measured `--header-height` variable that the page's scroll padding reads; the rule that the header is
   not sticky in a window under 500 px high; the running-job item and the request behind it.
6. At 1280 to 1535 px the header says `About`; from 1536 px, and always for screen readers, `About FunSuite-BGC-NP` (decision 2 of the
   proposal, as the mock-ups draw it).

## Files

`web/src/components/layout/Navbar.tsx` (rewritten), new `components/layout/SamplePicker.tsx` and `ClusterPicker.tsx`, `components/layout/Footer.tsx`,
`components/common/OrganismPanel.tsx` and the places that draw it, `utils/resultsFolders.ts`, `index.css`, `utils/useHeightVariable.ts` (kept).

## Tests

The header blocks of `frontendGuidelines.test.mjs` (the two-row layout, the sticky height, the focus rules). `starfishScope.test.mjs`,
`aboutHelpPages.test.mjs`. New picker tests: the key handling and the filter as pure functions; the list of 368 samples; ids of 90
characters (mock-up `a9`); 81 clusters (mock-up `a10`).

## Done when

The bar matches mock-ups `a1`, `a2` and `a5` at 1280, 1440 and 1920 px and does not scroll sideways down to 320 px. Tab reaches every
control in the order drawn, Shift+Tab the reverse, and no focused control is under the sticky header. The pickers open, filter, choose and
close with the keyboard alone.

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
