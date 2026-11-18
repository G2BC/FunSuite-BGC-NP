/**
 * The address of a place in the results, and the ONE module that spells it (T795, `docs/redesign/proposal.md` §6.2 and §6.6).
 *
 * The app routes by `location.hash` (no router library). A place in the results of a sample is
 *
 *     #/s/<sample>/<cluster or all>/<view>?<query>
 *
 * - `<sample>` is the key of the sample (`utils/sampleKey.ts`: the name of its results directory; the key of a sample of an opened results folder holds a slash).
 * - `<cluster or all>` is the id of one cluster, or the reserved word `all` for the whole sample. The pipeline names clusters `BGC_...`, so no cluster is called `all`.
 * - `<view>` is a page of the whole sample (`WHOLE_SAMPLE_VIEWS`) or of one cluster (`CLUSTER_VIEWS`).
 * - `<query>` is the sub-view, a filter or the gene shown (`?columns=annotation`): `key=value` pairs, in the order written.
 *
 * THE ENCODING RULE. Every segment, and every key and value of the query, is percent-encoded on its own when written (`encodeURIComponent`: a space, `?`, `#`, `%`,
 * `&` and `/` in a name are encoded, so the key `<folder id>/<name>` of an opened folder's sample is ONE segment). When read, the route is split at the first `?` and at
 * every `/` of its path FIRST, and each part is decoded once. What this module writes is what the browser returns from `location.hash` (it encodes nothing else in a
 * fragment), so a route read back from the browser is the one written. A part that is not a valid percent-encoding is kept as it is, never an error.
 *
 * This is the only file that writes or reads that shape (`frontendGuidelines.test.mjs` fails a string that begins `#/s/` anywhere else). The old addresses of the
 * app (`#/bgcs/<id>?tab=<tab>`, the step pages) are read by `utils/bgcRoute.ts` and `utils/steps.ts` and redirected by `utils/sampleViews.ts`.
 *
 * Pure: nothing is imported but types and the step catalogue, so `viewRoute.test.mjs` runs it without a browser.
 */
import type { BgcTabId } from './bgcRoute.ts';
import { BGC_ANNOTATE, BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, GENE_PREDICTION } from './steps.ts';
import type { StepId } from './steps.ts';

/** The start of every address of a place in the results. */
export const SAMPLE_ROUTE_PREFIX = '#/s/';

/** The reserved word of the cluster segment: the whole sample. */
export const ALL_CLUSTERS = 'all';

/**
 * The views of the whole sample that the design names (`proposal.md` §6.1): the dashboard (BGC Mining's page until the two dashboards exist), the list of clusters, a
 * Starship's list of genes, a genome's compounds, the GCF network and Gene Prediction's page.
 */
export const WHOLE_SAMPLE_VIEWS = ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction'] as const;

/**
 * TEMPORARY: the whole-sample step pages of today's app, named by their step id. They are views of the whole sample until their content moves into the dashboards and
 * the lists (T801 to T807) and T808 retires them; until then the navigation strip writes them, so every page of the app has an address of its own.
 */
export const STEP_PAGE_VIEWS = ['bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'] as const;

export type WholeSampleView = (typeof WHOLE_SAMPLE_VIEWS)[number] | (typeof STEP_PAGE_VIEWS)[number];

/** The views of one cluster, in the order of the BGC page's tabs (`utils/bgcRoute.ts` `BGC_TAB_IDS` lists the same views by their old tab ids). */
export const CLUSTER_VIEWS = [
  'bgc-mining',
  'bgc-annotate',
  'chemical-structure',
  'chemical-classification',
  'bioactivity-properties',
  'starship-machinery',
  'synteny',
] as const;

export type ClusterView = (typeof CLUSTER_VIEWS)[number];

/** The view of a cluster each old tab id names, and the other way round (`BGC_TAB_IDS` and `CLUSTER_VIEWS` are in the same order). */
export const CLUSTER_VIEW_OF_TAB: Readonly<Record<BgcTabId, ClusterView>> = {
  consensus: 'bgc-mining',
  annotate: 'bgc-annotate',
  structure: 'chemical-structure',
  classification: 'chemical-classification',
  bioactivity: 'bioactivity-properties',
  mobilome: 'starship-machinery',
  synteny: 'synteny',
};

export const TAB_OF_CLUSTER_VIEW: Readonly<Record<ClusterView, BgcTabId>> = {
  'bgc-mining': 'consensus',
  'bgc-annotate': 'annotate',
  'chemical-structure': 'structure',
  'chemical-classification': 'classification',
  'bioactivity-properties': 'bioactivity',
  'starship-machinery': 'mobilome',
  synteny: 'synteny',
};

/** The view a cluster opens on when the address names none, and the view of the whole sample: from a cluster, `Whole sample` is the dashboard. */
export const DEFAULT_CLUSTER_VIEW: ClusterView = 'bgc-mining';
export const DEFAULT_WHOLE_SAMPLE_VIEW: WholeSampleView = 'dashboard';

