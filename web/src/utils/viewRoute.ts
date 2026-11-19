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
 * Pure: nothing is imported but a type, so `viewRoute.test.mjs` runs it without a browser.
 */
import type { BgcTabId } from './bgcRoute.ts';

/** The start of every address of a place in the results. */
export const SAMPLE_ROUTE_PREFIX = '#/s/';

/** The reserved word of the cluster segment: the whole sample. */
export const ALL_CLUSTERS = 'all';

/**
 * The views of the whole sample (`proposal.md` §6.1): the dashboard, a genome's list of clusters, a Starship's list of genes, a genome's compounds, the GCF network and Gene
 * Prediction's page. A sample offers some of them (`utils/viewMenu.ts`).
 */
export const WHOLE_SAMPLE_VIEWS = ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction'] as const;

export type WholeSampleView = (typeof WHOLE_SAMPLE_VIEWS)[number];

/**
 * The names of the whole-sample step pages that the app listed in its menu from T795 to T807, one for each step after BGC Mining, before the dashboards and the lists took their
 * content (T808 retired the pages). They are no view any more: an address that names one (`#/s/<sample>/all/bgc-annotate`) is read like the old address of the same step
 * (`#/bgc-annotate`) and sent to the view that holds what the page held (`utils/sampleViews.ts`, the table of `proposal.md` §6.6).
 */
export const RETIRED_STEP_VIEWS = ['bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'] as const;

export type RetiredStepView = (typeof RETIRED_STEP_VIEWS)[number];

export const isRetiredStepView = (value: unknown): value is RetiredStepView => typeof value === 'string' && (RETIRED_STEP_VIEWS as readonly string[]).includes(value);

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

export const isWholeSampleView = (value: unknown): value is WholeSampleView => typeof value === 'string' && (WHOLE_SAMPLE_VIEWS as readonly string[]).includes(value);

export const isClusterView = (value: unknown): value is ClusterView => typeof value === 'string' && (CLUSTER_VIEWS as readonly string[]).includes(value);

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

// ---------------------------------------------------------------------------------------------------------------------
// The choices inside a view, and the page of a table (T799, `docs/redesign/proposal.md` §6.2 and §6.6)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * THE QUERY. What a person chooses INSIDE a view, so that it survives a reload, can be linked and is stepped through by Back and Forward. Each name has a default that is left out of
 * the address, so a view that shows its default has the address it always had, and a value the name does not allow is the default when read (an address is typed and shared by
 * hand: it is never an error). The names are the ones of §6.6:
 *
 * - `columns`: the set of columns of the cluster table (`overview`, `annotation`, `chemistry`); the pages that draw a table of clusters read it (`utils/sampleViews.ts`).
 * - `show`: the chemistry the Chemical Structure view shows (`curated` compounds, or the `predicted` structure the curated ones supersede).
 * - `ref`, `entry`: the reference the Synteny view compares the cluster with (a MIBiG hit, MIBiG entries, FunBGCs entries), and the entry of that source. `ref` has no fixed default:
 *   a cluster opens on the best reference it has (`utils/syntenyRecord.ts` `pickReference`), so the link to that reference leaves the name out.
 * - `genes`, `gene`: the table of genes (all of them, or the ones outside every cluster) and the locus tag of the gene whose evidence is open.
 * - `track`, `colour`: the cluster's track (the one-row `strip`, or the `full` three-track figure) and what colours its genes (`role`, or the BGC Mining `mining` tools'). These name no
 *   thing of one cluster, so they are carried when the person goes to another cluster or another view of it (`carriedQuery`).
 * - `layout`: the gene cluster family network's arrangement (`orbits` or `grid`).
 * - the cluster table's filters (`q`, `scaffold`, `class`, `tier`, `label`, `source`, `basis`, `score`) and its page (`page`): free words, the value a facet records, an integer.
 * - `route`: the structure route of the cluster a compound or a cluster comes from (the value of a group of `utils/structureRoute.ts` `routeGroups`). The `Compounds` view filters by it (T807)
 *   and so does the cluster table (T812, `utils/explorerFilters.ts`); it is a facet like `class` and `basis`, written here once so every view that filters by route names it the same way.
 *
 * Pure: this module imports a type only.
 */

export const COLUMN_SETS = ['overview', 'annotation', 'chemistry'] as const;
export const SHOW_MODES = ['curated', 'predicted'] as const;
export const REFERENCE_SOURCES = ['mibig', 'mibig_entry', 'funbgcs'] as const;
export const GENE_TABLES = ['all', 'outside'] as const;
export const TRACK_MODES = ['strip', 'full'] as const;
export const COLOUR_MODES = ['role', 'mining'] as const;
export const NETWORK_LAYOUTS = ['orbits', 'grid'] as const;

/** How a name is checked: an enumeration, any word, or a whole number in a range. */
type ChoiceKind = { type: 'one-of'; values: readonly string[] } | { type: 'text' } | { type: 'integer'; min: number; max: number };

interface ChoiceSpec {
  kind: ChoiceKind;
  /** The value the view shows when the address has none: left out of the address when written. */
  default: string;
}

const text: ChoiceKind = { type: 'text' };

