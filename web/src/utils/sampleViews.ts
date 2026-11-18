/**
 * What an address of the results means for the sample it names: which place it shows, which it sends the person to instead, and in what words (T795,
 * `docs/redesign/proposal.md` §6.1, §6.2 and §6.6).
 *
 * `utils/viewRoute.ts` spells and reads the address; this file decides what it means once the dataset is known. It is pure, and `sampleViews.test.mjs` runs it without a
 * browser over real records:
 *
 * - `sampleFacts(report)`: the kind of the sample (`utils/sampleKind.ts`, the one reader of it) and the three facts a view's presence depends on (a compound, a gene cluster
 *   family, a Gene Prediction record), with the ids of its clusters. Nothing is computed that a reader the app already has does not give.
 * - `decideRoute`: an address of a place is SHOWN, or the person is SENT to another place with one line that says what the address asked for (`proposal.md` §6.2: "an
 *   unknown cluster, or a view this scope, kind or sample does not have: the dashboard opens and one line at the top says what the address asked for. Never a silent
 *   change of page").
 * - `parseLegacyRoute` and `legacyRedirect`: every address the app had before this card (`#/bgcs/<id>?tab=<tab>`, `#/dashboard`, the step pages ...) goes to its new place,
 *   by kind: the table of `proposal.md` §6.6.
 * - `pageOfPlace`: which of today's pages draws a place. TEMPORARY: until the two dashboards and the lists exist (T801 to T807) a view is drawn by the page that held its
 *   content, and T808 retires those pages. The views of the table of §6.6 that have no page of their own yet (`clusters` columns, `compounds`, `genes`) are drawn by the nearest
 *   page, and each such place is marked below.
 * - `placeWords`: the page title, the top heading and the live line of a place.
 * - `sampleAvailability`: whether the sample an address names is ready, loading or failed, from what the app holds (the one state machine of the loader).
 *
 * The rule "a view is offered when" (`proposal.md` §6.1) is T797's and is not decided here: in this card every view whose page exists is valid, except a Starship's `genes`.
 *
 * Pure: types and the readers it joins are imported with their `.ts` names.
 */
import type { ConsolidatedBGC, ConsolidatedSampleReport } from '../types/bgc';
import { parseBgcRoute } from './bgcRoute.ts';
import type { BgcTabId } from './bgcRoute.ts';
import { hasGenePrediction } from './genePrediction.ts';
import { sampleKind } from './sampleKind.ts';
import type { SampleKind } from './sampleKind.ts';
import { sampleNameOfKey } from './resultsFolders.ts';
import { structureCount } from './structureGallery.ts';
import { BGC_ANNOTATE, BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, GENE_PREDICTION, stepLabel, stepOfRoute } from './steps.ts';
import type { StepId } from './steps.ts';
import {
  CLUSTER_VIEW_OF_TAB,
  DEFAULT_CLUSTER_VIEW,
  buildViewRoute,
  decodeRoutePart,
  isClusterView,
  isWholeSampleView,
} from './viewRoute.ts';
import type { ClusterView, ViewQuery, ViewRoute, WholeSampleView } from './viewRoute.ts';
import { wholeSequenceView } from './wholeSequence.ts';

// ---------------------------------------------------------------------------------------------------------------------
// The facts of a sample
// ---------------------------------------------------------------------------------------------------------------------

/** What the address of a sample is decided from. */
export interface SampleFacts {
  kind: SampleKind;
  /** The ids of the clusters of the dataset, in its order (the whole-sequence BGC of a Starship no tool called is one of them: see `wholeSequenceIds`). */
  clusterIds: readonly string[];
  /** The ids of the BGCs that are the whole Gene Prediction sequence, no detector having called a cluster: a unit of analysis, never a detection. */
  wholeSequenceIds: readonly string[];
  /** Some cluster holds a structure to draw, curated or predicted (`utils/structureGallery.ts`). */
  hasCompounds: boolean;
  /** Some cluster is in a gene cluster family (`gcf_id`): one genome reports MIBiG reference families instead and has none. */
  hasGcfNetwork: boolean;
  /** The dataset holds a Gene Prediction record. */
  hasGenePrediction: boolean;
}

