# T812 · Web: the structure route as a filter of the `Clusters` view

**Status:** done (t812-the-route-filter-of-the-clusters-view; 4,920 web tests pass, 18 skipped for want of local results as before, 0 fail, and the build green; `local_ci --jobs web` passed; the Python tests that read the docs and the web sources pass (778); the filter run in headless Chrome 157 on the genome `GCA_012959155.1` (81 clusters) at 1280, 1100, 390 and 320 px in both themes, with real clicks, Tab and Back)

**Feature:** Web app · the filter T806 left out

TypeScript · effort S · depends on: T806 · spec: `docs/redesign/proposal.md` §6.5 (row 16 and the row "Chemical Structure: funnel and route strip": "the route is a filter of `Clusters`, columns Chemistry"); rule WB-13 of `docs/features_and_rules.md`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**.

## Why this card exists

The Chemical Structure page has a funnel whose route buttons (`Filter by <route>: <n> clusters (<p>%)`: Partial, Homology analog, Class only,
Needs review, Skipped, and Assembled where a cluster has it) filter its gallery. The proposal moves that filter to `Clusters` with the
Chemistry columns. T806 built the one table with its three sets of columns and the Explorer's filters, which had no route filter, and left
this one out so that card stayed one reviewable change: a person can read the route of each cluster in the Chemistry set, but cannot yet
narrow the list to one route.

## What to do

1. A choice `route` in the address (`utils/viewRoute.ts` `CHOICE_SPECS`, T799's table: each value the dataset records, the default `All`
   left out, a value the dataset does not have read as the default, a change of filter drops `page`), read by `BgcDataContext` with the other
   table filters (`utils/explorerFilters.ts`).
2. The predicate is `structureRoute.ts` `matchesRouteFilter` over `routeFilterId`, the one reader of the route: no component reads
   `structure_route`. The words of the options are `ROUTE_WORDS`; a cluster with no Chemical Structure record has its own option only where
   some cluster has none (T431: a facet no cluster records a value for is not drawn).
3. A select in the filters' panel (`components/explorer/FacetedFilters.tsx`), with the number of clusters each route holds beside its name,
   drawn in every set (the choice is the table's, not the Chemistry columns'); `Reset Filters` clears it; the count line says how many
   clusters the filters leave.

## Files

`web/src/utils/viewRoute.ts`, `utils/explorerFilters.ts`, `context/BgcDataContext.tsx`, `components/explorer/FacetedFilters.tsx`,
`utils/structureRoute.ts` (read), `docs/features_and_rules.md` (WB-13 names the new choice).

## Tests

`explorerFilters.test.mjs` and `viewRoute.test.mjs` (the choice, its default, a value the dataset lacks), `choicesRender.test.mjs` (the select
and its counts over the real records of `curatedChemistry.records.json`), the T806 block of `frontendGuidelines.test.mjs` (the select is a
form control that writes the address; no component reads the route).

## Done when

`#/s/<sample>/all/clusters?columns=chemistry&route=<route>` lists only the clusters of that route, a link to it opens the same list in another
browser, and the filter is in the address, not in a component state.

## Verify

```bash
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

Then run the app (`funsuite view --host 127.0.0.1 --port <a free port, never 8080> --no-browser`) and check the filter in a real browser on
the genome `GCA_012959155.1` at 1280 and 390 px, light and dark.

## Outcome

**Item 1 came from T807.** T807 needed `route` for its own filter of the `Compounds` view and added the choice to `utils/viewRoute.ts` `CHOICE_SPECS` (after `basis`, before `score`; free text, default left out), so this card reused it: only its comment now names both views. What was left is items 2 and 3.

**What changed.** The route is a filter of the `Clusters` table in every set of columns, and it is the address's.

- `utils/explorerFilters.ts`: `ExplorerFilters.routeFilter` (`All`, or the code of a route some cluster has: `A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`, or what a failed routing, an older report or a cluster with no Chemical Structure record leaves, the same codes the `Compounds` view's `route` holds); `routeFacet(bgcs)` (the list: `routeGroups` of `structureRoute.ts`, the groups some cluster has, each with its words and the number of clusters, in the route strip's order; a cluster with no Chemical Structure record is an option only beside a cluster that has one, and a dataset in which none has a record has no list at all, so an address that names a route there filters nothing); `passesRouteFilter` (the predicate: `matchesRouteFilter` over `routeFilterId`); `route` in `FilterName` and `CLEARED_FILTERS` (a change of filter drops `page`, Reset removes the route and keeps `columns`).
- `context/BgcDataContext.tsx`: `routeFilter` and `setRouteFilter` beside the other filters (the address's, `replace`, no state of its own); `filteredBgcs` applies `passesRouteFilter`.
- `components/explorer/FacetedFilters.tsx`: a select `Filter by structure route` after the curated facets, `All structure routes` then `<route words> (<clusters>)` (the words and counts of T807's list on the `Compounds` view, whose count is of compounds), drawn in every set, `Reset Filters` and the count line (`Showing 14 of 81 BGCs`) know it.
- No component reads the route: `structureRoute.ts` stays the one reader (nothing there changed).
- Docs: rule WB-13 and WB-7 of `docs/features_and_rules.md`, `docs/web_app.md` (Clusters), the How to Use page's sentence on the filters, and the structure routing guide's "as built" paragraph.

**Tests.** `explorerFilters.test.mjs` (the choice read, a route the dataset lacks or written in words reads `All`, the list and its counts over the six real clusters of `curatedChemistry.records.json` and over derived ones with no record and an older report, the predicate, Reset, 11 new mutants), `viewChoices.test.mjs` (the cluster table's address with a route), `clustersView.test.mjs` (the select rendered in the three sets, its counts, the switch keeping the route, the no-record case, the form control), `choicesRender.test.mjs` (the real provider reads the route of the cluster table's address and of no other place; the clusters the filters leave over the six real clusters), the T806 block of `frontendGuidelines.test.mjs` (the select is a named form control that writes the address, drawn only where a cluster has a route, no component reads the route, 13 new mutants) and the stubs of five render tests.

**Live check** (`funsuite view` on port 8812, a scratch copy of the genome's results, headless Chrome 157): the list offers Assembled (6), Partial (14), Homology analog (23), Class only (24), Needs review (11) and Skipped (3), as the card says, and each choice lists exactly that many rows (`Showing 6 of 81 BGCs` ... `3 of 81`); a choice replaces the address entry (history length unchanged) and drops `page`; the three sets keep it (`?columns=chemistry&route=B_CLASS` lists 24 rows in each), the switch links keep it, the Chemistry set's structure column says `Assembled` on all six rows of `route=A_ASSEMBLE`; opening a cluster and pressing Back returns to the filtered list; a stale address (`route=NO_CHEMICAL_STRUCTURE_RECORD`, `route=Assembled`) lists all 81 and the list shows `All`; the dataset with no Chemical Structure record (`GCA_nostruct.1`) draws no list and an address that names a route hides nothing. No sideways page scroll at 1280, 1100, 390 and 320 px; the select is 13.33 px text at 17.85:1 (light) and 18.20:1 (dark) with a 4.76:1 / 4.19:1 border, and a real Tab reaches it from the basis list with the cyan-700 / cyan-400 ring (`:focus-visible`).

**Not verified:** the options list opened in the native popup (headless Chrome draws none); the keyboard choice of an option with the arrow keys (the browser's own behaviour for a `select`, which the other filters share).
