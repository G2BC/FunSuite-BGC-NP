// The part of the data context the `Clusters` view reads beyond the dataset: its filters (`BgcDataContext`), all at their defaults, and the clusters they let through (T808). The render tests stand in for the context
// (`globalThis.__bgcTestContext`); a test that renders the page `ExplorerPage` or the grid `BgcDataGrid` adds these fields to the dataset's own with `withClusterFilters`.
export const withClusterFilters = (context) => ({
  ...context,
  searchQuery: '', setSearchQuery: () => {},
  scaffoldFilter: 'All', setScaffoldFilter: () => {},
  classFilter: 'All', setClassFilter: () => {},
  tierFilter: 'All', setTierFilter: () => {},
  curatedLabelFilter: 'All', setCuratedLabelFilter: () => {},
  curatedSourceFilter: 'All', setCuratedSourceFilter: () => {},
  structureBasisFilter: 'All', setStructureBasisFilter: () => {},
  routeFilter: 'All', setRouteFilter: () => {},
  minSimilarity: 0, setMinSimilarity: () => {},
  resetFilters: () => {},
  filteredBgcs: context.report.bgcs,
});