/** The facts of the sample whose report is `report`. */
export function sampleFacts(report: Pick<ConsolidatedSampleReport, 'metadata' | 'bgcs'> | null | undefined): SampleFacts {
  const bgcs: readonly ConsolidatedBGC[] = report?.bgcs ?? [];
  return {
    kind: sampleKind(report),
    clusterIds: bgcs.map((bgc) => bgc.consolidated_id),
    wholeSequenceIds: bgcs.filter((bgc) => wholeSequenceView(bgc) !== null).map((bgc) => bgc.consolidated_id),
    hasCompounds: structureCount(bgcs) > 0,
    hasGcfNetwork: bgcs.some((bgc) => typeof bgc.gcf_id === 'string' && bgc.gcf_id !== ''),
    hasGenePrediction: hasGenePrediction(report),
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// A place, and what an address of one decides
// ---------------------------------------------------------------------------------------------------------------------

/** A place the app shows: the whole sample (`cluster` is `null`) or one cluster, a view of it and the query the view reads. */
export interface Place {
  cluster: string | null;
  view: WholeSampleView | ClusterView;
  query: ViewQuery;
}

/** The address of a place of the sample `sample`. */
export const placeRoute = (sample: string, place: Place): string => buildViewRoute({ sample, cluster: place.cluster, view: place.view, query: place.query });

/** The dashboard of the whole sample: where an address that names nothing the sample has is sent. */
const DASHBOARD: Place = { cluster: null, view: 'dashboard', query: {} };

const kindWord = (kind: SampleKind): string => (kind === 'starship' ? 'Starship' : 'genome');

/** The decision about an address of a place. */
export type PlaceDecision =
  /** The address is a place the sample has: draw it. */
  | { type: 'show'; place: Place }
  /** Replace the address with `to` (the browser's history keeps no entry for the one that was wrong) and, when `notice` is not null, say what it asked for. */
  | { type: 'redirect'; place: Place; to: string; notice: string | null };

const redirect = (sample: string, place: Place, notice: string | null): PlaceDecision => ({ type: 'redirect', place, to: placeRoute(sample, place), notice });

/**
 * What the address `route` of a place means for a sample with these facts. The named place is shown when the sample has it. An address that names no view is completed
 * (the whole sample's dashboard, a cluster's BGC Mining view) with no line, because it asked for nothing wrong; one that names a cluster the sample does not hold, a view the
 * scope does not have, or more than the shape allows is sent to the dashboard with one line that says so.
 */
export function decideRoute(route: ViewRoute, facts: SampleFacts): PlaceDecision {
  const sample = route.sample;
  if (route.extra.length > 0) {
    return redirect(sample, DASHBOARD, `The address names more than a place of this ${kindWord(facts.kind)} has ("${route.extra.join('/')}" after the view). This is its dashboard.`);
  }
  if (route.cluster === null) {
    if (route.view === null) return redirect(sample, DASHBOARD, null);
    if (!isWholeSampleView(route.view)) {
      return redirect(sample, DASHBOARD, `The address asked for the view "${route.view}", which the whole ${kindWord(facts.kind)} does not have. This is its dashboard.`);
    }
    if (route.view === 'genes' && facts.kind !== 'starship') {
      return redirect(sample, DASHBOARD, 'The address asked for the view "genes", which only a Starship has. This is the genome\'s dashboard.');
    }
    return { type: 'show', place: { cluster: null, view: route.view, query: route.query } };
  }
  if (!facts.clusterIds.includes(route.cluster)) {
    return redirect(sample, DASHBOARD, `The address asked for the cluster "${route.cluster}", which this ${kindWord(facts.kind)} does not hold. This is its dashboard.`);
  }
  if (route.view === null) return redirect(sample, { cluster: route.cluster, view: DEFAULT_CLUSTER_VIEW, query: {} }, null);
  if (!isClusterView(route.view)) {
    return redirect(sample, DASHBOARD, `The address asked for the view "${route.view}" of a cluster, which a cluster does not have. This is the dashboard.`);
  }
  return { type: 'show', place: { cluster: route.cluster, view: route.view, query: route.query } };
}

// ---------------------------------------------------------------------------------------------------------------------
// The addresses of the app before the redesign
// ---------------------------------------------------------------------------------------------------------------------

/** The pages an old address names (the step pages by their old route, the Explorer, the visualizer) and a BGC's page with the tab it opened on. */
export type LegacyRoute =
  | { page: 'bgc-mining' | 'bgcs' | 'bgc-annotate' | 'chemical-structure' | 'chemical-classification' | 'bioactivity-properties' | 'discovery' | 'gene-prediction' | 'gcf-network' | 'visualizer' }
  | { page: 'bgc'; bgcId: string; tab: BgcTabId | null };

/** The old pages that are not a BGC's page. */
type LegacyPageName = Exclude<LegacyRoute['page'], 'bgc'>;

const LEGACY_STEP_PAGES: Readonly<Record<StepId, LegacyPageName>> = {
  [GENE_PREDICTION]: 'gene-prediction',
  [BGC_MINING]: 'bgc-mining',
  [BGC_ANNOTATE]: 'bgc-annotate',
  [CHEMICAL_STRUCTURE]: 'chemical-structure',
  [CHEMICAL_CLASSIFICATION]: 'chemical-classification',
  [BIOACTIVITY_PROPERTIES]: 'bioactivity-properties',
};

/**
 * The old address `route` names, or `null` when it is not one the app had before T795 (an address of a place, the Home page, a typo). `#/dashboard` is BGC Mining's page,
 * `#/discovery` and `#/molecules` the page of every step after BGC Mining, `#/bgcs/<id>[?tab=<tab>]` a BGC's page (the id read once from its encoding), `#/visualizer` the
 * BGC page with no cluster named.
 */
export function parseLegacyRoute(route: string): LegacyRoute | null {
  const step = stepOfRoute(route);
  if (step !== null) return { page: LEGACY_STEP_PAGES[step] };
  if (route === '#/discovery' || route === '#/molecules') return { page: 'discovery' };
  if (route === '#/bgcs') return { page: 'bgcs' };
  if (route === '#/gcf-network') return { page: 'gcf-network' };
  if (route === '#/visualizer') return { page: 'visualizer' };
  const bgc = parseBgcRoute(route);
  if (bgc !== null) return { page: 'bgc', bgcId: decodeRoutePart(bgc.bgcId), tab: bgc.tab };
  return null;
}

/** An old address sent to its new place, and the line to say when the old address named something the sample does not have. */
export interface LegacyRedirect {
  place: Place;
  to: string;
  notice: string | null;
}

const hereTo = (sample: string, place: Place, notice: string | null): LegacyRedirect => ({ place, to: placeRoute(sample, place), notice });

/**
 * Where an old address goes, by the kind of the sample: the table of `proposal.md` §6.6. `lastCluster` is the cluster this browser tab last showed in this sample (the
 * address the tab remembers, `utils/lastPlace.ts`), which `#/visualizer` returns to.
 */
export function legacyRedirect(legacy: LegacyRoute, sample: string, facts: SampleFacts, lastCluster: string | null): LegacyRedirect {
  const starship = facts.kind === 'starship';
  const whole = (view: WholeSampleView, query: ViewQuery = {}): Place => ({ cluster: null, view, query });
  switch (legacy.page) {
    case 'bgc-mining':
      return hereTo(sample, whole('dashboard'), null);
    case 'bgcs':
      return hereTo(sample, whole(starship ? 'dashboard' : 'clusters'), null);
    case 'bgc-annotate':
      return hereTo(sample, starship ? whole('genes') : whole('clusters', { columns: 'annotation' }), null);
    case 'chemical-classification':
    case 'bioactivity-properties':
      return hereTo(sample, starship ? whole('dashboard') : whole('clusters', { columns: 'chemistry' }), null);
    case 'chemical-structure':
    case 'discovery':
      if (starship) return hereTo(sample, whole('dashboard'), null);
      return hereTo(sample, facts.hasCompounds ? whole('compounds') : whole('clusters', { columns: 'chemistry' }), null);
    case 'gene-prediction':
      return facts.hasGenePrediction
        ? hereTo(sample, whole('gene-prediction'), null)
        : hereTo(sample, whole('dashboard'), `This ${kindWord(facts.kind)} has no Gene Prediction view: the step did not run. This is its dashboard.`);
    case 'gcf-network':
      return !starship && facts.hasGcfNetwork
        ? hereTo(sample, whole('gcf-network'), null)
        : hereTo(sample, whole('dashboard'), `This ${kindWord(facts.kind)} has no gene cluster family network. This is its dashboard.`);
    case 'visualizer':
      return lastCluster !== null && facts.clusterIds.includes(lastCluster)
        ? hereTo(sample, { cluster: lastCluster, view: DEFAULT_CLUSTER_VIEW, query: {} }, null)
        : hereTo(sample, whole('dashboard'), null);
    case 'bgc': {
      if (!facts.clusterIds.includes(legacy.bgcId)) {
        return hereTo(sample, whole('dashboard'), `The old address named the cluster "${legacy.bgcId}", which this ${kindWord(facts.kind)} does not hold. This is its dashboard.`);
      }
      if (starship && facts.wholeSequenceIds.includes(legacy.bgcId)) {
        return hereTo(sample, whole('dashboard'), 'The old address named the whole sequence, which no detector called a cluster. This is the Starship\'s dashboard.');
      }
      // a Starship's machinery is on its dashboard, not a view of a cluster
      if (starship && legacy.tab === 'mobilome') return hereTo(sample, whole('dashboard'), null);
      const view = legacy.tab === null ? DEFAULT_CLUSTER_VIEW : CLUSTER_VIEW_OF_TAB[legacy.tab];
      return hereTo(sample, { cluster: legacy.bgcId, view, query: {} }, null);
    }
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// Which of today's pages draws a place (TEMPORARY, until T808)
// ---------------------------------------------------------------------------------------------------------------------

/** The step a page of the step views shows: the three steps after BGC Mining, or every one of them at once. */
export type DiscoveryPageFocus = 'all' | typeof CHEMICAL_STRUCTURE | typeof CHEMICAL_CLASSIFICATION | typeof BIOACTIVITY_PROPERTIES;

/** The page of today's app that draws a place of the whole sample. */
export type WholeSamplePage =
  | { page: 'dashboard' }
  | { page: 'explorer' }
  | { page: 'bgc-annotate' }
  | { page: 'discovery'; focus: DiscoveryPageFocus }
  | { page: 'network' }
  | { page: 'gene-prediction' };

/**
 * Which page draws the view `view` of the whole sample. The views that have a page of their own are drawn by it; the three views of the design whose pages are built later are
 * drawn by the nearest of today's: `clusters` by the Explorer (its `columns` switch chooses BGC Annotate's table or the chemistry pages, which the lists of T806 replace), `genes`
 * (a Starship's) by BGC Annotate's page, which lists the genes, and `compounds` by the page of every step after BGC Mining.
 */
export function pageOfWholeSampleView(view: WholeSampleView, query: ViewQuery): WholeSamplePage {
  switch (view) {
    case 'dashboard':
      return { page: 'dashboard' };
    case 'clusters':
      if (query.columns === 'annotation') return { page: 'bgc-annotate' };
      if (query.columns === 'chemistry') return { page: 'discovery', focus: 'all' };
      return { page: 'explorer' };
    case 'genes':
    case 'bgc-annotate':
      return { page: 'bgc-annotate' };
    case 'compounds':
      return { page: 'discovery', focus: 'all' };
    case 'chemical-structure':
    case 'chemical-classification':
    case 'bioactivity-properties':
      return { page: 'discovery', focus: view };
    case 'gcf-network':
      return { page: 'network' };
    case 'gene-prediction':
      return { page: 'gene-prediction' };
  }
}

/**
 * The tab of the navigation strip that is current at a place (TEMPORARY: the strip is replaced by the view menu, T797): a step's id for the page that holds its content, `explorer`,
 * `network`, or `visualizer` for any view of a cluster; `null` for a place no tab names.
 */
export function stripTabOfPlace(place: { cluster: string | null; view: string; query: ViewQuery }): StepId | 'explorer' | 'visualizer' | 'network' | null {
  if (place.cluster !== null) return 'visualizer';
  if (!isWholeSampleView(place.view)) return null;
  const page = pageOfWholeSampleView(place.view, place.query);
  switch (page.page) {
    case 'dashboard':
      return BGC_MINING;
    case 'explorer':
      return 'explorer';
    case 'bgc-annotate':
      return BGC_ANNOTATE;
    case 'discovery':
      return page.focus === 'all' ? CHEMICAL_STRUCTURE : page.focus;
    case 'network':
      return 'network';
    case 'gene-prediction':
      return GENE_PREDICTION;
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// Words: the page title, the top heading and the live line
// ---------------------------------------------------------------------------------------------------------------------

/** The brand the page title ends with. */
export const TITLE_BRAND = 'FunSuite-BGC-NP';

/** The names of the views of a place, as a person reads them. The step views use the step catalogue's label. */
const VIEW_NAMES: Readonly<Record<string, string>> = {
  dashboard: 'Dashboard',
  clusters: 'Clusters',
  genes: 'Genes',
  compounds: 'Compounds',
  'gcf-network': 'GCF Network',
  'gene-prediction': stepLabel(GENE_PREDICTION),
  'bgc-mining': stepLabel(BGC_MINING),
  'bgc-annotate': stepLabel(BGC_ANNOTATE),
  'chemical-structure': stepLabel(CHEMICAL_STRUCTURE),
  'chemical-classification': stepLabel(CHEMICAL_CLASSIFICATION),
  'bioactivity-properties': stepLabel(BIOACTIVITY_PROPERTIES),
  'starship-machinery': 'Starship Machinery',
  synteny: 'MIBiG & FunBGCs Synteny',
};

/** The name of a view of a place. */
export const viewName = (view: string): string => VIEW_NAMES[view] ?? view;

/** What a place says of itself. */
export interface PlaceWords {
  /** The browser's page title: `<cluster id, Whole genome or Whole Starship> · <view> · <sample> · FunSuite-BGC-NP`. */
  title: string;
  /** The top heading of the page: the organism and strain of a genome's dashboard, the element's id of a Starship's, the cluster's id in a cluster view, the view's name elsewhere. */
  heading: string;
  /** The line a polite live region announces after the place changes. */
  live: string;
}

/** The scope word of a place: the cluster's id, or `Whole genome` / `Whole Starship`. */
export const scopeWords = (cluster: string | null, kind: SampleKind): string => (cluster !== null ? cluster : kind === 'starship' ? 'Whole Starship' : 'Whole genome');

/**
 * The page title, top heading and live line of `place` in the sample `sample` whose organism and strain are those given. The sample is named by its name (the key of a sample of an
 * opened folder carries the folder's id, which is not shown).
 */
export function placeWords(place: Place, sample: string, kind: SampleKind, organism: string, strain: string): PlaceWords {
  const scope = scopeWords(place.cluster, kind);
  const view = viewName(place.view);
  const name = sampleNameOfKey(sample);
  const title = `${scope} · ${view} · ${name} · ${TITLE_BRAND}`;
  let heading = view;
  if (place.cluster !== null) heading = place.cluster;
  else if (place.view === 'dashboard') heading = kind === 'starship' ? name : [organism, strain].filter((part) => part !== '').join(' ') || name;
  return { title, heading, live: `${scope}, ${view}, ${name}` };
}

// ---------------------------------------------------------------------------------------------------------------------
// The sample an address names: ready, loading or failed
// ---------------------------------------------------------------------------------------------------------------------

/** What the app holds about the sample an address names. */
export interface SampleLoadState {
  /** The key of the sample the address names. */
  asked: string;
  /** The key of the sample whose dataset the app holds, or `null` (nothing loaded, or a dataset opened from a file). */
  served: string | null;
  /** A request for a sample is in flight. */
  loading: boolean;
  /** The key the app last asked the server for because an address named it (it asks once for each place an address names). */
  attempted: string | null;
  /** The words of the last failure, or `null`. */
  error: string | null;
}

/** The sample's state: `ready` (its dataset is held), `loading` (a request is in flight, or none has been made yet) or `failed` (it was asked for and the server gave none). */
export type SampleAvailability = { state: 'ready' } | { state: 'loading' } | { state: 'failed'; reason: string };

/** The reason shown when the server gave nothing and said nothing. */
export const NO_REASON_FROM_SERVER = 'The server returned no results for this sample.';

export function sampleAvailability(held: SampleLoadState): SampleAvailability {
  if (held.asked === '') return { state: 'failed', reason: 'The address names no sample.' };
  if (held.served === held.asked) return { state: 'ready' };
  if (held.attempted !== held.asked || held.loading) return { state: 'loading' };
  return { state: 'failed', reason: held.error ?? NO_REASON_FROM_SERVER };
}
