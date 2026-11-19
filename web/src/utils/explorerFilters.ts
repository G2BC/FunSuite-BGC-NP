/**
 * The filters of the cluster table, as the address holds them (T799, `docs/redesign/proposal.md` §6.6): `q` (words searched in a cluster's id, class, scaffold, genes, GCF and reference
 * family), `scaffold`, `class`, `tier`, `label`, `source` and `basis` (a value some cluster records for it) and `score` (the least MIBiG hit score, in percent), and the table's `page`.
 * `BgcDataContext` reads them through `explorerFilters` and writes them through `filterPatch`; this file only decides what an address means for a dataset. Pure, and tested without a browser
 * (`explorerFilters.test.mjs`).
 *
 * An address is typed and shared by hand, so a value the dataset does not have for a facet (a class no cluster of this sample has, a tier word of another run) is NOT a filter: it reads as
 * `All`, the select shows `All`, and no row is hidden by a word the person cannot see or undo. The words of `q` and the number of `score` are free.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { curatedFacetOptions } from './curatedChemistry.ts';
import { tierFacet } from './evidenceTier.ts';
import { choiceNumber, choiceOf } from './viewRoute.ts';
import type { ChoicePatch, ViewQuery } from './viewRoute.ts';

/** What the filters are, in the words `BgcDataContext` has always used: `'All'` is no filter. */
export interface ExplorerFilters {
  searchQuery: string;
  scaffoldFilter: string;
  classFilter: string;
  tierFilter: string;
  curatedLabelFilter: string;
  curatedSourceFilter: string;
  structureBasisFilter: string;
  minSimilarity: number;
}

export const NO_FILTER = 'All';

/** The filters the address `query` holds, for the clusters `bgcs`. */
export function explorerFilters(query: ViewQuery, bgcs: readonly ConsolidatedBGC[]): ExplorerFilters {
  const facet = (name: 'scaffold' | 'class' | 'tier' | 'label' | 'source' | 'basis', values: readonly string[]): string => {
    const wanted = choiceOf(query, name);
    return wanted !== '' && values.includes(wanted) ? wanted : NO_FILTER;
  };
  // the lists the selects offer are computed from the same data, so a select never shows a value the filter does not hold
  const curated = curatedFacetOptions([...bgcs]);
  return {
    searchQuery: choiceOf(query, 'q'),
    scaffoldFilter: facet('scaffold', bgcs.map((bgc) => bgc.scaffold)),
    classFilter: facet('class', bgcs.map((bgc) => bgc.consensus_class)),
    tierFilter: facet('tier', tierFacet(bgcs).map((option) => option.value)),
    curatedLabelFilter: facet('label', curated.labels),
    curatedSourceFilter: facet('source', curated.sources),
    structureBasisFilter: facet('basis', curated.bases),
    minSimilarity: choiceNumber(query, 'score'),
  };
}

/** The names a change of filter writes: the patch for one filter drops the page, because the rows the page held are not the rows the new filter lists. */
export type FilterName = 'q' | 'scaffold' | 'class' | 'tier' | 'label' | 'source' | 'basis' | 'score';

export const filterPatch = (name: FilterName, value: string | number | null): ChoicePatch => ({ [name]: value === NO_FILTER || value === 0 ? null : value, page: null });

/** Every filter and the page removed: `Reset Filters`. */
export const CLEARED_FILTERS: ChoicePatch = { q: null, scaffold: null, class: null, tier: null, label: null, source: null, basis: null, score: null, page: null };

/** The page of a table of `count` rows of `pageSize` that the address asks for, kept inside the pages there are (a filter that shortens the list leaves no page past the end). */
export function pageShown(requested: number, count: number, pageSize: number): { page: number; totalPages: number } {
  const totalPages = Math.max(1, Math.ceil(count / pageSize));
  return { page: Math.min(Math.max(1, requested), totalPages), totalPages };
}
