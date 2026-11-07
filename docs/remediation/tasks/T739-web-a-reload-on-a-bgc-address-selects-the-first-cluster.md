# T739 · Web: after a reload on `#/bgcs/<id>` the selected cluster is the first one, so the navigation strip's BGC Visualizer tab opens another cluster (found by T456)

**Status:** done (t418-t210-t223-t224-t739-web-small-fixes, commit 5 of that branch; measured in headless Chrome 157 on the 9-BGC NC_007199.1 tree of T456: after a reload on `#/bgcs/BGC_004_NC_007199.1` the strip's BGC Visualizer tab opened BGC_001 on the base at 1280 and 390 px, light and dark; on the branch it opens BGC_004 in the four states; unverified: the browser's Back and Forward after a reload, which the same effect handles by its route dependency but which was not driven)

**Feature:** BGC page selection

Web (`web/src/pages/VisualizerPage.tsx`, `web/src/utils/bgcRoute.ts`) · effort S · depends on: T456 · spec: —

## Why this card exists

T456 found it on its base without carding it. `VisualizerPage` synced the selected cluster from the route in an effect that depended on `[bgcId]` alone. A reload on `#/bgcs/<id>` renders the page before the dataset has arrived (`currentBgc` is undefined, the effect does nothing) and `BgcDataContext` then selects its first cluster (`setSelectedBgcId(loadedData.bgcs[0]...)`), after which `bgcId` has not changed and the effect does not run again. The page showed the cluster of the address (`currentBgc` is found by `bgcId`), but `selectedBgcId` was `bgcs[0]`: the navigation strip's BGC Visualizer tab (`#/visualizer`, which shows the selected cluster) and everything else that reads the selection opened BGC_001 instead of the cluster in the address.

## Task

The address decides the selection after a reload. `selectionForRoute(routeBgcId, clusterIds, selectedId)` (pure, `utils/bgcRoute.ts`) gives the cluster the address makes the selected one: a cluster of the loaded dataset that is not already selected; a route that names none (`#/visualizer`, an empty id), a cluster the dataset does not hold and an already selected cluster decide nothing. `VisualizerPage`'s effect asks it when the route changes and when the dataset does (`[bgcId, report.bgcs]`), and never depends on the selection itself, so a select that does not navigate is not undone.

Files: `web/src/pages/VisualizerPage.tsx`, `web/src/utils/bgcRoute.ts`, `web/src/tests/bgcRoute.test.mjs`.

Verify:

```bash
npm --prefix web test && npm --prefix web run build
funsuite view "$RESULTS" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8739 --no-browser   # open #/bgcs/<a cluster that is not the first>, reload, click the BGC Visualizer tab of the strip
```

Done when: after a reload on a cluster's address the strip's BGC Visualizer tab opens that cluster.

## Outcome

Tests: `bgcRoute.test.mjs` (eight oracles of `selectionForRoute`, a pin of the page's effect and its dependencies, five mutants).
