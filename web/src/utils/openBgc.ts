/**
 * Opening a place of the results from a link: the ONE place a link to a cluster navigates and scrolls (T456, restated for the address of T795).
 *
 * The app routes by `location.hash`, and a route change keeps the window's scroll offset. A row far down a table (BGC Annotate's, the
 * Explorer's, the Dashboard's top hits, a gallery, the GCF drawer) therefore opened the cluster's page that far down its own, much longer
 * content (measured in T351: 1,345 to 1,959 px for the ninth row), and each page had its own handler: BGC Annotate's scrolled to the top,
 * the others did not. Every link to a cluster now goes through `openBgc` (or `bgcLinkProps` for a real `<a href>`), and
 * `frontendGuidelines.test.mjs` (T456) fails a second way to build a cluster's address or to scroll the window.
 *
 * THE ADDRESS is `#/s/<sample>/<cluster or all>/<view>?<query>` (`utils/viewRoute.ts`, the only file that spells it). A link to a cluster is built for the sample the page
 * is showing: the app tells this file which one (`setLinkedSample`, called by `App.tsx` for every render), because a cluster link is made by dozens of components that
 * hold no address of their own. A link built while no sample is set names no sample (`#/s//...`), and the app then says the address names none.
 *
 * THE RULE (`bgcLanding`, pure, `openBgc.test.mjs`): the page a link opens is read from its top, with the organism panel, the header, the
 * track and the tab strip below it, EXCEPT when the person is already on a cluster's page and the link only moves to another cluster. A cluster's
 * page is `#/s/<sample>/<cluster>/<view>`:
 *
 * - from any other page (the Explorer, the Dashboard, the step pages, the GCF network, the navigation strip): `top`, whatever view the address names. A
 *   view in the address is where the page OPENS, not a place inside it; the offset of the page the person left means nothing on this one.
 * - from a cluster's page to ANOTHER cluster (Prev / Next BGC, the track's Left / Right keys, which keep the view the person is on): `stay`. The
 *   person is reading the same page with other data (the track, or the view's content, in the same place), and a jump to the top would take the
 *   track out of view at every key press.
 * - from a cluster's page to a VIEW of the same cluster (the Bioactivity view's link to the Chemical Structure view, a tab of the cluster's strip): `top`. The view
 *   changes, so the old view's offset means nothing on the new one; the person lands at the page's head with the new view chosen.
 * - from a cluster's page to the same cluster with no view named, or the one it shows (nothing changes): `stay`.
 *
 * A click on a view of the header's view menu (T734, board decision 83, the user's decision of 2026-11-07; the menu is `components/layout/ViewMenu.tsx`, T797) lands at the top too,
 * from every page: it is `pageLinkProps`, even when the person is already on that cluster's page. (`from: 'strip'` below is what the BGC Visualizer tab of the old strip used; nothing calls it now.) A
 * different page has different content, and the strip is sticky, so a person who wants to stay where they are has not clicked a tab. Prev / Next
 * BGC and the track's keys are not the strip and keep `bgcLanding`'s `stay`.
 *
 * Only a click comes through here. The browser's Back and Forward restore the offset the person had, and a typed or reloaded address keeps
 * the browser's own rule; nothing in this module listens to the route.
 *
 * EVERY CONTROL THAT ONLY GOES TO ANOTHER PLACE IS A REAL `<a href>` (T794): `bgcLinkProps` for a cluster's page, `viewLinkProps` for a view of the whole sample,
 * `pageLinkProps` for any other page, so the control opens in a new tab with the middle button, shows its address on hover and is announced as a link. `openBgc` and
 * `bgcOpener` stay for what is not a control with an address: the track's Left / Right keys and the pointer click of a whole row or card (`clickedControl` tells that click
 * from one on the link or the button inside it, which has handled itself). A control that also changes something on the page (a filter, a selected gene) stays a
 * button: `frontendGuidelines.test.mjs` lists them. Choosing a sample IS navigation now (the sample is read from the address), so the lists of samples are links too.
 *
 * `parseViewRoute` is the only reader of the address and `buildViewRoute` the only builder (`viewRoute.ts`); this file is the only caller of the builder for a cluster's
 * page and the only caller of `window.scrollTo`.
 */
