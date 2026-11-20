import React from 'react';
import { Search, RotateCcw } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { mibigHitScore } from '../../utils/mibigScore';
import { knownClusterHit } from '../../utils/knownCluster';
import { tierFacet } from '../../utils/evidenceTier';
import { BASIS_FACET_WORDS, LABEL_FACET_WORDS, SOURCE_FACET_WORDS, curatedFacetOptions } from '../../utils/curatedChemistry';
import { COLUMN_SETS } from '../../utils/viewRoute';
import { routeFacet } from '../../utils/explorerFilters';
import { COLUMN_SET_WORDS, COLUMN_SWITCH_CAPTION, COLUMN_SWITCH_LABEL, columnSetOf, showingWords } from '../../utils/clusterTable';
import { useViewChoices } from '../../utils/useViewChoices';
import { SegmentedControl } from '../common/SegmentedControl';

/**
 * The filters of the cluster table, in one panel above it (T806, mock-up `a3`): the switch between the three sets of columns first (a group of links: the choice is the address's `columns`,
 * and the filters stay when the set changes), then the words searched, the facets (scaffold, class, evidence tier and, where some cluster records a value, the curated match's label and source and
 * the basis of the structure of record), the structure route of the cluster (T812: a list in every set of columns, each route with its number of clusters, as the `Compounds` view's list has it),
 * the least MIBiG hit score, and how many clusters the filters leave. Every value is the address's (T799, `utils/explorerFilters.ts`): typing and
 * choosing in a list REPLACE the entry, and a value the dataset does not have for a facet reads as `All`. A facet no cluster records a value for is not drawn (T431), and the slider needs a hit score.
 */
const FIELD =
  'min-h-8 px-2 py-1 bg-white dark:bg-dark-950 border border-slate-500 dark:border-slate-500 rounded-lg text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer min-w-0 max-w-full';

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
    routeFilter,
    setRouteFilter,
    minSimilarity,
    setMinSimilarity,
    resetFilters,
    filteredBgcs,
  } = useBgcData();
  const { query, hrefWith } = useViewChoices();
  const set = columnSetOf(query);

  const bgcs = report.bgcs || [];

  // The score slider filters on a MIBiG hit score; with none recorded for any BGC it has nothing to filter and is not drawn (T431).
  const hasHitScores = bgcs.some((b) => mibigHitScore(knownClusterHit(b)) !== null);

  const scaffolds = Array.from(new Set(bgcs.map((b) => b.scaffold))).sort();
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

  // The structure routes some cluster has, each with its clusters (T812): the words and the counts the `Compounds` view's list has; with no route recorded the list is not drawn (T431)
  const routeOptions = routeFacet(bgcs);

  const isFiltered =
    searchQuery !== '' ||
    scaffoldFilter !== 'All' ||
    classFilter !== 'All' ||
    tierFilter !== 'All' ||
    curatedLabelFilter !== 'All' ||
    curatedSourceFilter !== 'All' ||
    structureBasisFilter !== 'All' ||
    routeFilter !== 'All' ||
    minSimilarity > 0;

  return (
    <section aria-label="Filters of the cluster table" className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm px-3 py-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {/* the three sets of columns: links to the address with the set chosen; a change of set keeps every filter and starts at the first page */}
        <SegmentedControl
          label={COLUMN_SWITCH_LABEL}
          caption={COLUMN_SWITCH_CAPTION}
          testId="cluster-columns-switch"
          value={set}
          options={COLUMN_SETS.map((id) => ({ id, label: COLUMN_SET_WORDS[id], href: hrefWith({ columns: id, page: null }) }))}
        />

        <div className="relative w-full sm:w-72 sm:shrink-0">
          <Search className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search BGC, gene, product, GCF..."
            aria-label="Search BGC, gene, product, GCF"
            className={`${FIELD} w-full pl-9 cursor-text placeholder-slate-600 dark:placeholder-slate-400`}
          />
        </div>

        <select value={scaffoldFilter} onChange={(e) => setScaffoldFilter(e.target.value)} aria-label="Filter by genomic scaffold" className={`${FIELD} sm:max-w-[13.5rem]`}>
          <option value="All">All Scaffolds ({scaffolds.length})</option>
          {scaffolds.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        <select value={classFilter} onChange={(e) => setClassFilter(e.target.value)} aria-label="Filter by biosynthetic class" className={`${FIELD} sm:max-w-[13.5rem]`}>
          <option value="All">All Biosynthetic Classes</option>
          {classes.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        <select value={tierFilter} onChange={(e) => setTierFilter(e.target.value)} aria-label="Filter by consensus tier" className={`${FIELD} sm:max-w-[13.5rem]`}>
          <option value="All">All Consensus Tiers</option>
          {tierOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        {/* Curated-chemistry facets (T606): the curated match label, the database that gave it and the basis of the structure of record */}
        {curatedSelects.map((facet) => (
          <select key={facet.id} data-testid="curated-facet" value={facet.value} onChange={(e) => facet.set(e.target.value)} aria-label={facet.label} className={`${FIELD} sm:max-w-[13.5rem]`}>
            <option value="All">{facet.all}</option>
            {facet.options.map(([value, words]) => (
              <option key={value} value={value}>
                {words}
              </option>
            ))}
          </select>
        ))}

        {/* The structure route of the cluster (T812): every set has it, the choice is the table's and not the Chemistry columns' */}
        {routeOptions.length > 0 && (
          <select value={routeFilter} onChange={(e) => setRouteFilter(e.target.value)} data-testid="route-facet" aria-label="Filter by structure route" className={`${FIELD} sm:max-w-[13.5rem]`}>
            <option value="All">All structure routes</option>
            {routeOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.words} ({option.count})
              </option>
            ))}
          </select>
        )}

        {/* The least MIBiG hit score (FunSuite's synteny score, or upstream's similarity), only when a BGC carries one (T431) */}
        {hasHitScores && (
          <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 whitespace-nowrap">
            <span>Min MIBiG hit score:</span>
            <input
              type="range"
              min="0"
              max="100"
              step="5"
              value={minSimilarity}
              onChange={(e) => setMinSimilarity(parseInt(e.target.value, 10))}
              aria-label="Minimum MIBiG hit score percentage"
              className="w-16 min-w-0 sm:w-28 accent-cyan-700 dark:accent-cyan-500 cursor-pointer"
            />
            <span className="font-mono font-bold text-cyan-700 dark:text-cyan-400 w-10 text-right">{minSimilarity}%</span>
          </label>
        )}

        <span role="status" data-testid="cluster-count" className="ml-auto text-xs text-slate-700 dark:text-slate-300">
          {showingWords(filteredBgcs.length, bgcs.length)}
        </span>

        {isFiltered && (
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex min-h-6 items-center gap-1.5 rounded-md px-1.5 text-xs text-slate-700 dark:text-slate-300 hover:text-cyan-700 dark:hover:text-cyan-300 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
          >
            <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Reset Filters</span>
          </button>
        )}
      </div>
    </section>
  );
};
