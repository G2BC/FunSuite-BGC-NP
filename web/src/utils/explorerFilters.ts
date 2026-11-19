/**
 * The filters of the cluster table, as the address holds them (T799, `docs/redesign/proposal.md` §6.6): `q` (words searched in a cluster's id, class, scaffold, genes, GCF and reference
 * family), `scaffold`, `class`, `tier`, `label`, `source`, `basis` and `route` (a value some cluster records for it) and `score` (the least MIBiG hit score, in percent), and the table's `page`.
 * `BgcDataContext` reads them through `explorerFilters` and writes them through `filterPatch`; this file only decides what an address means for a dataset. Pure, and tested without a browser
 * (`explorerFilters.test.mjs`).
 *
 * An address is typed and shared by hand, so a value the dataset does not have for a facet (a class no cluster of this sample has, a tier word of another run) is NOT a filter: it reads as
 * `All`, the select shows `All`, and no row is hidden by a word the person cannot see or undo. The words of `q` and the number of `score` are free.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { curatedFacetOptions } from './curatedChemistry.ts';
import { tierFacet } from './evidenceTier.ts';
import { matchesRouteFilter, routeFilterId, routeGroups } from './structureRoute.ts';
import type { RouteGroupId } from './structureRoute.ts';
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
  /** The structure route of the cluster (T812): `'All'`, or a value of `routeFacet` (the code of a group of `structureRoute.ts` `routeGroups`, as the `Compounds` view's `route` is). */
  routeFilter: string;
  minSimilarity: number;
}

export const NO_FILTER = 'All';

/** One value of the route list: the group's code (what the address holds), its words and the clusters that have it, whatever the other filters say. */
export interface RouteOption {
  value: string;
  words: string;
  count: number;
}

/** The group of a cluster the Chemical Structure step has no record of (`structureRoute.ts` `routeGroupOf`): an option of the route list only beside a cluster that has one. */
const NO_RECORD_GROUP: RouteGroupId = 'NO_CHEMICAL_STRUCTURE_RECORD';

/**
 * The structure routes some cluster has, each with its words and the number of clusters, in the order of the Chemical Structure page's route strip (the six routes, then what a failed routing, an older
 * report or a cluster with no Chemical Structure record leaves). The tally is `structureRoute.ts` `routeGroups`, the one reader of the route (T231): the words and the counts are the ones the
 * `Compounds` view's list has for its clusters. A route no cluster has is not an option, and a dataset in which no cluster has a Chemical Structure record has none at all (the cluster with no record
 * is an option only where another has one): a facet no cluster records a value for is not drawn, and an address that names it filters nothing (T431).
 */
export function routeFacet(bgcs: readonly Pick<ConsolidatedBGC, 'structure_prediction'>[]): RouteOption[] {
  const options = routeGroups(bgcs)
    .groups.filter((group) => group.count > 0)
    .map((group) => ({ value: group.id, words: group.word, count: group.count }));
  return options.some((option) => option.value !== NO_RECORD_GROUP) ? options : [];
}

/** Does the cluster pass the route filter? `routeFilter` is `NO_FILTER` or a value of `routeFacet`; the cluster is read through the route strip's own predicate. */
export const passesRouteFilter = (bgc: Pick<ConsolidatedBGC, 'structure_prediction'>, routeFilter: string): boolean =>
  routeFilter === NO_FILTER || matchesRouteFilter(bgc, routeFilterId(routeFilter as RouteGroupId));

/** The filters the address `query` holds, for the clusters `bgcs`. */
export function explorerFilters(query: ViewQuery, bgcs: readonly ConsolidatedBGC[]): ExplorerFilters {
  const facet = (name: 'scaffold' | 'class' | 'tier' | 'label' | 'source' | 'basis' | 'route', values: readonly string[]): string => {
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
    routeFilter: facet('route', routeFacet(bgcs).map((option) => option.value)),
    minSimilarity: choiceNumber(query, 'score'),
  };
}

/** The names a change of filter writes: the patch for one filter drops the page, because the rows the page held are not the rows the new filter lists. */
export type FilterName = 'q' | 'scaffold' | 'class' | 'tier' | 'label' | 'source' | 'basis' | 'route' | 'score';

export const filterPatch = (name: FilterName, value: string | number | null): ChoicePatch => ({ [name]: value === NO_FILTER || value === 0 ? null : value, page: null });

/** Every filter and the page removed: `Reset Filters`. */
export const CLEARED_FILTERS: ChoicePatch = { q: null, scaffold: null, class: null, tier: null, label: null, source: null, basis: null, route: null, score: null, page: null };

/** The page of a table of `count` rows of `pageSize` that the address asks for, kept inside the pages there are (a filter that shortens the list leaves no page past the end). */
export function pageShown(requested: number, count: number, pageSize: number): { page: number; totalPages: number } {
  const totalPages = Math.max(1, Math.ceil(count / pageSize));
  return { page: Math.min(Math.max(1, requested), totalPages), totalPages };
}
