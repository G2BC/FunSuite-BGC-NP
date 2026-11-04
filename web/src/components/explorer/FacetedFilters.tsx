import React from 'react';
import { Search, Filter, RotateCcw } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { mibigHitScore } from '../../utils/mibigScore';
import { knownClusterHit } from '../../utils/knownCluster';
import { tierFacet } from '../../utils/evidenceTier';
import { BASIS_FACET_WORDS, LABEL_FACET_WORDS, SOURCE_FACET_WORDS, curatedFacetOptions } from '../../utils/curatedChemistry';

export const FacetedFilters: React.FC = () => {
  const {
    report,
    searchQuery,
    setSearchQuery,
    scaffoldFilter,
    setScaffoldFilter,
    classFilter,
    setClassFilter,
    tierFilter,
    setTierFilter,
    curatedLabelFilter,
    setCuratedLabelFilter,
    curatedSourceFilter,
    setCuratedSourceFilter,
    structureBasisFilter,
    setStructureBasisFilter,
    minSimilarity,
    setMinSimilarity,
    resetFilters,
    filteredBgcs,
  } = useBgcData();

  const bgcs = report.bgcs || [];

  // The score slider filters on a MIBiG hit score; with none recorded for any BGC it has nothing to filter and is not drawn (T431).
  const hasHitScores = bgcs.some((b) => mibigHitScore(knownClusterHit(b)) !== null);

  // Scaffolds list
  const scaffolds = Array.from(new Set(bgcs.map((b) => b.scaffold))).sort();

  // Classes list
  const classes = Array.from(new Set(bgcs.map((b) => b.consensus_class))).sort();

  // The tier words some BGC records, each with its count (T443 d): the evidence tiers, or the tool-count words of an older report
  const tierOptions = tierFacet(bgcs);

  // The curated-chemistry facets (T606) list the values some cluster has; a facet no cluster records a value for is not drawn (T431)
  const facets = curatedFacetOptions(bgcs);
  const curatedSelects = [
    { id: 'label', label: 'Filter by curated match label', all: 'All curated labels', value: curatedLabelFilter, set: setCuratedLabelFilter, options: facets.labels.map((v) => [v, LABEL_FACET_WORDS[v]] as const) },
    { id: 'source', label: 'Filter by curated match source', all: 'All curated sources', value: curatedSourceFilter, set: setCuratedSourceFilter, options: facets.sources.map((v) => [v, SOURCE_FACET_WORDS[v]] as const) },
    { id: 'basis', label: 'Filter by structure basis', all: 'All structure bases', value: structureBasisFilter, set: setStructureBasisFilter, options: facets.bases.map((v) => [v, BASIS_FACET_WORDS[v]] as const) },
  ].filter((facet) => facet.options.length > 0);

  const isFiltered =
    searchQuery !== '' ||
    scaffoldFilter !== 'All' ||
    classFilter !== 'All' ||
    tierFilter !== 'All' ||
    curatedLabelFilter !== 'All' ||
    curatedSourceFilter !== 'All' ||
    structureBasisFilter !== 'All' ||
    minSimilarity > 0;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Filter className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Faceted Explorer Filters
          </h3>
          <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">
            (Showing <span className="text-cyan-700 dark:text-cyan-400 font-bold">{filteredBgcs.length}</span> of{' '}
            <span className="text-slate-700 dark:text-slate-300 font-bold">{bgcs.length}</span> BGCs)
          </span>
        </div>

        {isFiltered && (
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-400 hover:text-cyan-700 dark:hover:text-cyan-300 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded-md px-1"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Reset Filters</span>
          </button>
        )}
      </div>

      {/* Row 1: Search and Main Selects */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {/* Search */}
        <div className="relative">
          <Search className="w-4 h-4 text-slate-500 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search BGC, gene, product, GCF..."
            aria-label="Search BGC, gene, product, GCF"
            className="w-full pl-9 pr-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 transition-colors shadow-sm"
          />
        </div>

        {/* Scaffold Filter */}
        <div>
          <select
            value={scaffoldFilter}
            onChange={(e) => setScaffoldFilter(e.target.value)}
            aria-label="Filter by genomic scaffold"
            className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer shadow-sm font-medium"
          >
            <option value="All">All Scaffolds ({scaffolds.length})</option>
            {scaffolds.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>

        {/* Biosynthetic Class */}
        <div>
          <select
            value={classFilter}
            onChange={(e) => setClassFilter(e.target.value)}
            aria-label="Filter by biosynthetic class"
            className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer shadow-sm font-medium"
          >
            <option value="All">All Biosynthetic Classes</option>
            {classes.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        {/* FunSuite Consensus Tier */}
        <div>
          <select
            value={tierFilter}
            onChange={(e) => setTierFilter(e.target.value)}
            aria-label="Filter by consensus tier"
            className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer shadow-sm font-medium"
          >
            <option value="All">All Consensus Tiers</option>
            {tierOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Curated-chemistry facets (T606): the curated match label, the database that gave it and the basis of the structure of record */}
      {curatedSelects.length > 0 && (
        <div data-testid="curated-facets" className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {curatedSelects.map((facet) => (
            <div key={facet.id}>
              <select
                value={facet.value}
                onChange={(e) => facet.set(e.target.value)}
                aria-label={facet.label}
                className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer shadow-sm font-medium"
              >
                <option value="All">{facet.all}</option>
                {facet.options.map(([value, words]) => (
                  <option key={value} value={value}>
                    {words}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>
      )}

      {/* Row 2: MIBiG Similarity Slider, only when a BGC carries a hit score (T431) */}
      {hasHitScores ? (
        <div className="flex items-center gap-4 pt-3 border-t border-slate-200 dark:border-slate-800/80 text-xs sm:text-sm">
          {/* Minimum MIBiG hit score slider (FunSuite synteny score, or upstream similarity) */}
          <div className="flex items-center gap-3">
            <span className="text-slate-700 dark:text-slate-300 font-medium">Min MIBiG hit score:</span>
            <input
              type="range"
              min="0"
              max="100"
              step="5"
              value={minSimilarity}
              onChange={(e) => setMinSimilarity(parseInt(e.target.value, 10))}
              aria-label="Minimum MIBiG hit score percentage"
              className="w-32 accent-cyan-700 dark:accent-cyan-500 cursor-pointer"
            />
            <span className="font-mono text-cyan-700 dark:text-cyan-400 font-bold w-12 text-right">
              {minSimilarity}%
            </span>
          </div>
        </div>
      ) : (
        <p data-testid="no-hit-scores" className="pt-3 border-t border-slate-200 dark:border-slate-800/80 text-xs text-slate-700 dark:text-slate-300">
          No MIBiG hit score is recorded for any BGC in this dataset, so there is no score to filter by.
        </p>
      )}
    </div>
  );
};