export const isWholeSampleView = (value: unknown): value is WholeSampleView =>
  typeof value === 'string' && ((WHOLE_SAMPLE_VIEWS as readonly string[]).includes(value) || (STEP_PAGE_VIEWS as readonly string[]).includes(value));

export const isClusterView = (value: unknown): value is ClusterView => typeof value === 'string' && (CLUSTER_VIEWS as readonly string[]).includes(value);

/** The whole-sample view of a step's page: BGC Mining's is the dashboard, every other step's is named by its id. */
export function wholeSampleViewOfStep(step: StepId): WholeSampleView {
  if (step === BGC_MINING) return 'dashboard';
  if (step === GENE_PREDICTION) return 'gene-prediction';
  if (step === BGC_ANNOTATE || step === CHEMICAL_STRUCTURE || step === CHEMICAL_CLASSIFICATION || step === BIOACTIVITY_PROPERTIES) return step;
  return DEFAULT_WHOLE_SAMPLE_VIEW;
}

/** The query of an address: the pairs in the order they were written, a key once (the last value wins). */
export type ViewQuery = Readonly<Record<string, string>>;

/** What an address names, as read. `cluster` is `null` for the whole sample (`all`, or no segment); `view` is `null` when the address names none. */
export interface ViewRoute {
  /** The key of the sample; `''` when the address names none (`#/s/`). */
  sample: string;
  /** The id of the cluster, or `null` for the whole sample. */
  cluster: string | null;
  /** The view's name as written (it may be one the app does not have), or `null` when the address names none. */
  view: string | null;
  query: ViewQuery;
  /** The segments after the view, which no address has: a route with any is not one this module wrote. */
  extra: string[];
}

/** Decodes one part of an address once; a part that is not a valid percent-encoding is returned as it is. */
export function decodeRoutePart(part: string): string {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

/** What `buildViewRoute` takes: the cluster is `null` or absent for the whole sample, and a query value that is `undefined` or `null` is left out. */
export interface ViewRouteParts {
  sample: string;
  cluster?: string | null;
  view: string;
  query?: Readonly<Record<string, string | null | undefined>>;
}

/** The address of a place: `#/s/<sample>/<cluster or all>/<view>?<query>`, every part encoded on its own. */
export function buildViewRoute(parts: ViewRouteParts): string {
  const path = [parts.sample, parts.cluster ?? ALL_CLUSTERS, parts.view].map(encodeURIComponent).join('/');
  const pairs = Object.entries(parts.query ?? {})
    .filter((entry): entry is [string, string] => entry[1] !== undefined && entry[1] !== null)
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`);
  return `${SAMPLE_ROUTE_PREFIX}${path}${pairs.length > 0 ? `?${pairs.join('&')}` : ''}`;
}

/** The address of a place of the whole sample. */
export const wholeSampleRoute = (sample: string, view: WholeSampleView, query?: ViewRouteParts['query']): string =>
  buildViewRoute({ sample, cluster: null, view, query });

/** The address of a view of one cluster. */
export const clusterRoute = (sample: string, cluster: string, view: ClusterView = DEFAULT_CLUSTER_VIEW, query?: ViewRouteParts['query']): string =>
  buildViewRoute({ sample, cluster, view, query });

/**
 * What `route` names, or `null` when it is not the address of a place in the results (it does not begin `#/s/`). A route with fewer than three segments is read as
 * far as it goes (`#/s/<sample>` names a sample only; `#/s/<sample>/<cluster>` names no view) and one with more has them in `extra`: the caller decides what that means.
 */
export function parseViewRoute(route: string): ViewRoute | null {
  if (!route.startsWith(SAMPLE_ROUTE_PREFIX)) return null;
  const rest = route.slice(SAMPLE_ROUTE_PREFIX.length);
  const queryAt = rest.indexOf('?');
  const path = queryAt < 0 ? rest : rest.slice(0, queryAt);
  const queryText = queryAt < 0 ? '' : rest.slice(queryAt + 1);
  const segments = path.split('/');
  // one closing slash is no segment (`#/s/<sample>/all/dashboard/`)
  if (segments.length > 1 && segments[segments.length - 1] === '') segments.pop();
  const decoded = segments.map(decodeRoutePart);
  const query: Record<string, string> = {};
  if (queryText !== '') {
    for (const pair of queryText.split('&')) {
      if (pair === '') continue;
      const equals = pair.indexOf('=');
      const key = decodeRoutePart(equals < 0 ? pair : pair.slice(0, equals));
      if (key === '') continue;
      query[key] = equals < 0 ? '' : decodeRoutePart(pair.slice(equals + 1));
    }
  }
  const [sample = '', cluster = '', view = '', ...extra] = decoded;
  return {
    sample,
    cluster: cluster === '' || cluster === ALL_CLUSTERS ? null : cluster,
    view: view === '' ? null : view,
    query,
    extra,
  };
}
