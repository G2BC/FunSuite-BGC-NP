import React from 'react';
import { ChevronLeft, ChevronRight, FileJson } from 'lucide-react';
import type { ConsolidatedBGC } from '../../types/bgc';
import { Breakable } from '../common/Breakable';
import { SplitFromTag } from '../common/SplitFromNote';
import { splitLabel } from '../../utils/bgcSplit';
import { wholeSequenceLabel } from '../../utils/wholeSequence';
import { classSwatchColour } from '../../utils/colorScales';
import { bgcLinkProps, pageLinkProps } from '../../utils/openBgc';
import { pageWords, rowsWords, type ClusterPage } from '../../utils/clusterTable';

/**
 * The parts the three sets of columns of the cluster table share (T806, mock-up `a3`): the cell classes, the cluster's id (the row's link) and class, the export button and the pager. A
 * set draws its own head and cells (`BgcDataGrid.tsx`, `ClusterAnnotationTable.tsx`, `ClusterChemistryTable.tsx`); what stays the same when the person changes the set is the first two columns, so the
 * clusters stay where they were.
 */

/** What each set of columns hands the table: the clusters of the page and every cluster the table lists (a column is decided over all of them, so it does not come and go with the page). */
export interface ColumnSetProps {
  /** The clusters of the page shown. */
  page: ConsolidatedBGC[];
  /** Every cluster the filters leave, on every page. */
  all: ConsolidatedBGC[];
  onInspectBgc: (bgcId: string) => void;
  headRef: React.RefObject<HTMLTableSectionElement>;
}

/** A column heading: caption size, not upper-case (the words of the mock-up). */
export const HEAD_CELL = 'border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 py-2 pr-3 text-left align-bottom text-caption font-semibold text-slate-600 dark:text-slate-400';
export const CELL_BASE = 'border-b border-slate-100 dark:border-slate-800/60 py-2 pr-3 align-top text-slate-800 dark:text-slate-200';
export const CELL = `${CELL_BASE} [overflow-wrap:anywhere]`;
/** A value in the mono face, kept on one line (a length, a number). */
export const NUMBER_CELL = `${CELL_BASE} text-right font-mono whitespace-nowrap`;

/** The class as a swatch and its word: the word is the class, the swatch a second cue (never colour alone). The cluster page's heading draws it the same way. */
export const ClassSwatch: React.FC<{ word: string }> = ({ word }) => (
  <span className="inline-flex items-start gap-1.5 text-xs font-semibold text-slate-900 dark:text-slate-100" data-testid="cluster-class">
    <span aria-hidden="true" className="mt-[3px] inline-block h-2.5 w-2.5 shrink-0 rounded-sm border-[1.5px] border-slate-700 dark:border-slate-300" style={{ backgroundColor: classSwatchColour(word) }} />
    {word}
  </span>
);

/** The first cell of a row: the cluster's id, which is the link to its page (named as the row was: the class and the split are part of the name), and the split tag under it. */
export const ClusterIdCell: React.FC<{ bgc: ConsolidatedBGC; rowSpan?: number }> = ({ bgc, rowSpan }) => (
  <th scope="row" rowSpan={rowSpan} className={`${CELL_BASE} pl-2 text-left font-normal`}>
    <a
      {...bgcLinkProps(bgc.consolidated_id)}
      aria-label={`Inspect BGC ${bgc.consolidated_id}, ${bgc.consensus_class}${wholeSequenceLabel(bgc)}${splitLabel(bgc)}`}
      className="inline-flex min-h-6 items-center rounded-sm font-mono text-xs font-semibold text-cyan-700 dark:text-cyan-300 underline-offset-2 hover:underline break-words focus-visible:-outline-offset-2"
    >
      <span>
        <Breakable text={bgc.consolidated_id} />
      </span>
    </a>
    <SplitFromTag bgc={bgc} />
  </th>
);

/** The second cell: the class. */
export const ClusterClassCell: React.FC<{ bgc: ConsolidatedBGC; rowSpan?: number }> = ({ bgc, rowSpan }) => (
  <td rowSpan={rowSpan} className={CELL_BASE}>
    <ClassSwatch word={bgc.consensus_class} />
  </td>
);

/** The cluster's record as a JSON file: the one control of a row that is not a link (it saves a file, it goes nowhere). */
export const ExportCluster: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const exportJson = (event: React.MouseEvent) => {
    event.stopPropagation();
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(bgc, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute('download', `${bgc.consolidated_id}.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };
  return (
    <button
      type="button"
      onClick={exportJson}
      className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-500 dark:border-slate-400 text-slate-700 dark:text-slate-300 hover:text-cyan-700 dark:hover:text-cyan-300 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
      title={`Export ${bgc.consolidated_id} JSON`}
      aria-label={`Export ${bgc.consolidated_id} JSON`}
    >
      <FileJson className="w-3.5 h-3.5" aria-hidden="true" />
    </button>
  );
};

const PAGER_STEP =
  'inline-flex h-6 w-6 items-center justify-center rounded-lg border text-slate-700 dark:text-slate-200 no-underline focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/**
 * Previous or Next: a real link to the address of the other page, or, at the end of the list, the same control dashed and `aria-disabled` (no link to follow, no wrap-around). A plain click
 * lands the window at the top (`pageLinkProps`): fifty rows are a tall page, and the next one is read from its first row.
 */
const PagerStep: React.FC<{ name: string; direction: 'previous' | 'next'; href: string | null }> = ({ name, direction, href }) => {
  const Icon = direction === 'previous' ? ChevronLeft : ChevronRight;
  return href !== null ? (
    <a {...pageLinkProps(href)} aria-label={name} className={`${PAGER_STEP} border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 cursor-pointer`}>
      <Icon className="w-3.5 h-3.5" aria-hidden="true" />
    </a>
  ) : (
    <span role="link" aria-disabled="true" aria-label={name} className={`${PAGER_STEP} border-dashed border-slate-500 dark:border-slate-400 text-slate-600 dark:text-slate-400 cursor-not-allowed`}>
      <Icon className="w-3.5 h-3.5" aria-hidden="true" />
    </span>
  );
};

/** The pager under the table (mock-up `a10`): the rows shown, how many a page, and the page with its two steps. Nothing for one page. */
export const ClusterPager: React.FC<{ page: ClusterPage; count: number; pageSize: number; hrefOfPage: (page: number) => string }> = ({ page, count, pageSize, hrefOfPage }) => {
  if (page.pages <= 1) return null;
  return (
    <nav aria-label="Pages of clusters" data-testid="cluster-pager" className="flex flex-wrap items-center justify-end gap-x-4 gap-y-2 px-3 py-2 text-xs text-slate-700 dark:text-slate-300">
      <span>{rowsWords(page, count)}</span>
      <span className="text-slate-600 dark:text-slate-400">{pageSize} rows a page</span>
      <span className="inline-flex items-center gap-2">
        <PagerStep name={page.page > 1 ? 'Previous page' : 'No previous page'} direction="previous" href={page.page > 1 ? hrefOfPage(page.page - 1) : null} />
        <span>{pageWords(page)}</span>
        <PagerStep name={page.page < page.pages ? 'Next page' : 'No next page'} direction="next" href={page.page < page.pages ? hrefOfPage(page.page + 1) : null} />
      </span>
    </nav>
  );
};
