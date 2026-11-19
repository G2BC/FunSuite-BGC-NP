# T796 · Web: the context bar with the sample picker, the scope and the cluster picker

**Status:** done (t796-the-context-bar, one wip commit and one final commit on top of t795; `npm --prefix web test` 3,868 tests pass, 0 fail and 18 skipped as at the base (3,772 passed before); `tsc` and `npm --prefix web run build` pass; the Python files that read docs or web sources pass (`test_features_and_rules`, `test_docs_layout`, `test_step_words`, `test_server_rules_document`, `test_report_names`, `test_results_folders`: 436); `python scripts/local_ci.py --ref t796-the-context-bar --jobs web` passes (npm ci, npm test in 75 s, npm run build) on the commit before this text was added to the card; the app was built and run on port 8796 and the bar was measured and driven with real keys and clicks in headless Chromium at 1920, 1440, 1280, 1100, 1024, 768, 390 and 320 px on `GCA_012959155.1`, the Starships `SSB002279.1` (one cluster) and `SSB000683.1` (none) of the opened batch folder, the About, Home and Progress pages and a derived stress sample; the dark theme was checked for the focus rings and one 1280 px render, not at every width; not run: Firefox and Safari, and a real running job (the job item was drawn by answering `GET /api/pipeline/status` with a running job))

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

## Outcome

**What was built.** The header is the context bar of the approved mock-ups over the temporary strip. `components/layout/Navbar.tsx` was rewritten: the first row (`.ctx-bar`, 48 px) holds the wordmark (a link Home), the path (sample picker, Prev and Next for a sample of an opened folder, the scope, the cluster picker, Prev and Next), the link back to the results on a page that names no sample, the running-job link, and `About` / `How to Use` / the theme switch; the second row is the old strip, kept as T795 left it but without About and How to Use (the bar carries them at every width). New: `SamplePicker.tsx`, `ClusterPicker.tsx` and the shared `Picker.tsx` (`PickerShell`, `Stepper`), the pure `utils/contextBar.ts` (every decision: the two lists and their filter, `sampleNeighbours`, `clusterNeighbours`, `viewForClusterChoice`, `buildTrail`, `splitId`, `backLink`, the keys `pickerKeyAction` and `pickerButtonKeyAction`) and `utils/useBarTightness.ts` (a measurement of the path that sets the bar's `data-tight`: the running job's label gives way first, then the wordmark). `index.css` holds the bar's widths (the `--id-keep` rule, the wrap below 1100 px, the panel inside the window) and the new scroll-padding rule. Gone: the cluster page's breadcrumb, Back link, Prev BGC / Next BGC and `OrganismPanel.tsx` (deleted, and removed from the nine pages and the dashboard banner that drew it), and the footer's list of steps (the footer keeps `Source code`). The header is sticky only from 1100 px wide and over 500 px high (`max-[1099px]:relative`, with a `scroll-padding-top: 0` rule of the same width). Rule WB-10 in `docs/features_and_rules.md`, a bullet in `docs/web_app.md`, `CLAUDE.md` (the new bullet and the sentences the card made stale: the header's height and sticky rule, the strip's width, WB-8's list, the About rule).

