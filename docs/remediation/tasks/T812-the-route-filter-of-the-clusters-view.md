# T812 · Web: the structure route as a filter of the `Clusters` view

**Status:** todo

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
