import React from 'react';
import { Search } from 'lucide-react';
import { pageLinkProps } from '../../utils/openBgc';
import { showingWords, type GenesTable, type ShownGenes } from '../../utils/starshipGenes';
import { SegmentedControl } from '../common/SegmentedControl';

/**
 * The filter of the Starship's gene table (T803, mock-up `a7`): one search box (the address's `q`: a locus tag, a gene name, a product, a cluster or a Starship mark), the switch between every gene and
 * the genes no cluster lists when there are genes of both kinds (the address's `genes`), how many genes the table shows, and the pager when the table has more than one page (the address's
 * `page`). Each choice is the address's: typing and the search box REPLACE the address (a history entry for every letter would make Back type backwards), and the switch and the pager are
 * links, which add the entry and open in another tab.
 */

const PAGER_CLASS =
  'inline-flex min-h-6 items-center px-2.5 py-1 rounded-lg border text-xs text-slate-700 dark:text-slate-200 no-underline focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/**
 * Previous or Next: a real link to the address of the other page, or, at the end of the list, the same word dashed and `aria-disabled` (no link to follow, no wrap-around). A plain click lands the
 * window at the top (`pageLinkProps`): the pager below a hundred rows is at the bottom of the page, and the next page is read from its first row. The switch keeps where the page was.
 */
const PagerLink: React.FC<{ name: string; label: string; href: string | null }> = ({ name, label, href }) =>
  href !== null ? (
    <a {...pageLinkProps(href)} aria-label={name} className={`${PAGER_CLASS} border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 cursor-pointer`}>
      {label}
    </a>
  ) : (
    <span role="link" aria-disabled="true" aria-label={name} className={`${PAGER_CLASS} border-dashed border-slate-500 dark:border-slate-400 text-slate-600 dark:text-slate-400 cursor-not-allowed`}>
      {label}
    </span>
  );

/** The pager of the table: nothing for one page; otherwise the page shown, of how many, and the two links. */
export const GenesPager: React.FC<{ shown: ShownGenes; hrefOfPage: (page: number) => string; label: string }> = ({ shown, hrefOfPage, label }) => {
  if (shown.pages <= 1) return null;
  return (
    <nav aria-label={label} data-testid="starship-genes-pager" className="flex flex-wrap items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
      <span>
        Page <span className="font-bold text-slate-900 dark:text-slate-100">{shown.page}</span> of <span className="font-bold text-slate-900 dark:text-slate-100">{shown.pages}</span>
      </span>
      <PagerLink name="Previous page of genes" label="Previous" href={shown.page > 1 ? hrefOfPage(shown.page - 1) : null} />
      <PagerLink name="Next page of genes" label="Next" href={shown.page < shown.pages ? hrefOfPage(shown.page + 1) : null} />
    </nav>
  );
};

export const StarshipGenesFilters: React.FC<{
  q: string;
  onQuery: (q: string) => void;
  table: GenesTable;
  /** The genes of the sequence, and the ones no cluster lists: the switch is drawn when both kinds exist. */
  allCount: number;
  outsideCount: number;
  shown: ShownGenes;
  /** The address with the table chosen (dropping the open gene and the page, which belong to the table they were chosen in). */
  hrefOfTable: (table: GenesTable) => string;
  hrefOfPage: (page: number) => string;
}> = ({ q, onQuery, table, allCount, outsideCount, shown, hrefOfTable, hrefOfPage }) => {
  const both = outsideCount > 0 && outsideCount < allCount;
  return (
    <section aria-label="Filters of the gene table" className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm px-3 py-2">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="relative w-full sm:w-72 sm:shrink-0">
          <Search className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input
            type="search"
            placeholder="Search locus tag, gene name, product"
            aria-label="Search locus tag, gene name, product, cluster or Starship mark"
            value={q}
            onChange={(event) => onQuery(event.target.value)}
            className="w-full min-h-8 pl-9 pr-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-600 text-xs text-slate-900 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 placeholder-slate-600 dark:placeholder-slate-400"
          />
        </div>
        {both && (
          <SegmentedControl
            label="Genes shown"
            testId="starship-genes-switch"
            value={table}
            options={[
              { id: 'all', label: `All genes (${allCount})`, href: hrefOfTable('all') },
              { id: 'outside', label: `Outside every cluster (${outsideCount})`, href: hrefOfTable('outside') },
            ]}
          />
        )}
        <span role="status" data-testid="starship-genes-showing" className="ml-auto text-xs text-slate-700 dark:text-slate-300">
          {showingWords(shown)}
        </span>
        <GenesPager shown={shown} hrefOfPage={hrefOfPage} label="Pages of genes, above the table" />
      </div>
    </section>
  );
};
