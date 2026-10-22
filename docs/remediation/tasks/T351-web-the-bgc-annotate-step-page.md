# T351 · Web: the BGC Annotate step page (`#/bgc-annotate`)

**Status:** done (branch `t351-web-bgc-annotate-step-page`, <this commit>; `npm --prefix web test` 1194 pass / 0 fail / 18 skipped (the base `t303-compact-step-tabs` 1128 / 0 / 18), `npm --prefix web run build` green, `python -m pytest -m "not integration"` 5381 passed; measured in headless Chrome 155 with real keys on the demo sample `NC_007199.1` and the BGC Annotate trees of T281 (partial annotator set `NC_007198.1`, no annotator `NC_007199.1_noann`), base against branch, 1440 / 1366 / 1280 / 1024 / 768 / 390 / 320 px, light and dark; not run: Firefox, Safari, a real phone, a whole-genome dataset (the largest annotated tree on this host has 9 BGCs; 63 clusters were made by rewriting the response))

**Decision made (2026-10-21, decision 42):** T303 is decided, option B (the step tabs lose their icons and every tab's padding goes from `px-3` to `px-2`); task 2 reads it there.

## Decided

**The user, 2026-10-22 (board decision 50, recorded on a separate board branch):**

- The fifth step tab "Step 2: BGC Annotate" is added and the navigation strip **accepts the scroll**. Against the recommendation (T303's
  note: drop the four icons that remain and tighten the gaps and the padding, about 132 px, which is cramped), the remaining icons stay and
  the gaps and the padding stay as T303 left them.
- With five tabs the strip is about 1,321 px wide in its 1,214 px box, so it scrolls sideways at every desktop width.
- T180's `revealFocused` and `scroll-m-1.5` must keep every tab reachable and in view on a keyboard focus: verified with real Tab and
  Shift+Tab at 1440, 1366, 1280, 1024, 768, 390 and 320 px.
- The active tab (`aria-current`) must be scrolled into view when its page loads: verified; if it is not, and the active "Step 2" tab on
  `#/bgc-annotate` starts out of view, say so, and fix it only if the fix is small and in the strip's own code.

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort M · depends on: T281 (stacked below) · spec: `docs/pipeline_five_steps.md` §3.8 (the route
`#/bgc-annotate`), `docs/bgc_annotate.md` §2.2 and §2.7

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed
under **Files**.

## Why this card exists (written by T281 on 2026-10-21)

`docs/pipeline_five_steps.md` §3.8 names a step page for BGC Annotate at `#/bgc-annotate` and gave it to T281, as the comments of
`web/src/utils/steps.ts`, `App.tsx` and `Navbar.tsx` did. T281's card (its Files, Do and Done-when) asked for the BGC page's tab,
the gene table and the track only, and T281 built those: the BGC page's "Step 2: BGC Annotate" tab, the gene table's BGC Annotate
columns and the track's "Colour by". The sample-level page was left out, to keep the card to its scope. Until it exists, BGC Annotate
has no route and no tab in the navigation strip (`STEP_ROUTES` has no entry; `stepsWithPages()` leaves it out).

## Task

1. A page at `#/bgc-annotate` (`STEP_ROUTES[BGC_ANNOTATE]`, `App.tsx`'s step routes, the navigation strip from the catalogue):
   one row per BGC of the dataset with BGC Annotate's summary as `utils/annotationRecord.ts` gives it (genes per role and per
   level, integrity and unknown fractions, TF and TC families, the annotators that ran), each row opening the BGC page on its
   BGC Annotate tab (a way to open that tab from a route: `VisualizerPage` keeps its tab in local state today); the
   not-computed state when no BGC has a summary or the run ran no annotator (`ANNOTATION_NOT_IN_DATASET`,
   `ANNOTATION_NO_ANNOTATOR` and the command, as the tab says them).
2. The navigation strip gains a fifth step tab: card T303 (the strip no longer fits at 1366 and 1440 px with four) is open; read
   its decision first, or measure the strip with five tabs and add the finding there.
3. Update `steps.test.mjs` (BGC Annotate gets a route), `frontendGuidelines.test.mjs` (the T253 navigation pins, the T281
   one-reader scan over the new page), the Help page's list of pages, `README.md` and `docs/pipeline_five_steps.md` §3.8.

Verify: `npm --prefix web test && npm --prefix web run build`; a headless render of the page on a reconciled sample, one
with a partial annotator set and one whose run had no annotator, at 1280 / 390 / 320 px, light and dark, Tab through the
rows.

Files: `web/src/pages/` (new page), `web/src/App.tsx`, `web/src/utils/steps.ts`, `web/src/components/layout/Navbar.tsx`,
`web/src/pages/VisualizerPage.tsx` (open on a tab), `web/src/tests/steps.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`,
docs.

Commit: `feat(web): add the BGC Annotate step page`

## Outcome

**What was built.** `#/bgc-annotate` is BGC Annotate's step page; the navigation strip has its fifth step tab; a BGC page can be opened on a tab from an address.

- **The page** (`web/src/pages/BgcAnnotatePage.tsx`, `components/annotation/BgcAnnotateTable.tsx`, `components/common/NoDatasetScreen.tsx`; `App.tsx` routes `stepOfRoute(...) === BGC_ANNOTATE` to it, `utils/steps.ts` gives `STEP_ROUTES` the `#/bgc-annotate` entry, so `stepsWithPages()` lists five steps and `Navbar.tsx` `dashboardItems`, unchanged, takes the fifth tab from the catalogue). One row per BGC of the dataset, in the dataset's order: the id (a 24 px button) with its class and gene count, the genes per role (the BGC page's role chips with their counts), per evidence level (E1 to E5, a level with no gene left out), the catalytic-integrity words, the unknown-role words, the TF and TC families (`not run` / `none` / the values), the annotators that ran and those that did not. The cells reuse the BGC tab's pieces (`IntegrityWords`, `unknownWords`, `FamilyList`, now exported by `BgcAnnotationCard.tsx`, whose output is unchanged). The page reads nothing itself: `annotationRecord.ts` gained `annotationOverview(bgcs)` (the one reader; the T281 scan covers the new files and runs mutants over them), `overviewWords(counts)` and two sentences, `ANNOTATION_NONE_IN_DATASET` and `ANNOTATION_NO_ANNOTATOR_ANY`, the sample-wide twins of `ANNOTATION_NOT_IN_DATASET` and `ANNOTATION_NO_ANNOTATOR` ("for any cluster", "every gene of every cluster"; the tab's two are byte for byte as before). States: no cluster has a summary, or every summary is of a run that ran no annotator, is the sample-wide sentence plus the command (`AnnotationNotComputed`, the BGC tab's component) and no table; a mix is rows, each cluster with none saying so in a note under its id (`Not computed: ...`, the tab's sentences, as wide as the scroller shows, `[container-type:inline-size]` only while a note exists, the T239 precedent) and no count; a dataset with no BGC is `NoBgcNotice`; no dataset is `NoDatasetScreen` ("No Consolidated Dataset Loaded", the way home and the processed samples). The table is a real `<table>` (caption, `th scope="col"` for the eight columns, `th scope="row"` for the cluster) in a labelled, focusable `overflow-x-auto` region with the ring pair; no inner vertical scroll.
- **The tab address** (`utils/bgcRoute.ts`): `#/bgcs/<id>?tab=<tab>`, `<tab>` one of `annotate`, `structure`, `classification`, `bioactivity`, `genes`, `mobilome`, `consensus`, `synteny` (`BGC_TAB_IDS`, the order of `VisualizerPage`'s tabs: a test compares them), read only when the route ends with `?tab=<letters>` (any other route is an id as a whole, as before; an unknown tab is ignored); `App.tsx` parses it through `parseBgcRoute`; `VisualizerPage` takes a `tab` prop (initial state of `activeTab`, and again when the route names a tab while the page is open, never when it names none: Prev / Next BGC go to `#/bgcs/<id>`, built by `bgcRoute`, and keep the tab the person is on). The hash routing is still hand-rolled; T179's skip link keeps the hash and the Home fallback for an unknown hash is unchanged.
- **The row opens the BGC page on its tab and at its top**: `openBgc` sets the selected BGC, navigates to `bgcRoute(id, 'annotate')` and calls `window.scrollTo({ top: 0 })`: a route change keeps the scroll position (measured: the BGC page opened 1,345 / 1,804 / 1,959 px down from row 9 at 1280 / 390 / 320 px; the Explorer's Inspect keeps it too, 616 / 1,045 / 1,129 px, and was left alone: no other page changed).
- **The strip** (decision 50, the user): the five-tab strip is 1,321 px (1,562 px with About and How to Use below 768 px) in a 1,214 px box (1,208 at 1280, 952 at 1024, 712 at 768, 350 at 390, 280 at 320), so it scrolls sideways at every desktop width; the other icons, `gap-1` and `px-2` are as T303 left them (its pins say so, and a T351 pin does). Header height: 155.19 px at 1440 / 1366 / 1280 px again (149.19 on the base, whose strip fitted: the 6 px scrollbar is back), unchanged at 1024 (155.19), 768 (210.38 and 176.78 in mobile emulation) and below (110).
- **The current tab is scrolled into the strip when its page loads** (it was not): measured on the base, the current tab started out of view at every window the strip scrolls at (GCF Network 218 px out of the strip at 1024 px, 890 px at 320 px; BGC Explorer 213 px at 768; BGC Visualizer 100 px at 1024 px; Chemical Structure 44 px at 390 px), and the new Step 2 tab, at 221 to 364 px of the strip, would start 14 px cut at 390 px and 84 px at 320 px (whole at 768 px and wider). `Navbar.tsx` takes `activeTabId` (the first item `getIsActive` marks) and a `useLayoutEffect` over `[activeTabId, hasActiveRun]` calls `revealInStrip(strip, current)` of `utils/focusScroll.ts` (the pure `stripScrollFor`: the least `scrollLeft` that puts the tab 6 px, `scroll-m-1.5`, inside the nearer edge; only the strip's own `scrollLeft`, never `scrollIntoView`). It runs when the current TAB changes (another page, or the run loads and its tabs appear), not when only the cluster of the BGC page changes, so a strip the person scrolled is not moved back. After it, the current tab is wholly in the strip in 180 of 180 states (the seven common routes, `#/bgc-annotate` and `#/bgcs/<id>?tab=annotate`, at the 10 window states: the seven widths, and 768 / 390 / 320 px again in mobile emulation; both themes); the base had it out of view in 56 of its 140 states.

**Measured** (headless Chrome 155 over CDP, `funsuite view` on scratch copies of the trees, base = `t303-compact-step-tabs` 64a21b1b on port 8352, branch on 8351, scripts and results in `$SCRATCH/T351/`):

- **Keyboard through the strip** (real `Input.dispatchKeyEvent` Tab and Shift+Tab, 1440 / 1366 / 1280 / 1024 / 768 / 390 / 320 px, light and dark): Home, Step 1, Step 2, Step 3, Step 4, Step 5, BGC Explorer, BGC Visualizer, GCF Network and, below 768 px, About Pipeline and How to Use, in that order (the base: the same without Step 2); every stop `:focus-visible` with the ring, every tab wholly inside the strip (at least 3.83 px from its edge at the end of the range, the 4 px padding; the base 3.7 to 4), Shift+Tab the exact reverse; the same on `#/bgc-annotate`.
- **Nothing moved but the strip**: of 6,358 to 6,380 element boxes outside the strip per window state (7 routes x 2 themes: Home, BGC Mining, Chemical Structure, BGC Explorer, a BGC page, GCF Network, About), 0 moved at 1024 px and below (including 768 / 390 / 320 px in mobile emulation) and, at 1280 to 1440 px, every box moved by exactly the header's 6 px. No page scrolls sideways in any of the 320 states (the base's 140, the branch's 140 and the 40 of the two new routes), `innerWidth` stays the device width in mobile emulation, every tab is at least 24 x 24 px.
- **The page** (3 datasets x light / dark x 1280, 390, 390 mobile, 320, 320 mobile): no sideways page scroll, no text under 12.33 px, every button at least 24 px; Tab goes region then the 9 cluster buttons in order and Shift+Tab back, none under the sticky header, the ring is cyan-700 (light) and cyan-400 (dark) with 21 px of room on the left inside the region; Enter on the second row goes to `#/bgcs/BGC_002_NC_007198.1?tab=annotate` with the BGC Annotate tab selected, at 1280 / 390 / 320 px, both themes. A real run with a partial annotator set (`NC_007198.1`: six of 13 annotators): 9 rows, "Not run: the catalytic_integrity annotator ..." in the integrity and TF cells and the six annotators in the last column; a real run with no annotator (`NC_007199.1_noann`): the sample-wide not-computed note and the command, no table. A rewritten response (one cluster with no summary, one with a run that ran no annotator): "9 clusters: 7 with a summary, 1 from a run that ran no annotator, 1 with no summary in the loaded dataset." and the two notes, 704 px wide at 1280, 276 at 390 and 212 at 320 (the scroller shows 1,160 / 318 / 254). 63 clusters (the 9 real ones seven times): 63 rows, 3,277 elements, 17 to 30 ms for the two frames after a sideways scroll. Routes: `#/bgcs/<id>` opens the tab it always did; `?tab=annotate`, `?tab=synteny` open those; `?tab=settings` opens the default; a link or Forward to `?tab=annotate` while the page is open on another tab switches to it; Prev / Next BGC keep the tab; the skip link keeps the hash and focuses `<main>`; `#/nope`, `#/bgc-annotate/`, `#/step2`, `#/bgc-annotate?x=1` and `#/bgcs?tab=annotate` open Home.

**Tests**: `frontendGuidelines.test.mjs` (T351 block: the strip, the page, the table, the no-dataset screen, the Help section, no step number in the new files; 55 mutated sources; the T281 one-reader scan now runs mutants over the new page and table; the two strip pins carry the new `ref`), `bgcRoute.test.mjs` (new, 15 mutants), `focusScroll.test.mjs` (new, `stripScrollFor` oracles, a random property and 17 mutants), `steps.test.mjs` (BGC Annotate has its route, 4 mutants), `annotationRecord.test.mjs` (`annotationOverview` over the real records, 12 mutants). **Docs**: `README.md` (the Step 2 item, the strip, the tab address), `CLAUDE.md` (the router line, the strip's sentence, a T351 bullet), `docs/pipeline_five_steps.md` §3.8, `docs/bgc_annotate.md` §2.7, the Help page's new section "BGC Annotate: What Each Gene Does".

**Known and left**: the BGC Explorer, Dashboard and Discovery links to a BGC keep the scroll position (as they always did; only the new page scrolls to the top); the page has no sort or filter; the per-gene evidence rows stay on the BGC tab (cards T350, T352); the "no dataset" screen is a fourth copy of a screen the Dashboard, Explorer and Discovery pages each spell out (a shared `NoDatasetScreen` now exists; moving those three onto it would change three other pages and was left); a strip that is 1,321 px wide never fits, which is the user's decision, so a keyboard user passes 9 tab stops (11 below 768 px) to reach the page content; `NC_007199.1` is the only annotated dataset with a role mix this size on this host.