/** Every name of the query, in the order an address writes them. */
export const CHOICE_SPECS = {
  columns: { kind: { type: 'one-of', values: COLUMN_SETS }, default: 'overview' },
  show: { kind: { type: 'one-of', values: SHOW_MODES }, default: 'curated' },
  ref: { kind: { type: 'one-of', values: REFERENCE_SOURCES }, default: '' },
  entry: { kind: text, default: '' },
  genes: { kind: { type: 'one-of', values: GENE_TABLES }, default: 'all' },
  gene: { kind: text, default: '' },
  track: { kind: { type: 'one-of', values: TRACK_MODES }, default: 'strip' },
  colour: { kind: { type: 'one-of', values: COLOUR_MODES }, default: 'role' },
  layout: { kind: { type: 'one-of', values: NETWORK_LAYOUTS }, default: 'orbits' },
  q: { kind: text, default: '' },
  scaffold: { kind: text, default: '' },
  class: { kind: text, default: '' },
  tier: { kind: text, default: '' },
  label: { kind: text, default: '' },
  source: { kind: text, default: '' },
  basis: { kind: text, default: '' },
  route: { kind: text, default: '' },
  score: { kind: { type: 'integer', min: 0, max: 100 }, default: '0' },
  page: { kind: { type: 'integer', min: 1, max: 1_000_000 }, default: '1' },
} as const satisfies Readonly<Record<string, ChoiceSpec>>;

export type ChoiceName = keyof typeof CHOICE_SPECS;

/** The names in the order an address writes them. */
export const CHOICE_NAMES = Object.keys(CHOICE_SPECS) as readonly ChoiceName[];

export const isChoiceName = (name: string): name is ChoiceName => Object.prototype.hasOwnProperty.call(CHOICE_SPECS, name);

/** A value to write for a name: a word, a number, or `null` / `undefined` for none. */
export type ChoiceValue = string | number | null | undefined;

/**
 * The form a value of `name` is kept in, or `null` when the name does not allow it (an enumeration's other word, a number outside its range or with a fraction). Free text is kept
 * as written (an empty text is no value).
 */
function normalised(name: ChoiceName, value: ChoiceValue): string | null {
  if (value === null || value === undefined) return null;
  const spec: ChoiceSpec = CHOICE_SPECS[name];
  const word = typeof value === 'number' ? String(value) : value;
  switch (spec.kind.type) {
    case 'one-of':
      return spec.kind.values.includes(word) ? word : null;
    case 'integer': {
      if (!/^[0-9]+$/.test(word)) return null;
      const number = Number(word);
      return number >= spec.kind.min && number <= spec.kind.max ? String(number) : null;
    }
    case 'text':
      return word === '' ? null : word;
  }
}

/** What the view shows for `name` when the address holds `value` for it: the value when the name allows it, else the default. */
export function choiceOf(query: ViewQuery, name: ChoiceName): string {
  const kept = Object.prototype.hasOwnProperty.call(query, name) ? normalised(name, query[name]) : null;
  return kept ?? CHOICE_SPECS[name].default;
}

/** `choiceOf` as a whole number, for the names that are one (`score`, `page`). */
export const choiceNumber = (query: ViewQuery, name: 'score' | 'page'): number => Number(choiceOf(query, name));

/** What `patchQuery` takes: a value for some of the names. A value that is the name's default, empty, `null`, `undefined` or not allowed removes the name from the address. */
export type ChoicePatch = Partial<Record<ChoiceName, ChoiceValue>>;

/**
 * The query after `patch`. A known name is written as the address writes it: its value is kept only when the name allows it and it is not the default, and the names stand in the
 * order of `CHOICE_SPECS`; a name this module does not know is kept as it was, after them (an address from a later version loses nothing here).
 */
export function patchQuery(query: ViewQuery, patch: ChoicePatch): ViewQuery {
  const next: Record<string, string> = {};
  for (const name of CHOICE_NAMES) {
    const value = Object.prototype.hasOwnProperty.call(patch, name) ? normalised(name, patch[name]) : normalised(name, Object.prototype.hasOwnProperty.call(query, name) ? query[name] : null);
    if (value !== null && value !== CHOICE_SPECS[name].default) next[name] = value;
  }
  for (const [key, value] of Object.entries(query)) {
    if (!isChoiceName(key)) next[key] = value;
  }
  return next;
}

/**
 * The address `route` with `patch` applied to its query. A route that is not the address of a place that names a view is returned as it is (nothing to change), and a place that is
 * written back is the one the module writes: the query normalised, the segments encoded once.
 */
export function routeWithQuery(route: string, patch: ChoicePatch): string {
  const parsed = parseViewRoute(route);
  if (parsed === null || parsed.view === null) return route;
  return buildViewRoute({ sample: parsed.sample, cluster: parsed.cluster, view: parsed.view, query: patchQuery(parsed.query, patch) });
}

/** The names that name no thing of one cluster: they stay when the person goes to another cluster, or to another view of the same one. */
export const CARRIED_CHOICES = ['track', 'colour'] as const satisfies readonly ChoiceName[];

/** The part of `query` a link to another cluster or another view of the cluster keeps (`proposal.md` §6.2: `show`, `ref`, `gene` and the rest name things of one cluster and are dropped). */
export function carriedQuery(query: ViewQuery): ViewQuery {
  return patchQuery({}, Object.fromEntries(CARRIED_CHOICES.map((name) => [name, Object.prototype.hasOwnProperty.call(query, name) ? query[name] : null])));
}
