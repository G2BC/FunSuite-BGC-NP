/**
 * The cluster table of a genome, the view `Clusters` (T806, `docs/redesign/proposal.md` §6.3 and §6.5, mock-ups `a3` and `a10`): ONE table in place of the four the app had (the BGC Explorer, the BGC
 * Annotate page, the Chemical Classification page and the Bioactivity & Properties page), with three sets of columns the person chooses with the address's `columns` (`utils/viewRoute.ts`
 * `COLUMN_SETS`: `overview`, `annotation`, `chemistry`). This file decides what the table says about itself and nothing it draws from a record: which set the address names, the page the
 * table shows, the words of its count and of its pager, and the facts its heading carries. The columns of a set are decided where the facts are (`explorerColumns` for the Overview's optional
 * columns, `annotationColumns` below for the Annotation set's, `utils/clusterChemistry.ts` for the Chemistry set's), by one rule: a column no cluster has a value for is not drawn.
 *
 * Pure: types and the readers it joins are imported with their `.ts` names, so `clusterTable.test.mjs` runs it without a browser.
 */
import type { ConsolidatedSampleReport } from '../types/bgc';
import { annotatorNotRun, splitNotRun, type AnnotateStatesView, type AnnotatorListView, type OverviewRow } from './annotationRecord.ts';
import { pageShown } from './explorerFilters.ts';
import { sampleDisplayFields } from './sampleKey.ts';
import { sampleNameOfKey } from './resultsFolders.ts';
import { COLUMN_SETS, choiceOf } from './viewRoute.ts';
import type { ViewQuery } from './viewRoute.ts';

export type ColumnSet = (typeof COLUMN_SETS)[number];

/** The words of the three sets, in the order the switch draws them (the one order of `COLUMN_SETS`). */
export const COLUMN_SET_WORDS: Readonly<Record<ColumnSet, string>> = { overview: 'Overview', annotation: 'Annotation', chemistry: 'Chemistry' };

/** The accessible name of the switch, and the word before it. */
export const COLUMN_SWITCH_LABEL = 'Columns of the cluster table';
export const COLUMN_SWITCH_CAPTION = 'Columns';

/** The set of columns the address names; a word the name does not allow is the default (`overview`), as `choiceOf` reads every name. */
export const columnSetOf = (query: ViewQuery): ColumnSet => choiceOf(query, 'columns') as ColumnSet;

/**
 * The window in which the table's header row sticks below the page's header and the table has no sideways scroll of its own (`index.css` spells the same query for the rules, and a test keeps
 * the two equal): at least 1280 px wide and more than 500 px high, the short-window height being the app's one, the header's. Narrower, the table scrolls sideways in a focusable region.
 */
export const CLUSTERS_TABLE_WIDE_QUERY = '(min-width: 1280px) and (min-height: 501px)';

/** How many clusters one page of the table lists (mock-up `a3`: a genome of 49 clusters is one page, one of 392 is eight). */
export const CLUSTER_PAGE_SIZE = 50;

/** The page of a list of `count` clusters that the address asks for, kept inside the pages there are, with the first and last row it holds (1-based, inclusive; 0 and 0 for an empty list). */
export interface ClusterPage {
  page: number;
  pages: number;
  first: number;
  last: number;
}

export function clusterPage(requested: number, count: number): ClusterPage {
  const { page, totalPages } = pageShown(requested, count, CLUSTER_PAGE_SIZE);
  if (count === 0) return { page, pages: totalPages, first: 0, last: 0 };
  return { page, pages: totalPages, first: (page - 1) * CLUSTER_PAGE_SIZE + 1, last: Math.min(page * CLUSTER_PAGE_SIZE, count) };
}

const clustersWord = (count: number): string => (count === 1 ? 'BGC' : 'BGCs');

/** The count the filter panel says: `Showing 49 of 49 BGCs`. */
export const showingWords = (shown: number, total: number): string => `Showing ${shown} of ${total} ${clustersWord(total)}`;

/** The rows the pager says: `Rows 1 to 50 of 392`. */
export const rowsWords = (page: ClusterPage, count: number): string => `Rows ${page.first} to ${page.last} of ${count}`;

/** The page the pager says: `Page 1 of 8`. */
export const pageWords = (page: ClusterPage): string => `Page ${page.page} of ${page.pages}`;