**Readings and decisions, to read before T797 and T798.** (1) Prev and Next for the samples exist only among the samples of an OPENED results folder, in the folder's order, as the mock-up generator draws it (`build_mockups.py`: `siblings` are the samples with the same `folder`); the server's own results and a folder of one have none. (2) No cluster picker when no detector called a cluster, for a genome as well as a Starship (the generator's genome branch draws a picker with "No cluster in this sample"; an empty list is what §6.2 forbids); the whole-sequence BGC is never offered, and when an address names it, its id is the path's current level in plain text. (3) The card's "a Starship's cluster has no Starship Machinery view (default 7)" is done for the bar (a choice of cluster never carries that view for a Starship) and NOT for the cluster page: its own tab and `decideRoute` are T798's item 4, so a Starship's cluster page still lists the tab until then. (4) The header is no longer sticky below 1100 px (`proposal.md` §6.10: the bar wraps into up to three rows there); it was sticky at every width. (5) The bar's width is the page's own cap (`max-w-7xl`, 1216 px of content), not the mock-ups' 1600 px, which stage 9 brings with the page width; the consequence is measured: the stress sample (69 and 47 characters, a job running) gives up the job's label and the wordmark at 1440 px as well (at 1920 px it fits whole). (6) `OrganismPanel` took its taxonomy lineage, NCBI id and BGC counter with it: the sample picker says the organism and strain, and the dashboards' heads (T801, T804) must say the rest. (7) A page with no sample shows the link back to the last place of the tab (`Back to <cluster> · <view> in <sample>`, §6.9 and mock-up `a11`), which the card's list does not name. (8) A disabled Prev or Next is `<a role="link" tabIndex={0} aria-disabled>` (dashed), so it keeps its place in the keyboard order. (9) `PickerShell` takes an `initiallyOpen` prop that only the render tests pass (a server render cannot press a button). (10) The list inside a panel is `tabIndex={-1}` on purpose: Chrome makes a scroller with no tabindex a tab stop, which made Tab stop on the list before it left the panel.

**Tests.** New `contextBar.test.mjs` (83 tests over the real 369 samples and 49 clusters of `contextBar.records.json`, derived cases marked, the keys as a table plus an every-focus-every-key sweep, and 45 mutants of the module) and `contextBarRender.test.mjs` (13: the real `App` with the stub context, a genome's cluster page, the first cluster's disabled Prev, the whole genome, a Starship with one cluster, a Starship with none, the whole-sequence address, a sample not yet loaded, About / Home with and without the link back, and the two panels drawn open). Rewritten in `frontendGuidelines.test.mjs`: the T124 job-item block, the T154 header block (the bar, text floor and targets, sticky, About and How to Use, the job item), the T170 padding blocks (the second width, the `KNOWN` sticky list), the T142 parent surface and separator, the T155 and T162 pins, the T247 block (now the bar's long ids: a scan with 20 mutants), the T253 footer line, T303 and T351 strip pins, T421, T456 and T794 inventories (the Prev, Next and Back controls moved into the bar), the About-name block and the rules-page mutant; `resultsPlaceRender.test.mjs` and `starfishScope.test.mjs` follow. 

**Browser checks.** Light theme at 1920, 1440, 1280, 1100, 1024, 768, 390 and 320 px on 8 places (genome cluster, whole genome, Starship with one cluster and its cluster, Starship with none, About, Home, Progress): no sideways page scroll, nothing of the bar outside the window, no control of the bar under 24 px, no text of the bar under 12.33 px, the path never longer than its row. Keyboard: Tab and Shift+Tab in the order drawn (skip link, wordmark, sample, scope, cluster, Prev, Next, About, How to Use, theme, strip), a ring (cyan-700 / cyan-400) on every control in both themes, 0 of 60 Shift+Tab stops under the sticky header at 1280 and 1100 px; the pickers: Down, Up, Home, End (no wrap), typing from a link goes to the field, Enter on a typed query opens the first match, Escape returns the focus to the button, Tab out closes the panel, a click outside closes it, a Ctrl click opens a second tab and leaves the panel open, Down on the closed button opens it; a choice of cluster keeps the view and from the whole sample opens BGC Mining; the scope link, Prev and Next of the samples (SSB000683.1 to SSB000685.1) and the link back from About and from Home. The panels stay inside the window at every width (620 px from 1100 px, the window's width minus 32 below) with the current sample or cluster in view. Stress (derived by replacing the ids in the answer: a 69-character sample, 47-character clusters, a job running): fits at 1280 and 1440 px by giving up the job's label and the wordmark; the id is cut in the middle with its last 9 characters kept (`BGC_003_NODE_22_leng… 111_pilon`).

**Not verified.** Firefox and Safari; the dark theme at every width; a real job (the job item was drawn by answering the status request); the screen reader reading of the pickers (names and states are pinned by the render test, not heard); a results folder of thousands of samples (368 were opened: the list renders every sample, no virtualisation).

**Follow-ups.** T797 replaces the strip with the view menu and should remove `Home` and `BGC Visualizer` from it, take `data-tight` into account if the menu shares the row, and delete the strip's pins (`compactStepTabFindings`, `stripFindings`, the T180 reveal blocks); T798 draws the cluster's heading once and removes the Starship Machinery view of a Starship's cluster (`decideRoute`, `VisualizerPage`'s tabs); T801 and T804 give the dashboards' heads the taxonomy the organism panel drew.
