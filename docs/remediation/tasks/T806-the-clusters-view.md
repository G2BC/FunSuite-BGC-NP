# T806 · Web: the `Clusters` view, one table from four

**Status:** done (t806-the-clusters-view; 4,727 web tests pass, 18 skipped for want of local results as before, 0 fail, and the build green; `local_ci --jobs web` passed; the view run in headless Chrome 157 at 1920, 1440, 1280, 1100, 768, 390 and 320 px in both themes on the genome `GCA_012959155.1` (81 clusters: 50 + 31 rows), and the Starships `SSB002279.1` and `SSB000683.1` opened as a folder, which have no `Clusters` view; the route filter is left to T812)

**Feature:** Web app · the genome part of stage 4

TypeScript · effort L · depends on: T797 · spec: `docs/redesign/proposal.md` §6.3, §6.5 (where today's panels go) and stage 4 of §9; mock-ups `a3` and `a10`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

A genome's clusters are listed in four tables today (the BGC Explorer, the BGC Annotate page, the Chemical Classification page and the
Bioactivity & Properties page), each with its own columns, sort and filter. The approved design has one view, `Clusters`, with three sets
of columns.

## What to do

1. One table from `BgcDataGrid`, `BgcAnnotateTable` and the two chemistry tables, with three column sets chosen by a switch whose choice
   is in the address: overview, annotation, chemistry. The rule that a column no cluster has a value for is not drawn stays.
2. The filters of the Explorer, with their values in the address. The pager fix of the proposal: the page stays in range when a filter
   narrows the list.
3. The id of a cluster is the link to it. Every cell keeps its one reader (`knownCluster`, `evidenceTier`, `annotationRecord`,
   `structureRoute`, `toolStates`), and the columns the user removed on 2026-11-08 do not come back.
4. `BGC Explorer` is now the view `Clusters` (default 11 of the proposal).

## Files

`web/src/pages/ExplorerPage.tsx`, `components/explorer/BgcDataGrid.tsx`, `FacetedFilters.tsx`, `components/annotation/BgcAnnotateTable.tsx`,
`pages/DiscoveryPage.tsx`, `ClustersWithoutStructure.tsx`, `context/BgcDataContext.tsx`.

## Tests

The Explorer, BGC Annotate and chemistry blocks of `frontendGuidelines.test.mjs`, `resultStates.test.mjs`, `annotateStates.test.mjs`,
rewritten for the one table. A test of the pager over a filter that empties a page.

## Done when

The view matches mock-up `a3` and holds 81 rows of the *Fusarium* genome without a sideways page scroll at 1280 px (mock-up `a10`).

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

**What it does.** A genome's `Clusters` view (`#/s/<sample>/all/clusters`, the view menu's second item; the old `#/bgcs` is replaced by it) is ONE table of its clusters in place of the BGC Explorer's grid and, as columns, of the BGC Annotate, Chemical Classification and Bioactivity & Properties tables. `pages/ExplorerPage.tsx` draws the heading `Clusters` with the sample, its organism and strain and the numbers of clusters and scaffolds (`utils/clusterTable.ts` `tableFacts`; the app draws no heading of its own for this place), the filters' panel and the table, fifty rows a page. The three sets are the address's `columns` (`overview` default, `annotation`, `chemistry`: T799's name, nothing added to `utils/viewRoute.ts`), chosen by the one `SegmentedControl` as links `hrefWith({ columns, page: null })`, so a change of set keeps every filter and drops the page. The cluster's id is the row's one link and its class a swatch and its word, the first two columns of every set.

**The three sets.** *Overview* is the Explorer's own columns (id, class, coordinates, length, tier, BGC Annotate's summary, the curated reference match, GCF ID or MIBiG reference family where recorded) with their cells unchanged (`ClusterTierCell`, `ClusterAnnotateCell`, `KnownClusterCell`, `NoGcfCell`, `ReferenceFamilyCell`). *Annotation* is BGC Annotate's table (`annotationRecord.ts` `overviewRow`): genes per role and per evidence level, and, each only where some cluster has a value (`utils/clusterTable.ts` `annotationColumns`), the catalytic-integrity share, the unknown-role share, the transcription-factor and TCDB families, the resistance candidates behind the release gate and the failed annotators; a cluster with no summary says so in one cell, and where no cluster has one the page says so once instead of the table; the annotated TSV, GFF3 and GenBank are offered under the table in this set only. *Chemistry* is what the three chemistry pages said of each cluster (`utils/clusterChemistry.ts`: one row for each compound of the structure of record, the cluster's cells spanning them): the route badge and the basis of the structure of record, or the producer's reason for none; the cluster's own classes; the compound with its NP-Classifier and ClassyFire classes (a dagger on a class of the compound without stereochemistry, one footnote); MW, LogP, TPSA, QED and Lipinski (each a column only where some compound has it, a compound with none saying which tool gave none); and the top predicted bioactivity where a predictor wrote one (none does today, so no column). It has no BGC Annotate column. A column no cluster has a value for is not drawn, in every set.

**The pager fix.** `clusterPage` keeps the page in range: `?page=9` over 81 clusters shows page 2, a filter that leaves 24 shows page 1 with no pager, and a filter that leaves none shows the one empty row. The pager is two links (`Previous page`, `Next page`, the end of the list dashed and `aria-disabled`) that keep every filter.