/** The facts of the heading, as mock-up `a3` draws them: the sample, its organism and strain, how many clusters and on how many scaffolds. */
export interface ClusterTableFacts {
  sample: string;
  organism: string;
  strain: string;
  clusters: string;
  scaffolds: string | null;
}

export function tableFacts(report: Pick<ConsolidatedSampleReport, 'bgcs' | 'sample_id' | 'metadata' | 'organism' | 'species' | 'strain'>, sampleKey: string | null): ClusterTableFacts {
  const bgcs = report.bgcs ?? [];
  const scaffolds = new Set(bgcs.map((bgc) => bgc.scaffold).filter((scaffold) => typeof scaffold === 'string' && scaffold !== ''));
  const { organism, strain } = sampleDisplayFields(report as ConsolidatedSampleReport);
  return {
    sample: typeof sampleKey === 'string' && sampleKey !== '' ? sampleNameOfKey(sampleKey) : (report.sample_id ?? ''),
    organism,
    strain,
    clusters: `${bgcs.length} ${clustersWord(bgcs.length)}`,
    scaffolds: scaffolds.size > 0 ? `${scaffolds.size} ${scaffolds.size === 1 ? 'scaffold' : 'scaffolds'}` : null,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The Annotation set: the columns BGC Annotate's table drew, minus the ones nobody fills
// ---------------------------------------------------------------------------------------------------------------------

/** The optional columns of the Annotation set, decided over the rows the table lists: a column no cluster has a value for is not drawn (T431). */
export interface AnnotationColumns {
  /** Some cluster's summary records a residue check, or the annotator that makes it FAILED (its state word is the cell). */
  integrity: boolean;
  /** Some cluster's summary says how many of its genes have an unknown role. */
  unknown: boolean;
  /** Some cluster's summary names a transcription-factor family (or the annotator that makes the list failed). */
  tfFamilies: boolean;
  /** Some cluster's summary names a TCDB transporter family (or the annotator that makes the list failed). */
  tcFamilies: boolean;
  /** Some cluster has a candidate of the two-allele test AND the release gate is open: the cross-cluster comparison the gate is about (the cell is the candidates' locus tags). */
  resistanceCandidates: boolean;
  /** Some cluster's summary lists an annotator that FAILED: the only annotator the table says (the ones that ran are a method list, not data). */
  failedAnnotators: boolean;
}

/** The locus tags of the resistance candidates of an annotated row, or none. */
export const resistanceCandidatesOf = (row: OverviewRow): string[] =>
  row.state === 'annotated' && row.summary.resistanceBlock.state === 'assessed' ? row.summary.resistanceBlock.candidates.map((candidate) => candidate.locusTag) : [];

/** The annotators that failed for an annotated row, by name. */
export const failedAnnotatorsOf = (row: OverviewRow, states: AnnotateStatesView): string[] =>
  row.state === 'annotated' ? splitNotRun(states, row.summary.annotatorsNotRun).failed : [];

/** Whether the annotator of a list or a share FAILED: the one state the table words in a cell (an annotator that did not run says nothing: T630). */
const annotatorFailed = (states: AnnotateStatesView, annotator: string): boolean => {
  const run = annotatorNotRun(states, annotator);
  return run.state === 'recorded' && run.kind === 'failed';
};

/** A family list has something to draw: names, or the failure of the annotator that makes it. */
const listHasValue = (view: AnnotatorListView, states: AnnotateStatesView): boolean =>
  view.state === 'values' || (view.state === 'not_run' && annotatorFailed(states, view.annotator));

export function annotationColumns(rows: readonly OverviewRow[], states: AnnotateStatesView, resistanceSurfaced: boolean): AnnotationColumns {
  const annotated = rows.flatMap((row) => (row.state === 'annotated' ? [row.summary] : []));
  return {
    integrity: annotated.some((summary) => summary.integrity.state !== 'not_run' || annotatorFailed(states, 'catalytic_integrity')),
    unknown: annotated.some((summary) => summary.unknown !== null),
    tfFamilies: annotated.some((summary) => listHasValue(summary.tfFamilies, states)),
    tcFamilies: annotated.some((summary) => listHasValue(summary.tcFamilies, states)),
    resistanceCandidates: resistanceSurfaced && rows.some((row) => resistanceCandidatesOf(row).length > 0),
    failedAnnotators: rows.some((row) => failedAnnotatorsOf(row, states).length > 0),
  };
}
