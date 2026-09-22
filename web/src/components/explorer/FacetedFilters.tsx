import React from 'react';
import { Search, Filter, RotateCcw } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';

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
    starshipFilter,
    setStarshipFilter,
    minSimilarity,
    setMinSimilarity,
    resetFilters,
    filteredBgcs,
  } = useBgcData();

  const bgcs = report.bgcs || [];

  // Scaffolds list
  const scaffolds = Array.from(new Set(bgcs.map((b) => b.scaffold))).sort();

  // Classes list
  const classes = Array.from(new Set(bgcs.map((b) => b.consensus_class))).sort();

  const isFiltered =
    searchQuery !== '' ||
    scaffoldFilter !== 'All' ||
    classFilter !== 'All' ||
    tierFilter !== 'All' ||
    starshipFilter !== 'All' ||
    minSimilarity > 0;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-xs space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Filter className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Faceted Explorer Filters
          </h3>
          <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">
            (Showing <span className="text-cyan-600 dark:text-cyan-400 font-bold">{filteredBgcs.length}</span> of{' '}
            <span className="text-slate-700 dark:text-slate-300 font-bold">{bgcs.length}</span> BGCs)
          </span>
        </div>

        {isFiltered && (
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-400 hover:text-cyan-600 dark:hover:text-cyan-300 transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500 rounded-md px-1"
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
            placeholder="Search BGC, gene, Pfam, CAZyme..."
            aria-label="Search BGC, gene, Pfam, CAZyme"
            className="w-full pl-9 pr-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-900 dark:text-slate-100 placeholder-slate-400 dark:placeholder-slate-500 focus:outline-hidden focus:border-cyan-500 transition-colors shadow-xs"
          />
        </div>

        {/* Scaffold Filter */}
        <div>
          <select
            value={scaffoldFilter}
            onChange={(e) => setScaffoldFilter(e.target.value)}
            aria-label="Filter by genomic scaffold"
            className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-hidden focus:border-cyan-500 cursor-pointer shadow-xs font-medium"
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
            className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-hidden focus:border-cyan-500 cursor-pointer shadow-xs font-medium"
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
            className="w-full px-3 py-2 bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-700/80 rounded-xl text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-hidden focus:border-cyan-500 cursor-pointer shadow-xs font-medium"
          >
            <option value="All">All Consensus Tiers</option>
            <option value="High">High Tier (≥4 tools)</option>
            <option value="Medium">Medium Tier (2-3 tools)</option>
            <option value="Low">Low Tier (1 tool)</option>
          </select>
        </div>
      </div>

      {/* Row 2: Starship Filter & MIBiG Similarity Slider */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-3 border-t border-slate-200 dark:border-slate-800/80 text-xs sm:text-sm">
        {/* Starship Pills */}
        <div className="flex items-center gap-2.5 w-full sm:w-auto">
          <span className="text-slate-700 dark:text-slate-300 font-medium">Starship Mobilome:</span>
          <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-800 bg-slate-100 dark:bg-dark-950 p-0.5 shadow-xs">
            {(['All', 'Linked', 'NotLinked'] as const).map((mode) => {
              const active = starshipFilter === mode;
              const label =
                mode === 'All'
                  ? 'All'
                  : mode === 'Linked'
                  ? '🌟 Linked Only'
                  : 'Non-Starship';
              return (
                <button
                  type="button"
                  key={mode}
                  aria-pressed={active}
                  onClick={() => setStarshipFilter(mode)}
                  className={`px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-amber-500 ${
                    active
                      ? 'bg-white dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 border border-slate-200 dark:border-amber-500/30 shadow-xs font-bold'
                      : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Minimum MIBiG hit score slider (FunSuite synteny score, or upstream similarity) */}
        <div className="flex items-center gap-3 w-full sm:w-auto justify-end">
          <span className="text-slate-700 dark:text-slate-300 font-medium">Min MIBiG hit score:</span>
          <input
            type="range"
            min="0"
            max="100"
            step="5"
            value={minSimilarity}
            onChange={(e) => setMinSimilarity(parseInt(e.target.value, 10))}
            aria-label="Minimum MIBiG hit score percentage"
            className="w-32 accent-cyan-500 cursor-pointer"
          />
          <span className="font-mono text-cyan-600 dark:text-cyan-400 font-bold w-12 text-right">
            {minSimilarity}%
          </span>
        </div>
      </div>
    </div>
  );
};