import type { BgcTabId } from './bgcRoute.ts';
import { CLUSTER_VIEW_OF_TAB, DEFAULT_CLUSTER_VIEW, carriedQuery, clusterRoute, parseViewRoute, wholeSampleRoute } from './viewRoute.ts';
import type { ClusterView, ViewQuery, ViewRouteParts, WholeSampleView } from './viewRoute.ts';

/** The sample the links of the page being rendered are built for; `null` when the page shows none. */
let linkedSample: string | null = null;

/**
 * Tells the module which sample the page being rendered shows: the sample of its address, else the one the app holds. `App.tsx` calls it at every render, before the page is
 * drawn, so every link of the page is built for it.
 */
export function setLinkedSample(sample: string | null): void {
  linkedSample = sample;
}

/** The sample the links are built for now. */
export const getLinkedSample = (): string | null => linkedSample;

/** What a link to a cluster keeps of the query of the page it is on (T799: `track` and `colour`, the choices that name nothing of one cluster; `utils/viewRoute.ts` `carriedQuery`). */
let linkedCarry: ViewQuery = {};

/** Tells the module what the page being rendered carries to a link to a cluster: `App.tsx` gives it the query of the address at every render, and only the names of `carriedQuery` are kept. */
export function setLinkedCarry(query: ViewQuery): void {
  linkedCarry = carriedQuery(query);
}

/** The query a link to a cluster (another cluster, or another view of this one) carries. */
export const getLinkedCarry = (): ViewQuery => linkedCarry;

/** The view of a cluster a link to `tab` names (`undefined` or `null`: BGC Mining's, where a cluster opens). */
const viewOf = (tab: BgcTabId | null | undefined): ClusterView => (tab === null || tab === undefined ? DEFAULT_CLUSTER_VIEW : CLUSTER_VIEW_OF_TAB[tab]);

/** Where a link to a cluster's page leaves the window: at the top of the page, or where it is. */
export type BgcLanding = 'top' | 'stay';

/**
 * Where the window lands when a link opens cluster `bgcId` (on `tab`, when the link names one) from the page at `fromRoute`. Pure.
 * `tab` is `undefined` or `null` for a link that names none.
 */
export function bgcLanding(fromRoute: string, bgcId: string, tab?: BgcTabId | null): BgcLanding {
  const from = parseViewRoute(fromRoute);
  if (from === null || from.cluster === null) return 'top'; // from any other page, and from the whole sample
  if (from.cluster !== bgcId) return 'stay'; // from a cluster's page to another cluster: the same page with other data
  if (tab === undefined || tab === null) return 'stay'; // the same cluster, no view named: nothing changes
  return CLUSTER_VIEW_OF_TAB[tab] === (from.view ?? DEFAULT_CLUSTER_VIEW) ? 'stay' : 'top'; // a named view: a change of view, unless it is the one shown
}

/** What a click came from: a link to a cluster (the rule `bgcLanding`), or a tab of the navigation strip (always the top, T734). */
export type OpenedFrom = 'link' | 'strip';

/** What `openBgc` needs from the app. The last ones default to the browser's window; tests give their own. */
export interface OpenBgcDeps {
  /** App.tsx's `navigate`: sets the route. */
  navigate: (route: string) => void;
  /** `BgcDataContext.setSelectedBgcId`: the page and the navigation strip's BGC Visualizer tab follow the selected cluster. */
  selectBgc: (bgcId: string) => void;
  /** The route being left, read BEFORE `navigate` changes it. */
  currentRoute?: () => string;
  /** Puts the window at the top. */
  scrollToTop?: () => void;
  /** The sample the address is built for: the linked sample unless a caller gives its own. */
  sample?: string | null;
}

const browserRoute = (): string => window.location.hash || '#/';

/** The window at the top, at once (nothing animates, so there is nothing to switch off under `prefers-reduced-motion`). */
const browserScrollToTop = (): void => window.scrollTo({ top: 0, left: 0, behavior: 'instant' });

const sampleOf = (override: string | null | undefined): string => override ?? linkedSample ?? '';

/**
 * Opens cluster `bgcId`'s page, on `tab` when one is given, and lands the window by `bgcLanding`. The route is read first, `navigate`
 * changes it, and the scroll comes last: React renders the new page after the handler returns, with the window already in place.
 */
