/**
 * The address of a BGC's page, and of one of its tabs (T351).
 *
 * The app routes by `location.hash` (no router library). A BGC's page is `#/bgcs/<consolidated id>`; its inspection tabs were
 * local state, so a link could never open the page on a tab. BGC Annotate's step page (`#/bgc-annotate`) opens each cluster on
 * its BGC Annotate tab, so a tab now has an address: the same route with a query part, `#/bgcs/<id>?tab=<tab>`.
 *
 * - `<tab>` is one of `BGC_TAB_IDS`, the ids of the BGC page's tabs, in their order on the page (`VisualizerPage` builds its tabs
 *   in this order, and `bgcRoute.test.mjs` compares the two), or one of `BGC_TAB_ALIASES`, an id of a tab the page no longer has
 *   (T629: `genes`, "Gene & Domain Features", merged into BGC Annotate's tab) that opens the tab its content moved to. A tab that
 *   names no tab of the page is ignored: the page opens on the tab it opens on without one.
 * - The query part is read only when the route ENDS with `?tab=<letters>`: any other route is an id as a whole, exactly as before
 *   (an id that happens to hold a `?` keeps working; only one that ends with a `?tab=<letters>` of its own could be misread).
 * - A tab in the route is where the page OPENS: clicking another tab, or Prev / Next BGC, changes the page's state and not the
 *   address. Prev / Next BGC go to `#/bgcs/<id>` and keep the tab the person is on.
 *
 * Pure: nothing is imported, so `bgcRoute.test.mjs` runs it without a browser.
 */

/**
 * The ids of the BGC page's tabs, in the order the page lists them: the five steps in their order (`consensus` is the BGC Mining tab, its tool
 * consensus), then Starship Machinery (`mobilome`) and the MIBiG & FunBGCs synteny (T629, board decision 73).
 */
export const BGC_TAB_IDS = ['consensus', 'annotate', 'structure', 'classification', 'bioactivity', 'mobilome', 'synteny'] as const;

export type BgcTabId = (typeof BGC_TAB_IDS)[number];

/** The ids of tabs the page no longer has, and the tab each one's address opens: a link made before T629 still lands on the content it named. */
export const BGC_TAB_ALIASES: Readonly<Record<string, BgcTabId>> = { genes: 'annotate' };

/** The start of every BGC page's route. */
export const BGC_ROUTE_PREFIX = '#/bgcs/';

/** Is `value` the id of one of the BGC page's tabs? */
export function isBgcTabId(value: unknown): value is BgcTabId {
  return typeof value === 'string' && (BGC_TAB_IDS as readonly string[]).includes(value);
}

/** The tab an address names: an id of the page, or the tab an old id's content moved to; null for any other word. */
export function tabOfRoute(value: string): BgcTabId | null {
  if (isBgcTabId(value)) return value;
  return Object.prototype.hasOwnProperty.call(BGC_TAB_ALIASES, value) ? BGC_TAB_ALIASES[value] : null;
}

/** The route of a BGC's page, opening on `tab` when one is given: `#/bgcs/<id>` or `#/bgcs/<id>?tab=<tab>`. */
export function bgcRoute(bgcId: string, tab?: BgcTabId): string {
  return tab === undefined ? `${BGC_ROUTE_PREFIX}${bgcId}` : `${BGC_ROUTE_PREFIX}${bgcId}?tab=${tab}`;
}

/** What a BGC page's route names: the cluster, and the tab to open on (null: none named, or one the page does not have). */
export interface BgcRoute {
  bgcId: string;
  tab: BgcTabId | null;
}

/** The cluster and tab `route` names, or null when it is not a BGC page's route (`#/bgcs` and the other pages are not). */
export function parseBgcRoute(route: string): BgcRoute | null {
  if (!route.startsWith(BGC_ROUTE_PREFIX)) return null;
  const rest = route.slice(BGC_ROUTE_PREFIX.length);
  const query = /^(.*)\?tab=([a-z]+)$/.exec(rest);
  if (!query) return { bgcId: rest.trim(), tab: null };
  return { bgcId: query[1].trim(), tab: tabOfRoute(query[2]) };
}

/**
 * The cluster the address makes the selected one (T739), or null when it decides nothing: the route of a BGC page names a cluster of the
 * loaded dataset that is not the selected one. The address decides the selection, not the order of the report: a reload of
 * `#/bgcs/<id>` renders the page before the dataset arrives and the dataset's loader then selects its first cluster, so the page asks
 * this again when the dataset changes. A route that names no cluster (the `#/visualizer` page, an empty id) or one the dataset does not
 * hold decides nothing, and an already selected cluster needs no change.
 */
export function selectionForRoute(routeBgcId: string | null | undefined, clusterIds: readonly string[], selectedId: string | null | undefined): string | null {
  if (!routeBgcId || !clusterIds.includes(routeBgcId)) return null;
  return routeBgcId === selectedId ? null : routeBgcId;
}
