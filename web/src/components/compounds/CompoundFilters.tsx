import React from 'react';
import { RotateCcw } from 'lucide-react';
import { CLEARED_COMPOUND_FILTERS } from '../../utils/compoundsView';
import type { CompoundsView } from '../../utils/compoundsView';
import { NO_FILTER } from '../../utils/explorerFilters';
import { useViewChoices } from '../../utils/useViewChoices';

/** The look of a select of the cluster table's filters (`components/explorer/FacetedFilters.tsx`): the same control in the same words. */
const FIELD =
  'min-h-8 px-2 py-1 bg-white dark:bg-dark-950 border border-slate-500 dark:border-slate-500 rounded-lg text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 cursor-pointer min-w-0 max-w-full';

/**
 * The filters of the `Compounds` view, in one panel above it (T807): a list for each facet of the compounds that has two values or more (the cluster's biosynthetic class, the basis of its structure of
 * record, its structure route, and the curated match's label and source), how many compounds they leave, and `Reset Filters` while one is on. Every value is the address's (`utils/viewRoute.ts`): choosing in a
 * list REPLACES the entry (Back leaves the page and does not step through each choice), and a value the dataset does not have reads as `All` (`utils/compoundsView.ts`). A facet that cannot change the list
 * is not drawn, and with none the panel is not drawn at all: the heading already says how many compounds there are.
 */
export const CompoundFilters: React.FC<{ view: Pick<CompoundsView, 'facets' | 'filtered' | 'showing'> }> = ({ view }) => {
  const { replace } = useViewChoices();
  if (view.facets.length === 0) return null;
  return (
    <section aria-label="Filters of the compounds" data-testid="compound-filters" className="rounded-2xl border border-slate-200 bg-white/95 px-3 py-2 shadow-sm dark:border-slate-800 dark:bg-dark-900/90">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {view.facets.map((facet) => (
          <select
            key={facet.name}
            data-testid="compound-facet"
            data-facet={facet.name}
            value={facet.value}
            onChange={(event) => replace({ [facet.name]: event.target.value === NO_FILTER ? null : event.target.value })}
            aria-label={facet.ariaLabel}
            className={`${FIELD} sm:max-w-[16rem]`}
          >
            <option value={NO_FILTER}>{facet.allWords}</option>
            {facet.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.words} ({option.count})
              </option>
            ))}
          </select>
        ))}

        <span role="status" data-testid="compound-count" className="ml-auto text-xs text-slate-700 dark:text-slate-300">
          {view.showing}
        </span>

        {view.filtered && (
          <button
            type="button"
            onClick={() => replace(CLEARED_COMPOUND_FILTERS)}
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
