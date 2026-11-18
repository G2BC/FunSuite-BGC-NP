/**
 * Opening a BGC's page from a link: the ONE place a BGC link navigates and scrolls (T456).
 *
 * The app routes by `location.hash`, and a route change keeps the window's scroll offset. A row far down a table (BGC Annotate's, the
 * Explorer's, the Dashboard's top hits, a gallery, the GCF drawer) therefore opened the BGC page that far down its own, much longer
 * content (measured in T351: 1,345 to 1,959 px for the ninth row), and each page had its own handler: BGC Annotate's scrolled to the top,
 * the others did not. Every link to `#/bgcs/<id>` now goes through `openBgc` (or `bgcLinkProps` for a real `<a href>`), and
 * `frontendGuidelines.test.mjs` (T456) fails a second way to build a BGC route or to scroll the window.
 *
 * THE RULE (`bgcLanding`, pure, `openBgc.test.mjs`): the page a link opens is read from its top, with the organism panel, the header, the
 * track and the tab strip below it, EXCEPT when the person is already on a BGC page and the link only moves to another cluster. A BGC
 * page is `#/bgcs/<id>` or `#/visualizer` (the same page with no cluster in its address):
 *
 * - from any other page (the Explorer, the Dashboard, the step pages, the GCF network, the navigation strip): `top`, whatever tab the
 *   route names. A tab in the route is where the page OPENS, not a place inside it; the offset of the page the person left means nothing on
 *   this one.
 * - from a BGC page to ANOTHER cluster (Prev / Next BGC, the track's Left / Right keys, which keep the tab the person is on): `stay`. The
 *   person is reading the same page with other data (the track, or the tab's content, in the same place), and a jump to the top would take the
 *   track out of view at every key press.
 * - from a BGC page to a TAB of the same cluster (the Bioactivity tab's link to the Chemical Structure tab): `top`. The tab changes, so the
 *   old tab's offset means nothing on the new one; the person lands at the page's head with the new tab chosen.
 * - from a BGC page to the same cluster with no tab named (the navigation strip's BGC Visualizer tab while on it): `stay`; nothing changes.
 *
 * A click on a tab of the navigation strip (T734, board decision 83, the user's decision of 2026-11-07) lands at the top too, from every page:
 * `pageLinkProps` for the pages and `bgcLinkProps(..., { from: 'strip' })` for the BGC Visualizer tab, even when the person is already on that cluster's page. A
 * different page has different content, and the strip is sticky, so a person who wants to stay where they are has not clicked a tab. Prev / Next
 * BGC and the track's keys are not the strip and keep `bgcLanding`'s `stay`.
 *
 * Only a click comes through here. The browser's Back and Forward restore the offset the person had, and a typed or reloaded address keeps
 * the browser's own rule; nothing in this module listens to the route.
 *
 * EVERY CONTROL THAT ONLY GOES TO ANOTHER PLACE IS A REAL `<a href>` (T794): `bgcLinkProps` for a cluster's page, `pageLinkProps` for any other page,
 * so the control opens in a new tab with the middle button, shows its address on hover and is announced as a link. `openBgc` and `bgcOpener` stay for
 * what is not a control with an address: the track's Left / Right keys and the pointer click of a whole row or card (`clickedControl` tells that click
 * from one on the link or the button inside it, which has handled itself). A control that also changes something on the page (a filter, a loaded
 * sample, a selected gene) stays a button: `frontendGuidelines.test.mjs` lists them.
 *
 * `parseBgcRoute` is the only reader of the route and `bgcRoute` the only builder (`bgcRoute.ts`); this file is the only caller of the
 * builder and the only caller of `window.scrollTo`.
 */
import { bgcRoute, parseBgcRoute, type BgcTabId } from './bgcRoute.ts';

/** The BGC page with no cluster in its address (`App.tsx`, `Navbar.tsx`): it shows the selected cluster. */
const VISUALIZER_ROUTE = '#/visualizer';

/** Where a link to a BGC's page leaves the window: at the top of the page, or where it is. */
export type BgcLanding = 'top' | 'stay';

/**
 * Where the window lands when a link opens cluster `bgcId` (on `tab`, when the link names one) from the page at `fromRoute`. Pure.
 * `tab` is `undefined` or `null` for a link that names none.
 */
export function bgcLanding(fromRoute: string, bgcId: string, tab?: BgcTabId | null): BgcLanding {
  // `#/visualizer` is the BGC page with no cluster named in its address (App.tsx shows the selected one): a BGC page of an unknown cluster
  if (fromRoute === VISUALIZER_ROUTE) return 'stay';
  const from = parseBgcRoute(fromRoute);
  if (from === null) return 'top'; // from any other page
  if (from.bgcId !== bgcId) return 'stay'; // from a BGC page to another cluster: the same page with other data
  return tab === undefined || tab === null ? 'stay' : 'top'; // the same cluster: a named tab is a tab change, none is no change
}

/** What a click came from: a link to a BGC (the rule `bgcLanding`), or a tab of the navigation strip (always the top, T734). */
export type OpenedFrom = 'link' | 'strip';

/** What `openBgc` needs from the app. The last two default to the browser's window; tests give their own. */
export interface OpenBgcDeps {
  /** App.tsx's `navigate`: sets the route. */
  navigate: (route: string) => void;
  /** `BgcDataContext.setSelectedBgcId`: the page and the navigation strip's BGC Visualizer tab follow the selected cluster. */
  selectBgc: (bgcId: string) => void;
  /** The route being left, read BEFORE `navigate` changes it. */
  currentRoute?: () => string;
  /** Puts the window at the top. */
  scrollToTop?: () => void;
}

const browserRoute = (): string => window.location.hash || '#/';

/** The window at the top, at once (nothing animates, so there is nothing to switch off under `prefers-reduced-motion`). */
const browserScrollToTop = (): void => window.scrollTo({ top: 0, left: 0, behavior: 'instant' });

/**
 * Opens cluster `bgcId`'s page, on `tab` when one is given, and lands the window by `bgcLanding`. The route is read first, `navigate`
 * changes it, and the scroll comes last: React renders the new page after the handler returns, with the window already in place.
 */
export function openBgc(deps: OpenBgcDeps, bgcId: string, tab?: BgcTabId, from: OpenedFrom = 'link'): void {
  const landing: BgcLanding = from === 'strip' ? 'top' : bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab);
  deps.selectBgc(bgcId);
  deps.navigate(bgcRoute(bgcId, tab));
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
 * The `href` and `onClick` of a real `<a>` to a BGC's page. The browser follows the address (so "open in a new tab" works, and the
 * link has its address), and the click lands the window by `bgcLanding` before it does; the route change is the browser's `hashchange`
 * that `App.tsx` already listens to. The cluster's page syncs the selected cluster from the route (`VisualizerPage`).
 */
export function bgcLinkProps(
  bgcId: string,
  tab?: BgcTabId,
  deps: Pick<OpenBgcDeps, 'currentRoute' | 'scrollToTop'> & { from?: OpenedFrom } = {},
): { href: string; onClick: (event: ClickLike) => void } {
  return {
    href: bgcRoute(bgcId, tab),
    onClick: (event) => {
      if (!isPlainLeftClick(event)) return;
      // a tab of the navigation strip lands at the top even on the cluster's own page (T734); any other link follows `bgcLanding`
      const landing: BgcLanding = deps.from === 'strip' ? 'top' : bgcLanding((deps.currentRoute ?? browserRoute)(), bgcId, tab);
      if (landing === 'top') (deps.scrollToTop ?? browserScrollToTop)();
    },
  };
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
