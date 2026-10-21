# T351 · Web: the BGC Annotate step page (`#/bgc-annotate`)

**Status:** todo

**Decision made (2026-10-21, decision 42):** T303 is decided, option B (the step tabs lose their icons and every tab's padding goes from `px-3` to `px-2`); task 2 reads it there.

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