**The header sticks** in a window at least 1280 px wide and more than 500 px high (`CLUSTERS_TABLE_WIDE_QUERY`, equal to the `.clusters-region` block of `index.css`, as T803's `.genes-region`): there the region has no sideways scroll and the page's scroll padding takes the header row's height (`--thead-height`, measured), so a focused link is never left under either bar; narrower, the table scrolls sideways in a labelled region that is a tab stop only where it can scroll. The table keeps the browser's automatic layout: at 1280 px the 81 clusters of the *Fusarium* genome take 1,184 px of the 1,208 px the region has, in every set, because an id breaks after each underscore (`components/common/Breakable.tsx`, a `<wbr>`) and does not squeeze its neighbours, the tier is kept on its line and the class swatch wraps.

**Decisions to read.** (1) The step pages (`BgcAnnotatePage`, `DiscoveryPage`, `ClustersWithoutStructure`) and `BgcAnnotateTable.tsx` are NOT deleted: T808 retires them with their components, and until then the view menu keeps their temporary items; the card's file list names them as the sources of the columns, not as files this card removes. (2) The route filter of the old Chemical Structure funnel is not built (the Explorer had none, the card does not ask for it); the proposal wants it as a filter of `Clusters`, so T812 holds it. (3) QED and the top bioactivity moved from the Explorer to the Chemistry set, where the user's 2026-11-08 removals do not touch them, and the Overview has no Nearest captain, Structure route, Structure or BGC-MAP column (`frontendGuidelines.test.mjs` fails each coming back). (4) `ExplorerStatesNote` and the three `StepStatusPanel`s are drawn for the set shown with `reasons={false}`, so the Chemistry set keeps one line for each degraded step and no long reason (decision 73). (5) `BgcDataGrid` keeps its name and its place: it is now the shell and the Overview rows, with the other two sets in their own files; `BgcDataContext.tsx` needed no change (T799 already reads the table filters from the address).

**Tests.** New: `clusterTable.test.mjs` (the readers: page, facts, the three sets' words, the annotation columns, 25 mutants), `clusterChemistry.test.mjs` (the Chemistry rows and columns over the six real clusters of `curatedChemistry.records.json`, derived predicted, scored and missing-property cases, 19 mutants), `clustersView.test.mjs` (20: the page, the switch's links and `aria-current`, each set rendered over real records, the pager over a filter that empties a page, the empty row, the head of each set), and the T806 block of `frontendGuidelines.test.mjs` (the one reader of each set, the region, the CSS equal to the reader, the removed columns, 56 mutants). About 60 tests of the old tables in `annotateStates`, `annotationRecord`, `choicesRender`, `curatedChemistryRender`, `resultStates`, `sampleViews` and the Explorer and chemistry blocks of `frontendGuidelines.test.mjs` moved to the one table; no scan was weakened (a mutation anchor moved with the source it pins).

**Browser checks.** `funsuite view` on port 8806 (a scratch upload directory, the genome's results copied to the scratchpad, the batch folder opened as a folder) and headless Chrome 157 on its own port. The genome at 1920, 1440, 1280, 1100, 768, 390 and 320 px, light and dark, in the three sets and on page 2: no sideways page scroll anywhere, nothing wider than its box outside the table's region, no text under 12.33 px, 50 rows on page 1 and 31 on page 2 (1280 px: table 1,184 px of 1,208). Real Tab and Shift+Tab (`Input.dispatchKeyEvent`) at 1280 px light, 1100 and 390 px dark over 135 to 140 stops each: every stop has a focus ring, none is under the sticky header (the skip link is above it by design), no target under 24 x 24 px, the region is a tab stop only where it scrolls, the pager's Next link is reached. `?page=9` shows page 2, `?columns=zzz` is the Overview, a filter with no match shows the one row, the filter plus page 2 shows page 1, and the Starships' `…/all/clusters` opens their dashboard with the line that says what was asked for.

**Not verified.** Firefox and Safari (`position: sticky` against the page with `overflow-x: visible` is standard, not seen there; an outline on a `<tr>` is not used: the id link draws the focus); a screen reader (the names, the `aria-current` of the switch and the sr-only head of the Export column are pinned by the render test, not heard); the resistance and failed-annotator columns and the predicted-structure rows of the Chemistry set on live data (the *Fusarium* genome has none of them: they are checked over the real Af293 records and derived ones in `clustersView.test.mjs`); a genome with a BiG-SCAPE run over several genomes (the GCF column). Five tests of `tests/test_features_and_rules.py` (`bgc_annotate.go_enrichment.*`) fail on the base branch as well (the document states constants the code does not have yet): not this card's.

**Docs.** Rules WB-7 (the `Clusters` view, its three sets, the header), WB-8 and WB-13 (fifty rows a page, a change of set drops the page) and the page list of `docs/features_and_rules.md`; `docs/web_app.md` (the Clusters entry and the pages that named the BGC Explorer); `CLAUDE.md` (one bullet after the Starship dashboard's). The About and How to Use pages still say "BGC Explorer" in places: T809 rewrites them with the new navigation.

**Follow-ups.** T808 deletes the step pages, `BgcAnnotateTable.tsx` and the components only they used; T812 adds the route filter; T809 words the new navigation in About and How to Use.