export function openBgc(deps: OpenBgcDeps, bgcId: string, tab?: BgcTabId, from: OpenedFrom = 'link'): void {
  const landing: BgcLanding = from === 'strip' ? 'top' : bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab);
  deps.selectBgc(bgcId);
  deps.navigate(clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry));
  if (landing === 'top') (deps.scrollToTop ?? browserScrollToTop)();
}

/** `openBgc` bound to the app's `navigate` and `selectBgc`: the handler a page hands to its tables, galleries and drawers. */
export function bgcOpener(navigate: OpenBgcDeps['navigate'], selectBgc: OpenBgcDeps['selectBgc']): (bgcId: string, tab?: BgcTabId) => void {
  return (bgcId, tab) => openBgc({ navigate, selectBgc }, bgcId, tab);
}

/** The part of a click event `bgcLinkProps` reads: a plain left click is the only one the page lands for. */
export interface ClickLike {
  button: number;
  metaKey: boolean;
  ctrlKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
  defaultPrevented: boolean;
}

/** A plain left click on a link: one that opens in this tab. A modified click opens a new tab or window, and moves nothing here. */
export function isPlainLeftClick(event: ClickLike): boolean {
  return !event.defaultPrevented && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
}

/**
 * The `href` and `onClick` of a real `<a>` to a page that is not a BGC's (the About and How to Use pages' link to the rules page, T772a): the browser follows
 * the address, and a plain left click lands the window at the top first, as a click on the strip's tabs does. A modified click opens a new tab
 * and moves nothing here.
 */
export function pageLinkProps(route: string, deps: Pick<OpenBgcDeps, 'scrollToTop'> = {}): { href: string; onClick: (event: ClickLike) => void } {
  return {
    href: route,
    onClick: (event) => {
      if (isPlainLeftClick(event)) (deps.scrollToTop ?? browserScrollToTop)();
    },
  };
}

/**
 * The `href` and `onClick` of a real `<a>` to a cluster's page, on `tab` (BGC Mining's view when none is named). The browser follows the address (so "open in a new tab"
 * works, and the link has its address), and the click lands the window by `bgcLanding` before it does; the route change is the browser's `hashchange` that `App.tsx` already
 * listens to. The cluster's page syncs the selected cluster from the route (`VisualizerPage`). The address is built for the sample the page shows (`setLinkedSample`).
 */
export function bgcLinkProps(
  bgcId: string,
  tab?: BgcTabId,
  deps: Pick<OpenBgcDeps, 'currentRoute' | 'scrollToTop' | 'sample'> & { from?: OpenedFrom } = {},
): { href: string; onClick: (event: ClickLike) => void } {
  return {
    href: clusterRoute(sampleOf(deps.sample), bgcId, viewOf(tab), linkedCarry),
    onClick: (event) => {
      if (!isPlainLeftClick(event)) return;
      // a tab of the navigation strip lands at the top even on the cluster's own page (T734); any other link follows `bgcLanding`
      const landing: BgcLanding = deps.from === 'strip' ? 'top' : bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab);
      if (landing === 'top') (deps.scrollToTop ?? browserScrollToTop)();
    },
  };
}

/**
 * The `href` and `onClick` of a real `<a>` to a view of the WHOLE sample the page shows (`#/s/<sample>/all/<view>`): the Explorer's link back, a dashboard's link to the table.
 * A plain left click lands the window at the top first, as any other link to a different page does.
 */
export function viewLinkProps(
  view: WholeSampleView,
  query?: ViewRouteParts['query'],
  deps: Pick<OpenBgcDeps, 'scrollToTop' | 'sample'> = {},
): { href: string; onClick: (event: ClickLike) => void } {
  return pageLinkProps(wholeSampleRoute(sampleOf(deps.sample), view, query), deps);
}

/** The part of a click event `clickedControl` reads: where it landed. */
export interface ClickTarget {
  target: EventTarget | null;
}

/**
 * True when the click landed on a link or a button (or a field) inside the row or card that listens for it: that control handles its own click, so the
 * row's pointer click must not navigate a second time. A click on the row's own cells, text or padding is the row's to handle. Pure; `target` is any
 * object with a `closest`, so a test needs no DOM.
 */
export function clickedControl(event: ClickTarget): boolean {
  const target = event.target as { closest?: (selector: string) => unknown } | null;
  return typeof target?.closest === 'function' && target.closest('a, button, input, select, textarea, summary') !== null;
}
